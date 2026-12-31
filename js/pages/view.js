/* 看畫面：在這台的螢幕上看別台並直接操作（只用一個螢幕）。線上版另外有手指手勢與按鍵列（touch.js），也能操作虛擬練習電腦。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, V = global.Scr, WEB = !P.desktop;

  const Page = {
    render(main, arg) {
      this.main = main; this.held = new Set(); this.ctrl = true;
      this.sel = h('select', { id: 'viewSel', onchange: () => this.monitors() });
      this.mon = h('select', { id: 'viewMon' });
      this.q = h('select', { id: 'viewQ' }, [['auto', '自動'], ['sharp', '清晰（看文字）'], ['smooth', '順暢（看影片）'], ['save', '省流量（手機熱點）']].map(([k, t]) => h('option', { value: k, selected: N.cfg.machine.quality === k }, '畫質：' + t)));
      this.btn = h('button', { class: 'primary', id: 'viewGo', onclick: () => (this.live() ? this.end() : this.go()) }, '▶ 開始看');
      this.ck = h('input', { type: 'checkbox', checked: true, onchange: () => { this.ctrl = this.ck.checked; this.keys(document.activeElement === this.stage); } });
      this.info = h('span', { class: 'hint' });
      this.video = h('video', { autoplay: true, playsinline: true });
      this.video.muted = true;
      this.empty = h('div', { class: 'view-empty' }, h('div', { class: 'big' }, '👁'), h('p', {}, '選一台裝置，按「開始看」'));
      this.pan = h('div', { class: 'view-pan' }, this.video);
      this.stage = h('div', { class: 'view-stage', id: 'viewStage', tabindex: 0 }, this.pan, this.empty);
      this.swTab = h('button', { class: 'sw-tab', id: 'swTab', title: '切換到另一台、或回到這台', onclick: () => this.menu() });
      this.swMenu = h('div', { class: 'sw-menu', id: 'swMenu' });
      this.sw = h('div', { class: 'sw-bar' }, this.swTab, this.swMenu);
      this.box = h('div', { class: 'view-box' }, this.stage, this.sw);
      this.sim = null;
      if (WEB) {
        this.bar = global.Touch.bar(this); this.tch = global.Touch.attach(this);
        this.box.append(this.bar.el, h('button', { class: 'view-exit', title: '離開全螢幕', onclick: () => this.full(false) }, '✕'), h('button', { class: 'view-exit kbd-btn', title: '顯示或隱藏打字格與特殊按鍵', onclick: () => this.box.classList.toggle('nokb') }, '⌨'));
        this.kb = h('button', { id: 'viewKb', title: '顯示或隱藏打字格與特殊按鍵', onclick: () => { this.box.classList.toggle('nokb'); } }, '⌨ 按鍵');
        if (!P.touch) this.box.classList.add('nokb');
        this.bar.draw();
      }
      main.append(h('div', { class: 'view-bar', id: 'viewBar' }, this.sel, this.mon, this.q, this.btn, h('label', { class: 'small' }, this.ck, ' 可以操作'), this.kb,
        h('button', { onclick: () => this.full() }, '⛶ 全螢幕'), WEB ? null : h('button', { title: '把這台剛複製的內容送過去', onclick: () => { const id = this.sel.value; UI.toast(N.pushClip(id) ? '已送出剪貼簿' : '沒有新的剪貼簿內容可以送', 'ok'); } }, '📋 送剪貼簿'), this.info), this.box);
      this.devs(arg);
      this.bind();
      const fs = () => this.swDraw();
      document.addEventListener('fullscreenchange', fs); this.unfs = () => document.removeEventListener('fullscreenchange', fs);
      this.swDraw();
      this.off = N.on((t, d) => { if (t === 'peers') { this.devs(this.sel.value); this.swDraw(); this.again(); } if (t === 'view_exit') this.home(); if (t === 'view_menu') this.menu(); if (t === 'watchEnd') this.lost(d); if (WEB && (t === 'clip_in' || t === 'config')) this.bar.draw(); });
      this.tm = setInterval(() => this.stat(), 1000);
      if (arg && this.sel.value === arg) this.go();
      if (WEB) this.webBind();
    },
    leave() { if (this.off) this.off(); if (this.unfs) this.unfs(); clearInterval(this.tm); this.end(); if (document.fullscreenElement) document.exitFullscreen(); if (this.unbind) this.unbind(); },
    // ---------------------------------------------------------------- 切換列：全螢幕時也能換一台、回到這台
    isFull() { return !!document.fullscreenElement || this.box.classList.contains('full'); },
    place() { try { return localStorage.getItem('km_bar') === 'bottom' ? 'bottom' : 'top'; } catch (e) { return 'top'; } },
    menu(on) {
      this.sw.classList.toggle('open', on);
      if (this.sw.classList.contains('open')) { this.keys(false); this.releaseAll(); this.stage.blur(); }
      this.swDraw();
    },
    swDraw() {
      const live = this.live(), full = this.isFull(), id = live ? (this.sim ? this.sim.id : V.watching.id) : '', open = this.sw.classList.contains('open'), low = this.place() === 'bottom';
      this.sw.style.setProperty('--swb', Math.max(0, this.box.clientHeight - this.stage.offsetTop - this.stage.offsetHeight) + 'px');       // 放下緣時，停在按鍵列上面
      this.sw.classList.toggle('show', live || full); this.sw.classList.toggle('bottom', low);
      if (!live && !full) { this.sw.classList.remove('open'); return; }
      this.swTab.replaceChildren(h('i', {}, open !== low ? '▲' : '▼'), h('span', {}, id ? N.nameOf(id) : '選擇裝置'));
      if (!open) return;
      const b = (text, fn, cls, dis) => h('button', { class: cls || '', disabled: !!dis, onclick: fn }, text);
      this.swMenu.replaceChildren(
        b('↩　回到這台' + (P.touch ? '' : '電腦'), () => this.home(), 'back'),
        ...N.list().filter((d) => (WEB || !d.virtual) && !d.blocked).map((d) => b((d.id === id ? '●　' : '👁　') + d.name + (d.online ? (d.can.view ? '' : '（不允許看）') : '（離線）'), () => this.jump(d.id), d.id === id ? 'cur' : '', !d.online || !d.can.view)),
        h('hr'),
        b(full ? '⛶　離開全螢幕' : '⛶　全螢幕', () => { this.menu(false); this.full(!full); }),
        b(low ? '⬆　這一列移到上方' : '⬇　這一列移到下方', () => { try { localStorage.setItem('km_bar', low ? 'top' : 'bottom'); } catch (e) { /* 存不了就只換這次 */ } this.menu(false); }));
    },
    /** 換看另一台：全螢幕保持不變 */
    async jump(id) {
      this.menu(false);
      if (this.live() && id === (this.sim ? this.sim.id : V.watching.id)) { this.stage.focus(); return; }
      if (this.btn.disabled && !this.live()) return;
      this.keep = true;
      try { this.end(); this.sel.value = id; this.monitors(); await this.go(); } finally { this.keep = false; }
      this.swDraw();
    },
    /** 回到這台：停止看畫面並離開全螢幕 */
    home() { this.menu(false); this.end(); this.full(false); },
    /** 斷線不是使用者按的：對方一回來就自動接上（一分鐘內） */
    lost(why) {
      const id = this.want, auto = WEB && id && /連線中斷/.test(why || '');
      this.reset(); this.want = auto ? id : ''; this.until = Date.now() + 60000;
      if (auto) this.empty.lastChild.textContent = '連線中斷，正在重新連線…'; else UI.toast(why || '畫面已結束', 'err');
    },
    again() {
      if (!this.want || this.live() || this.btn.disabled || Date.now() > this.until) return;
      const d = N.list().find((x) => x.id === this.want);
      if (d && d.online && d.can.view) { this.sel.value = d.id; this.go(); }
    },
    live() { return !!(this.sim || (V.watching && V.watching.stream)); },
    plat() { const w = V.watching; return this.sim ? this.sim.platform : (w && w.L.platform) || 'Windows'; },
    devs(want) {
      const l = N.list().filter((d) => (WEB ? d.can.view : !d.virtual) && d.online);
      this.sel.innerHTML = '';
      l.forEach((d) => this.sel.append(h('option', { value: d.id, selected: d.id === want }, d.name + (d.can.view ? '' : '（不允許看）'))));
      if (!l.length) this.sel.append(h('option', { value: '' }, '沒有其他裝置在線上'));
      this.btn.disabled = !l.length;
      this.monitors();
    },
    monitors() {
      const d = N.list().find((x) => x.id === this.sel.value), n = d ? d.screens.length : 1;
      this.mon.innerHTML = '';
      for (let i = 0; i < n; i++) this.mon.append(h('option', { value: i }, '螢幕 ' + (i + 1) + (n > 1 && d.screens[i].primary ? '（主要）' : '')));
      this.mon.classList.toggle('hide', n < 2);
    },
    async go() {
      const id = this.sel.value;
      if (!id) return;
      this.want = '';
      if (WEB && N.sims.has(id)) { this.openSim(N.sims.get(id)); return; }
      this.empty.lastChild.textContent = '連線中…'; this.btn.disabled = true;
      try {
        const w = await V.watch(id, Number(this.mon.value) || 0, this.q.value);
        this.video.srcObject = w.stream; await this.video.play().catch(() => 0);
        this.began(); this.stage.focus(); this.want = id;
      } catch (e) { this.reset(); UI.toast(e.message, 'err'); }
      this.btn.disabled = false;
    },
    began() { this.stage.classList.add('live'); this.btn.textContent = '⏹ 停止'; if (WEB) { document.body.classList.add('viewing'); this.bar.clear(); this.awake(true); } this.swDraw(); },
    /** 線上版：操作虛擬練習電腦（不用第二台電腦也能練習） */
    openSim(s) {
      this.end();
      this.sim = s; this.stage.classList.add('simon'); this.pan.append(s.el); this.began(); this.fitSim();
      s.input([['enter', 640, 400]]); this.stage.focus();
    },
    fitSim() { const s = this.sim; if (!s) return; const w = Math.max(120, Math.min(this.stage.clientWidth, this.stage.clientHeight * 1.6) - 12); s.el.style.width = Math.floor(w) + 'px'; s.fit(); if (this.tch) this.tch.draw(); },
    reset() { if (WEB) { if (this.sim) { this.sim.input([['leave']]); this.sim.el.style.width = ''; this.sim.el.remove(); this.sim = null; this.stage.classList.remove('simon'); } document.body.classList.remove('viewing'); this.tch.reset(); this.awake(false); if (!this.keep) this.full(false); }
      this.keys(false); this.releaseAll(); this.video.srcObject = null; this.stage.classList.remove('live'); this.btn.textContent = '▶ 開始看'; this.empty.lastChild.textContent = '選一台裝置，按「開始看」'; this.info.textContent = ''; this.swDraw(); },
    end() { this.want = ''; this.releaseAll(); V.stop(); this.reset(); },
    async full(on) {
      const el = this.box, is = !!document.fullscreenElement || el.classList.contains('full');
      if (on === undefined) on = !is;
      if (on === is) return;
      if (P.touch && innerHeight < 500) el.classList.toggle('nokb', on);                             // 手機橫放全螢幕：畫面優先，要打字再按 ⌨
      if (P.fullscreen) { el.classList.toggle('full', on); P.fullscreen(on); this.swDraw(); this.stage.focus(); return; }
      if (!on) { el.classList.remove('full'); this.swDraw(); if (document.fullscreenElement) await document.exitFullscreen(); return; }
      try { await el.requestFullscreen(); if (navigator.keyboard && navigator.keyboard.lock) navigator.keyboard.lock().catch(() => 0); } catch (e) { el.classList.add('full'); this.swDraw(); }      // iPhone 不支援全螢幕 → 用版面放滿
      this.stage.focus();
    },
    async stat() {
      if (this.sim) { this.info.textContent = global.Practice ? global.Practice.hint() : ''; return; }
      const w = V.watching;
      if (!w || !w.pc || !w.stream) return;
      const L = w.L; let fps = 0;
      (await w.pc.getStats()).forEach((s) => { if (s.type === 'inbound-rtp' && s.kind === 'video') fps = s.framesPerSecond || 0; });
      this.info.textContent = this.video.videoWidth + '×' + this.video.videoHeight + '　每秒 ' + Math.round(fps) + ' 格　反應 ' + L.rtt + ' 毫秒';
    },

    // ---------------------------------------------------------------- 操作
    screen() { if (this.sim) return this.sim.screens[0]; const w = V.watching; return w && w.L.info ? w.L.info.screens[w.mon] || w.L.info.screens[0] : null; },
    /** 對方畫面實際顯示的範圍（扣掉黑邊）；k：畫面 1 點＝對方幾點 */
    box2() {
      const s = this.screen(), v = this.sim ? this.sim.desk : this.video, r = v.getBoundingClientRect(), vw = this.sim ? s.w : v.videoWidth, vh = this.sim ? s.h : v.videoHeight;
      if (!s || !vw || !r.width) return null;
      const k = Math.min(r.width / vw, r.height / vh), w = vw * k, hh = vh * k;
      return { x: r.left + (r.width - w) / 2, y: r.top + (r.height - hh) / 2, w, h: hh, s, k: s.w / w };
    },
    pos(e) {
      const b = this.box2();
      if (!b) return null;
      const s = b.s, x = (e.clientX - b.x) / b.w, y = (e.clientY - b.y) / b.h;
      if (x < 0 || y < 0 || x > 1 || y > 1) return null;
      return [Math.min(s.x + s.w - 1, Math.round(s.x + x * s.w)), Math.min(s.y + s.h - 1, Math.round(s.y + y * s.h))];
    },
    out(evs) { if (this.sim) { if (this.ctrl) this.sim.input(evs); return; } const w = V.watching; if (w && w.stream && this.ctrl) w.L.input(evs); },
    keys(on) { const w = V.watching; on = !!(on && w && this.ctrl); this.native = on && N.cfg.native; P.wsSend({ t: 'keys', dev: w ? w.id : '', on }); },
    releaseAll() { if (this.held.size) { this.out([...this.held].map((k) => (k.startsWith('btn') ? ['b', k.slice(3), 0] : ['k', k, 0]))); this.held.clear(); } },
    bind() {
      const s = this.stage;
      s.addEventListener('pointerdown', (e) => { if (!this.sw.classList.contains('open')) return; this.menu(false); if (e.pointerType !== 'touch') { e.preventDefault(); e.stopImmediatePropagation(); s.focus(); } }, true);      // 點選單外面：只收起選單，不要點到對方
      s.addEventListener('pointermove', (e) => { if (WEB && e.pointerType === 'touch') return; const p = this.pos(e); if (p) this.out([['m', p[0], p[1]]]); });
      s.addEventListener('pointerdown', (e) => { if (WEB && e.pointerType === 'touch') return; s.focus(); const p = this.pos(e); if (!p || !this.live()) return; e.preventDefault(); s.setPointerCapture(e.pointerId); this.held.add('btn' + e.button); this.out([['m', p[0], p[1]], ['b', String(e.button), 1]]); });
      const up = (e) => { if (!this.held.delete('btn' + e.button)) return; const p = this.pos(e); this.out([...(p ? [['m', p[0], p[1]]] : []), ['b', String(e.button), 0]]); };
      s.addEventListener('pointerup', up); s.addEventListener('pointercancel', up);
      s.addEventListener('contextmenu', (e) => e.preventDefault());
      s.addEventListener('wheel', (e) => { if (!this.live()) return; e.preventDefault(); const k = e.deltaMode === 1 ? 40 : 1.2; this.out([['w', Math.round(e.deltaX * k), Math.round(-e.deltaY * k)]]); }, { passive: false });
      // 鍵盤：電腦版由輸入小程序直接送（連 Windows 鍵、Alt＋Tab 都能送過去）；其他版本用網頁事件
      s.addEventListener('focus', () => { if (this.sw.classList.contains('open')) this.menu(false); this.keys(true); });
      s.addEventListener('blur', () => { this.keys(false); this.releaseAll(); });
      const key = (down) => (e) => { if (!this.live() || !this.ctrl) return; if (WEB && e.code === 'KeyV' && (e.ctrlKey || e.metaKey || this.vWait) && !e.altKey) { if (down && !e.repeat) this.pasteKey(); return; } e.preventDefault(); if (this.native) return; if (P.macKb() && e.metaKey && !/^(Meta|Control|Alt|Shift)/.test(e.code)) { if (down) this.out([['k', e.code, 1], ['k', e.code, 0]]); return; } if (down) this.held.add(e.code); else this.held.delete(e.code); this.out([['k', e.code, down ? 1 : 0]]); };
      s.addEventListener('keydown', key(true)); s.addEventListener('keyup', key(false));
    },

    // ---------------------------------------------------------------- 線上版：剪貼簿、螢幕鍵盤、保持亮著
    /** 在畫面上按 Ctrl＋V：先把這台剪貼簿的內容送過去，再幫對方按貼上。瀏覽器會接著送出 paste 事件；沒有就直接按 */
    pasteKey() { if (P.mobileApp) { this.paste(); return; } clearTimeout(this.vWait); this.vWait = setTimeout(() => { this.vWait = 0; this.pressV(); }, 180); },
    pressV() { if (['ControlLeft', 'ControlRight', 'MetaLeft', 'MetaRight'].some((k) => this.held.has(k))) this.out([['k', 'KeyV', 1], ['k', 'KeyV', 0]]); else this.primaryKey('KeyV'); },
    async sendThenPaste(c) {
      const id = this.sim ? this.sim.id : V.watching && V.watching.id, p = N.peer(id);
      if (!p) return;
      const sig = c && (c.kind === 'text' ? c.text.replace(/\r\n/g, '\n') : null);
      if (c && (sig === null || sig !== p.clipText)) { await global.Xfer.sendClip(id, global.Web.setClip(c)); p.clipText = sig; }       // 和對方剪貼簿一樣就不重送（重送會失去粗體、表格等格式）
      this.pressV();
    },
    /** 按鍵列的「貼上」 */
    async paste() {
      let c = null;
      try { c = await global.Web.readClip(); } catch (e) { UI.toast('讀不到這台的剪貼簿，改貼對方電腦上的內容', 'err'); }
      try { await this.sendThenPaste(c); } catch (e) { UI.toast(e.message, 'err'); }
    },
    async awake(on) { if (P.awake) { P.awake(on); return; } try { if (on) this.lock = await navigator.wakeLock.request('screen'); else if (this.lock) { this.lock.release(); this.lock = null; } } catch (e) { /* 不支援就算了 */ } },
    webBind() {
      const paste = async (e) => {
        if (!this.vWait || !this.live()) return;
        clearTimeout(this.vWait); this.vWait = 0; e.preventDefault();
        try { await this.sendThenPaste(await global.Web.fromPaste(e.clipboardData)); } catch (x) { UI.toast(x.message, 'err'); }
      };
      const vv = global.visualViewport;
      const size = () => { if (P.touch && vv) { document.body.classList.toggle('kbd', vv.height < innerHeight - 120); document.body.classList.toggle('low', vv.height < 260); document.body.style.height = vv.height + 'px'; scrollTo(0, 0); this.box.style.setProperty('--vh', vv.height + 'px'); } this.fitSim(); this.tch.draw(); };      // 螢幕鍵盤跳出來時，把按鍵列頂上去
      const ro = new ResizeObserver(() => { this.fitSim(); this.tch.draw(); this.swDraw(); });
      const vis = () => { if (!document.hidden && this.live()) this.awake(true); };
      ro.observe(this.stage); document.addEventListener('paste', paste); document.addEventListener('visibilitychange', vis); if (vv) vv.addEventListener('resize', size);
      size();
      this.unbind = () => { ro.disconnect(); document.removeEventListener('paste', paste); document.removeEventListener('visibilitychange', vis); if (vv) vv.removeEventListener('resize', size); document.body.style.height = ''; document.body.classList.remove('kbd', 'low'); this.unbind = null; };
    },
  };
  global.App.register('view', Page);
})(window);
