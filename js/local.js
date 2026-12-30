/**
 * 瀏覽器核心（線上版、之後的 iPhone／iPad、Android 版）：和電腦版 /api/… 同樣的功能名稱與回傳格式，畫面程式共用同一套。
 *  - 設定、配對群組、裝置、紀錄存在這個瀏覽器（localStorage），不會上傳；沒有帳號，會用這台裝置的人就能用。
 *  - 瀏覽器不能接管整台電腦的滑鼠鍵盤，所以這裡是「操作別台」的一端，不會被別台操作或看畫面。
 *  - 收到的檔案先放在記憶體，再由使用者下載或分享；剪貼簿要在網頁有焦點時才寫得進去，寫不進去就留在畫面上按一下複製。
 */
(function (global) {
  'use strict';
  const P = global.Platform, C = () => global.Crypt;
  if (P.desktop) return;
  const KEY = 'km.local';
  const W = { files: [], clipIn: null };                // files：收到還在記憶體裡的檔案；clipIn：最近收到、還沒放進剪貼簿的內容
  const pad = (n) => String(n).padStart(2, '0');
  const now = () => { const d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds()); };
  const UA = navigator.userAgent;
  const browser = () => (P.mobileApp ? '' : /Edg\//.test(UA) ? 'Edge' : /OPR\//.test(UA) ? 'Opera' : /Firefox|FxiOS/.test(UA) ? 'Firefox' : /Chrome|CriOS/.test(UA) ? 'Chrome' : /Safari/.test(UA) ? 'Safari' : '瀏覽器');
  const os = () => { const p = P.platformName(); return p !== '線上版' ? p : /Windows/.test(UA) ? 'Windows' : /Mac/.test(UA) ? 'Mac' : /CrOS/.test(UA) ? 'Chromebook' : 'Linux'; };

  // ---------------------------------------------------------------- 資料
  const MACHINE = { name: '', enabled: true, clip: 'auto', mac_keys: true, quality: 'auto', broker: '', turn_url: '', turn_user: '', turn_pw: '', touch: 'direct', device_id: '' };
  let S = null;
  function load() {
    if (S) return S;
    let o = {};
    try { o = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { /* 壞掉就重新開始 */ }
    S = { machine: Object.assign({}, MACHINE, o.machine), group: o.group || null, devices: o.devices || [], transfers: o.transfers || [], usage: o.usage || [], pref: o.pref || {} };
    if (!S.machine.device_id) { S.machine.device_id = C().rand(9); save(); }
    return S;
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { throw new Error('這個瀏覽器不能儲存資料（可能是無痕模式或空間已滿）'); } }
  const machine = () => { const m = Object.assign({}, S.machine, { host: P.mobileApp ? '我的 ' + P.platformName() : browser() + '（' + os() + '）', allow_control: false, allow_view: false, direct: false }); m.name = m.name || m.host; return m; };
  const changed = () => P.fire({ t: 'config' });
  const today = (r) => r.at.slice(0, 10) === now().slice(0, 10);
  function dev(id) { const d = S.devices.find((x) => x.device_id === id); if (!d) throw new Error('找不到這台裝置'); return d; }

  // ---------------------------------------------------------------- 收檔
  const MAX = () => (P.touch ? 500 : 2048) * 1024 * 1024;
  const inbox = new Map();
  let rid = 0;
  P.putChunk = async (id, i, off, body) => { const b = inbox.get(id); if (!b) throw new Error('這次傳送已取消'); if (b.got[i] !== off) throw new Error('檔案順序不正確'); b.parts[i].push(body); b.got[i] += body.size; };
  P.putClipImage = async (blob) => {
    const im = blob.type ? blob : new Blob([blob], { type: 'image/png' });
    try { await navigator.clipboard.write([new global.ClipboardItem({ 'image/png': im })]); setClipIn({ kind: 'image', blob: im, done: true }); } catch (e) { setClipIn({ kind: 'image', blob: im }); }
  };
  function setClipIn(c) { W.clipIn = Object.assign({ at: Date.now() }, c); P.fire({ t: 'clip_in' }); }

  /** 把收到還沒放進剪貼簿的內容放進去（要由使用者按下去，瀏覽器才允許） */
  W.takeClip = async function () {
    const c = W.clipIn;
    if (!c) return;
    if (c.kind === 'text') await W.copyText(c.text); else await navigator.clipboard.write([new global.ClipboardItem({ 'image/png': c.blob })]);
    c.done = true; P.fire({ t: 'clip_in' });
  };
  W.copyText = async function (text) {
    try { await navigator.clipboard.writeText(text); } catch (e) {
      const t = document.createElement('textarea');                                                        // 舊瀏覽器的做法
      t.value = text; t.style.position = 'fixed'; t.style.opacity = '0'; document.body.append(t); t.select();
      const ok = document.execCommand('copy'); t.remove();
      if (!ok) throw new Error('瀏覽器不允許寫入剪貼簿，請長按文字自行複製');
    }
  };

  /** 只打包、不壓縮的 ZIP（一次收到很多檔案時，瀏覽器不會讓網頁連續下載一堆檔案） */
  const CRC = new Uint32Array(256).map((_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; return c; });
  async function crc(blob) {
    let c = 0xFFFFFFFF;
    for (let off = 0; off < blob.size; off += 4194304) { const u = new Uint8Array(await blob.slice(off, off + 4194304).arrayBuffer()); for (let i = 0; i < u.length; i++) c = CRC[(c ^ u[i]) & 255] ^ (c >>> 8); }
    return (c ^ 0xFFFFFFFF) >>> 0;
  }
  W.zip = async function (files) {
    const out = [], dir = [], d = new Date();
    const time = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1), date = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
    let at = 0, dirSize = 0;
    for (const f of files) {
      const name = new TextEncoder().encode(f.rel), sum = await crc(f.blob);
      const head = (central) => {
        const v = new DataView(new ArrayBuffer(central ? 46 : 30)); let o = 0;
        const u16 = (x) => { v.setUint16(o, x, true); o += 2; }, u32 = (x) => { v.setUint32(o, x, true); o += 4; };
        u32(central ? 0x02014b50 : 0x04034b50); if (central) u16(20); u16(20); u16(0x0800); u16(0); u16(time); u16(date); u32(sum); u32(f.blob.size); u32(f.blob.size); u16(name.length); u16(0);
        if (central) { u16(0); u16(0); u16(0); u32(0); u32(at); }
        return v.buffer;
      };
      dir.push(head(true), name); dirSize += 46 + name.length;
      out.push(head(false), name, f.blob); at += 30 + name.length + f.blob.size;
    }
    const e = new DataView(new ArrayBuffer(22));
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, dirSize, true); e.setUint32(16, at, true);
    return new Blob([...out, ...dir, e.buffer], { type: 'application/zip' });
  };
  W.download = function (blob, name) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name; document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  };
  const base = (rel) => rel.split('/').pop();
  /** 儲存一次收到的檔案；手機優先用系統的「分享」（可存到照片、檔案，或傳給其他 App） */
  W.save = async function (id) {
    const r = W.files.find((x) => x.id === id);
    if (!r) throw new Error('檔案已經清除，請對方再傳一次');
    if (P.touch && navigator.canShare) {
      const fs = r.files.map((f) => new File([f.blob], base(f.rel), { type: f.blob.type }));
      if (navigator.canShare({ files: fs })) {
        try { await navigator.share({ files: fs }); r.saved = true; P.fire({ t: 'files_in' }); return; } catch (e) { if (e.name === 'AbortError') return; }
      }
    }
    if (r.files.length === 1) W.download(r.files[0].blob, base(r.files[0].rel)); else W.download(await W.zip(r.files), r.top + '.zip');
    r.saved = true; P.fire({ t: 'files_in' });
  };
  W.drop = (id) => { W.files = W.files.filter((x) => x.id !== id); P.fire({ t: 'files_in' }); };
  P.reveal = (id) => W.save(id).catch((e) => global.UI.toast(e.message, 'err'));
  addEventListener('beforeunload', (e) => { if (W.files.some((f) => !f.saved)) e.preventDefault(); });        // 還有沒存的檔案：關閉前提醒

  const MIME = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', gif: 'image/gif', webp: 'image/webp', heic: 'image/heic', mp4: 'video/mp4', mov: 'video/quicktime', mp3: 'audio/mpeg', m4a: 'audio/mp4', pdf: 'application/pdf', txt: 'text/plain', csv: 'text/csv', zip: 'application/zip', docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation' };
  const cleanRel = (s) => s.split(/[\\/]+/).map((x) => x.replace(/[<>:"|?*\u0000-\u001f]/g, '_').trim()).filter((x) => x && x !== '.' && x !== '..').join('/') || '檔案';

  // ---------------------------------------------------------------- 對照電腦版的 API
  const A = {
    m_config: () => ({ machine: machine(), group: S.group, devices: S.devices.map((d) => Object.assign({}, d)), screens: [], native: false, version: global.KM_VERSION, perm: null }),
    machine: (b) => {
      if (b) {
        for (const k of Object.keys(MACHINE)) if (k in b && k !== 'device_id' && !(k === 'turn_pw' && !b[k])) S.machine[k] = typeof MACHINE[k] === 'boolean' ? !!b[k] : String(b[k]).slice(0, 300);
        if (S.machine.broker && !/^wss:\/\//.test(S.machine.broker)) { S.machine.broker = ''; save(); throw new Error('線上版的配對伺服器網址必須是 wss:// 開頭'); }
        save(); changed();
      }
      const m = machine(); m.has_turn_pw = !!m.turn_pw; delete m.turn_pw;
      return { machine: m, screens: [], elevated: false, addrs: [], perm: null, autostart: false, direct_error: '', recv_dir: '' };
    },
    group_save: (b) => {
      if (!b.gid || String(b.secret || '').length < 32) throw new Error('群組資料不完整');
      if (S.group && S.group.secret !== b.secret) S.devices = [];
      S.group = { gid: String(b.gid).slice(0, 40), name: String(b.name || '我的裝置').slice(0, 60), mode: b.mode === 'fixed' ? 'fixed' : 'code', secret: String(b.secret) };
      save(); changed();
      if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => 0);
      return {};
    },
    group_leave: () => { S.group = null; S.devices = []; save(); changed(); return {}; },
    devices: () => S.devices,
    m_seen: (b) => {
      let d = S.devices.find((x) => x.device_id === b.device_id);
      if (!d) {
        const used = new Set(S.devices.map((x) => x.col + ',' + x.row)), c = [1, -1, 2, -2, 3, -3].find((x) => !used.has(x + ',0'));
        d = { device_id: String(b.device_id).slice(0, 40), alias: '', col: c || 0, row: c ? 0 : 1 + Math.max(0, ...S.devices.map((x) => x.row)), speed: 1, allow_control: 0, allow_view: 0, allow_clip: 1, allow_file: 1, blocked: 0, addr: '' };
        S.devices.push(d);
      }
      d.name = String(b.name || d.name || '裝置').slice(0, 60); d.platform = String(b.platform || d.platform || '').slice(0, 20); d.last_seen = now();
      save();
      return Object.assign({}, d);
    },
    device_update: (b) => {
      const d = dev(b.device_id);
      if (b.remove) S.devices = S.devices.filter((x) => x !== d);
      else { for (const k of ['allow_clip', 'allow_file', 'blocked']) if (k in b) d[k] = b[k] ? 1 : 0; if ('alias' in b) d.alias = String(b.alias).trim().slice(0, 60); }
      save(); changed();
      return S.devices.map((x) => Object.assign({}, x));
    },
    arrange: (b) => { for (const c of b.cells || []) Object.assign(dev(c.id), { col: c.col, row: c.row }); save(); return S.devices; },
    pref: (b) => { if (b) { Object.assign(S.pref, b); save(); } return S.pref; },
    stats: () => {
      const u = S.usage.filter(today), t = S.transfers.filter(today);
      return { switch: u.length, minutes: Math.floor(u.reduce((a, x) => a + x.seconds, 0) / 60), files: t.filter((x) => x.kind === 'file').length, bytes: t.reduce((a, x) => a + x.size, 0), by_dev: [] };
    },
    transfers: () => S.transfers,
    m_transfer: (b) => { S.transfers.unshift({ at: now(), dir: b.dir, peer: b.peer || '', kind: b.kind || 'file', name: String(b.name || '').slice(0, 300), size: b.size || 0, status: b.status || 'ok' }); S.transfers.length = Math.min(S.transfers.length, 200); save(); return {}; },
    m_usage: (b) => { if (b.seconds > 0) { S.usage.unshift({ at: now(), seconds: Math.round(b.seconds), name: b.name }); S.usage.length = Math.min(S.usage.length, 300); save(); } return {}; },
    m_clip_text: async (b) => {
      const text = String(b.text || '');
      let done = false;
      if (document.hasFocus()) try { await navigator.clipboard.writeText(text); done = true; } catch (e) { /* 需要使用者按一下 */ }
      setClipIn({ kind: 'text', text, done });
      return {};
    },
    m_recv_begin: (b) => {
      const files = (b.files || []).map((f) => ({ rel: cleanRel(f.rel), size: f.size })), total = files.reduce((a, f) => a + f.size, 0);
      const held = W.files.reduce((a, r) => a + r.size, 0);
      if (total + held > MAX()) throw new Error('線上版一次最多收 ' + global.F.size(MAX()) + (held ? '（還有 ' + global.F.size(held) + ' 沒清除）' : '') + '，請改用電腦版');
      const id = 'r' + ++rid;
      inbox.set(id, { files, parts: files.map(() => []), got: files.map(() => 0), peer: b.peer, total });
      return { rid: id };
    },
    m_recv_end: (b) => {
      const r = inbox.get(b.rid);
      inbox.delete(b.rid);
      if (b.cancel || !r) return {};
      const files = r.files.map((f, i) => ({ rel: f.rel, blob: new Blob(r.parts[i], { type: MIME[(f.rel.split('.').pop() || '').toLowerCase()] || 'application/octet-stream' }) }));
      const top = r.files[0].rel.split('/')[0], name = files.length > 1 ? top + '（共 ' + files.length + ' 個檔案）' : base(r.files[0].rel);
      const one = { id: b.rid, name, top: top.replace(/\.[^.]*$/, '') || '收到的檔案', files, size: r.total, peer: r.peer, at: Date.now(), saved: false };
      W.files.unshift(one);
      A.m_transfer({ dir: 'in', peer: r.peer, kind: 'file', name, size: r.total });
      if (!P.touch) W.save(one.id).catch((e) => global.UI.toast(e.message, 'err'));                    // 電腦瀏覽器：直接下載；手機要使用者自己按
      P.fire({ t: 'files_in' });
      return { paths: [b.rid], name };
    },
    update_check: async () => {
      const r = await fetch('version.json?t=' + Date.now(), { cache: 'no-store' }).then((x) => x.json());
      const n = (v) => v.split('.').reduce((a, x) => a * 1000 + Number(x), 0);
      return { current: global.KM_VERSION, latest: n(r.version) <= n(global.KM_VERSION), info: { version: r.version, notes: r.notes || '' } };
    },
    /** 公用電腦用完：清掉這個瀏覽器裡的群組金鑰與紀錄 */
    wipe: () => { global.Net.stop(); localStorage.removeItem(KEY); Object.keys(localStorage).filter((k) => k.startsWith('km.')).forEach((k) => localStorage.removeItem(k)); W.files = []; return {}; },
  };
  W.A = A; P.load = load;                                            // 手機 App（native.js）會換掉其中幾項
  P.api = async (name, body) => { load(); if (!A[name]) throw new Error('這個版本沒有這項功能，請使用電腦版'); return A[name](body || {}); };
  P.get = async (name) => { load(); if (!A[name]) throw new Error('這個版本沒有這項功能，請使用電腦版'); return A[name](null); };

  // ---------------------------------------------------------------- 使用者按「貼上並送出」
  let cid = 0;
  /** 目前要送出的內容：和電腦版的剪貼簿通知同樣格式，之後都走同一套同步流程 */
  W.setClip = function (c) {
    if (c.files) c.size = c.files.reduce((a, f) => a + f.size, 0); else c.size = c.kind === 'text' ? c.text.length : c.blob.size;
    global.Net.lastClip = Object.assign({ t: 'clip', id: 'web' + ++cid }, c);
    global.Net.emit('clip', global.Net.lastClip);
    global.Net.clipSeen(c.kind, c);
    return global.Net.lastClip;
  };
  async function toPng(blob) {
    if (blob.type === 'image/png') return blob;
    const im = await createImageBitmap(blob), cv = document.createElement('canvas');
    cv.width = im.width; cv.height = im.height; cv.getContext('2d').drawImage(im, 0, 0);
    return new Promise((r) => cv.toBlob(r, 'image/png'));
  }
  /** 從貼上事件取內容；沒有可用內容回傳 null */
  W.fromPaste = async function (dt) {
    const text = dt.getData('text/plain'), fs = [...dt.files];
    if (text) return { kind: 'text', text };
    if (fs.length === 1 && /^image\//.test(fs[0].type) && /^image\.\w+$/i.test(fs[0].name)) return { kind: 'image', blob: await toPng(fs[0]) };
    if (fs.length) return { kind: 'file', files: fs.map((f) => Object.assign(global.Xfer.blobFile(f), { rel: f.name })) };
    return null;
  };
  /** 按按鈕讀剪貼簿（瀏覽器會問一次是否允許） */
  W.readClip = async function () {
    if (!navigator.clipboard || !(navigator.clipboard.read || navigator.clipboard.readText)) throw new Error('這個瀏覽器不能用按鈕讀取剪貼簿，請把內容貼到下面的格子');
    try {
      if (navigator.clipboard.read) {
        for (const it of await navigator.clipboard.read()) {
          const im = it.types.find((t) => t.startsWith('image/'));
          if (it.types.includes('text/plain')) { const text = await (await it.getType('text/plain')).text(); if (text) return { kind: 'text', text }; }
          if (im) return { kind: 'image', blob: await toPng(await it.getType(im)) };
        }
        return null;
      }
      const text = await navigator.clipboard.readText();
      return text ? { kind: 'text', text } : null;
    } catch (e) { throw new Error('瀏覽器沒有允許讀取剪貼簿，請把內容貼到下面的格子'); }
  };
  global.Web = W;
})(window);
