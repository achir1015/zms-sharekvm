"""本機網頁伺服器：程式畫面＋ JSON API＋WebSocket（滑鼠鍵盤事件、剪貼簿、螢幕畫面）。

只聽 127.0.0.1；每次開程式產生一組金鑰（KEY），API 要帶（網址 ?k= 或標頭 X-Key），避免電腦上其他網頁偷連。
登入後另有工作階段代號（X-Session）：改設定、配對、傳檔都要登入且有權限。
名稱以 m_ 開頭的 API 是「連線引擎」用的，只需要金鑰：電腦開機還沒有人登入時，也能被自己的另一台操作。

IP 直連（預設關閉）另開一個連接埠，只收「交換連線資料」這一種請求，內容由群組金鑰加密。
"""
import datetime
import json
import mimetypes
import os
import secrets
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import APP_NAME, APP_VERSION, CREDIT, maintenance, transfer
from .core import Base, BizError, clean_addr, safe_name
from .inputbridge import SUPPORTED, InputBridge
from .seed import FUNCS, ROLES
from .settings import data_dir, program_dir, resource_dir, store_family

KEY = os.environ.get("KM_KEY") or secrets.token_urlsafe(18)
STATE = {"db": None, "st": None, "ready": False, "error": "", "native": None, "watcher": None, "active_uid": "", "input": None,
         "cap": None, "direct": None, "direct_error": ""}
SESSIONS = {}
SITE = os.path.join(resource_dir(), "site")
if not os.path.isdir(SITE):
    SITE = program_dir()
SITE_ALLOW = ("index.html", "manifest.webmanifest", "favicon.ico", "version.json", "css/", "js/", "icons/", "assets/")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/svg+xml", ".svg")

SOCKETS = []                # 開著的畫面（通常只有一個）；最後連上的負責連線引擎


def push(ev):
    for w in list(SOCKETS):
        if not w.send(ev) and w in SOCKETS:
            SOCKETS.remove(w)


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def _sess(h, q):
    sid = h.headers.get("X-Session") or q.get("s", "")
    a = SESSIONS.get(sid)
    if not a or not a.user:
        raise ApiError("請先登入", 401)
    return a


def _need_ready():
    if not STATE["ready"]:
        raise ApiError(STATE["error"] or "資料庫啟動中，請稍候…", 503)


def _user_info(a):
    return dict(uid=a.uid, name=a.user["name"], role=a.user["role"], dept=a.user["dept"], is_admin=bool(a.user["is_admin"]),
                perms={f[0]: a.level(f[0]) for f in FUNCS})


def _new_session(a):
    sid = secrets.token_urlsafe(18)
    SESSIONS[sid] = a
    STATE["active_uid"] = a.uid                 # 之後的傳送、使用紀錄記在這位使用者名下
    st = STATE["st"]
    if st:
        st.last_user = a.uid
        st.save()
    return sid


def _iso(v):
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    return float(v) if v.__class__.__name__ == "Decimal" else str(v)


# ==================================================================== 登入與帳號
def api_state(h, q, body):
    a = SESSIONS.get(h.headers.get("X-Session") or "")
    out = dict(ready=STATE["ready"], error=STATE["error"], app=APP_NAME, version=APP_VERSION, credit=CREDIT,
               native=bool(STATE["native"]), funcs=[dict(id=f[0], name=f[1], desc=f[2]) for f in FUNCS],
               roles=ROLES, last_user=STATE["st"].last_user if STATE["st"] else "", os=os.name, mac=sys.platform == "darwin", store=bool(store_family()))
    if STATE["ready"]:
        b = Base(STATE["db"])
        out["has_users"] = b.has_users()
        out["company"] = dict(name=b.company().get("name", ""))
        out["remember_user"] = _remember_read()[0]
    if a and a.user:
        out["user"] = _user_info(a)
    return out


def _remember_file():
    return os.path.join(data_dir(), "remember.json")


