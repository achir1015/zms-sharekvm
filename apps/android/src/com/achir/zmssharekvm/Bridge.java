package com.achir.zmssharekvm;

import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.DocumentsContract;
import android.util.Base64;
import android.util.Log;
import android.view.HapticFeedbackConstants;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.FutureTask;

/**
 * 網頁呼叫的 Android 功能（window.ZMSAndroid）。指令名稱與回傳格式和 iPhone 版相同，網頁的 js/native.js 兩邊共用。
 * post(編號, 指令, 參數 JSON) 在背景執行，完成後呼叫網頁的 __zmsReply(編號, 結果, 錯誤)，畫面不會卡住。
 */
final class Bridge {
    final MainActivity a;
    final Clip clip;
    final Files files;
    private final ExecutorService pool = Executors.newSingleThreadExecutor();      // 一個一個做：收檔的順序不能亂

    Bridge(MainActivity a) { this.a = a; this.clip = new Clip(a); this.files = Files.get(a); }

    static String version(Context c) {
        try { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName; } catch (Exception e) { return "0"; }
    }

    @JavascriptInterface
    public void post(final int id, final String cmd, final String args) {
        pool.execute(() -> {
            String out = "null", err = "null";
            try { Object r = run(cmd, new JSONArray(args)); out = r instanceof String ? JSONObject.quote((String) r) : String.valueOf(r); }
            catch (Throwable e) { Log.w(MainActivity.TAG, cmd, e); err = JSONObject.quote(e.getMessage() == null ? e.toString() : e.getMessage()); }
            a.js("window.__zmsReply&&__zmsReply(" + id + "," + out + "," + err + ")");
        });
    }

    /** 只允許開啟 https 網址（使用說明、GitHub、安裝頁） */
    @JavascriptInterface
    public boolean openUrl(String url) {
        if (url == null || !url.startsWith("https://")) return false;
        try { a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); return true; } catch (Exception e) { return false; }
    }

    private <T> T ui(Callable<T> c) throws Exception {
        FutureTask<T> t = new FutureTask<>(c);
        a.runOnUiThread(t);
        try { return t.get(); } catch (java.util.concurrent.ExecutionException e) { throw e.getCause() instanceof Exception ? (Exception) e.getCause() : e; }
    }

    private Object run(String cmd, JSONArray x) throws Exception {
        switch (cmd) {
            case "app_info": return new JSONObject().put("version", version(a)).put("platform", "android").put("sdk", Build.VERSION.SDK_INT).put("model", Build.MODEL);
            case "haptic": return ui(() -> a.web.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS));
            case "awake": return ui(() -> { if (x.optBoolean(0)) a.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); else a.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); return true; });
            case "full": return ui(() -> { a.fullscreen(x.optBoolean(0)); return true; });
            // 剪貼簿：Android 要求畫面在前面才能讀
            case "clip_info": return ui(clip::info);
            case "clip_read": return ui(clip::read);
            case "clip_write_text": return ui(() -> clip.writeText(x.optString(0)));
            case "clip_write_image": return ui(() -> clip.writeImage(x.optString(0)));
            case "recv_begin": return files.begin(x.optJSONArray(0), x.optString(1));
            case "recv_chunk": files.chunk(x.getString(0), x.getInt(1), x.getLong(2), Base64.decode(x.getString(3), Base64.DEFAULT)); return true;
            case "recv_end": return files.end(x.getString(0), x.optBoolean(1));
            case "recv_list": return files.list();
            case "recv_delete": files.delete(x.getString(0)); return true;
            case "recv_share": return share(x.getString(0));
            case "recv_open": return open(x.getString(0));
            case "save": return files.save(x.getString(0), Base64.decode(x.getString(1), Base64.DEFAULT));
            case "open_list": return files.openList();
            case "open_read": { byte[] b = files.readOpened(x.getString(0), x.getLong(1), x.getInt(2)); if (b == null) throw new Files.Err("讀不到檔案"); return Base64.encodeToString(b, Base64.NO_WRAP); }
            case "open_done": files.openDone(x); return true;
            default: throw new Files.Err("unknown command " + cmd);
        }
    }

    private List<File> need(String id) throws Exception {
        List<File> l = files.files(id);
        if (l.isEmpty()) throw new Files.Err("找不到檔案，可能已經移走或刪除");
        return l;
    }

    private Object share(String id) throws Exception {
        List<File> l = need(id);
        if (l.size() > 100) throw new Files.Err("檔案太多，請到「檔案」App 的「" + Files.where() + "」分享整個資料夾");
        ArrayList<Uri> us = new ArrayList<>(); ClipData cd = null; String type = null;
        for (int i = 0; i < l.size(); i++) {
            Uri u = FileProvider.recv(id, i, l.get(i)); us.add(u);
            String m = FileProvider.mime(l.get(i).getName());
            type = type == null || type.equals(m) ? m : "*/*";
            if (cd == null) cd = ClipData.newRawUri("", u); else cd.addItem(new ClipData.Item(u));
        }
        Intent s = us.size() == 1 ? new Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, us.get(0)) : new Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, us);
        s.setType(type).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        s.setClipData(cd);
        return ui(() -> { a.startActivity(Intent.createChooser(s, "分享檔案")); return true; });
    }

    private Object open(String id) throws Exception {
        List<File> l = need(id);
        Intent v;
        if (l.size() == 1) v = new Intent(Intent.ACTION_VIEW).setDataAndType(FileProvider.recv(id, 0, l.get(0)), FileProvider.mime(l.get(0).getName())).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        else {                                                 // 好幾個檔案：打開「檔案」App 到那個資料夾
            File t = files.top(id); if (!t.isDirectory()) t = files.inbox;
            v = new Intent(Intent.ACTION_VIEW).setDataAndType(DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:Download/" + Files.DIR + (t.equals(files.inbox) ? "" : "/" + t.getName())), DocumentsContract.Document.MIME_TYPE_DIR);
        }
        return ui(() -> {
            try { a.startActivity(v); } catch (ActivityNotFoundException | SecurityException e) {
                if (l.size() == 1) throw new Files.Err("這支手機沒有可以打開這種檔案的 App，請用「分享」");
                a.startActivity(new Intent(android.app.DownloadManager.ACTION_VIEW_DOWNLOADS));
            }
            return true;
        });
    }
}
