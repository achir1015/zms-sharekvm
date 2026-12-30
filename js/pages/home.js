/* 主控台：螢幕排列、開關、切換、每台裝置的快捷動作 */
(function (global) {
  'use strict';
  const { h, $ } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, F = global.F;
  const CW = 178, CHH = 128;                                    // 排列圖一格的大小

  const Page = {
    async render(main) {
      this.main = main;
      const st = this.stat = h('div', { class: 'kv-status', id: 'kvStatus' });
      this.board = h('div', { class: 'kv-board', id: 'kvBoard' });
      this.cards = h('div', { class: 'devs', id: 'kvDevs' });
      this.logBox = h('div', { class: 'log', id: 'kvLog' });
      this.kpi = h('div', { class: 'kpis' });
      this.perm = h('div');
      main.append(this.perm, st,
        h('div', { class: 'card' }, h('div', { class: 'row-flex' }, h('h2', { class: 'grow' }, '🖥 螢幕排列'), h('span', { class: 'hint' }, P.can('KVM', 2) ? '把裝置拖到實際擺放的位置，滑鼠就從那個方向移過去' : '您可以切換；調整排列需要「維護」權限')), this.board),
        h('div', { class: 'grid2 wide-left' }, h('div', { class: 'card' }, h('h2', {}, '📡 裝置'), this.cards),
          h('div', { class: 'card' }, h('h2', {}, '🕘 即時紀錄'), this.logBox, h('h3', {}, '今天'), this.kpi)));
      this.off = N.on((t) => { if (['peers', 'active', 'config', 'layout', 'state', 'lock', 'sharing', 'controlled', 'screens'].includes(t)) this.draw(); if (t === 'rtt') this.rtts(); if (t === 'log') this.logs(); });
      this.draw(); this.logs();
      P.get('stats').then((s) => { this.kpi.innerHTML = ''; this.kpi.append(...[[s.switch, '切換次數'], [s.minutes, '操作分鐘'], [s.files, '傳檔'], [F.size(s.bytes), '傳送量']].map(([a, b]) => h('div', { class: 'kpi' }, h('b', {}, String(a)), h('small', {}, b)))); }).catch(() => 0);
    },
    leave() { if (this.off) this.off(); },
    logs() { this.logBox.innerHTML = ''; if (!N.logs.length) this.logBox.append(h('p', { class: 'muted small' }, '還沒有紀錄')); N.logs.slice(0, 40).forEach((l) => this.logBox.append(h('div', { class: l.cls }, h('span', { class: 'muted' }, l.at + '　'), l.text))); },
    rtts() { N.list().forEach((d) => { const e = $('[data-rtt="' + d.id + '"]', this.cards); if (e) e.textContent = d.rtt ? d.rtt + ' 毫秒' : ''; }); },

    draw() {
      if (!N.cfg || this.drag) return;
      const m = N.cfg.machine, list = N.list(), on = list.filter((d) => d.online).length;
      // ---- 狀態列
      this.stat.innerHTML = '';
      this.stat.className = 'kv-status' + (N.active ? ' away' : m.enabled ? '' : ' off');
      const sw = h('button', { class: 'kv-switch' + (m.enabled ? ' on' : ''), id: 'kvToggle', role: 'switch', 'aria-checked': String(!!m.enabled), title: '開啟或暫停共用', onclick: async () => { try { await P.api('machine', { enabled: !m.enabled }); } catch (e) { UI.toast(e.message, 'err'); } } }, h('i'));
      this.stat.append(sw, h('div', { class: 'grow' },
        h('b', {}, N.active ? '正在操作：' + N.nameOf(N.active) : m.enabled ? '共用已開啟，目前操作這台電腦' : '共用已暫停'),
        h('small', {}, N.active ? P.hk('滑鼠往回推、或按 Ctrl＋Alt＋1 回到這台') : !m.enabled ? '滑鼠鍵盤只給這台電腦使用' : on ? P.hk('把滑鼠推到螢幕邊緣就會切換；也可以按 Ctrl＋Alt＋2～9') : '目前沒有其他裝置在線上，請先配對，或到練習場試試')),
      N.active ? h('button', { onclick: () => N.switchTo('') }, '↩ 回到這台') : null,
      h('button', { id: 'kvLock', class: N.locked ? 'primary' : '', disabled: !m.enabled, title: P.hk('Ctrl＋Alt＋L'), onclick: () => P.wsSend({ t: 'lock', on: !N.locked }) }, N.locked ? '🔒 已鎖定' : '🔓 鎖定在目前這台'),
      h('button', { onclick: () => global.App.go('practice') }, '🎮 練習場'));
      if (N.controlledBy) this.stat.append(h('span', { class: 'pill warn' }, N.nameOf(N.controlledBy) + ' 正在操作這台'));
      if (global.Scr.sharing.size) this.stat.append(h('span', { class: 'pill warn' }, '👁 ' + [...global.Scr.sharing.keys()].map(N.nameOf).join('、') + ' 正在看畫面'), h('button', { class: 'small', onclick: () => global.Scr.stopSharing() }, '停止分享'));

      global.App.macPerm(this.perm);

      // ---- 排列圖
      const cols = list.map((d) => d.col), rows = list.map((d) => d.row);
      const c0 = Math.min(-2, ...cols), c1 = Math.max(2, ...cols), r0 = Math.min(-1, ...rows), r1 = Math.max(1, ...rows);
      const order = list.filter((d) => !d.blocked).sort((a, b) => a.row - b.row || a.col - b.col || (a.id < b.id ? -1 : 1)).map((d) => d.id);
      const old = this.board.firstChild && [this.board.scrollLeft, this.board.scrollTop];
      this.board.innerHTML = '';
      const inner = h('div', { class: 'kv-grid', style: { width: (c1 - c0 + 1) * CW + 'px', height: (r1 - r0 + 1) * CHH + 'px' } });
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) inner.append(h('div', { class: 'kv-cell', style: { left: (c - c0) * CW + 'px', top: (r - r0) * CHH + 'px' } }));
      const tile = (d, meTile) => {
        const n = meTile ? 1 : order.indexOf(d.id) + 2;
        const el = h('div', { class: 'kv-tile' + (meTile ? ' me' : '') + (d.online ? '' : ' offline') + ((N.active || '') === d.id ? ' active' : '') + (d.virtual ? ' virtual' : ''), 'data-id': d.id, style: { left: (d.col - c0) * CW + 'px', top: (d.row - r0) * CHH + 'px' }, title: meTile ? '這台電腦' : '點兩下切換過去；拖曳可調整位置' },
          h('div', { class: 'scr' }, d.screens.length > 1 ? h('em', {}, d.screens.length + ' 個螢幕') : null, h('b', {}, n <= 9 ? String(n) : ''), h('span', {}, d.name), h('small', {}, meTile ? '這台' : d.blocked ? '已封鎖' : d.online ? d.platform : '離線')), h('div', { class: 'stand' }));
        el.ondblclick = () => N.switchTo(d.id);
        if (!meTile && P.can('KVM', 2)) this.dragTile(el, d, c0, r0, inner, list);
        return el;
      };
      inner.append(tile({ id: '', name: m.name, col: 0, row: 0, online: true, screens: N.screens }, true), ...list.filter((d) => !d.blocked).map((d) => tile(d)));
      this.board.append(inner);
      if (old) [this.board.scrollLeft, this.board.scrollTop] = old; else { this.board.scrollLeft = (inner.offsetWidth - this.board.clientWidth) / 2; this.board.scrollTop = (inner.offsetHeight - this.board.clientHeight) / 2; }

      // ---- 裝置
      this.cards.innerHTML = '';
      if (!list.length) this.cards.append(h('div', { class: 'empty' }, h('div', { class: 'big' }, '🔗'), h('p', {}, '還沒有配對其他裝置'), h('div', { class: 'acts center' }, h('button', { class: 'primary', onclick: () => global.App.go('devices') }, '配對裝置'), h('button', { onclick: () => global.App.go('practice') }, '先用虛擬電腦練習'))));
      list.forEach((d) => {
        const card = h('div', { class: 'dev' + (d.online ? ' on' : ''), 'data-dev': d.id }, h('div', { class: 'nm' }, h('span', { class: 'ic' }, F.PLAT[d.platform] || '🖥'), h('span', { class: 'grow' }, d.name), h('span', { class: 'pill ' + (d.blocked ? 'bad' : d.online ? 'ok' : '') }, d.virtual ? '練習用' : d.blocked ? '已封鎖' : d.online ? '在線上' : '離線')),
          h('small', { class: 'muted' }, d.online && !d.virtual ? '反應時間 ' : '', h('span', { 'data-rtt': d.id }, d.rtt ? d.rtt + ' 毫秒' : ''), !d.online && d.raw && d.raw.last_seen ? '上次連線 ' + F.ago(d.raw.last_seen) : '', d.online && !d.can.control ? '　對方目前不允許被操作' : ''),
          h('div', { class: 'acts tight' },
            h('button', { class: 'small primary', disabled: !d.online || !d.can.control || !m.enabled, onclick: () => N.switchTo(d.id) }, '🖱 切換過去'),
            !d.virtual && P.can('SCR', 1) ? h('button', { class: 'small', disabled: !d.online || !d.can.view, onclick: () => global.App.go('view', d.id) }, '👁 看畫面') : null,
            P.can('XFER', 1) ? h('button', { class: 'small', disabled: !d.online || !d.can.file, onclick: () => global.App.pages.files.pick(d.id) }, '📁 傳檔') : null));
        global.App.dropTarget(card, () => d.online && P.can('XFER', 1), (files) => global.Xfer.send(d.id, files).catch((e) => UI.toast(e.message, 'err')));
        this.cards.append(card);
      });
    },

    dragTile(el, d, c0, r0, inner, list) {
      el.addEventListener('pointerdown', (e) => {
        if (e.button) return;
        const sx = e.clientX, sy = e.clientY, ox = el.offsetLeft, oy = el.offsetTop;
        let moved = false;
        el.setPointerCapture(e.pointerId);
        const mv = (x) => { const dx = x.clientX - sx, dy = x.clientY - sy; if (!moved && Math.hypot(dx, dy) < 6) return; moved = this.drag = true; el.classList.add('drag'); el.style.left = ox + dx + 'px'; el.style.top = oy + dy + 'px'; };
        const up = async () => {
          el.removeEventListener('pointermove', mv); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up);
          this.drag = false;
          if (!moved) return;
          const c = Math.round(el.offsetLeft / CW) + c0, r = Math.round(el.offsetTop / CHH) + r0;
          const other = list.find((x) => x.id !== d.id && x.col === c && x.row === r);
          if ((c === 0 && r === 0) || Math.abs(c) > 9 || Math.abs(r) > 9) { this.draw(); return; }
          const cells = [{ id: d.id, col: c, row: r }];
          if (other) cells.push({ id: other.id, col: d.col, row: d.row });          // 放到別台上面 → 兩台對調
          cells.forEach((x) => { const s = N.sims.get(x.id); if (s) { s.col = x.col; s.row = x.row; } });
          const real = cells.filter((x) => !N.sims.has(x.id));
          try { if (real.length) { await P.api('arrange', { cells: real }); real.forEach((x) => Object.assign(N.dev(x.id), { col: x.col, row: x.row })); } } catch (x) { UI.toast(x.message, 'err'); }
          this.draw(); N.layout();
        };
        el.addEventListener('pointermove', mv); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
      });
    },
  };
  global.App.register('home', Page);
})(window);
