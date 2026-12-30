"""實機測試輸入小程序（macOS，會接管滑鼠約 4 秒，測完還原）：.venv/bin/python tools/test_input_mac.py

執行的終端機要有「輔助使用」權限。模擬的使用者輸入不帶記號，所以會被當成真的滑鼠鍵盤。
"""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Quartz as Q  # noqa: E402
from km.inputbridge import InputBridge  # noqa: E402
from km.keys import MAC, MAC_MODS  # noqa: E402

ev, res, flags = [], [], 0
b = InputBridge(ev.append)


def wait(f, t=8):
    end = time.time() + t
    while time.time() < end:
        if f():
            return True
        time.sleep(0.02)
    return False


def pos():
    p = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return int(p.x), int(p.y)


def mv(dx, dy):
    """像真的滑鼠：位置加位移，並附上位移量。"""
    x, y = pos()
    x, y = min(max(x + dx, 0), w - 1), min(max(y + dy, 0), h - 1)
    e = Q.CGEventCreateMouseEvent(None, Q.kCGEventMouseMoved, (x, y), 0)
    Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventDeltaX, dx)
    Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventDeltaY, dy)
    Q.CGEventPost(Q.kCGHIDEventTap, e)
    time.sleep(0.03)


def key(code, down=True):
    global flags
    e = Q.CGEventCreateKeyboardEvent(None, MAC[code], down)
    if code in MAC_MODS:
        f = MAC_MODS[code][0] | MAC_MODS[code][1]
        flags = flags | f if down else flags & ~f
    Q.CGEventSetFlags(e, flags)
    Q.CGEventPost(Q.kCGHIDEventTap, e)
    time.sleep(0.03)


def ok(name, c):
    print(("通過 " if c else "失敗 ") + name, flush=True)
    res.append(bool(c))


def last():
    return ([e for e in ev if e["t"] == "active"] or [dict(dev=None, reason="")])[-1]


start = pos()
b.start()
try:
    ok("小程序啟動並回報螢幕 %s" % b.screens, wait(lambda: b.screens))
    if not b.ax:
        raise SystemExit("沒有輔助使用權限")
    w, h = b.screens[0]["w"], b.screens[0]["h"]
    bad = []
    for x, y in ((1, 1), (w // 2, h // 2), (w - 1, h - 1), (777, 333), (w - 2, 5)):
        b.send(dict(t="inject", src="T", e=[["m", x, y]]))
        time.sleep(0.06)
        if pos() != (x, y):
            bad.append(((x, y), pos()))
    ok("注入座標精準 %s" % bad, not bad)
    dev = dict(id="R", name="測試機", col=1, row=0, online=True, screens=[dict(x=0, y=0, w=1280, h=800, scale=1, primary=True)])
    b.send(dict(t="layout", enabled=True, devs=[dev], opts=dict(edge_delay=0, corner=8, hotkeys=True, tip=True, drop=True)))
    time.sleep(0.4)
    Q.CGWarpMouseCursorPosition((w - 4, h // 2))
    time.sleep(0.3)
    for _ in range(3):
        mv(20, 0)
    ok("推出右邊 → 切到測試機", wait(lambda: last()["dev"] == "R", 2))
    Q.CGWarpMouseCursorPosition((w // 2, h // 2))
    time.sleep(0.1)
    p0 = pos()
    mv(40, 10)
    mv(40, 10)
    key("KeyA")
    key("KeyA", False)
    key("MetaLeft")
    key("MetaLeft", False)
    Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitPixel, 1, 100))
    time.sleep(0.1)
    es = [x for e in ev if e["t"] == "in" for x in e["e"]]
    ok("鍵盤、輔助鍵、滾輪送到測試機 %s" % [x for x in es if x[0] in "kw"],
       all(k in es for k in (["k", "KeyA", 1], ["k", "KeyA", 0], ["k", "MetaLeft", 1], ["k", "MetaLeft", 0])) and any(x[0] == "w" and x[2] > 0 for x in es))
    for c in ("ControlLeft", "AltLeft", "Escape"):
        key(c)
    for c in ("Escape", "AltLeft", "ControlLeft"):
        key(c, False)
    ok("⌃⌥Esc 回到這台", wait(lambda: last()["dev"] == "", 2))
    time.sleep(0.2)
    ok("游標回到離開的地方 %s" % (pos(),), pos()[0] > w - 6)
    p1 = pos()
    mv(-30, -20)
    ok("回來後游標可以動", pos() != p1)
    st = Q.CGEventSourceFlagsState(Q.kCGEventSourceStateHIDSystemState) & 0x1E0000
    ok("沒有按鍵卡住 %x" % st, not st)
    b.send(dict(t="switch", dev="R"))
    time.sleep(0.3)
    b.send(dict(t="layout", enabled=True, devs=[dict(dev, online=False)], opts={}))
    time.sleep(0.3)
    ok("對方離線自動回來", last()["reason"] == "offline")
    b.send(dict(t="layout", enabled=True, devs=[dev], opts={}))
    b.send(dict(t="switch", dev="R"))
    time.sleep(0.3)
    b.proc.kill()                                         # 最壞情況：小程序被強制結束
    b.stopped = True
    time.sleep(0.6)
    p1 = pos()
    mv(-30, -30)
    ok("小程序被強制結束 → 滑鼠立刻還給使用者", pos() != p1 and Q.CGCursorIsVisible())
finally:
    b.stop()
    Q.CGAssociateMouseAndMouseCursorPosition(True)
    Q.CGWarpMouseCursorPosition(start)
print("全部通過" if all(res) else "有失敗")
