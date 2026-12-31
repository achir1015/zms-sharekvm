"""一鍵建置 Windows 安裝檔：
1. 檢查內附的 MariaDB（packaging/mariadb，不進 git，從其他資料助秘系統複製）
2. 產生圖示（不存在才產生）；網頁檔案複製到 build/site（和線上版同一份）
3. PyInstaller 打包到 dist/ZMSShareKVM
4. Inno Setup 產生 dist-installer/ZMSShareKVM-Setup-<版本>.exe

用法：.venv\\Scripts\\python tools\\build_windows.py
分段（自動建置要在兩段之間簽章）：--pack 只做 1～3、--installer 只做 4
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from km import APP_ID, APP_NAME, APP_VERSION, AUTHOR  # noqa: E402

ISCC = [os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe"]
PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
if not os.path.isfile(PY):
    PY = sys.executable                 # GitHub Actions：直接用目前的 Python
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
SITE_ITEMS = ["index.html", "manifest.webmanifest", "favicon.ico", "version.json", "css", "js", "icons",
              "assets"]


def check_versions():
    """km/__init__.py、js/version.js、version.json、sw.js 的版本要一致（避免發佈後線上版、電腦版互相提示更新）。"""
    import json
    import re
    js = re.search(r"KM_VERSION = '([\d.]+)'", open(os.path.join(HERE, "js", "version.js"), encoding="utf-8").read()).group(1)
    vj = json.load(open(os.path.join(HERE, "version.json"), encoding="utf-8"))["version"]
    sw = re.search(r"CACHE = 'km-([\d.]+)'", open(os.path.join(HERE, "sw.js"), encoding="utf-8").read()).group(1)
    if not (APP_VERSION == js == vj == sw):
        raise SystemExit("版本號不一致：km=%s js=%s version.json=%s sw.js=%s" % (APP_VERSION, js, vj, sw))


def make_site(site):
    """把網頁（和線上版同一份）複製到 site 資料夾：電腦版打包、手機版 App 都用這份。"""
    if not os.path.isdir(os.path.join(HERE, "assets", "voice")):
        print("提醒：還沒有語音教學的真人語音（tools/make_voice.py），教學會只顯示文字")
    shutil.rmtree(site, ignore_errors=True)
    os.makedirs(site)
    for item in SITE_ITEMS:
        src = os.path.join(HERE, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(site, item), ignore=shutil.ignore_patterns("manifest.json", "*.map"))
        elif os.path.isfile(src):
            shutil.copy2(src, site)
    return site


def prepare():
    check_versions()
    if not os.path.isfile(os.path.join(HERE, "packaging", "mariadb", "bin", "mariadbd.exe")):
        raise SystemExit("缺少 packaging/mariadb：先執行 tools/fetch_mariadb.py 從官方網站取得")
    if not os.path.isfile(os.path.join(HERE, "packaging", "icon.ico")):
        subprocess.run([PY, "tools/make_icon.py"], cwd=HERE, check=True, env=ENV)
    make_site(os.path.join(HERE, "build", "site"))
    v = APP_VERSION.split(".") + ["0"] * 4
    nums = ", ".join(v[:4])
    vi = f"""VSVersionInfo(ffi=FixedFileInfo(filevers=({nums}), prodvers=({nums})),
  kids=[StringFileInfo([StringTable('040404B0', [StringStruct('CompanyName', '{AUTHOR}'),
  StringStruct('FileDescription', '{APP_NAME}'), StringStruct('FileVersion', '{APP_VERSION}'),
  StringStruct('ProductName', '{APP_NAME}'), StringStruct('ProductVersion', '{APP_VERSION}'),
  StringStruct('LegalCopyright', '© 2026 {AUTHOR}')])]), VarFileInfo([VarStruct('Translation', [1028, 1200])])])"""
    with open(os.path.join(HERE, "build", "version.txt"), "w", encoding="utf-8") as f:
        f.write(vi)


def pack():
    shutil.rmtree(os.path.join(HERE, "dist"), ignore_errors=True)
    cmd = [PY, "-m", "PyInstaller", os.path.join(HERE, "main.py"), "--noconfirm", "--clean", "--onedir", "--windowed",
           "--name", APP_ID, "--icon", os.path.join(HERE, "packaging", "icon.ico"), "--distpath", "dist", "--workpath", "build/pyi",
           "--specpath", "build", "--version-file", os.path.join(HERE, "build", "version.txt"),
           "--add-data", os.path.join(HERE, "build", "site") + ";site",
           "--exclude-module", "tkinter", "--exclude-module", "test",
           "--hidden-import", "pymysql", "--hidden-import", "certifi",
           "--collect-all", "webview", "--collect-all", "clr_loader", "--collect-all", "pythonnet",
           "--hidden-import", "PIL.JpegImagePlugin", "--hidden-import", "PIL.PngImagePlugin", "--hidden-import", "PIL.BmpImagePlugin",
           "--hidden-import", "cryptography"]
    subprocess.run(cmd, cwd=HERE, check=True, env=ENV)


def find_iscc():
    """先看常見位置，再查登錄檔（Inno Setup 可能裝在別的磁碟）。"""
    import winreg
    found = list(ISCC)
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for flag in (0, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1", 0, winreg.KEY_READ | flag) as k:
                    found.append(os.path.join(winreg.QueryValueEx(k, "InstallLocation")[0], "ISCC.exe"))
            except OSError:
                pass
    return next((p for p in found if os.path.isfile(p)), None)


def installer():
    iscc = find_iscc()
    if not iscc:
        raise SystemExit("找不到 Inno Setup 6（ISCC.exe）")
    tmp = tempfile.mkdtemp(prefix="zmssharekvm-iss-")     # 先編譯到暫存資料夾：直接寫常被防毒鎖檔
    subprocess.run([iscc, "/DAppVer=" + APP_VERSION, "/O" + tmp, os.path.join(HERE, "packaging", "installer.iss")],
                   check=True)
    name = "%s-Setup-%s.exe" % (APP_ID, APP_VERSION)
    out = os.path.join(HERE, "dist-installer", name)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.move(os.path.join(tmp, name), out)
    shutil.rmtree(tmp, ignore_errors=True)
    sha = hashlib.sha256(open(out, "rb").read()).hexdigest()
    print("完成：%s（%.1f MB）\nSHA256 %s" % (out, os.path.getsize(out) / 1e6, sha))


if __name__ == "__main__":
    only = sys.argv[1:]
    if "--installer" not in only:
        prepare()
        pack()
    if "--pack" not in only:
        installer()