def _remember_read():
    try:
        with open(_remember_file(), encoding="utf-8") as f:
            o = json.load(f)
        return o.get("uid", ""), o.get("token", "")
    except Exception:
        return "", ""


def api_setup(h, q, body):
    _need_ready()
    Base(STATE["db"]).create_first_admin(body.get("uid"), body.get("name"), body.get("pw"))
    return api_login(h, q, body)


def api_login(h, q, body):
    _need_ready()
    a = Base(STATE["db"])
    a.login(body.get("uid"), body.get("pw"))
    if body.get("remember"):
        with open(_remember_file(), "w", encoding="utf-8") as f:
            json.dump(dict(uid=a.uid, token=a.remember_token()), f)
    return dict(session=_new_session(a), user=_user_info(a))


def api_login_auto(h, q, body):
    _need_ready()
    uid, tok = _remember_read()
    if not uid:
        raise BizError("沒有記住的帳號")
    a = Base(STATE["db"])
    try:
        a.login_token(uid, tok)
    except BizError:
        try:
            os.remove(_remember_file())
        except OSError:
            pass
        raise
    return dict(session=_new_session(a), user=_user_info(a))


def api_logout(h, q, body):
    a = SESSIONS.pop(h.headers.get("X-Session") or "", None)
    if a:
        if body.get("forget"):
            a.forget_token()
            try:
                os.remove(_remember_file())
            except OSError:
                pass
        if STATE["active_uid"] == a.uid:
            STATE["active_uid"] = ""
        a.logout()
    return {}


def api_password(h, q, body):
    _sess(h, q).change_password(body.get("old"), body.get("new"))
    return {}


def api_users(h, q, body):
    a = _sess(h, q)
    a.need("SYS", 1)
    rows = a.users()
    for r in rows:
        r["last_login"] = r["last_login"].strftime("%Y-%m-%d %H:%M") if r["last_login"] else ""
    return rows


def api_user_save(h, q, body):
    _sess(h, q).save_user(body.get("uid"), body.get("name"), body.get("role", ""), body.get("is_admin"),
                          body.get("active", 1), body.get("perms") or {}, pw=body.get("pw") or None,
                          is_new=body.get("is_new"), dept=body.get("dept", ""))
    return {}


def api_user_delete(h, q, body):
    _sess(h, q).delete_user(body.get("uid"))
    return {}


def api_audit(h, q, body):
    a = _sess(h, q)
    a.need("SYS", 1)
    rows = a.audit(400)
    for r in rows:
        r["at"] = r["at"].strftime("%Y-%m-%d %H:%M:%S")
    return rows


def api_company(h, q, body):
    a = _sess(h, q)
    if body:
        a.save_company(body.get("name"), body.get("options"))
    c = a.company()
    return dict(name=c.get("name", ""), options=a.options(), data_dir=data_dir(), recv_dir=a.recv_dir())


def api_pref(h, q, body):
    return _sess(h, q).pref(body or None)


def api_stats(h, q, body):
    return _sess(h, q).stats()


# ==================================================================== 這台電腦、配對、裝置
def _base():
    _need_ready()
    return Base(STATE["db"])


def _public_machine(m):
    m = dict(m)
    m["has_turn_pw"] = bool(m.pop("turn_pw", ""))
    return m


def api_machine(h, q, body):
    a = _sess(h, q)
    if body:
        if body.get("turn_pw") == "":
            body.pop("turn_pw")                       # 空白＝不改
        a.machine_save(body)
        apply_machine()
        push(dict(t="config"))
    ib = STATE["input"]
    return dict(machine=_public_machine(a.machine()), screens=ib.screens if ib else [], elevated=bool(ib and ib.elevated),
                addrs=local_addrs(), perm=mac_perm(), autostart=maintenance.autostart(), direct_error=STATE["direct_error"], recv_dir=a.recv_dir())


def api_group_save(h, q, body):
    a = _sess(h, q)
    a.group_save(body.get("gid"), body.get("name"), body.get("mode"), body.get("secret"))
    push(dict(t="config"))
    return {}


