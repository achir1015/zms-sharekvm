"""切換邏輯測試：python tools/test_switcher.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from km.switcher import Switcher  # noqa: E402

ME = [dict(x=0, y=0, w=1920, h=1080, scale=1.0, primary=True)]
R = dict(id="R", name="右", col=1, row=0, online=True, screens=[dict(x=0, y=0, w=2560, h=1440, scale=1.0, primary=True)])
RR = dict(id="RR", name="右右", col=2, row=0, online=True, screens=[dict(x=0, y=0, w=1000, h=1000, scale=1.0)])
L2 = dict(id="L", name="左", col=-1, row=0, online=True, screens=[dict(x=-1280, y=0, w=1280, h=720, scale=2.0), dict(x=0, y=0, w=1920, h=1080, scale=2.0)])
clock = [0.0]


def mk(devs, **opts):
    out = []
    s = Switcher(out.append, now=lambda: clock[0])
    s.configure(True, ME, [dict(d) for d in devs], dict(dict(corner=8, edge_delay=0, hotkeys=True), **opts))
    return s, out


def ins(out, dev=None):
    return [e for m in out if m["t"] == "in" and (dev is None or m["dev"] == dev) for e in m["e"]]


def t_edge():
    s, o = mk([R])
    s.local_move(1900, 540)
    assert s.local_move(1925, 540) and s.active == "R" and int(s.x) == 3 and abs(s.y - 720) < 2
    s.remote_move(100, 0); assert ins(o)[-1] == ["m", 103, 719] or ins(o)[-1][1] == 103
    s.remote_move(-200, 0); assert s.active == "" and o[-1]["at"][0] == 1916 and abs(o[-1]["at"][1] - 540) < 3
    s.local_move(5, 500); assert not s.local_move(-5, 500), "左邊沒有裝置"


def t_chain():
    s, o = mk([R, RR])
    s.go("R"); s.remote_move(5000, 0); assert s.active == "RR"
    s.remote_move(5000, 0); assert s.active == "RR" and s.x == 999
    s.remote_move(-5000, 0); assert s.active == "R"
    # 中間那台離線就跳過
    s, o = mk([dict(R, online=False), RR]); s.local_move(1919, 500); s.local_move(1930, 500); assert s.active == "RR"


def t_corner_lock_button():
    s, o = mk([R]); s.local_move(1919, 3); assert not s.local_move(1930, 3)
    s.locked = True; s.local_move(1919, 500); assert not s.local_move(1930, 500); s.locked = False
    assert s.button("0", True) is False; assert not s.local_move(1930, 500), "拖曳中不切換"
    s.button("0", False); assert s.local_move(1930, 500)


def t_delay_and_key():
    s, o = mk([R], edge_delay=300); s.local_move(1919, 500); assert not s.local_move(1930, 500)
    clock[0] += .2; assert not s.local_move(1930, 500); clock[0] += .15; assert s.local_move(1930, 500)
    s, o = mk([R], edge_key="ctrl"); s.local_move(1919, 500); assert not s.local_move(1930, 500)
    s.key("ControlLeft", True); assert s.local_move(1930, 500)


def t_key_owner():
    s, o = mk([R])
    assert not s.key("ControlLeft", True) and not s.key("AltLeft", True)
    assert s.key("Digit2", True) and s.active == "R"
    assert not s.key("ControlLeft", True), "切換後按住重複送出仍屬於這台"
    assert not s.key("ControlLeft", False) and not s.key("AltLeft", False), "放開要還給這台"
    assert s.key("Digit2", False)
    assert not [e for e in ins(o) if e[0] == "k"], "快速鍵不能漏到對方"
    assert s.key("KeyA", True); s.go("", "x"); assert s.key("KeyA", False), "在對方按下的，放開也要給對方"
    assert [e for e in ins(o, "R") if e[0] == "k"] == [["k", "KeyA", 1], ["k", "KeyA", 0]]
    assert not s.key("KeyB", True)


def t_offline():
    s, o = mk([R]); s.go("R"); s.key("KeyA", True)
    s.configure(devs=[dict(R, online=False)]); assert s.active == "" and s.key("KeyA", False)
    assert not s.key("KeyA", True) and not s.go("R")


def t_multi_mon_scale():
    s, o = mk([L2]); s.local_move(2, 540); s.local_move(-9, 540); assert s.active == "L" and s.x == 1916
    s.remote_move(-10, 0); assert s.x == 1896, "對方縮放 200% → 位移加倍"
    s.remote_move(-1100, -300); assert s.x < 0 and s.active == "L", "跨到對方第二個螢幕"
    s.remote_move(4000, 0); assert s.active == "L" and s.x == 1919, "在角落不切換"
    s.remote_move(0, 200); s.remote_move(5, 0); assert s.active == "", "離開角落後往右推就回來"


def t_viewer_keys():
    s, o = mk([R]); s.keys_dev = "R"; assert s.key("KeyC", True) and s.key("KeyC", False) and s.active == ""
    assert not s.button("0", True)
    s.enabled = False; assert s.wants_keys() and not s.wants_mouse()


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("t_"):
            f(); n += 1; print("ok", k)
    print("全部通過", n)
