"""輸入小程序（macOS）：攔截滑鼠鍵盤、替別台注入輸入、螢幕邊緣拖檔放置區、切換提示。介面與 inputd.py（Windows）相同。

* 需要「系統設定 → 隱私權與安全性 → 輔助使用」的權限；沒有權限時不攔截，每 2 秒檢查一次，開啟後自動生效。
* 座標一律用「點」（不是 Retina 像素），所以 scale 固定為 1。
* 主程式關閉 → 連線中斷 → 這個小程序立刻結束，系統自動解除攔截並還原游標。不記錄任何按鍵內容。
"""
import collections
import ctypes
import json
import os
import signal
import socket
import sys
import threading
import time

import objc
import Quartz as Q
from AppKit import (NSApplication, NSBezierPath, NSColor, NSEvent, NSFont, NSFontAttributeName, NSForegroundColorAttributeName,
                    NSMutableParagraphStyle, NSPanel, NSTextAlignmentCenter, NSParagraphStyleAttributeName, NSPasteboard, NSView)
from Foundation import CFPreferencesAppSynchronize, CFPreferencesCopyAppValue, NSURL, NSMakeRect, NSObject, NSString, NSTimer
from PyObjCTools import AppHelper

from . import keys
from .macutil import preload
from .switcher import BAR, Switcher, clean_bar, nearest

preload(Q)
TAG = 0x5A4D534B                    # 自己注入的事件做記號，攔截時看到就放行
FILE_URL = "public.file-url"
_AS = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
_CARBON = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
_IOKIT = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
_CF = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_CF.CFStringCreateWithCString.restype = ctypes.c_void_p
_CF.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
_CF.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
_CF.CFStringGetCString.restype = ctypes.c_bool
_CF.CFRelease.argtypes = [ctypes.c_void_p]
_CARBON.TISCopyCurrentKeyboardInputSource.restype = ctypes.c_void_p
_CARBON.TISGetInputSourceProperty.restype = ctypes.c_void_p
_CARBON.TISGetInputSourceProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_AS.AXIsProcessTrusted.restype = ctypes.c_bool
_CARBON.IsSecureEventInputEnabled.restype = ctypes.c_bool


def cfstr(s):
    return ctypes.c_void_p(_CF.CFStringCreateWithCString(None, s.encode(), 0x08000100))


NAME = cfstr("ZMSShareKVM")


def trusted():
    return bool(_AS.AXIsProcessTrusted())


def list_screens():
    err, ids, n = Q.CGGetActiveDisplayList(16, None, None)
    out = []
    for d in (ids or [])[:n or 0]:
        if Q.CGDisplayMirrorsDisplay(d):
            continue
        r = Q.CGDisplayBounds(d)
        w, h = int(r.size.width), int(r.size.height)
        mode = Q.CGDisplayCopyDisplayMode(d)
        px = Q.CGDisplayModeGetPixelWidth(mode) / max(1, w) if mode else 1
        out.append(dict(x=int(r.origin.x), y=int(r.origin.y), w=w, h=h, primary=bool(Q.CGDisplayIsMain(d)), scale=1.0,
                        px=round(px, 2), id=int(d), name="內建螢幕" if Q.CGDisplayIsBuiltin(d) else "外接螢幕"))
    out.sort(key=lambda s: (not s["primary"], s["x"], s["y"]))
    return out or [dict(x=0, y=0, w=1440, h=900, primary=True, scale=1.0, px=1, id=0, name="")]


def _pref(key, app):
    CFPreferencesAppSynchronize(app)                             # 使用者可能剛在系統設定改過
    return CFPreferencesCopyAppValue(key, app)


def roman_caps():
    """系統設定「使用大寫鎖定鍵來切換 ABC 輸入方式」有沒有打開。"""
    return bool(_pref("TISRomanSwitchState", "NSGlobalDomain"))


SOURCE = {"id": ""}                 # 目前的輸入方式（只能在主執行緒讀，由 tick 更新）


def read_source():
    s = _CARBON.TISCopyCurrentKeyboardInputSource()
    if s:
        p = _CARBON.TISGetInputSourceProperty(s, ctypes.c_void_p.in_dll(_CARBON, "kTISPropertyInputSourceID"))
        b = ctypes.create_string_buffer(200)
        if p and _CF.CFStringGetCString(p, b, 200, 0x08000100):
            SOURCE["id"] = b.value.decode()
        _CF.CFRelease(s)


def ime_hotkey():
    """「選擇上一個輸入方式」目前設定的快速鍵（代號 60）；關掉就用「下一個」（61）；都沒有設定時是系統預設的 ⌃空白鍵。"""
    d = _pref("AppleSymbolicHotKeys", "com.apple.symbolichotkeys") or {}
    for k in ("60", "61"):
        o = d.get(k)
        if o and o.get("enabled"):
            p = (o.get("value") or {}).get("parameters") or []
            if len(p) == 3:
                return int(p[1]), int(p[2]) & 0x1E0000
    return 49, 0x40000


