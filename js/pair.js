/* 配對：畫面顯示 10 個數字＝前 4 碼「房號」（用來在伺服器上找到對方）＋後 6 碼「驗證碼」（永遠不會送出去）。
 *
 * 為什麼不直接用 6 碼當地址：只有一百萬種，別人可以整批試到正在配對的電腦；共用鍵盤滑鼠等於交出整台電腦，不能這樣做。
 * 驗證方式和藍牙「輸入配對碼」相同：兩邊把驗證碼的 20 個位元一個一個比對，每個位元先交換「承諾」（雜湊）再公開亂數，
 * 而且雜湊包含兩邊的憑證指紋 → 中間人每個位元只有一半機會猜中，整組百萬分之一；猜錯一次這組碼就作廢換新的。
 * 驗證通過後，出碼的那台還要按「允許」才會把群組金鑰交出去。
 */
(function (global) {
  'use strict';
  const P = global.Platform, C = global.Crypt, N = global.Net;
  const BITS = 20, LIFE = 10 * 60 * 1000;
  const S = { invite: null }, burned = new Set();
  const fp = (sdp) => ((sdp || '').match(/a=fingerprint:sha-256 ([0-9A-Fa-f:]+)/) || [])[1] || '';
  const bit = (pin, i) => (Number(pin) >> i) & 1;

  /** 一條只用來配對的連線：收訊息排隊，讓兩邊可以一步一步照順序走 */
  class Chan {
    constructor() {
      this.pc = new RTCPeerConnection(N.rtcConfig());
      this.dc = this.pc.createDataChannel('pair', { negotiated: true, id: 0 });
      this.q = []; this.w = null;
      this.dc.onmessage = (e) => { this.q.push(JSON.parse(e.data)); if (this.w) this.w(); };
      this.ready = new Promise((res, rej) => { this.dc.onopen = res; this.pc.onconnectionstatechange = () => { if (/failed|closed/.test(this.pc.connectionState)) { this.dead = true; rej(new Error('連線中斷')); if (this.w) this.w(); } }; setTimeout(() => rej(new Error(P.desktop ? '兩台連不上：可能被防火牆擋住，請試試「IP 直連」' : '兩台連不上：可能被防火牆擋住，請換一個網路再試')), 20000); });
      this.ready.catch(() => 0);
      this.dc.onclose = () => { this.dead = true; if (this.w) this.w(); };
    }
    send(o) { this.dc.send(JSON.stringify(o)); }
    async get(k, ms = 15000) {
      const end = Date.now() + ms;
      while (!this.q.length) {
        if (this.dead) throw new Error('對方已取消或驗證碼不正確');
        if (Date.now() > end) throw new Error('等候逾時');
        await new Promise((r) => { this.w = r; setTimeout(r, 500); });
      }
      const m = this.q.shift();
      if (m.err) throw new Error(m.err);
      if (m.k !== k) throw new Error('配對程序不正確');
      return m;
    }
    async local() { await this.pc.setLocalDescription(); await N.gathered(this.pc); return this.pc.localDescription.sdp; }
    close() { setTimeout(() => this.pc.close(), 300); }
  }

  /** 逐位元驗證；side：'A' 出碼的、'B' 輸入的 */
  async function verify(ch, pin, side) {
    const mine = fp(ch.pc.localDescription.sdp), his = fp(ch.pc.remoteDescription.sdp);
    if (!mine || !his) throw new Error('憑證指紋讀不到');
    const ctx = side === 'A' ? mine + '|' + his : his + '|' + mine;
    const com = (who, i, nonce) => C.sha(['zkm-pair-1', ctx, who, i, nonce, bit(pin, i)].join('|'));
    const other = side === 'A' ? 'B' : 'A';
    for (let i = 0; i < BITS; i++) {
      const n = C.rand(16), c = await com(side, i, n);
      let hc, hn;
      if (side === 'A') { ch.send({ k: 'c', c }); hc = (await ch.get('c')).c; ch.send({ k: 'n', n }); hn = (await ch.get('n')).n; } else { hc = (await ch.get('c')).c; ch.send({ k: 'c', c }); hn = (await ch.get('n')).n; }
      if (hc !== await com(other, i, hn)) { ch.send({ err: '驗證碼不正確' }); throw new Error('驗證碼不正確'); }
      if (side === 'B') ch.send({ k: 'n', n });
    }
  }

  // ---------------------------------------------------------------- 出碼的那台
  /** ui：{ changed(), ask(name, platform)→Promise<bool>, done(name), fail(msg) } */
  S.create = async function (ui) {
    S.cancel();
    const I = S.invite = { room: String(C.randInt(10000)).padStart(4, '0'), pin: String(C.randInt(1000000)).padStart(6, '0'), until: Date.now() + LIFE, ui, busy: false };
    I.timer = setTimeout(() => { if (S.invite === I) { S.cancel(); ui.fail('配對碼已過期，請重新產生'); } }, LIFE);
    await new Promise((res) => {
      const keys = new Map();                                // 每個來配對的對象一把臨時金鑰
      I.broker = new global.Broker('zkminv-' + I.room, async (m) => {
        const o = m.payload;
        if (m.type !== 'OFFER' || !o || !m.src) return;
        if (o.pub) {
          if (keys.size > 50) return;
          const e = await C.ecdh();
          keys.set(m.src, await e.with(String(o.pub)));
          I.broker.send('ANSWER', m.src, { pub: e.pub });
        } else if (keys.has(m.src)) {
          const k = keys.get(m.src), q = await k.open(o);
          if (!q || !q.sdp) return;
          const a = await handle(I, q);
          if (a) I.broker.send('ANSWER', m.src, await k.seal(a));
        }
      }, (s) => { if (s === 'open') I.online = true; if (s === 'taken' && !I.online && S.invite === I) { S.create(ui).then(res); return; } if (s === 'close') I.online = false; if (S.invite === I) ui.changed(); res(); });
    });
    return S.invite;
  };
  S.cancel = () => { const I = S.invite; S.invite = null; if (I) { clearTimeout(I.timer); I.broker.close(); if (I.ch) I.ch.close(); } };
  /** 有人來配對：回傳連線回覆，驗證在背景進行 */
  async function handle(I, o) {
    if (S.invite !== I || I.busy || Date.now() > I.until) return { busy: true };
    I.busy = true;
    const ch = I.ch = new Chan();
    try {
      await ch.pc.setRemoteDescription({ type: 'offer', sdp: String(o.sdp) });
      const sdp = await ch.local();
      host(I, ch, String(o.name || '裝置').slice(0, 60), String(o.platform || '').slice(0, 20));
      return { sdp };
    } catch (e) { I.busy = false; ch.close(); return { busy: true }; }
  }
  async function host(I, ch, name, platform) {
    let proven = false;
    try {
      await ch.ready;
      await verify(ch, I.pin, 'A');
      proven = true;
      if (!(await I.ui.ask(name, platform))) { ch.send({ err: '對方按了「不允許」' }); throw new Error('已拒絕 ' + name); }
      let g = N.cfg.group;
      if (!g) { g = { gid: C.rand(8), name: '我的裝置', mode: 'code', secret: C.rand(32) }; await P.api('group_save', g); }
      ch.send({ k: 'group', group: { gid: g.gid, name: g.name, mode: g.mode, secret: g.secret }, name: N.cfg.machine.name });
      await ch.get('ok');
      S.cancel(); I.ui.done(name);
    } catch (e) {
      ch.close();
      if (S.invite !== I) return;
      if (!proven && /連不上|中斷/.test(e.message)) { I.busy = false; I.ui.fail(e.message); return; }   // 還沒開始驗證就斷線：同一組碼可以再試
      I.ui.fail(e.message + '，已換一組新的配對碼');
      S.create(I.ui).then(() => I.ui.changed());
    }
  }
  S.onLan = async (o) => { const I = S.invite; return I && o.room === I.room ? { pair: await handle(I, o) } : null; };

  // ---------------------------------------------------------------- 輸入的那台
  /** code：10 個數字；addr：IP 直連時填對方位址；step：進度文字 */
  S.join = async function (code, addr, step) {
    const d = String(code).replace(/\D/g, '');
    if (d.length !== 10) throw new Error('配對碼是 10 個數字');
    if (burned.has(d)) throw new Error('這組配對碼剛才沒有通過，已經作廢，請看對方畫面上新的一組');
    const room = d.slice(0, 4), pin = d.slice(4), ch = new Chan();
    let br = null;
    try {
      step('尋找對方…');
      const msg = { sdp: await ch.local(), name: N.cfg.machine.name, platform: P.platformName(), room };
      let a;
      if (addr) a = ((await P.api('m_lan', { addr, msg: { pair: msg } })) || {}).pair;
      else {
        a = await new Promise((res, rej) => {
          let k = null, e = null, miss = 0;
          br = new global.Broker('zkm-' + C.rand(16), async (m) => {
            if (m.type === 'EXPIRE' && !k) { if (!miss) miss = setTimeout(() => { if (!k) rej(new Error('找不到這組配對碼，請確認數字、對方畫面還開著')); }, 6000); return; }
            if (m.type !== 'ANSWER' || !m.payload) return;
            if (m.payload.pub && !k) { k = await e.with(String(m.payload.pub)); br.send('OFFER', 'zkminv-' + room, await k.seal(msg)); } else if (k) { const o = await k.open(m.payload); if (o) res(o); }
          }, async (s) => {
            if (s === 'close') rej(new Error(P.desktop ? '連不到配對伺服器，請檢查網路或改用「IP 直連」' : '連不到配對伺服器，請檢查網路'));
            if (s !== 'open') return;
            e = await C.ecdh();
            for (let i = 0; i < 6 && !k && br && !br.closed; i++) { br.send('OFFER', 'zkminv-' + room, { pub: e.pub }); await new Promise((r) => setTimeout(r, 2500)); }      // 各家伺服器連上的時間不同，多試幾次
          });
          setTimeout(() => rej(new Error('找不到這組配對碼，或對方沒有回應')), 22000);
        });
      }
      if (!a || !a.sdp) throw new Error(a && a.busy ? '對方正在和另一台配對，請稍後再試' : '找不到這組配對碼');
      await ch.pc.setRemoteDescription({ type: 'answer', sdp: a.sdp });
      step('連線中…');
      await ch.ready;
      step('核對驗證碼…');
      burned.add(d);                                       // 每組碼只驗證一次：重複嘗試會讓假冒的對方慢慢猜出來
      await verify(ch, pin, 'B');
      step('請到對方那台按「允許」…');
      const g = await ch.get('group', 120000);
      await P.api('group_save', g.group);
      ch.send({ k: 'ok' });
      return g.name;
    } finally { if (br) br.close(); ch.close(); }
  };

  S.fixed = async function (code) {
    if (code.normalize('NFKC').trim().length < 12) throw new Error('固定碼至少要 12 個字（可以是一句話），因為知道固定碼就能操作您的電腦');
    const secret = await C.fixed(code);
    await P.api('group_save', { gid: (await C.sha('gid|' + secret)).slice(0, 16), name: '固定碼群組', mode: 'fixed', secret });
  };
  const WORDS = '晨光 山茶 溪流 竹林 海風 茶園 稻田 星空 燈塔 月台 書店 雨傘 風箏 陶碗 木屋 石橋 雲海 火車 麥浪 松鼠 白鷺 鯨魚 蜻蜓 桂花 蓮池 糖罐 銅鑼 紙船 鐘樓 沙灘 葡萄 杏仁'.split(' ');
  /** 建議的固定碼：5 個詞＋6 個數字（約 45 位元亂度） */
  S.suggest = () => Array.from({ length: 5 }, () => WORDS[C.randInt(WORDS.length)]).join('') + String(C.randInt(1000000)).padStart(6, '0');
  global.Pair = S;
})(window);
