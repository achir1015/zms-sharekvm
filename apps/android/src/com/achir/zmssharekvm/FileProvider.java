package com.achir.zmssharekvm;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;

import java.io.File;
import java.io.FileNotFoundException;
import java.util.List;

/**
 * 把檔案交給其他 App（唯讀，逐一授權）：
 *   /clip/檔名.png        放進剪貼簿的圖片（快取資料夾 clip/）
 *   /recv/編號/第幾個/檔名  收到的檔案（只認得清單裡的，不接受路徑）
 */
public class FileProvider extends ContentProvider {
    static final String AUTH = "com.achir.zmssharekvm.files";

    static Uri clip(File f) { return new Uri.Builder().scheme("content").authority(AUTH).appendPath("clip").appendPath(f.getName()).build(); }
    static Uri recv(String id, int i, File f) {
        return new Uri.Builder().scheme("content").authority(AUTH).appendPath("recv").appendPath(id).appendPath(String.valueOf(i)).appendPath(f.getName()).build();
    }

    private File file(Uri u) throws FileNotFoundException {
        try {
            List<String> p = u.getPathSegments();
            File f = null;
            if (p.size() == 2 && p.get(0).equals("clip") && !p.get(1).contains("/") && p.get(1).endsWith(".png"))
                f = new File(new File(getContext().getCacheDir(), "clip"), p.get(1));
            else if (p.size() == 4 && p.get(0).equals("recv"))
                f = Files.get(getContext()).files(p.get(1)).get(Integer.parseInt(p.get(2)));
            if (f != null && f.isFile()) return f;
        } catch (RuntimeException ignored) { }
        throw new FileNotFoundException();
    }

    static String mime(String name) {
        int i = name.lastIndexOf('.');
        String m = i < 0 ? null : MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substring(i + 1).toLowerCase());
        return m == null ? "application/octet-stream" : m;
    }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri u) { String n = u.getLastPathSegment(); return mime(n == null ? "" : n); }
    @Override public String[] getStreamTypes(Uri u, String filter) { return new String[] { getType(u) }; }

    @Override
    public ParcelFileDescriptor openFile(Uri u, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new SecurityException("唯讀");
        return ParcelFileDescriptor.open(file(u), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public Cursor query(Uri u, String[] proj, String sel, String[] args, String sort) {
        String[] cols = proj != null ? proj : new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE };
        MatrixCursor c = new MatrixCursor(cols);
        try {
            File f = file(u);
            Object[] row = new Object[cols.length];
            for (int i = 0; i < cols.length; i++) row[i] = cols[i].equals(OpenableColumns.DISPLAY_NAME) ? f.getName() : cols[i].equals(OpenableColumns.SIZE) ? (Object) f.length() : null;
            c.addRow(row);
        } catch (FileNotFoundException ignored) { }
        return c;
    }

    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
