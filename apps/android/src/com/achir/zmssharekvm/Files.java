package com.achir.zmssharekvm;

import android.content.ContentResolver;
import android.content.Context;
import android.database.Cursor;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.StatFs;
import android.provider.OpenableColumns;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * 檔案：電腦傳來的（存到「下載／共用鍵鼠螢幕」），以及從其他 App 分享過來、要傳到電腦的。
 * 收檔先寫到 App 的暫存資料夾，全部收完、大小都對才移到「下載」，中斷不會留下壞檔。
 * Android 11 起可以直接在「下載」建立自己的檔案，不需要權限；Android 8～10 改存在 App 自己的資料夾（可以打開、分享）。
 */
final class Files {
    static final String DIR = "共用鍵鼠螢幕";
    static final class Err extends Exception { Err(String m) { super(m); } }
    static final class Job { List<String> rel = new ArrayList<>(); long[] size, got; String peer; long total; }
    static final class Opened { String id, name, text; File file; long size; }

    private static Files one;
    static synchronized Files get(Context c) { if (one == null) one = new Files(c.getApplicationContext()); return one; }

    private final Context c;
    private final File work, share, index;
    final File inbox;
    private final Map<String, Job> jobs = new HashMap<>();
    private final List<Opened> open = new ArrayList<>();
    private JSONArray items = new JSONArray();

