"""切換邏輯測試：python tools/test_switcher.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from km.switcher import Switcher, clean_bar  # noqa: E402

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


def bars(out, dev=""):
    return [e[1] for e in ins(out, dev) if e[0] == "bar"] if dev else [m["bar"] for m in out if m["t"] == "bar"]


def t_bar_local():
    r = dict(R, bar=True)
    s, o = mk([r, L2], bar="top", me="筆電")
    s.local_move(960, 0); s.bar_tick(); assert not s.bar, "剛碰到還不出現"
    clock[0] += .4; s.bar_tick(); b = bars(o)[-1]; assert b and not b["rows"] and b["y"] == 0 and "筆電" in b["title"]
    s.local_move(960, 10); assert s.button("0", True) and s.button("0", False); b = bars(o)[-1]
    assert [i["text"][0] for i in b["rows"][:3]] == ["1", "2", "3"] and b["rows"][0]["cur"] and "左" in b["rows"][1]["text"]
    s.local_move(960, 34 + 40 * 2 + 5); assert bars(o)[-1]["hover"] == 2
    assert s.button("0", True) and s.active == "R" and not s.bar and bars(o)[-1] is None; assert s.button("0", False)
    assert not [e for e in ins(o, "R") if e[0] == "b"], "選單上的點擊不能漏到對方"
    # 在旁邊、或一下就離開，都不出現
    s, o = mk([r], bar="top"); s.local_move(300, 0); clock[0] += 1; s.bar_tick(); assert not s.bar
    s.local_move(960, 0); s.local_move(960, 50); clock[0] += 1; s.bar_tick(); assert not s.bar
    s, o = mk([r], bar="off"); s.local_move(960, 0); clock[0] += 1; s.bar_tick(); assert not s.bar


def t_bar_remote():
    r = dict(R, bar=True); s, o = mk([r, dict(RR, online=False)], bar="top")
    s.local_move(700, 700); s.go("R"); s.remote_move(0, -5000); assert s.y == 0; clock[0] += .4; s.bar_tick()
    assert s.bar and bars(o, "R")[-1]["y"] == 0 and not bars(o)
    s.button("0", True); s.button("0", False); s.remote_move(0, 34 + 40 * 2 + 5); assert not bars(o, "R")[-1]["rows"][2]["on"]
    s.button("0", True); s.button("0", False); assert s.active == "R" and s.bar, "離線的不能選"
    s.remote_move(0, -80); s.button("0", True); s.button("0", False)
    assert s.active == "" and o[-1]["at"] == [700, 700], "回到原本的位置"
    k = [e[0] for e in ins(o, "R")]; assert k[-2:] == ["bar", "leave"] and "b" not in k
    # 離開後自動收起；點外面會收起，而且那一下照常送出
    s.go("R"); s.bar_toggle(); s.remote_move(900, 600); clock[0] += 2; s.bar_tick(); s.remote_move(1, 0); assert s.bar_out; clock[0] += 2; s.bar_tick(); assert not s.bar
    s.bar_toggle(); s.button("0", True); assert not s.bar and ins(o, "R")[-1] == ["b", "0", 1]; s.button("0", False)
    # 舊版的對方看不到切換列 → 不能出現（否則點擊會無聲消失）
    s, o = mk([R], bar="top"); s.go("R"); s.remote_move(0, -5000); clock[0] += 1; s.bar_tick(); s.bar_toggle(); assert not s.bar


def t_bar_side_scale():
    up = dict(R, id="U", col=0, row=-1, bar=True); s, o = mk([up], bar="top")
    s.bar_toggle(); assert bars(o)[-1]["y"] + bars(o)[-1]["h"] == 1080, "上面有裝置 → 改到下緣"
    s, o = mk([dict(L2, bar=True)], bar="top"); s.go("L"); s.bar_toggle(); b = bars(o, "L")[-1]; assert b["k"] == 2 and b["w"] == 600
    s.configure(devs=[dict(L2, online=False)]); assert not s.bar and s.active == ""


def t_bar_keys():
    r = dict(R, bar=True); s, o = mk([r], bar="top"); s.go("R")
    for k in ("ControlLeft", "AltLeft", "Digit0"):
        s.key(k, True)
    assert s.bar and s.bar["open"]; s.key("Digit0", False); s.key("Digit0", True); assert not s.bar
    s, o = mk([r], bar="top"); s.keys_dev = "R"
    for k in ("ControlLeft", "AltLeft", "Digit1"):
        s.key(k, True)
    assert o[-1] == dict(t="hotkey", name="view_exit"), "看畫面時也要回得來"
    s.key("Digit1", False); s.key("Digit0", True); assert o[-1]["name"] == "view_menu"


def t_clean_bar():
    g = dict(x=0, y=0, w=300, h=40, k=1, title="a" * 999, rows=[dict(text="b")] * 99)
    c = clean_bar(g); assert len(c["title"]) == 60 and len(c["rows"]) == 14
    for bad in (None, 5, {}, dict(g, w=99999), dict(g, x="z"), dict(g, rows=[3]), dict(g, k=float("nan"), x=float("inf"))):
        assert clean_bar(bad) is None


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("t_"):
            f(); n += 1; print("ok", k)
    print("全部通過", n)
