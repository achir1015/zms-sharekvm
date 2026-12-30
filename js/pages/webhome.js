/* 線上版的主控台：看得到哪些電腦在線上，按一下就看畫面並操作；收到的剪貼簿與檔案也在這裡。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, F = global.F, W = global.Web;
  if (P.desktop) return;
  const RELEASE = 'https://github.com/achir1015/zms-sharekvm/releases/latest';
  const err = (e) => UI.toast(e.message, 'err');

  /** 收到的剪貼簿與檔案（主控台、傳檔頁共用） */
  W.inboxView = function (box) {
    box.innerHTML = '';
    const c = W.clipIn;
    if (c) {
      box.append(h('div', { class: 'card', id: 'webClipIn' }, h('h2', {}, '📥 對方複製的內容'), c.kind === 'text' ? h('div', { class: 'clip-text' }, c.text.slice(0, 2000)) : h('img', { class: 'clip-img', alt: '收到的圖片', src: c.url || (c.url = URL.createObjectURL(c.blob)) }),
        h('div', { class: 'acts' }, h('button', { class: c.done ? '' : 'primary', onclick: () => W.takeClip().then(() => UI.toast('已複製，可以貼上了', 'ok'), err) }, c.done ? '✅ 已在剪貼簿（再複製一次）' : '📋 複製到這台'),
          c.kind === 'image' ? h('button', { onclick: () => W.download(c.blob, '剪貼簿圖片.png') }, '💾 存成圖片') : null)));
    }
    if (W.files.length) box.append(h('div', { class: 'card', id: 'webFiles' }, h('h2', {}, '📁 收到的檔案'), h('p', { class: 'hint small' }, P.mobileApp ? '已經存在這台裝置，打開「檔案」App →「我的 ' + P.platformName() + '」→「共用鍵鼠螢幕」也找得到。' : '關掉或重新整理網頁後就會消失，請先儲存。'),
      W.files.slice(0, 30).map((r) => h('div', { class: 'job' + (r.saved ? ' ok' : '') }, h('span', {}, r.saved ? '✅' : '📄'), h('div', { class: 'grow' }, h('b', {}, r.name), h('small', { class: 'muted' }, '　來自 ' + r.peer + '　' + F.size(r.size))),
        W.open ? h('button', { class: 'small', onclick: () => W.open(r.id).catch(err) }, '打開') : null, W.open ? h('button', { class: 'small', onclick: () => W.save(r.id).catch(err) }, '分享') : h('button', { class: r.saved ? 'small' : 'small primary', onclick: () => W.save(r.id).catch(err) }, r.saved ? '再存一次' : '💾 儲存'), h('button', { class: 'small', title: W.open ? '從這台裝置刪除' : '從清單清除', onclick: () => W.drop(r.id) }, W.open ? '🗑' : '✕')))));
  };
  /** 選檔並傳給一台裝置 */
  W.pick = function (id, folder) {
    const inp = h('input', { type: 'file', multiple: true });
    if (folder) inp.webkitdirectory = true;
    inp.onchange = () => { if (inp.files.length) { UI.toast('開始傳給 ' + N.nameOf(id), 'ok'); global.Xfer.send(id, [...inp.files].map((f) => global.Xfer.blobFile(f, f.webkitRelativePath || f.name))).then(() => UI.toast('已傳給 ' + N.nameOf(id), 'ok'), err); } };
    inp.click();
  };
  W.sendClip = async function (id) {
    try {
      const c = await W.readClip();
      if (!c) { UI.toast('剪貼簿是空的', 'err'); return; }
      const m = W.setClip(c), ids = id ? [id] : N.list().filter((d) => d.online && d.can.clip).map((d) => d.id);
      if (!ids.length) throw new Error('沒有可以接收剪貼簿的裝置在線上');
      await Promise.all(ids.map((x) => global.Xfer.sendClip(x, m)));
      UI.toast('已放進 ' + ids.map(N.nameOf).join('、') + ' 的剪貼簿', 'ok');
    } catch (e) { err(e); }
  };

  const Page = {
    render(main) {
      this.stat = h('div', { class: 'kv-status', id: 'kvStatus' });
      this.inbox = h('div');
      this.cards = h('div', { class: 'devs big', id: 'kvDevs' });
      this.logBox = h('div', { class: 'log', id: 'kvLog' });
      main.append(this.stat, this.inbox, h('div', { class: 'card' }, h('h2', {}, '🖥 我的電腦與裝置'), this.cards),
        h('div', { class: 'grid2' }, h('div', { class: 'card' }, h('h2', {}, '🕘 即時紀錄'), this.logBox),
          h('div', { class: 'card', id: 'webNote' }, h('h2', {}, P.touch ? '📱 手機、平板可以做的事' : '🌐 線上版可以做的事'), h('ul', {}, h('li', {}, P.mobileApp ? '看電腦的畫面並直接操作' : '看電腦的畫面並直接操作，不用安裝程式'), h('li', {}, '和電腦共用剪貼簿、互傳檔案'), h('li', {}, '不在同一個網路也能連，內容全程加密')),
            h('p', { class: 'hint' }, P.mobileApp ? '在「照片」「檔案」等 App 按分享，選「共用鍵鼠螢幕」，就能直接傳到電腦。' : '瀏覽器不能接管整台電腦的滑鼠鍵盤。要「滑鼠推到螢幕邊緣就換到另一台」，兩台都要安裝電腦版。'),
            h('div', { class: 'acts' }, P.touch ? null : h('button', { onclick: () => P.openUrl(RELEASE) }, '⬇ 下載 Windows／Mac 版'), h('button', { onclick: () => global.App.go('practice') }, '🎮 用虛擬電腦練習')))));
      this.off = N.on((t) => { if (['peers', 'config', 'state'].includes(t)) this.draw(); if (t === 'rtt') this.rtts(); if (t === 'log') this.logs(); if (t === 'clip_in' || t === 'files_in') W.inboxView(this.inbox); });
      this.draw(); this.logs(); W.inboxView(this.inbox);
    },
    leave() { if (this.off) this.off(); },
    logs() { this.logBox.innerHTML = ''; if (!N.logs.length) this.logBox.append(h('p', { class: 'muted small' }, '還沒有紀錄')); N.logs.slice(0, 30).forEach((l) => this.logBox.append(h('div', { class: l.cls }, h('span', { class: 'muted' }, l.at + '　'), l.text))); },
    rtts() { N.list().forEach((d) => { const e = this.cards.querySelector('[data-rtt="' + d.id + '"]'); if (e) e.textContent = d.rtt ? '反應時間 ' + d.rtt + ' 毫秒　' : ''; }); },
    draw() {
      if (!N.cfg) return;
      const l = N.list(), on = l.filter((d) => d.online && !d.virtual), g = N.cfg.group;
      this.stat.innerHTML = '';
      this.stat.className = 'kv-status' + (on.length ? '' : g ? ' away' : ' off');
      this.stat.append(h('div', { class: 'grow' }, h('b', {}, on.length ? on.length + ' 台裝置在線上' : g ? '等待電腦上線' : '還沒有配對電腦'),
        h('small', {}, on.length ? '選一台，按「看畫面並操作」' : g ? (N.error || '請確認電腦已開機，而且「共用鍵盤滑鼠螢幕工具」正在執行') : '在電腦版按「產生配對碼」，再到這裡輸入 10 個數字')),
      g ? null : h('button', { class: 'primary big', onclick: () => global.App.go('devices') }, '🔗 配對電腦'),
      on.length ? h('button', { onclick: () => W.sendClip() }, '📋 把這台的剪貼簿送過去') : null);
      this.cards.innerHTML = '';
      if (!l.length) this.cards.append(h('div', { class: 'empty' }, h('div', { class: 'big' }, '🔗'), h('p', {}, '還沒有配對的電腦')));
      l.forEach((d) => {
        const why = !d.online || d.can.view ? '' : /Windows|Mac/.test(d.platform) ? '對方設定不讓人看畫面' : '可以互傳檔案與剪貼簿';
        const card = h('div', { class: 'dev' + (d.online ? ' on' : ''), 'data-dev': d.id }, h('div', { class: 'nm' }, h('span', { class: 'ic' }, F.PLAT[d.platform] || '🖥'), h('span', { class: 'grow' }, d.name), h('span', { class: 'pill ' + (d.blocked ? 'bad' : d.online ? 'ok' : '') }, d.virtual ? '練習用' : d.blocked ? '已封鎖' : d.online ? '在線上' : '離線')),
          h('small', { class: 'muted' }, h('span', { 'data-rtt': d.id }, d.rtt ? '反應時間 ' + d.rtt + ' 毫秒　' : ''), !d.online && d.raw && d.raw.last_seen ? '上次連線 ' + F.ago(d.raw.last_seen) : '', why),
          h('div', { class: 'acts tight' }, h('button', { class: 'primary', disabled: !d.online || !d.can.view, onclick: () => global.App.go('view', d.id) }, '👁 看畫面並操作'),
            h('button', { disabled: !d.online || !d.can.file, onclick: () => W.pick(d.id) }, '📁 傳檔'), h('button', { disabled: !d.online || !d.can.clip, title: '把這台剪貼簿的內容送過去', onclick: () => W.sendClip(d.id) }, '📋 送剪貼簿')));
        global.App.dropTarget(card, () => d.online && d.can.file, (fs) => global.Xfer.send(d.id, fs).catch(err));
        this.cards.append(card);
      });
    },
  };
  global.App.register('home', Page);
})(window);