def screen_locked():
    d = Q.CGSessionCopyCurrentDictionary()
    return not d or bool(d.get("CGSSessionScreenIsLocked"))


def cursor_pos():
    p = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return p.x, p.y


class Cursor:
    """操作別台時：游標藏起來並固定不動，位移量照樣收得到。"""

    def __init__(self):
        self.away = False
        try:                                                     # 讓背景程式也能隱藏游標
            _AS._CGSDefaultConnection.restype = ctypes.c_int
            _AS.CGSSetConnectionProperty.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
            c = _AS._CGSDefaultConnection()
            _AS.CGSSetConnectionProperty(c, c, cfstr("SetsCursorInBackground"), ctypes.c_void_p.in_dll(_CF, "kCFBooleanTrue"))
        except Exception as e:
            print("cursor:", e, flush=True)

    def leave(self):
        if not self.away:
            self.away = True
            Q.CGDisplayHideCursor(Q.CGMainDisplayID())
            Q.CGAssociateMouseAndMouseCursorPosition(False)

    def back(self, at=None):
        if at:
            Q.CGWarpMouseCursorPosition((float(at[0]), float(at[1])))
        if self.away:
            self.away = False
            Q.CGAssociateMouseAndMouseCursorPosition(True)       # 緊接在移動游標之後呼叫，滑鼠才不會頓 0.25 秒
            Q.CGDisplayShowCursor(Q.CGMainDisplayID())


