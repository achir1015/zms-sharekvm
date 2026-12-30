"""切換邏輯（純計算，不碰作業系統，方便測試）：滑鼠移出螢幕邊緣 → 換到旁邊那台；按鍵與滑鼠按鈕歸屬；快速鍵。

座標：每台裝置有自己的「螢幕清單」（實際像素，可多螢幕）。裝置排在格子上（col, row），這台永遠在 (0, 0)。
送出的滑鼠位置是「對方螢幕的絕對座標」，掉一個封包也不會累積誤差。

歸屬規則：一個按鍵「按下」時在誰那裡，「放開」就一定送給誰。
這樣按著 Ctrl＋Alt 用快速鍵切換時，不會有一台電腦以為 Ctrl 一直被按著。
"""
import time

MODS = {"ControlLeft": "ctrl", "ControlRight": "ctrl", "AltLeft": "alt", "AltRight": "alt", "ShiftLeft": "shift",
        "ShiftRight": "shift", "MetaLeft": "meta", "MetaRight": "meta"}
DIRS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}


def inside(screens, x, y):
    for s in screens:
        if s["x"] <= x < s["x"] + s["w"] and s["y"] <= y < s["y"] + s["h"]:
            return s
    return None


def bbox(screens):
    x0 = min(s["x"] for s in screens)
    y0 = min(s["y"] for s in screens)
    return x0, y0, max(s["x"] + s["w"] for s in screens), max(s["y"] + s["h"] for s in screens)


def clamp_to(s, x, y):
    return min(max(x, s["x"]), s["x"] + s["w"] - 1), min(max(y, s["y"]), s["y"] + s["h"] - 1)


def nearest(screens, x, y):
    def dist(s):
        cx, cy = clamp_to(s, x, y)
        return (cx - x) ** 2 + (cy - y) ** 2
    return min(screens, key=dist)