def api_group_leave(h, q, body):
    _sess(h, q).group_leave()
    push(dict(t="config"))
    return {}


def api_devices(h, q, body):
    a = _sess(h, q)
    a.need("DEV", 1)
    return a.devices()


def api_device_update(h, q, body):
    r = _sess(h, q).device_update(body.pop("device_id", ""), bool(body.pop("remove", False)), **{
        k: v for k, v in body.items() if k in ("allow_control", "allow_view", "allow_clip", "allow_file", "blocked", "alias", "addr", "speed")})
    push(dict(t="config"))
    return r


def api_arrange(h, q, body):
    r = _sess(h, q).arrange(body.get("cells") or [])
    push(dict(t="config"))
    return r


def api_autostart(h, q, body):
    a = _sess(h, q)
    a.need("SYS")
    if store_family():
        os.startfile("ms-settings:startupapps")          # Store 版的開機啟動由 Windows 設定管理
        return dict(on=False)
    maintenance.set_autostart(bool(body.get("on")))
    a.log("autostart", "", str(bool(body.get("on"))))
    return dict(on=maintenance.autostart())


def api_elevate(h, q, body):
    """以系統管理員身分重新啟動：這樣才能操作「以系統管理員身分執行」的程式視窗（Windows 會跳出確認）。"""
    a = _sess(h, q)
    a.need("SYS")
    if store_family():
        raise BizError("Microsoft Store 版不能以系統管理員身分執行")
    if not maintenance.relaunch_admin():
        raise BizError("沒有取得系統管理員權限，維持原本的方式執行")
    a.log("elevate")
    threading.Timer(0.8, lambda: STATE.get("quit") and STATE["quit"]()).start()
    return {}


def mac_perm():
    """Mac 的兩個系統權限：ax＝輔助使用（共用鍵盤滑鼠）、screen＝螢幕錄製（讓別台看畫面）。其他系統回傳 None。"""
    if sys.platform != "darwin":
        return None
    from .cap_mac import allowed
    ib = STATE["input"]
    return dict(ax=bool(ib and ib.ax), screen=allowed())


def api_mac_perm(h, q, body):
    """請系統跳出權限詢問，並打開對應的設定頁。開關一定要由使用者自己按。"""
    _sess(h, q)
    if sys.platform != "darwin":
        raise BizError("只有 Mac 需要設定這個權限")
    import subprocess
    if body.get("what") == "screen":
        import Quartz
        Quartz.CGRequestScreenCaptureAccess()
        pane = "Privacy_ScreenCapture"
    else:
        from ApplicationServices import AXIsProcessTrustedWithOptions
        AXIsProcessTrustedWithOptions({"AXTrustedCheckOptionPrompt": True})
        pane = "Privacy_Accessibility"
    subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?" + pane])
    return mac_perm()


def api_relaunch(h, q, body):
    _sess(h, q)
    maintenance.relaunch()
    threading.Timer(0.8, lambda: STATE.get("quit") and STATE["quit"]()).start()
    return {}


def local_addrs():
    out = []
    if sys.platform == "darwin":                      # Mac 用主機名稱常常查不到自己的 IP
        import re
        import subprocess
        try:
            t = subprocess.run(["/sbin/ifconfig", "-a"], capture_output=True, text=True, timeout=5).stdout
            return [ip for ip in dict.fromkeys(re.findall(r"\n\tinet (\d+\.\d+\.\d+\.\d+)", t)) if not ip.startswith(("127.", "169.254."))]
        except Exception:
            return out
    try:
        for r in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = r[4][0]
            if ip not in out and not ip.startswith(("127.", "169.254.")):
                out.append(ip)
    except OSError:
        pass
    return out


