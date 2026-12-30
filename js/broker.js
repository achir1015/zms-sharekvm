/* 配對伺服器（牽線）：同時連到幾個公用伺服器，任何一個兩邊都連得到就能配對、上線；其中一家故障不影響使用。
 *  - PeerJS 公用伺服器（一個代號只能有一台使用）
 *  - 公用 MQTT 伺服器（一個代號可以有很多台同時收）
 *  - 設定裡填了自架伺服器時只用自架的（網址結尾是 /mqtt 就用 MQTT，否則當作 PeerServer）
 * 這些伺服器只轉送加密過的連線資料，看不到內容；滑鼠鍵盤、剪貼簿、檔案、畫面都不經過它們。 */
(function (global) {
  'use strict';
  const C = global.Crypt;
  const PUBLIC = ['wss://0.peerjs.com/peerjs', 'wss://broker.emqx.io:8084/mqtt', 'wss://broker.hivemq.com:8884/mqtt'];
  const enc = new TextEncoder(), dec = new TextDecoder();

  /** 一條到伺服器的連線；cb：{ up(), down(), taken(), msg(m) }，m = { type, src, payload } */
  class PeerLine {
    constructor(url, id, cb) {
      const ws = this.ws = new WebSocket(url + '?key=peerjs&id=' + id + '&token=' + C.rand(8) + '&version=1.5.5');
      ws.onmessage = (e) => {
        let m; try { m = JSON.parse(e.data); } catch (x) { return; }
        if (m.type === 'OPEN') { this.ready = true; cb.up(); } else if (m.type === 'ID-TAKEN') { this.taken = true; cb.taken(); ws.close(); } else if (m.type === 'ERROR') ws.close(); else cb.msg(m);
      };
      ws.onclose = () => { clearInterval(this.hb); this.ready = false; cb.down(); };
      this.hb = setInterval(() => { if (this.ready) ws.send('{"type":"HEARTBEAT"}'); }, 5000);
    }
    send(type, dst, payload) { this.ws.send(JSON.stringify({ type, dst, payload })); }
  }

  /** 最小的 MQTT 3.1.1 用戶端：連線、訂閱自己的代號、發佈（QoS 0）、心跳 */
  const str = (s) => { const b = enc.encode(s); return [b.length >> 8, b.length & 255, ...b]; };
  const pkt = (head, ...parts) => {
    const n = parts.reduce((a, p) => a + p.length, 0), len = [];
    let x = n; do { let b = x % 128; x = Math.floor(x / 128); if (x) b |= 128; len.push(b); } while (x);
    const u = new Uint8Array(1 + len.length + n); u[0] = head; u.set(len, 1);
    let o = 1 + len.length; for (const p of parts) { u.set(p, o); o += p.length; }
    return u;
  };
  class MqttLine {
    constructor(url, id, cb) {
      this.id = id;
      const ws = this.ws = new WebSocket(url, 'mqtt');
      ws.binaryType = 'arraybuffer';
      let buf = new Uint8Array(0);
      ws.onopen = () => ws.send(pkt(0x10, str('MQTT'), [4, 2, 0, 45], str('zkm' + C.rand(9))));
      ws.onmessage = (e) => {
        const a = new Uint8Array(e.data), j = new Uint8Array(buf.length + a.length); j.set(buf); j.set(a, buf.length); buf = j;
        for (;;) {
          let n = 0, k = 1, mul = 1, b;
          do { if (k >= buf.length) return; b = buf[k++]; n += (b & 127) * mul; mul *= 128; } while (b & 128 && k < 5);
          if (n > 262144) { ws.close(); return; }
          if (buf.length < k + n) return;
          const type = buf[0] >> 4, body = buf.subarray(k, k + n); buf = buf.slice(k + n);
          if (type === 2) { if (body[1]) ws.close(); else ws.send(pkt(0x82, [0, 1], str('zkm1/' + id), [0])); }
          if (type === 9) { this.ready = true; cb.up(); }
          if (type === 3) { const t = (body[0] << 8) | body[1]; try { cb.msg(JSON.parse(dec.decode(body.subarray(2 + t)))); } catch (x) { /* 不是我們的格式 */ } }
        }
      };
      ws.onclose = () => { clearInterval(this.hb); this.ready = false; cb.down(); };
      this.hb = setInterval(() => { if (this.ready) ws.send(new Uint8Array([0xC0, 0])); }, 20000);
    }
    send(type, dst, payload, src) { this.ws.send(pkt(0x30, str('zkm1/' + dst), enc.encode(JSON.stringify({ type, src, payload })))); }
  }

  /** onMsg({ type, src, payload })；onState：'open' 第一條連上、'close' 全部斷線、'taken' 代號被別台用了 */
  class Broker {
    constructor(id, onMsg, onState) {
      this.id = id; this.onMsg = onMsg; this.onState = onState || (() => 0); this.ready = false; this.seen = new Set(); this.lines = [];
      const own = global.Net.cfg && global.Net.cfg.machine.broker;
      (own ? [own] : PUBLIC).forEach((url) => this.line(url, 0));
    }
    line(url, tries) {
      if (this.closed) return;
      const born = Date.now(), slot = this.lines.findIndex((l) => l.url === url);
      const cb = {
        up: () => { if (this.closed) return; const was = this.ready; this.ready = true; if (!was) this.onState('open'); },
        taken: () => { if (!this.closed) this.onState('taken'); },
        msg: (m) => {
          if (this.closed) return;
          const p = m.payload;
          if (p && p.mid) { if (this.seen.has(p.mid)) return; this.seen.add(p.mid); if (this.seen.size > 500) this.seen.delete(this.seen.values().next().value); }   // 同一則從好幾家送來，只收一次
          this.onMsg({ type: m.type, src: m.src, payload: p && p.mid ? p.p : null });
        },
        down: () => {
          clearTimeout(guard);
          if (this.closed) return;
          this.ready = this.lines.some((l) => l.io.ready);
          if (this.lines.every((l) => l.io.ws.readyState > 1)) this.onState('close');              // 還有別家正在連就先不算斷線
          const n = Date.now() - born > 60000 ? 0 : tries + 1;                // 一連上就被斷線的伺服器，重試間隔越拉越長
          setTimeout(() => this.line(url, n), io.taken ? 45000 : Math.min(120000, 1500 * 2 ** n));
        },
      };
      const io = new (/\/mqtt$/.test(url) ? MqttLine : PeerLine)(url, this.id, cb);
      const guard = setTimeout(() => { if (!io.ready) io.ws.close(); }, 12000);
      const L = { url, io };
      if (slot < 0) this.lines.push(L); else this.lines[slot] = L;
    }
    send(type, dst, payload) {
      const w = { mid: C.rand(8), p: payload };
      for (const l of this.lines) if (l.io.ready && l.io.ws.readyState === 1) l.io.send(type, dst, w, this.id);
    }
    close() { this.closed = true; this.ready = false; for (const l of this.lines) { clearInterval(l.io.hb); try { l.io.ws.close(); } catch (e) { /* 已關閉 */ } } }
  }
  global.Broker = Broker;
})(window);