    private Files(Context c) {
        this.c = c;
        File ext = c.getExternalCacheDir();
        work = new File(ext != null ? ext : c.getCacheDir(), "recv");
        share = new File(c.getCacheDir(), "open");
        index = new File(c.getFilesDir(), "received.json");
        inbox = Build.VERSION.SDK_INT >= 30 ? new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), DIR) : new File(c.getExternalFilesDir(null), DIR);
        wipe(work); wipe(share);                              // 上次沒收完、沒傳完的暫存
        try { if (index.isFile()) items = new JSONArray(new String(readAll(index), StandardCharsets.UTF_8)); } catch (Exception e) { Log.w("ZMSShareKVM", "index", e); }
    }

    // ---------------------------------------------------------------- 小工具
    private static byte[] readAll(File f) throws IOException { try (RandomAccessFile r = new RandomAccessFile(f, "r")) { byte[] b = new byte[(int) r.length()]; r.readFully(b); return b; } }
    private static void wipe(File f) { File[] l = f.listFiles(); if (l != null) for (File x : l) wipe(x); f.delete(); }
    private static void copy(InputStream in, File to) throws IOException {
        try (OutputStream out = new FileOutputStream(to)) { byte[] b = new byte[1 << 17]; int n; while ((n = in.read(b)) > 0) out.write(b, 0, n); }
    }
    private static void move(File a, File b) throws IOException {
        if (a.renameTo(b)) return;
        if (a.isDirectory()) {                                 // 不同的儲存區不能直接改名 → 複製
            if (!b.mkdirs() && !b.isDirectory()) throw new IOException("無法建立資料夾 " + b.getName());
            File[] l = a.listFiles();
            if (l != null) for (File x : l) move(x, new File(b, x.getName()));
        } else try (InputStream in = new FileInputStream(a)) { copy(in, b); }
        wipe(a);
    }
    private static String numbered(String rel, int n) {
        int s = rel.lastIndexOf('/'), d = rel.lastIndexOf('.');
        return d > s + 1 ? rel.substring(0, d) + " (" + n + ")" + rel.substring(d) : rel + " (" + n + ")";
    }
    /** 對方給的檔名不能跑出資料夾；手機不接受的字元換成底線，太長的截短 */
    private static String clean(String rel) {
        StringBuilder out = new StringBuilder();
        for (String p : rel.split("/")) {
            p = p.replaceAll("[\\\\:*?\"<>|\\p{Cntrl}]", "_").trim();
            if (p.isEmpty() || p.equals(".") || p.equals("..")) continue;
            if (p.startsWith(".")) p = "_" + p;
            if (p.getBytes(StandardCharsets.UTF_8).length > 200) {
                int d = p.lastIndexOf('.'); String e = d > 0 && p.length() - d <= 12 ? p.substring(d) : ""; String b = p.substring(0, p.length() - e.length());
                while (b.getBytes(StandardCharsets.UTF_8).length + e.getBytes(StandardCharsets.UTF_8).length > 200) b = b.substring(0, b.offsetByCodePoints(b.length(), -1));
                p = b + e;
            }
            if (out.length() > 0) out.append('/');
            out.append(p);
        }
        return out.length() == 0 ? "檔案" : out.toString();
    }
    private static long free(File dir) { dir.mkdirs(); try { return new StatFs(dir.getPath()).getAvailableBytes(); } catch (Exception e) { return Long.MAX_VALUE; } }
    private void store() throws IOException {
        File t = new File(index.getPath() + ".tmp");
        try (OutputStream o = new FileOutputStream(t)) { o.write(items.toString().getBytes(StandardCharsets.UTF_8)); }
        if (!t.renameTo(index)) throw new IOException("無法儲存清單");
    }

    // ---------------------------------------------------------------- 收檔
    synchronized JSONObject begin(JSONArray list, String peer) throws Exception {
        if (list == null || list.length() == 0) throw new Err("沒有檔案");
        Job j = new Job(); int n = list.length();
        j.size = new long[n]; j.got = new long[n]; j.peer = peer;
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < n; i++) {
            JSONObject f = list.getJSONObject(i);
            String base = clean(f.optString("rel")), r = base;
            for (int k = 2; !seen.add(r.toLowerCase()); k++) r = numbered(base, k);
            j.rel.add(r); j.size[i] = Math.max(0, f.optLong("size")); j.total += j.size[i];
        }
        if (free(work) - 200_000_000L < j.total) throw new Err("手機的儲存空間不足");
        String id = UUID.randomUUID().toString();
        for (String r : j.rel) {
            File f = new File(new File(work, id), r);
            f.getParentFile().mkdirs();
            if (!f.createNewFile()) throw new Err("無法建立檔案 " + r);
        }
        jobs.put(id, j);
        return new JSONObject().put("id", id);
    }

    synchronized void chunk(String id, int i, long off, byte[] d) throws Exception {
        Job j = jobs.get(id);
        if (j == null || i < 0 || i >= j.size.length) throw new Err("這次傳送已取消");
        if (j.got[i] != off || off + d.length > j.size[i]) throw new Err("檔案順序不正確");
        try (RandomAccessFile f = new RandomAccessFile(new File(new File(work, id), j.rel.get(i)), "rw")) { f.seek(off); f.write(d); }
        j.got[i] += d.length;
    }

    synchronized JSONObject end(String id, boolean cancel) throws Exception {
        Job j = jobs.remove(id);
        if (j == null) throw new Err("這次傳送已取消");
        File dir = new File(work, id);
        try {
            if (cancel) return new JSONObject().put("cancel", true);
            for (int i = 0; i < j.size.length; i++) if (j.got[i] != j.size[i]) throw new Err("檔案不完整：" + j.rel.get(i));
            String[] tops = dir.list(); Arrays.sort(tops);
            JSONArray paths = new JSONArray();
            for (String t : tops) paths.put(place(new File(dir, t), t).getPath());
            String first = new File(paths.getString(0)).getName();
            JSONObject it = new JSONObject().put("id", id).put("name", j.size.length > 1 ? first + "（共 " + j.size.length + " 個檔案）" : first)
                    .put("paths", paths).put("size", j.total).put("peer", j.peer).put("at", System.currentTimeMillis());
            JSONArray n = new JSONArray().put(it);
            for (int i = 0; i < items.length() && i < 199; i++) n.put(items.get(i));
            items = n; store();
            return pub(it);
        } finally { wipe(dir); }
    }

    /** 放進「下載／共用鍵鼠螢幕」，同名就加上 (2)；放好後通知系統，相簿、檔案 App 才看得到 */
    private File place(File src, String name) throws Exception {
        if (!inbox.isDirectory() && !inbox.mkdirs()) throw new Err("無法在「下載」建立資料夾");
        File to = new File(inbox, name);
        for (int n = 2; to.exists(); n++) to = new File(inbox, numbered(name, n));
        try { move(src, to); } catch (IOException e) { wipe(to); throw new Err("無法存到手機：" + e.getMessage()); }
        List<String> l = new ArrayList<>();
        for (File f : expand(to)) l.add(f.getPath());
        MediaScannerConnection.scanFile(c, l.toArray(new String[0]), null, null);
        return to;
    }

    /** 直接存一個檔（剪貼簿圖片）到同一個資料夾 */
    synchronized JSONObject save(String name, byte[] d) throws Exception {
        String n = clean(name).replace('/', '_');
        work.mkdirs();
        File t = new File(work, UUID.randomUUID().toString());
        try (OutputStream o = new FileOutputStream(t)) { o.write(d); }
        return new JSONObject().put("name", place(t, n).getName()).put("where", where());
    }
    static String where() { return Build.VERSION.SDK_INT >= 30 ? "下載／" + DIR : "App 的資料夾"; }

    private static JSONObject pub(JSONObject i) throws Exception {
        return new JSONObject().put("id", i.get("id")).put("name", i.get("name")).put("size", i.get("size")).put("peer", i.get("peer")).put("at", i.get("at"));
    }
    synchronized JSONArray list() throws Exception {
        JSONArray keep = new JSONArray(), out = new JSONArray();
        for (int i = 0; i < items.length(); i++) {
            JSONObject it = items.getJSONObject(i); JSONArray p = it.getJSONArray("paths");
            boolean any = false;
            for (int k = 0; k < p.length(); k++) any |= new File(p.getString(k)).exists();
            if (any) { keep.put(it); out.put(pub(it)); }       // 使用者在「檔案」App 裡刪掉的就不列
        }
        if (keep.length() != items.length()) { items = keep; store(); }
        return out;
    }
    private JSONObject find(String id) throws Exception {
        for (int i = 0; i < items.length(); i++) if (items.getJSONObject(i).getString("id").equals(id)) return items.getJSONObject(i);
        return null;
    }
    private static List<File> expand(File f) {
        List<File> out = new ArrayList<>();
        if (f.isFile()) { out.add(f); return out; }
        File[] l = f.listFiles();
        if (l != null) { Arrays.sort(l); for (File x : l) out.addAll(expand(x)); }
        return out;
    }
    /** 收到的檔案（資料夾會展開成裡面的檔案） */
    synchronized List<File> files(String id) {
        List<File> out = new ArrayList<>();
        try {
            JSONObject it = find(id);
            if (it != null) for (int k = 0; k < it.getJSONArray("paths").length(); k++) out.addAll(expand(new File(it.getJSONArray("paths").getString(k))));
        } catch (Exception ignored) { }
        return out;
    }
    synchronized File top(String id) throws Exception { JSONObject it = find(id); return it == null ? null : new File(it.getJSONArray("paths").getString(0)); }
    synchronized void delete(String id) throws Exception {
        JSONObject it = find(id);
        if (it == null) return;
        List<String> gone = new ArrayList<>(); boolean left = false;
        for (File f : files(id)) gone.add(f.getPath());
        for (int k = 0; k < it.getJSONArray("paths").length(); k++) { File f = new File(it.getJSONArray("paths").getString(k)); wipe(f); left |= f.exists(); }
        if (!gone.isEmpty()) MediaScannerConnection.scanFile(c, gone.toArray(new String[0]), null, null);
        if (left) throw new Err("刪不掉，請到「檔案」App 裡刪除");
        JSONArray n = new JSONArray();
        for (int i = 0; i < items.length(); i++) if (items.get(i) != it) n.put(items.get(i));
        items = n; store();
    }

    // ---------------------------------------------------------------- 從其他 App 分享過來
    /** 複製一份（對方 App 的授權可能隨時失效）。只收 content://，別的 App 不能用 file:// 騙我們讀自己的私密檔案 */
    void opened(Uri u) throws Exception {
        if (!ContentResolver.SCHEME_CONTENT.equals(u.getScheme()) || FileProvider.AUTH.equals(u.getAuthority())) throw new Err("不支援這種分享方式");
        Opened o = new Opened(); o.id = UUID.randomUUID().toString();
        String name = null; long size = 0;
        try (Cursor q = c.getContentResolver().query(u, new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE }, null, null, null)) {
            if (q != null && q.moveToFirst()) { name = q.getString(0); size = q.isNull(1) ? 0 : q.getLong(1); }
        } catch (RuntimeException ignored) { }
        if (name == null || name.isEmpty()) {
            String ext = android.webkit.MimeTypeMap.getSingleton().getExtensionFromMimeType(c.getContentResolver().getType(u));
            name = "分享的檔案" + (ext == null ? "" : "." + ext);
        }
        if (free(share) - 200_000_000L < size) throw new Err("手機的儲存空間不足");
        o.name = clean(name).replace('/', '_'); o.file = new File(share, o.id);
        try (InputStream in = c.getContentResolver().openInputStream(u)) { if (in == null) throw new Err("讀不到檔案"); copy(in, o.file); }
        catch (Exception e) { o.file.delete(); throw e; }
        o.size = o.file.length();
        synchronized (this) { open.add(o); }
    }
    synchronized void openedText(String t) { Opened o = new Opened(); o.id = UUID.randomUUID().toString(); o.name = "文字"; o.text = t; o.size = t.length(); open.add(o); }
    synchronized JSONArray openList() throws Exception {
        JSONArray a = new JSONArray();
        for (Opened o : open) a.put(new JSONObject().put("id", o.id).put("name", o.name).put("size", o.size).putOpt("text", o.text));
        return a;
    }
    synchronized void openDone(JSONArray ids) {
        for (int i = 0; i < ids.length(); i++) for (int k = open.size() - 1; k >= 0; k--) if (open.get(k).id.equals(ids.optString(i))) { if (open.get(k).file != null) open.get(k).file.delete(); open.remove(k); }
    }
    byte[] readOpened(String id, long off, int n) throws Exception {
        File f = null;
        synchronized (this) { for (Opened o : open) if (o.id.equals(id)) f = o.file; }
        if (f == null) return null;
        try (RandomAccessFile r = new RandomAccessFile(f, "r")) {
            byte[] b = new byte[(int) Math.max(0, Math.min(Math.min(n, 8 << 20), r.length() - off))];
            r.seek(off); r.readFully(b); return b;
        }
    }
}
