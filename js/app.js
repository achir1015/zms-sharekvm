/* 主程式：登入、上方分頁、檔案拖放、版本更新提示。連線引擎在 net.js。 */
(function (global) {
  'use strict';
  const { $, h } = global.UI;
  const P = global.Platform;

  const App = { pages: {}, cur: null, curName: '' };
  const TABS = [
    ['home', '🏠 主控台', 'KVM'], ['devices', '🔗 配對裝置', 'DEV'], ['view', '👁 看畫面', 'SCR'], ['files', '📁 剪貼簿與傳檔', 'XFER'],
    ['practice', '🎮 練習場', null], ['admin', '⚙️ 系統', null],
  ];
  if (!P.desktop) TABS.splice(1, 2, TABS[2], TABS[1]);                  // 線上版最常用的是看畫面，排前面

  App.register = (name, page) => { App.pages[name] = page; };

  App.go = async function (name, arg) {
    if (App.cur && App.cur.leave) { try { App.cur.leave(); } catch (e) { /* 離開頁面時的清理錯誤不影響切換 */ } }
    const page = App.pages[name] || App.pages.home;
    App.cur = page; App.curName = name;
    document.body.dataset.page = name;
    global.UI.$$('#tabs button').forEach((b) => { b.classList.toggle('on', b.dataset.p === name); if (b.dataset.p === name) b.scrollIntoView({ block: 'nearest', inline: 'nearest' }); });
    const main = $('#main');
    main.innerHTML = '';
    main.scrollTop = 0;
    try { await page.render(main, arg); } catch (e) { console.error(e); main.append(h('div', { class: 'card err' }, '畫面載入失敗：' + e.message)); }
    if (location.hash.slice(1) !== name) history.replaceState(null, '', '#' + name);
  };

  function buildTabs() {
    const nav = $('#tabs');
    nav.innerHTML = '';
    for (const [p, label, func] of TABS) {
      if (func && !P.can(func, 1)) continue;
      nav.append(h('button', { 'data-p': p, onclick: () => App.go(p) }, label));
    }
    const u = $('#btnUser');
    if (P.desktop && P.user) {
      u.innerHTML = ''; u.append('👤', h('span', { class: 'lbl' }, ' ' + P.user.name));
      u.onclick = () => global.UI.menu(u, [
        { text: '修改密碼', run: changePw },
        { text: '登出', run: () => logout(false) },
        { text: '登出並取消「記住我」', run: () => logout(true) },
      ]);
    } else {
      u.title = '這台裝置的設定';
      u.innerHTML = P.touch ? '📱<span class="lbl"> ' + (P.platformName() === 'iPad' ? 'iPad' : '手機版') + '</span>' : '🌐<span class="lbl"> 線上版</span>';
      u.onclick = () => App.go('admin');
    }
    $('#syncBadge').onclick = () => App.go('home');
  }

  async function changePw() {
    const o = h('input', { type: 'password', placeholder: '舊密碼' }), n = h('input', { type: 'password', placeholder: '新密碼（至少 6 個字）' });
    global.UI.dialog({ title: '修改密碼', body: h('div', { class: 'form' }, o, n), buttons: [{ text: '取消' }, { text: '儲存', cls: 'primary', onclick: async () => {
      try { await P.api('password', { old: o.value, new: n.value }); global.UI.toast('密碼已更新', 'ok'); } catch (e) { global.UI.toast(e.message, 'err'); return false; }
    } }] });
  }
  async function logout(forget) {
    await P.api('logout', { forget }).catch(() => 0);
    P.setSession(''); P.user = null;
    sessionStorage.setItem('km_noauto', '1');
    location.reload();
  }

  // ---------------------------------------------------------------- 電腦版：等資料庫、建立管理員、登入
  async function waitReady() {
    const msg = $('#splashMsg');
    for (let i = 0; i < 400; i++) {
      try {
        const st = await P.get('state');
        P.state = st;
        if (st.error) { msg.textContent = st.error; return null; }
        if (st.ready) return st;
        msg.textContent = i > 6 ? '第一次使用要建立資料庫，大約 20～30 秒，請稍候…' : '資料庫啟動中…';
      } catch (e) { msg.textContent = e.message; }
      await new Promise((r) => setTimeout(r, 600));
    }
    return null;
  }
  function loginDialog(st) {
    return new Promise((resolve) => {
      const setup = !st.has_users;
      const uid = h('input', { placeholder: '帳號', value: setup ? 'admin' : (st.last_user || '') });
      const name = h('input', { placeholder: '姓名' });
      const pw = h('input', { type: 'password', placeholder: setup ? '密碼（至少 6 個字）' : '密碼' });
      const rem = h('input', { type: 'checkbox', checked: true });
      const err = h('div', { class: 'err-msg' });
      const go = async () => {
        try {
          const r = await P.api(setup ? 'setup' : 'login', { uid: uid.value, name: name.value || uid.value, pw: pw.value, remember: rem.checked });
          P.setSession(r.session); P.user = r.user; sessionStorage.removeItem('km_noauto'); close(); resolve(r.user);
        } catch (e) { err.textContent = e.message; }
      };
      pw.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
      const body = h('div', { class: 'form login' },
        h('div', { class: 'login-logo' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('div', {}, h('b', {}, '資料助秘共用鍵盤滑鼠螢幕工具'), h('small', {}, 'v' + global.KM_VERSION))),
        setup ? h('p', { class: 'hint' }, '第一次使用：請建立系統管理員帳號。之後可以在「系統」新增同事的帳號與權限，或一鍵建立「虛擬範例」練習。') : null,
        uid, setup ? name : null, pw,
        h('label', { class: 'small' }, rem, ' 這台電腦記住我（下次打開不用再輸入密碼）'), err,
        !setup ? h('p', { class: 'hint small' }, '想先試用？請管理員在「系統 → 虛擬範例」建立範例帳號（demo_user／demo123）。') : null);
      const close = global.UI.dialog({ title: setup ? '建立系統管理員' : '登入', body, modal: true, width: '440px', buttons: [{ text: setup ? '建立並登入' : '登入', cls: 'primary', onclick: () => { go(); return false; } }] });
      setTimeout(() => (setup || uid.value ? pw : uid).focus(), 60);
    });
  }

  App.start = async function () {
    document.title = '資料助秘共用鍵盤滑鼠螢幕工具';
    document.body.classList.toggle('app', P.mobileApp);
    if (!P.desktop) { await startWeb(); return; }
    const st = await waitReady();
    if (!st) return;
    P.state = st;
    // 連線引擎不等登入：開機自動啟動、還沒登入時，自己的其他裝置也要能操作這台
    global.Net.start().catch((e) => global.UI.toast(e.message, 'err'));
    if (st.user && P.sid) P.user = st.user;
    else {
      let ok = false;
      if (st.remember_user && !sessionStorage.getItem('km_noauto')) {
        try { const r = await P.api('login_auto'); P.setSession(r.session); P.user = r.user; ok = true; } catch (e) { /* 改用輸入密碼 */ }
      }
      if (!ok) await loginDialog(st);
    }
    P.state = await P.get('state');
    P.onLoggedOut = () => { global.UI.toast('登入已過期，請重新登入', 'err'); setTimeout(() => location.reload(), 1500); };
    await open();
  };

  async function open() {
    $('#splash').remove();
    buildTabs();
    global.Net.on((t, d) => { if (['peers', 'active', 'config', 'state'].includes(t)) badge(); if (t === 'toast') global.UI.toast(d, 'err'); });
    badge();
    const first = (location.hash.slice(1) || 'home').split('/')[0];
    await App.go(App.pages[first] ? first : 'home');
    window.addEventListener('hashchange', () => {
      const n = (location.hash.slice(1) || 'home').split('/')[0];
      if (n !== App.curName && App.pages[n]) App.go(n);
    });
    setTimeout(() => App.checkUpdate(), 3000);
    setTimeout(() => global.Guide && global.Guide.autoStart(), 1200);
  }

  // ---------------------------------------------------------------- 線上版：不用登入，資料在這個瀏覽器
  async function startWeb() {
    const msg = $('#splashMsg');
    if (!global.isSecureContext || !global.RTCPeerConnection || !(global.crypto && crypto.subtle)) { msg.textContent = '這個瀏覽器不支援加密連線，請用最新版的 Chrome、Edge、Safari 或 Firefox，並從 https 網址開啟。'; return; }
    await oneTab();
    try { await global.Net.start(); } catch (e) { msg.textContent = e.message; return; }
    if ('serviceWorker' in navigator && !P.mobileApp) navigator.serviceWorker.register('sw.js').catch(() => 0);
    addEventListener('focus', () => { const c = global.Web.clipIn; if (c && !c.done) setTimeout(() => global.Web.takeClip().catch(() => 0), 200); });      // 切回網頁時，把剛才收到的內容放進剪貼簿
    await open();
    if (P.mobileApp) global.__zmsActive();
  }
  /** 同一個瀏覽器只能有一個分頁連線（共用同一個裝置代號，兩個分頁會互相把對方踢下線） */
  function oneTab() {
    if (!navigator.locks) return Promise.resolve();
    return new Promise((go) => {
      const hold = (steal) => navigator.locks.request('km-tab', steal ? { steal: true } : { ifAvailable: true }, (lock) => {
        if (!lock) {
          const box = $('#splash');
          box.append(h('button', { class: 'primary big', onclick: () => { box.querySelectorAll('button').forEach((b) => b.remove()); hold(true); } }, '改用這個分頁'));
          $('#splashMsg').textContent = '已經在另一個分頁開啟了';
          return null;
        }
        go();
        return new Promise(() => 0);
      }).catch(() => { global.Net.stop(); document.body.innerHTML = ''; document.body.append(h('div', { class: 'empty' }, h('div', { class: 'big' }, '🗂'), h('p', {}, '已改用另一個分頁'), h('button', { onclick: () => location.reload() }, '回到這裡使用'))); });
      hold(false);
    });
  }
  /** 加到主畫面：Android、電腦的 Chrome／Edge 可以直接安裝，iPhone／iPad 要從分享選單加入 */
  let ask = null;
  addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); ask = e; });
  App.install = async function () {
    if (ask) { ask.prompt(); ask = null; return; }
    const ios = /iPhone|iPad/.test(P.platformName());
    global.UI.alert(ios ? '用 Safari 開啟這個網頁，按「分享」按鈕，再選「加入主畫面」。之後點主畫面上的圖示就能使用。' : '打開瀏覽器右上角的選單，選「安裝應用程式」或「加到主畫面」。如果沒有這個選項，表示已經安裝過，或這個瀏覽器不支援。', '加到主畫面');
  };

  /** 讓一個元素可以放檔案；ok()：目前收不收 */
  App.dropTarget = function (el, ok, onFiles) {
    let n = 0;
    const has = (e) => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
    el.addEventListener('dragenter', (e) => { if (!has(e)) return; e.preventDefault(); n++; if (ok()) el.classList.add('over'); });
    el.addEventListener('dragover', (e) => { if (!has(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = ok() ? 'copy' : 'none'; });
    el.addEventListener('dragleave', () => { n = Math.max(0, n - 1); if (!n) el.classList.remove('over'); });
    el.addEventListener('drop', async (e) => {
      if (!has(e)) return;
      e.preventDefault(); n = 0; el.classList.remove('over');
      if (!ok()) return;
      try { onFiles(await global.Xfer.fromDrop(e.dataTransfer)); } catch (x) { global.UI.toast(x.message, 'err'); }
    });
  };
  // 檔案放到視窗其他地方時，不要讓瀏覽器打開它
  ['dragover', 'drop'].forEach((t) => addEventListener(t, (e) => e.preventDefault()));

  /** Mac 的系統權限：沒開就在畫面上一步一步引導（開關一定要使用者自己按） */
  App.macPerm = function (box, always) {
    const p = P.isMac() && global.Net.cfg && global.Net.cfg.perm;
    box.innerHTML = '';
    if (!p || (p.ax && p.screen && !always)) return;
    const ask = (what) => async () => { try { await P.api('mac_perm', { what }); } catch (e) { global.UI.toast(e.message, 'err'); } };
    const line = (ok, t, d, what) => h('div', { class: 'set' }, h('span', {}, (ok ? '✅ ' : '⚠️ ') + t, h('small', {}, d)), ok ? h('span', { class: 'pill ok' }, '已開啟') : h('button', { class: 'primary', onclick: ask(what) }, '去開啟'));
    box.append(h('div', { class: 'card', id: 'macPerm' }, h('h2', {}, '🔐 Mac 權限'),
      line(p.ax, '輔助使用', '共用鍵盤滑鼠要用。在清單找到「資料助秘共用鍵盤滑鼠螢幕工具」，打開右邊的開關', 'ax'),
      line(p.screen, '螢幕與系統錄音', '讓別台看這台的畫面要用。打開後要重新啟動本程式', 'screen'),
      p.screen ? null : h('div', { class: 'acts' }, h('button', { onclick: async () => { try { await P.api('relaunch'); } catch (e) { global.UI.toast(e.message, 'err'); } } }, '已經打開了，重新啟動本程式'))));
  };

  function badge() {
    const N = global.Net, el = $('#syncBadge');
    if (!el || !N.cfg) return;
    const n = N.list().filter((d) => d.online && !d.virtual).length;
    el.querySelector('.dot').className = 'dot ' + (n ? 'ok' : N.cfg.group ? 'warn' : '');
    el.querySelector('span').textContent = N.active ? '正在操作：' + N.nameOf(N.active) : n ? n + ' 台在線上' : N.cfg.group ? '等待裝置上線' : '未配對';
  }

  /** 版本更新：問程式核心（GitHub Releases） */
  App.checkUpdate = async function (manual) {
    try {
      let info = null;
      const r = await P.get('update_check', manual ? null : { auto: 1 });
      if (!P.desktop) {
        if (!r.latest && P.mobileApp) global.UI.dialog({ title: '🎉 有新版本 ' + r.info.version, body: h('p', {}, '到安裝頁按「安裝」就會更新，配對與設定都會保留。'), buttons: [{ text: '稍後' }, { text: '前往安裝頁', cls: 'primary', onclick: () => P.openUrl(r.info.page) }] });
        else if (!r.latest) global.UI.dialog({ title: '🎉 有新版本 ' + r.info.version, body: h('p', {}, '重新載入就會換成新版，配對與設定都會保留。'), buttons: [{ text: '稍後' }, { text: '重新載入', cls: 'primary', onclick: () => location.reload() }] });
        else if (manual) global.UI.toast('已經是最新版（' + r.current + '）', 'ok');
        return;
      }
      if (!r.latest && r.info) info = { version: r.info.version, notes: r.info.notes, install: P.can('SYS', 2) && !!r.info.name, page: r.info.page };
      else if (manual) global.UI.toast(r.note || '已經是最新版（' + r.current + '）', 'ok');
      if (info) showUpdate(info);
    } catch (e) { if (manual) global.UI.toast('無法檢查更新：' + e.message, 'err'); }
  };
  function showUpdate(info) {
    const btns = [{ text: '稍後' }];
    if (info.install) btns.push({ text: '下載並安裝', cls: 'primary', onclick: async () => {
      global.UI.toast('下載中，完成後會自動關閉並安裝新版…', 'ok');
      try { await P.api('update_install'); } catch (e) { global.UI.toast(e.message, 'err'); }
    } });
    else if (info.page) btns.push({ text: '前往下載', cls: 'primary', onclick: () => P.openUrl(info.page) });
    global.UI.dialog({ title: '🎉 有新版本 ' + info.version, body: h('div', {}, h('p', {}, '目前版本 ' + global.KM_VERSION + '，可以更新到 ' + info.version + '。'), h('pre', { class: 'notes' }, (info.notes || '').slice(0, 1500))), buttons: btns });
  }

  global.App = App;
})(window);