class Switcher:
    def __init__(self, emit, now=time.monotonic):
        self.emit = emit                # emit(dict)：active／in／hotkey
        self.now = now
        self.enabled = False
        self.me = [dict(x=0, y=0, w=1920, h=1080, scale=1.0)]
        self.devs = {}                  # id → {id, name, col, row, online, screens, speed}
        self.opts = {}
        self.active = ""                # 空白＝這台
        self.x = self.y = 0.0           # 在 active 那台上的位置
        self.last = (0, 0)              # 這台上最後一個螢幕內的位置
        self.home_at = None             # 回到這台時要把游標放哪
        self.owner = {}                 # 按鍵／按鈕 → '' 這台、'!' 快速鍵吃掉、裝置代號
        self.edge_t = None
        self.edge_dir = ""
        self.keys_dev = ""              # 「看畫面」視窗取得鍵盤時，只有鍵盤送到這台
        self.locked = False
        self.esc = False                # Mac 筆電沒有 Home 鍵：多一組 Esc 當緊急返回

    # ------------------------------------------------------------ 設定
    def configure(self, enabled=None, me=None, devs=None, opts=None):
        if enabled is not None:
            self.enabled = bool(enabled)
        if me:
            self.me = me
        if devs is not None:
            self.devs = {d["id"]: d for d in devs if d.get("screens")}
        if opts is not None:
            self.opts = opts
        if self.active and not self._usable(self.active):
            gone = self.active
            self._forget(gone)
            self.go("", "offline")
        if self.keys_dev and self.keys_dev not in self.devs:
            self.keys_dev = ""

    def _usable(self, dev):
        d = self.devs.get(dev)
        return bool(self.enabled and d and d.get("online"))

    def _forget(self, dev):
        """對方離線：原本按著的鍵不再送過去，放開時也不要漏到這台。"""
        for k, v in list(self.owner.items()):
            if v == dev:
                self.owner[k] = "!"

    def wants_mouse(self):
        return self.enabled and any(d.get("online") for d in self.devs.values())

    def wants_keys(self):
        return self.wants_mouse() or bool(self.keys_dev)

    # ------------------------------------------------------------ 排列
    def neighbor(self, dev, direction):
        """往某方向最近、在線上的裝置代號；'' ＝這台；None＝沒有。"""
        dc, dr = DIRS[direction]
        cells = {"": (0, 0)}
        cells.update({d["id"]: (int(d.get("col", 0)), int(d.get("row", 0))) for d in self.devs.values() if d.get("online")})
        if dev not in cells:
            return None
        c0, r0 = cells[dev]
        best, bd = None, None
        for k, (c, r) in cells.items():
            if k == dev:
                continue
            n = (c - c0) * dc + (r - r0) * dr
            side = (r - r0) if dc else (c - c0)
            if n > 0 and side == 0 and (bd is None or n < bd):
                best, bd = k, n
        return best

    def _screens(self, dev):
        return self.me if dev == "" else self.devs[dev]["screens"]

    def _overflow(self, s, x, y):
        """超出螢幕 s 的方向，超出最多的排前面。"""
        o = [("left", s["x"] - x), ("right", x - (s["x"] + s["w"] - 1)), ("up", s["y"] - y), ("down", y - (s["y"] + s["h"] - 1))]
        return [d for d, v in sorted(o, key=lambda t: -t[1]) if v > 0]

    def _entry(self, src, dst, direction, x, y):
        """從 src 的 (x, y) 往 direction 走出去，落在 dst 的哪裡：沿邊的位置按比例對應。"""
        a, b = bbox(self._screens(src)), bbox(self._screens(dst))
        fx = min(max((x - a[0]) / max(1, a[2] - a[0]), 0), 1)
        fy = min(max((y - a[1]) / max(1, a[3] - a[1]), 0), 1)
        nx, ny = b[0] + fx * (b[2] - b[0] - 1), b[1] + fy * (b[3] - b[1] - 1)
        pad = 3
        if direction == "left":
            nx = b[2] - 1 - pad
        elif direction == "right":
            nx = b[0] + pad
        elif direction == "up":
            ny = b[3] - 1 - pad
        else:
            ny = b[1] + pad
        return clamp_to(nearest(self._screens(dst), nx, ny), nx, ny)

    def _corner(self, s, direction, x, y):
        """靠近角落不切換（避免按開始鈕、關閉鈕時不小心跑到別台）。"""
        c = int(self.opts.get("corner", 8))
        if direction in ("left", "right"):
            return y < s["y"] + c or y > s["y"] + s["h"] - 1 - c
        return x < s["x"] + c or x > s["x"] + s["w"] - 1 - c

    def _mods(self):
        return {MODS[k] for k in self.owner if k in MODS}

    def _edge_ok(self, direction):
        """邊緣停留時間、需要按住的輔助鍵。"""
        if not self.opts.get("edge", True):
            return False
        need = self.opts.get("edge_key") or ""
        if need and need not in self._mods():
            self.edge_t = None
            return False
        t = self.now()
        if self.edge_t is None or self.edge_dir != direction:
            self.edge_t, self.edge_dir = t, direction
        return (t - self.edge_t) * 1000 >= float(self.opts.get("edge_delay", 0))

    def buttons_down(self):
        return any(k.startswith("btn") for k in self.owner)

    # ------------------------------------------------------------ 切換
    def go(self, dev, reason="", at=None):
        """切到 dev（''＝回這台）。at：落點；不給就放在對方主螢幕中間／這台原本的位置。"""
        if dev == self.active:
            return False
        if dev and not self._usable(dev):
            return False
        old = self.active
        if not old:
            self.home_at = self.last
        self.edge_t = None
        self.active = dev
        if old:
            self.emit(dict(t="in", dev=old, e=[["leave"]]))
        if dev:
            if not at:
                s = next((s for s in self.devs[dev]["screens"] if s.get("primary")), self.devs[dev]["screens"][0])
                at = (s["x"] + s["w"] / 2, s["y"] + s["h"] / 2)
            self.x, self.y = at
            self.emit(dict(t="in", dev=dev, e=[["enter", int(self.x), int(self.y)]]))
        else:
            if at:
                self.home_at = (int(at[0]), int(at[1]))
            self.last = self.home_at or self.last
        self.emit(dict(t="active", dev=dev, reason=reason, at=list(self.home_at) if not dev and self.home_at else None))
        return True

    # ------------------------------------------------------------ 滑鼠
    def local_move(self, x, y):
        """滑鼠在這台：座標可能超出螢幕（代表使用者還在往外推）。回傳 True＝切走了。"""
        s = inside(self.me, x, y)
        if s:
            self.last = (x, y)
            self.edge_t = None
            return False
        if not self.wants_mouse() or self.locked or self.buttons_down():
            return False
        s = nearest(self.me, x, y)
        self.last = clamp_to(s, x, y)
        for d in self._overflow(s, x, y):
            n = self.neighbor("", d)
            if n and not self._corner(s, d, x, y) and self._edge_ok(d):
                at = self._entry("", n, d, x, y)
                return self.go(n, "edge", at)
        return False

    def edge_at(self, x, y, px=2):
        """拖著檔案靠在邊緣：回傳 (方向, 裝置代號) 或 None。"""
        s = nearest(self.me, x, y)
        for d, hit in (("left", x <= s["x"] + px), ("right", x >= s["x"] + s["w"] - 1 - px),
                       ("up", y <= s["y"] + px), ("down", y >= s["y"] + s["h"] - 1 - px)):
            if hit and self.wants_mouse():
                n = self.neighbor("", d)
                if n:
                    return d, n
        return None

    def remote_move(self, dx, dy):
        """滑鼠在別台：依位移更新位置，超出邊緣就換到下一台或回來。"""
        dev = self.devs.get(self.active)
        if not dev:
            return
        k = float(dev.get("speed") or 1.0) * float((dev["screens"][0].get("scale") or 1.0)) / float(self.me[0].get("scale") or 1.0)
        scr = dev["screens"]
        nx, ny = self.x + dx * k, self.y + dy * k
        cur = nearest(scr, nx, ny)              # 斜著跨到隔壁螢幕也算在隔壁螢幕裡
        if not inside(scr, nx, ny):
            if not self.buttons_down() and not self.locked:
                pushing = False
                for d in self._overflow(cur, nx, ny):
                    n = self.neighbor(self.active, d)
                    if n is None or self._corner(cur, d, nx, ny):
                        continue
                    pushing = True
                    if self._edge_ok(d):
                        self.go(n, "edge", self._entry(self.active, n, d, nx, ny))
                        return
                if not pushing:
                    self.edge_t = None
            nx, ny = clamp_to(cur, nx, ny)
        else:
            self.edge_t = None
        self.x, self.y = nx, ny
        self.emit(dict(t="in", dev=self.active, e=[["m", int(nx), int(ny)]]))

    def button(self, name, down):
        """回傳 True＝這個事件不要給這台。"""
        return self._route("btn" + name, down, self.active, lambda: ["b", name, 1 if down else 0])

    def wheel(self, dx, dy):
        if not self.active:
            return False
        self.emit(dict(t="in", dev=self.active, e=[["w", dx, dy]]))
        return True

    # ------------------------------------------------------------ 鍵盤
    def key(self, code, down):
        if down and code not in self.owner and self._hotkey(code):
            self.owner[code] = "!"
            return True
        return self._route(code, down, self.active or self.keys_dev, lambda: ["k", code, 1 if down else 0])

    def _route(self, code, down, target, ev):
        if down:
            who = self.owner.setdefault(code, target)       # 重複送出的「按住」維持原本的歸屬
        else:
            who = self.owner.pop(code, "")                  # 不知道是誰按下的 → 給這台，避免卡鍵
        if who == "":
            return False
        if who != "!":
            self.emit(dict(t="in", dev=who, e=[ev()]))
        return True

    def _hotkey(self, code):
        """Ctrl＋Alt＋數字：1 回這台、2～9 依排列順序切換；Ctrl＋Alt＋L 鎖定；Ctrl＋Alt＋Home 一律回這台。"""
        if not self.opts.get("hotkeys", True) or self._mods() != {"ctrl", "alt"}:
            return False
        if code == "Home" or (self.esc and code == "Escape"):
            if not self.active:
                return False
            self.go("", "hotkey")
            return True
        if not self.wants_mouse():
            return False
        if code == "KeyL":
            self.locked = not self.locked
            self.emit(dict(t="hotkey", name="lock", on=self.locked))
            return True
        if code.startswith("Digit"):
            n = int(code[5:])
            if n == 1:
                self.go("", "hotkey")
                return True
            o = self.order()
            if 2 <= n <= len(o) + 1:
                d = o[n - 2]
                if not self.go(d, "hotkey") and d != self.active:
                    self.emit(dict(t="hotkey", name="offline", dev=d))
                return True
        return False

    def order(self):
        """快速鍵編號：由左到右、由上到下（離線的也佔號碼，號碼才不會跳來跳去）。"""
        return [d["id"] for d in sorted(self.devs.values(), key=lambda d: (int(d.get("row", 0)), int(d.get("col", 0)), d["id"]))]