# ==================================================================== 注入（別台操作這台）
class Injector:
    # 按鈕 → (按下, 放開, 拖曳, 按鈕編號)
    BTN = {"0": (1, 2, 6, 0), "2": (3, 4, 7, 1), "1": (25, 26, 27, 2), "3": (25, 26, 27, 3), "4": (25, 26, 27, 4)}

    def __init__(self):
        self.lock = threading.Lock()
        self.held = {}
        self.screens = []
        self.src = Q.CGEventSourceCreate(Q.kCGEventSourceStateHIDSystemState)
        self.pos = cursor_pos()
        self.click = (None, 0.0, 0, 0, 0)                        # 按鈕、時間、x、y、連按次數
        self.rest = [0.0, 0.0]
        self.woke = 0.0
        self.on_bar = lambda src, bar: None
        self.ime_t = 0.0
        self.aid = ctypes.c_uint32(0)

    def set_screens(self, screens):
        self.screens = screens

    # ---------------------------------------------------------------- 送出
    def _flags(self):
        f = 0
        for h in self.held.values():
            for c in h:
                a, b = keys.MAC_MODS.get(c, (0, 0))
                f |= a | b
        return f

    def _post(self, e, flags=None):
        if e is None:
            return
        Q.CGEventSetIntegerValueField(e, Q.kCGEventSourceUserData, TAG)
        Q.CGEventSetFlags(e, self._flags() if flags is None else flags)
        Q.CGEventPost(Q.kCGHIDEventTap, e)

    def _buttons(self):
        return [c[3:] for h in self.held.values() for c in h if c.startswith("btn")]

    def _move(self, x, y):
        s = nearest(self.screens, x, y)
        x = float(min(max(x, s["x"]), s["x"] + s["w"] - 1))
        y = float(min(max(y, s["y"]), s["y"] + s["h"] - 1))
        b = self._buttons()
        typ, num = (self.BTN[b[0]][2], self.BTN[b[0]][3]) if b else (Q.kCGEventMouseMoved, 0)
        e = Q.CGEventCreateMouseEvent(self.src, typ, (x, y), num)
        Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventDeltaX, int(round(x - self.pos[0])))
        Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventDeltaY, int(round(y - self.pos[1])))
        self.pos = (x, y)
        self._post(e)

    def _button(self, b, down):
        dn, up, _, num = self.BTN[b]
        x, y = self.pos
        now = time.monotonic()
        if down:                                                 # macOS 要自己算連按次數，雙擊才有效
            lb, t, lx, ly, n = self.click
            n = n + 1 if lb == b and now - t < NSEvent.doubleClickInterval() and abs(x - lx) < 5 and abs(y - ly) < 5 else 1
            self.click = (b, now, x, y, n)
        e = Q.CGEventCreateMouseEvent(self.src, dn if down else up, (x, y), num)
        Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventClickState, max(1, self.click[4]))
        self._post(e)

    def _wheel(self, dx, dy):
        # 一格 120 ＝ 100 點，和瀏覽器在 Windows 上一樣
        self.rest[0] += -dx / 1.2
        self.rest[1] += dy / 1.2
        x, y = int(self.rest[0]), int(self.rest[1])
        self.rest[0] -= x
        self.rest[1] -= y
        if x or y:
            self._post(Q.CGEventCreateScrollWheelEvent(self.src, Q.kCGScrollEventUnitPixel, 2, y, x))

    def _key(self, code, down, again=False):
        if code in keys.MAC_MEDIA:
            k = keys.MAC_MEDIA[code]
            ev = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                14, (0, 0), 0xA00 if down else 0xB00, 0, 0, None, 8, (k << 16) | ((0xA if down else 0xB) << 8), -1)
            self._post(ev.CGEvent(), 0xA00 if down else 0xB00)
            return
        vk = keys.MAC.get(code)
        if vk is None and code.startswith("mk:") and code[3:].isdigit():
            vk = int(code[3:])
        if vk is None or vk > 127:
            return
        if code == "CapsLock":
            if down and not again:
                if roman_caps():
                    self._ime()
                else:
                    self._caps()
            return
        e = Q.CGEventCreateKeyboardEvent(self.src, vk, bool(down))
        own = Q.CGEventGetFlags(e) & (0x800000 | 0x200000)       # 方向鍵、數字鍵盤自帶的旗標要留著
        if again:
            Q.CGEventSetIntegerValueField(e, Q.kCGKeyboardEventAutorepeat, 1)
        caps = Q.CGEventSourceFlagsState(Q.kCGEventSourceStateHIDSystemState) & 0x10000
        self._post(e, self._flags() | own | caps | 0x100)

    def _ime(self, retry=True):
        """切換中英文：送出這台 Mac 自己的「選擇上一個輸入方式」快速鍵。直接呼叫系統的選擇函式，中文輸入法常常只換了圖示、沒有真的生效。
        每個按鍵要隔一下，太快系統會漏掉（實測沒有間隔時隔次失敗）；送出後再確認一次，沒換成功就補按。"""
        vk, flags = ime_hotkey()
        mods = [(a, f) for a, f in ((59, 0x40000), (58, 0x80000), (56, 0x20000), (55, 0x100000)) if flags & f]
        seq, f = [], 0
        for a, m in mods:
            f |= m
            seq.append((a, True, f))
        seq += [(vk, True, f), (vk, False, f)]
        for a, m in reversed(mods):
            f &= ~m
            seq.append((a, False, f))
        old, now = SOURCE["id"], time.monotonic()
        quick, self.ime_t = now - self.ime_t < 0.8, now          # 連續切換時讀到的狀態可能還沒更新，不做補按
        for a, down, fl in seq:
            self._post(Q.CGEventCreateKeyboardEvent(self.src, a, down), fl | 0x100)
            time.sleep(0.015)

        def check():
            if self.ime_t == now and SOURCE["id"] == old and not any(self.held.values()):
                with self.lock, objc.autorelease_pool():
                    self._ime(False)
        if retry and old and not quick:
            threading.Timer(0.6, check).start()

    def _caps(self):
        try:
            _IOKIT.IOServiceMatching.restype = ctypes.c_void_p
            _IOKIT.IOServiceGetMatchingService.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
            _IOKIT.IOServiceGetMatchingService.restype = ctypes.c_uint32
            task = ctypes.c_uint32.in_dll(ctypes.CDLL(None), "mach_task_self_")
            svc = _IOKIT.IOServiceGetMatchingService(0, _IOKIT.IOServiceMatching(b"IOHIDSystem"))
            conn, on = ctypes.c_uint32(0), ctypes.c_bool(False)
            if _IOKIT.IOServiceOpen(svc, task, 1, ctypes.byref(conn)) == 0:
                _IOKIT.IOHIDGetModifierLockState(conn, 1, ctypes.byref(on))
                _IOKIT.IOHIDSetModifierLockState(conn, 1, ctypes.c_bool(not on.value))
                _IOKIT.IOServiceClose(conn)
            _IOKIT.IOObjectRelease(svc)
        except Exception as e:
            print("caps:", e, flush=True)

    def _text(self, s):
        s = s[:2000].replace("\r\n", "\n")
        for i, line in enumerate(s.split("\n")):
            if i:
                self._key("Enter", 1)
                self._key("Enter", 0)
            for j in range(0, len(line), 10):
                part = line[j:j + 10]
                n = len(part.encode("utf-16-le")) // 2
                for down in (True, False):
                    e = Q.CGEventCreateKeyboardEvent(self.src, 0, down)
                    Q.CGEventKeyboardSetUnicodeString(e, n, part)
                    self._post(e, 0)

    def _wake(self):
        """有人從別台操作 → 螢幕如果關著就點亮。"""
        now = time.monotonic()
        if now - self.woke > 20:
            self.woke = now
            _IOKIT.IOPMAssertionDeclareUserActivity(NAME, 0, ctypes.byref(self.aid))

    # ---------------------------------------------------------------- 執行
    def run(self, src, events):
        with self.lock, objc.autorelease_pool():
            if not trusted():
                return
            self._wake()
            held = self.held.setdefault(src, set())
            for e in events:
                k = e[0]
                if k == "enter":
                    self.pos = cursor_pos()
                if k in ("m", "enter"):
                    self._move(e[1], e[2])
                elif k == "b" and str(e[1]) in self.BTN:
                    if e[2]:
                        self._button(str(e[1]), True)
                        held.add("btn" + str(e[1]))
                    elif "btn" + str(e[1]) in held:
                        held.discard("btn" + str(e[1]))
                        self._button(str(e[1]), False)
                elif k == "w":
                    self._wheel(max(-2400, min(2400, float(e[1]))), max(-2400, min(2400, float(e[2]))))
                elif k == "k":
                    c = str(e[1])
                    again = bool(e[2]) and c in held
                    if again and c in keys.MAC_MODS:
                        continue
                    (held.add if e[2] else held.discard)(c)
                    self._key(c, bool(e[2]), again)
                elif k == "ime":                                 # 別台按了 Windows 習慣的中英文切換鍵（由 net.js 判斷）
                    self._ime()
                elif k == "t":
                    self._text(str(e[1]))
                elif k == "bar":                                 # 別台的切換列要顯示在這台的螢幕上
                    self.on_bar(src, e[1] if len(e) > 1 else None)
                elif k in ("leave", "r"):
                    self._release(held)
                    self.on_bar(src, None)

    def _release(self, held):
        for c in list(held):
            held.discard(c)
            if c.startswith("btn"):
                self._button(c[3:], False)
            else:
                self._key(c, False)

    def release(self, src=None):
        with self.lock:
            for s in ([src] if src else list(self.held)):
                h = self.held.get(s)
                if h:
                    self._release(h)
                self.held.pop(s, None)
                self.on_bar(s, None)