# ---------------------------------------------------------------- 連線引擎（只需要金鑰）
def api_m_config(h, q, body):
    a = _base()
    ib = STATE["input"]
    return dict(machine=a.machine(), group=a.group(), devices=a.devices(), screens=ib.screens if ib else [],
                native=SUPPORTED and ib is not None and ib.ax, version=APP_VERSION, perm=mac_perm())


SEEN = threading.Lock()


def api_m_seen(h, q, body):
    with SEEN:                                      # 剛配對時對方會連續報到兩次，同時新增會撞號
        return _base().device_seen(body.get("device_id"), body.get("name"), body.get("platform"))


def api_m_usage(h, q, body):
    _base().usage_log(body.get("kind"), body.get("device_id"), body.get("name"), body.get("seconds"), STATE["active_uid"])
    return {}


def api_m_transfer(h, q, body):
    _base().transfer_log(body.get("dir"), body.get("peer") or "", body.get("kind") or "file", body.get("name") or "", body.get("size") or 0,
                         body.get("path") or "", body.get("status") or "ok", STATE["active_uid"])
    return {}


def _clip():
    if not SUPPORTED:
        raise BizError("這個作業系統還不能直接寫入剪貼簿")
    if os.name == "nt":
        from . import clip_win as m
    else:
        from . import clip_mac as m
    return m


def api_m_clip_text(h, q, body):
    _clip().write_text(str(body.get("text") or "")[:5_000_000])
    return {}


def api_m_recv_begin(h, q, body):
    a = _base()
    base = transfer.clip_dir(data_dir()) if body.get("clip") else a.recv_dir()
    return dict(rid=transfer.begin(base, body.get("files") or [], body.get("peer"), bool(body.get("clip")),
                                   int(a.options().get("file_max_mb") or 2048)))


def api_m_recv_end(h, q, body):
    if body.get("cancel"):
        transfer.cancel(body.get("rid"))
        return {}
    tops, b = transfer.finish(body.get("rid"))
    if b["clip"]:
        _clip().write_files(tops)
    n = len(b["files"])
    name = os.path.basename(tops[0]) + ("（共 %d 個檔案）" % n if n > 1 else "")
    _base().transfer_log("in", b["peer"], "file", name, b["total"], tops[0], "ok", STATE["active_uid"])
    return dict(paths=tops, name=name)


def api_m_capture(h, q, body):
    """別台要看這台的畫面：請視窗以使用者身分開始擷取（只能執行固定的這一句）。"""
    if not STATE["native"]:
        return dict(ok=False)
    STATE["native"].user_eval("window.Net && Net.captureNow()")
    return dict(ok=True)


