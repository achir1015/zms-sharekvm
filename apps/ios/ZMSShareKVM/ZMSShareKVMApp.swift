import AVFoundation
import QuickLook
import SwiftUI
import UIKit
import UniformTypeIdentifiers
import WebKit

/// 資料助秘共用鍵盤滑鼠螢幕工具 — iPhone／iPad 版
/// WKWebView 開啟 App 內建的網頁（和線上版同一份程式），由 LocalServer 在 127.0.0.1 提供。
/// App 比網頁多做到的：直接讀寫剪貼簿、電腦傳來的檔案寫進「檔案」App、從其他 App 分享檔案過來、
/// 操作電腦時螢幕不變暗、全螢幕隱藏狀態列、按右鍵時震一下。
@main
struct ZMSShareKVMApp: App {
    @Environment(\.scenePhase) private var phase
    @ObservedObject private var ui = Ui.shared

    init() {
        LocalServer.shared.start()
        // 語音教學：靜音開關打開時也要聽得到
        try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .default, options: [.mixWithOthers])
        try? AVAudioSession.sharedInstance().setActive(true)
        LocalServer.shared.onSaved = { url in Web.shared.share(url) }
    }

    var body: some Scene {
        WindowGroup {
            WebContainer()
                .background(Color(red: 0.09, green: 0.25, blue: 0.56))
                .ignoresSafeArea()
                .statusBarHidden(ui.full)
                .persistentSystemOverlays(ui.full ? .hidden : .automatic)
                .defersSystemGestures(on: ui.full ? .all : [])       // 全螢幕操作時，靠邊滑動先給電腦畫面用
                .onOpenURL { u in if Files.shared.opened(u) { Web.shared.js("window.__zmsOpen && __zmsOpen()") } }
        }
        .onChange(of: phase) { _, p in
            if p == .active { LocalServer.shared.revive(); Web.shared.appActive() }
            if p == .background { Web.shared.keepAlive() }
        }
    }
}

final class Ui: ObservableObject {
    static let shared = Ui()
    @Published var full = false
}

struct WebContainer: UIViewRepresentable {
    func makeUIView(context: Context) -> SafeWebView { Web.shared.view }
    func updateUIView(_ v: SafeWebView, context: Context) {}
}

/// 把瀏海／動態島／底部橫條的安全區域直接告訴網頁（CSS 變數 --sa-top 等），旋轉時也會更新
final class SafeWebView: WKWebView {
    override func safeAreaInsetsDidChange() { super.safeAreaInsetsDidChange(); pushSafeArea() }
    override func didMoveToWindow() { super.didMoveToWindow(); pushSafeArea() }
    /// 鍵盤上方那一條（上一個、下一個、完成）很佔位置，操作電腦用不到
    override var inputAccessoryView: UIView? { nil }
    func pushSafeArea() {
        let i = window?.safeAreaInsets ?? safeAreaInsets
        evaluateJavaScript("(function(s){s.setProperty('--sat','\(i.top)px');s.setProperty('--sab','\(i.bottom)px');})(document.documentElement.style)", completionHandler: nil)
    }
}

/// 網頁與 App 之間的橋：網頁呼叫 ZMSIOS.call(cmd, ...args)，回傳 Promise
final class Web: NSObject, WKScriptMessageHandlerWithReply, WKNavigationDelegate, WKUIDelegate, QLPreviewControllerDataSource {
    static let shared = Web()
    let view: SafeWebView