# ==================================================================== 浮動視窗（切換提示、邊緣放檔區）
class KMOverlayView(NSView):
    def initWithOwner_drop_(self, owner, drop):
        self = objc.super(KMOverlayView, self).initWithFrame_(NSMakeRect(0, 0, 10, 10))
        if self is not None:
            self.owner, self.drop, self.text, self.size = owner, drop, "", 24
            if drop:
                self.registerForDraggedTypes_([FILE_URL])
        return self

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        b = self.bounds()
        (NSColor.colorWithSRGBRed_green_blue_alpha_(0.055, 0.647, 0.643, 0.92) if self.drop
         else NSColor.colorWithSRGBRed_green_blue_alpha_(0.09, 0.25, 0.56, 0.92)).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(b, 16, 16).fill()
        st = NSMutableParagraphStyle.alloc().init()
        st.setAlignment_(NSTextAlignmentCenter)
        s = NSString.stringWithString_(self.text)
        at = {NSFontAttributeName: NSFont.boldSystemFontOfSize_(self.size), NSForegroundColorAttributeName: NSColor.whiteColor(),
              NSParagraphStyleAttributeName: st}
        box = s.boundingRectWithSize_options_attributes_((b.size.width - 24, 2000), 1, at)
        s.drawInRect_withAttributes_(NSMakeRect(12, max(8, (b.size.height - box.size.height) / 2), b.size.width - 24, b.size.height), at)

    def draggingEntered_(self, info):
        return 1                                                 # NSDragOperationCopy

    def draggingUpdated_(self, info):
        return 1

    def prepareForDragOperation_(self, info):
        return True

    def performDragOperation_(self, info):
        return bool(self.owner.dropped(info.draggingPasteboard()))


class KMBarView(NSView):
    """切換列：標題＋裝置清單。點選由操作的那台判斷，這裡只負責畫。"""
    def initWithFrame_(self, frame):
        self = objc.super(KMBarView, self).initWithFrame_(frame)
        if self is not None:
            self.spec = None
        return self

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        b, sz = self.spec, self.bounds().size
        if not b:
            return
        k = b["k"]
        rgb = NSColor.colorWithSRGBRed_green_blue_alpha_

        def text(s, x, y, w, h, bold, color, center=False):
            st = NSMutableParagraphStyle.alloc().init()
            st.setLineBreakMode_(4)                              # 太長用…
            if center:
                st.setAlignment_(NSTextAlignmentCenter)
            f = NSFont.boldSystemFontOfSize_(15 * k) if bold else NSFont.systemFontOfSize_(15 * k)
            at = {NSFontAttributeName: f, NSForegroundColorAttributeName: color, NSParagraphStyleAttributeName: st}
            hh = 20 * k
            NSString.stringWithString_(s).drawInRect_withAttributes_(NSMakeRect(x, y + (h - hh) / 2, w, hh), at)
        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(self.bounds(), 10 * k, 10 * k)
        path.addClip()
        rgb(0.118, 0.161, 0.231, 0.96).setFill()
        path.fill()
        th, rh = BAR["pill"][1] * k, BAR["row"][1] * k
        rgb(0.09, 0.25, 0.56, 1).setFill()
        NSBezierPath.fillRect_(NSMakeRect(0, 0, sz.width, th))
        text(b["title"], 10 * k, 0, sz.width - 20 * k, th, True, NSColor.whiteColor(), True)
        for i, r in enumerate(b["rows"]):
            y = th + rh * i
            if i == b["hover"] and r["on"]:
                rgb(0.055, 0.647, 0.643, 1).setFill()
                NSBezierPath.fillRect_(NSMakeRect(4 * k, y + 2 * k, sz.width - 8 * k, rh - 4 * k))
            text(("● " if r["cur"] else "　") + r["text"], 14 * k, y, sz.width - 26 * k, rh, r["cur"], NSColor.whiteColor() if r["on"] else rgb(0.55, 0.58, 0.63, 1))


