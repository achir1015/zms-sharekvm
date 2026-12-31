"""輸入小程序（Windows）：底層滑鼠鍵盤掛勾、替別台注入輸入、螢幕邊緣拖檔放置區、切換提示。

獨立成一個程序的原因：
* 底層掛勾的回應要很快，主程式在忙（備份、傳檔）時不能拖慢滑鼠。
* 安全：主程式當掉或關閉 → 連線中斷 → 這個小程序立刻結束 → 掛勾解除，滑鼠鍵盤一定還給使用者。

與主程式用 127.0.0.1 的 TCP 連線，一行一個 JSON。不記錄任何按鍵內容。
"""
import collections
import ctypes
import json
import os
import socket
import sys
import threading
import time
from ctypes import wintypes as W

from . import keys
from .switcher import BAR, Switcher, clean_bar

TAG = 0x5A4D534B                    # 自己注入的事件做記號，掛勾看到就放行（避免兩台互相觸發）
LRESULT = ctypes.c_ssize_t
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
shcore = ctypes.WinDLL("shcore")


class MSLL(ctypes.Structure):
    _fields_ = [("pt", W.POINT), ("data", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD), ("extra", ctypes.c_size_t)]


class KBLL(ctypes.Structure):
    _fields_ = [("vk", W.DWORD), ("scan", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD), ("extra", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("data", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD), ("extra", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("vk", W.WORD), ("scan", W.WORD), ("flags", W.DWORD), ("time", W.DWORD), ("extra", ctypes.c_size_t)]


class _IU(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _IU)]


class MONITORINFOEX(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rc", W.RECT), ("work", W.RECT), ("flags", W.DWORD), ("dev", W.WCHAR * 32)]


class WNDCLASS(ctypes.Structure):
    pass


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, W.WPARAM, W.LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
MONPROC = ctypes.WINFUNCTYPE(W.BOOL, W.HMONITOR, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)
WNDCLASS._fields_ = [("style", W.UINT), ("proc", WNDPROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", W.HINSTANCE),
                     ("icon", W.HICON), ("cursor", W.HANDLE), ("bg", W.HBRUSH), ("menu", W.LPCWSTR), ("name", W.LPCWSTR)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", W.HDC), ("erase", W.BOOL), ("rc", W.RECT), ("r", W.BOOL), ("i", W.BOOL), ("res", ctypes.c_byte * 32)]


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, list(args)


_sig(user32.SetWindowsHookExW, W.HHOOK, ctypes.c_int, HOOKPROC, W.HINSTANCE, W.DWORD)
_sig(user32.CallNextHookEx, LRESULT, W.HHOOK, ctypes.c_int, W.WPARAM, W.LPARAM)
_sig(user32.UnhookWindowsHookEx, W.BOOL, W.HHOOK)
_sig(user32.SendInput, W.UINT, W.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_sig(user32.DefWindowProcW, LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.CreateWindowExW, W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
_sig(user32.SetTimer, ctypes.c_size_t, W.HWND, ctypes.c_size_t, W.UINT, W.LPVOID)
_sig(user32.SetWindowPos, W.BOOL, W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT)
_sig(user32.ShowWindow, W.BOOL, W.HWND, ctypes.c_int)
_sig(user32.InvalidateRect, W.BOOL, W.HWND, W.LPVOID, W.BOOL)
_sig(user32.SetLayeredWindowAttributes, W.BOOL, W.HWND, W.DWORD, W.BYTE, W.DWORD)
_sig(user32.SetWindowLongPtrW, ctypes.c_ssize_t, W.HWND, ctypes.c_int, ctypes.c_ssize_t)
_sig(user32.BeginPaint, W.HDC, W.HWND, ctypes.POINTER(PAINTSTRUCT))
_sig(user32.EndPaint, W.BOOL, W.HWND, ctypes.POINTER(PAINTSTRUCT))
_sig(user32.GetClientRect, W.BOOL, W.HWND, ctypes.POINTER(W.RECT))
_sig(user32.DrawTextW, ctypes.c_int, W.HDC, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.RECT), W.UINT)
_sig(user32.FillRect, ctypes.c_int, W.HDC, ctypes.POINTER(W.RECT), W.HBRUSH)
_sig(user32.WindowFromPoint, W.HWND, W.POINT)
_sig(user32.GetAncestor, W.HWND, W.HWND, W.UINT)
_sig(user32.GetClassNameW, ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int)
_sig(user32.OpenInputDesktop, W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
_sig(user32.CloseDesktop, W.BOOL, W.HANDLE)
_sig(user32.GetUserObjectInformationW, W.BOOL, W.HANDLE, ctypes.c_int, W.LPVOID, W.DWORD, ctypes.POINTER(W.DWORD))
_sig(user32.PostThreadMessageW, W.BOOL, W.DWORD, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.GetMonitorInfoW, W.BOOL, W.HMONITOR, ctypes.POINTER(MONITORINFOEX))
_sig(user32.EnumDisplayMonitors, W.BOOL, W.HDC, W.LPVOID, MONPROC, W.LPARAM)
_sig(user32.LoadCursorW, W.HANDLE, W.HINSTANCE, W.LPVOID)
_sig(gdi32.CreateSolidBrush, W.HBRUSH, W.DWORD)
_sig(gdi32.CreateFontW, W.HFONT, *([ctypes.c_int] * 5), *([W.DWORD] * 8), W.LPCWSTR)
_sig(gdi32.SelectObject, W.HANDLE, W.HDC, W.HANDLE)
_sig(gdi32.SetTextColor, W.DWORD, W.HDC, W.DWORD)
_sig(gdi32.SetBkMode, ctypes.c_int, W.HDC, ctypes.c_int)
_sig(gdi32.CreateRoundRectRgn, W.HANDLE, *([ctypes.c_int] * 6))
_sig(user32.SetWindowRgn, ctypes.c_int, W.HWND, W.HANDLE, W.BOOL)
_sig(kernel32.GetModuleHandleW, W.HMODULE, W.LPCWSTR)
_sig(shell32.DragQueryFileW, W.UINT, W.WPARAM, W.UINT, W.LPWSTR, W.UINT)
_sig(shell32.DragFinish, None, W.WPARAM)
_sig(shcore.GetDpiForMonitor, ctypes.c_long, W.HMONITOR, ctypes.c_int, ctypes.POINTER(W.UINT), ctypes.POINTER(W.UINT))


def dpi_aware():
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))      # 每個螢幕各自的實際像素
    except Exception:
        pass


def list_screens():
    out = []

    def cb(hm, dc, rc, lp):
        mi = MONITORINFOEX()
        mi.cbSize = ctypes.sizeof(mi)
        if user32.GetMonitorInfoW(hm, ctypes.byref(mi)):
            dx, dy = W.UINT(96), W.UINT(96)
            try:
                shcore.GetDpiForMonitor(hm, 0, ctypes.byref(dx), ctypes.byref(dy))
            except Exception:
                pass
            r = mi.rc
            out.append(dict(x=r.left, y=r.top, w=r.right - r.left, h=r.bottom - r.top, primary=bool(mi.flags & 1),
                            scale=round(dx.value / 96.0, 2), name=mi.dev))
        return True
    user32.EnumDisplayMonitors(None, None, MONPROC(cb), 0)
    out.sort(key=lambda s: (not s["primary"], s["x"], s["y"]))
    return out or [dict(x=0, y=0, w=1920, h=1080, primary=True, scale=1.0, name="")]


def is_elevated():
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def input_desktop():
    """目前收輸入的桌面名稱：鎖定畫面、UAC 提示時會變成 Winlogon 或打不開。"""
    h = user32.OpenInputDesktop(0, False, 0x0001)
    if not h:
        return ""
    try:
        buf, n = ctypes.create_unicode_buffer(100), W.DWORD()
        user32.GetUserObjectInformationW(h, 2, buf, 200, ctypes.byref(n))
        return buf.value
    finally:
        user32.CloseDesktop(h)


# ==================================================================== 注入（別台操作這台）
class Injector:
    BTN = {"0": (0x0002, 0x0004, 0), "1": (0x0020, 0x0040, 0), "2": (0x0008, 0x0010, 0), "3": (0x0080, 0x0100, 1), "4": (0x0080, 0x0100, 2)}

    def __init__(self):
        self.lock = threading.Lock()
        self.held = {}                      # 來源裝置 → 目前按住的鍵（斷線時全部放開，不會卡鍵）
        self.vs = (0, 0, 1920, 1080)
        self.on_bar = lambda src, bar: None

    def set_screens(self, screens):
        x0 = min(s["x"] for s in screens)
        y0 = min(s["y"] for s in screens)
        self.vs = (x0, y0, max(s["x"] + s["w"] for s in screens) - x0, max(s["y"] + s["h"] for s in screens) - y0)

    @staticmethod
    def _send(items):
        if items:
            arr = (INPUT * len(items))(*items)
            user32.SendInput(len(items), arr, ctypes.sizeof(INPUT))

    @staticmethod
    def _mouse(flags, dx=0, dy=0, data=0):
        i = INPUT(type=0)
        i.u.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, TAG)
        return i

    @staticmethod
    def _key(vk, scan, flags):
        i = INPUT(type=1)
        i.u.ki = KEYBDINPUT(vk, scan, flags, 0, TAG)
        return i

    def _pos(self, x, y):
        vx, vy, vw, vh = self.vs
        x, y = min(max(int(x), vx), vx + vw - 1), min(max(int(y), vy), vy + vh - 1)
        # 絕對座標 0～65535 對應整個虛擬桌面；取像素中心，換算回來剛好是同一點
        return self._mouse(0x8000 | 0x4000 | 0x0001, int(((x - vx) * 2 + 1) * 65536 / (2 * vw)), int(((y - vy) * 2 + 1) * 65536 / (2 * vh)))

    def _code(self, code, down):
        n = keys.to_native(code)
        if not n:
            return None
        vk, scan, ext = n
        if scan:
            vk = 0
        return self._key(vk, scan, (0x0008 if scan else 0) | (0x0001 if ext else 0) | (0 if down else 0x0002))

    def run(self, src, events):
        with self.lock:
            out = []
            held = self.held.setdefault(src, set())
            for e in events:
                k = e[0]
                if k == "m" or k == "enter":
                    out.append(self._pos(e[1], e[2]))
                elif k == "b" and str(e[1]) in self.BTN:
                    dn, up, data = self.BTN[str(e[1])]
                    out.append(self._mouse(dn if e[2] else up, data=data))
                    (held.add if e[2] else held.discard)("btn" + str(e[1]))
                elif k == "w":
                    if e[2]:
                        out.append(self._mouse(0x0800, data=int(max(-2400, min(2400, e[2])))))
                    if e[1]:
                        out.append(self._mouse(0x1000, data=int(max(-2400, min(2400, e[1])))))
                elif k == "k":
                    i = self._code(str(e[1]), bool(e[2]))
                    if i:
                        out.append(i)
                        (held.add if e[2] else held.discard)(str(e[1]))
                elif k == "t":                                   # 直接打字（手機、線上版的輸入法用）
                    b = str(e[1])[:2000].replace("\r\n", "\n").encode("utf-16-le")
                    for j in range(0, len(b), 2):
                        u = b[j] | b[j + 1] << 8
                        if u == 10:
                            out += [self._code("Enter", 1), self._code("Enter", 0)]
                        else:
                            out += [self._key(0, u, 4), self._key(0, u, 4 | 2)]
                elif k == "bar":                                 # 別台的切換列要顯示在這台的螢幕上
                    self.on_bar(src, e[1] if len(e) > 1 else None)
                elif k in ("leave", "r"):
                    out += self._release(held)
                    self.on_bar(src, None)
            self._send(out)

    def _release(self, held):
        out = []
        for c in list(held):
            if c.startswith("btn"):
                _, up, data = self.BTN[c[3:]]
                out.append(self._mouse(up, data=data))
            else:
                out.append(self._code(c, 0))
        held.clear()
        return [x for x in out if x]

    def release(self, src=None):
        with self.lock:
            for s in ([src] if src else list(self.held)):
                self._send(self._release(self.held.pop(s, set())))
                self.on_bar(s, None)


# ==================================================================== 浮動視窗（切換提示、邊緣放檔區）
class Overlay:
    """最上層小視窗：不搶焦點。kind='tip' 只顯示文字、滑鼠穿透；kind='drop' 可以把檔案放上來。"""

    def __init__(self, on_drop):
        self.on_drop = on_drop
        self.proc = WNDPROC(self._wnd)
        self.inst = kernel32.GetModuleHandleW(None)
        self.cls = "ZMSShareKVMOverlay"
        wc = WNDCLASS(proc=self.proc, inst=self.inst, name=self.cls, cursor=user32.LoadCursorW(None, ctypes.c_void_p(32512)))
        user32.RegisterClassW(ctypes.byref(wc))
        self.text = {}
        self.tip = self._make(0x08000000 | 0x8 | 0x80 | 0x80000 | 0x20)        # NOACTIVATE｜TOPMOST｜TOOLWINDOW｜LAYERED｜TRANSPARENT
        self.drop = self._make(0x08000000 | 0x8 | 0x80 | 0x80000 | 0x10)       # …｜ACCEPTFILES
        self.bar = self._make(0x08000000 | 0x8 | 0x80 | 0x80000 | 0x20)        # 切換列：點選由操作的那台判斷，所以滑鼠穿透
        self.bar_spec = None
        self.tip_until = 0
        self.drop_dev = ""
        self.font = {}

    def _make(self, ex):
        h = user32.CreateWindowExW(ex, self.cls, "", 0x80000000, 0, 0, 10, 10, None, None, self.inst, None)
        user32.SetLayeredWindowAttributes(h, 0, 235, 2)
        return h

    def _show(self, h, text, x, y, w, hgt, px):
        self.text[h] = (text, px)
        user32.SetWindowRgn(h, gdi32.CreateRoundRectRgn(0, 0, w + 1, hgt + 1, px, px), False)
        user32.SetWindowPos(h, W.HWND(-1), x, y, w, hgt, 0x0010 | 0x0040)      # NOACTIVATE｜SHOWWINDOW
        user32.InvalidateRect(h, None, True)

    def show_tip(self, text, screen, secs=1.4):
        s = screen.get("scale") or 1
        w, hgt = int(min(560, 90 + 24 * len(text)) * s), int(64 * s)
        self._show(self.tip, text, screen["x"] + (screen["w"] - w) // 2, screen["y"] + int(screen["h"] * 0.12), w, hgt, int(24 * s))
        self.tip_until = time.monotonic() + secs

    def show_bar(self, b):
        old, self.bar_spec = self.bar_spec, b
        if not b:
            user32.ShowWindow(self.bar, 0)
            return
        if not old or any(old[a] != b[a] for a in "xywh"):
            r = int(20 * b["k"])
            user32.SetWindowRgn(self.bar, gdi32.CreateRoundRectRgn(0, 0, b["w"] + 1, b["h"] + 1, r, r), False)
            user32.SetWindowPos(self.bar, W.HWND(-1), b["x"], b["y"], b["w"], b["h"], 0x0010 | 0x0040)
        user32.InvalidateRect(self.bar, None, True)

    def _font(self, px, weight=700):
        f = self.font.get((px, weight))
        if not f:
            f = self.font[(px, weight)] = gdi32.CreateFontW(-px, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, "Microsoft JhengHei")
        return f

    def _paint_bar(self, dc, rc):
        b = self.bar_spec
        if not b:
            return
        k = b["k"]

        def fill(x0, y0, x1, y1, color):
            br = gdi32.CreateSolidBrush(color)
            user32.FillRect(dc, ctypes.byref(W.RECT(int(x0), int(y0), int(x1), int(y1))), br)
            gdi32.DeleteObject(W.HANDLE(br))

        def text(s, x0, y0, x1, y1, color, flags, weight=700):
            gdi32.SelectObject(dc, self._font(int(16 * k), weight))
            gdi32.SetTextColor(dc, color)
            user32.DrawTextW(dc, s, -1, ctypes.byref(W.RECT(int(x0), int(y0), int(x1), int(y1))), flags | 0x4 | 0x20 | 0x800 | 0x8000)      # 垂直置中、單行、& 照印、太長用…
        gdi32.SetBkMode(dc, 1)
        fill(0, 0, rc.right, rc.bottom, 0x3B291E)
        th, rh = BAR["pill"][1] * k, BAR["row"][1] * k
        fill(0, 0, rc.right, th, 0x8F4017)
        text(b["title"], 10 * k, 0, rc.right - 10 * k, th, 0xFFFFFF, 0x1)
        for i, r in enumerate(b["rows"]):
            y = th + rh * i
            if i == b["hover"] and r["on"]:
                fill(4 * k, y + 2 * k, rc.right - 4 * k, y + rh - 2 * k, 0xA4A50E)
            text(("● " if r["cur"] else "　") + r["text"], 14 * k, y, rc.right - 12 * k, y + rh, 0xFFFFFF if r["on"] else 0xA0948B, 0, 700 if r["cur"] else 400)

    def show_drop(self, text, dev, direction, screen, x, y):
        s = screen.get("scale") or 1
        w, hgt = int(210 * s), int(230 * s)
        px = {"left": screen["x"], "right": screen["x"] + screen["w"] - w}.get(direction, x - w // 2)
        py = {"up": screen["y"], "down": screen["y"] + screen["h"] - hgt}.get(direction, y - hgt // 2)
        px = min(max(px, screen["x"]), screen["x"] + screen["w"] - w)
        py = min(max(py, screen["y"]), screen["y"] + screen["h"] - hgt)
        self.drop_dev = dev
        self._show(self.drop, text, px, py, w, hgt, int(24 * s))

    def hide_drop(self):
        if self.drop_dev:
            self.drop_dev = ""
            user32.ShowWindow(self.drop, 0)

    def tick(self):
        if self.tip_until and time.monotonic() > self.tip_until:
            self.tip_until = 0
            user32.ShowWindow(self.tip, 0)

    def _wnd(self, hwnd, msg, wp, lp):
        try:
            if msg == 0x000F:                                    # WM_PAINT
                ps = PAINTSTRUCT()
                dc = user32.BeginPaint(hwnd, ctypes.byref(ps))
                rc = W.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(rc))
                if hwnd == self.bar:
                    self._paint_bar(dc, rc)
                    user32.EndPaint(hwnd, ctypes.byref(ps))
                    return 0
                text, px = self.text.get(hwnd, ("", 20))
                br = gdi32.CreateSolidBrush(0x8F4017 if hwnd == self.tip else 0xA4A50E)
                user32.FillRect(dc, ctypes.byref(rc), br)
                gdi32.DeleteObject(W.HANDLE(br))
                gdi32.SelectObject(dc, self._font(px))
                gdi32.SetTextColor(dc, 0xFFFFFF)
                gdi32.SetBkMode(dc, 1)
                if hwnd == self.tip:
                    user32.DrawTextW(dc, text, -1, ctypes.byref(rc), 0x1 | 0x4 | 0x20)      # 置中、單行
                else:
                    rc.top += int(px * 1.6)
                    rc.left += px // 2
                    rc.right -= px // 2
                    user32.DrawTextW(dc, text, -1, ctypes.byref(rc), 0x1 | 0x10)
                user32.EndPaint(hwnd, ctypes.byref(ps))
                return 0
            if msg == 0x0233:                                    # WM_DROPFILES
                n = shell32.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
                files = []
                for i in range(n):
                    ln = shell32.DragQueryFileW(wp, i, None, 0)
                    b = ctypes.create_unicode_buffer(ln + 1)
                    shell32.DragQueryFileW(wp, i, b, ln + 1)
                    files.append(b.value)
                shell32.DragFinish(wp)
                dev = self.drop_dev
                self.hide_drop()
                if files and dev:
                    self.on_drop(dev, files)
                return 0
        except Exception as e:
            print("overlay:", e, flush=True)
        return user32.DefWindowProcW(hwnd, msg, wp, lp)


# ==================================================================== 主迴圈
WM_CMD = 0x8000 + 1
FILE_WINDOWS = {"CabinetWClass", "ExploreWClass", "Progman", "WorkerW"}     # 檔案總管、桌面


class InputDaemon:
    def __init__(self, sock):
        self.sock = sock
        self.out = collections.deque()
        self.wake = threading.Event()
        self.cmds = collections.deque()
        self.sw = Switcher(self.emit)
        self.inj = Injector()
        self.inj.on_bar = lambda src, b: self._bar(src, b)
        self.bar_src = None               # 目前畫在這台螢幕上的切換列是誰的（''＝這台自己）
        self.screens = list_screens()
        self.sw.me = self.screens
        self.inj.set_screens(self.screens)
        self.mh = self.kh = None
        self.mproc, self.kproc = HOOKPROC(self._mouse), HOOKPROC(self._keyboard)
        self.park = (0, 0)
        self.press_files = False          # 左鍵是在檔案總管／桌面按下的（可能在拖檔案）
        self.drag_t = None
        self.beat = time.monotonic()
        self.seen = 0
        self.hook_seen = 0
        self.cur = (0, 0)
        self.stop = False
        self.away = ""

    def _bar(self, src, b):
        """任何執行緒都能呼叫：排到主執行緒再畫。"""
        if b is None and self.bar_src != src:
            return
        self.bar_src = src if b else None
        self.cmds.append(dict(t="bar", bar=b))
        user32.PostThreadMessageW(self.tid, WM_CMD, 0, 0)

    # ------------------------------------------------------------ 與主程式通訊
    def emit(self, m):
        if m["t"] == "bar":
            self._bar("", m["bar"])
            return
        if m["t"] == "in":
            last = self.out[-1] if self.out else None         # 還沒送出去的移動只留最新的位置
            if last and last["t"] == "in" and last["dev"] == m["dev"] and m["e"][0][0] == "m" and last["e"][-1][0] == "m":
                last["e"][-1] = m["e"][0]
                return
        elif m["t"] == "active":
            self._on_active(m)
        self.out.append(m)
        self.wake.set()

    def _writer(self):
        try:
            while not self.stop:
                self.wake.wait()
                self.wake.clear()
                buf = []
                while self.out:
                    buf.append(json.dumps(self.out.popleft(), ensure_ascii=False))
                if buf:
                    self.sock.sendall(("\n".join(buf) + "\n").encode("utf-8"))
        except OSError:
            pass
        self._quit()

    def _reader(self):
        try:
            f = self.sock.makefile("rb")
            for line in f:
                m = json.loads(line)
                if m["t"] == "inject":                        # 注入不必排隊，越快越好
                    self.inj.run(m.get("src") or "", m["e"])
                elif m["t"] == "release":
                    self.inj.release(m.get("src"))
                else:
                    self.cmds.append(m)
                    user32.PostThreadMessageW(self.tid, WM_CMD, 0, 0)
        except (OSError, ValueError) as e:
            print("inputd reader:", e, flush=True)
        self._quit()

    def _quit(self):
        self.stop = True
        self.wake.set()
        user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)

    def command(self, m):
        t = m["t"]
        if t == "bar":
            self.ov.show_bar(clean_bar(m["bar"]))
            return
        if t == "layout":
            self.sw.configure(m.get("enabled"), None, m.get("devs"), m.get("opts"))
        elif t == "beat":
            self.beat = time.monotonic()
        elif t == "switch":
            if not self.sw.active:                              # 用選單切換時，記住游標現在的位置，回來才放得回去
                p = W.POINT()
                user32.GetCursorPos(ctypes.byref(p))
                self.sw.last = (p.x, p.y)
            if not self.sw.go(m.get("dev") or "", "manual") and (m.get("dev") or "") != self.sw.active:
                self.emit(dict(t="hotkey", name="offline", dev=m.get("dev")))
        elif t == "lock":
            self.sw.locked = bool(m.get("on"))
            self.emit(dict(t="hotkey", name="lock", on=self.sw.locked))
        elif t == "keys":
            self.sw.keys_dev = (m.get("dev") or "") if m.get("on") else ""
        elif t == "tip":
            self.tip(m.get("text") or "")
        self._hooks()

    # ------------------------------------------------------------ 掛勾
    def _hooks(self):
        """只有真的需要時才掛勾：沒有其他裝置在線上、或關閉共用時，完全不接觸鍵盤滑鼠。"""
        hm = kernel32.GetModuleHandleW(None)
        wm, wk = self.sw.wants_mouse(), self.sw.wants_keys()
        if wm and not self.mh:
            self.mh = user32.SetWindowsHookExW(14, self.mproc, hm, 0)
            self.hook_seen = 0
        elif not wm and self.mh:
            user32.UnhookWindowsHookEx(self.mh)
            self.mh = None
        if wk and not self.kh:
            self.kh = user32.SetWindowsHookExW(13, self.kproc, hm, 0)
            self.sw.owner = {k: v for k, v in self.sw.owner.items() if k.startswith("btn")}
        elif not wk and self.kh:
            user32.UnhookWindowsHookEx(self.kh)
            self.kh = None

    def _unhook(self):
        for h in (self.mh, self.kh):
            if h:
                user32.UnhookWindowsHookEx(h)
        self.mh = self.kh = None

    def _mouse(self, n, w, l):
        if n >= 0:
            try:
                m = ctypes.cast(l, ctypes.POINTER(MSLL)).contents
                if m.extra != TAG and self._mouse_event(w, m):
                    return 1
            except Exception as e:
                print("mouse hook:", e, flush=True)
        return user32.CallNextHookEx(None, n, w, l)

    def _mouse_event(self, w, m):
        self.hook_seen += 1
        sw = self.sw
        if w == 0x0200:                                         # WM_MOUSEMOVE
            if sw.active:
                dx, dy = m.pt.x - self.park[0], m.pt.y - self.park[1]
                if dx or dy:
                    sw.remote_move(dx, dy)
                return True
            if self.press_files and self.sw.opts.get("drop", True):
                self._drag_edge(m.pt.x, m.pt.y)
            return sw.local_move(m.pt.x, m.pt.y)
        if w in (0x0201, 0x0202):
            if w == 0x0201 and not sw.active:
                self.press_files = self._from_explorer(m.pt)
            elif w == 0x0202:
                self.press_files, self.drag_t = False, None
            return sw.button("0", w == 0x0201)
        if w in (0x0204, 0x0205):
            return sw.button("2", w == 0x0204)
        if w in (0x0207, 0x0208):
            return sw.button("1", w == 0x0207)
        if w in (0x020B, 0x020C):
            return sw.button("4" if (m.data >> 16) == 2 else "3", w == 0x020B)
        if w in (0x020A, 0x020E):
            d = ctypes.c_short(m.data >> 16).value
            return sw.wheel(0, d) if w == 0x020A else sw.wheel(d, 0)
        return False

    def _keyboard(self, n, w, l):
        if n >= 0:
            try:
                k = ctypes.cast(l, ctypes.POINTER(KBLL)).contents
                if k.extra != TAG and k.vk != 0xE7:             # VK_PACKET：其他程式送的文字，不處理
                    if self.sw.key(keys.from_hook(k.vk, k.scan, k.flags & 1), not (k.flags & 0x80)):
                        return 1
            except Exception as e:
                print("key hook:", e, flush=True)
        return user32.CallNextHookEx(None, n, w, l)

    def _from_explorer(self, pt):
        h = user32.GetAncestor(user32.WindowFromPoint(pt), 2)
        b = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, b, 64)
        return b.value in FILE_WINDOWS

    def _drag_edge(self, x, y):
        hit = self.sw.edge_at(x, y)
        if not hit:
            self.drag_t = None
        elif self.drag_t is None:
            self.drag_t = (time.monotonic(), hit, x, y)

    # ------------------------------------------------------------ 切換
    def _on_active(self, m):
        dev = m["dev"]
        if dev:
            p = self.screens[0]
            self.park = (p["x"] + p["w"] - 1, p["y"] + p["h"] - 1)     # 游標停在主螢幕右下角一個點，幾乎看不到
            user32.SetCursorPos(*self.park)
        elif m.get("at"):
            user32.SetCursorPos(int(m["at"][0]), int(m["at"][1]))
        self.away = dev
        self.tipq = "回到這台電腦" if not dev else "現在操作：" + self.sw.devs[dev].get("name", "")

    def tip(self, text):
        if self.sw.opts.get("tip", True) and text:
            self.ov.show_tip(text, self.screens[0])

    # ------------------------------------------------------------ 定時檢查
    def tick(self):
        now = time.monotonic()
        self.ov.tick()
        self.sw.bar_tick()
        if getattr(self, "tipq", ""):
            self.tip(self.tipq)
            self.tipq = ""
        if self.drag_t and now - self.drag_t[0] > 0.3 and not self.ov.drop_dev:
            _, (direction, dev), x, y = self.drag_t
            from .switcher import nearest
            self.ov.show_drop("📁\n放到這裡\n傳送到\n" + self.sw.devs[dev].get("name", ""), dev, direction, nearest(self.screens, x, y), x, y)
        elif self.ov.drop_dev and not self.press_files:
            self.drop_end = getattr(self, "drop_end", None) or now       # 放開後等一下讓「放下檔案」訊息先處理
            if now - self.drop_end > 0.8:
                self.ov.hide_drop()
                self.drop_end = None
        self.seen += 1
        if self.seen % 5:
            return
        # 每 0.5 秒：鎖定畫面／UAC → 立刻放開；主程式沒心跳 → 放開；螢幕設定改變 → 通知
        if self.sw.active and (input_desktop() != "Default" or now - self.beat > 6):
            self.sw.go("", "secure" if now - self.beat <= 6 else "lost")
        if self.seen % 20 == 0:
            s = list_screens()
            if s != self.screens:
                self.screens = self.sw.me = s
                self.inj.set_screens(s)
                self.emit(dict(t="screens", screens=s))
            # 掛勾回應太慢時 Windows 會默默移除 → 游標有動但掛勾沒收到，就重新掛
            p = W.POINT()
            user32.GetCursorPos(ctypes.byref(p))
            if self.mh and (p.x, p.y) != self.cur and self.hook_seen == 0 and not self.inj.held:
                self._unhook()
                self._hooks()
            self.cur, self.hook_seen = (p.x, p.y), 0

    def run(self):
        dpi_aware()
        self.screens = self.sw.me = list_screens()
        self.inj.set_screens(self.screens)
        self.tid = kernel32.GetCurrentThreadId()
        sys.setswitchinterval(0.0005)
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x8000)          # 比一般高一點，滑鼠才不會頓
        self.ov = Overlay(lambda dev, files: self.emit(dict(t="drop", dev=dev, files=files)))
        msg = W.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        for f in (self._writer, self._reader):
            threading.Thread(target=f, daemon=True).start()
        self.emit(dict(t="hello", pid=os.getpid(), screens=self.screens, elevated=is_elevated()))
        user32.SetTimer(None, 0, 100, None)
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_CMD:
                    while self.cmds:
                        try:
                            self.command(self.cmds.popleft())
                        except Exception as e:
                            print("command:", e, flush=True)
                elif msg.message == 0x0113 and not msg.hWnd:
                    self.tick()
                else:
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._unhook()
            self.inj.release()
            if self.sw.active:                                   # 正在操作別台時被關閉 → 游標放回原位
                h = self.sw.home_at or self.sw.last
                user32.SetCursorPos(int(h[0]), int(h[1]))


def main(port, token):
    s = socket.create_connection(("127.0.0.1", int(port)), timeout=5)
    s.settimeout(None)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.sendall((token + "\n").encode())
    InputDaemon(s).run()
