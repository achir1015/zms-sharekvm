/* 傳檔與剪貼簿 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, F = global.F, X = global.Xfer, WEB = !P.desktop;
  const ST = { wait: '等待對方', run: '傳送中', ok: '完成', fail: '失敗', cancel: '已取消' };

  const Page = {
    render(main) {
      this.main = main;
      this.zones = h('div', { class: 'devs', id: 'fileZones' });
      this.jobs = h('div', { id: 'fileJobs' });
      this.clip = h('div', { class: 'card', id: 'fileClip' });
      this.hist = h('div', { class: 'card' });
      main.append(h('div', { class: 'card' }, h('h2', {}, '📁 傳檔'), h('p', { class: 'hint' }, WEB ? (P.touch ? '按「選檔案」挑照片或檔案，直接傳到電腦。' + (P.mobileApp ? '在其他 App 按分享，選「共用鍵鼠螢幕」也可以傳。電腦傳來的檔案會直接存在這台裝置。' : '電腦傳來的檔案會出現在下面，按「儲存」就能留下來。') : '把檔案或資料夾拖到裝置上，或按「選檔案」。對方傳來的檔案會自動下載。') : '把檔案或資料夾拖到裝置上。平常不必開這一頁：在檔案總管拖著檔案靠到螢幕邊緣，會出現放置區，放開就傳過去。'), this.zones, this.jobs), this.inbox = h('div'), this.clip, this.hist);
      if (WEB) global.Web.inboxView(this.inbox);
      this.off = N.on((t, d) => { if (t === 'peers') { this.drawZones(); this.drawClip(); } if (t === 'xfer' || t === 'xferEnd') this.drawJobs(); if (t === 'xferEnd') setTimeout(() => this.drawHist(), 400); if (t === 'clip' || t === 'config') this.drawClip(); if (t === 'clip_in' || t === 'files_in') global.Web.inboxView(this.inbox); });
      this.drawZones(); this.drawJobs(); this.drawClip(); this.drawHist();
    },
    leave() { if (this.off) this.off(); },
    /** 選檔並傳給一台裝置（主控台的「傳檔」也用這個） */
    async pick(id) {
      if (WEB) { global.Web.pick(id); return; }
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
        const z = h('div', { class: 'drop' }, h('div', { class: 'big' }, F.PLAT[d.platform] || '🖥'), h('b', {}, d.name), h('p', { class: 'small' }, d.can.file ? (P.touch ? '' : '拖到這裡') : '對方不收檔案'),
          h('div', { class: 'acts center' }, h('button', { class: 'small', disabled: !d.can.file, onclick: () => this.pick(d.id) }, '選檔案'), P.touch ? null : h('button', { class: 'small', disabled: !d.can.file, onclick: async () => { if (WEB) { global.Web.pick(d.id, true); return; } const p = await P.pickFolder().catch((e) => { UI.toast(e.message, 'err'); return ''; }); if (p) this.sendPaths(d.id, [p]); } }, '選資料夾')));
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
          live ? h('button', { class: 'small', onclick: () => X.cancel(J) }, '取消') : null, J.paths && !WEB ? h('button', { class: 'small', onclick: () => P.reveal(J.paths[0]) }, '開啟位置') : null));
      });
    },
    drawClip() {
      if (WEB) { this.webClip(); return; }
      const m = N.cfg.machine, c = N.lastClip, ro = !P.can('XFER', 2);
      const sel = h('select', { disabled: ro, id: 'clipMode', onchange: async () => { try { await P.api('machine', { clip: sel.value }); UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, [['auto', '複製後立刻同步到所有裝置'], ['follow', '切換到別台時才送過去'], ['off', '不同步']].map(([k, t]) => h('option', { value: k, selected: m.clip === k }, t)));
      const what = !c ? '（開啟程式後還沒有複製過東西）' : c.kind === 'text' ? '文字，' + [...c.text].length + ' 個字' : c.kind === 'image' ? '圖片，' + F.size(c.size) : '檔案 ' + c.files.length + ' 個，' + F.size(c.size);
      this.clip.innerHTML = '';
      this.clip.append(h('h2', {}, '📋 跨裝置剪貼簿'), h('p', { class: 'hint' }, P.hk('在這台按 Ctrl＋C，到另一台按 Ctrl＋V 就能貼上，文字、圖片、檔案都可以。文字與圖片只經過記憶體，檔案暫存三天，都不會存進資料庫；密碼管理程式複製的密碼不會同步。')),
        h('div', { class: 'row-flex' }, h('label', {}, '同步方式 ', sel), h('span', { class: 'grow' }), h('span', { class: 'muted' }, '最近複製：' + what), h('button', { disabled: !c || m.clip === 'off', onclick: () => UI.toast('已送給 ' + N.pushClip() + ' 台裝置', 'ok') }, '再送一次')));
    },
    /** 線上版的剪貼簿：瀏覽器不能在背景讀剪貼簿，所以由使用者貼上或按按鈕 */
    webClip() {
      if (this.clip.firstChild) { this.clipBtn.disabled = !N.list().some((d) => d.online && d.can.clip); return; }
      const W = global.Web, ta = h('textarea', { rows: 3, id: 'webPaste', placeholder: '把文字、圖片貼到這裡，或直接打字，再按「送出」' });
      let got = null;
      const pv = h('p', { class: 'hint small' });
      ta.addEventListener('paste', async (e) => { if (e.clipboardData.getData('text/plain') || !e.clipboardData.files.length) return; e.preventDefault(); try { got = await W.fromPaste(e.clipboardData); pv.textContent = '要送出：' + (got.kind === 'image' ? '圖片，' + F.size(got.blob.size) : '檔案 ' + got.files.length + ' 個'); } catch (x) { UI.toast(x.message, 'err'); } });
      const send = async () => {
        const c = got || (ta.value ? { kind: 'text', text: ta.value } : null);
        if (!c) { UI.toast('還沒有內容', 'err'); return; }
        try { const m = W.setClip(c), ids = N.list().filter((d) => d.online && d.can.clip).map((d) => d.id); if (!ids.length) throw new Error('沒有裝置在線上'); await Promise.all(ids.map((x) => X.sendClip(x, m))); UI.toast('已送出，在那台按 Ctrl＋V 就能貼上', 'ok'); ta.value = ''; got = null; pv.textContent = ''; } catch (e) { UI.toast(e.message, 'err'); }
      };
      this.clipBtn = h('button', { class: 'primary', onclick: () => W.sendClip() }, '📋 送出這台剪貼簿的內容');
      this.clip.append(h('h2', {}, '📋 跨裝置剪貼簿'), h('p', { class: 'hint' }, '電腦上複製的內容會自動送到這裡。要把這台的內容送過去，按下面的按鈕，或貼到格子裡再送出。內容只經過記憶體，不會存下來。'),
        h('div', { class: 'acts' }, this.clipBtn), h('div', { class: 'form', style: { marginTop: '10px' } }, ta, pv), h('div', { class: 'acts' }, h('button', { onclick: send }, '送出格子裡的內容')));
      this.webClip();
    },
    async drawHist() {
      const rows = await P.get('transfers').catch(() => []);
      this.hist.innerHTML = '';
      this.hist.append(h('div', { class: 'row-flex' }, h('h2', { class: 'grow' }, '🕘 傳送紀錄'), WEB ? null : h('button', { class: 'small', onclick: async () => P.openPath((await P.get('machine')).recv_dir) }, '📂 開啟收檔資料夾')),
        rows.length ? h('div', { class: 'table-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['時間', '方向', '裝置', '內容', '大小', '結果'].map((t) => h('th', {}, t))), rows.map((r) => h('tr', { class: r.demo ? 'demo' : '' }, h('td', {}, r.at), h('td', {}, r.dir === 'in' ? '⬇ 收到' : '⬆ 傳出'), h('td', {}, r.peer), h('td', {}, r.kind === 'text' ? '📝 文字（不記內容）' : r.kind === 'image' ? '🖼 圖片' : '📎 ' + r.name), h('td', {}, F.size(r.size)), h('td', {}, ST[r.status]))))) : h('p', { class: 'empty' }, '還沒有紀錄'));
    },
  };
  global.App.register('files', Page);
})(window);
