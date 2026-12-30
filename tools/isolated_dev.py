"""開發用：在獨立的視窗站執行開發伺服器 → 有自己的剪貼簿，同一台電腦就能測兩台互傳剪貼簿，也不會動到使用者的剪貼簿。
用法：python tools/isolated_dev.py 連接埠 資料夾 [fake]
測試控制：在資料夾放 clip-cmd.json（{"set": "text|image|file", "v": 內容或路徑} 模擬使用者複製；{"read": true} 讀出剪貼簿），結果寫到 clip-out.json
"""
import ctypes
import hashlib
import json
import os
import runpy
import sys
import threading
import time

u = ctypes.WinDLL("user32", use_last_error=True)
for f in ("CreateWindowStationW", "CreateDesktopW"):
    getattr(u, f).restype = ctypes.c_void_p
u.SetProcessWindowStation.argtypes = [ctypes.c_void_p]
u.SetThreadDesktop.argtypes = [ctypes.c_void_p]
ws = u.CreateWindowStationW(None, 0, 0x37F, None)
if not ws or not u.SetProcessWindowStation(ws):
    raise SystemExit("建立視窗站失敗 %d" % ctypes.get_last_error())
dk = u.CreateDesktopW("Default", None, None, 0, 0x1FF, None)
if not dk or not u.SetThreadDesktop(dk):
    raise SystemExit("建立桌面失敗 %d" % ctypes.get_last_error())
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.update(KM_DATA_DIR=os.path.join(HERE, "data", sys.argv[2]), KM_NO_INPUT="1", KM_WATCH="1")


def control():
    from km import clip_win as c
    cmd, out = (os.path.join(os.environ["KM_DATA_DIR"], n) for n in ("clip-cmd.json", "clip-out.json"))
    while True:
        time.sleep(0.1)
        if not os.path.isfile(cmd):
            continue
        time.sleep(0.05)
        with open(cmd, encoding="utf-8") as f:
            o = json.load(f)
        os.remove(cmd)
        if o.get("set"):
            v = o["v"]
            if o["set"] == "text":
                c.write_text(v)
            elif o["set"] == "image":
                with open(v, "rb") as f:
                    c.write_image(f.read())
            else:
                c.write_files(v)
            c._last_written.update(hash="", seq=-1)          # 當作使用者自己複製的
        r = c.read() or {}
        if r.get("image"):
            r["image"] = [len(r["image"]), hashlib.sha256(r["image"]).hexdigest()]
        with open(out, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, default=str)


def fake():
    """第二台：Windows 不讓一般使用者建立兩個獨立的視窗站，所以用記憶體模擬剪貼簿（監看與防迴圈仍走真的程式）。"""
    from km import clip_win as c
    m = {"seq": 1, "r": {}}

    def put(kind, key, v, h):
        m.update(seq=m["seq"] + 1, r={"kind": kind, key: v, "app": "模擬"})
        c._last_written.update(hash=h, at=time.time(), seq=m["seq"])
    c.seq = lambda: m["seq"]
    c.read = lambda: dict(m["r"])
    c.write_text = lambda t: put("text", "text", t, c.content_hash("text", t))
    c.write_image = lambda b: put("image", "image", b, c.content_hash("image", b))
    c.write_files = lambda p: put("file", "files", list(p), c.content_hash("file", list(p)))


sys.path.insert(0, HERE)
if "fake" in sys.argv:
    fake()
threading.Thread(target=control, daemon=True).start()
sys.argv = [os.path.join(HERE, "tools", "dev_server.py"), sys.argv[1]]
runpy.run_path(sys.argv[0], run_name="__main__")
