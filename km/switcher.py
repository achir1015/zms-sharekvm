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


BAR = dict(pill=(200, 34), row=(300, 40), pad=8)       # 切換列的大小（縮放 100% 時的點數）


def clean_bar(b):
    """別台送來的切換列內容：只留看得懂的、大小合理的，才拿去畫。"""
    if not isinstance(b, dict):
        return None
    try:
        r = dict(x=int(b["x"]), y=int(b["y"]), w=int(b["w"]), h=int(b["h"]), k=min(max(float(b["k"]), 0.5), 5.0), hover=int(b.get("hover", -1)),
                 title=str(b.get("title") or "")[:60],
                 rows=[dict(text=str(i.get("text") or "")[:60], on=bool(i.get("on")), cur=bool(i.get("cur"))) for i in (b.get("rows") or [])[:14]])
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None
    ok = 0 < r["w"] <= 3000 and 0 < r["h"] <= 4000 and abs(r["x"]) < 100000 and abs(r["y"]) < 100000
    return r if ok else None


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
        self.bar = None                 # 切換列：{dev, screen, bottom, open, hover}；畫在游標所在的那台
        self.bar_t = None               # 游標停在上緣中間的開始時間
        self.bar_out = None             # 游標離開切換列的開始時間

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
        if self.bar and self._bar_pos(self.bar["dev"]) is None:
            self.bar_hide()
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
        self.bar_hide()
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
            self._bar_move("", x, y)
            return False
        self._bar_move("", *clamp_to(nearest(self.me, x, y), x, y))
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
        self._bar_move(self.active, nx, ny)

    def button(self, name, down):
        """回傳 True＝這個事件不要給這台。"""
        if down and self.bar and self._bar_click(name):
            self.owner["btn" + name] = "!"                  # 放開時也不要漏給任何一台
            return True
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
        if self.keys_dev and not self.active and code in ("Home", "Digit1", "Digit0", "Escape" if self.esc else "Home"):
            self.emit(dict(t="hotkey", name="view_menu" if code == "Digit0" else "view_exit"))      # 正在「看畫面」：回來＝離開畫面
            return True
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
            if n == 0:
                self.bar_toggle()
                return True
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

    # ------------------------------------------------------------ 切換列（下拉選另一台）
    def _bar_pos(self, dev):
        """切換列放上緣還是下緣；那一側排了別的裝置就換另一側。None＝不能用。"""
        p = self.opts.get("bar", "top")
        if p not in ("top", "bottom") or not self.wants_mouse() or (dev and not (self._usable(dev) and self.devs[dev].get("bar"))):
            return None
        up, down = self.neighbor(dev, "up") is not None, self.neighbor(dev, "down") is not None
        if up != down:
            return "bottom" if up else "top"
        return p

    def _bar_show(self, dev, s, bottom, opened):
        self.bar = dict(dev=dev, screen=s, bottom=bottom, open=opened, hover=-1)
        self.bar_t = self.bar_out = None
        self._bar_draw()

    def bar_hide(self):
        self.bar_t = None
        if self.bar:
            dev, self.bar = self.bar["dev"], None
            self._bar_send(dev, None)

    def bar_toggle(self):
        """快速鍵 Ctrl＋Alt＋0：直接打開選單，再按一次關掉。"""
        dev = self.active
        if self.bar and self.bar["open"]:
            self.bar_hide()
            return
        pos = self._bar_pos(dev)
        if pos:
            x, y = (self.x, self.y) if dev else self.last
            self._bar_show(dev, nearest(self._screens(dev), x, y), pos == "bottom", True)

    def bar_rows(self):
        cur = self.bar["dev"]
        r = [dict(id="", text="1　" + (self.opts.get("me") or "這台電腦"), on=True, cur=cur == "")]
        for i, k in enumerate(self.order()):
            d = self.devs[k]
            on = bool(d.get("online"))
            r.append(dict(id=k, text=(str(i + 2) if i < 8 else " ") + "　" + d.get("name", "") + ("" if on else "（離線）"), on=on, cur=cur == k))
        r = r[:12]
        r.append(dict(id="!lock", text="🔓　解除鎖定" if self.locked else "🔒　鎖定在目前這台", on=True, cur=False))
        return r

    def _bar_rect(self, opened=None):
        b, s = self.bar, self.bar["screen"]
        k = float(s.get("scale") or 1)
        w, h = BAR["pill"]
        if b["open"] if opened is None else opened:
            w, h = BAR["row"][0], h + BAR["row"][1] * len(self.bar_rows()) + BAR["pad"]
        w, h = min(int(w * k), s["w"]), min(int(h * k), s["h"])
        return s["x"] + (s["w"] - w) // 2, s["y"] + s["h"] - h if b["bottom"] else s["y"], w, h, k

    def _bar_hit(self, x, y):
        """None＝不在切換列上；-1＝標題；0 以上＝第幾列。"""
        bx, by, w, h, k = self._bar_rect()
        if not (bx <= x < bx + w and by <= y < by + h):
            return None
        i = int((y - by - BAR["pill"][1] * k) // (BAR["row"][1] * k)) if self.bar["open"] else -1
        return i if 0 <= i < len(self.bar_rows()) else -1

    def _bar_draw(self):
        x, y, w, h, k = self._bar_rect()
        dev = self.bar["dev"]
        name = self.devs[dev].get("name", "") if dev else (self.opts.get("me") or "這台電腦")
        rows = [{a: r[a] for a in ("text", "on", "cur")} for r in self.bar_rows()] if self.bar["open"] else []
        self._bar_send(dev, dict(x=int(x), y=int(y), w=w, h=h, k=k, hover=self.bar["hover"], title=("▲ " if self.bar["bottom"] else "▼ ") + name, rows=rows))

    def _bar_send(self, dev, spec):
        self.emit(dict(t="in", dev=dev, e=[["bar", spec]]) if dev else dict(t="bar", bar=spec))

    def _bar_move(self, dev, x, y):
        b = self.bar
        if b:
            if b["dev"] != dev:
                self.bar_hide()
                return
            i = self._bar_hit(x, y)
            if i is None:
                self.bar_out = self.bar_out or self.now()
            else:
                self.bar_out = None
            i = -1 if i is None else i
            if i != b["hover"]:
                b["hover"] = i
                self._bar_draw()
            return
        self.bar_t = (self.bar_t or self.now()) if self._bar_zone(dev, x, y) else None

    def _bar_zone(self, dev, x, y):
        """游標貼著上緣（或下緣）的中間，沒有按著按鈕，也不是在「看畫面」。"""
        if self.buttons_down() or (self.keys_dev and not dev):
            return False
        s = nearest(self._screens(dev), x, y)
        if abs(x - s["x"] - s["w"] / 2) > BAR["pill"][0] * float(s.get("scale") or 1) / 2:
            return False
        if s["y"] + 1 < y < s["y"] + s["h"] - 2:
            return False
        pos = self._bar_pos(dev)
        return bool(pos) and (y >= s["y"] + s["h"] - 2 if pos == "bottom" else y <= s["y"] + 1)

    def bar_tick(self):
        """每 0.1 秒：停夠久就出現；離開一下就收起來。"""
        t = self.now()
        if self.bar:
            if self.bar_out is not None and t - self.bar_out > (1.5 if self.bar["open"] else 0.6):
                self.bar_hide()
        elif self.bar_t is not None and t - self.bar_t >= 0.35:
            dev = self.active
            x, y = (self.x, self.y) if dev else self.last
            if self._bar_zone(dev, x, y):
                self._bar_show(dev, nearest(self._screens(dev), x, y), self._bar_pos(dev) == "bottom", False)
            else:
                self.bar_t = None

    def _bar_click(self, name):
        i = self._bar_hit(*((self.x, self.y) if self.active else self.last))
        if i is None:
            if self.bar["open"]:
                self.bar_hide()                             # 點別的地方：收起來，這一下照常給那台
            return False
        if name != "0":
            return True
        if i < 0:
            self.bar["open"] = not self.bar["open"]
            self._bar_draw()
            return True
        r = self.bar_rows()[i]
        if not r["on"]:
            return True
        self.bar_hide()
        if r["id"] == "!lock":
            self.locked = not self.locked
            self.emit(dict(t="hotkey", name="lock", on=self.locked))
        else:
            self.go(r["id"], "bar")
        return True

    def order(self):
        """快速鍵編號：由左到右、由上到下（離線的也佔號碼，號碼才不會跳來跳去）。"""
        return [d["id"] for d in sorted(self.devs.values(), key=lambda d: (int(d.get("row", 0)), int(d.get("col", 0)), d["id"]))]