    override init() {
        let cfg = WKWebViewConfiguration()
        cfg.allowsInlineMediaPlayback = true
        cfg.mediaTypesRequiringUserActionForPlayback = []      // 語音教學一句接一句自動播放
        cfg.websiteDataStore = .default()
        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0"
        // 讓網頁知道自己在 iPhone／iPad App 裡；網頁的錯誤訊息轉到 iOS 系統記錄
        let shim = WKUserScript(source: """
            window.ZMSIOS = {
              version: '\(ver)', key: '\(LocalServer.shared.key)',
              call: function (cmd) { return window.webkit.messageHandlers.zms.postMessage({ cmd: cmd, args: Array.prototype.slice.call(arguments, 1) }); },
              openUrl: function (u) { window.webkit.messageHandlers.zms.postMessage({ cmd: 'open_url', args: [String(u)] }); return true; }
            };
            (function () {
              function send(k, a) { try { window.webkit.messageHandlers.zms.postMessage({ cmd: 'log', args: [k, Array.prototype.map.call(a, function (x) { return x && x.stack ? x.stack : String(x); }).join(' ')] }); } catch (e) {} }
              var ce = console.error.bind(console);
              console.error = function () { send('error', arguments); ce.apply(null, arguments); };
              window.addEventListener('error', function (e) { send('pageerror', [e.message + ' @' + e.filename + ':' + e.lineno]); });
              window.addEventListener('unhandledrejection', function (e) { send('rejection', [e.reason]); });
            })();
            """, injectionTime: .atDocumentStart, forMainFrameOnly: true)
        cfg.userContentController.addUserScript(shim)
        view = SafeWebView(frame: .zero, configuration: cfg)
        super.init()
        cfg.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "zms")
        view.navigationDelegate = self
        view.uiDelegate = self
        view.isOpaque = false
        view.backgroundColor = UIColor(red: 0.09, green: 0.25, blue: 0.56, alpha: 1)
        view.scrollView.backgroundColor = view.backgroundColor
        view.scrollView.bounces = false
        view.scrollView.contentInsetAdjustmentBehavior = .never
        view.allowsBackForwardNavigationGestures = false
        if #available(iOS 16.4, *) { view.isInspectable = true }
        view.load(URLRequest(url: LocalServer.shared.url))
        #if DEBUG
        testLoop()
        #endif
    }

    #if DEBUG
    /// 模擬器測試用（正式版不包含）：執行 Caches/test.js，結果寫到 Caches/test.out
    private func testLoop() {
        let dir = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0], f = dir.appendingPathComponent("test.js")
        Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { _ in
            guard let s = try? String(contentsOf: f, encoding: .utf8) else { return }
            try? FileManager.default.removeItem(at: f)
            self.view.callAsyncJavaScript(s, arguments: [:], in: nil, in: .page) { r in
                var out = ""
                switch r { case .success(let v): out = "\(v)"; case .failure(let e): out = "ERR \((e as NSError).userInfo)" }
                try? out.write(to: dir.appendingPathComponent("test.out"), atomically: true, encoding: .utf8)
            }
        }
    }
    #endif

    func js(_ s: String) { view.evaluateJavaScript(s, completionHandler: nil) }

    /// App 回到前景：通知網頁檢查連線與剪貼簿
    func appActive() { endBg(); js("window.__zmsActive && window.__zmsActive()") }

    /// 切到別的 App 時多撐一下（大約 30 秒）：只是去複製一段文字，回來不用重新連線
    private var bg = UIBackgroundTaskIdentifier.invalid
    func keepAlive() {
        guard bg == .invalid else { return }
        bg = UIApplication.shared.beginBackgroundTask { self.endBg() }
    }
    private func endBg() { if bg != .invalid { UIApplication.shared.endBackgroundTask(bg); bg = .invalid } }

    /// 匯出的檔案：開分享選單（存到檔案、LINE、Email、AirDrop…）
    func share(_ url: URL) { share([url]) }
    func share(_ urls: [URL]) {
        let vc = UIActivityViewController(activityItems: urls, applicationActivities: nil)
        if let pop = vc.popoverPresentationController {         // iPad 一定要指定位置
            pop.sourceView = view
            pop.sourceRect = CGRect(x: view.bounds.midX, y: view.bounds.midY, width: 1, height: 1)
            pop.permittedArrowDirections = []
        }
        present(vc) {}
    }

    // 網頁本身不需要鏡頭、麥克風（傳檔時選「拍照」由系統處理）
    @available(iOS 15.0, *)
    func webView(_ w: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.deny)
    }

    // 外部連結（GitHub、安裝頁、使用說明）用 Safari 開
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let u = a.request.url, u.host != "127.0.0.1", ["http", "https", "itms-services"].contains(u.scheme ?? ""), a.targetFrame?.isMainFrame != false {
            UIApplication.shared.open(u); decisionHandler(.cancel); return
        }
        decisionHandler(.allow)
    }
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures f: WKWindowFeatures) -> WKWebView? {
        if let u = a.request.url { UIApplication.shared.open(u) }
        return nil
    }

    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let ac = UIAlertController(title: nil, message: m, preferredStyle: .alert)
        ac.addAction(UIAlertAction(title: "取消", style: .cancel) { _ in completionHandler(false) })
        ac.addAction(UIAlertAction(title: "確定", style: .default) { _ in completionHandler(true) })
        present(ac) { completionHandler(false) }
    }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let ac = UIAlertController(title: nil, message: m, preferredStyle: .alert)
        ac.addAction(UIAlertAction(title: "確定", style: .default) { _ in completionHandler() })
        present(ac) { completionHandler() }
    }

    // 網頁被系統回收時（記憶體不足）自動重新載入
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { w.reload() }

    // 剛開 App 時網頁可能還沒載入成功（第一次啟動較慢）→ 載入失敗就稍等再試（最多 20 次）
    private var retries = 0
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) {
        guard retries < 20 else { return }
        retries += 1
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { w.load(URLRequest(url: LocalServer.shared.url)) }
    }
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) { retries = 0; view.pushSafeArea() }

    // ============================================================ 原生剪貼簿
    /// 只看狀態（不會跳出「允許貼上」）：變更序號、有沒有文字／圖片／網址
    private func clipInfo() -> [String: Any] {
        let pb = UIPasteboard.general
        return ["status": "ok", "count": pb.changeCount, "hasText": pb.hasStrings, "hasImage": pb.hasImages, "hasURL": pb.hasURLs]
    }

    /// 讀取剪貼簿內容（其他 App 複製的東西，iOS 會問一次「允許貼上」；到「設定 → 共用鍵鼠螢幕 → 從其他 App 貼上」選「允許」就不再問）
    private func clipRead() -> [String: Any] {
        let pb = UIPasteboard.general
        var out: [String: Any] = ["status": "ok", "count": pb.changeCount]
        if pb.hasImages, let img = pb.image, let png = img.pngData() {
            out["kind"] = "image"
            out["png"] = png.base64EncodedString()
        } else if pb.hasStrings, let s = pb.string {
            out["kind"] = "text"
            out["text"] = s
        } else if pb.hasURLs, let u = pb.url {
            out["kind"] = "text"
            out["text"] = u.absoluteString
        } else {
            out["kind"] = "none"
        }
        return out
    }

    func userContentController(_ u: WKUserContentController, didReceive m: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        guard let body = m.body as? [String: Any], let cmd = body["cmd"] as? String else { replyHandler(nil, "bad message"); return }
        let args = body["args"] as? [Any] ?? []
        let s = { (i: Int) -> String in args.count > i ? "\(args[i])" : "" }
        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0"
        switch cmd {
        case "app_info":
            replyHandler(["status": "ok", "name": "資料助秘共用鍵盤滑鼠螢幕工具", "version": ver, "platform": "ios", "model": UIDevice.current.model], nil)
        #if DEBUG
        case "rotate":
            let sc = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first
            sc?.requestGeometryUpdate(.iOS(interfaceOrientations: s(0) == "l" ? .landscapeRight : .portrait)) { NSLog("rotate %@", $0.localizedDescription) }
            replyHandler(true, nil)
        #endif
        case "awake":
            UIApplication.shared.isIdleTimerDisabled = args.first as? Bool ?? false
            replyHandler(true, nil)
        case "full":
            Ui.shared.full = args.first as? Bool ?? false
            replyHandler(true, nil)
        case "haptic":
            UIImpactFeedbackGenerator(style: .medium).impactOccurred()
            replyHandler(true, nil)
        case "recv_begin", "recv_end", "recv_list", "recv_delete", "open_list", "open_done":
            DispatchQueue.global(qos: .userInitiated).async {
                do {
                    let r = try Files.shared.command(cmd, args)
                    DispatchQueue.main.async { replyHandler(r, nil) }
                } catch { DispatchQueue.main.async { replyHandler(nil, error.localizedDescription) } }
            }
        case "recv_share", "recv_open":
            let us = Files.shared.urls(s(0))
            guard !us.isEmpty else { replyHandler(nil, "找不到檔案，可能已經在「檔案」App 裡移走或刪除"); return }
            if cmd == "recv_share" { share(us) } else {
                preview = us
                let q = QLPreviewController(); q.dataSource = self
                present(q) {}
            }
            replyHandler(true, nil)
        case "log":
            NSLog("[web %@] %@", s(0), s(1))
            replyHandler(true, nil)
        case "open_url":
            if let u = URL(string: s(0)), ["https", "itms-services"].contains(u.scheme ?? "") { UIApplication.shared.open(u) }
            replyHandler(true, nil)
        case "clip_info":
            replyHandler(clipInfo(), nil)
        case "clip_read":
            // 讀其他 App 的內容時 iOS 會跳「允許貼上」並卡住呼叫的執行緒 → 放到背景執行，畫面才不會凍結
            DispatchQueue.global(qos: .userInitiated).async {
                let r = self.clipRead()
                DispatchQueue.main.async { replyHandler(r, nil) }
            }
        case "clip_write_text":
            UIPasteboard.general.string = s(0)
            replyHandler(["status": "ok", "count": UIPasteboard.general.changeCount], nil)
        case "clip_write_image":
            if let d = Data(base64Encoded: s(0)), let img = UIImage(data: d) {
                UIPasteboard.general.image = img
                replyHandler(["status": "ok", "count": UIPasteboard.general.changeCount], nil)
            } else {
                replyHandler(["status": "error", "message": "圖片格式不正確"], nil)
            }
        default:
            replyHandler(nil, "unknown command \(cmd)")
        }
    }

    // 直接看收到的檔案
    private var preview: [URL] = []
    func numberOfPreviewItems(in c: QLPreviewController) -> Int { preview.count }
    func previewController(_ c: QLPreviewController, previewItemAt i: Int) -> QLPreviewItem { preview[i] as NSURL }

    private func present(_ vc: UIViewController, fail: () -> Void) {
        let scene = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first
        var top = scene?.windows.first(where: { $0.isKeyWindow })?.rootViewController
        while let p = top?.presentedViewController { top = p }
        if let top { top.present(vc, animated: true) } else { fail() }
    }
}
