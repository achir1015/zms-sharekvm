"""從原始碼更新到 GitHub 最新發布版（給裝不了安裝檔的電腦用）。

步驟：查新版 → 詢問 → 正常關閉程式 → 備份 data → 切換原始碼 →（需要時）更新套件 → 檢查 → 重新開啟。
任何一步失敗就換回原本的版本；不會強制結束程式，也不會刪除備份。
用法：.venv\\Scripts\\python tools\\update_local.py [--check 只查詢] [--yes 不詢問] [--no-launch 不開啟程式]
"""
import ctypes
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from km import APP_NAME, APP_VERSION, single  # noqa: E402
from km.dbserver import LocalDatabaseServer  # noqa: E402
from km.settings import Settings, data_dir  # noqa: E402

REPO = "achir1015/zms-sharekvm"
BACKUP = HERE + "-backup"
PY = sys.executable
ENV = dict(os.environ, PYTHONUTF8="1")


class Stop(Exception):
    pass


def git(*a):
    r = subprocess.run(["git", "-C", HERE, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise Stop("git %s 失敗：%s" % (a[0], (r.stderr or r.stdout).strip()))
    return r.stdout.strip()


def ver(s):
    return tuple(int(x) for x in s.lstrip("v").split("."))


def latest_tag():
    import certifi
    req = urllib.request.Request("https://api.github.com/repos/%s/releases/latest" % REPO,
                                 headers={"User-Agent": "zms-update-local", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=ssl.create_default_context(cafile=certifi.where())) as r:
            tag = json.load(r)["tag_name"]
    except Exception as e:
        raise Stop("無法查詢新版本，請確認網路：%s" % e)
    if not re.fullmatch(r"v\d+(\.\d+)+", tag):
        raise Stop("看不懂的版本名稱：%r" % tag)
    return tag


def runtime_reqs(text):
    """執行時需要的套件（打包工具、Mac 專用的不裝）。"""
    out = []
    for x in text.splitlines():
        x = x.split("#")[0].strip()
        if x and "darwin" not in x and not x.lower().startswith("pyinstaller"):
            out.append(x)
    return sorted(out)


def install(reqs):
    subprocess.run([PY, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--only-binary", ":all:",
                    "--no-binary", "proxy_tools", *reqs], check=True, env=ENV)


def close_app():
    """拿到程式的鎖＝程式沒在執行。拿不到就送出「關閉視窗」，等它自己結束。"""
    if not single.acquire(wait=0):
        print("正在關閉程式…", flush=True)
        u = ctypes.windll.user32
        u.FindWindowW.restype = ctypes.c_void_p
        hwnd = u.FindWindowW(None, APP_NAME)
        if hwnd:
            u.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)      # WM_CLOSE
        if not single.acquire(wait=60):
            raise Stop("程式沒有在 60 秒內關閉。請手動關閉視窗後再執行一次更新。")
    for _ in range(10):
        if not LocalDatabaseServer(Settings.load())._our_datadir_running():
            return
        time.sleep(1)
    raise Stop("資料庫還在執行，為避免備份不完整已停止。請重新開啟程式、正常關閉後再試。")


def backup():
    dst = os.path.join(BACKUP, "data-%s-%s" % (APP_VERSION, time.strftime("%Y%m%d-%H%M%S")))
    shutil.copytree(data_dir(), dst, ignore=shutil.ignore_patterns("webview", "instance.lock"))
    print("資料已備份：" + dst, flush=True)
    return dst


def move_aside(tag, dst):
    """自己放進來、沒有進 git 的檔案，如果新版本也有同名檔案，git 會拒絕切換 → 先移到備份資料夾。"""
    mine = set(git("ls-files", "--others", "--exclude-standard", "-z").split("\0")) - {""}
    moved = []
    for name in sorted(mine & set(git("ls-tree", "-r", "--name-only", "-z", tag).split("\0"))):
        keep = os.path.join(dst, "replaced", name)
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        shutil.move(os.path.join(HERE, name), keep)
        moved.append((name, keep))
    return moved


def verify(tag):
    r = subprocess.run([PY, "-c", "import km; from km import server, inputd, clip_win, cap_win; print(km.APP_VERSION)"],
                       cwd=HERE, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or r.stdout.strip() != tag.lstrip("v"):
        raise Stop("新版本無法載入：%s" % (r.stderr or r.stdout).strip()[-600:])
    t = os.path.join(HERE, "tools", "test_switcher.py")
    if os.path.isfile(t):
        r = subprocess.run([PY, t], cwd=HERE, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise Stop("新版本測試沒有通過：%s" % (r.stdout + r.stderr).strip()[-600:])


def launch():
    if single._handle:
        single._handle.close()              # 放開鎖，程式才能開啟
        single._handle = None
    subprocess.Popen([os.path.join(os.path.dirname(PY), "pythonw.exe"), os.path.join(HERE, "main.py")], cwd=HERE,
                     creationflags=0x00000008 | 0x00000200, close_fds=True)


def main():
    print("%s\n目前版本：%s" % (APP_NAME, APP_VERSION), flush=True)
    tag = latest_tag()
    print("最新版本：%s" % tag.lstrip("v"), flush=True)
    if ver(tag) <= ver(APP_VERSION):
        print("已經是最新版，不需要更新。")
        return
    if "--check" in sys.argv:
        return
    if git("status", "--porcelain", "--untracked-files=no"):
        raise Stop("原始碼有修改過的檔案，為避免覆蓋已停止。")
    if "--yes" not in sys.argv:
        print("\n更新時會關閉程式，共用鍵盤滑鼠與傳檔會中斷約一分鐘。")
        if input("要更新嗎？輸入 Y 後按 Enter：").strip().lower() != "y":
            print("已取消，沒有變更。")
            return
    git("fetch", "-q", "--depth", "1", "origin", "refs/tags/%s:refs/tags/%s" % (tag, tag))
    old = git("rev-parse", "HEAD")
    old_reqs = runtime_reqs(git("show", "HEAD:requirements.txt"))
    new_reqs = runtime_reqs(git("show", tag + ":requirements.txt"))
    close_app()
    changed, moved = False, []
    try:
        dst = backup()
        print("正在更新…", flush=True)
        moved = move_aside(tag, dst)
        git("checkout", "-q", tag)
        if new_reqs != old_reqs:
            changed = True
            install(new_reqs)
        verify(tag)
    except BaseException as e:
        print("更新失敗，正在換回 %s…" % APP_VERSION, flush=True)
        git("checkout", "-q", old)
        for name, keep in moved:
            shutil.copy2(keep, os.path.join(HERE, name))
        if changed:
            install(old_reqs)
        if "--no-launch" not in sys.argv:
            launch()
        raise Stop("已換回 %s。原因：%s" % (APP_VERSION, e))
    print("已更新到 %s。" % tag.lstrip("v"), flush=True)
    if "--no-launch" not in sys.argv:
        launch()
        print("程式正在開啟，約 10 秒後就緒。")


if __name__ == "__main__":
    code = 0
    try:
        main()
    except Stop as e:
        print("\n" + str(e))
        code = 1
    except KeyboardInterrupt:
        print("\n已中斷。")
        code = 1
    except Exception as e:
        print("\n發生錯誤：%r" % e)
        code = 1
    if "--yes" not in sys.argv and "--check" not in sys.argv:
        input("\n按 Enter 關閉視窗…")
    sys.exit(code)
