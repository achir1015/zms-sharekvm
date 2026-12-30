"""最小的 WebSocket 伺服端（RFC 6455）：畫面與程式核心之間的即時通道（滑鼠鍵盤事件、剪貼簿通知、螢幕畫面）。"""
import base64
import hashlib
import json
import struct
import threading


class WebSocket:
    def __init__(self, handler):
        self.h = handler
        self.lock = threading.Lock()
        self.open = True
        key = handler.headers.get("Sec-WebSocket-Key") or ""
        acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        handler.close_connection = True
        handler.connection.settimeout(None)
        import socket
        handler.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        handler.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                             "Sec-WebSocket-Accept: %s\r\n\r\n" % acc).encode())
        handler.wfile.flush()

    def _frame(self, op, data):
        n = len(data)
        head = bytes([0x80 | op]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536
                                     else bytes([127]) + struct.pack(">Q", n))
        with self.lock:
            if not self.open:
                return False
            try:
                self.h.connection.sendall(head + data)
                return True
            except OSError:
                self.open = False
                return False

    def send(self, obj):
        return self._frame(1, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"))

    def send_bytes(self, data):
        return self._frame(2, data)

    def _read(self, n):
        b = self.h.rfile.read(n)
        if len(b) < n:
            raise ConnectionError
        return b

    def messages(self):
        buf = b""
        try:
            while True:
                b0, b1 = self._read(2)
                n = b1 & 127
                if n == 126:
                    n = struct.unpack(">H", self._read(2))[0]
                elif n == 127:
                    n = struct.unpack(">Q", self._read(8))[0]
                if not b1 & 128 or n > 16 * 1024 * 1024:
                    return
                mask = self._read(4)
                data = self._read(n) if n else b""
                if n:
                    m = (mask * (n // 4 + 1))[:n]
                    data = (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(n, "big")
                op = b0 & 15
                if op == 8:
                    self._frame(8, b"")
                    return
                if op == 9:
                    self._frame(10, data)
                elif op in (0, 1, 2):
                    buf += data
                    if b0 & 128:
                        out, buf = buf, b""
                        yield out
        except (ConnectionError, OSError, ValueError):
            return
        finally:
            self.open = False
