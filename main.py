"""資料助秘共用鍵盤滑鼠螢幕工具 — 電腦版程式進入點。

桌面版：python main.py（開一個視窗；縮小時繼續共用；關閉視窗時掛勾、連線、資料庫一起停止）
        python main.py --min（開機自動啟動用：縮小啟動）
網頁測試：python main.py --web 9051（只開本機伺服器，用瀏覽器開 http://127.0.0.1:9051/?k=dev）
輸入小程序：main.py --inputd 連接埠 驗證碼（由主程式自動啟動，不必自己開）
"""
import json
import os
import sys
import threading

if "--inputd" in sys.argv:                 # 輸入小程序：不載入其他東西，啟動快、佔用少
    _i = sys.argv.index("--inputd")
    if sys.platform == "darwin":
        from km.inputd_mac import main as _inputd
    else:
        from km.inputd import main as _inputd
    _inputd(sys.argv[_i + 1], sys.argv[_i + 2])
    os._exit(0)

if not os.environ.get("SSL_CERT_FILE"):
    try:
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()
    except Exception:
        pass

# 視窗縮小或被擋住時，WebView 預設會把網頁的計時器放慢（每分鐘才跑一次），互傳會變得很慢 → 關掉
os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                      "--disable-background-timer-throttling --disable-renderer-backgrounding "
                      "--disable-backgrounding-occluded-windows "
                      # 看畫面：這個視窗只會開本機的程式畫面，擷取螢幕不必每次跳出選擇視窗（要不要讓別台看，由「裝置權限」決定）
                      "--use-fake-ui-for-media-stream "
                      # 跨網段：連線候選要用真實 IP，不要用只在同一網段有效的 .local 名稱
                      "--disable-features=WebRtcHideLocalIpsWithMdns")


def _log_to_file():
    """打包版沒有主控台：錯誤寫到資料夾裡的 app.log。"""
    if getattr(sys, "frozen", False):
        from km.settings import data_dir
        p = os.path.join(data_dir(), "app.log")
        try:
            if os.path.getsize(p) > 5 * 1024 * 1024:
                os.replace(p, p + ".old")
        except OSError:
            pass
        f = open(p, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f


FILE_TYPES = {
    "any": ("所有檔案 (*.*)",),
    "backup": ("資料庫備份 (*.sql.gz;*.sql)", "所有檔案 (*.*)"),
    "image": ("圖片 (*.png;*.jpg;*.jpeg;*.gif;*.webp;*.bmp)", "所有檔案 (*.*)"),
}


class NativeApi:
    """電腦功能（選檔、在檔案總管顯示、開網頁、視窗控制）。由伺服器呼叫，不直接給網頁。"""

    def __init__(self):
        self._window = None

    def pick_files(self, kind="any", multiple=True):
        import webview
        r = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=multiple,
                                            file_types=FILE_TYPES.get(kind, FILE_TYPES["any"]))
        return list(r or [])

    def pick_folder(self, start=""):
        import webview
        r = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=start or "")
        return r[0] if r else ""

    def reveal(self, path):
        import subprocess
        if os.name == "nt":
            if os.path.isfile(path):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            elif os.path.isdir(path):
                os.startfile(path)
        elif os.path.exists(path):
            subprocess.Popen(["open", "-R", path])
        return True

    def open_url(self, url):
        import webbrowser
        if str(url).startswith(("https://", "http://")):
            webbrowser.open(url)
        return True

    def set_fullscreen(self, on):
        w = self._window
        if bool(getattr(w, "fullscreen", False)) != bool(on):
            w.toggle_fullscreen()
        return True

    def minimize(self):
        try:
            self._window.minimize()
        except Exception:
            pass
        return True

    def show(self):
        """Mac：已經開著時又從 Finder 或 Dock 打開 → 把視窗叫回來。"""
        from AppKit import NSApplication
        from PyObjCTools import AppHelper

        def run():
            app = NSApplication.sharedApplication()
            for w in app.windows():
                if w.isMiniaturized():
                    w.deminiaturize_(None)
            app.activateIgnoringOtherApps_(True)
        AppHelper.callAfter(run)
        return True

    def on_top(self, on):
        try:
            self._window.on_top = bool(on)
        except Exception:
            pass
        return True

    def user_eval(self, js):
        """以「使用者按過」的身分執行畫面程式：別台要看畫面時，瀏覽器規定要有使用者動作才能擷取螢幕。"""
        form = self._window.native
        from System import Func, Type

        def _run():
            form.browser.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
                "Runtime.evaluate", json.dumps(dict(expression=js, userGesture=True)))
        form.Invoke(Func[Type](_run))
        return True


