"""從原始碼執行時，第一次建立資料庫（只需要跑一次）。

為什麼：Windows「智慧型應用程式控制」會擋下 mariadb-install-db.exe，但 mariadbd.exe 可以執行。
做法：用 mariadbd --bootstrap 執行 MariaDB 內附的初始化 SQL，並設定 root 密碼。已有資料庫時不做任何事。
用法：.venv\\Scripts\\python tools\\init_db_local.py
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from km.dbserver import NO_WINDOW  # noqa: E402
from km.settings import Settings  # noqa: E402

FILES = ["mysql_system_tables.sql", "mysql_performance_tables.sql", "mysql_system_tables_data.sql",
         "fill_help_tables.sql", "maria_add_gis_sp_bootstrap.sql", "mysql_sys_schema.sql"]


def main():
    if os.name != "nt":
        raise SystemExit("這個工具只給 Windows 使用")
    st = Settings.load()
    if os.path.isdir(os.path.join(st.datadir, "mysql")):
        print("資料庫已存在，不需要初始化：", st.datadir)
        return
    if os.path.isdir(st.datadir) and os.listdir(st.datadir):
        raise SystemExit("資料夾不是空的，為避免覆蓋資料已停止：" + st.datadir)
    if not st.mariadb_bin:
        raise SystemExit("找不到 MariaDB。請先執行：python tools\\fetch_mariadb.py")
    base = os.path.dirname(st.mariadb_bin.rstrip("/\\"))
    share = os.path.join(base, "share")
    tmp = "%s.init-%d" % (st.datadir, os.getpid())      # 先建在暫時的資料夾，成功才改名：失敗不會留下半成品
    os.makedirs(tmp)
    try:
        bootstrap(st, base, share, tmp)
        if os.path.isdir(st.datadir):
            os.rmdir(st.datadir)                        # 前面確認過是空的
        os.rename(tmp, st.datadir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    st.save()
    print("資料庫建立完成：", st.datadir)


def bootstrap(st, base, share, datadir):
    sql = [b"create database mysql;\n", b"use mysql;\n", b"set @auth_root_socket=NULL;\n"]
    for name in FILES:
        with open(os.path.join(share, name), "rb") as f:
            sql.append(f.read() + b"\n")
    pw = st.password.replace("\\", "\\\\").replace("'", "''")
    sql.append((
        "use mysql;\n"
        "DELETE FROM global_priv WHERE User='root' AND Host<>'localhost';\n"
        "DELETE FROM proxies_priv WHERE Host<>'localhost';\n"
        "UPDATE global_priv SET Priv=json_set(Priv,'$.plugin','mysql_native_password',"
        "'$.authentication_string',PASSWORD('%s')) WHERE User='root';\n" % pw).encode())
    r = subprocess.run([os.path.join(st.mariadb_bin, "mariadbd.exe"), "--no-defaults", "--bootstrap", "--console",
                        "--basedir=" + base, "--datadir=" + datadir, "--lc-messages-dir=" + share,
                        "--character-set-server=utf8mb4", "--collation-server=utf8mb4_unicode_ci",
                        "--max-allowed-packet=64M"],
                       input=b"".join(sql), capture_output=True, creationflags=NO_WINDOW)
    log = (r.stdout + r.stderr).decode("utf-8", "replace")
    errors = [x for x in log.splitlines() if "ERROR" in x]
    if r.returncode or errors:
        raise SystemExit("初始化失敗（%s）：\n%s" % (r.returncode, "\n".join(errors or log.splitlines()[-15:])))


if __name__ == "__main__":
    main()
