/* 螢幕畫面：看別台的畫面並直接操作（真正做到只用一個螢幕）。
 * 畫面走另一條 WebRTC 連線，連線資料由已驗證的 ctl 通道交換。 */
(function (global) {
  'use strict';
  const P = global.Platform, N = global.Net;
  const S = { watching: null, sharing: new Map() };   // watching：我在看的 { id, pc, stream, mon }；sharing：正在看我的
  let src = null;                                      // 目前的擷取來源 { key, stream, stop() }
  let grab = null;
  const Q = { auto: { fps: 30, kbps: 8000, hint: 'detail', w: 1920 }, sharp: { fps: 20, kbps: 16000, hint: 'text', w: 3840 }, smooth: { fps: 60, kbps: 10000, hint: 'motion', w: 1920 }, save: { fps: 12, kbps: 1200, hint: 'detail', w: 1280 } };

  // ---------------------------------------------------------------- 分享這台的畫面
  /** 由程式核心以「使用者身分」呼叫，瀏覽器才允許擷取螢幕 */
  N.captureNow = () => { const g = grab; grab = null; if (g) navigator.mediaDevices.getDisplayMedia(g.opt).then(g.res, g.rej); };
  async function screenStream(q) {
    return new Promise((res, rej) => {
      grab = { opt: { video: { frameRate: q.fps, cursor: 'always', width: { max: q.w } }, audio: false }, res, rej };
      P.api('m_capture').then((r) => { if (!r.ok) N.captureNow(); }).catch(rej);
      setTimeout(() => rej(new Error('擷取螢幕逾時')), 10000);
    });
  }
  /** 多螢幕：由程式核心擷取指定的螢幕，畫到 canvas 再轉成視訊 */
  function monStream(mon, q) {
    const cv = document.createElement('canvas'), cx = cv.getContext('2d');
    cv.width = 1280; cv.height = 720;
    const off = P.onHost(async (m) => {
      if (m.t === 'cap_err') S.stopSharing(m.text);
      if (m.t !== 'bin') return;
      P.wsSend({ t: 'cap_ack' });
      const im = await createImageBitmap(new Blob([new Uint8Array(m.data, 1)], { type: 'image/jpeg' }));
      if (cv.width !== im.width || cv.height !== im.height) { cv.width = im.width; cv.height = im.height; }
      cx.drawImage(im, 0, 0); im.close();
    });
    P.wsSend({ t: 'cap', on: true, mon, fps: Math.min(q.fps, 25), q: 72, max_w: q.w });
    return { stream: cv.captureStream(Math.min(q.fps, 25)), extra: () => { off(); P.wsSend({ t: 'cap', on: false }); } };
  }
  async function source(mon, q) {
    const key = mon + '|' + q.w + '|' + q.fps;
    if (src && src.key === key) return src.stream;
    if (src) src.stop();
    let stream, extra = null;
    if (N.screens.length > 1 || S.forceMon || P.isMac()) ({ stream, extra } = monStream(mon, q)); else stream = await screenStream(q);
    const me = src = { key, stream, stop() { stream.getTracks().forEach((t) => t.stop()); if (extra) extra(); if (src === me) src = null; } };
    return stream;
  }
  async function share(L, m) {
    if (P.isMac() && N.cfg.perm && !N.cfg.perm.screen) { L.send({ t: 'vx', err: '對方的 Mac 還沒有開啟「螢幕與系統錄音」權限' }); return; }
    if (!N.allowed(L, 'view')) { L.send({ t: 'deny', what: 'view' }); return; }
    unshare(L.id, true);
    const q = Q[m.q] || Q[N.cfg.machine.quality] || Q.auto;
    const me = { L, pc: null };
    S.sharing.set(L.id, me);
    try {
      const stream = await source(Math.max(0, Math.min(N.screens.length - 1, Number(m.mon) || 0)), q);
      if (S.sharing.get(L.id) !== me) { idle(); return; }
      const pc = me.pc = new RTCPeerConnection(N.rtcConfig()), tr = stream.getVideoTracks()[0];
      tr.contentHint = q.hint;
      const sd = pc.addTrack(tr, stream);
      await pc.setLocalDescription(); await N.gathered(pc);
      const pr = sd.getParameters();
      pr.degradationPreference = q.hint === 'motion' ? 'maintain-framerate' : 'maintain-resolution';
      (pr.encodings || []).forEach((e) => { e.maxBitrate = q.kbps * 1000; e.maxFramerate = q.fps; e.priority = 'high'; });
      sd.setParameters(pr).catch(() => 0);
      pc.onconnectionstatechange = () => { if (pc.connectionState === 'failed') unshare(L.id); };
      L.send({ t: 'vs', sdp: pc.localDescription.sdp, mon: m.mon || 0 });
      N.log(N.nameOf(L.id) + ' 開始看這台的畫面'); N.emit('sharing');
    } catch (e) { unshare(L.id, true); L.send({ t: 'vx', err: '對方無法擷取螢幕：' + e.message }); }
  }
  const idle = () => { if (!S.sharing.size && src) src.stop(); };
  function unshare(id, quiet) {
    const s = S.sharing.get(id);
    if (!s) return;
    S.sharing.delete(id); if (s.pc) s.pc.close();
    if (!quiet) { s.L.send({ t: 'vx' }); N.log(N.nameOf(id) + ' 停止看這台的畫面'); idle(); }
    N.emit('sharing');
  }
  /** 這台的使用者按「停止分享」 */
  S.stopSharing = (why) => { for (const id of [...S.sharing.keys()]) { const L = S.sharing.get(id).L; L.send({ t: 'vx', err: typeof why === 'string' ? why : '對方停止分享畫面' }); unshare(id, true); } idle(); };

  // ---------------------------------------------------------------- 看別台
  S.watch = function (id, mon, q) {
    S.stop();
    const L = N.links.get(id);
    if (!L || !L.open) return Promise.reject(new Error(N.nameOf(id) + ' 不在線上'));
    return new Promise((res, rej) => {
      S.watching = { id, mon: mon || 0, L, at: Date.now(), res, rej };
      L.send({ t: 'vo', mon: mon || 0, q: q || N.cfg.machine.quality });
      S.watching.timer = setTimeout(() => fail('對方沒有回應'), 20000);
    });
  };
  function fail(msg) { const w = S.watching; if (!w) return; const rej = w.rej; S.stop(true); if (rej) rej(new Error(msg)); N.emit('watchEnd', msg); }
  S.stop = function (quiet) {
    const w = S.watching;
    if (!w) return;
    S.watching = null; clearTimeout(w.timer);
    if (w.pc) w.pc.close();
    if (!quiet) w.L.send({ t: 'vx' });
    if (w.stream) P.api('m_usage', { kind: 'view', device_id: w.id, name: N.nameOf(w.id), seconds: Math.round((Date.now() - w.at) / 1000) }).catch(() => 0);
  };
  S.onCtl = async function (L, m) {
    const w = S.watching;
    if (m.t === 'vo') { share(L, m); return; }
    if (m.t === 'va') { const s = S.sharing.get(L.id); if (s && s.pc) await s.pc.setRemoteDescription({ type: 'answer', sdp: m.sdp }); return; }
    if (m.t === 'vx' && !m.err) { unshare(L.id, true); idle(); return; }
    if (!w || w.L !== L) return;
    if (m.t === 'vx') { fail(m.err); return; }
    if (m.t === 'vs') {
      const pc = w.pc = new RTCPeerConnection(N.rtcConfig());
      pc.ontrack = (e) => {
        w.stream = e.streams[0]; clearTimeout(w.timer);
        try { e.receiver.jitterBufferTarget = 0; } catch (x) { /* 舊版瀏覽器沒有 */ }        // 操作電腦要即時，不要緩衝
        if (w.res) { w.res(w); w.res = w.rej = null; }
      };
      pc.onconnectionstatechange = () => { if (pc.connectionState === 'failed') fail('畫面連線中斷'); };
      await pc.setRemoteDescription({ type: 'offer', sdp: m.sdp });
      await pc.setLocalDescription(); await N.gathered(pc);
      L.send({ t: 'va', sdp: pc.localDescription.sdp });
    }
  };
  S.dropped = (L) => { if (S.watching && S.watching.L === L) fail('連線中斷'); if (S.sharing.has(L.id)) { unshare(L.id, true); idle(); } };
  N.on((t, d) => { if (t === 'deny' && d.what === 'view' && S.watching && S.watching.id === d.id) fail('對方不允許看畫面'); });
  global.Scr = S;
})(window);
