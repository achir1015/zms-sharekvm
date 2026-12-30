package com.achir.zmssharekvm;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.DisplayCutout;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.JsResult;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 資料助秘共用鍵盤滑鼠螢幕工具 — Android 版
 * WebView 開啟和線上版同一份網頁（APK 的 assets/web），從 https://appassets.androidplatform.net/ 載入：
 * 這是安全來源（WebRTC、加密可以用），配對與設定每次開啟都還在；實際內容由 shouldInterceptRequest 回傳，不會連到外面。
 * App 比網頁多做到的（Bridge）：直接讀寫剪貼簿、電腦傳來的檔案存進「下載」、從其他 App 分享過來、
 * 操作電腦時螢幕不變暗、全螢幕隱藏狀態列與導覽列、按右鍵時震一下、返回鍵。
 */
public class MainActivity extends Activity {
    static final String TAG = "ZMSShareKVM";
    static final String HOST = "appassets.androidplatform.net", ORIGIN = "https://" + HOST;
    static final int REQ_FILES = 11;

    FrameLayout root;
    WebView web;
    Bridge bridge;
    boolean full;
    long lastBack = 0;
    ValueCallback<Uri[]> fileCb;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        root = new FrameLayout(this);
        root.setBackgroundColor(getColor(R.color.brand));
        setContentView(root);
        WebView.setWebContentsDebuggingEnabled(BuildFlags.DEBUG);   // python apps/android/build.py debug 才開
        bridge = new Bridge(this);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);     // 狀態列、鍵盤佔的位置自己排
        root.setOnApplyWindowInsetsListener((v, w) -> { insets(w); return Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : w; });
        makeWeb();
        if (b == null) takeShare(getIntent());                      // 畫面重建時不要再分享一次
    }

    void makeWeb() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.brand));
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);               // 語音教學一句接一句自動播放
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setSupportZoom(false);
        s.setTextZoom(100);                                         // 不跟著系統字型放大，按鍵列才不會擠在一起
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        web.addJavascriptInterface(bridge, "ZMSAndroid");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest req) {
                return HOST.equals(req.getUrl().getHost()) ? serve(req.getUrl().getPath()) : null;
            }
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (ORIGIN.equals(u.getScheme() + "://" + u.getHost())) return false;
                bridge.openUrl(u.toString());                       // 外部網頁一律交給瀏覽器，不在 App 裡開
                return true;
            }
            @Override
            public void onPageFinished(WebView v, String url) { root.requestApplyInsets(); }
            /** 記憶體不足時網頁被系統收走 → 重新載入，App 不會跟著關掉 */
            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                if (v == web) { root.removeView(v); v.destroy(); fullscreen(false); makeWeb(); }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                if (BuildFlags.DEBUG || m.messageLevel() == ConsoleMessage.MessageLevel.ERROR) Log.d(TAG, m.message() + " @" + m.sourceId() + ":" + m.lineNumber());
                return true;
            }
            @Override
            public boolean onJsConfirm(WebView v, String url, String msg, final JsResult r) {
                new AlertDialog.Builder(MainActivity.this).setMessage(msg).setPositiveButton("確定", (d, w) -> r.confirm())
                        .setNegativeButton("取消", (d, w) -> r.cancel()).setOnCancelListener(d -> r.cancel()).show();
                return true;
            }
            @Override
            public boolean onJsAlert(WebView v, String url, String msg, final JsResult r) {
                new AlertDialog.Builder(MainActivity.this).setMessage(msg).setPositiveButton("確定", (d, w) -> r.confirm()).setOnCancelListener(d -> r.confirm()).show();
                return true;
            }
            /** 選檔案：系統的檔案選擇器（照片、影片、下載、雲端硬碟），不需要儲存空間權限 */
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try { startActivityForResult(i, REQ_FILES); } catch (Exception e) { fileCb = null; return false; }
                return true;
            }
            @Override
            public void onPermissionRequest(final PermissionRequest r) { runOnUiThread(r::deny); }       // 不需要鏡頭、麥克風
        });
        web.loadUrl(ORIGIN + "/index.html");
    }

    // ---------------------------------------------------------------- 狀態列、瀏海、鍵盤
    /** 平常：網頁放在狀態列與導覽列之間。全螢幕：鋪滿整個畫面，瀏海的位置告訴網頁（CSS 變數）。鍵盤彈出時兩種都往上縮 */
    void insets(WindowInsets w) {
        int l = 0, t = 0, r = 0, b = 0, cl = 0, ct = 0, cr = 0, cb = 0;
        if (Build.VERSION.SDK_INT >= 30) {
            Insets bars = w.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()), ime = w.getInsets(WindowInsets.Type.ime());
            if (!full) { l = bars.left; t = bars.top; r = bars.right; b = bars.bottom; }
            else { Insets c = w.getInsets(WindowInsets.Type.displayCutout()); cl = c.left; ct = c.top; cr = c.right; cb = ime.bottom > 0 ? 0 : c.bottom; }
            b = Math.max(b, ime.bottom);
        } else if (full && Build.VERSION.SDK_INT >= 28) {
            DisplayCutout c = w.getDisplayCutout();
            if (c != null) { cl = c.getSafeInsetLeft(); ct = c.getSafeInsetTop(); cr = c.getSafeInsetRight(); cb = c.getSafeInsetBottom(); }
        }
        root.setPadding(l, t, r, b);
        float d = getResources().getDisplayMetrics().density;
        js(String.format(Locale.US, "(function(s){s.setProperty('--sat','%.1fpx');s.setProperty('--sab','%.1fpx');s.setProperty('--sal','%.1fpx');s.setProperty('--sar','%.1fpx')})(document.documentElement.style)", ct / d, cb / d, cl / d, cr / d));
    }

    void fullscreen(boolean on) {
        full = on;
        WindowManager.LayoutParams p = getWindow().getAttributes();
        if (Build.VERSION.SDK_INT >= 28) p.layoutInDisplayCutoutMode = on ? WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES : WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT;
        getWindow().setAttributes(p);
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                if (on) c.hide(WindowInsets.Type.systemBars()); else c.show(WindowInsets.Type.systemBars());
            }
        } else getWindow().getDecorView().setSystemUiVisibility(on ? View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY : 0);
        root.requestApplyInsets();
    }

    // ---------------------------------------------------------------- 分享、選檔
    @Override
    protected void onNewIntent(Intent i) { super.onNewIntent(i); setIntent(i); takeShare(i); }

    /** 其他 App「分享」送來的檔案或文字：先複製進來，再請網頁問要傳到哪一台 */
    void takeShare(Intent i) {
        if (i == null || (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return;
        String act = i.getAction();
        final List<Uri> us = new ArrayList<>();
        final String text;
        try {
            if (Intent.ACTION_SEND.equals(act)) { Uri u = i.getParcelableExtra(Intent.EXTRA_STREAM); if (u != null) us.add(u); }
            else if (Intent.ACTION_SEND_MULTIPLE.equals(act)) { List<Uri> l = i.getParcelableArrayListExtra(Intent.EXTRA_STREAM); if (l != null) for (Uri u : l) if (u != null) us.add(u); }
            else return;
            text = i.getStringExtra(Intent.EXTRA_TEXT);
        } catch (RuntimeException e) { Log.w(TAG, "share", e); return; }
        new Thread(() -> {
            String err = null;
            for (Uri u : us) try { bridge.files.opened(u); } catch (Exception e) { Log.w(TAG, "share", e); err = e instanceof Files.Err ? e.getMessage() : "讀不到分享的檔案"; }
            if (us.isEmpty() && text != null && !text.isEmpty()) bridge.files.openedText(text);
            final String m = err;
            if (m != null) runOnUiThread(() -> Toast.makeText(this, m, Toast.LENGTH_LONG).show());
            js("window.__zmsOpen&&__zmsOpen()");
        }).start();
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req != REQ_FILES) { super.onActivityResult(req, res, data); return; }
        Uri[] out = null;
        if (res == RESULT_OK && data != null) {
            ClipData c = data.getClipData();
            if (c != null) { out = new Uri[c.getItemCount()]; for (int i = 0; i < out.length; i++) out[i] = c.getItemAt(i).getUri(); }
            else if (data.getData() != null) out = new Uri[] { data.getData() };
        }
        if (fileCb != null) fileCb.onReceiveValue(out);
        fileCb = null;
    }

    // ---------------------------------------------------------------- 網頁檔案
    WebResourceResponse serve(String path) {
        try {
            if (path == null || path.isEmpty() || path.endsWith("/")) path = "/index.html";
            Map<String, String> h = new HashMap<>();
            h.put("Cache-Control", "no-store");
            InputStream in = getAssets().open("web" + path);
            String m = mime(path);
            return new WebResourceResponse(m, m.startsWith("text") || m.endsWith("json") ? "utf-8" : null, 200, "OK", h, in);
        } catch (Exception e) { return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", null, null); }
    }
    static String mime(String p) {
        String e = p.substring(p.lastIndexOf('.') + 1).toLowerCase(Locale.US);
        switch (e) {
            case "html": return "text/html";
            case "js": case "mjs": return "text/javascript";
            case "css": return "text/css";
            case "json": case "webmanifest": return "application/json";
            case "png": return "image/png";
            case "jpg": case "jpeg": return "image/jpeg";
            case "svg": return "image/svg+xml";
            case "ico": return "image/x-icon";
            case "mp3": return "audio/mpeg";
            case "woff2": return "font/woff2";
            default: return "application/octet-stream";
        }
    }

    // ---------------------------------------------------------------- 前景、背景、返回鍵
    /** 視窗取得焦點才能讀剪貼簿：通知網頁檢查連線與剪貼簿 */
    @Override
    public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has && web != null) web.postDelayed(() -> js("window.__zmsActive&&window.__zmsActive()"), 250);
    }

    /** 返回鍵：先關對話框、全螢幕、看畫面（網頁的 __zmsBack）；都沒有就按兩次退到背景（連線會多保留一會兒） */
    @Override
    public void onBackPressed() {
        web.evaluateJavascript("(function(){try{return !!(window.__zmsBack&&window.__zmsBack())}catch(e){return false}})()", v -> {
            if ("true".equals(v)) return;
            long now = System.currentTimeMillis();
            if (now - lastBack < 2000) { moveTaskToBack(true); return; }
            lastBack = now;
            Toast.makeText(this, "再按一次返回鍵離開", Toast.LENGTH_SHORT).show();
        });
    }

    void js(final String code) { runOnUiThread(() -> { if (web != null) web.evaluateJavascript(code, null); }); }

    @Override
    protected void onDestroy() {
        if (web != null) { web.removeJavascriptInterface("ZMSAndroid"); root.removeView(web); web.destroy(); web = null; }
        super.onDestroy();
    }
}
