"""資料表定義（唯一來源）：建表 SQL 與欄位中文說明。

資料庫 zms_sharekvm：使用者、權限、操作紀錄、公司設定、配對群組、裝置與螢幕排列、傳送紀錄、使用紀錄、個人偏好。

鍵盤輸入的內容、剪貼簿內容一律不存。
"""

# (表名, 中文名稱, [(欄位, SQL 型別與屬性, 中文說明)], 其他限制)
TABLES = [
    ("sys_meta", "系統參數", [
        ("k", "VARCHAR(40) NOT NULL PRIMARY KEY", "參數代號"),
        ("v", "TEXT", "參數值")], []),
    ("sys_company", "公司設定（單一公司）", [
        ("id", "INT NOT NULL PRIMARY KEY", "固定 1"),
        ("name", "VARCHAR(120) NOT NULL DEFAULT ''", "公司名稱"),
        ("options", "TEXT", "全公司設定（JSON）")], []),
    ("sys_user", "使用者", [
        ("uid", "VARCHAR(30) NOT NULL PRIMARY KEY", "帳號"),
        ("name", "VARCHAR(60) NOT NULL", "姓名"),
        ("pw_hash", "VARCHAR(200) NOT NULL", "密碼雜湊（PBKDF2）"),
        ("role", "VARCHAR(30) NOT NULL DEFAULT ''", "角色範本"),
        ("dept", "VARCHAR(30) NOT NULL DEFAULT ''", "部門"),
        ("is_admin", "TINYINT NOT NULL DEFAULT 0", "系統管理員"),
        ("active", "TINYINT NOT NULL DEFAULT 1", "啟用"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例帳號（可一鍵清除）"),
        ("remember", "VARCHAR(80) NOT NULL DEFAULT ''", "「這台電腦記住我」的權杖雜湊"),
        ("last_login", "DATETIME NULL", "最近登入"),
        ("created_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "建立時間")], []),
    ("sys_user_perm", "使用者權限", [
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("func", "VARCHAR(10) NOT NULL", "功能代號"),
        ("lvl", "TINYINT NOT NULL DEFAULT 0", "等級 0 無、1 使用、2 維護")], ["PRIMARY KEY (uid, func)"]),
    ("sys_audit_log", "操作紀錄", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "使用者"),
        ("action", "VARCHAR(30) NOT NULL", "動作"),
        ("target", "VARCHAR(200) NOT NULL DEFAULT ''", "對象"),
        ("detail", "TEXT", "內容")], ["KEY ix_at (at)"]),
    ("km_group", "配對群組（整台電腦共用一個；同一組的裝置才能互相操作）", [
        ("id", "INT NOT NULL PRIMARY KEY", "固定 1"),
        ("gid", "VARCHAR(40) NOT NULL", "群組代號"),
        ("name", "VARCHAR(60) NOT NULL DEFAULT ''", "群組名稱"),
        ("mode", "VARCHAR(8) NOT NULL DEFAULT 'code'", "code 配對碼、fixed 固定碼"),
        ("secret", "TEXT", "群組金鑰（加密保存）"),
        ("created_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "建立時間")], []),
    ("km_device", "已配對裝置", [
        ("device_id", "VARCHAR(40) NOT NULL PRIMARY KEY", "裝置代號"),
        ("name", "VARCHAR(60) NOT NULL DEFAULT ''", "裝置名稱"),
        ("alias", "VARCHAR(60) NOT NULL DEFAULT ''", "自己取的名稱"),
        ("platform", "VARCHAR(20) NOT NULL DEFAULT ''", "平台 Windows／Mac／iPhone／iPad／Android／線上版"),
        ("col", "INT NOT NULL DEFAULT 0", "螢幕排列：欄（這台＝0，右邊為正）"),
        ("row", "INT NOT NULL DEFAULT 0", "螢幕排列：列（這台＝0，下面為正）"),
        ("speed", "DECIMAL(4,2) NOT NULL DEFAULT 1.00", "滑鼠速度倍率"),
        ("allow_control", "TINYINT NOT NULL DEFAULT 1", "允許它操作這台"),
        ("allow_view", "TINYINT NOT NULL DEFAULT 1", "允許它看這台的畫面"),
        ("allow_clip", "TINYINT NOT NULL DEFAULT 1", "和它同步剪貼簿"),
        ("allow_file", "TINYINT NOT NULL DEFAULT 1", "接收它傳來的檔案"),
        ("blocked", "TINYINT NOT NULL DEFAULT 0", "封鎖（完全不連線）"),
        ("addr", "VARCHAR(80) NOT NULL DEFAULT ''", "IP 直連位址（沒有外網時用）"),
        ("first_seen", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "第一次配對"),
        ("last_seen", "DATETIME NULL", "最近連線"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], []),
    ("km_transfer", "傳送紀錄（只記種類、檔名、大小，不記剪貼簿內容）", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "當時登入的使用者"),
        ("dir", "VARCHAR(4) NOT NULL DEFAULT 'out'", "out 傳出、in 收到"),
        ("peer", "VARCHAR(60) NOT NULL DEFAULT ''", "對方裝置"),
        ("kind", "VARCHAR(8) NOT NULL DEFAULT 'file'", "text 文字、image 圖片、file 檔案"),
        ("name", "VARCHAR(300) NOT NULL DEFAULT ''", "檔名"),
        ("size", "BIGINT NOT NULL DEFAULT 0", "大小"),
        ("path", "VARCHAR(700) NOT NULL DEFAULT ''", "收到的檔案位置"),
        ("status", "VARCHAR(10) NOT NULL DEFAULT 'ok'", "ok 完成、fail 失敗、cancel 取消"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_at (at)"]),
    ("km_usage", "使用紀錄（什麼時候操作哪一台、多久；不記按鍵內容）", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "當時登入的使用者"),
        ("kind", "VARCHAR(8) NOT NULL DEFAULT 'kvm'", "kvm 共用鍵鼠、view 看畫面"),
        ("device_id", "VARCHAR(40) NOT NULL DEFAULT ''", "裝置代號"),
        ("name", "VARCHAR(60) NOT NULL DEFAULT ''", "裝置名稱"),
        ("seconds", "INT NOT NULL DEFAULT 0", "秒數"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "開始時間"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_at (at)"]),
    ("km_pref", "個人偏好（練習進度、教學是否看過等）", [
        ("uid", "VARCHAR(30) NOT NULL PRIMARY KEY", "帳號"),
        ("data", "TEXT", "設定（JSON）")], []),
]


def ddl():
    out = []
    for name, title, cols, extra in TABLES:
        body = ["  `%s` %s COMMENT '%s'" % (c, t, d.replace("'", "''")) for c, t, d in cols]
        body += ["  " + x for x in extra]
        out.append("CREATE TABLE IF NOT EXISTS `%s` (\n%s\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 "
                   "COLLATE=utf8mb4_unicode_ci COMMENT='%s'" % (name, ",\n".join(body), title.replace("'", "''")))
    return out
