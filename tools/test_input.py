"""實機測試輸入小程序（會接管滑鼠約 3 秒，測完還原）：python tools/test_input.py"""
import ctypes
import os
import sys
import time
from ctypes import wintypes as W
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from km import inputd  # noqa: E402  （載入時會設定函式型別）
from km.inputbridge import InputBridge  # noqa: E402

u = ctypes.windll.user32
inputd.dpi_aware()
ev = []
b = InputBridge(ev.append)
b.start()


def wait(f, t=8):
    end = time.time() + t
    while time.time() < end:
        if f():
            return True
        time.sleep(0.02)
    return False


def pos():
    p = W.POINT()
    u.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def mv(dx, dy):
    u.mouse_event(1, dx & 0xFFFFFFFF, dy & 0xFFFFFFFF, 0, 0)
    time.sleep(0.03)


def key(vk, up=False):
    u.keybd_event(vk, u.MapVirtualKeyW(vk, 0), (2 if up else 0) | (1 if vk == 0x24 else 0), 0)      # Home 是延伸鍵
    time.sleep(0.02)


ok = lambda name, c: print(("通過 " if c else "失敗 ") + name, flush=True) or c  # noqa: E731
res = []
start = pos()
try:
    res.append(ok("小程序啟動並回報螢幕", wait(lambda: b.screens)))
    s = b.screens[0]
    w, h = s["w"], s["h"]
    # 注入：座標來回一致
    bad = []
    for x, y in ((0, 0), (1, 1), (w // 2, h // 2), (w - 1, h - 1), (777, 333), (w - 2, 5)):
        b.send(dict(t="inject", src="T", e=[["m", x, y]]))
        time.sleep(0.05)
        if pos() != (x, y):
            bad.append(((x, y), pos()))
    res.append(ok("注入座標精準 %s" % bad, not bad))
    dev = dict(id="R", name="測試機", col=1, row=0, online=True, screens=[dict(x=0, y=0, w=1280, h=800, scale=1, primary=True)])
    b.send(dict(t="layout", enabled=True, devs=[dev], opts=dict(edge_delay=0, corner=8, hotkeys=True, tip=True, drop=True)))
    time.sleep(0.3)
    u.SetCursorPos(w - 4, h // 2)
    for _ in range(3):
        mv(20, 0)
    res.append(ok("推出右邊 → 切到測試機", wait(lambda: any(e["t"] == "active" and e["dev"] == "R" for e in ev), 2)))
    p0 = pos()
    mv(40, 10); mv(40, 10)
    res.append(ok("接管時本機游標不動 %s" % (p0,), pos() == p0))
    key(0x41); key(0x41, True)
    u.mouse_event(0x0800, 0, 0, 120, 0); time.sleep(0.05)
    es = [x for e in ev if e["t"] == "in" for x in e["e"]]
    res.append(ok("鍵盤、滾輪送到測試機", ["k", "KeyA", 1] in es and ["k", "KeyA", 0] in es and ["w", 0, 120] in es and any(x[0] == "m" for x in es)))
    # 快速鍵回來
    for v in (0x11, 0x12, 0x24):
        key(v)
    for v in (0x24, 0x12, 0x11):
        key(v, True)
    res.append(ok("Ctrl＋Alt＋Home 回到這台", wait(lambda: [e for e in ev if e["t"] == "active"][-1]["dev"] == "", 2)))
    time.sleep(0.1)
    down = [v for v in (0x11, 0x12, 0x24, 0x41) if u.GetAsyncKeyState(v) & 0x8000]
    res.append(ok("沒有按鍵卡住 %s" % down, not down))
    # 對方離線 → 自動回來；主程式中斷 → 自動放開
    b.send(dict(t="switch", dev="R")); time.sleep(0.2)
    b.send(dict(t="layout", enabled=True, devs=[dict(dev, online=False)], opts={})); time.sleep(0.2)
    res.append(ok("對方離線自動回來", [e for e in ev if e["t"] == "active"][-1]["reason"] == "offline"))
    b.send(dict(t="layout", enabled=True, devs=[dev], opts={})); b.send(dict(t="switch", dev="R")); time.sleep(0.2)
    b.stop(); time.sleep(0.4)
    p1 = pos(); mv(-30, -30)
    res.append(ok("主程式中斷 → 滑鼠立刻還給使用者", pos() != p1))
finally:
    b.stop()
    u.SetCursorPos(*start)
print("全部通過" if all(res) else "有失敗")
