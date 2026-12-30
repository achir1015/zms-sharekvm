/* 看畫面：在這台的螢幕上看別台並直接操作（只用一個螢幕） */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, V = global.Scr;

  const Page = {
    render(main, arg) {
      this.main = main; this.held = new Set(); this.ctrl = true;
      this.sel = h('select', { id: 'viewSel', onchange: () => this.monitors() });
      this.mon = h('select', { id: 'viewMon' });
      this.q = h('select', { id: 'viewQ' }, [['auto', '自動'], ['sharp', '清晰（看文字）'], ['smooth', '順暢（看影片）'], ['save', '省流量（手機熱點）']].map(([k, t]) => h('option', { value: k, selected: N.cfg.machine.quality === k }, '畫質：' + t)));
      this.btn = h('button', { class: 'primary', id: 'viewGo', onclick: () => (V.watching ? this.end() : this.go()) }, '▶ 開始看');
      this.ck = h('input', { type: 'checkbox', checked: true, onchange: () => { this.ctrl = this.ck.checked; this.keys(document.activeElement === this.stage); } });
      this.info = h('span', { class: 'hint' });
      this.video = h('video', { autoplay: true, playsinline: true });
      this.video.muted = true;
      this.empty = h('div', { class: 'view-empty' }, h('div', { class: 'big' }, '👁'), h('p', {}, '選一台裝置，按「開始看」'));
      this.stage = h('div', { class: 'view-stage', id: 'viewStage', tabindex: 0 }, this.video, this.empty);
      main.append(h('div', { class: 'view-bar', id: 'viewBar' }, this.sel, this.mon, this.q, this.btn, h('label', { class: 'small' }, this.ck, ' 可以操作'),
        h('button', { onclick: () => this.full() }, '⛶ 全螢幕'), h('button', { title: '把這台剛複製的內容送過去', onclick: () => { const id = this.sel.value; UI.toast(N.pushClip(id) ? '已送出剪貼簿' : '沒有新的剪貼簿內容可以送', 'ok'); } }, '📋 送剪貼簿'), this.info), this.stage);
      this.devs(arg);
      this.bind();
      this.off = N.on((t, d) => { if (t === 'peers') this.devs(this.sel.value); if (t === 'watchEnd') { this.reset(); UI.toast(d || '畫面已結束', 'err'); } });
      this.tm = setInterval(() => this.stat(), 1000);
      if (arg && this.sel.value === arg) this.go();
    },
    leave() { if (this.off) this.off(); clearInterval(this.tm); this.end(); if (document.fullscreenElement) document.exitFullscreen(); },
    devs(want) {
      const l = N.list().filter((d) => !d.virtual && d.online);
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
      this.empty.lastChild.textContent = '連線中…'; this.btn.disabled = true;
      try {
        const w = await V.watch(id, Number(this.mon.value) || 0, this.q.value);
        this.video.srcObject = w.stream; await this.video.play().catch(() => 0);
        this.stage.classList.add('live'); this.btn.textContent = '⏹ 停止'; this.stage.focus();
      } catch (e) { this.reset(); UI.toast(e.message, 'err'); }
      this.btn.disabled = false;
    },
    reset() { this.keys(false); this.releaseAll(); this.video.srcObject = null; this.stage.classList.remove('live'); this.btn.textContent = '▶ 開始看'; this.empty.lastChild.textContent = '選一台裝置，按「開始看」'; this.info.textContent = ''; },
    end() { this.releaseAll(); V.stop(); this.reset(); },
    async full() { if (document.fullscreenElement) { document.exitFullscreen(); return; } await this.stage.requestFullscreen(); this.stage.focus(); },
    async stat() {
      const w = V.watching;
      if (!w || !w.pc || !w.stream) return;
      const L = w.L; let fps = 0;
      (await w.pc.getStats()).forEach((s) => { if (s.type === 'inbound-rtp' && s.kind === 'video') fps = s.framesPerSecond || 0; });
      this.info.textContent = this.video.videoWidth + '×' + this.video.videoHeight + '　每秒 ' + Math.round(fps) + ' 格　反應 ' + L.rtt + ' 毫秒';
    },

    // ---------------------------------------------------------------- 操作
    screen() { const w = V.watching; return w && w.L.info ? w.L.info.screens[w.mon] || w.L.info.screens[0] : null; },
    pos(e) {
      const v = this.video, r = v.getBoundingClientRect(), s = this.screen();
      if (!s || !v.videoWidth) return null;
      const k = Math.min(r.width / v.videoWidth, r.height / v.videoHeight), w = v.videoWidth * k, hh = v.videoHeight * k;
      const x = (e.clientX - r.left - (r.width - w) / 2) / w, y = (e.clientY - r.top - (r.height - hh) / 2) / hh;
      if (x < 0 || y < 0 || x > 1 || y > 1) return null;
      return [Math.min(s.x + s.w - 1, Math.round(s.x + x * s.w)), Math.min(s.y + s.h - 1, Math.round(s.y + y * s.h))];
    },
    out(evs) { const w = V.watching; if (w && w.stream && this.ctrl) w.L.input(evs); },
    keys(on) { const w = V.watching; on = !!(on && w && this.ctrl); this.native = on && N.cfg.native; P.wsSend({ t: 'keys', dev: w ? w.id : '', on }); },
    releaseAll() { if (this.held.size) { this.out([...this.held].map((k) => (k.startsWith('btn') ? ['b', k.slice(3), 0] : ['k', k, 0]))); this.held.clear(); } },
    bind() {
      const s = this.stage;
      s.addEventListener('pointermove', (e) => { const p = this.pos(e); if (p) this.out([['m', p[0], p[1]]]); });
      s.addEventListener('pointerdown', (e) => { s.focus(); const p = this.pos(e); if (!p || !V.watching) return; e.preventDefault(); s.setPointerCapture(e.pointerId); this.held.add('btn' + e.button); this.out([['m', p[0], p[1]], ['b', String(e.button), 1]]); });
      const up = (e) => { if (!this.held.delete('btn' + e.button)) return; const p = this.pos(e); this.out([...(p ? [['m', p[0], p[1]]] : []), ['b', String(e.button), 0]]); };
      s.addEventListener('pointerup', up); s.addEventListener('pointercancel', up);
      s.addEventListener('contextmenu', (e) => e.preventDefault());
      s.addEventListener('wheel', (e) => { if (!V.watching) return; e.preventDefault(); const k = e.deltaMode === 1 ? 40 : 1.2; this.out([['w', Math.round(e.deltaX * k), Math.round(-e.deltaY * k)]]); }, { passive: false });
      // 鍵盤：電腦版由輸入小程序直接送（連 Windows 鍵、Alt＋Tab 都能送過去）；其他版本用網頁事件
      s.addEventListener('focus', () => this.keys(true));
      s.addEventListener('blur', () => { this.keys(false); this.releaseAll(); });
      const key = (down) => (e) => { if (!V.watching || !this.ctrl) return; e.preventDefault(); if (this.native) return; if (down) this.held.add(e.code); else this.held.delete(e.code); this.out([['k', e.code, down ? 1 : 0]]); };
      s.addEventListener('keydown', key(true)); s.addEventListener('keyup', key(false));
    },
  };
  global.App.register('view', Page);
})(window);
