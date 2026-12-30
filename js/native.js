/**
 * iPhone／iPad App（之後的 Android App 也用這份）：畫面和線上版相同，這裡把瀏覽器做不到的換成 App 的原生功能。
 *  - 剪貼簿：電腦複製的內容直接放進手機，不用再按一次；按「貼上」「送剪貼簿」直接讀，不用貼到格子裡
 *  - 收到的檔案：一段一段寫進手機的儲存空間（「檔案」App 看得到），關掉 App 也還在
 *  - 在照片、檔案、LINE 等 App 按「分享」選這個 App，就能把檔案傳到電腦
 *  - 操作電腦時螢幕不變暗、按右鍵震一下、全螢幕隱藏狀態列；切回來時檢查連線
 */
(function (global) {
  'use strict';
  const P = global.Platform, W = global.Web;
  if (!P.mobileApp) return;
  const UI = global.UI, h = UI.h, A = W.A, SITE = 'https://achir1015.github.io/zms-sharekvm/';
  const call = P.native = (cmd, ...a) => global.ZMSIOS.call(cmd, ...a).catch((e) => { throw new Error(String((e && e.message) || e)); });
  const url = (path, q) => path + '?' + new URLSearchParams(Object.assign({ k: global.ZMSIOS.key }, q)).toString();
  const quiet = (p) => p.catch((e) => console.warn(e));

  P.haptic = () => quiet(call('haptic'));
  P.awake = (on) => quiet(call('awake', !!on));
  P.fullscreen = (on) => quiet(call('full', !!on));

  // ---------------------------------------------------------------- 剪貼簿
  const b64 = (blob) => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result.split(',')[1]); r.onerror = () => rej(new Error('讀不到圖片')); r.readAsDataURL(blob); });
  const put = async (c) => { const r = c.kind === 'text' ? await call('clip_write_text', c.text) : await call('clip_write_image', await b64(c.blob)); if (r.status !== 'ok') throw new Error(r.message); own = r.count; };
  let own = -1;                                       // 自己放進剪貼簿的那一次，不要再當成「使用者剛複製的」
  W.copyText = (text) => put({ kind: 'text', text });
  W.takeClip = async () => { const c = W.clipIn; if (!c) return; await put(c); c.done = true; P.fire({ t: 'clip_in' }); };
  /** 收到對方的剪貼簿：App 在前景就直接放進去；在背景時等回來再放 */
  async function gotClip(c) {
    W.clipIn = Object.assign({ at: Date.now(), done: false }, c);
    if (!document.hidden) try { await put(c); W.clipIn.done = true; } catch (e) { console.warn(e); }
    P.fire({ t: 'clip_in' });
  }
  A.m_clip_text = async (b) => { await gotClip({ kind: 'text', text: String(b.text || '') }); return {}; };
  P.putClipImage = (blob) => gotClip({ kind: 'image', blob: blob.type ? blob : new Blob([blob], { type: 'image/png' }) });
  W.readClip = async () => {
    const r = await call('clip_read');
    if (r.kind === 'text') return r.text ? { kind: 'text', text: r.text } : null;
    if (r.kind !== 'image') { const i = await call('clip_info'); if (i.hasText || i.hasImage || i.hasURL) throw new Error('沒有取得貼上的許可。請到「設定 → App → 共用鍵鼠螢幕 → 從其他 App 貼上」選「允許」'); return null; }
    const s = atob(r.png), u = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    return { kind: 'image', blob: new Blob([u], { type: 'image/png' }) };
  };

  // ---------------------------------------------------------------- 收檔：直接寫進手機
  P.putChunk = async (id, i, off, body) => { const r = await fetch(url('/__recv', { id, i, off }), { method: 'POST', body }).then((x) => x.json()); if (!r.ok) throw new Error(r.error); };
  A.m_recv_begin = async (b) => ({ rid: (await call('recv_begin', (b.files || []).map((f) => ({ rel: f.rel, size: f.size })), b.peer || '')).id });
  A.m_recv_end = async (b) => {
    const r = await call('recv_end', b.rid, !!b.cancel);
    if (r.cancel) return {};
    W.files.unshift(Object.assign(r, { saved: true }));
    A.m_transfer({ dir: 'in', peer: r.peer, kind: 'file', name: r.name, size: r.size });
    P.fire({ t: 'files_in' });
    return { paths: [r.id], name: r.name };
  };
  W.loadFiles = async () => { W.files = (await call('recv_list')).map((r) => Object.assign(r, { saved: true })); P.fire({ t: 'files_in' }); };
  W.save = (id) => call('recv_share', id);
  W.open = (id) => call('recv_open', id);
  W.drop = async (id) => {
    const r = W.files.find((x) => x.id === id);
    if (!r || !(await UI.confirm('會從這台裝置刪除「' + r.name + '」，不能復原。電腦上的原檔不受影響。', '刪除', '刪除收到的檔案？'))) return;
    try { await call('recv_delete', id); await W.loadFiles(); } catch (e) { UI.toast(e.message, 'err'); }
  };
  W.download = (blob, name) => fetch(url('/__save', { name }), { method: 'POST', body: blob }).then((x) => x.json()).then((r) => { if (!r.ok) throw new Error('存不了檔案'); }).catch((e) => UI.toast(e.message, 'err'));

  // ---------------------------------------------------------------- 從其他 App 分享過來 → 選一台電腦傳過去
  const openFile = (f) => ({ rel: f.name, size: f.size, read: async (off, n) => { const r = await fetch(url('/__open', { id: f.id, off, n })); if (!r.ok) throw new Error('讀不到檔案 ' + f.name); return new Uint8Array(await r.arrayBuffer()); } });
  let asking = null, timer = 0;
  const busy = new Set();                              // 正在傳的，不要再問一次
  async function shared() {
    const N = global.Net, fs = (await call('open_list')).filter((f) => !busy.has(f.id));
    if (!fs.length || !N.cfg || document.getElementById('splash')) return;
    if (asking) asking();
    const box = h('div', { class: 'devs', id: 'shareTo' }), done = () => quiet(call('open_done', ...fs.map((f) => f.id)));
    const draw = () => {
      box.innerHTML = '';
      const l = N.list().filter((d) => d.online && d.can.file);
      if (!l.length) box.append(h('p', { class: 'hint' }, N.cfg.group ? '等待電腦上線…（請確認電腦已開機，程式正在執行）' : '還沒有配對電腦。請先到「配對裝置」配對，再分享一次。'));
      l.forEach((d) => box.append(h('button', { class: 'primary big', onclick: () => { fs.forEach((f) => busy.add(f.id)); asking(); UI.toast('開始傳給 ' + d.name, 'ok'); global.App.go('files'); global.Xfer.send(d.id, fs.map(openFile)).then(() => UI.toast('已傳給 ' + d.name, 'ok'), (e) => UI.toast(e.message, 'err')).finally(done); } }, (global.F.PLAT[d.platform] || '🖥') + ' ' + d.name)));
    };
    const off = N.on((t) => { if (t === 'peers') draw(); });
    const close = UI.dialog({ title: '📤 傳到哪一台？', body: h('div', {}, h('p', {}, fs.length > 1 ? fs.length + ' 個檔案，' + global.F.size(fs.reduce((a, f) => a + f.size, 0)) : fs[0].name + '（' + global.F.size(fs[0].size) + '）'), box), modal: true, buttons: [{ text: '取消', onclick: () => { asking = null; off(); done(); } }] });
    asking = () => { asking = null; off(); close(); };
    draw();
  }
  global.__zmsOpen = () => { clearTimeout(timer); timer = setTimeout(() => quiet(shared()), 400); };       // 一次分享好幾個檔案時會連續通知

  // ---------------------------------------------------------------- 切回 App
  global.__zmsActive = async () => {
    const c = W.clipIn;
    if (c && !c.done) quiet(W.takeClip());
    quiet(W.loadFiles());
    global.__zmsOpen();
    if (P.load) P.load();
    if (P.load && P.load().pref.autoclip && global.Net.cfg) {
      const i = await call('clip_info');
      if (i.count !== own && i.count !== P.load().pref.clipCount) {
        A.pref({ clipCount: i.count });
        if (global.Net.list().some((d) => d.online)) W.sendClip();
        else { const off = global.Net.on((t) => { if (t === 'peers' && global.Net.list().some((d) => d.online && d.can.clip)) { off(); W.sendClip(); } }); setTimeout(off, 15000); }
      }
    }
  };
  A.update_check = async () => {
    const t = await fetch(SITE + 'ios/manifest.plist?t=' + Date.now(), { cache: 'no-store' }).then((x) => { if (!x.ok) throw new Error('找不到安裝頁'); return x.text(); });
    const v = (t.match(/<key>bundle-version<\/key>\s*<string>([\d.]+)</) || [])[1] || global.KM_VERSION, n = (s) => s.split('.').reduce((a, x) => a * 1000 + Number(x), 0);
    return { current: global.KM_VERSION, latest: n(v) <= n(global.KM_VERSION), info: { version: v, notes: '', page: SITE + 'ios/' } };
  };
  quiet(W.loadFiles());
})(window);
