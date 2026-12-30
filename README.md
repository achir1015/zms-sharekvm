# 資料助秘共用鍵盤滑鼠螢幕工具

多台電腦共用一組鍵盤、滑鼠，甚至同一個螢幕。把滑鼠推到螢幕邊緣，就跑到旁邊那台電腦；不同網段也能連。

開發：吳玉柱 先生 與 Claude AI Opus 5.6

**[下載 Windows／macOS 安裝檔](https://github.com/achir1015/zms-sharekvm/releases/latest)**

![主控台：排列各台螢幕的位置](docs/images/home.png)

## 目前的版本

| 平台 | 狀態 |
| --- | --- |
| Windows 11 | v0.9.0 |
| macOS 13 以上 | v0.9.0（Intel 版；Apple 晶片經 Rosetta 執行，尚未實機測試） |
| 線上版、iPhone、iPad、Android | 之後陸續推出 |

## 功能

- **共用鍵盤滑鼠**：滑鼠推到螢幕邊緣就切換，鍵盤跟著過去；支援多螢幕與不同縮放比例。快速鍵：Ctrl＋Alt＋1 回到這台、2～9 切到各台、L 鎖定、Home 緊急返回（Mac 按 ⌃⌥，緊急返回也可以按 ⌃⌥Esc）。
- **Mac 與 Windows 混用**：Ctrl 與 ⌘ 自動對調，在 Mac 按 ⌘C，到 Windows 就是 Ctrl＋C。
- **只用一個螢幕**：在這台看別台的畫面並直接操作，可以全螢幕。
- **跨裝置剪貼簿**：文字、圖片、檔案，在這台複製，到另一台貼上。
- **傳檔**：把檔案拖到裝置上，或拖到螢幕邊緣的放置區。
- **跨網段連線**：自動打通（WebRTC）；沒有外網時可用 IP 直連；兩邊防火牆都很嚴時可自備 TURN 中繼。
- **使用者與權限**：單一公司、多位使用者，分開設定切換、看畫面、傳檔、配對、系統的權限（MariaDB）。
- **練習場**：兩台虛擬電腦，不用第二台裝置就能學會。
- **語音動態教學**：真人聲音，一步一步示範。
- **版本更新**：程式內檢查並安裝新版。

## 畫面

畫面中的裝置與紀錄都是範例資料。

| 配對裝置 | 剪貼簿與傳檔 |
| --- | --- |
| ![配對裝置](docs/images/devices.png) | ![剪貼簿與傳檔](docs/images/files.png) |
| **練習場** | **語音動態教學** |
| ![練習場的兩台虛擬電腦](docs/images/practice.png) | ![語音教學一步一步示範](docs/images/guide.png) |

## 安全

- 配對要輸入 10 個數字，出碼的那台還要按「允許」。驗證碼逐位元核對，猜錯一次就作廢。
- 裝置之間點對點加密。公用伺服器只負責牽線，只看得到加密過的資料。
- 每台裝置都能分開設定：能不能操作、看畫面、同步剪貼簿、收檔案。
- 不記錄按了哪些鍵。剪貼簿的文字、圖片只經過記憶體；複製的檔案暫存三天後刪除。

## Mac 第一次使用

程式會引導您打開兩個系統權限（系統設定 → 隱私權與安全性）：

- **輔助使用**：共用鍵盤與滑鼠。
- **螢幕與系統錄音**：讓別台看到這台的畫面。打開後要重新啟動本程式。

## 做不到的事

- Windows 的「使用者帳戶控制」確認畫面與鎖定畫面，系統不允許任何程式從遠端操作。
- 以系統管理員身分執行的視窗，要在那台把本程式也用系統管理員身分重新啟動。
- Mac 的鎖定畫面不能遠端操作；游標在密碼欄時，macOS 不讓任何程式讀取鍵盤。

## 開發

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python tools\dev_server.py 9051     # 用瀏覽器開 http://127.0.0.1:9051/?k=dev
.venv\Scripts\python tools\test_switcher.py       # 切換邏輯測試
.venv\Scripts\python tools\build_windows.py       # 打包 Windows 安裝檔
```

macOS：`bash tools/mac_in_terminal.sh`（打包、簽章、公證），輸入測試 `tools/test_input_mac.py`。

MariaDB 10.11 的 bin 與 share 放在 `packaging/mariadb`（不進 git）。

功能設計參考 Deskflow、Mousehop、MyKVM、MotionDuo、Hopover 的概念，程式全部重新撰寫。授權見 [LICENSE](LICENSE)。