def api_m_lan(h, q, body):
    """IP 直連：把（已加密的）連線資料送到另一台的直連連接埠，等它回覆。"""
    addr = clean_addr(body.get("addr"))
    if ":" not in addr:
        addr += ":48122"
    req = urllib.request.Request("http://%s/signal" % addr, data=json.dumps(body.get("msg")).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open(req, timeout=15) as r:
            return json.loads(r.read(200_000).decode("utf-8"))
    except Exception as e:
        raise BizError("連不到 %s：%s" % (addr, getattr(e, "reason", e)))


# ==================================================================== 傳檔
def api_send_prepare(h, q, body):
    a = _sess(h, q)
    a.need("XFER", 1)
    return transfer.prepare(body.get("paths") or [], int(a.options().get("file_max_mb") or 2048))


def api_transfers(h, q, body):
    return _sess(h, q).transfers()


# ==================================================================== 檔案、備份、範例
def api_save_file(h, q, body):
    a = _sess(h, q)
    name = safe_name(body.get("name"), "匯出.txt")
    path = os.path.join(a.export_dir(), name)
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.exists(path):
        path = "%s (%d)%s" % (base, i, ext)
        i += 1
    if body.get("b64"):
        import base64
        with open(path, "wb") as f:
            f.write(base64.b64decode(body["b64"]))
    else:
        with open(path, "w", encoding="utf-8-sig" if name.lower().endswith(".csv") else "utf-8", newline="") as f:
            f.write(body.get("text") or "")
    a.log("save_file", os.path.basename(path))
    if body.get("reveal", True) and STATE["native"]:
        STATE["native"].reveal(path)
    return dict(path=path)


def api_backup(h, q, body):
    a = _sess(h, q)
    a.need("SYS")
    path = os.path.join(a.export_dir(), "共用鍵鼠備份-%s.sql.gz" % datetime.datetime.now().strftime("%Y%m%d-%H%M"))
    maintenance.backup(STATE["st"], path)
    a.log("backup", "", path)
    if STATE["native"]:
        STATE["native"].reveal(path)
    return dict(paths=[path])


def api_restore(h, q, body):
    a = _sess(h, q)
    a.need("SYS")
    p = body.get("path") or ""
    if not os.path.isfile(p):
        raise BizError("找不到備份檔")
    maintenance.restore(STATE["st"], p)
    a.log("restore", STATE["st"].database, p)
    push(dict(t="config"))
    return {}


def api_shortcut(h, q, body):
    try:
        maintenance.create_desktop_shortcut()
    except RuntimeError as e:
        raise BizError(str(e))
    return {}


def api_demo_make(h, q, body):
    from . import demo
    a = _sess(h, q)
    a.need("SYS")
    return demo.make(a)


def api_demo_clear(h, q, body):
    from . import demo
    a = _sess(h, q)
    a.need("SYS")
    return demo.clear(a)


GET_OK = {"state", "users", "audit", "company", "pref", "stats", "machine", "devices", "transfers", "m_config", "update_check"}


def api_native(h, q, body):
    what = body.get("what")
    if what not in ("open_url", "fullscreen"):
        _sess(h, q)
    nat = STATE["native"]
    if not nat:
        raise BizError("這個功能只有電腦版才有")
    if what == "pick_file":
        return nat.pick_files(body.get("kind") or "any", bool(body.get("multiple", True)))
    if what == "pick_folder":
        return nat.pick_folder(body.get("start") or "")
    if what == "reveal":
        return nat.reveal(body.get("path") or "")
    if what == "open_path":
        p = body.get("path") or ""
        if os.path.isdir(p):
            if os.name == "nt":
                os.startfile(p)
            else:
                import subprocess
                subprocess.Popen(["open", p])
            return True
        return nat.reveal(p)
    if what == "open_url":
        return nat.open_url(body.get("url") or "")
    if what == "fullscreen":
        return nat.set_fullscreen(bool(body.get("on")))
    if what == "minimize":
        return nat.minimize()
    if what == "on_top":
        return nat.on_top(bool(body.get("on")))
    raise BizError("沒有這個功能")


# ==================================================================== 系統
def api_update_check(h, q, body):
    import urllib.error
    if store_family():
        return dict(latest=True, info=None, current=APP_VERSION, note="這個版本由 Microsoft Store 自動更新")
    if q.get("auto") and not _base().machine()["auto_update"]:           # 使用者關掉自動檢查：不連線
        return dict(latest=True, info=None, current=APP_VERSION)
    try:
        info = maintenance.check_update()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return dict(latest=True, info=None, current=APP_VERSION,
                        note="目前還沒有發佈到網路上的新版本，您使用的就是最新版。")
        raise ApiError("無法連到更新伺服器：%s" % e)
    except Exception as e:
        raise ApiError("無法連到更新伺服器：%s" % e)
    return dict(latest=info is None, info=info, current=APP_VERSION)


def api_update_install(h, q, body):
    a = _sess(h, q)
    a.need("SYS")
    if store_family():
        raise ApiError("這個版本由 Microsoft Store 自動更新")
    info = maintenance.check_update()
    if not info or not info.get("name"):
        raise ApiError("找不到可以自動安裝的新版本，請到發佈頁下載")
    path = maintenance.download(info["url"])
    maintenance.launch_installer(path)
    threading.Timer(1.5, lambda: STATE.get("quit") and STATE["quit"]()).start()
    return dict(ok=True)


# ==================================================================== 即時通道
RELAY = {"layout", "inject", "release", "beat", "switch", "lock", "keys", "tip"}       # 畫面 → 輸入小程序


def on_input(ev):
    """輸入小程序 → 畫面。拖到邊緣放下的檔案先登記，畫面才能讀取。"""
    if ev["t"] == "quit":
        return STATE.get("quit") and STATE["quit"]()
    if ev["t"] == "reopen":
        return STATE["native"] and STATE["native"].show()
    if ev["t"] == "drop":
        try:
            mb = int(_base().options().get("file_max_mb") or 2048)
            ev = dict(t="drop", dev=ev["dev"], **transfer.prepare(ev["files"], mb))
        except BizError as e:
            ev = dict(t="error", text=str(e))
        finally:
            if STATE["db"]:
                STATE["db"].close()
    push(ev)


def on_ws(w, raw):
    m = json.loads(raw)
    t = m.get("t")
    if t in RELAY:
        if STATE["input"]:
            STATE["input"].send(m)
    elif t == "cap":
        cap_start(w, m)
    elif t == "cap_ack":
        if STATE["cap"]:
            STATE["cap"].acked()
    elif t == "lan_reply":
        r = LAN_WAIT.get(m.get("id"))
        if r:
            r["msg"] = m.get("msg")
            r["ev"].set()


def cap_start(w, m):
    c, STATE["cap"] = STATE["cap"], None
    if c:
        c.stop()
    ib = STATE["input"]
    if m.get("on") and ib and ib.screens:
        if os.name == "nt":
            from .cap_win import Capture
        else:
            from .cap_mac import Capture, allowed
            if not allowed():
                return push(dict(t="cap_err", text="這台 Mac 還沒有開啟「螢幕與系統錄音」權限"))
        i = max(0, min(len(ib.screens) - 1, int(m.get("mon") or 0)))
        STATE["cap"] = Capture(w.send_bytes, ib.screens[i], fps=min(30, int(m.get("fps") or 20)), quality=int(m.get("q") or 70),
                               max_w=int(m.get("max_w") or 1920))


# ==================================================================== IP 直連（交換連線資料）
LAN_WAIT = {}
LAN_HITS = {}


class DirectHandler(BaseHTTPRequestHandler):
    """對外開放的連接埠只有這一個功能：收下加密的連線資料、回覆加密的連線資料。"""
    server_version = "ZMSShareKVM"
    timeout = 20

    def log_message(self, *a):
        pass

    def _out(self, code, obj):
        b = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        ip, now = self.client_address[0], time.time()
        hits = LAN_HITS[ip] = [t for t in LAN_HITS.get(ip, []) if now - t < 60] + [now]
        n = int(self.headers.get("Content-Length") or 0)
        if self.path != "/signal" or not 0 < n < 100_000 or len(hits) > 40 or len(LAN_WAIT) > 20:
            return self._out(429 if len(hits) > 40 else 404, {"error": "no"})
        try:
            msg = json.loads(self.rfile.read(n))
        except ValueError:
            return self._out(400, {"error": "bad"})
        lid = secrets.token_hex(8)
        LAN_WAIT[lid] = r = dict(ev=threading.Event(), msg=None)
        try:
            push(dict(t="lan", id=lid, msg=msg))
            r["ev"].wait(12)
        finally:
            LAN_WAIT.pop(lid, None)
        self._out(200 if r["msg"] else 403, r["msg"] or {"error": "no"})


def apply_machine():
    """套用「IP 直連」開關。"""
    m = _base().machine()
    want = int(m["direct_port"]) if m["direct"] else 0
    srv = STATE["direct"]
    if srv and srv.server_address[1] != want:
        srv.shutdown()
        srv.server_close()
        STATE["direct"] = srv = None
    STATE["direct_error"] = ""
    if want and not srv:
        try:
            srv = Server(("0.0.0.0", want), DirectHandler)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            STATE["direct"] = srv
        except OSError as e:
            STATE["direct_error"] = "連接埠 %d 無法開啟：%s" % (want, e)


# ==================================================================== 剪貼簿監看
CLIP = {"id": 0}


def on_clipboard(r):
    """本機剪貼簿有新內容 → 通知畫面決定要不要送到別台。內容只留在記憶體，不存資料庫。"""
    if not STATE["ready"] or not r or not r.get("kind"):
        return
    m = _base().machine()
    STATE["db"].close()
    if m["clip"] == "off":
        return
    limit = int(m["clip_max_mb"]) * 1024 * 1024
    ev = dict(t="clip", id=CLIP["id"] + 1, kind=r["kind"], app=r.get("app") or "")
    if r["kind"] == "text":
        ev.update(text=r["text"], size=len(r["text"].encode("utf-8", "replace")))
        if ev["size"] > min(limit, 4 * 1024 * 1024):
            return push(dict(t="clip_skip", why="文字太長"))
    elif r["kind"] == "image":
        CLIP["image"] = r["image"]
        ev["size"] = len(r["image"])
        if ev["size"] > limit:
            return push(dict(t="clip_skip", why="圖片超過自動同步上限"))
    else:
        try:
            ev.update(transfer.prepare(r["files"], max(1, int(m["clip_max_mb"]))))
            ev["size"] = ev["total"]
        except BizError:
            return push(dict(t="clip_skip", why="檔案超過自動同步上限，請改用「傳檔」"))
    CLIP["id"] += 1
    push(ev)


# ==================================================================== HTTP
ROUTES = {n[4:]: f for n, f in globals().items() if n.startswith("api_") and callable(f)}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "ZMSShareKVM"

    def log_message(self, *a):
        pass

    def _q(self):
        u = urllib.parse.urlsplit(self.path)
        return u.path, {k: v[-1] for k, v in urllib.parse.parse_qs(u.query).items()}

    def _send(self, code, data, ctype="application/json; charset=utf-8"):
        if not isinstance(data, (bytes, bytearray)):
            data = json.dumps(data, ensure_ascii=False, default=_iso).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def _key_ok(self, q):
        return secrets.compare_digest(str(self.headers.get("X-Key") or q.get("k") or ""), KEY)

    def _host_ok(self):
        """擋 DNS 重新綁定：只接受本機位址；WebSocket 另外檢查來源網頁。"""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        org = self.headers.get("Origin")
        return host in ("127.0.0.1", "localhost") and (not org or urllib.parse.urlsplit(org).hostname in ("127.0.0.1", "localhost"))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path, q = self._q()
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        if path == "/ws":
            return self._ws(q)
        if path.startswith("/api/"):
            return self._api(path[5:], q, None)
        if path in ("/clip-image", "/outbox"):
            if not self._key_ok(q):
                return self._send(403, b"forbidden", "text/plain")
            try:
                if path == "/clip-image":
                    return self._send(200, CLIP.get("image") or b"", "image/png")
                return self._send(200, transfer.read(q.get("id") or "", int(q.get("off") or 0), int(q.get("n") or 262144)),
                                  "application/octet-stream")
            except (BizError, OSError, ValueError) as e:
                return self._send(404, str(e).encode("utf-8"), "text/plain; charset=utf-8")
        return self._static(path)

    def _ws(self, q):
        if not self._key_ok(q) or "websocket" not in (self.headers.get("Upgrade") or "").lower():
            return self._send(403, b"forbidden", "text/plain")
        from .ws import WebSocket
        w = WebSocket(self)
        SOCKETS.append(w)
        ib = STATE["input"]
        w.send(dict(t="hello", screens=ib.screens if ib else [], elevated=bool(ib and ib.elevated)))
        try:
            for raw in w.messages():
                try:
                    on_ws(w, raw)
                except Exception:
                    traceback.print_exc()
        finally:
            if w in SOCKETS:
                SOCKETS.remove(w)
            if not SOCKETS and ib:                    # 畫面關掉或重新整理：先把操作權還給使用者
                ib.send(dict(t="layout", enabled=False, devs=[], opts={}))
                ib.send(dict(t="release"))
                cap_start(w, {})

    def do_POST(self):
        path, q = self._q()
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not self._host_ok():
            return self._send(403, {"ok": False, "error": "forbidden"})
        if path in ("/recv", "/clip-image"):
            if not self._key_ok(q):
                return self._send(403, {"ok": False, "error": "金鑰不正確"})
            try:
                if path == "/clip-image":
                    _clip().write_image(raw)
                    return self._send(200, {"ok": True})
                return self._send(200, {"ok": True, "data": transfer.write(q.get("rid"), int(q["i"]), int(q["off"]), raw)})
            except Exception as e:
                return self._send(400, {"ok": False, "error": str(e)})
        if not path.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        return self._api(path[5:], q, raw, post=True)

    def _api(self, name, q, raw, post=False):
        if not self._key_ok(q):
            return self._send(403, {"ok": False, "error": "金鑰不正確"})
        f = ROUTES.get(name)
        if not f or (not post and name not in GET_OK):
            return self._send(404, {"ok": False, "error": "沒有這個功能：" + name})
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
            res = f(self, q, body)
            if STATE["db"]:
                STATE["db"].close()
            return self._send(200, {"ok": True, "data": res})
        except ApiError as e:
            return self._send(e.code, {"ok": False, "error": str(e)})
        except BizError as e:
            return self._send(400, {"ok": False, "error": str(e)})
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"ok": False, "error": "程式錯誤：%s" % e})

    def _static(self, path):
        rel = urllib.parse.unquote(path).lstrip("/") or "index.html"
        if not (rel in SITE_ALLOW or any(rel.startswith(p) for p in SITE_ALLOW if p.endswith("/"))):
            return self._send(404, b"not found", "text/plain")
        fp = os.path.normpath(os.path.join(SITE, rel))
        if not fp.startswith(os.path.normpath(SITE)) or not os.path.isfile(fp):
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        with open(fp, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


DESKTOP_PORT = 48121     # 固定連接埠：網址不變，視窗內的設定（教學看過、練習進度）才會保留


def serve(port=0):
    if port is None:
        try:
            srv = Server(("127.0.0.1", DESKTOP_PORT), Handler)
        except OSError:
            srv = Server(("127.0.0.1", 0), Handler)
    else:
        srv = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def start_database(st=None, watch=True):
    """啟動內建資料庫並建表；接著啟動輸入小程序、剪貼簿監看、IP 直連（在背景執行緒呼叫）。"""
    from .database import DB
    from .dbserver import LocalDatabaseServer
    from .settings import Settings
    try:
        st = st or Settings.load()
        STATE["st"] = st
        if st.mode == "embedded":
            srv = LocalDatabaseServer(st)
            STATE["dbserver"] = srv
            srv.start()
            st.save()
        db = DB(st)
        db.prepare()
        STATE["db"] = db
        Base(db).cleanup()
        if not os.environ.get("KM_NO_INPUT"):
            STATE["input"] = InputBridge(on_input)
            STATE["input"].start()
        STATE["ready"] = True
        apply_machine()
        db.close()
        if watch and SUPPORTED:
            STATE["watcher"] = _clip().Watcher(on_clipboard)
            STATE["watcher"].start()
    except Exception as e:
        traceback.print_exc()
        STATE["error"] = "資料庫啟動失敗：%s" % e


def stop_database():
    """關閉程式：先放開滑鼠鍵盤，再停監看、直連、資料庫。"""
    for k, f in (("input", "stop"), ("watcher", "stop"), ("cap", "stop"), ("direct", "shutdown"), ("dbserver", "stop")):
        x = STATE.get(k)
        STATE[k] = None
        if x:
            try:
                getattr(x, f)()
            except Exception:
                traceback.print_exc()
