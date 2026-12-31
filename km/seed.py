"""權限功能、角色範本、公司預設值、這台電腦的預設設定。"""
import json

# 權限功能：(代號, 名稱, 說明)；等級 0 無、1 使用、2 維護
FUNCS = [
    ("KVM", "共用鍵盤滑鼠", "等級 1 可以切換、操作別台裝置；等級 2 可以改螢幕排列、邊緣切換與快速鍵設定"),
    ("SCR", "看畫面", "等級 1 可以看並操作別台的畫面；等級 2 可以設定畫質與是否讓別台看這台"),
    ("XFER", "剪貼簿與傳檔", "等級 1 可以同步剪貼簿、傳送檔案；等級 2 可以改大小上限、收檔資料夾"),
    ("DEV", "裝置配對", "等級 1 可以看裝置清單；等級 2 可以配對、移除、封鎖裝置與設定每台的權限"),
    ("SYS", "系統管理", "使用者與權限、公司設定、虛擬範例、備份還原、版本更新、操作紀錄"),
]
FUNC_NAMES = {f[0]: f[1] for f in FUNCS}
LEVEL_NAMES = {0: "無", 1: "使用", 2: "維護"}


def _r(**kw):
    return {f[0]: kw.get(f[0], 0) for f in FUNCS}


ROLES = {
    "系統管理員": {f[0]: 2 for f in FUNCS},
    "主管": _r(KVM=2, SCR=2, XFER=2, DEV=2),
    "一般使用者": _r(KVM=1, SCR=1, XFER=1, DEV=1),
    "只操作（不傳檔）": _r(KVM=1, SCR=1, DEV=1),
}

# 全公司預設設定（存在 sys_company.options）
DEFAULT_OPTIONS = {
    "file_max_mb": 2048,             # 單次傳檔上限（MB）
    "keep_days": 180,                # 傳送、使用紀錄保留天數
}

# 這台電腦的設定（存在 sys_meta 的 machine）：不管誰登入都一樣，開機還沒登入也能被別台操作
DEFAULT_MACHINE = {
    "name": "",                      # 裝置名稱（空白＝電腦名稱）
    "enabled": True,                 # 共用鍵盤滑鼠（滑鼠移到邊緣會切換）
    "edge": True,                    # 移到邊緣自動切換（關掉就只用快速鍵與按鈕）
    "edge_delay": 150,               # 在邊緣停多久才切換（毫秒）
    "edge_key": "",                  # 要按住哪個鍵才切換：'' 不用、ctrl、shift、alt
    "corner": 40,                    # 靠近角落幾點不切換
    "hotkeys": True,                 # Ctrl＋Alt＋數字
    "mac_keys": True,                # Mac：和 Windows 之間對調 Ctrl 與 ⌘
    "auto_update": True,             # 打開程式時自動檢查新版本（關掉就只有按「檢查更新」才連線）
    "bar": "top",                    # 切換列：top 上緣、bottom 下緣、off 不用
    "tip": True,                     # 切換時顯示提示
    "drop": True,                    # 拖檔案到邊緣出現放置區
    "clip": "auto",                  # 剪貼簿：auto 複製就同步、follow 切換時才同步、off 不同步
    "clip_max_mb": 30,               # 自動同步的圖片、檔案上限（MB）
    "allow_control": True,           # 總開關：讓別台操作這台
    "allow_view": True,              # 總開關：讓別台看畫面
    "quality": "auto",               # 看畫面畫質：auto、sharp 清晰、smooth 順暢、save 省流量
    "recv_dir": "",                  # 收檔資料夾（空白＝文件\\資料助秘共用鍵盤滑鼠螢幕工具\\收到的檔案）
    "broker": "",                    # 自架配對伺服器（空白＝公用 PeerJS 伺服器）
    "turn_url": "", "turn_user": "", "turn_pw": "",     # 自備 TURN 中繼（兩邊防火牆都很嚴時才需要）
    "direct": False,                 # 開放 IP 直連（沒有外網、同公司跨網段時用）
    "direct_port": 48122,
    "device_id": "",
}


def seed_all(db, first=False):
    """每次開啟都會補上缺的參考資料（INSERT IGNORE，不覆蓋使用者修改過的內容）。"""
    db.exec("INSERT IGNORE INTO sys_company (id, name, options) VALUES (1, '', %s)",
            (json.dumps(DEFAULT_OPTIONS, ensure_ascii=False),))
