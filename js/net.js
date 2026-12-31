/* 連線引擎：同一個配對群組裡的裝置兩兩直接連線（WebRTC），傳滑鼠鍵盤、剪貼簿、檔案、螢幕畫面。
 *
 * 找到對方（三種方式同時嘗試）
 *  - 配對伺服器（broker.js，同時用幾家公用伺服器，可自架）：只負責牽線。交換的連線資料用群組金鑰加密，伺服器看不到、也改不了。
 *    每台都守著群組的「碰面地點」；新上線的裝置到那裡報到，收到的裝置就介紹其他人並連過去。
 *  - IP 直連：沒有外網時，直接把加密的連線資料送到對方的 IP（兩個網段之間要有路由）。
 *  - 自備 TURN 中繼：兩邊防火牆都不讓直連時才需要。
 *
 * 安全：連線資料（含 DTLS 憑證指紋）由群組金鑰加密驗證 → 中間人換不了憑證 → WebRTC 本身的加密就可信。
 *
 * 通道：ctl 可靠有序（按鍵、按鈕、控制訊息）；mv 不重送（滑鼠位置，掉了就用下一個）；file 大量資料（不擋按鍵）。
 */
(function (global) {
  'use strict';
  const P = global.Platform, C = global.Crypt, Broker = global.Broker;
  const N = { cfg: null, links: new Map(), sims: new Map(), active: '', activeAt: 0, locked: false, state: 'off', error: '', logs: [], hub: false, viewers: new Map(), controlledBy: '' };
  const fns = new Set();
  N.on = (fn) => { fns.add(fn); return () => fns.delete(fn); };
  const emit = (t, d) => fns.forEach((fn) => { try { fn(t, d); } catch (e) { console.error(e); } });
  N.emit = emit;
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  N.log = (text, cls) => {
    N.logs.unshift({ at: new Date().toLocaleTimeString('zh-TW', { hour12: false }), text, cls: cls || '' });
    N.logs.length = Math.min(N.logs.length, 200);
    emit('log');
  };
  const setState = (s, err) => { if (N.state !== s || N.error !== (err || '')) { N.state = s; N.error = err || ''; emit('state'); } };

  N.rtcConfig = () => {
    const m = N.cfg ? N.cfg.machine : {};
    const s = [{ urls: ['stun:stun.l.google.com:19302', 'stun:stun.cloudflare.com:3478'] }];
    if (m.turn_url) s.push({ urls: m.turn_url.split(/[\s,]+/).filter(Boolean), username: m.turn_user || '', credential: m.turn_pw || '' });
    return { iceServers: s };
  };
  /** 等候選位址收集完（最多 2 秒：沒有外網時 STUN 不會回應，不必一直等） */
  N.gathered = (pc) => new Promise((res) => {
    if (pc.iceGatheringState === 'complete') { res(); return; }
    const t = setTimeout(res, 2000);
    pc.addEventListener('icegatheringstatechange', () => { if (pc.iceGatheringState === 'complete') { clearTimeout(t); res(); } });
  });

  /** Mac 與 Windows 之間對調 Ctrl 和 ⌘：複製貼上這些習慣才會一致（⌘C ↔ Ctrl＋C）。只在 Mac 這一端轉換，另一端不用設定。 */
  // 線上版（瀏覽器）操作電腦時，由瀏覽器這一端轉換：Mac 鍵盤 → Windows、一般鍵盤 → Mac。
  const SWAP = { ControlLeft: 'MetaLeft', MetaLeft: 'ControlLeft', ControlRight: 'MetaRight', MetaRight: 'ControlRight' };
  N.swap = (plat, evs) => (N.cfg.machine.mac_keys && (P.desktop ? P.isMac() && plat === 'Windows' : plat === (P.macKb() ? 'Windows' : 'Mac')) ? evs.map((e) => (e[0] === 'k' && SWAP[e[1]] ? ['k', SWAP[e[1]], e[2]] : e)) : evs);

  /** Windows 習慣的中英文切換鍵 → Mac 的「切換輸入方式」：單獨按一下 Shift、或 Ctrl＋空白鍵。
   *  等按鍵都放開後才切換，免得和還按著的鍵混在一起。L.im：{ down 按著的鍵, tap 單獨按下的 Shift, at, go 要切換 } */
  N.imeKeys = function (L, evs) {
    if (!P.isMac() || !N.cfg.machine.mac_keys || ((L.info && L.info.kb) || L.platform) !== 'Windows') return evs;
    const S = L.im || (L.im = { down: new Set(), tap: '', at: 0, go: false }), out = [];
    for (const e of evs) {
      if (e[0] === 'leave' || e[0] === 'r' || e[0] === 'enter') { S.down.clear(); S.tap = ''; S.go = false; }
      if (e[0] === 'b' || e[0] === 'w' || e[0] === 't') S.tap = '';
      if (e[0] !== 'k') { out.push(e); continue; }
      const c = e[1], shift = /^Shift/.test(c);
      if (e[2]) {
        if (c === 'Space' && !S.go && S.down.size === 1 && /^Control/.test([...S.down][0])) { S.go = true; S.tap = ''; continue; }
        if (c === 'Space' && S.go) continue;                                // 按住不放的重複
        if (!S.down.has(c)) S.tap = shift && !S.down.size ? c : '';
        if (S.tap && !S.down.has(c)) S.at = Date.now();
        S.down.add(c); out.push(e);
      } else {
        if (c === 'Space' && !S.down.has(c)) { if (S.go && !S.down.size) { S.go = false; out.push(['ime']); } continue; }
        S.down.delete(c); out.push(e);
        if (S.tap === c && Date.now() - S.at < 500) out.push(['ime']);
        if (shift) S.tap = '';
        if (S.go && !S.down.size) { S.go = false; out.push(['ime']); }
      }
    }
    return out;
  };

  // ================================================================ 與一台裝置的連線
  class Link {
    constructor(who, offerer) {
      this.id = who.id; this.name = who.name || '裝置'; this.platform = who.platform || ''; this.bid = who.bid || ''; this.offerer = offerer;
      this.lid = C.rand(6); this.open = false; this.info = null; this.rtt = 0; this.seq = 0; this.rseq = 0; this.last = Date.now(); this.born = Date.now(); this.pos = [0, 0];
      const pc = this.pc = new RTCPeerConnection(N.rtcConfig());
      this.ctl = pc.createDataChannel('ctl', { negotiated: true, id: 0 });
      this.mv = pc.createDataChannel('mv', { negotiated: true, id: 1, ordered: false, maxRetransmits: 0 });
      this.file = pc.createDataChannel('file', { negotiated: true, id: 2 });
      this.file.binaryType = 'arraybuffer';
      this.file.bufferedAmountLowThreshold = 256 * 1024;
      this.ctl.onopen = () => { this.open = true; this.last = Date.now(); this.hi(); };
      this.ctl.onmessage = (e) => { this.last = Date.now(); try { onCtl(this, JSON.parse(e.data)); } catch (x) { console.error(x); } };
      this.mv.onmessage = (e) => { const a = JSON.parse(e.data); if (a[0] > this.rseq) { this.rseq = a[0]; onInput(this, [['m', a[1], a[2]]]); } };
      this.file.onmessage = (e) => global.Xfer.onChunk(this, e.data);
      this.ctl.onclose = () => this.close('對方已離線');
      pc.onconnectionstatechange = () => { if (pc.connectionState === 'failed') this.close('連線中斷'); };
      this.timer = setInterval(() => {
        const idle = Date.now() - this.last;
        if (!this.open) { if (Date.now() - this.born > 20000) this.close('連不上'); return; }
        if (idle > 8000) this.close('對方沒有回應'); else this.send({ t: 'p', n: performance.now() });
      }, 2000);
    }
    async offer() { await this.pc.setLocalDescription(); await N.gathered(this.pc); return this.pc.localDescription.sdp; }
    async answer(sdp) { await this.pc.setRemoteDescription({ type: 'offer', sdp }); return this.offer(); }
    accept(sdp) { return this.pc.signalingState === 'have-local-offer' ? this.pc.setRemoteDescription({ type: 'answer', sdp }) : null; }
    send(o) { if (this.ctl.readyState === 'open') { this.ctl.send(JSON.stringify(o)); return true; } return false; }
    hi() {
      const m = N.cfg.machine, d = N.dev(this.id) || {};
      this.send({ t: 'hi', name: m.name, platform: P.platformName(), kb: P.kb(), screens: N.screens, ver: global.KM_VERSION, bar: !!P.desktop,
        can: { control: !!(m.allow_control && d.allow_control !== 0 && N.cfg.native), view: !!(m.allow_view && d.allow_view !== 0 && !(N.cfg.perm && !N.cfg.perm.screen)), clip: m.clip !== 'off' && d.allow_clip !== 0, file: d.allow_file !== 0 } });
    }
    /** 送出輸入事件：純移動走不重送的通道；其他走可靠通道並附上目前位置，點下去的地方才會準 */
    input(evs) {
      if (!this.open) return;
      evs = N.swap(this.platform, evs);
      const lastMove = [...evs].reverse().find((e) => e[0] === 'm' || e[0] === 'enter');
      if (lastMove) this.pos = [lastMove[1], lastMove[2]];
      this.seq++;
      if (evs.every((e) => e[0] === 'm')) {
        if (this.mv.readyState === 'open' && this.mv.bufferedAmount < 8192) this.mv.send(JSON.stringify([this.seq, this.pos[0], this.pos[1]]));
        return;
      }
      const need = evs.some((e) => e[0] === 'b' || e[0] === 'w') && !lastMove;
      this.send({ t: 'i', s: this.seq, e: need ? [['m', this.pos[0], this.pos[1]], ...evs] : evs });
    }
    close(why) {
      if (this.closed) return;
      this.closed = true; clearInterval(this.timer);
      const was = this.open; this.open = false;
      try { this.pc.close(); } catch (e) { /* 已關閉 */ }
      if (N.links.get(this.id) === this) N.links.delete(this.id);
      P.wsSend({ t: 'release', src: this.id });                          // 它按著的鍵全部放開
      global.Xfer.dropped(this); global.Scr && global.Scr.dropped(this);
      if (N.controlledBy === this.id) { N.controlledBy = ''; emit('controlled'); }
      if (was) { N.log(N.nameOf(this.id) + '：' + (why || '已離線'), 'err'); emit('peers'); N.layout(); setTimeout(N.discover, 1500); }
    }
  }

  // ================================================================ 收到對方的訊息
  function onCtl(L, m) {
    switch (m.t) {
      case 'p': L.send({ t: 'q', n: m.n }); break;
      case 'q': L.rtt = Math.round(performance.now() - m.n); emit('rtt', L.id); break;
      case 'hi': {
        const first = !L.info;
        L.info = m; L.name = m.name || L.name; L.platform = m.platform || L.platform;
        P.api('m_seen', { device_id: L.id, name: L.name, platform: L.platform }).then((d) => {
          N.cfg.devices = N.cfg.devices.filter((x) => x.device_id !== d.device_id).concat(d);
          if (d.blocked) { L.close('已封鎖'); return; }
          if (first) { N.log(N.nameOf(L.id) + ' 已連上', 'ok'); L.hi(); }
          emit('peers'); N.layout();
        }).catch((e) => console.warn(e));
        break;
      }
      case 'i': if (m.s > L.rseq) L.rseq = m.s; onInput(L, m.e); break;
      case 'deny': N.log(N.nameOf(L.id) + ' 不允許' + ({ control: '操作它', view: '看它的畫面', clip: '同步剪貼簿', file: '傳檔給它' }[m.what] || ''), 'err'); if (m.what === 'control' && N.active === L.id) N.switchTo(''); emit('deny', { id: L.id, what: m.what }); break;
      case 'fo': case 'fa': case 'fk': case 'fe': case 'fx': global.Xfer.onCtl(L, m); break;
      case 'vo': case 'vs': case 'va': case 'vx': global.Scr.onCtl(L, m); break;
      default: break;
    }
  }
  N.allowed = (L, what) => {
    const m = N.cfg.machine, d = N.dev(L.id);
    if (!d || d.blocked) return false;
    if (what === 'control') return !!(m.allow_control && d.allow_control);
    if (what === 'view') return !!(m.allow_view && d.allow_view);
    if (what === 'clip') return m.clip !== 'off' && !!d.allow_clip;
    return !!d.allow_file;
  };
  function onInput(L, e) {
    if (!N.allowed(L, 'control')) { if (Date.now() - (L.denied || 0) > 3000) { L.denied = Date.now(); L.send({ t: 'deny', what: 'control' }); } return; }
    P.wsSend({ t: 'inject', src: L.id, e: N.swap(L.platform, N.imeKeys(L, e)) });
    const end = e.some((x) => x[0] === 'leave');
    const by = end ? '' : L.id;
    if (N.controlledBy !== by) { N.controlledBy = by; emit('controlled'); }
  }

  // ================================================================ 找裝置、建立連線
  let G = null, me = null, hubB = null, bid = '', roster = new Map(), epoch = 0;
  const myself = () => ({ id: N.cfg.machine.device_id, name: N.cfg.machine.name, platform: P.platformName(), bid });
  const blocked = (id) => { const d = N.dev(id); return !!(d && d.blocked); };

  N.reload = async function () {
    const old = N.cfg;
    N.cfg = await P.get('m_config');
    N.screens = N.cfg.screens.length ? N.cfg.screens : [{ x: 0, y: 0, w: screen.width, h: screen.height, scale: 1, primary: true }];
    const key = (c) => c && JSON.stringify([c.group && c.group.secret, c.machine.broker, c.machine.turn_url, c.machine.turn_user, c.machine.turn_pw]);
    if (key(old) !== key(N.cfg)) await restart();
    for (const L of N.links.values()) { if (blocked(L.id) || !N.cfg.group) L.close('已封鎖或離開群組'); else L.hi(); }
    emit('config'); N.layout();
  };

  async function restart() {
    const my = ++epoch;
    [me, hubB].forEach((b) => b && b.close());
    me = hubB = null; roster = new Map();
    for (const L of [...N.links.values()]) L.close('重新連線');
    if (!N.cfg.group) { G = null; setState('off'); return; }
    G = await C.group(N.cfg.group.secret);
    if (my === epoch) openMe(my);
  }
  function openMe(my) {
    bid = 'zkm-' + C.rand(16);
    setState('connecting');
    me = new Broker(bid, (m) => onSignal(m, me), (s) => {
      if (my !== epoch) return;
      if (s === 'open') { setState('on'); N.discover(); } else if (s === 'close') setState(N.links.size ? 'on' : 'connecting', P.desktop ? '配對伺服器連不上，會自動重試（IP 直連仍可使用）' : '連不到配對伺服器，請檢查網路，會自動重試');
    });
    hubB = new Broker(G.hub, (m) => onSignal(m, me), (s) => { if (my === epoch && s === 'open') N.discover(); });
  }
  /** 到碰面地點報到。直連位址也一起試。 */
  N.discover = async function () {
    if (!G) return;
    if (me && me.ready) me.send('OFFER', G.hub, await G.seal({ k: 'hello', me: myself() }));
    for (const r of roster.values()) if (Date.now() - r.at < 100000) connect(r);
    for (const d of N.cfg.devices) if (d.addr && !d.blocked && !N.links.has(d.device_id)) N.direct(d.addr).catch(() => 0);
  };
  setInterval(() => { if (G && (N.cfg.devices.some((d) => !d.blocked && !N.links.has(d.device_id)) || !N.links.size)) N.discover(); }, 12000);
  setInterval(() => { if (G) N.discover(); }, 60000);

  async function onSignal(m, via) {
    if (!m.payload || !G || !me) return;
    const o = await G.open(m.payload);
    if (!o || !o.me || o.me.id === N.cfg.machine.device_id || blocked(o.me.id)) return;
    const back = async (type, x) => via.send(type, o.me.bid, await G.seal(x));
    const was = N.links.get(o.me.id);
    if (was && was.bid && o.me.bid && was.bid !== o.me.bid) was.close('重新啟動了');      // 代號換了＝對方重開過程式，舊的連線已經沒用，不必等逾時
    if (o.k === 'hello') {
      roster.set(o.me.id, Object.assign(o.me, { at: Date.now() }));
      for (const [k, r] of roster) if (Date.now() - r.at > 100000) roster.delete(k);      // 太久沒報到的不再介紹給別人
      await back('ANSWER', { k: 'roster', me: myself(), list: [...roster.values(), myself()] });
      connect(o.me);
    } else if (o.k === 'roster') { for (const r of o.list || []) if (r.id !== N.cfg.machine.device_id && !blocked(r.id)) connect(r); } else if (o.k === 'hi') connect(o.me); else if (o.k === 'offer') {
      const a = await takeOffer(o);
      if (a) me.send('ANSWER', o.me.bid, await G.seal(a));
    } else if (o.k === 'answer') { const L = N.links.get(o.me.id); if (L && L.lid === o.lid) await L.accept(o.sdp); }
  }
  /** 兩台之間固定由代號較小的那台發起，避免同時互相發起 */
  async function connect(r) {
    if (N.links.has(r.id) || !me || !me.ready) return;
    if (N.cfg.machine.device_id > r.id) { me.send('OFFER', r.bid, await G.seal({ k: 'hi', me: myself() })); return; }
    const L = new Link(r, true);
    N.links.set(r.id, L);
    const sdp = await L.offer();
    me.send('OFFER', r.bid, await G.seal({ k: 'offer', me: myself(), lid: L.lid, sdp }));
  }
  async function takeOffer(o) {
    const cur = N.links.get(o.me.id);
    if (cur && cur.open && Date.now() - cur.last < 5000 && cur.bid === (o.me.bid || '')) return null;
    if (cur && !cur.open && cur.offerer && N.cfg.machine.device_id < o.me.id) return null;   // 同時發起：代號小的優先
    if (cur) cur.close('重新連線');
    const L = new Link(o.me, false);
    L.lid = o.lid;
    N.links.set(L.id, L);
    const sdp = await L.answer(o.sdp);
    return { k: 'answer', me: myself(), lid: o.lid, sdp };
  }
  /** IP 直連：把加密的連線資料直接送到對方電腦 */
  N.direct = async function (addr) {
    if (!G) throw new Error('請先配對');
    const L = new Link({ id: 'tmp-' + C.rand(4) }, true);
    try {
      const sdp = await L.offer();
      const r = await P.api('m_lan', { addr, msg: { sealed: await G.seal({ k: 'offer', me: myself(), lid: L.lid, sdp }) } });
      const o = r.sealed && await G.open(r.sealed);
      if (!o || o.k !== 'answer') throw new Error('對方沒有接受（可能不是同一個群組）');
      if (N.links.has(o.me.id)) { L.close(); return o.me; }
      L.id = o.me.id; L.name = o.me.name; L.platform = o.me.platform; L.bid = o.me.bid || '';
      N.links.set(L.id, L);
      await L.accept(o.sdp);
      return o.me;
    } catch (e) { L.close(); throw e; }
  };
  async function onLan(ev) {
    let msg = null;
    try {
      if (ev.msg && ev.msg.pair) msg = await global.Pair.onLan(ev.msg.pair);
      else if (ev.msg && ev.msg.sealed && G) {
        const o = await G.open(ev.msg.sealed);
        if (o && o.k === 'offer' && !blocked(o.me.id) && o.me.id !== N.cfg.machine.device_id) { const a = await takeOffer(o); if (a) msg = { sealed: await G.seal(a) }; }
      }
    } catch (e) { console.warn('lan', e); }
    P.wsSend({ t: 'lan_reply', id: ev.id, msg });
  }

  // ================================================================ 裝置清單、排列、切換
  N.dev = (id) => (N.cfg ? N.cfg.devices.find((d) => d.device_id === id) : null) || null;
  N.nameOf = (id) => { if (!id) return P.desktop ? '這台電腦' : '這台裝置'; const s = N.sims.get(id), d = N.dev(id), L = N.links.get(id); return s ? s.name : (d && (d.alias || d.name)) || (L && L.name) || '裝置'; };
  /** 全部裝置（含虛擬練習機）：畫面與排列都用這份 */
  N.list = () => {
    const out = (N.cfg ? N.cfg.devices : []).map((d) => {
      const L = N.links.get(d.device_id), on = !!(L && L.open && L.info);
      return { id: d.device_id, name: d.alias || d.name, platform: d.platform, col: d.col, row: d.row, speed: d.speed, online: on, screens: on ? L.info.screens : [], bar: on && !!L.info.bar, can: on ? L.info.can : {}, rtt: on ? L.rtt : 0, blocked: !!d.blocked, raw: d };
    });
    for (const s of N.sims.values()) out.push({ id: s.id, name: s.name, platform: s.platform, col: s.col, row: s.row, speed: 1, online: true, bar: true, screens: s.screens, can: { control: true, view: true, clip: true, file: true }, rtt: 0, virtual: true });
    return out;
  };
  N.peer = (id) => N.sims.get(id) || N.links.get(id) || null;
  let lastLayout = '';
  N.layout = function (force) {
    if (!N.cfg) return;
    const m = N.cfg.machine;
    const devs = N.list().filter((d) => !d.blocked).map((d) => ({ id: d.id, name: d.name, col: d.col, row: d.row, speed: d.speed, online: d.online && !!d.can.control, bar: !!d.bar, screens: d.screens.length ? d.screens : [{ x: 0, y: 0, w: 1920, h: 1080, scale: 1 }] }));
    const o = { t: 'layout', enabled: !!m.enabled, devs, opts: { edge: m.edge, edge_delay: m.edge_delay, edge_key: m.edge_key, corner: m.corner, hotkeys: m.hotkeys, bar: m.bar, me: m.name, tip: m.tip, drop: m.drop } };
    const s = JSON.stringify(o);
    if (s !== lastLayout || force) { lastLayout = s; P.wsSend(o); emit('layout'); }
  };
  N.switchTo = (id) => P.wsSend({ t: 'switch', dev: id || '' });
  setInterval(() => P.wsSend({ t: 'beat' }), 1500);                    // 畫面當掉就沒心跳 → 輸入小程序自動放開滑鼠

  // ================================================================ 本機事件
  P.onHost((ev) => {
    switch (ev.t) {
      case 'ws': if (ev.on) N.layout(true); break;
      case 'hello': case 'screens':
        N.elevated = ev.elevated !== undefined ? ev.elevated : N.elevated;
        if (ev.screens && ev.screens.length) { N.screens = ev.screens; if (N.cfg) N.links.forEach((L) => L.hi()); }
        N.layout(true); emit('screens');
        if (P.isMac() && ev.t === 'hello') N.reload().catch((e) => console.warn(e));
        break;
      case 'perm': N.reload().catch((e) => console.warn(e)); break;
      case 'in': { const p = N.peer(ev.dev); if (p) p.input(p.virtual ? N.swap(p.platform, ev.e) : ev.e); break; }
      case 'active': setActive(ev.dev, ev.reason); break;
      case 'hotkey':
        if (ev.name === 'lock') { N.locked = ev.on; P.wsSend({ t: 'tip', text: ev.on ? '已鎖定在目前這台' : '已解除鎖定' }); emit('lock'); }
        if (ev.name === 'offline') P.wsSend({ t: 'tip', text: N.nameOf(ev.dev) + ' 不在線上' });
        if (ev.name === 'view_exit' || ev.name === 'view_menu') emit(ev.name);
        break;
      case 'drop': global.Xfer.send(ev.dev, ev.files.map(global.Xfer.hostFile)).catch((e) => N.log(e.message, 'err')); break;
      case 'clip': N.lastClip = ev; emit('clip', ev); if (N.cfg && N.cfg.machine.clip === 'auto' && !N.clipSeen(ev.kind, ev)) N.pushClip(); break;
      case 'clip_skip': N.log('剪貼簿沒有自動同步：' + ev.why, 'err'); break;
      case 'error': N.log(ev.text, 'err'); emit('toast', ev.text); break;
      case 'lan': onLan(ev); break;
      case 'config': N.reload().catch((e) => console.warn(e)); break;
      case 'clip_in': case 'files_in': emit(ev.t); break;                  // 線上版：收到剪貼簿、檔案
      case 'down': N.log('輸入小程序重新啟動中', 'err'); setActive('', 'down'); break;
      default: break;
    }
  });
  function setActive(dev, reason) {
    if (N.active && N.activeAt) P.api('m_usage', { kind: 'kvm', device_id: N.active, name: N.nameOf(N.active), seconds: Math.round((Date.now() - N.activeAt) / 1000) }).catch(() => 0);
    if (dev !== N.active && reason !== 'down') N.log(dev ? '切換到 ' + N.nameOf(dev) : '回到這台電腦' + ({ offline: '（對方離線）', secure: P.isMac() ? '（螢幕鎖定）' : '（Windows 安全畫面）', lost: '（連線引擎沒有回應）' }[reason] || ''));
    N.active = dev; N.activeAt = dev ? Date.now() : 0;
    if (dev && N.cfg.machine.clip === 'follow') N.pushClip(dev);
    emit('active', dev);
  }
  /** 防止來回彈跳：電腦上如果還有別的剪貼簿同步工具（或遠端桌面共用剪貼簿），同一份內容會被當成「使用者又複製了一次」。
   *  和最近一次互傳的內容相同就不再自動送。回傳是否剛剛互傳過，並記住這一份。 */
  let lastSig = '';
  N.clipSeen = function (kind, c) {
    const plain = (rel) => rel.split('/').map((x) => x.replace(/ \(\d+\)(?=\.[^.]*$|$)/, '')).join('/');
    const sig = kind + '|' + (kind === 'text' ? c.text.replace(/\r\n/g, '\n') : kind === 'image' ? c.size : c.files.map((f) => plain(f.rel) + ':' + f.size).sort().join('|'));
    const same = sig === lastSig;
    lastSig = sig;
    return same;
  };
  /** 把最近一次複製的內容送出去；only：只送給某一台 */
  N.pushClip = function (only) {
    const c = N.lastClip;
    if (!c) return 0;
    const ids = only ? [only] : [...N.sims.keys(), ...[...N.links.values()].filter((L) => L.open && L.info).map((L) => L.id)];
    let n = 0;
    for (const id of ids) {
      const p = N.peer(id), sim = N.sims.has(id);
      if (!p || c.from === id || (!sim && (!p.info || !p.info.can.clip || !N.allowed(p, 'clip')))) continue;
      if (only && p.clipSent === c.id) continue;                       // 「切換時才同步」：同一份不重複送
      p.clipSent = c.id; n++;
      global.Xfer.sendClip(id, c).catch((e) => N.log('剪貼簿同步失敗：' + e.message, 'err'));
    }
    return n;
  };

  /** 手機切回來：在背景太久連線會斷掉，但系統不一定會通知。問一聲，沒有回應就整個重新連線（比等逾時快很多） */
  N.wake = async function (ms) {
    if (!G) return;
    if (ms < 4000) { N.discover(); return; }
    if (ms > 30000) { await restart(); return; }                       // 這麼久，系統一定已經把連線收掉了
    const t = Date.now(), my = epoch, ls = [...N.links.values()].filter((L) => L.open);
    ls.forEach((L) => L.send({ t: 'p', n: performance.now() }));
    await wait(1500);
    if (my !== epoch || !G) return;
    if (![...N.links.values()].some((L) => L.open && L.last >= t)) await restart(); else N.discover();
  };

  N.start = async function () { P.wsStart(); await N.reload(); };
  N.stop = () => { epoch++; [me, hubB].forEach((b) => b && b.close()); [...N.links.values()].forEach((L) => L.close('已關閉')); };
  addEventListener('pagehide', N.stop);
  if (!P.desktop) {
    addEventListener('pageshow', (e) => { if (e.persisted) location.reload(); });          // 手機按上一頁回來：連線已關掉，重新載入
    let away = 0;
    document.addEventListener('visibilitychange', () => { if (document.hidden) away = Date.now(); else { N.wake(away ? Date.now() - away : 0); away = 0; } });
  }
  global.Net = N;
})(window);