def _mac_webview(win):
    """Mac：視窗縮小或被擋住時，連線引擎仍要全速執行（系統預設會讓背景網頁變慢、讓程式打盹）。"""
    from Foundation import NSProcessInfo
    from PyObjCTools import AppHelper
    _mac_webview.keep = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(0x00FFFFFF & ~(1 << 20), "共用鍵盤滑鼠連線中")

    def run():
        try:
            from webview.platforms.cocoa import BrowserView
            wv = BrowserView.instances[win.uid].webview
            p = wv.configuration().preferences()
            for name, v in (("_setICECandidateFilteringEnabled_", False),          # 跨網段：連線候選用真實 IP
                            ("_setHiddenPageDOMTimerThrottlingEnabled_", False), ("_setHiddenPageDOMTimerThrottlingAutoIncreases_", False),
                            ("_setPageVisibilityBasedProcessSuppressionEnabled_", False), ("setInactiveSchedulingPolicy_", 2)):
                if p.respondsToSelector_(name.replace("_", ":") if not name.startswith("_") else "_" + name[1:].replace("_", ":")):
                    getattr(p, name)(v)
            if wv.respondsToSelector_("_setWindowOcclusionDetectionEnabled:"):
                wv._setWindowOcclusionDetectionEnabled_(False)
        except Exception as e:
            print("mac webview:", e, flush=True)
    AppHelper.callAfter(run)


def import_store_data():
    """Store 版第一次開啟：複製一般安裝版的資料。失敗就說明原因並結束，不建立空白資料。"""
    from km import APP_NAME
    from km.settings import import_legacy, store_family
    if not store_family():
        return
    try:
        import_legacy()
    except Exception as e:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "無法帶入原本版本的資料：\n%s\n\n原本的資料沒有更動。" % e, APP_NAME, 0x30)
        sys.exit(1)


def run_web(port):
    os.environ.setdefault("KM_KEY", "dev")
    from km import server
    import_store_data()
    server.KEY = os.environ["KM_KEY"]
    threading.Thread(target=server.start_database, kwargs=dict(watch=bool(os.environ.get("KM_WATCH"))),
                     daemon=True).start()
    srv = server.serve(port)
    print("http://127.0.0.1:%d/?k=%s" % (srv.server_address[1], server.KEY), flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop_database()


def run_desktop():
    from km import APP_NAME, single
    if not single.acquire(wait=10.0):
        single.activate_existing()
        sys.exit(0)
    import_store_data()
    _log_to_file()
    from km.settings import store_family
    if os.name == "nt" and not store_family():          # Store 版由套件決定工作列的識別
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ZMS.ShareKVM")
        except Exception:
            pass
    if sys.platform == "darwin":
        from km import cap_mac, clip_mac  # noqa: F401  （先在主執行緒載入，避免兩個執行緒同時載入系統功能）
    import webview
    from km import server
    from km.settings import data_dir
    api = NativeApi()

    threading.Thread(target=server.start_database, daemon=True).start()
    srv = server.serve(None)
    url = "http://127.0.0.1:%d/?k=%s" % (srv.server_address[1], server.KEY)
    win = webview.create_window(APP_NAME, url, width=1360, height=860, min_size=(960, 620), minimized="--min" in sys.argv,
                                background_color="#f4f8fd", text_select=True)
    api._window = win
    server.STATE["native"] = api
    server.STATE["quit"] = lambda: win.destroy()

    def on_closed():
        srv.shutdown()
        server.stop_database()

    win.events.closed += on_closed
    if sys.platform == "darwin":
        win.events.before_load += lambda *a: _mac_webview(win)

        def park(*a):
            from PyObjCTools import AppHelper
            from km import park_mac
            from webview.platforms.cocoa import BrowserView
            v = BrowserView.instances[win.uid]
            AppHelper.callAfter(lambda: park_mac.attach(v.window, v.webview))
        win.events.loaded += park
    webview.start(gui="edgechromium" if os.name == "nt" else None, private_mode=False,
                  storage_path=os.path.join(data_dir(), "webview"), debug=bool(os.environ.get("KM_DEBUG")))
    server.stop_database()
    os._exit(0)


if __name__ == "__main__":
    if "--web" in sys.argv:
        i = sys.argv.index("--web")
        run_web(int(sys.argv[i + 1]) if len(sys.argv) > i + 1 else 9051)
    else:
        run_desktop()
