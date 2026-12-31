/* 系統：關於與更新、這台電腦的設定、連線、虛擬範例、使用者與權限、公司與備份、操作紀錄 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI, WEB = !P.desktop, SITE = 'https://achir1015.github.io/zms-sharekvm/';
  const STORE = () => !!(P.state && P.state.store);                  // Microsoft Store 版：更新、開機啟動由 Windows 管理

  const Page = {
    async render(main, arg) {
      this.main = main;
      const tabs = WEB ? [['about', '關於與更新'], ['web', '這台裝置'], ['net', '連線']] : [['about', '關於與更新'], ['machine', '這台電腦'], ['net', '連線']];
      if (!WEB && P.can('SYS', 2)) tabs.push(['demo', '虛擬範例']);
      if (!WEB && P.can('SYS', 1)) tabs.push(['users', '使用者與權限'], ['company', '公司與備份'], ['audit', '操作紀錄']);
      this.bar = h('div', { class: 'subtabs' }, tabs.map(([k, t]) => h('button', { 'data-s': k, onclick: () => this.show(k) }, t)));
      this.body = h('div');
      main.append(this.bar, this.body);
      this.show(tabs.some((t) => t[0] === arg) ? arg : 'about');
    },
    show(k) {
      UI.$$('button', this.bar).forEach((b) => b.classList.toggle('on', b.dataset.s === k));
      this.body.innerHTML = '';
      Promise.resolve(this[k]()).catch((e) => this.card('載入失敗', h('p', { class: 'err-msg' }, e.message)));
    },
    card(title, ...kids) { const c = h('div', { class: 'card' }, h('h2', {}, title), ...kids); this.body.append(c); return c; },

    about() {
      this.card('資料助秘共用鍵盤滑鼠螢幕工具',
        h('div', { class: 'about' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('div', {},
          h('p', {}, '版本 ', h('b', {}, global.KM_VERSION), P.mobileApp ? '　' + P.platformName() + ' App（資料只存在這台裝置）' : WEB ? '　線上版（資料只存在這個瀏覽器）' : P.isMac() ? '　Mac 版（內建 MariaDB 資料庫）' : '　Windows 11 電腦版（內建 MariaDB 資料庫）'),
          h('p', {}, '開發：吳玉柱 先生 與 Claude AI Opus 5.6'),
          h('p', { class: 'muted small' }, '功能設計參考 Deskflow、Mousehop、MyKVM、MotionDuo、Hopover 等工具的概念，全部重新撰寫。裝置之間以 WebRTC 點對點加密連線，配對伺服器只負責牽線、看不到內容；本程式不記錄您按了哪些鍵，也不儲存剪貼簿內容。教學語音以 IndexTTS 依真人聲音樣本產生。'),
          h('p', { class: 'muted small' }, '線上版、手機瀏覽器可以看電腦畫面並操作：', h('a', { href: SITE, onclick: (e) => { e.preventDefault(); P.openUrl(SITE); } }, SITE), '。iPhone、iPad 可以安裝 App：', h('a', { href: SITE + 'ios/', onclick: (e) => { e.preventDefault(); P.openUrl(SITE + 'ios/'); } }, SITE + 'ios/'), '。Android 手機、平板：', h('a', { href: SITE + 'android/', onclick: (e) => { e.preventDefault(); P.openUrl(SITE + 'android/'); } }, SITE + 'android/')))),
        h('div', { class: 'acts' },
          h('button', { class: 'primary', onclick: () => global.App.checkUpdate(true) }, '🔄 檢查更新'),
          P.mobileApp ? null : WEB ? h('button', { onclick: () => global.App.install() }, '📲 加到主畫面') : STORE() ? null : h('button', { onclick: async () => { try { await P.api('shortcut'); UI.toast('已在桌面建立捷徑', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '🖥 建立桌面捷徑'),
          h('button', { onclick: () => global.Guide.menu() }, '🔊 播放語音教學')));
      this.card('做不到的事', h('ul', {},
        WEB ? h('li', {}, (P.mobileApp ? '手機、平板不能把自己的滑鼠鍵盤分享給電腦，也不能' : '瀏覽器不能接管整台電腦的滑鼠鍵盤，也不能') + '被別台操作。推到螢幕邊緣就切換，要用 Windows 或 Mac 電腦版。') : null,
        WEB ? h('li', {}, (P.mobileApp ? 'App 要開著才連得上；' : '網頁要開著才連得上；') + '手機鎖定螢幕或切到別的 App 一陣子，連線會暫停，回來會自動重連。') : null,
        P.isMac() ? h('li', {}, 'Mac 的登入與鎖定畫面，系統不允許任何程式從遠端操作；正在輸入密碼時，這台 Mac 的鍵盤也暫時不能拿去操作別台。') : null,
        h('li', {}, 'Windows 的「使用者帳戶控制」確認畫面與鎖定畫面，系統不允許任何程式從遠端操作，請到那台按。'),
        h('li', {}, STORE() ? '別台操作這台時，不能操作「以系統管理員身分執行」的視窗，這是 Microsoft Store 版的限制。' : '以系統管理員身分執行的視窗，要在被操作的那台把本程式也用系統管理員身分重新啟動（系統 → 這台電腦）。'),
        STORE() ? h('li', {}, 'Microsoft Store 版移除程式時，Windows 會一併刪除帳號、配對與紀錄。移除前請先到「公司與備份」備份。') : null,
        h('li', {}, '兩邊的網路防火牆都很嚴時可能無法直接連線，需要自備 TURN 中繼伺服器（系統 → 連線）。')));
    },

    /** 儲存這台電腦的設定（只送有改的） */
    async save(patch) { try { await P.api('machine', patch); UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } },

    async machine() {
      const r = await P.get('machine'), m = r.machine;
      const can = (f) => P.can(f, 2);
      const ck = (k, f) => h('input', { type: 'checkbox', checked: !!m[k], disabled: !can(f), onchange: (e) => this.save({ [k]: e.target.checked }) });
      const pick = (k, f, xs) => h('select', { disabled: !can(f), onchange: (e) => this.save({ [k]: e.target.value }) }, xs.map(([v, t]) => h('option', { value: v, selected: m[k] === v }, t)));
      const num = (k, f, min, max) => h('input', { type: 'number', min, max, value: m[k], disabled: !can(f), onchange: (e) => this.save({ [k]: Math.max(min, Math.min(max, Number(e.target.value) || 0)) }) });
      const perm = h('div'); this.body.append(perm); global.App.macPerm(perm, true);
      const name = h('input', { value: m.name, maxlength: 40, disabled: !can('DEV'), onchange: (e) => this.save({ name: e.target.value.trim() }) });
      const row = (t, el, hint) => h('label', { class: 'set' }, h('span', {}, t, hint ? h('small', {}, hint) : null), el);
      this.card('這台電腦', row('裝置名稱', name, '其他裝置會看到這個名稱'),
        P.can('SYS', 2) && STORE() ? row('Windows 開機後自動啟動', h('button', { onclick: async () => { try { await P.api('autostart', { on: true }); } catch (e) { UI.toast(e.message, 'err'); } } }, '開啟 Windows 設定'), '在「啟動」清單打開或關閉「共用鍵盤滑鼠螢幕」') : P.can('SYS', 2) ? row(P.isMac() ? '登入 Mac 後自動啟動' : 'Windows 開機後自動啟動', h('input', { type: 'checkbox', checked: r.autostart, onchange: async (e) => { try { await P.api('autostart', { on: e.target.checked }); UI.toast('已儲存', 'ok'); } catch (x) { UI.toast(x.message, 'err'); e.target.checked = !e.target.checked; } } }), '縮小啟動，不用登入本程式就能被自己的裝置操作') : null,
        STORE() ? null : row('自動檢查新版本', ck('auto_update', 'SYS'), '打開程式時向 GitHub 查詢；關掉後只有按「檢查更新」才會連線'),
        row('允許別台操作這台', ck('allow_control', 'DEV'), '關掉後所有裝置都不能操作；個別裝置在「配對裝置」設定'),
        row('允許別台看這台的畫面', ck('allow_view', 'SCR')),
        P.can('SYS', 2) && !P.isMac() && !STORE() ? row('系統管理員身分', r.elevated ? h('span', { class: 'pill ok' }, '目前就是') : h('button', { onclick: async () => { if (await UI.confirm('重新啟動後，別台也能操作這台「以系統管理員身分執行」的視窗。Windows 會再跳出一次確認。', '重新啟動')) { try { await P.api('elevate'); } catch (e) { UI.toast(e.message, 'err'); } } } }, '以系統管理員身分重新啟動'), '要操作系統管理員視窗時才需要') : null);
      this.card('滑鼠切換', row('滑鼠移到螢幕邊緣就切換', ck('edge', 'KVM'), '關掉後只用快速鍵與按鈕'),
        row('在邊緣停留多久才切換（毫秒）', num('edge_delay', 'KVM', 0, 2000), '常常不小心切過去就調大一點'),
        row('要同時按住按鍵才切換', pick('edge_key', 'KVM', P.isMac() ? [['', '不用'], ['ctrl', '⌃ Control'], ['shift', '⇧ Shift'], ['alt', '⌥ Option'], ['meta', '⌘ Command']] : [['', '不用'], ['ctrl', 'Ctrl'], ['shift', 'Shift'], ['alt', 'Alt']])),
        row('角落不切換的範圍（點）', num('corner', 'KVM', 0, 300), '避免點「關閉」或「開始」時切過去'),
        row('使用快速鍵', ck('hotkeys', 'KVM'), P.hk('Ctrl＋Alt＋1 回到這台、2～9 切到各台、L 鎖定、0 打開切換選單、Home 緊急返回')),
        row('切換列（下拉選另一台）', pick('bar', 'KVM', [['top', '螢幕上緣'], ['bottom', '螢幕下緣'], ['off', '不使用']]), '滑鼠停在螢幕邊緣的正中間，就會出現；那一側有排別的裝置時，會自動換到另一側'),
        P.isMac() ? row('和 Windows 之間對調 Ctrl 與 ⌘', ck('mac_keys', 'KVM'), '開啟時：用這台按 ⌘C，Windows 收到 Ctrl＋C；用 Windows 按 Ctrl＋C，這台收到 ⌘C') : null,
        row('切換時顯示提示', ck('tip', 'KVM')), row('拖檔案到邊緣時出現放置區', ck('drop', 'KVM')));
      this.card('看畫面、剪貼簿與收檔', row('看畫面的畫質', pick('quality', 'SCR', [['auto', '自動'], ['sharp', '清晰（看文字）'], ['smooth', '順暢（看影片）'], ['save', '省流量']])),
        row('剪貼簿自動同步的大小上限（MB）', num('clip_max_mb', 'XFER', 1, 500), '超過的圖片或檔案不會自動同步，可以用傳檔'),
        row('收到的檔案放在', h('div', { class: 'row-flex' }, h('small', {}, r.recv_dir), h('button', { class: 'small', disabled: !can('XFER'), onclick: async () => { try { const p = await P.pickFolder(r.recv_dir); if (p) { await this.save({ recv_dir: p }); this.show('machine'); } } catch (e) { UI.toast(e.message, 'err'); } } }, '變更'))));
    },


    /** 線上版：這台裝置（瀏覽器）的設定 */
    async web() {
      const m = (await P.get('machine')).machine;
      const row = (t, el, hint) => h('label', { class: 'set' }, h('span', {}, t, hint ? h('small', {}, hint) : null), el);
      const pick = (k, xs) => h('select', { onchange: (e) => this.save({ [k]: e.target.value }) }, xs.map(([v, t]) => h('option', { value: v, selected: m[k] === v }, t)));
      this.card(P.touch ? '這支手機或平板' : '這個瀏覽器', row('裝置名稱', h('input', { value: m.name, maxlength: 40, onchange: (e) => this.save({ name: e.target.value.trim() }) }), '其他裝置會看到這個名稱'),
        row('看畫面的畫質', pick('quality', [['auto', '自動'], ['sharp', '清晰（看文字）'], ['smooth', '順暢（看影片）'], ['save', '省流量（行動網路）']])),
        P.touch ? row('手指操作方式', pick('touch', [['direct', '直接點'], ['pad', '像觸控板一樣移動游標']])) : null,
        row('剪貼簿', pick('clip', [['auto', '接收電腦複製的內容'], ['off', '不同步']])),
        row(P.macKb() ? '操作 Windows 時對調 Ctrl 與 ⌘' : '操作 Mac 時對調 Ctrl 與 ⌘', h('input', { type: 'checkbox', checked: m.mac_keys, onchange: (e) => this.save({ mac_keys: e.target.checked }) }), P.macKb() ? '開啟時：按 ⌘C，Windows 收到 Ctrl＋C' : '開啟時：按 Ctrl＋C，Mac 收到 ⌘C'));
      const here = P.mobileApp ? '這台裝置' : '這個瀏覽器';
      if (P.mobileApp) this.card('App 功能', row('切回 App 時，自動送出剛複製的內容', h('input', { type: 'checkbox', checked: !!(await P.get('pref')).autoclip, onchange: async (e) => { await P.api('pref', { autoclip: e.target.checked }); UI.toast('已儲存', 'ok'); } }), '開啟後，在別的 App 複製的文字、圖片會送到所有在線上的電腦，包含複製的密碼' + (P.android ? '（密碼管理 App 標記為敏感的除外）' : '')),
        P.android ? null : h('p', { class: 'hint small' }, '每次都跳出「允許貼上」？到「設定 → App → 共用鍵鼠螢幕 → 從其他 App 貼上」選「允許」。'));
      this.card('清除' + here + '的資料', h('p', { class: 'hint' }, (P.mobileApp ? '裝置要給別人使用時，請清除。' : '在別人或公用的電腦上用完，請清除。') + '清除後' + here + '不能再連到您的電腦，要重新配對。'),
        h('div', { class: 'acts' }, h('button', { class: 'danger', id: 'webWipe', onclick: async () => { if (await UI.confirm(P.mobileApp ? '會移除配對、設定與紀錄，不能復原。收到的檔案會留在' + (P.android ? '「下載」資料夾。' : '「檔案」App。') : '會移除配對、設定、紀錄，以及還沒儲存的檔案，不能復原。', '清除', '清除' + here + '的資料？')) { await P.api('wipe'); location.replace(location.pathname); } } }, '🧹 清除資料')));
    },

    async net() {
      const { machine: m } = await P.get('machine');
      const ro = !P.can('DEV', 2);
      const f = (v, ph, type) => h('input', { value: v || '', placeholder: ph, type: type || 'text', disabled: ro, autocomplete: 'off' });
      const broker = f(m.broker, '空白＝公用伺服器'), tu = f(m.turn_url, '例如 turn:turn.example.com:3478'), us = f(m.turn_user, '帳號'), pw = f('', m.has_turn_pw ? '已設定（要更換才輸入）' : '密碼', 'password'), port = f(m.direct_port, '48122', 'number');
      this.card('連線（進階）', h('p', { class: 'hint' }, '一般不用改。跨網段會自動打通；只有連不上，或公司不允許用外部伺服器時才需要設定。'),
        h('div', { class: 'form' }, h('label', {}, '自架配對伺服器（PeerServer 或 MQTT，只負責牽線，看不到內容；每台都要填一樣的' + (WEB ? '；必須是 wss:// 開頭' : '') + '） ', broker), h('h3', {}, 'TURN 中繼（兩邊防火牆都擋住直連時）'), h('label', {}, '網址 ', tu), h('label', {}, '帳號 ', us), h('label', {}, '密碼 ', pw),
          h('p', { class: 'hint small' }, '兩台都要設定。資料經過中繼時仍然是加密的。'), WEB ? null : [h('h3', {}, 'IP 直連'), h('label', {}, '連接埠 ', port)]),
        ro ? null : h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { const b = { broker: broker.value.trim(), turn_url: tu.value.trim(), turn_user: us.value.trim(), direct_port: Number(port.value) || 48122 }; if (pw.value) b.turn_pw = pw.value; await this.save(b); } }, '儲存')));
    },

    demo() {
      const out = h('p', { class: 'hint' });
      this.card('虛擬範例（學習與測試用）', h('ul', {},
        h('li', {}, '練習場：兩台虛擬電腦，用真的滑鼠鍵盤練習切換、打字、貼上、傳檔'),
        h('li', {}, '範例帳號：demo_user（一般使用者）、demo_boss（主管），密碼都是 ', h('code', {}, 'demo123'), '，可以看不同權限的畫面差別'),
        h('li', {}, '傳送紀錄與使用統計的範例資料')),
        h('div', { class: 'acts' },
          h('button', { class: 'primary', id: 'btnDemo', onclick: async () => { try { const r = await P.api('demo_make'); out.textContent = '✅ 已建立範例帳號 ' + r.users.join('、') + '（密碼 ' + r.password + '）與 ' + r.files + ' 筆傳送紀錄。練習完請清除範例，避免有人用範例帳號登入。'; } catch (e) { UI.toast(e.message, 'err'); } } }, '建立虛擬範例'),
          h('button', { onclick: () => global.App.go('practice') }, '🎮 前往練習場'),
          h('button', { onclick: async () => { if (!(await UI.confirm('清除範例帳號與紀錄？（真正的資料不會被刪）', '清除'))) return; try { await P.api('demo_clear'); out.textContent = '已清除範例。'; } catch (e) { UI.toast(e.message, 'err'); } } }, '清除虛擬範例')), out);
    },

    async users() {
      const st = P.state || {};
      const list = h('div');
      this.card('使用者與權限', h('p', { class: 'hint' }, '單一公司，多位同事可以各用自己的帳號登入這台電腦。權限決定誰能切換、看畫面、傳檔、配對；配對的裝置屬於這台電腦。'),
        h('div', { class: 'acts' }, P.can('SYS', 2) ? h('button', { class: 'primary', onclick: () => this.editUser({ is_new: true, role: '一般使用者', perms: st.roles['一般使用者'], active: 1 }) }, '＋ 新增使用者') : null), list);
      const rows = await P.get('users');
      list.append(h('div', { class: 'table-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['帳號', '姓名', '角色', '部門', '狀態', '最近登入', ''].map((t) => h('th', {}, t))),
        rows.map((u) => h('tr', { class: u.demo ? 'demo' : '' }, h('td', {}, u.uid), h('td', {}, u.name + (u.demo ? '（範例）' : '')), h('td', {}, u.is_admin ? '系統管理員' : u.role), h('td', {}, u.dept),
          h('td', {}, u.active ? '啟用' : '停用'), h('td', {}, u.last_login), h('td', {}, P.can('SYS', 2) ? h('button', { class: 'small', onclick: () => this.editUser(u) }, '修改') : null))))));
    },
    editUser(u) {
      const st = P.state;
      const uid = h('input', { value: u.uid || '', placeholder: '帳號', disabled: !u.is_new });
      const name = h('input', { value: u.name || '', placeholder: '姓名' });
      const dept = h('input', { value: u.dept || '', placeholder: '部門' });
      const pw = h('input', { type: 'password', placeholder: u.is_new ? '密碼（至少 6 個字）' : '新密碼（不改請留白）' });
      const role = h('select', {}, Object.keys(st.roles).map((r) => h('option', { selected: r === (u.is_admin ? '系統管理員' : u.role) }, r)));
      const active = h('input', { type: 'checkbox', checked: u.active !== 0 });
      const perms = Object.assign({}, u.perms || st.roles[role.value]);
      const grid = h('table', { class: 'grid small' });
      const drawPerms = () => {
        grid.innerHTML = '';
        grid.append(h('tr', {}, h('th', {}, '功能'), ['無', '使用', '維護'].map((t) => h('th', {}, t))), st.funcs.map((f) => h('tr', { title: f.desc }, h('td', {}, f.name, h('div', { class: 'muted small' }, f.desc)),
          [0, 1, 2].map((l) => h('td', {}, h('input', { type: 'radio', name: 'p_' + f.id, checked: Number(perms[f.id] || 0) === l, onchange: () => { perms[f.id] = l; } }))))));
      };
      role.onchange = () => { Object.assign(perms, st.roles[role.value]); drawPerms(); };
      drawPerms();
      UI.dialog({ title: u.is_new ? '新增使用者' : '修改使用者', width: '640px', body: h('div', { class: 'form' }, uid, name, dept, pw, h('label', {}, '角色範本 ', role), h('label', { class: 'small' }, active, ' 啟用'), grid),
        buttons: [!u.is_new ? { text: '刪除', onclick: async () => { if (!(await UI.confirm('刪除帳號 ' + u.uid + '？', '刪除'))) return false; try { await P.api('user_delete', { uid: u.uid }); this.show('users'); } catch (e) { UI.toast(e.message, 'err'); return false; } } } : null,
          { text: '取消' }, { text: '儲存', cls: 'primary', onclick: async () => {
            try { await P.api('user_save', { uid: uid.value, name: name.value, dept: dept.value, pw: pw.value, role: role.value, is_admin: role.value === '系統管理員', active: active.checked ? 1 : 0, perms, is_new: !!u.is_new }); UI.toast('已儲存', 'ok'); this.show('users'); }
            catch (e) { UI.toast(e.message, 'err'); return false; }
          } }].filter(Boolean) });
    },

    async company() {
      const c = await P.get('company'), o = c.options, ro = !P.can('SYS', 2);
      const name = h('input', { value: c.name, placeholder: '公司名稱', disabled: ro }), mb = h('input', { type: 'number', min: 1, max: 102400, value: o.file_max_mb, disabled: ro }), days = h('input', { type: 'number', min: 7, max: 3650, value: o.keep_days, disabled: ro });
      this.card('公司設定', h('div', { class: 'form' }, h('label', {}, '公司名稱 ', name), h('label', {}, '單次傳檔上限（MB） ', mb), h('label', {}, '傳送與使用紀錄保留天數 ', days)),
        ro ? null : h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('company', { name: name.value, options: Object.assign({}, o, { file_max_mb: Number(mb.value) || 2048, keep_days: Number(days.value) || 180 }) }); UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '儲存')));
      if (!ro) this.card('備份與還原', h('p', {}, '備份包含帳號、權限、設定、已配對的裝置與紀錄。備份檔可以讓人連上您的裝置，請妥善保管。'),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { const r = await P.api('backup'); UI.toast('已備份：' + r.paths[0], 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '💾 立即備份'),
          h('button', { onclick: async () => {
            try {
              const paths = await P.pickFiles('backup', false);
              if (!paths[0] || !(await UI.confirm('還原會用備份檔的內容取代目前的資料，確定嗎？', '還原'))) return;
              await P.api('restore', { path: paths[0] }); UI.toast('還原完成，請重新登入', 'ok'); setTimeout(() => location.reload(), 1500);
            } catch (e) { UI.toast(e.message, 'err'); }
          } }, '♻ 從備份還原')), h('p', { class: 'hint small' }, '資料位置：' + c.data_dir));
    },

    async audit() {
      const rows = await P.get('audit');
      this.card('操作紀錄（最近 400 筆）', h('div', { class: 'table-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['時間', '帳號', '動作', '對象', '內容'].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', {}, h('td', {}, r.at), h('td', {}, r.uid), h('td', {}, r.action), h('td', {}, r.target), h('td', { class: 'small' }, (r.detail || '').slice(0, 120)))))));
    },
  };
  global.App.register('admin', Page);
})(window);
