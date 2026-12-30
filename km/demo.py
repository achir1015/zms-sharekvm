"""虛擬範例：練習帳號、虛擬裝置的使用與傳送紀錄（可一鍵清除）。真正可操作的虛擬電腦在畫面的「練習場」。"""
from . import passwords
from .seed import ROLES

USERS = [("demo_user", "範例小美", "一般使用者", "行政部"), ("demo_boss", "範例主任", "主管", "資訊室")]
PW = "demo123"
USAGE = [("kvm", "虛擬 MacBook Pro", 1260, 1), ("kvm", "虛擬 Windows 桌機", 2840, 1), ("view", "虛擬 iPad", 420, 2), ("kvm", "虛擬 MacBook Pro", 3300, 2),
         ("kvm", "虛擬 Windows 桌機", 960, 3), ("view", "虛擬 Windows 桌機", 1500, 4), ("kvm", "虛擬 MacBook Pro", 610, 5)]
FILES = [("out", "虛擬 MacBook Pro", "file", "會議簡報.pptx", 4_812_300), ("in", "虛擬 Windows 桌機", "file", "報價單.xlsx", 88_400),
         ("out", "虛擬 MacBook Pro", "image", "螢幕截圖", 642_000), ("in", "虛擬 iPad", "text", "文字 36 字", 108),
         ("out", "虛擬 Windows 桌機", "file", "活動照片（共 24 個檔案）", 96_300_000)]


def make(a):
    clear(a)
    db = a.db
    for uid, name, role, dept in USERS:
        if db.value("SELECT 1 FROM sys_user WHERE uid=%s", (uid,)):
            continue
        db.exec("INSERT INTO sys_user (uid, name, pw_hash, role, dept, demo) VALUES (%s,%s,%s,%s,%s,1)", (uid, name, passwords.make(PW), role, dept))
        a._write_perms(uid, ROLES[role])
    for kind, name, sec, day in USAGE:
        db.exec("INSERT INTO km_usage (uid, kind, name, seconds, at, demo) VALUES (%s,%s,%s,%s, NOW() - INTERVAL %s DAY, 1)", (a.uid, kind, name, sec, day))
    for i, (d, peer, kind, name, size) in enumerate(FILES):
        db.exec("INSERT INTO km_transfer (uid, dir, peer, kind, name, size, at, demo) VALUES (%s,%s,%s,%s,%s,%s, NOW() - INTERVAL %s HOUR, 1)",
                (a.uid, d, peer, kind, name, size, i * 7 + 1))
    a.log("demo_make")
    return dict(users=[u[0] for u in USERS], password=PW, usage=len(USAGE), files=len(FILES))


def clear(a):
    db = a.db
    n = 0
    for t in ("km_usage", "km_transfer", "km_device"):
        n += db.exec("DELETE FROM %s WHERE demo=1" % t) or 0
    for r in db.rows("SELECT uid FROM sys_user WHERE demo=1"):
        if r["uid"] != a.uid:
            db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (r["uid"],))
            db.exec("DELETE FROM sys_user WHERE uid=%s", (r["uid"],))
    return dict(rows=n)
