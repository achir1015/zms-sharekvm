"""螢幕擷取（備用路徑）：多螢幕時指定要看哪一個；WebView 只能自動擷取第一個螢幕，其他螢幕走這裡。

GDI BitBlt → JPEG → WebSocket → 畫面轉成視訊送到對方。對方來不及收時自動降速（等回報才送下一張）。
"""
import ctypes
import io
import threading
import time
from ctypes import wintypes as W

user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
for f, r, a in ((user32.GetDC, W.HDC, [W.HWND]), (user32.ReleaseDC, ctypes.c_int, [W.HWND, W.HDC]),
                (gdi32.CreateCompatibleDC, W.HDC, [W.HDC]), (gdi32.CreateCompatibleBitmap, W.HBITMAP, [W.HDC, ctypes.c_int, ctypes.c_int]),
                (gdi32.SelectObject, W.HANDLE, [W.HDC, W.HANDLE]), (gdi32.DeleteObject, W.BOOL, [W.HANDLE]), (gdi32.DeleteDC, W.BOOL, [W.HDC]),
                (gdi32.BitBlt, W.BOOL, [W.HDC] + [ctypes.c_int] * 4 + [W.HDC, ctypes.c_int, ctypes.c_int, W.DWORD]),
                (gdi32.GetDIBits, ctypes.c_int, [W.HDC, W.HBITMAP, W.UINT, W.UINT, ctypes.c_void_p, ctypes.c_void_p, W.UINT])):
    f.restype, f.argtypes = r, a


class Capture:
    def __init__(self, send, screen, fps=20, quality=70, max_w=1920):
        self.send, self.s, self.fps, self.quality, self.max_w = send, screen, fps, quality, max_w
        self.stop_ev = threading.Event()
        self.ack = threading.Semaphore(2)
        threading.Thread(target=self._run, daemon=True, name="capture").start()

    def acked(self):
        self.ack.release()

    def stop(self):
        self.stop_ev.set()
        self.ack.release()

    def _run(self):
        from PIL import Image
        try:
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
        x, y, w, h = (self.s[k] for k in ("x", "y", "w", "h"))
        sdc = user32.GetDC(None)
        mdc = gdi32.CreateCompatibleDC(sdc)
        bmp = gdi32.CreateCompatibleBitmap(sdc, w, h)
        old = gdi32.SelectObject(mdc, bmp)
        hdr = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        last, last_t = None, 0
        try:
            while not self.stop_ev.is_set():
                t0 = time.perf_counter()
                if not self.ack.acquire(timeout=2):
                    continue
                if self.stop_ev.is_set():
                    break
                gdi32.BitBlt(mdc, 0, 0, w, h, sdc, x, y, 0x00CC0020 | 0x40000000)
                gdi32.GetDIBits(mdc, bmp, 0, h, buf, hdr, 0)
                raw = buf.raw
                if raw == last and time.time() - last_t < 1:              # 畫面沒變就不送
                    self.ack.release()
                else:
                    last, last_t = raw, time.time()
                    im = Image.frombuffer("RGB", (w, h), raw, "raw", "BGRX", 0, 1)
                    if w > self.max_w:
                        im = im.resize((self.max_w, h * self.max_w // w), Image.BILINEAR)
                    o = io.BytesIO()
                    im.save(o, "JPEG", quality=self.quality)
                    if not self.send(b"S" + o.getvalue()):
                        break
                self.stop_ev.wait(max(0.002, 1 / self.fps - (time.perf_counter() - t0)))
        finally:
            gdi32.SelectObject(mdc, old)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mdc)
            user32.ReleaseDC(None, sdc)
