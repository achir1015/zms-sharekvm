/* 虛擬練習電腦：不用第二台裝置，也能練習滑鼠切換、打字、剪貼簿、傳檔。
 * 和真的裝置用同一套介面（input／receive），所以練習時走的就是真正的切換流程。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform, N = global.Net;
  const W = 1280, H = 800;
  const SHIFT = { Digit1: '!', Digit2: '@', Digit3: '#', Digit4: '$', Digit5: '%', Digit6: '^', Digit7: '&', Digit8: '*', Digit9: '(', Digit0: ')', Minus: '_', Equal: '+', BracketLeft: '{', BracketRight: '}', Backslash: '|', Semicolon: ':', Quote: '"', Comma: '<', Period: '>', Slash: '?', Backquote: '~' };
  const PLAIN = { Minus: '-', Equal: '=', BracketLeft: '[', BracketRight: ']', Backslash: '\\', Semicolon: ';', Quote: "'", Comma: ',', Period: '.', Slash: '/', Backquote: '`', Space: ' ', NumpadAdd: '+', NumpadSubtract: '-', NumpadMultiply: '*', NumpadDivide: '/', NumpadDecimal: '.' };

  class Sim {
    constructor(id, name, platform, col) {
      Object.assign(this, { id, name, platform, col, row: 0, virtual: true, open: true, screens: [{ x: 0, y: 0, w: W, h: H, scale: 1, primary: true }], x: W / 2, y: H / 2, mods: new Set(), text: '', sel: false, clip: '', hits: 0, inbox: [] });
      const mac = platform === 'Mac';
      this.note = h('pre', { class: 'sim-text' });
      this.targets = [1, 2, 3].map((n) => h('div', { class: 'sim-target', 'data-act': 'hit' }, String(n)));
      this.box = h('div', { class: 'sim-inbox' });
      this.menu = h('div', { class: 'sim-menu' }, '滑鼠右鍵選單');
      this.scr = h('div', { class: 'sim-scroll' }, Array.from({ length: 14 }, (_, i) => h('p', {}, '第 ' + (i + 1) + ' 行：用滾輪捲動這裡')));
      this.cur = h('div', { class: 'sim-cursor' });
      this.swb = h('div', { class: 'sim-swbar' });
      this.desk = h('div', { class: 'sim-desk ' + (mac ? 'mac' : 'win') },
        h('div', { class: 'sim-bar' }, mac ? '　Finder　檔案　編輯　顯示方式' : '⊞　🔍　📁　🌐', h('span', {}, name)),
        h('div', { class: 'sim-win w1', 'data-act': 'focus' }, h('b', {}, mac ? '🔴🟡🟢　備忘錄' : '📝 記事本'), this.note),
        h('div', { class: 'sim-win w2' }, h('b', {}, '🎯 依序點三個圓'), h('div', { class: 'sim-targets' }, this.targets)),
        h('div', { class: 'sim-win w3' }, h('b', {}, '📥 收到的檔案'), this.box),
        h('div', { class: 'sim-win w4' }, h('b', {}, '🖱 滾輪練習'), this.scr),
        this.menu, this.swb, this.cur);
      this.el = h('div', { class: 'sim' }, this.desk);
      this.draw(); this.drawBox();
    }
    fit() { const w = this.el.clientWidth; if (w) { this.k = w / W; this.desk.style.transform = 'scale(' + this.k + ')'; this.el.style.height = Math.round(H * this.k) + 'px'; } }
    done(what) { N.emit('sim', { id: this.id, what }); }
    draw() { this.note.innerHTML = ''; this.note.append(h('span', { class: this.sel ? 'sel' : '' }, this.text), h('i', {}, '▏')); }
    drawBox() {
      this.box.innerHTML = '';
      if (!this.inbox.length) this.box.append(h('small', {}, '（還沒有檔案，把檔案拖到主控台上的這台裝置）'));
      this.inbox.slice(0, 5).forEach((f) => this.box.append(h('div', {}, '📄 ' + f.name + '　' + global.F.size(f.size))));
    }
    at() {
      const r0 = this.desk.getBoundingClientRect(), k = r0.width / W || 1;
      for (const el of this.desk.querySelectorAll('[data-act]')) {
        const r = el.getBoundingClientRect(), x = r0.left + this.x * k, y = r0.top + this.y * k;
        if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) return el;
      }
      return null;
    }
    /** 和真正裝置的 Link.input 相同：收輸入事件 */
    input(evs) {
      for (const e of evs) {
        if (e[0] === 'm' || e[0] === 'enter') {
          this.x = e[1]; this.y = e[2]; this.cur.style.transform = 'translate(' + this.x + 'px,' + this.y + 'px)';
          if (e[0] === 'enter') { this.el.classList.add('on'); this.done('enter'); }
        } else if (e[0] === 'leave') { this.el.classList.remove('on'); this.drawBar(null); this.mods.clear(); this.done('leave'); } else if (e[0] === 'b') {
          this.cur.classList.toggle('down', !!e[2]);
          if (!e[2]) continue;
          this.menu.classList.toggle('show', e[1] === '2');
          if (e[1] === '2') { this.menu.style.left = this.x + 'px'; this.menu.style.top = this.y + 'px'; this.done('right'); continue; }
          const el = this.at();
          if (el && el.dataset.act === 'hit') {
            if (this.targets.indexOf(el) === this.hits) { el.classList.add('ok'); this.hits++; if (this.hits === 3) { this.done('targets'); setTimeout(() => { this.hits = 0; this.targets.forEach((t) => t.classList.remove('ok')); }, 2500); } }
          } else { this.sel = false; this.draw(); }
        } else if (e[0] === 'w') { this.scr.scrollTop -= e[2] * 0.6; this.done('wheel'); } else if (e[0] === 'k') this.key(e[1], !!e[2]); else if (e[0] === 't') this.type(e[1]); else if (e[0] === 'bar') this.drawBar(e[1]);
      }
    }
    /** 切換列：和真正的電腦一樣，由操作的那台決定內容，這裡只負責畫 */
    drawBar(b) {
      this.swb.classList.toggle('show', !!b);
      if (!b) return;
      Object.assign(this.swb.style, { left: b.x + 'px', top: b.y + 'px', width: b.w + 'px', height: b.h + 'px' });
      this.swb.replaceChildren(h('b', {}, b.title), ...b.rows.map((r, i) => h('div', { class: (i === b.hover && r.on ? 'hover' : '') + (r.on ? '' : ' off') }, (r.cur ? '● ' : '　') + r.text)));
    }
    type(s) { this.text = ((this.sel ? '' : this.text) + s).slice(-400); this.sel = false; this.draw(); this.done('type'); }
    key(code, down) {
      const m = (code.match(/^(Control|Shift|Alt|Meta)/) || [])[1];
      if (m) { if (down) this.mods.add(m); else this.mods.delete(m); return; }
      if (!down) return;
      const letter = (code.match(/^Key([A-Z])$/) || [])[1];
      if (this.mods.has('Control') || this.mods.has('Meta')) {
        if (letter === 'A') { this.sel = true; this.draw(); }
        if (letter === 'V' && this.clip) { this.type(this.clip); this.done('paste'); }
        if ((letter === 'C' || letter === 'X') && this.text) this.copy(letter === 'X');
        return;
      }
      if (code === 'Backspace') { this.text = this.sel ? '' : [...this.text].slice(0, -1).join(''); this.sel = false; this.draw(); return; }
      const sh = this.mods.has('Shift');
      const d = (code.match(/^(?:Digit|Numpad)(\d)$/) || [])[1];
      const c = code === 'Enter' || code === 'NumpadEnter' ? '\n' : letter ? (sh ? letter : letter.toLowerCase()) : sh && SHIFT[code] ? SHIFT[code] : d || PLAIN[code];
      if (c) this.type(c);
    }
    /** 在虛擬電腦上複製 → 放進這台真正的剪貼簿，也同步給其他裝置 */
    copy(cut) {
      this.clip = this.text;
      N.lastClip = { id: 'sim' + Date.now(), kind: 'text', text: this.text, size: this.text.length, from: this.id };
      P.api('m_clip_text', { text: this.text }).then(() => { N.log('從 ' + this.name + ' 複製的文字已放進剪貼簿', 'ok'); this.done('copy'); }).catch((e) => N.log(e.message, 'err'));
      N.pushClip();
      if (cut) { this.text = ''; this.draw(); }
    }
    async receive(kind, files) {
      if (kind === 'text') { this.clip = new TextDecoder().decode(await files[0].read(0, files[0].size)); this.done('clip'); return; }
      const total = files.reduce((a, f) => a + f.size, 0);
      this.inbox.unshift({ name: kind === 'image' ? '剪貼簿圖片.png' : files.length > 1 ? files[0].rel.split('/')[0] + '（' + files.length + ' 個）' : files[0].rel, size: total });
      this.drawBox(); this.done('file');
    }
  }
  const M = {};
  M.start = function () {
    if (N.sims.size) return;
    const used = new Set(N.list().filter((d) => d.row === 0 && !d.blocked).map((d) => d.col));
    const free = (dir) => { let c = dir; while (used.has(c)) c += dir; return c; };
    for (const s of [new Sim('sim-win', '虛擬 Windows 桌機', 'Windows', free(1)), new Sim('sim-mac', '虛擬 MacBook Pro', 'Mac', free(-1))]) N.sims.set(s.id, s);
    N.log('已開啟兩台虛擬練習電腦', 'ok'); N.emit('peers'); N.layout();
  };
  M.stop = function () { if (!N.sims.size) return; if (N.sims.has(N.active)) N.switchTo(''); N.sims.clear(); N.log('已關閉虛擬練習電腦'); N.emit('peers'); N.layout(); };
  global.Sim = M;
})(window);
