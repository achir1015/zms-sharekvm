/* 剪貼簿與傳檔：分段傳送，有流量控制（對方寫入慢就等），不會擋住滑鼠鍵盤。 */
(function (global) {
  'use strict';
  const P = global.Platform;
  const CH = 60 * 1024, WIN = 8 * 1024 * 1024, BLOCK = 512 * 1024;
  const X = { jobs: [] };                    // 給畫面看的進度：{ id, dir, peer, name, kind, total, done, status, err }
  const out = new Map(), inn = new Map();    // 進行中：代號 → 工作
  let nextId = Math.floor(Math.random() * 1e9);
  const N = () => global.Net;
  const changed = () => N().emit('xfer');
  const frames = {};
  function tick() { if (!frames.t) frames.t = setTimeout(() => { frames.t = 0; changed(); }, 200); }

  /** 來源：電腦上的檔案（由程式核心讀）、拖進視窗的檔案（瀏覽器給的 File）、記憶體內容 */
  X.hostFile = (f) => ({ rel: f.rel, size: f.size, read: async (off, n) => { const r = await fetch(P.url('/outbox', { id: f.id, off, n })); if (!r.ok) throw new Error('讀不到檔案 ' + f.rel); return new Uint8Array(await r.arrayBuffer()); } });
  X.blobFile = (b, rel) => ({ rel: rel || b.name, size: b.size, read: async (off, n) => new Uint8Array(await b.slice(off, off + n).arrayBuffer()) });
  /** 拖進視窗的項目（含資料夾）→ 檔案清單 */
  X.fromDrop = async (dt) => {
    const res = [];
    const walk = async (en, base) => {
      if (en.isFile) res.push(X.blobFile(await new Promise((a, b) => en.file(a, b)), base + en.name));
      else { const rd = en.createReader(); for (;;) { const xs = await new Promise((a, b) => rd.readEntries(a, b)); if (!xs.length) break; for (const x of xs) await walk(x, base + en.name + '/'); } }
    };
    const ens = [...dt.items].map((i) => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
    for (const e of ens) await walk(e, '');
    return res;
  };

  function job(o) { X.jobs.unshift(o); X.jobs.length = Math.min(X.jobs.length, 60); changed(); return o; }
  const title = (files) => (files.length > 1 ? files[0].rel.split('/')[0] + '（共 ' + files.length + ' 個檔案）' : files[0].rel);

  /** 傳檔案給一台裝置 */
  X.send = (id, files, opts) => start(id, 'file', files, opts || {});
  X.sendClip = async (id, c) => {
    if (c.kind === 'file') return start(id, 'file', c.files.map(X.hostFile), { clip: true });
    const b = c.kind === 'text' ? new Blob([c.text]) : await fetch(P.url('/clip-image', { i: c.id })).then((r) => r.blob());
    return start(id, c.kind, [X.blobFile(b, c.kind === 'text' ? '文字' : '圖片')], { clip: true });
  };

  function start(id, kind, files, opts) {
    const p = N().peer(id);
    if (!p || p.open === false) return Promise.reject(new Error(N().nameOf(id) + ' 不在線上'));
    if (!files.length) return Promise.reject(new Error('沒有可以傳的檔案'));
    const total = files.reduce((a, f) => a + f.size, 0);
    const J = job({ id: ++nextId >>> 0, dir: 'out', to: id, peer: N().nameOf(id), kind, name: title(files), total, done: 0, status: 'wait', at: Date.now(), clip: !!opts.clip });
    if (p.virtual) return p.receive(kind, files, opts).then(() => end(J, 'ok'), (e) => { end(J, 'fail', e.message); throw e; });
    return new Promise((res, rej) => {
      out.set(J.id, { J, L: p, files, acked: 0, res, rej, wake: null });
      p.send({ t: 'fo', id: J.id, kind, clip: !!opts.clip, total, files: kind === 'file' ? files.map((f) => ({ rel: f.rel, size: f.size })) : [{ rel: kind, size: total }] });
    });
  }
  function end(J, st, err) {
    if (J.status === 'ok' || J.status === 'fail' || J.status === 'cancel') return;
    J.status = st; J.err = err || ''; if (st === 'ok') J.done = J.total;
    if (J.dir === 'out') P.api('m_transfer', { dir: 'out', peer: J.peer, kind: J.kind, name: J.kind === 'file' ? J.name : '', size: J.total, status: st }).catch(() => 0);
    if (st === 'fail') N().log((J.dir === 'out' ? '傳給 ' : '收自 ') + J.peer + ' 失敗：' + err, 'err');
    else if (st === 'ok') N().log((J.dir === 'out' ? '已傳給 ' : '收到 ') + J.peer + '：' + (J.kind === 'file' ? J.name : J.kind === 'text' ? '文字' : '圖片'), 'ok');
    changed();
    N().emit('xferEnd', J);
  }

  async function pump(O) {
    const L = O.L, dc = L.file;
    O.J.status = 'run'; changed();
    let sent = 0;
    for (const f of O.files) {
      for (let off = 0; off < f.size;) {
        const block = await f.read(off, Math.min(BLOCK, f.size - off));
        if (!block.length) throw new Error('檔案在傳送途中被改過：' + f.rel);
        for (let i = 0; i < block.length; i += CH) {
          while (!O.stop && (sent - O.acked > WIN || dc.bufferedAmount > 1024 * 1024)) await new Promise((r) => { O.wake = r; setTimeout(r, 250); });
          if (O.stop) return;
          const part = block.subarray(i, i + CH), u = new Uint8Array(4 + part.length);
          new DataView(u.buffer).setUint32(0, O.J.id); u.set(part, 4);
          dc.send(u); sent += part.length;
        }
        off += block.length;
      }
    }
  }
  function failOut(O, msg, st) { O.stop = true; out.delete(O.J.id); if (O.wake) O.wake(); end(O.J, st || 'fail', msg); O.rej(new Error(msg)); }

  X.cancel = (J) => {
    const O = out.get(J.id), I = inn.get(J.key);
    if (O) { O.L.send({ t: 'fx', id: J.id }); failOut(O, '已取消', 'cancel'); }
    if (I) { I.L.send({ t: 'fx', id: J.id, back: true }); dropIn(I, 'cancel', '已取消'); }
  };

  // ---------------------------------------------------------------- 接收
  const key = (L, id) => L.id + ':' + id;
  function dropIn(I, st, msg) { inn.delete(I.J.key); I.stop = true; if (I.rid) P.api('m_recv_end', { rid: I.rid, cancel: true }).catch(() => 0); end(I.J, st, msg); }

  X.onCtl = async function (L, m) {
    if (m.t === 'fo') {
      const what = m.clip ? 'clip' : 'file';
      if (!N().allowed(L, what)) { L.send({ t: 'fa', id: m.id, ok: false, err: '對方不允許' + (m.clip ? '同步剪貼簿' : '傳檔') }); return; }
      const files = (m.files || []).map((f) => ({ rel: String(f.rel), size: Math.max(0, Number(f.size) || 0) }));
      const total = files.reduce((a, f) => a + f.size, 0);
      const J = job({ id: m.id, key: key(L, m.id), dir: 'in', peer: N().nameOf(L.id), kind: m.kind, name: m.kind === 'file' ? title(files) : '', total, done: 0, status: 'run', at: Date.now(), clip: !!m.clip });
      const I = { J, L, files, idx: 0, off: 0, got: 0, buf: [], bufN: 0, chain: Promise.resolve(), acked: 0, clip: m.clip, mem: m.kind !== 'file' ? [] : null };
      inn.set(J.key, I);
      try {
        if (I.mem && total > 64 * 1024 * 1024) throw new Error('內容太大');
        if (!I.mem) I.rid = (await P.api('m_recv_begin', { files, peer: J.peer, clip: !!m.clip })).rid;
        L.send({ t: 'fa', id: m.id, ok: true });
        if (!total) finish(I);
      } catch (e) { L.send({ t: 'fa', id: m.id, ok: false, err: e.message }); dropIn(I, 'fail', e.message); }
    } else if (m.t === 'fx' && !m.back) { const I = inn.get(key(L, m.id)); if (I) dropIn(I, 'cancel', '對方已取消'); } else {
      const O = out.get(m.id);
      if (!O || O.L !== L) return;
      if (m.t === 'fa') { if (m.ok) pump(O).catch((e) => { L.send({ t: 'fx', id: m.id }); failOut(O, e.message); }); else failOut(O, m.err || '對方拒絕'); }
      if (m.t === 'fk') { O.acked = m.got; O.J.done = m.got; if (O.wake) O.wake(); tick(); }
      if (m.t === 'fx') failOut(O, '對方已取消', 'cancel');
      if (m.t === 'fe') { if (m.ok) { out.delete(m.id); end(O.J, 'ok'); O.res(); } else failOut(O, m.err || '對方儲存失敗'); }
    }
  };

  X.onChunk = function (L, ab) {
    const I = inn.get(key(L, new DataView(ab).getUint32(0)));
    if (!I) return;
    let u = new Uint8Array(ab, 4);
    I.got += u.length;
    if (I.got > I.J.total) { dropIn(I, 'fail', '資料長度不正確'); return; }
    if (I.mem) { I.mem.push(u); progress(I, I.got); if (I.got === I.J.total) finish(I); return; }
    while (u.length) {                                     // 依檔案大小切開（一段資料可能跨兩個檔案）
      while (I.files[I.idx].size === I.off) { flush(I); I.idx++; I.off = 0; I.from = 0; }
      const n = Math.min(u.length, I.files[I.idx].size - I.off);
      I.buf.push(u.subarray(0, n)); I.bufN += n; I.off += n; u = u.subarray(n);
      if (I.bufN >= BLOCK) flush(I);
    }
    if (I.got === I.J.total) { flush(I); I.chain = I.chain.then(() => finish(I)); }
  };
  function flush(I) {
    if (!I.bufN) return;
    const body = new Blob(I.buf), i = I.idx, off = I.off - I.bufN, n = I.bufN;
    I.buf = []; I.bufN = 0;
    I.chain = I.chain.then(async () => {
      if (I.stop) return;
      const r = await fetch(P.url('/recv', { rid: I.rid, i, off }), { method: 'POST', body }).then((x) => x.json());
      if (!r.ok) throw new Error(r.error);
      progress(I, I.acked + n);
    }).catch((e) => { if (!I.stop) { I.L.send({ t: 'fe', id: I.J.id, ok: false, err: e.message }); dropIn(I, 'fail', e.message); } });
  }
  function progress(I, got) { I.acked = got; I.J.done = got; I.L.send({ t: 'fk', id: I.J.id, got }); tick(); }
  async function finish(I) {
    if (I.stop || I.fin) return;
    I.fin = true;
    try {
      if (I.mem) {
        const b = new Blob(I.mem);
        if (I.J.kind === 'text') { const text = await b.text(); N().clipSeen('text', { text }); await P.api('m_clip_text', { text }); } else { N().clipSeen('image', { size: b.size }); const r = await fetch(P.url('/clip-image'), { method: 'POST', body: b }).then((x) => x.json()); if (!r.ok) throw new Error(r.error); }
        P.api('m_transfer', { dir: 'in', peer: I.J.peer, kind: I.J.kind, size: I.J.total }).catch(() => 0);
      } else { if (I.clip) N().clipSeen('file', { files: I.files }); const r = await P.api('m_recv_end', { rid: I.rid }); I.J.paths = r.paths; I.J.name = r.name; }
      inn.delete(I.J.key); I.stop = true;
      I.L.send({ t: 'fe', id: I.J.id, ok: true });
      end(I.J, 'ok');
    } catch (e) { I.L.send({ t: 'fe', id: I.J.id, ok: false, err: e.message }); dropIn(I, 'fail', e.message); }
  }
  X.dropped = (L) => {
    for (const O of [...out.values()]) if (O.L === L) failOut(O, '連線中斷');
    for (const I of [...inn.values()]) if (I.L === L) dropIn(I, 'fail', '連線中斷');
  };
  X.busy = () => out.size + inn.size;
  global.Xfer = X;
})(window);
