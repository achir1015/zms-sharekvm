"""主程式這一側：啟動輸入小程序、收送訊息；小程序意外結束會自動重開。"""
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time

SUPPORTED = os.name == "nt" or sys.platform == "darwin"


class InputBridge:
    def __init__(self, on_event):
        self.on_event = on_event
        self.sock = None
        self.lock = threading.Lock()
        self.proc = None
        self.stopped = False
        self.screens = []
        self.elevated = False
        self.ax = sys.platform != "darwin"      # Mac：有沒有「輔助使用」權限
        self.layout = None              # 最近一次的排列設定：小程序重開時補送

    def start(self):
        if SUPPORTED:
            threading.Thread(target=self._loop, daemon=True, name="inputbridge").start()

    def _cmd(self, port, token):
        if getattr(sys, "frozen", False):
            return [sys.executable, "--inputd", str(port), token]
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return [sys.executable, os.path.join(here, "main.py"), "--inputd", str(port), token]

    def _loop(self):
        wait = 1
        while not self.stopped:
            t0 = time.time()
            try:
                self._once()
            except Exception as e:
                print("inputbridge:", e, flush=True)
            with self.lock:
                self.sock = None
            if self.stopped:
                return
            self.on_event(dict(t="down"))
            wait = 1 if time.time() - t0 > 30 else min(15, wait * 2)
            time.sleep(wait)

    def _once(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        srv.settimeout(20)
        token = secrets.token_hex(16)
        self.proc = subprocess.Popen(self._cmd(srv.getsockname()[1], token), creationflags=0x08000000 if os.name == "nt" else 0)
        try:
            c, _ = srv.accept()
        finally:
            srv.close()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        f = c.makefile("rb")
        if not hmac.compare_digest(f.readline().strip(), token.encode()):
            c.close()
            raise RuntimeError("輸入小程序驗證失敗")
        with self.lock:
            self.sock = c
        if self.layout:
            self.send(self.layout)
        for line in f:
            m = json.loads(line)
            if m["t"] in ("hello", "screens"):
                self.screens = m["screens"]
                self.elevated = m.get("elevated", self.elevated)
            if m["t"] in ("hello", "perm") and "ax" in m:
                self.ax = bool(m["ax"])
            self.on_event(m)

    def send(self, m):
        if m.get("t") == "layout":
            self.layout = m
        with self.lock:
            s = self.sock
            if not s:
                return False
            try:
                s.sendall((json.dumps(m, ensure_ascii=False) + "\n").encode("utf-8"))
                return True
            except OSError:
                return False

    def stop(self):
        self.stopped = True
        with self.lock:
            if self.sock:
                try:
                    self.sock.shutdown(socket.SHUT_RDWR)
                    self.sock.close()
                except OSError:
                    pass
        if self.proc:
            try:
                self.proc.wait(3)
            except Exception:
                self.proc.kill()
