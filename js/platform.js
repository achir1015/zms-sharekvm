/**
 * 平台（Platform）：分辨「線上版」「電腦版」「手機 App」，並提供各自的連接層。
 * 電腦版網址帶 ?k=金鑰，由程式核心（Python＋內建 MariaDB）提供 /api/…（帳號、權限、裝置與螢幕排列、傳送紀錄）。
 * 即時事件（滑鼠鍵盤、剪貼簿通知）走 WebSocket /ws：P.wsSend／P.onHost。
 * 線上版（沒有 ?k=）：由 local.js 在瀏覽器裡提供同樣的 P.api／P.get；網頁不能接管系統滑鼠，但可以「看畫面並操作」電腦（同一套連線引擎 net.js）。
 */
(function (global) {
  'use strict';

  const qs = new URLSearchParams(location.search);
  const KEY = qs.get('k') || sessionStorage.getItem('km_k') || '';
  if (KEY) sessionStorage.setItem('km_k', KEY);

  const P = {
    desktop: !!KEY,
    key: KEY,
    sid: sessionStorage.getItem('km_sid') || '',
    user: null,        // 登入的使用者 { uid, name, is_admin, perms }
    state: null,       // /api/state
    onLoggedOut: null,
  };

  P.setSession = (s) => { P.sid = s || ''; if (s) sessionStorage.setItem('km_sid', s); else sessionStorage.removeItem('km_sid'); };

  async function req(name, opts, q) {
    const url = '/api/' + name + '?k=' + encodeURIComponent(KEY) + (q || '');
    let r;
    try {
      r = await fetch(url, Object.assign({ headers: { 'X-Session': P.sid } }, opts));
    } catch (e) {
      throw new Error('無法連到程式核心（可能已關閉），請重新開啟程式');
    }
    let j = null;
    try { j = await r.json(); } catch (e) { /* 非 JSON */ }
    if (!r.ok || !j || j.ok === false) {
      const msg = (j && j.error) || ('錯誤 ' + r.status);
      if (r.status === 401 && P.onLoggedOut) P.onLoggedOut();
      throw new Error(msg);
    }
    return j.data;
  }
  P.api = (name, body) => req(name, { method: 'POST', body: JSON.stringify(body || {}), headers: { 'X-Session': P.sid, 'Content-Type': 'application/json' } });
  P.get = (name, params) => req(name, { method: 'GET' }, params ? '&' + new URLSearchParams(params).toString() : '');
  P.url = (path, q) => path + '?' + new URLSearchParams(Object.assign({ k: KEY }, q || {})).toString();

  const post = (path, q, body) => fetch(P.url(path, q), { method: 'POST', body }).then((x) => x.json()).then((r) => { if (!r.ok) throw new Error(r.error); });
  /** 收檔：寫入一段；收圖片：放進剪貼簿 */
  P.putChunk = (rid, i, off, body) => post('/recv', { rid, i, off }, body);
  P.putClipImage = (blob) => post('/clip-image', {}, blob);

  // ---------------------------------------------------------------- 即時通道
  const hostFns = new Set();
  let ws = null, tries = 0;
  P.onHost = (fn) => { hostFns.add(fn); return () => hostFns.delete(fn); };
  const fire = (m) => hostFns.forEach((fn) => { try { fn(m); } catch (e) { console.error(e); } });
  P.fire = fire;
  P.wsOpen = () => !!ws && ws.readyState === 1;
  P.wsSend = (m) => { if (P.wsOpen()) ws.send(JSON.stringify(m)); };
  P.wsStart = () => {
    if (!P.desktop) return;
    ws = new WebSocket('ws://' + location.host + P.url('/ws'));
    ws.binaryType = 'arraybuffer';
    ws.onmessage = (e) => fire(typeof e.data === 'string' ? JSON.parse(e.data) : { t: 'bin', data: e.data });
    ws.onopen = () => { tries = 0; fire({ t: 'ws', on: true }); };
    ws.onclose = () => { fire({ t: 'ws', on: false }); setTimeout(P.wsStart, Math.min(8000, 500 * 2 ** tries++)); };
  };

  /** 權限：線上版沒有帳號，一律可用；電腦版依使用者等級（0 無、1 查詢、2 維護） */
  P.level = (func) => {
    if (!P.desktop) return 2;
    if (!P.user) return 0;
    if (P.user.is_admin) return 2;
    return Number((P.user.perms || {})[func] || 0);
  };
  P.can = (func, lvl = 1) => P.level(func) >= lvl;
  P.need = (func, lvl, what) => {
    if (!P.can(func, lvl)) throw new Error(`您沒有「${what || func}」的權限，請洽系統管理員`);
  };

  // 手機 App 外殼：iPhone／iPad（window.ZMSIOS，由 App 注入）、Android（window.ZMSAndroid）
  P.ios = !!global.ZMSIOS;
  P.android = !!global.ZMSAndroid;
  P.mobileApp = P.ios || P.android;
  P.web = !P.desktop && !P.mobileApp;

  /** 用手指操作的裝置（iPad 會自稱 Mac，用觸控點數分辨） */
  P.touch = P.mobileApp || !P.desktop && navigator.maxTouchPoints > 0 && matchMedia('(pointer: coarse)').matches;
  /** 線上版接的是一般（Windows 配置）鍵盤：讓 Mac 知道要套用 Windows 的中英文切換習慣 */
  P.kb = () => (P.desktop ? '' : !P.touch && !P.macKb() ? 'Windows' : '');
  /** 這台接的是 Apple 鍵盤（線上版在 Mac 瀏覽器、iPad 外接鍵盤也算） */
  P.macKb = () => P.isMac() || (!P.desktop && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent));

  P.isMac = () => !!(P.desktop && P.state && P.state.mac);

  /** 快速鍵的寫法：Mac 顯示 ⌃⌥⌘ */
  P.hk = (s) => (P.macKb() ? s.replace(/Ctrl＋Alt＋Home/g, '⌃⌥Esc').replace(/Ctrl＋Alt＋/g, '⌃⌥').replace(/Home 緊急返回/g, 'Esc 緊急返回').replace(/Ctrl＋/g, '⌘') : s);

  /** 這台裝置的平台名稱 */
  P.platformName = () => {
    if (!P.desktop) {
      const u = navigator.userAgent;
      if (/iPhone|iPod/.test(u)) return 'iPhone';
      if (/iPad/.test(u) || (navigator.maxTouchPoints > 1 && /Mac/.test(u))) return 'iPad';
      return P.android || /Android/.test(u) ? 'Android' : '線上版';
    }
    return /Mac/.test(navigator.platform || navigator.userAgent) ? 'Mac' : 'Windows';
  };
  /** 開外部網址（手機 App 交給系統瀏覽器） */
  P.openUrl = (url) => {
    if (P.desktop) return P.api('native', { what: 'open_url', url }).catch(() => global.open(url, '_blank'));
    if (P.android && global.ZMSAndroid.openUrl) return global.ZMSAndroid.openUrl(url);
    if (P.ios && global.ZMSIOS.openUrl) return global.ZMSIOS.openUrl(url);
    return global.open(url, '_blank', 'noopener');
  };

  /** 電腦版：選檔（多選）→ 路徑清單；kind：any、image、backup */
  P.pickFiles = async (kind = 'any', multiple = true) => (P.desktop ? (await P.api('native', { what: 'pick_file', kind, multiple })) || [] : []);
  P.pickFolder = async (start) => (P.desktop ? (await P.api('native', { what: 'pick_folder', start: start || '' })) || '' : '');
  P.reveal = (path) => P.api('native', { what: 'reveal', path }).catch((e) => global.UI.toast(e.message, 'err'));
  P.openPath = (path) => P.api('native', { what: 'open_path', path }).catch((e) => global.UI.toast(e.message, 'err'));

  // 下面三個只有手機 App 做得到（native.js 換成原生的），瀏覽器盡量做
  P.haptic = () => { if (navigator.vibrate) navigator.vibrate(25); };
  P.awake = null;
  P.fullscreen = null;

  global.Platform = P;
})(window);
