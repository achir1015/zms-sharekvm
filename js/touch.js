/* 線上版看畫面時的操作工具：手指手勢、縮放、下方的按鍵列與打字格。
 *  直接點：點哪裡就按哪裡；觸控板：手指移動游標，點一下按游標所在的地方。
 *  兩種都一樣：長按或兩指點一下＝右鍵、兩指滑動＝捲動、兩指張合＝放大、點一下再按住拖＝拖曳。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI, P = global.Platform, N = global.Net;
  const PAIR = { ControlLeft: 'MetaLeft', MetaLeft: 'ControlLeft' };
  const T = {};

  /** page：看畫面頁；需要 page.stage／pan（會縮放的那層）／out／pos／screen／view()（畫面元素） */
  T.attach = function (page) {
    const st = page.stage, pts = new Map();
    let z = 1, tx = 0, ty = 0, mode = '', dbl = false, timer = 0, last = { t: 0, x: 0, y: 0, p: null }, two = null, cur = null, startP = null;
    const dot = h('i', { class: 'touch-cur' });
    st.append(dot);
    const pad = () => N.cfg.machine.touch === 'pad';
    const apply = () => {
      const w = st.clientWidth, hh = st.clientHeight;
      z = Math.max(1, Math.min(6, z)); tx = Math.min(0, Math.max(w - w * z, tx)); ty = Math.min(0, Math.max(hh - hh * z, ty));
      page.pan.style.transform = z === 1 ? '' : 'translate(' + tx + 'px,' + ty + 'px) scale(' + z + ')';
      draw();
    };
    const k = () => { const r = page.box2(); return r && r.k; };                                     // 畫面 1 點＝對方幾點
    function draw() {
      const r = cur && pad() && page.live() && page.box2();
      dot.style.display = r ? 'block' : 'none';
      if (r) { const o = st.getBoundingClientRect(); dot.style.transform = 'translate(' + (r.x - o.left + (cur[0] - r.s.x) / r.k) + 'px,' + (r.y - o.top + (cur[1] - r.s.y) / r.k) + 'px)'; }
    }
    /** 觸控板：游標跑出畫面看得到的範圍時，畫面跟著移 */
    function follow() {
      const r = page.box2(); if (!r || z === 1) return;
      const o = st.getBoundingClientRect(), x = r.x - o.left + (cur[0] - r.s.x) / r.k, y = r.y - o.top + (cur[1] - r.s.y) / r.k, m = 40;
      if (x < m) tx += m - x; if (x > o.width - m) tx -= x - (o.width - m); if (y < m) ty += m - y; if (y > o.height - m) ty -= y - (o.height - m);
      apply();
    }
    const at = (e) => { if (!pad()) return page.pos(e); const s = page.screen(); if (!cur && s) cur = [Math.round(s.x + s.w / 2), Math.round(s.y + s.h / 2)]; return cur; };
    const click = (b, p) => { if (p) { page.out([['m', p[0], p[1]]]); page.chord([['b', b, 1], ['b', b, 0]]); } };
    const long = () => { if (mode) return; mode = 'done'; if (navigator.vibrate) navigator.vibrate(25); click('2', startP); };
    const mid = () => { const a = [...pts.values()]; return { x: (a[0].x + a[1].x) / 2, y: (a[0].y + a[1].y) / 2, d: Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y) }; };
    const scroll = (dx, dy) => { if (Math.abs(dx) + Math.abs(dy) >= 1) page.out([['w', Math.round(-dx * 3), Math.round(dy * 3)]]); };

    st.addEventListener('pointerdown', (e) => {
      if (e.pointerType !== 'touch' || !page.live()) return;
      e.preventDefault();
      try { st.setPointerCapture(e.pointerId); } catch (x) { /* 手指已離開 */ }
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY });
      if (pts.size === 1) {
        mode = ''; two = null; startP = at(e);
        dbl = e.timeStamp - last.t < 350 && Math.hypot(e.clientX - last.x, e.clientY - last.y) < 36;
        if (dbl && last.p) startP = last.p;                                                           // 點兩下：第二下對準第一下的位置，才會算「按兩下」
        clearTimeout(timer); timer = setTimeout(long, 550);
      } else if (pts.size === 2) { clearTimeout(timer); if (mode === 'drag') page.out([['b', '0', 0]]); mode = 'two'; two = Object.assign(mid(), { z, tx, ty, t: e.timeStamp, kind: '' }); two.lx = two.x; two.ly = two.y; }
    });
    st.addEventListener('pointermove', (e) => {
      const p = pts.get(e.pointerId);
      if (!p) return;
      const dx = e.clientX - p.x, dy = e.clientY - p.y;
      p.x = e.clientX; p.y = e.clientY;
      if (mode === 'two' && pts.size === 2) {
        const m = mid(), o = st.getBoundingClientRect();
        if (!two.kind) { if (Math.abs(m.d - two.d) > 26) two.kind = 'zoom'; else if (Math.hypot(m.x - two.x, m.y - two.y) > 12) { two.kind = 'scroll'; const q = pad() ? at(e) : page.pos({ clientX: two.x, clientY: two.y }); if (q) page.out([['m', q[0], q[1]]]); } }
        if (two.kind === 'zoom') { const nz = Math.max(1, Math.min(6, two.z * m.d / two.d)), ax = (two.x - o.left - two.tx) / two.z, ay = (two.y - o.top - two.ty) / two.z; z = nz; tx = m.x - o.left - ax * nz; ty = m.y - o.top - ay * nz; apply(); }
        if (two.kind === 'scroll') scroll(m.x - two.lx, m.y - two.ly);
        two.lx = m.x; two.ly = m.y;
        return;
      }
      if (pts.size !== 1 || mode === 'done' || mode === 'two') return;
      if (!mode) {
        if (Math.hypot(p.x - p.sx, p.y - p.sy) < 9) return;
        clearTimeout(timer);
        if (dbl && startP) { mode = 'drag'; page.out([['m', startP[0], startP[1]], ['b', '0', 1]]); } else if (pad()) mode = 'move'; else if (z > 1) mode = 'pan'; else { mode = 'scroll'; if (startP) page.out([['m', startP[0], startP[1]]]); }
      }
      if (mode === 'pan') { tx += dx; ty += dy; apply(); } else if (mode === 'scroll') scroll(dx, dy); else if (pad()) {
        const s = page.screen(), f = k() * (1 + Math.min(1.2, Math.hypot(dx, dy) / 14));             // 慢慢移比較準，快速移跑得遠
        cur = [Math.max(s.x, Math.min(s.x + s.w - 1, cur[0] + dx * f)), Math.max(s.y, Math.min(s.y + s.h - 1, cur[1] + dy * f))];
        page.out([['m', Math.round(cur[0]), Math.round(cur[1])]]); follow(); draw();
      } else if (mode === 'drag') { const q = page.pos(e); if (q) page.out([['m', q[0], q[1]]]); }
    });
    const up = (e) => {
      if (!pts.delete(e.pointerId)) return;
      clearTimeout(timer);
      if (mode === 'two') { if (!pts.size) { if (!two.kind && e.type === 'pointerup' && e.timeStamp - two.t < 400) click('2', pad() ? at(e) : page.pos({ clientX: two.x, clientY: two.y })); mode = ''; } return; }
      if (pts.size) return;
      if (mode === 'drag') page.out([['b', '0', 0]]);
      if (!mode && e.type === 'pointerup' && startP) { const p = startP.map(Math.round); click('0', p); last = { t: e.timeStamp, x: e.clientX, y: e.clientY, p: pad() ? null : p }; } else last.t = 0;
      mode = '';
    };
    st.addEventListener('pointerup', up); st.addEventListener('pointercancel', up);
    return { reset() { z = 1; tx = ty = 0; cur = null; pts.clear(); clearTimeout(timer); mode = ''; apply(); }, fit() { z = 1; apply(); }, draw: apply };
  };

  // ================================================================ 按鍵列
  T.bar = function (page) {
    const mods = new Set(), W = global.Web;
    const mac = () => page.plat() === 'Mac';
    /** 想讓對方收到 code，要送哪一個（連線引擎會依平台對調 Ctrl 和 ⌘） */
    const want = (code) => (PAIR[code] && N.swap(page.plat(), [['k', code, 1]])[0][1] !== code ? PAIR[code] : code);
    const primary = () => want(mac() ? 'MetaLeft' : 'ControlLeft');
    page.chord = (evs) => {
      const m = [...mods].map(want);
      page.out([...m.map((c) => ['k', c, 1]), ...evs, ...m.reverse().map((c) => ['k', c, 0])]);
      if (mods.size) { mods.clear(); draw(); }
    };
    const tap = (code) => page.chord([['k', code, 1], ['k', code, 0]]);
    const combo = (...codes) => { const c = codes.map(want); page.out([...c.map((x) => ['k', x, 1]), ...c.reverse().map((x) => ['k', x, 0])]); };
    page.primaryKey = (code) => { const p = primary(); page.out([['k', p, 1], ['k', code, 1], ['k', code, 0], ['k', p, 0]]); };

    // ---- 打字格：看得到輸入法正在組的字，選好字就送過去
    const Z = '\u200b';
    const ta = h('textarea', { class: 'kb-in', id: 'kbIn', rows: 1, placeholder: '在這裡打字，會打到對方電腦', autocomplete: 'off', autocorrect: 'off', autocapitalize: 'off', spellcheck: 'false', 'aria-label': '打字到對方電腦' });
    let composing = false;
    const rest = () => { ta.value = document.activeElement === ta ? Z : ''; };
    const flush = () => {
      if (composing) return;
      const v = ta.value;
      if (!v) { if (document.activeElement === ta) tap('Backspace'); rest(); return; }                   // 前面的隱形字被刪掉＝按了倒退鍵
      const s = v.split(Z).join('');
      if (s) for (const part of s.split(/(\n)/)) {
        if (part === '\n') tap('Enter'); else if (part && mods.size && /^[a-z0-9]$/i.test(part)) tap((/\d/.test(part) ? 'Digit' : 'Key') + part.toUpperCase()); else if (part) page.out([['t', part]]);
      }
      if (v !== Z) rest();
    };
    ta.addEventListener('focus', () => { rest(); ta.setSelectionRange(ta.value.length, ta.value.length); });
    ta.addEventListener('blur', () => { composing = false; flush(); ta.value = ''; });
    ta.addEventListener('compositionstart', () => { composing = true; });
    ta.addEventListener('compositionend', () => { composing = false; setTimeout(flush, 0); });
    ta.addEventListener('input', (e) => { if (!e.isComposing) flush(); });
    ta.addEventListener('keydown', (e) => {
      if (e.isComposing || e.keyCode === 229) return;
      if (/^(Enter|Tab|Escape|Arrow\w+|Delete|Home|End|Page\w+|F\d+)$/.test(e.key) && e.code) { e.preventDefault(); tap(e.code); }
    });

    const b = (t, fn, o) => h('button', Object.assign({ class: 'kb', onclick: fn }, o), t);
    const mod = (code, w, m) => { const el = b('', () => { if (mods.has(code)) mods.delete(code); else mods.add(code); draw(); }, { 'data-mod': code }); el.label = () => (mac() ? m : w); return el; };
    const M = [mod('ControlLeft', 'Ctrl', '⌃'), mod('AltLeft', 'Alt', '⌥'), mod('ShiftLeft', 'Shift', '⇧'), mod('MetaLeft', '⊞', '⌘')];
    const back = b('📥 取回', () => W.takeClip().then(() => UI.toast('已放進這台的剪貼簿', 'ok'), (e) => UI.toast(e.message, 'err')), { class: 'kb hot', title: '把對方複製的內容放進這台的剪貼簿' });
    const way = b('', async () => { await P.api('machine', { touch: N.cfg.machine.touch === 'pad' ? 'direct' : 'pad' }); draw(); page.tch.draw(); UI.toast(N.cfg.machine.touch === 'pad' ? '觸控板：手指移動游標，點一下按左鍵' : '直接點：點哪裡就按哪裡', 'ok'); }, { id: 'kbWay' });
    const start = b('', () => (mac() ? combo('MetaLeft', 'Space') : combo('MetaLeft')));
    const sw = b('', () => combo(mac() ? 'MetaLeft' : 'AltLeft', 'Tab'));
    const keys = h('div', { class: 'kb-row' },
      P.touch ? way : null, ...M, b('Esc', () => tap('Escape')), b('Tab', () => tap('Tab')), b('⏎', () => tap('Enter')), b('⌫', () => tap('Backspace')),
      b('複製', () => page.primaryKey('KeyC'), { id: 'kbCopy' }), b('貼上', () => page.paste(), { id: 'kbPaste' }), b('復原', () => page.primaryKey('KeyZ')), b('全選', () => page.primaryKey('KeyA')),
      b('←', () => tap('ArrowLeft')), b('↑', () => tap('ArrowUp')), b('↓', () => tap('ArrowDown')), b('→', () => tap('ArrowRight')),
      start, sw, b('Del', () => tap('Delete')), b('Home', () => tap('Home')), b('End', () => tap('End')), b('PgUp', () => tap('PageUp')), b('PgDn', () => tap('PageDown')),
      b('F1–F12', (e) => UI.menu(e.target, Array.from({ length: 12 }, (_, i) => ({ text: 'F' + (i + 1), run: () => tap('F' + (i + 1)) })))),
      P.touch ? b('🔍 原大小', () => page.tch.fit()) : null);
    keys.addEventListener('mousedown', (e) => e.preventDefault());                                       // 按按鍵時不要讓螢幕鍵盤收起來
    const el = h('div', { class: 'kb-bar', id: 'kbBar' }, h('div', { class: 'kb-top' }, ta, back), keys);
    function draw() {
      M.forEach((x) => { x.textContent = x.label(); x.classList.toggle('on', mods.has(x.dataset.mod)); });
      way.textContent = N.cfg.machine.touch === 'pad' ? '🖱 觸控板' : '👆 直接點';
      start.textContent = mac() ? '🔎 Spotlight' : '⊞ 開始'; sw.textContent = mac() ? '⌘ 切換視窗' : 'Alt＋Tab';
      back.classList.toggle('hide', !(W.clipIn && !W.clipIn.done));
    }
    return { el, draw, clear() { mods.clear(); draw(); }, busy: () => document.activeElement === ta };
  };
  global.Touch = T;
})(window);
