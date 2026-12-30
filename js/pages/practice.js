/* 練習場：兩台虛擬電腦＋任務清單 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, WEB = !P.desktop;
  const hk = (t) => P.hk(t);                                     // Mac 顯示 ⌃⌥⌘
  const TASKS = P.desktop ? [
    ['right', '把滑鼠推到螢幕右邊緣，進到「虛擬 Windows 桌機」', (e) => e.what === 'enter' && e.id === 'sim-win'],
    ['targets', '在虛擬電腦上依序點 1、2、3 三個圓', (e) => e.what === 'targets'],
    ['type', '直接打幾個英文字，字會出現在虛擬電腦的記事本', (e) => e.what === 'type'],
    ['wheel', '把滑鼠移到右下角的視窗，滾動滾輪', (e) => e.what === 'wheel'],
    ['back', '把滑鼠往左推，回到這台電腦', (e) => e.what === 'leave'],
    ['hot', '按 Ctrl＋Alt＋2，用快速鍵進到「虛擬 MacBook Pro」', (e) => e.what === 'enter' && e.id === 'sim-mac'],
    ['paste', '先在這台複製一段文字，再到虛擬電腦按 Ctrl＋V 貼上', (e) => e.what === 'paste'],
    ['file', '把一個檔案拖到螢幕邊緣的放置區，傳給虛擬電腦', (e) => e.what === 'file'],
  ] : [
    ['open', '按「開始操作」，打開「虛擬 Windows 桌機」的畫面', (e) => e.what === 'enter' && e.id === 'sim-win'],
    ['targets', '在虛擬電腦上依序點 1、2、3 三個圓', (e) => e.what === 'targets'],
    ['type', P.touch ? '點一下下面的打字格，打幾個字，字會出現在記事本' : '點一下畫面，直接打幾個英文字，字會出現在記事本', (e) => e.what === 'type'],
    ['wheel', P.touch ? '用兩根手指在右下角的視窗上下滑動' : '把滑鼠移到右下角的視窗，滾動滾輪', (e) => e.what === 'wheel'],
    ['right', P.touch ? '長按畫面，或用兩根手指點一下，打開右鍵選單' : '在畫面上按滑鼠右鍵，打開選單', (e) => e.what === 'right'],
    ['paste', P.touch ? '先在別的 App 複製一段文字，再按下面的「貼上」' : '先在別的地方複製一段文字，再到畫面上按 Ctrl＋V', (e) => e.what === 'paste'],
    ['file', '到「剪貼簿與傳檔」，選一個檔案傳給虛擬電腦', (e) => e.what === 'file'],
  ];
  const Page = {
    async render(main) {
      const st = (await P.get('pref').catch(() => ({}))).practice || {};
      this.done = st;
      this.tasks = h('div', { id: 'pracTasks' });
      this.stage = h('div', { class: 'sims', id: 'pracStage' });
      this.btn = h('button', { class: 'primary big', id: 'pracGo', onclick: () => { if (WEB) { global.Sim.start(); global.App.go('view', 'sim-win'); return; } if (N.sims.size) global.Sim.stop(); else { global.Sim.start(); if (!N.cfg.machine.enabled) UI.toast('共用目前是暫停的，請先到主控台打開', 'err'); } this.draw(); } });
      this.next = h('div', { class: 'task next', id: 'pracNext' });
      main.append(h('div', { class: 'card prac-top' }, h('div', { class: 'row-flex' }, this.btn, h('div', { class: 'grow' }, this.next), WEB ? this.stopBtn = h('button', { onclick: () => { global.Sim.stop(); this.draw(); } }, '關閉虛擬電腦') : null, h('button', { onclick: () => { this.done = {}; this.save(); this.drawTasks(); } }, '重新開始')),
        h('p', { class: 'hint small' }, WEB ? '不用先配對也能練習：打開一台虛擬電腦，練習點選、打字、捲動、貼上和傳檔，和操作真的電腦一樣。' : P.hk('不用第二台電腦也能練習：開啟後，螢幕左右兩邊各多一台虛擬電腦，用您真的滑鼠和鍵盤操作。卡住了就按 Ctrl＋Alt＋Home，一定會回到這台。'))), WEB ? null : this.stage,
      h('div', { class: 'card' }, h('h2', {}, '練習項目'), this.tasks));
      this.off = N.on((t, d) => { if (t === 'sim' && !WEB) this.check(d); if (t === 'peers') this.draw(); });
      this.rs = () => N.sims.forEach((s) => s.fit());
      addEventListener('resize', this.rs);
      this.draw();
    },
    leave() { if (this.off) this.off(); removeEventListener('resize', this.rs); },
    save() { P.api('pref', { practice: this.done }).catch(() => 0); },
    check(e) {
      for (const [k, t, fn] of TASKS) if (!this.done[k] && fn(e)) { this.done[k] = 1; UI.toast('✅ 完成：' + hk(t), 'ok'); this.save(); this.drawTasks(); if (TASKS.every(([x]) => this.done[x])) UI.toast('🎉 全部完成！可以去配對真的裝置了', 'ok'); break; }
    },
    hint() { const n = TASKS.find(([k]) => !this.done[k]); return n ? '練習 ' + (TASKS.indexOf(n) + 1) + '／' + TASKS.length + '：' + hk(n[1]) : '🎉 練習全部完成'; },
    draw() {
      if (WEB) { this.btn.textContent = '▶ 開始操作虛擬電腦'; this.stopBtn.classList.toggle('hide', !N.sims.size); this.drawTasks(); return; }
      this.btn.textContent = N.sims.size ? '⏹ 關閉虛擬電腦' : '▶ 開啟虛擬電腦';
      this.stage.innerHTML = '';
      const l = [...N.sims.values()].sort((a, b) => a.col - b.col);
      if (!l.length) this.stage.append(h('div', { class: 'view-empty' }, h('div', { class: 'big' }, '💻🖥'), h('p', {}, '按「開啟虛擬電腦」開始練習')));
      l.forEach((s) => { this.stage.append(h('div', { class: 'sim-box' }, h('div', { class: 'cap' }, (s.col < 0 ? '⬅ 在您的左邊' : '在您的右邊 ➡') + '　' + s.name), s.el)); });
      l.forEach((s) => s.fit());
      this.drawTasks();
    },
    drawTasks() {
      if (!this.tasks) return;
      this.tasks.innerHTML = '';
      const next = TASKS.find(([k]) => !this.done[k]);
      this.next.replaceChildren(h('span', {}, next ? String(TASKS.indexOf(next) + 1) : '✓'), next ? (WEB || N.sims.size ? hk(next[1]) : '先按左邊的按鈕，開啟虛擬電腦') : '全部完成！可以到「配對裝置」連接真的電腦了');
      TASKS.forEach(([k, t], i) => this.tasks.append(h('div', { class: 'task' + (this.done[k] ? ' ok' : next && next[0] === k ? ' next' : '') }, h('span', {}, this.done[k] ? '✓' : String(i + 1)), hk(t))));
    },
  };
  if (WEB) {                                                     // 線上版在「看畫面」頁操作虛擬電腦，離開練習場也要繼續算進度
    Page.done = {};
    P.get('pref').then((r) => { Page.done = r.practice || {}; }).catch(() => 0);
    N.on((t, d) => { if (t === 'sim') Page.check(d); });
  }
  global.Practice = Page;
  global.App.register('practice', Page);
})(window);
