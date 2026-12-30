/* 傳檔與剪貼簿 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, F = global.F, X = global.Xfer;
  const ST = { wait: '等待對方', run: '傳送中', ok: '完成', fail: '失敗', cancel: '已取消' };

  const Page = {
    render(main) {
      this.main = main;
      this.zones = h('div', { class: 'devs', id: 'fileZones' });
      this.jobs = h('div', { id: 'fileJobs' });
      this.clip = h('div', { class: 'card', id: 'fileClip' });
      this.hist = h('div', { class: 'card' });
      main.append(h('div', { class: 'card' }, h('h2', {}, '📁 傳檔'), h('p', { class: 'hint' }, '把檔案或資料夾拖到裝置上。平常不必開這一頁：在檔案總管拖著檔案靠到螢幕邊緣，會出現放置區，放開就傳過去。'), this.zones, this.jobs), this.clip, this.hist);
      this.off = N.on((t, d) => { if (t === 'peers') { this.drawZones(); this.drawClip(); } if (t === 'xfer' || t === 'xferEnd') this.drawJobs(); if (t === 'xferEnd') setTimeout(() => this.drawHist(), 400); if (t === 'clip' || t === 'config') this.drawClip(); });
      this.drawZones(); this.drawJobs(); this.drawClip(); this.drawHist();
    },
    leave() { if (this.off) this.off(); },
    /** 選檔並傳給一台裝置（主控台的「傳檔」也用這個） */
    async pick(id) {
      let paths = [];
      try { paths = await P.pickFiles('any', true); } catch (e) {        // 沒有原生選檔視窗（測試模式）→ 用網頁的
        const inp = h('input', { type: 'file', multiple: true });
        inp.onchange = () => X.send(id, [...inp.files].map((f) => X.blobFile(f))).catch((x) => UI.toast(x.message, 'err'));
        inp.click(); return;
      }
      if (paths.length) this.sendPaths(id, paths);
    },
    async sendPaths(id, paths) { try { const r = await P.api('send_prepare', { paths }); UI.toast('開始傳給 ' + N.nameOf(id), 'ok'); await X.send(id, r.files.map(X.hostFile)); } catch (e) { UI.toast(e.message, 'err'); } },
    drawZones() {
      this.zones.innerHTML = '';
      const l = N.list().filter((d) => d.online);
      if (!l.length) this.zones.append(h('p', { class: 'empty' }, '目前沒有其他裝置在線上'));
      l.forEach((d) => {
        const z = h('div', { class: 'drop' }, h('div', { class: 'big' }, F.PLAT[d.platform] || '🖥'), h('b', {}, d.name), h('p', { class: 'small' }, d.can.file ? '拖到這裡' : '對方不收檔案'),
          h('div', { class: 'acts center' }, h('button', { class: 'small', disabled: !d.can.file, onclick: () => this.pick(d.id) }, '選檔案'), h('button', { class: 'small', disabled: !d.can.file, onclick: async () => { const p = await P.pickFolder().catch((e) => { UI.toast(e.message, 'err'); return ''; }); if (p) this.sendPaths(d.id, [p]); } }, '選資料夾')));
        global.App.dropTarget(z, () => d.can.file, (files) => X.send(d.id, files).catch((e) => UI.toast(e.message, 'err')));
        this.zones.append(z);
      });
    },
    drawJobs() {
      this.jobs.innerHTML = '';
      X.jobs.filter((j) => j.kind === 'file' || j.status === 'run').slice(0, 12).forEach((J) => {
        const pct = F.pct(J.done, J.total) || (J.status === 'ok' ? 100 : 0), live = J.status === 'run' || J.status === 'wait';
        const sp = live && J.done ? F.speed(J.done / ((Date.now() - J.at) / 1000)) : '';
        this.jobs.append(h('div', { class: 'job ' + J.status }, h('span', {}, J.dir === 'out' ? '⬆' : '⬇'), h('div', { class: 'grow' }, h('b', {}, J.name || '剪貼簿內容'), h('small', { class: 'muted' }, (J.dir === 'out' ? '　傳給 ' : '　來自 ') + J.peer + '　' + F.size(J.total) + '　' + ST[J.status] + (J.err ? '：' + J.err : '') + (sp ? '　' + sp : '')), live ? h('div', { class: 'prog-bar' }, h('i', { style: { width: pct + '%' } })) : null),
          live ? h('button', { class: 'small', onclick: () => X.cancel(J) }, '取消') : null, J.paths ? h('button', { class: 'small', onclick: () => P.reveal(J.paths[0]) }, '開啟位置') : null));
      });
    },
    drawClip() {
      const m = N.cfg.machine, c = N.lastClip, ro = !P.can('XFER', 2);
      const sel = h('select', { disabled: ro, id: 'clipMode', onchange: async () => { try { await P.api('machine', { clip: sel.value }); UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, [['auto', '複製後立刻同步到所有裝置'], ['follow', '切換到別台時才送過去'], ['off', '不同步']].map(([k, t]) => h('option', { value: k, selected: m.clip === k }, t)));
      const what = !c ? '（開啟程式後還沒有複製過東西）' : c.kind === 'text' ? '文字，' + [...c.text].length + ' 個字' : c.kind === 'image' ? '圖片，' + F.size(c.size) : '檔案 ' + c.files.length + ' 個，' + F.size(c.size);
      this.clip.innerHTML = '';
      this.clip.append(h('h2', {}, '📋 跨裝置剪貼簿'), h('p', { class: 'hint' }, P.hk('在這台按 Ctrl＋C，到另一台按 Ctrl＋V 就能貼上，文字、圖片、檔案都可以。文字與圖片只經過記憶體，檔案暫存三天，都不會存進資料庫；密碼管理程式複製的密碼不會同步。')),
        h('div', { class: 'row-flex' }, h('label', {}, '同步方式 ', sel), h('span', { class: 'grow' }), h('span', { class: 'muted' }, '最近複製：' + what), h('button', { disabled: !c || m.clip === 'off', onclick: () => UI.toast('已送給 ' + N.pushClip() + ' 台裝置', 'ok') }, '再送一次')));
    },
    async drawHist() {
      const rows = await P.get('transfers').catch(() => []);
      this.hist.innerHTML = '';
      this.hist.append(h('div', { class: 'row-flex' }, h('h2', { class: 'grow' }, '🕘 傳送紀錄'), h('button', { class: 'small', onclick: async () => P.openPath((await P.get('machine')).recv_dir) }, '📂 開啟收檔資料夾')),
        rows.length ? h('div', { class: 'table-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['時間', '方向', '裝置', '內容', '大小', '結果'].map((t) => h('th', {}, t))), rows.map((r) => h('tr', { class: r.demo ? 'demo' : '' }, h('td', {}, r.at), h('td', {}, r.dir === 'in' ? '⬇ 收到' : '⬆ 傳出'), h('td', {}, r.peer), h('td', {}, r.kind === 'text' ? '📝 文字（不記內容）' : r.kind === 'image' ? '🖼 圖片' : '📎 ' + r.name), h('td', {}, F.size(r.size)), h('td', {}, ST[r.status]))))) : h('p', { class: 'empty' }, '還沒有紀錄'));
    },
  };
  global.App.register('files', Page);
})(window);