def pasteboard_files(pb):
    out = []
    for item in pb.pasteboardItems() or []:
        s = item.stringForType_(FILE_URL)
        u = NSURL.URLWithString_(s) if s else None
        if u is not None and u.isFileURL():
            out.append(str(u.filePathURL().path()))              # 「檔案代號」型的網址也轉成真正的路徑
    return out


class Overlay:
    def __init__(self, on_drop):
        self.on_drop = on_drop
        self.tip, self.drop, self.bar = self._make(False), self._make(True), self._make(False)
        self.bar.setContentView_(KMBarView.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10)))
        self.tip_until = 0
        self.drop_dev = ""

    def _make(self, drop):
        p = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, 10, 10), 1 << 7, 2, False)      # 無邊框、不搶焦點
        p.setLevel_(499 if drop else 1000)                       # 放檔區要低於系統的拖曳圖層（500），否則收不到拖進來的檔案
        p.setOpaque_(False)
        p.setBackgroundColor_(NSColor.clearColor())
        p.setHasShadow_(True)
        p.setHidesOnDeactivate_(False)
        p.setReleasedWhenClosed_(False)
        p.setIgnoresMouseEvents_(not drop)
        p.setCollectionBehavior_(1 | 16 | 256)                   # 所有桌面、不受 Mission Control 影響、全螢幕上也看得到
        p.setContentView_(KMOverlayView.alloc().initWithOwner_drop_(self, drop))
        return p

    def _show(self, p, text, size, x, y, w, h):
        v = p.contentView()
        v.text, v.size = text, size
        top = Q.CGDisplayBounds(Q.CGMainDisplayID()).size.height
        p.setFrame_display_(NSMakeRect(x, top - y - h, w, h), True)
        v.setNeedsDisplay_(True)
        p.orderFrontRegardless()

    def show_tip(self, text, screen, secs=1.4):
        w = min(600, 90 + 25 * len(text))
        self._show(self.tip, text, 22, screen["x"] + (screen["w"] - w) / 2, screen["y"] + screen["h"] * 0.12, w, 60)
        self.tip_until = time.monotonic() + secs

    def show_bar(self, b):
        if not b:
            self.bar.orderOut_(None)
            return
        v = self.bar.contentView()
        v.spec = b
        top = Q.CGDisplayBounds(Q.CGMainDisplayID()).size.height
        self.bar.setFrame_display_(NSMakeRect(b["x"], top - b["y"] - b["h"], b["w"], b["h"]), True)
        v.setNeedsDisplay_(True)
        self.bar.orderFrontRegardless()

    def show_drop(self, text, dev, direction, screen, x, y):
        w, h = 190, 200
        px = {"left": screen["x"], "right": screen["x"] + screen["w"] - w}.get(direction, x - w / 2)
        py = {"up": screen["y"], "down": screen["y"] + screen["h"] - h}.get(direction, y - h / 2)
        px = min(max(px, screen["x"]), screen["x"] + screen["w"] - w)
        py = min(max(py, screen["y"]), screen["y"] + screen["h"] - h)
        self.drop_dev = dev
        self._show(self.drop, text, 20, px, py, w, h)

    def dropped(self, pb):
        files, dev = pasteboard_files(pb), self.drop_dev
        self.hide_drop()
        if files and dev:
            self.on_drop(dev, files)
            return True
        return False

    def hide_drop(self):
        if self.drop_dev:
            self.drop_dev = ""
            self.drop.orderOut_(None)

    def tick(self):
        if self.tip_until and time.monotonic() > self.tip_until:
            self.tip_until = 0
            self.tip.orderOut_(None)


# ==================================================================== 主迴圈
class KMTicker(NSObject):
    def tick_(self, timer):
        try:
            self.daemon.tick()
        except Exception as e:
            print("tick:", e, flush=True)


