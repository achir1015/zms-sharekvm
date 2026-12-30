"""傳檔：送出（把選到的檔案、資料夾展開成清單）與收檔（邊收邊寫，收完才改成正式檔名）。"""
import os
import secrets
import shutil
import threading
import time
import unicodedata

from .core import BizError, safe_name, safe_rel

OUT = {}            # 代號 → dict(path, size)：只有登記過的檔案才讀得到，網頁不能任意讀電腦上的檔案
INB = {}            # 收檔批次
LOCK = threading.Lock()
MAX_FILES = 5000


def prepare(paths, max_mb=2048):
    """展開檔案與資料夾 → {files:[{id, rel, size}], total}"""
    files, total = [], 0
    for p in paths:
        p = os.path.abspath(p)
        if os.path.isfile(p):
            todo = [(p, os.path.basename(p))]
        elif os.path.isdir(p):
            base = os.path.basename(p.rstrip("\\/")) or "資料夾"
            todo = [(os.path.join(r, n), base + "/" + os.path.relpath(os.path.join(r, n), p).replace("\\", "/"))
                    for r, _, ns in os.walk(p) for n in ns]
        else:
            raise BizError("找不到檔案：%s" % p)
        for fp, rel in todo:
            try:
                size = os.path.getsize(fp)
            except OSError:
                continue
            total += size
            files.append(dict(path=fp, rel=unicodedata.normalize("NFC", rel), size=size))     # Mac 的檔名可能把字母和符號拆開，合回來
            if len(files) > MAX_FILES:
                raise BizError("一次最多傳 %d 個檔案，請先壓縮成 ZIP" % MAX_FILES)
    if not files:
        raise BizError("沒有可以傳的檔案")
    if total > max_mb * 1024 * 1024:
        raise BizError("總大小超過上限 %d MB（可在系統的公司設定調整）" % max_mb)
    out = []
    with LOCK:
        for f in files:
            fid = secrets.token_urlsafe(12)
            OUT[fid] = dict(path=f["path"], size=f["size"], at=time.time())
            out.append(dict(id=fid, rel=f["rel"], size=f["size"]))
        for k in [k for k, v in OUT.items() if time.time() - v["at"] > 86400]:
            del OUT[k]
    return dict(files=out, total=total)


def read(fid, off, n):
    f = OUT.get(fid)
    if not f:
        raise BizError("檔案已不在傳送清單")
    f["at"] = time.time()
    with open(f["path"], "rb") as fh:
        fh.seek(off)
        return fh.read(min(n, 4 * 1024 * 1024))


def _free(base, rel):
    """同名就加 (2)、(3)…，不覆蓋使用者的檔案。"""
    p = os.path.join(base, *rel.split("/"))
    stem, ext = os.path.splitext(p)
    i = 2
    while os.path.exists(p) or os.path.exists(p + ".part"):
        p = "%s (%d)%s" % (stem, i, ext)
        i += 1
    return p


CLIP_DAYS = 3


def clip_dir(root):
    """別台「複製檔案」同步過來的檔案：放在資料資料夾的暫存區（不塞滿收檔資料夾、檔名也保持原樣），三天後自動清掉。"""
    top = os.path.join(root, "clipfiles")
    os.makedirs(top, exist_ok=True)
    for n in os.listdir(top):
        p = os.path.join(top, n)
        if n.isdigit() and os.path.isdir(p) and time.time() - os.path.getmtime(p) > CLIP_DAYS * 86400:
            shutil.rmtree(p, ignore_errors=True)
    p = os.path.join(top, str(time.time_ns()))
    os.makedirs(p)
    return p


def begin(base, files, peer, clip=False, max_mb=2048):
    files = [dict(rel=safe_rel(f.get("rel")), size=max(0, int(f.get("size") or 0))) for f in files][:MAX_FILES]
    total = sum(f["size"] for f in files)
    if not files:
        raise BizError("沒有檔案")
    if total > max_mb * 1024 * 1024:
        raise BizError("超過這台電腦設定的收檔上限 %d MB" % max_mb)
    if shutil.disk_usage(base).free < total + 200 * 1024 * 1024:
        raise BizError("這台電腦的磁碟空間不足")
    # 資料夾：第一層有同名就整個換名字，裡面的檔案才不會混在一起
    tops = {}
    for f in files:
        if "/" in f["rel"]:
            top, rest = f["rel"].split("/", 1)
            if top not in tops:
                tops[top] = os.path.basename(_free(base, top))
            f["rel"] = tops[top] + "/" + rest
    rid = secrets.token_urlsafe(12)
    for f in files:
        f["path"] = _free(base, f["rel"])
        os.makedirs(os.path.dirname(f["path"]), exist_ok=True)
        open(f["path"] + ".part", "wb").close()
        f["got"] = 0
    INB[rid] = dict(base=base, files=files, peer=safe_name(peer, "其他裝置"), clip=clip, total=total, at=time.time())
    return rid


def write(rid, idx, off, data):
    b = INB.get(rid)
    if not b or not 0 <= idx < len(b["files"]):
        raise BizError("這次傳送已取消")
    f = b["files"][idx]
    if off != f["got"] or off + len(data) > f["size"]:
        raise BizError("資料順序不正確")
    with open(f["path"] + ".part", "ab") as fh:
        fh.write(data)
    f["got"] += len(data)
    return f["got"]


def finish(rid):
    """全部收完：檢查大小 → 改成正式檔名；回傳 (第一層路徑清單, 批次資料)。"""
    b = INB.pop(rid, None)
    if not b:
        raise BizError("這次傳送已取消")
    bad = [f for f in b["files"] if f["got"] != f["size"]]
    if bad:
        _drop(b)
        raise BizError("有 %d 個檔案沒有收完整，已放棄" % len(bad))
    tops = []
    for f in b["files"]:
        os.replace(f["path"] + ".part", f["path"])
        rel = os.path.relpath(f["path"], b["base"])
        t = os.path.join(b["base"], rel.split(os.sep)[0])
        if t not in tops:
            tops.append(t)
    return tops, b


def _drop(b):
    for f in b["files"]:
        try:
            os.remove(f["path"] + ".part")
        except OSError:
            pass
    for d in sorted({os.path.dirname(f["path"]) for f in b["files"]}, key=len, reverse=True):
        if os.path.normcase(d) != os.path.normcase(b["base"]):
            try:
                os.rmdir(d)                       # 只刪空資料夾
            except OSError:
                pass


def cancel(rid):
    b = INB.pop(rid, None)
    if b:
        _drop(b)
    return b
