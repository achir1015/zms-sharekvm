/* 配對裝置：配對碼、固定碼、IP 直連、每台裝置的權限 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net, F = global.F, Pair = global.Pair, WEB = !P.desktop;

  const Page = {
    render(main) {
      this.main = main;
      const ro = !P.can('DEV', 2);
      this.inv = h('div', { id: 'pairInvite' });
      this.list = h('div', { class: 'card', id: 'pairList' });
      if (ro) main.append(h('div', { class: 'card' }, h('p', { class: 'hint' }, '您可以看裝置清單；配對與移除需要「裝置配對」的維護權限。')));
      else if (WEB) main.append(h('div', { class: 'grid2' }, this.joinCard(), h('div', { class: 'card', id: 'pairMake' }, h('h2', {}, '② 或在這台產生配對碼'), this.inv)), this.fixedCard());      // 線上版通常是「輸入電腦上的配對碼」
      else main.append(h('div', { class: 'grid2' }, h('div', { class: 'card', id: 'pairMake' }, h('h2', {}, '① 在這台產生配對碼'), this.inv), this.joinCard()), h('div', { class: 'grid2' }, this.fixedCard(), this.directCard()));
      main.append(this.list);
      this.off = N.on((t) => { if (['peers', 'config', 'state'].includes(t)) this.drawList(); });
      if (!ro) this.drawInvite();
      this.drawList();
    },
    leave() { if (this.off) this.off(); clearInterval(this.tm); Pair.cancel(); },

    drawInvite(msg) {
      const I = Pair.invite;
      clearInterval(this.tm);
      this.inv.innerHTML = '';
      if (!I) {
        this.inv.append(h('p', { class: 'hint' }, '在另一台裝置輸入這組數字就能配對。10 分鐘內有效、只能用一次。'), msg ? h('p', { class: 'err-msg' }, msg) : null,
          h('button', { class: 'primary big', id: 'btnInvite', onclick: () => this.invite() }, '產生配對碼'));
        return;
      }
      const left = h('span');
      const upd = () => { const s = Math.max(0, Math.round((I.until - Date.now()) / 1000)); left.textContent = '剩 ' + Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
      upd(); this.tm = setInterval(upd, 1000);
      this.inv.append(h('div', { class: 'code10' }, h('span', {}, I.room), h('span', {}, I.pin.slice(0, 3)), h('span', {}, I.pin.slice(3))),
        h('p', { class: 'hint' }, left, I.online ? '　等待另一台輸入…' : WEB ? '　⚠ 連不到配對伺服器，請檢查網路' : '　⚠ 連不到配對伺服器，另一台請用「IP 直連」配對'), msg ? h('p', { class: 'err-msg' }, msg) : null,
        h('button', { onclick: () => { Pair.cancel(); this.drawInvite(); } }, '取消'));
    },
    async invite() {
      const self = this;
      await Pair.create({
        changed: () => { self.drawInvite(self.note); self.note = ''; },
        ask: (name, plat) => UI.confirm('「' + name + '」（' + plat + '）的配對碼正確。\n\n允許後，' + (WEB ? '這台就能和它互傳剪貼簿與檔案；如果它是電腦，也能看畫面並操作。' : '它就能操作這台電腦、看畫面、同步剪貼簿與傳檔（之後可以逐項關閉）。'), '允許', '允許這台裝置加入？'),
        done: (name) => { UI.toast('已和「' + name + '」配對完成', 'ok'); self.drawInvite(); },
        fail: (m) => { UI.toast(m, 'err'); self.note = m; self.drawInvite(m); },
      });
      this.drawInvite();
    },
    async swap() { return !N.cfg.group || UI.confirm('這台已經在一個配對群組裡。加入新的群組後，原本配對的裝置要重新配對。', '改加入新的', '換到新的群組？'); },

    joinCard() {
      const code = h('input', { id: 'joinCode', class: 'code-in10', inputmode: 'numeric', maxlength: 14, placeholder: '0000 000 000', autocomplete: 'off' });
      const addr = h('input', { placeholder: '（選填）對方 IP，例如 192.168.10.25' });
      const st = h('p', { class: 'hint' }, WEB ? '在電腦版打開「配對裝置」，按「產生配對碼」，把 10 個數字輸入到這裡。' : '看另一台畫面上的 10 個數字，輸入到這裡。');
      code.addEventListener('input', () => { const d = code.value.replace(/\D/g, '').slice(0, 10); code.value = [d.slice(0, 4), d.slice(4, 7), d.slice(7)].filter(Boolean).join(' '); });
      const btn = h('button', { class: 'primary big', onclick: async () => {
        if (!(await this.swap())) return;
        btn.disabled = true; st.className = 'hint';
        try { const n = await Pair.join(code.value, addr.value.trim(), (s) => { st.textContent = s; }); st.textContent = '✅ 已和「' + n + '」配對'; UI.toast('配對完成', 'ok'); code.value = ''; } catch (e) { st.className = 'err-msg'; st.textContent = e.message; }
        btn.disabled = false;
      } }, '加入');
      code.addEventListener('keydown', (e) => { if (e.key === 'Enter') btn.click(); });
      return h('div', { class: 'card', id: 'pairJoin' }, h('h2', {}, WEB ? '① 輸入電腦上的配對碼' : '② 或輸入另一台的配對碼'), h('div', { class: 'row-flex' }, code, btn), st, WEB ? null : h('details', {}, h('summary', {}, '沒有外網？用 IP 直連配對'), h('p', { class: 'hint small' }, '對方要先在「IP 直連」打開開放，兩個網段之間要能互通。'), addr));
    },
    fixedCard() {
      const code = h('input', { id: 'fixedCode', placeholder: '至少 12 個字，每台輸入同一組', autocomplete: 'off' });
      return h('div', { class: 'card', id: 'pairFixed' }, h('h2', {}, '🔑 固定碼（自己的多台裝置）'), h('p', { class: 'hint' }, '每台輸入同一組固定碼，就自動連在一起。知道固定碼的人就能操作您的電腦，請當成密碼保管。'),
        h('div', { class: 'row-flex' }, h('div', { class: 'grow' }, code), h('button', { onclick: () => { code.value = Pair.suggest(); } }, '🎲 幫我想'), h('button', { class: 'primary', onclick: async (e) => { if (!(await this.swap())) return; const b = e.target; b.disabled = true; try { await Pair.fixed(code.value); UI.toast('已套用固定碼，其他裝置輸入同一組就會連上', 'ok'); } catch (x) { UI.toast(x.message, 'err'); } b.disabled = false; } }, '套用')));
    },
    directCard() {
      const box = h('div', { class: 'card', id: 'pairDirect' }, h('h2', {}, '🏢 IP 直連（公司跨網段、沒有外網）'));
      const draw = async () => {
        const r = await P.get('machine'), m = r.machine;
        box.replaceChildren(box.firstChild);
        const ck = h('input', { type: 'checkbox', checked: m.direct, onchange: async () => { try { await P.api('machine', { direct: ck.checked }); if (ck.checked) UI.toast(P.isMac() ? '如果跳出防火牆或區域網路的詢問，請按「允許」' : 'Windows 可能會詢問防火牆，請按「允許存取」', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } draw(); } });
        const ip = h('input', { placeholder: '例如 192.168.10.25' });
        box.append(h('label', {}, ck, ' 開放這台被直連（連接埠 ' + m.direct_port + '）'), r.direct_error ? h('p', { class: 'err-msg' }, r.direct_error) : null,
          h('p', { class: 'hint small' }, '這台的 IP：' + (r.addrs.join('、') || '（沒有網路）') + '。只交換加密的連線資料，沒有配對的電腦連不進來。'),
          h('div', { class: 'row-flex' }, h('div', { class: 'grow' }, ip), h('button', { onclick: async () => {
            try { const o = await N.direct(ip.value.trim()); await new Promise((x) => setTimeout(x, 1500)); await P.api('device_update', { device_id: o.id, addr: ip.value.trim() }); UI.toast('已連上「' + o.name + '」，之後會自動用這個 IP 連線', 'ok'); } catch (e) { UI.toast(e.message, 'err'); }
          } }, '連到已配對的裝置')));
      };
      draw().catch((e) => box.append(h('p', { class: 'err-msg' }, e.message)));
      return box;
    },

    drawList() {
      if (!N.cfg) return;
      const ro = !P.can('DEV', 2), devs = N.list().filter((d) => !d.virtual);
      const set = async (d, k, v) => { try { N.cfg.devices = await P.api('device_update', { device_id: d.id, [k]: v }); } catch (e) { UI.toast(e.message, 'err'); } };
      this.list.innerHTML = '';
      const S = { off: ['', '尚未配對'], connecting: ['warn', '連線中'], on: ['ok', '已上線'] }[N.state];
      this.list.append(h('div', { class: 'row-flex' }, h('h2', { class: 'grow' }, '已配對的裝置'), h('span', { class: 'pill ' + S[0] }, S[1]), N.cfg.group && !ro ? h('button', { class: 'small danger', onclick: async () => { if (await UI.confirm('離開後，這台不能再和其他裝置互相操作，要重新配對。', '離開群組', '離開配對群組？')) P.api('group_leave').catch((e) => UI.toast(e.message, 'err')); } }, '離開群組') : null), N.error ? h('p', { class: 'hint small' }, '⚠ ' + N.error) : null);
      if (!devs.length) { this.list.append(h('p', { class: 'empty' }, N.cfg.group ? '已有配對群組，等待其他裝置上線…' : '還沒有配對的裝置')); return; }
      const PERMS = WEB ? ['allow_clip', 'allow_file'] : ['allow_control', 'allow_view', 'allow_clip', 'allow_file'];
      this.list.append(h('div', { class: 'table-wrap' }, h('table', { class: 'grid' }, h('tr', {}, (WEB ? ['裝置', '狀態', '剪貼簿', '收它的檔案', ''] : ['裝置', '狀態', '可操作這台', '可看畫面', '剪貼簿', '收它的檔案', '滑鼠速度', '']).map((t) => h('th', {}, t))),
        devs.map((d) => h('tr', {}, h('td', {}, (F.PLAT[d.platform] || '🖥') + ' ' + d.name), h('td', {}, d.blocked ? '已封鎖' : d.online ? '在線上　' + d.rtt + ' 毫秒' : '離線'),
          PERMS.map((k) => h('td', {}, h('input', { type: 'checkbox', checked: !!d.raw[k], disabled: ro, onchange: (e) => set(d, k, e.target.checked) }))),
          WEB ? null : h('td', {}, h('input', { type: 'range', min: 0.4, max: 2.5, step: 0.1, value: d.speed, disabled: !P.can('KVM', 2), title: d.speed + ' 倍', onchange: (e) => set(d, 'speed', e.target.value) })),
          h('td', {}, ro ? null : h('button', { class: 'small', onclick: (e) => UI.menu(e.target, [
            { text: '改名稱', run: async () => { const v = await UI.prompt('這台裝置要顯示的名稱', d.name, '改名稱'); if (v !== null) set(d, 'alias', v); } },
            { text: d.blocked ? '解除封鎖' : '封鎖（不再連線）', run: () => set(d, 'blocked', !d.blocked) },
            { text: '從清單移除', run: async () => { if (await UI.confirm('只從清單移除。對方仍知道群組金鑰，再連上時會重新出現；要永久拒絕請用「封鎖」，或離開群組重新配對。', '移除')) { try { N.cfg.devices = await P.api('device_update', { device_id: d.id, remove: true }); } catch (x) { UI.toast(x.message, 'err'); } } } },
          ]) }, '⋯')))))));
    },
  };
  global.App.register('devices', Page);
})(window);