class KMInputApp(NSObject):
    """系統把這個小程序和主程式當成同一個 App：送到這裡的「結束」「打開」要轉給主程式。"""

    def applicationShouldTerminate_(self, app):
        self.daemon.tell(dict(t="quit"))
        self.daemon.finish()
        return 1

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, has):
        self.daemon.tell(dict(t="reopen"))
        return False


MOUSE_MASK = sum(1 << t for t in (1, 2, 3, 4, 5, 6, 7, 22, 25, 26, 27, 29, 30, 31, 32))      # 含觸控板手勢：操作別台時不要讓這台換桌面
KEY_MASK = sum(1 << t for t in (10, 11, 12))
DOWN_UP = {1: ("0", True), 2: ("0", False), 3: ("2", True), 4: ("2", False)}


class InputDaemon:
    def __init__(self, sock):
        self.sock = sock
        self.out = collections.deque()
        self.wake = threading.Event()
        self.sw = Switcher(self.emit)
        self.sw.esc = True                                       # Mac 筆電沒有 Home 鍵：⌃⌥Esc 也能緊急返回
        self.screens = self.sw.me = list_screens()
        self.inj = Injector()
        self.inj.on_bar = lambda src, b: self._bar(src, b)
        self.bar_src = None                                      # 目前畫在這台螢幕上的切換列是誰的（''＝這台自己）
        self.inj.set_screens(self.screens)
        self.cursor = Cursor()
        self.taps = {}                                           # mouse／keys → (tap, source)
        self.ax = trusted()
        self.left = False
        self.drag_n = 0
        self.press_files = False
        self.drag_t = None
        self.drop_end = None
        self.beat = time.monotonic()
        self.seen = 0
        self.tipq = ""
        self.stop = False
        self.secure = False

    def _bar(self, src, b):
        """任何執行緒都能呼叫：排到主執行緒再畫。"""
        if b is None and self.bar_src != src:
            return
        self.bar_src = src if b else None
        AppHelper.callAfter(self.ov.show_bar, clean_bar(b))

    # ------------------------------------------------------------ 與主程式通訊
    def emit(self, m):
        if m["t"] == "bar":
            self._bar("", m["bar"])
            return
        if m["t"] == "in":
            last = self.out[-1] if self.out else None
            if last and last["t"] == "in" and last["dev"] == m["dev"] and m["e"][0][0] == "m" and last["e"][-1][0] == "m":
                last["e"][-1] = m["e"][0]
                return
        elif m["t"] == "active":
            self._on_active(m)
        self.out.append(m)
        self.wake.set()

    def tell(self, m):
        """立刻送給主程式（等一下就要結束，不能排隊）。"""
        try:
            self.sock.sendall((json.dumps(m) + "\n").encode())
        except OSError:
            pass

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
            for line in self.sock.makefile("rb"):
                m = json.loads(line)
                if m["t"] == "inject":
                    try:
                        self.inj.run(m.get("src") or "", m["e"])
                    except Exception as e:                       # 單一事件有問題不能讓整個小程序停掉
                        print("inject:", repr(e), flush=True)
                elif m["t"] == "release":
                    self.inj.release(m.get("src"))
                else:
                    AppHelper.callAfter(self.command, m)
        except (OSError, ValueError) as e:
            print("inputd reader:", e, flush=True)
        self._quit()

    def _quit(self):
        if not self.stop:
            self.stop = True
            self.wake.set()
            threading.Timer(2, lambda: os._exit(1)).start()      # 主執行緒卡住也一定會結束
            AppHelper.callAfter(self.finish)

    def finish(self):
        for k in list(self.taps):
            self._untap(k)
        self.inj.release()
        self.cursor.back((self.sw.home_at or self.sw.last) if self.sw.active else None)
        os._exit(0)

    def command(self, m):
        try:
            t = m["t"]
            if t == "layout":
                self.sw.configure(m.get("enabled"), None, m.get("devs"), m.get("opts"))
            elif t == "beat":
                self.beat = time.monotonic()
            elif t == "switch":
                dev = m.get("dev") or ""
                if dev and not self.ax:
                    self.tip("請先開啟「輔助使用」權限")
                    return
                if not self.sw.active:
                    self.sw.last = cursor_pos()
                if not self.sw.go(dev, "manual") and dev != self.sw.active:
                    self.emit(dict(t="hotkey", name="offline", dev=dev))
            elif t == "lock":
                self.sw.locked = bool(m.get("on"))
                self.emit(dict(t="hotkey", name="lock", on=self.sw.locked))
            elif t == "keys":
                self.sw.keys_dev = (m.get("dev") or "") if m.get("on") else ""
            elif t == "tip":
                self.tip(m.get("text") or "")
            self._hooks()
        except Exception as e:
            print("command:", e, flush=True)

    # ------------------------------------------------------------ 攔截
    def _hooks(self):
        """只有真的需要時才攔截：沒有其他裝置在線上、或關閉共用時，完全不接觸鍵盤滑鼠。"""
        for k, want, mask, fn in (("mouse", self.sw.wants_mouse(), MOUSE_MASK, self._mouse), ("keys", self.sw.wants_keys(), KEY_MASK, self._keys)):
            if want and self.ax and k not in self.taps:
                tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap, Q.kCGEventTapOptionDefault, mask, fn, None)
                if tap is None:
                    self.ax = False
                    continue
                src = Q.CFMachPortCreateRunLoopSource(None, tap, 0)
                Q.CFRunLoopAddSource(Q.CFRunLoopGetMain(), src, Q.kCFRunLoopCommonModes)
                Q.CGEventTapEnable(tap, True)
                self.taps[k] = (tap, src)
                if k == "keys":
                    self.sw.owner = {a: b for a, b in self.sw.owner.items() if a.startswith("btn")}
            elif not (want and self.ax) and k in self.taps:
                self._untap(k)

    def _untap(self, k):
        tap, src = self.taps.pop(k)
        Q.CGEventTapEnable(tap, False)
        Q.CFRunLoopRemoveSource(Q.CFRunLoopGetMain(), src, Q.kCFRunLoopCommonModes)
        Q.CFMachPortInvalidate(tap)

    def _retap(self, k):
        if k in self.taps:                                       # 回應太慢或按了特殊組合鍵時，系統會暫停攔截 → 立刻恢復
            Q.CGEventTapEnable(self.taps[k][0], True)

    def _mouse(self, proxy, typ, ev, ref):
        try:
            if typ in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
                self._retap("mouse")
                return ev
            if Q.CGEventGetIntegerValueField(ev, Q.kCGEventSourceUserData) == TAG:
                return ev
            return None if self._mouse_event(typ, ev) else ev
        except Exception as e:
            print("mouse tap:", e, flush=True)
            return ev

    def _mouse_event(self, typ, ev):
        sw = self.sw
        if typ in (5, 6, 7, 27):
            dx = Q.CGEventGetIntegerValueField(ev, Q.kCGMouseEventDeltaX)
            dy = Q.CGEventGetIntegerValueField(ev, Q.kCGMouseEventDeltaY)
            if sw.active:
                if dx or dy:
                    sw.remote_move(dx, dy)
                return True
            p = Q.CGEventGetLocation(ev)
            x, y = p.x, p.y
            if self.press_files and sw.opts.get("drop", True):
                self._drag_edge(x, y)
            # 游標被擋在螢幕邊緣時，座標不會再變；用位移量判斷使用者還在往外推
            s = nearest(self.screens, x, y)
            if (x <= s["x"] + 1 and dx < 0) or (x >= s["x"] + s["w"] - 2 and dx > 0):
                x = (s["x"] if dx < 0 else s["x"] + s["w"] - 1) + dx
            if (y <= s["y"] + 1 and dy < 0) or (y >= s["y"] + s["h"] - 2 and dy > 0):
                y = (s["y"] if dy < 0 else s["y"] + s["h"] - 1) + dy
            return sw.local_move(x, y)
        if typ in DOWN_UP:
            b, down = DOWN_UP[typ]
            if b == "0":
                self.left, self.press_files, self.drag_t = down and not sw.active, False, None
                if self.left:
                    self.drag_n = self._drag_pb().changeCount()
            return sw.button(b, down)
        if typ in (25, 26):
            n = Q.CGEventGetIntegerValueField(ev, Q.kCGMouseEventButtonNumber)
            b = {2: "1", 3: "3", 4: "4"}.get(n)
            return sw.button(b, typ == 25) if b else bool(sw.active)
        if typ == 22:
            if not sw.active:
                return False
            if Q.CGEventGetIntegerValueField(ev, Q.kCGScrollWheelEventIsContinuous):       # 觸控板：以點為單位
                dy = Q.CGEventGetIntegerValueField(ev, Q.kCGScrollWheelEventPointDeltaAxis1) * 1.2
                dx = -Q.CGEventGetIntegerValueField(ev, Q.kCGScrollWheelEventPointDeltaAxis2) * 1.2
            else:                                                                          # 一般滾輪：至少一格
                def notch(f):
                    v = Q.CGEventGetIntegerValueField(ev, f)
                    return (1 if v > 0 else -1) * max(120, abs(v) * 40) if v else 0
                dy, dx = notch(Q.kCGScrollWheelEventDeltaAxis1), -notch(Q.kCGScrollWheelEventDeltaAxis2)
            if dx or dy:
                sw.wheel(int(round(dx)), int(round(dy)))
            return True
        return bool(sw.active)                                   # 手勢

    def _keys(self, proxy, typ, ev, ref):
        try:
            if typ in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
                self._retap("keys")
                return ev
            if Q.CGEventGetIntegerValueField(ev, Q.kCGEventSourceUserData) == TAG:
                return ev
            vk = Q.CGEventGetIntegerValueField(ev, Q.kCGKeyboardEventKeycode)
            code = keys.BY_MAC.get(vk) or "mk:%d" % vk
            if typ == 12:                                        # 輔助鍵：從旗標看是按下還是放開
                if code == "CapsLock":
                    if self.sw.active or self.sw.keys_dev:
                        self.sw.key(code, True)
                        return None if self.sw.key(code, False) else ev
                    return ev
                if code not in keys.MAC_MODS:
                    return None if self.sw.active else ev        # fn／地球鍵
                return None if self.sw.key(code, bool(Q.CGEventGetFlags(ev) & keys.MAC_MODS[code][1])) else ev
            return None if self.sw.key(code, typ == 10) else ev
        except Exception as e:
            print("key tap:", e, flush=True)
            return ev

    # ------------------------------------------------------------ 拖檔案
    @staticmethod
    def _drag_pb():
        return NSPasteboard.pasteboardWithName_("Apple CFPasteboard drag")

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
            self.cursor.leave()
            self.secure = False
        else:
            self.cursor.back(m.get("at"))
        self.tipq = "回到這台電腦" if not dev else "現在操作：" + self.sw.devs[dev].get("name", "")

    def tip(self, text):
        if self.sw.opts.get("tip", True) and text:
            self.ov.show_tip(text, self.screens[0])

    # ------------------------------------------------------------ 定時檢查（每 0.1 秒）
    def tick(self):
        now = time.monotonic()
        self.ov.tick()
        self.sw.bar_tick()
        read_source()
        if self.tipq:
            self.tip(self.tipq)
            self.tipq = ""
        if self.left and not self.press_files and "mouse" in self.taps:
            pb = self._drag_pb()
            if pb.changeCount() != self.drag_n:                  # 這次按住左鍵之後才開始拖東西
                self.drag_n = pb.changeCount()
                self.press_files = FILE_URL in [str(t) for t in pb.types() or []]
        if self.drag_t and now - self.drag_t[0] > 0.3 and not self.ov.drop_dev:
            _, (direction, dev), x, y = self.drag_t
            self.ov.show_drop("📁\n放到這裡\n傳送到\n" + self.sw.devs[dev].get("name", ""), dev, direction, nearest(self.screens, x, y), x, y)
        elif self.ov.drop_dev and not self.press_files:
            self.drop_end = self.drop_end or now
            if now - self.drop_end > 0.8:
                self.ov.hide_drop()
                self.drop_end = None
        self.seen += 1
        if self.seen % 5:
            return
        if self.sw.active:
            if screen_locked() or now - self.beat > 6 or not self.ax:
                self.sw.go("", "secure" if now - self.beat <= 6 else "lost")
            elif bool(_CARBON.IsSecureEventInputEnabled()) != self.secure:
                self.secure = not self.secure
                if self.secure:
                    self.tip("這台 Mac 正在輸入密碼，鍵盤暫時不能共用")
        if self.seen % 20 == 0:
            ax = trusted()
            if ax != self.ax:
                self.ax = ax
                self._hooks()
                self.emit(dict(t="perm", ax=ax))
            s = list_screens()
            if s != self.screens:
                self.screens = self.sw.me = s
                self.inj.set_screens(s)
                self.emit(dict(t="screens", screens=s))
            for k in self.taps:
                if not Q.CGEventTapIsEnabled(self.taps[k][0]):
                    self._retap(k)

    def run(self):
        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(1)                              # 不出現在 Dock
        self.appd = KMInputApp.alloc().init()
        self.appd.daemon = self
        app.setDelegate_(self.appd)
        sys.setswitchinterval(0.0005)
        self.ov = Overlay(lambda dev, files: self.emit(dict(t="drop", dev=dev, files=files)))
        self.ticker = KMTicker.alloc().init()
        self.ticker.daemon = self
        t = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(0.1, self.ticker, "tick:", None, True)
        Q.CFRunLoopAddTimer(Q.CFRunLoopGetMain(), t, Q.kCFRunLoopCommonModes)
        signal.signal(signal.SIGTERM, lambda *a: self._quit())
        for f in (self._writer, self._reader):
            threading.Thread(target=f, daemon=True).start()
        self.emit(dict(t="hello", pid=os.getpid(), screens=self.screens, elevated=False, ax=self.ax))
        app.run()


def main(port, token):
    s = socket.create_connection(("127.0.0.1", int(port)), timeout=5)
    s.settimeout(None)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.sendall((token + "\n").encode())
    InputDaemon(s).run()
