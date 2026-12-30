"""macOS：視窗縮小、⌘H 隱藏、或切到別的桌面空間時，系統會把網頁降到很慢（看畫面剩每秒 1～8 張、切換變鈍）。

做法：這些時候把網頁暫時移到一個全透明、不擋滑鼠的常駐視窗，系統就認為它還在顯示；視窗回來時再移回去。
"""
from AppKit import NSApplication, NSColor, NSView, NSWindow, NSWorkspace
from Foundation import NSNotificationCenter, NSObject


class KMPark(NSObject):
    def setup_view_(self, win, webview):
        self.win, self.wv, self.host = win, webview, None
        nc = NSNotificationCenter.defaultCenter()
        for n in ("NSWindowDidMiniaturizeNotification", "NSWindowDidDeminiaturizeNotification"):
            nc.addObserver_selector_name_object_(self, "sync:", n, win)
        for n in ("NSApplicationDidHideNotification", "NSApplicationDidUnhideNotification"):
            nc.addObserver_selector_name_object_(self, "sync:", n, None)
        NSWorkspace.sharedWorkspace().notificationCenter().addObserver_selector_name_object_(
            self, "sync:", "NSWorkspaceActiveSpaceDidChangeNotification", None)
        self.sync_(None)

    def sync_(self, _):
        try:
            w = self.win
            away = w.isMiniaturized() or NSApplication.sharedApplication().isHidden() or not w.isOnActiveSpace()
            if away and self.wv.window() is not self.host:
                self.park()
            elif not away and self.host is not None and self.wv.window() is self.host:
                self.wv.removeFromSuperview()
                w.setContentView_(self.wv)
                w.makeFirstResponder_(self.wv)
                self.host.orderOut_(None)
        except Exception as e:
            print("park:", repr(e), flush=True)

    def park(self):
        f = self.win.frame()
        if self.host is None:
            h = self.host = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(f, 0, 2, False)
            h.setReleasedWhenClosed_(False)
            h.setAlphaValue_(0.0)
            h.setIgnoresMouseEvents_(True)
            h.setCanHide_(False)
            h.setExcludedFromWindowsMenu_(True)
            h.setCollectionBehavior_(1 | 16 | 64 | 256)             # 每個桌面空間都在、不參與切換視窗、可和全螢幕程式並存
            h.setLevel_(-1)
        self.host.setFrame_display_(f, False)
        blank = NSView.alloc().initWithFrame_(self.wv.frame())
        self.win.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(0.957, 0.973, 0.992, 1))
        self.win.setContentView_(blank)
        self.host.setContentView_(self.wv)
        self.host.orderFrontRegardless()


_park = None


def attach(win, webview):
    """重複呼叫沒關係：第一次建立，之後只重新檢查（網頁載入完成時，pywebview 會把網頁放回原視窗）。"""
    global _park
    if _park is None:
        _park = KMPark.alloc().init()
        _park.setup_view_(win, webview)
    else:
        _park.sync_(None)
