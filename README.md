# 資料助秘共用鍵盤滑鼠螢幕工具 https://achir1015.github.io/zms-sharekvm/#home

多台電腦共用一組鍵盤、滑鼠，甚至同一個螢幕。把滑鼠推到螢幕邊緣，就跑到旁邊那台電腦；不同網段也能連。

開發：吳玉柱 先生 與 Claude AI Opus 5.6

**[下載 Windows／macOS 安裝檔](https://github.com/achir1015/zms-sharekvm/releases/latest)**　｜　**[打開線上版](https://achir1015.github.io/zms-sharekvm/)**（手機、平板、電腦的瀏覽器都能用，不用安裝）　｜　**[安裝 iPhone／iPad App](https://achir1015.github.io/zms-sharekvm/ios/)**　｜　**[安裝 Android App](https://achir1015.github.io/zms-sharekvm/android/)**

![主控台：排列各台螢幕的位置](docs/images/home.png)

## 目前的版本

| 平台 | 狀態 |
| --- | --- |
| Windows 11 | v0.9.3 |
| macOS 13 以上 | v0.9.3（Intel 版；Apple 晶片經 Rosetta 執行，尚未實機測試） |
| 線上版 | v0.9.3，看電腦畫面並操作、剪貼簿、傳檔；手機可加到主畫面 |
| iPhone、iPad App（iOS 17 以上） | v0.9.3，用 Safari 線上安裝，限開發者登記過的裝置 |
| Android App（Android 8 以上） | v0.9.3，下載 APK 安裝，不用先登記 |

## 功能

- **共用鍵盤滑鼠**：滑鼠推到螢幕邊緣就切換，鍵盤跟著過去；支援多螢幕與不同縮放比例。快速鍵：Ctrl＋Alt＋1 回到這台、2～9 切到各台、L 鎖定、0 打開切換選單、Home 緊急返回（Mac 按 ⌃⌥，緊急返回也可以按 ⌃⌥Esc）。
- **切換列**：滑鼠停在螢幕上緣（或下緣）正中間，就會出現可以下拉的切換列，直接選另一台或回到這台；看別台畫面時，全螢幕也能從切換列換台或離開。滑鼠切換用的切換列，兩台都要是 v0.9.2 以上。
- **Mac 與 Windows 混用**：Ctrl 與 ⌘ 自動對調，在 Mac 按 ⌘C，到 Windows 就是 Ctrl＋C。用 Windows 鍵盤操作 Mac 時，按一下 Shift 或 Ctrl＋空白鍵就能切換中英文。
- **只用一個螢幕**：在這台看別台的畫面並直接操作，可以全螢幕。
- **跨裝置剪貼簿**：文字、圖片、檔案，在這台複製，到另一台貼上。
- **傳檔**：把檔案拖到裝置上，或拖到螢幕邊緣的放置區。
- **跨網段連線**：自動打通（WebRTC）；沒有外網時可用 IP 直連；兩邊防火牆都很嚴時可自備 TURN 中繼。
- **使用者與權限**：單一公司、多位使用者，分開設定切換、看畫面、傳檔、配對、系統的權限（MariaDB）。
- **練習場**：兩台虛擬電腦，不用第二台裝置就能學會。
- **語音動態教學**：真人聲音，一步一步示範。
- **版本更新**：程式內檢查並安裝新版。

## 線上版

1. 電腦先安裝 Windows 或 Mac 版，在「配對裝置」按「產生配對碼」。
2. 用手機或另一台電腦的瀏覽器打開線上版，輸入 10 個數字，再到電腦上按「允許」。
3. 之後打開網頁就會自動連上，選電腦、按「看畫面並操作」。

- **手指操作**：點一下是左鍵，長按是右鍵，兩指滑動是捲動，兩指張開是放大；也可以換成像觸控板一樣移動游標。
- **打字**：用手機平常的輸入法，選好的字直接出現在電腦上；另有 Ctrl、Alt、方向鍵、F1–F12 等按鍵。
- 瀏覽器不能接管整台電腦的滑鼠鍵盤，「推到螢幕邊緣就切換」需要兩台都安裝電腦版。
- 沒有帳號，配對資料只存在那個瀏覽器。公用電腦用完，請到「系統 → 這台裝置」清除資料。
說明


https://github.com/user-attachments/assets/c6008665-2a65-470f-885b-610fd61e56f9


## 手機、平板 App（iPhone、iPad、Android）

畫面和線上版相同，另外多了：

- 電腦複製的內容直接放進手機剪貼簿；按「貼上」就把手機複製的內容貼到電腦。
- 在照片、檔案等 App 按「分享」，選「共用鍵鼠螢幕」，直接傳到電腦。
- 電腦傳來的檔案直接存在手機，關掉也還在：iPhone、iPad 在「檔案」App，Android 在「下載」的「共用鍵鼠螢幕」資料夾。
- Android 還可以分享文字，直接放進電腦的剪貼簿；返回鍵可以關閉對話框、離開全螢幕。
- 切到別的 App 再回來，幾秒內自動接回畫面；操作時螢幕不變暗。
- iPad 外接鍵盤：按 ⌘C，Windows 收到 Ctrl＋C。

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
- 會連線到哪些主機、怎麼關閉，見[隱私說明](PRIVACY.md)。

## Code signing policy

Windows 安裝檔目前沒有數位簽章，正準備向 SignPath Foundation 申請。簽章範圍、負責人與核准方式見 [Code signing policy](CODE_SIGNING.md)。

## Mac 第一次使用

程式會引導您打開兩個系統權限（系統設定 → 隱私權與安全性）：

- **輔助使用**：共用鍵盤與滑鼠。
- **螢幕與系統錄音**：讓別台看到這台的畫面。打開後要重新啟動本程式。

## Windows 裝不了安裝檔時

安裝檔目前沒有數位簽章。Windows 11 如果開著「智慧型應用程式控制」，會直接封鎖安裝檔，也不能單獨放行。這時可以改從原始碼執行，不必關閉這項防護。

先安裝 [Git](https://git-scm.com/) 和 [Python](https://www.python.org/)（3.12 以上、64 位元），再打開 PowerShell 依序執行：

```powershell
git clone https://github.com/achir1015/zms-sharekvm.git
cd zms-sharekvm
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python tools\fetch_mariadb.py      # 從官方網站取得 MariaDB
.venv\Scripts\python tools\init_db_local.py      # 建立資料庫，只需要跑一次
.venv\Scripts\pythonw main.py                    # 開啟程式
```

- **以後開啟**：在同一個資料夾執行最後一行，或替它建立捷徑。
- **更新**：執行 `.venv\Scripts\python tools\update_local.py`。程式內的「版本更新」會下載安裝檔，一樣會被封鎖。
- **開機自動啟動**：程式內的開關只給安裝版用。請按 `Win + R` 輸入 `shell:startup`，在打開的資料夾放一個捷徑，目標是 `.venv\Scripts\pythonw.exe`，後面加上 `main.py --min`（路徑都要寫完整）。
- **資料位置**：帳號、設定與資料庫都在這個資料夾的 `data`，請不要刪除或分享。
- MariaDB 等元件也沒有簽章，能不能執行由 Windows 判斷，不保證每台電腦都可以。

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

iPhone／iPad：在 Mac 執行 `bash apps/ios/sync.sh`，再用 Xcode 開啟；打包 .ipa 用 `apps/ios/build-ipa.sh`。

Android：`python apps/android/build.py`（不用 Gradle；JDK 17 與 Android SDK 的位置寫在 `apps/android/local.properties`），產生 `dist-android/ZMSShareKVM-android.apk`。

macOS：`bash tools/mac_in_terminal.sh`（打包、簽章、公證），輸入測試 `tools/test_input_mac.py`。

MariaDB 放在 `packaging/mariadb`（不進 git），第一次建置前執行 `python tools/fetch_mariadb.py` 從官方網站取得。

功能設計參考 Deskflow、Mousehop、MyKVM、MotionDuo、Hopover 的概念，程式全部重新撰寫。授權見 [LICENSE](LICENSE)，內附的第三方元件見 [THIRD-PARTY.md](THIRD-PARTY.md)。
