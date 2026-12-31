"""服務層：登入與權限、使用者、操作紀錄、公司設定、這台電腦的設定、配對群組、裝置與排列、傳送與使用紀錄。

所有規則都在服務層檢查（畫面只負責顯示）。
"""
import json
import os
import re

from . import passwords, vault
from .seed import DEFAULT_MACHINE, FUNC_NAMES, FUNCS, LEVEL_NAMES, ROLES
from .settings import data_dir


def host_name():
    """這台電腦的名稱；Mac 用「系統設定 → 共享」看得懂的那個名稱。"""
    import socket
    import subprocess
    import sys
    if sys.platform == "darwin":
        try:
            n = subprocess.run(["/usr/sbin/scutil", "--get", "ComputerName"], capture_output=True, text=True, timeout=5).stdout.strip()
            if n:
                return n
        except Exception:
            pass
    return socket.gethostname()


class BizError(Exception):
    """可以直接顯示給使用者看的錯誤。"""


class Base:
    def __init__(self, db):
        self.db = db
        self.user = None
        self.perms = {}

    # ================================================================ 登入、權限、紀錄
    @property
    def uid(self):
        return self.user["uid"] if self.user else ""

    def has_users(self) -> bool:
        return bool(self.db.value("SELECT COUNT(*) FROM sys_user"))

    def login(self, uid, pw):
        u = self.db.row("SELECT * FROM sys_user WHERE uid=%s", ((uid or "").strip(),))
        if not u or not passwords.verify(pw, u["pw_hash"]):
            self.db.exec("INSERT INTO sys_audit_log (uid, action, detail) VALUES (%s, 'login_fail', '')", (uid or "",))
            raise BizError("帳號或密碼錯誤")
        if not u["active"]:
            raise BizError("此帳號已停用，請洽系統管理員")
        self.user = u
        self.perms = {r["func"]: r["lvl"] for r in self.db.rows("SELECT func, lvl FROM sys_user_perm WHERE uid=%s",
                                                                 (u["uid"],))}
        self.db.exec("UPDATE sys_user SET last_login=NOW() WHERE uid=%s", (u["uid"],))
        self.log("login", u["uid"])
        return u

    def logout(self):
        if self.user:
            self.log("logout", self.uid)
        self.user, self.perms = None, {}

    def level(self, func) -> int:
        if not self.user:
            return 0
        if self.user["is_admin"]:
            return 2
        return int(self.perms.get(func, 0))

    def can(self, func, lvl=1) -> bool:
        return self.level(func) >= lvl

    def need(self, func, lvl=2):
        if not self.can(func, lvl):
            raise BizError("您沒有「%s」的%s權限" % (FUNC_NAMES.get(func, func), LEVEL_NAMES.get(lvl, "")))

    def log(self, action, target="", detail=""):
        try:
            self.db.exec("INSERT INTO sys_audit_log (uid, action, target, detail) VALUES (%s, %s, %s, %s)",
                         (self.uid, action, str(target)[:80], str(detail)[:1000]))
        except Exception:
            pass

    # ================================================================ 使用者
    def users(self):
        rows = self.db.rows("SELECT uid, name, role, dept, is_admin, active, demo, last_login FROM sys_user ORDER BY demo, uid")
        perms = self.db.rows("SELECT uid, func, lvl FROM sys_user_perm")
        for u in rows:
            u["perms"] = {p["func"]: p["lvl"] for p in perms if p["uid"] == u["uid"]}
        return rows

    def user_options(self):
        return [(r["uid"], r["name"]) for r in
                self.db.rows("SELECT uid, name FROM sys_user WHERE active=1 ORDER BY uid")]

    def create_first_admin(self, uid, name, pw):
        if self.has_users():
            raise BizError("系統已有使用者")
        self._check_new_password(pw)
        self._insert_user(uid, name, pw, "系統管理員", True)

    def save_user(self, uid, name, role, is_admin, active, perms, pw=None, is_new=False, dept=""):
        self.need("SYS")
        uid = (uid or "").strip()
        if not uid or not (name or "").strip():
            raise BizError("帳號與姓名必填")
        if is_new:
            if self.db.value("SELECT 1 FROM sys_user WHERE uid=%s", (uid,)):
                raise BizError("帳號 %s 已存在" % uid)
            self._check_new_password(pw)
            self._insert_user(uid, name, pw, role, is_admin, perms, dept)
        else:
            if uid == self.uid and (not is_admin or not active) and self.user["is_admin"]:
                raise BizError("不能取消自己的管理員身分或停用自己")
            if (not is_admin or not active) and not self.db.value(
                    "SELECT COUNT(*) FROM sys_user WHERE is_admin=1 AND active=1 AND uid<>%s", (uid,)):
                raise BizError("至少要保留一位啟用中的系統管理員")
            self.db.exec("UPDATE sys_user SET name=%s, role=%s, dept=%s, is_admin=%s, active=%s WHERE uid=%s",
                         (name.strip(), role, dept or "", int(bool(is_admin)), int(bool(active)), uid))
            self._write_perms(uid, perms)
            if pw:
                self._check_new_password(pw)
                self.db.exec("UPDATE sys_user SET pw_hash=%s WHERE uid=%s", (passwords.make(pw), uid))
        self.log("user_save", uid, json.dumps({"role": role, "admin": bool(is_admin), "perms": perms},
                                               ensure_ascii=False))

    def _insert_user(self, uid, name, pw, role, is_admin, perms=None, dept=""):
        uid = (uid or "").strip()
        if not uid:
            raise BizError("請輸入帳號")
        self.db.exec("INSERT INTO sys_user (uid, name, pw_hash, role, dept, is_admin) VALUES (%s, %s, %s, %s, %s, %s)",
                     (uid, (name or uid).strip(), passwords.make(pw), role, dept or "", int(bool(is_admin))))
        self._write_perms(uid, perms if perms is not None else ROLES.get(role, {}))

    def _write_perms(self, uid, perms):
        self.db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (uid,))
        self.db.exec_many("INSERT INTO sys_user_perm (uid, func, lvl) VALUES (%s, %s, %s)",
                          [(uid, f, int((perms or {}).get(f, 0))) for f, _, _ in FUNCS])

    @staticmethod
    def _check_new_password(pw):
        if len(pw or "") < 6:
            raise BizError("密碼至少 6 個字")

    def change_password(self, old, new):
        if not passwords.verify(old, self.db.value("SELECT pw_hash FROM sys_user WHERE uid=%s", (self.uid,))):
            raise BizError("舊密碼不正確")
        self._check_new_password(new)
        self.db.exec("UPDATE sys_user SET pw_hash=%s WHERE uid=%s", (passwords.make(new), self.uid))
        self.log("password", self.uid)

    def delete_user(self, uid):
        self.need("SYS")
        if uid == self.uid:
            raise BizError("不能刪除自己")
        if self.db.value("SELECT 1 FROM sys_audit_log WHERE uid=%s AND action NOT IN ('login','logout','login_fail') "
                         "LIMIT 1", (uid,)):
            raise BizError("此帳號已有操作紀錄，請改為「停用」以保留稽核軌跡")
        self.db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (uid,))
        self.db.exec("DELETE FROM sys_user WHERE uid=%s", (uid,))
        self.log("user_delete", uid)

    def audit(self, limit=500, uid="", target=""):
        where, args = [], []
        if uid:
            where.append("uid=%s")
            args.append(uid)
        if target:
            where.append("target LIKE %s")
            args.append("%" + target + "%")
        sql = "SELECT * FROM sys_audit_log%s ORDER BY id DESC LIMIT %%s" % (
            (" WHERE " + " AND ".join(where)) if where else "")
        return self.db.rows(sql, tuple(args) + (limit,))



    # ================================================================ 公司設定、個人偏好
    def company(self):
        return self.db.row("SELECT * FROM sys_company WHERE id=1") or {}

    def options(self):
        from .seed import DEFAULT_OPTIONS
        c = self.company()
        try:
            o = json.loads(c.get("options") or "{}")
        except ValueError:
            o = {}
        return dict(DEFAULT_OPTIONS, **o)

    def save_company(self, name=None, options=None):
        self.need("SYS")
        vals = {}
        if name is not None:
            vals["name"] = (name or "").strip()[:120]
        if options is not None:
            o = self.options()
            o.update({k: v for k, v in options.items() if k in o})
            vals["options"] = json.dumps(o, ensure_ascii=False)
        if vals:
            self.db.exec("UPDATE sys_company SET %s WHERE id=1" % ", ".join("%s=%%s" % k for k in vals),
                         tuple(vals.values()))
        self.log("company", "", json.dumps({k: v for k, v in vals.items()}, ensure_ascii=False)[:900])


    def export_dir(self):
        """匯出、備份的資料夾：文件\\資料助秘共用鍵盤滑鼠螢幕工具。"""
        import os
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        od = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents")
        if os.path.isdir(od) and not os.path.isdir(docs):
            docs = od
        d = os.path.join(docs, "資料助秘共用鍵盤滑鼠螢幕工具")
        os.makedirs(d, exist_ok=True)
        return d

    def pref(self, patch=None):
        r = self.db.row("SELECT data FROM km_pref WHERE uid=%s", (self.uid,))
        cur = json.loads(r["data"]) if r and r["data"] else {}
        if patch:
            cur.update(patch)
            self.db.exec("REPLACE INTO km_pref (uid, data) VALUES (%s, %s)", (self.uid, json.dumps(cur, ensure_ascii=False)))
        return cur

    # ================================================================ 這台電腦記住我
    def remember_token(self):
        import hashlib
        import secrets
        tok = secrets.token_urlsafe(24)
        self.db.exec("UPDATE sys_user SET remember=%s WHERE uid=%s", (hashlib.sha256(tok.encode()).hexdigest(), self.uid))
        return tok

    def login_token(self, uid, tok):
        import hashlib
        u = self.db.row("SELECT * FROM sys_user WHERE uid=%s", (uid or "",))
        if not u or not tok or not u["active"] or u["remember"] != hashlib.sha256(tok.encode()).hexdigest():
            raise BizError("自動登入已失效，請重新登入")
        self.user = u
        self.perms = {r["func"]: r["lvl"] for r in self.db.rows("SELECT func, lvl FROM sys_user_perm WHERE uid=%s",
                                                                 (u["uid"],))}
        self.db.exec("UPDATE sys_user SET last_login=NOW() WHERE uid=%s", (u["uid"],))
        self.log("login_auto", u["uid"])
        return u

    def forget_token(self):
        self.db.exec("UPDATE sys_user SET remember='' WHERE uid=%s", (self.uid,))

    # ================================================================ 這台電腦的設定（不分使用者）
    def machine(self):
        """這台電腦的設定；第一次使用時產生裝置代號。"""
        import secrets
        try:
            o = json.loads(self.db.value("SELECT v FROM sys_meta WHERE k='machine'") or "{}")
        except ValueError:
            o = {}
        m = dict(DEFAULT_MACHINE, **o)
        if m["turn_pw"]:
            m["turn_pw"] = vault.dec(m["turn_pw"]) or ""
        off = os.path.join(data_dir(), "no-update-check")         # 安裝時沒勾「自動檢查新版本」留下的記號，只用一次
        if os.path.isfile(off):
            m["auto_update"] = False
            self._machine_write(m)
            try:
                os.remove(off)
            except OSError:                                       # 同時有兩個要求時，另一個已經刪掉
                pass
        if not m["device_id"]:
            m["device_id"] = secrets.token_hex(9)
            self._machine_write(m)
        m["host"] = host_name()
        m["name"] = m["name"] or m["host"]
        return m

    def _machine_write(self, m):
        m = {k: v for k, v in m.items() if k in DEFAULT_MACHINE}
        if m.get("turn_pw"):
            m["turn_pw"] = vault.enc(m["turn_pw"])
        self.db.exec("REPLACE INTO sys_meta (k, v) VALUES ('machine', %s)", (json.dumps(m, ensure_ascii=False),))

    NEED = {"KVM": ("enabled", "edge", "edge_delay", "edge_key", "corner", "hotkeys", "bar", "tip", "drop", "mac_keys"),
            "SCR": ("allow_view", "quality"), "XFER": ("clip", "clip_max_mb", "recv_dir"),
            "DEV": ("name", "allow_control", "broker", "turn_url", "turn_user", "turn_pw", "direct", "direct_port"),
            "SYS": ("auto_update",)}

    def machine_save(self, patch):
        m = self.machine()
        for func, ks in self.NEED.items():
            for k in ks:
                if k in patch and patch[k] != m[k]:
                    self.need(func, 1 if k == "enabled" else 2)      # 暫停／繼續共用：會用的人都可以按
                    d = DEFAULT_MACHINE[k]
                    v = patch[k]
                    if isinstance(d, bool):
                        v = bool(v)
                    elif isinstance(d, int):
                        v = max(0, min(65535, int(v or 0)))
                    else:
                        v = str(v or "").strip()[:300]
                    m[k] = v
        if not 1024 <= m["direct_port"] <= 65535:
            raise BizError("IP 直連的連接埠要在 1024～65535 之間")
        if m["broker"] and not re.match(r"^wss?://[\w.\-]+(:\d+)?(/[\w./\-]*)?$", m["broker"]):
            raise BizError("配對伺服器網址格式：wss://主機名稱/路徑")
        if m["name"] == m["host"]:
            m["name"] = ""
        self._machine_write(m)
        self.log("machine", "", json.dumps({k: ("***" if k == "turn_pw" else v) for k, v in patch.items()}, ensure_ascii=False))
        return self.machine()

    # ================================================================ 配對群組、裝置
    def group(self):
        r = self.db.row("SELECT * FROM km_group WHERE id=1")
        if not r:
            return None
        sec = vault.dec(r["secret"])
        if not sec:
            return None
        return dict(gid=r["gid"], name=r["name"], mode=r["mode"], secret=sec)

    def group_save(self, gid, name, mode, secret):
        self.need("DEV")
        if not gid or len(secret or "") < 32:
            raise BizError("群組資料不完整")
        self.db.exec("REPLACE INTO km_group (id, gid, name, mode, secret) VALUES (1, %s, %s, %s, %s)",
                     (gid[:40], (name or "我的裝置")[:60], mode if mode in ("code", "fixed") else "code", vault.enc(secret)))
        self.log("pair", name or "", mode)
        return self.group()

    def group_leave(self):
        self.need("DEV")
        self.db.exec("DELETE FROM km_group")
        self.db.exec("DELETE FROM km_device WHERE demo=0")
        self.log("unpair")

    def devices(self):
        rows = self.db.rows("SELECT * FROM km_device ORDER BY demo, `row`, `col`, name")
        for r in rows:
            r["speed"] = float(r["speed"])
        return rows

    def device_seen(self, device_id, name, platform):
        """有裝置連上線：第一次出現時自動排到右邊第一個空位。"""
        device_id = str(device_id or "")[:40]
        if not device_id:
            raise BizError("沒有裝置代號")
        r = self.db.row("SELECT * FROM km_device WHERE device_id=%s", (device_id,))
        if not r:
            col, row = self._free_cell()
            self.db.exec("INSERT INTO km_device (device_id, name, platform, `col`, `row`, last_seen) VALUES (%s, %s, %s, %s, %s, NOW())",
                         (device_id, str(name or "裝置")[:60], str(platform or "")[:20], col, row))
            self.log("device_new", name or "", platform or "")
        else:
            self.db.exec("UPDATE km_device SET name=%s, platform=%s, last_seen=NOW() WHERE device_id=%s",
                         (str(name or r["name"])[:60], str(platform or r["platform"])[:20], device_id))
        r = self.db.row("SELECT * FROM km_device WHERE device_id=%s", (device_id,))
        r["speed"] = float(r["speed"])
        return r

    def _free_cell(self):
        used = {(r["col"], r["row"]) for r in self.db.rows("SELECT `col`, `row` FROM km_device")}
        for c in (1, -1, 2, -2, 3, -3):
            if (c, 0) not in used:
                return c, 0
        return 0, 1 + max([r for c, r in used if c == 0] or [0])

    def device_update(self, device_id, remove=False, **kw):
        r = self.db.row("SELECT * FROM km_device WHERE device_id=%s", (device_id,))
        if not r:
            raise BizError("找不到這台裝置")
        if remove:
            self.need("DEV")
            self.db.exec("DELETE FROM km_device WHERE device_id=%s", (device_id,))
            self.log("device_remove", r["name"])
            return self.devices()
        sets = {}
        for k in ("allow_control", "allow_view", "allow_clip", "allow_file", "blocked"):
            if kw.get(k) is not None:
                self.need("DEV")
                sets[k] = int(bool(kw[k]))
        if kw.get("alias") is not None:
            self.need("DEV")
            sets["alias"] = str(kw["alias"]).strip()[:60]
        if kw.get("addr") is not None:
            self.need("DEV")
            sets["addr"] = clean_addr(kw["addr"]) if kw["addr"] else ""
        if kw.get("speed") is not None:
            self.need("KVM")
            sets["speed"] = max(0.2, min(5.0, float(kw["speed"])))
        if sets:
            self.db.exec("UPDATE km_device SET %s WHERE device_id=%%s" % ", ".join("`%s`=%%s" % k for k in sets),
                         tuple(sets.values()) + (device_id,))
            self.log("device", r["name"], json.dumps(sets, ensure_ascii=False))
        return self.devices()

    def arrange(self, cells):
        """螢幕排列：[{id, col, row}]；不可兩台同一格，也不可放在這台的位置。"""
        self.need("KVM")
        seen = {(0, 0)}
        for c in cells:
            k = (max(-9, min(9, int(c["col"]))), max(-9, min(9, int(c["row"]))))
            if k in seen:
                raise BizError("兩台裝置不能放在同一個位置")
            seen.add(k)
        for c in cells:
            self.db.exec("UPDATE km_device SET `col`=%s, `row`=%s WHERE device_id=%s", (int(c["col"]), int(c["row"]), c["id"]))
        self.log("arrange", "", json.dumps(cells, ensure_ascii=False))
        return self.devices()

    # ================================================================ 傳送、使用紀錄
    def transfer_log(self, d, peer, kind, name="", size=0, path="", status="ok", uid=""):
        self.db.exec("INSERT INTO km_transfer (uid, dir, peer, kind, name, size, path, status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                     (uid, "in" if d == "in" else "out", str(peer)[:60], str(kind)[:8], str(name)[:300], int(size or 0), str(path)[:700],
                      status if status in ("ok", "fail", "cancel") else "fail"))

    def transfers(self, limit=200):
        self.need("XFER", 1)
        return self.db.rows("SELECT * FROM km_transfer ORDER BY id DESC LIMIT %s", (limit,))

    def usage_log(self, kind, device_id, name, seconds, uid=""):
        if int(seconds or 0) > 0:
            self.db.exec("INSERT INTO km_usage (uid, kind, device_id, name, seconds, at) VALUES (%s,%s,%s,%s,%s, NOW() - INTERVAL %s SECOND)",
                         (uid, "view" if kind == "view" else "kvm", str(device_id)[:40], str(name)[:60], int(seconds), int(seconds)))

    def stats(self):
        g = lambda sql: self.db.value(sql) or 0                      # noqa: E731
        return dict(switch=int(g("SELECT COUNT(*) FROM km_usage WHERE at>=CURDATE()")),
                    minutes=int(g("SELECT SUM(seconds) FROM km_usage WHERE at>=CURDATE()")) // 60,
                    files=int(g("SELECT COUNT(*) FROM km_transfer WHERE kind='file' AND at>=CURDATE()")),
                    bytes=int(g("SELECT SUM(size) FROM km_transfer WHERE at>=CURDATE()")),
                    by_dev=[dict(r, seconds=int(r["seconds"])) for r in self.db.rows(
                        "SELECT name, SUM(seconds) AS seconds, COUNT(*) AS n FROM km_usage WHERE at>=CURDATE() - INTERVAL 6 DAY "
                        "GROUP BY name ORDER BY seconds DESC LIMIT 8")])

    def cleanup(self):
        d = int(self.options().get("keep_days") or 180)
        for t in ("km_transfer", "km_usage"):
            self.db.exec("DELETE FROM %s WHERE demo=0 AND at < NOW() - INTERVAL %%s DAY" % t, (d,))

    def recv_dir(self):
        import os
        d = self.machine().get("recv_dir") or os.path.join(self.export_dir(), "收到的檔案")
        os.makedirs(d, exist_ok=True)
        return d


def clean_addr(a):
    """IP 直連位址：主機或 IP，可加 :連接埠。"""
    a = str(a or "").strip()
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9.\-]{0,62}(:\d{2,5})?$", a):
        raise BizError("位址格式不正確，例如 192.168.10.25 或 192.168.10.25:48122")
    return a


_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DEV = {"con", "prn", "aux", "nul"} | {"com%d" % i for i in range(1, 10)} | {"lpt%d" % i for i in range(1, 10)}


def safe_name(name, default="檔案"):
    """單一檔名：去掉路徑、不合法字元、結尾的點與空白、Windows 保留名稱。"""
    n = _BAD.sub("_", str(name or "")).strip().rstrip(". ")
    if not n or set(n) <= {"."}:
        n = default
    if n.split(".")[0].lower() in _DEV:
        n = "_" + n
    if len(n) > 150:
        stem, dot, ext = n.rpartition(".")
        n = (stem[:140] + dot + ext[:9]) if dot else n[:150]
    return n


def safe_rel(rel):
    """相對路徑（傳資料夾時）：每一層都清乾淨，不可能跑出收檔資料夾。"""
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", ".", "..")]
    return "/".join(safe_name(p) for p in parts[-12:]) or "檔案"
