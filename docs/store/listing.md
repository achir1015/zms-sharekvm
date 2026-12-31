# Microsoft Store 上架資料

產品：資料助秘共用鍵盤滑鼠螢幕工具（Store ID 9N8GXXDBRPZS）　語言：繁體中文（台灣）

## 基本設定

| 項目 | 內容 |
| --- | --- |
| 價格 | 免費，沒有程式內購買 |
| 類別 | 公用程式與工具（Utilities + tools） |
| 網站 | https://achir1015.github.io/zms-sharekvm/ |
| 支援 | https://github.com/achir1015/zms-sharekvm/issues |
| 隱私說明 | https://github.com/achir1015/zms-sharekvm/blob/main/PRIVACY.md |
| 系統需求 | Windows 10 版本 2004 以上或 Windows 11，64 位元；滑鼠、鍵盤 |

## 簡短說明

多台電腦共用一組鍵盤和滑鼠。把滑鼠推到螢幕邊緣，就能操作旁邊那台電腦；也能看另一台的畫面、跨裝置複製貼上和傳檔。Windows 與 Mac 可以混用，不同網段也能連線。免費、沒有廣告。

## 完整說明

桌上有兩、三台電腦，卻要換來換去用不同的鍵盤滑鼠嗎？安裝這個工具並完成配對後，一組鍵盤滑鼠就能操作全部的電腦。

【主要功能】
・共用鍵盤滑鼠：滑鼠推到螢幕邊緣就切換到旁邊那台，鍵盤跟著過去。
・切換列：滑鼠停在螢幕上緣正中間，可以下拉選擇另一台，或回到這台。
・只用一個螢幕：在這台看另一台的畫面並直接操作，可以全螢幕。
・跨裝置剪貼簿：文字、圖片、檔案，在這台複製，到另一台貼上。
・傳檔：把檔案拖到裝置上就傳過去。
・Windows 與 Mac 混用：Ctrl 與 ⌘ 自動對調。
・跨網段連線：不在同一個網路也能連；沒有外網時可用 IP 直接連線。
・使用者與權限：可以分開設定誰能切換、看畫面、傳檔、配對。
・練習場：用兩台虛擬電腦練習，不需要第二台裝置。
・語音教學：真人聲音，一步一步示範。

【怎麼開始】
1. 每台電腦都安裝本程式，建立這台電腦的帳號。
2. 在其中一台打開「配對裝置」，按「產生配對碼」。
3. 在另一台輸入這 10 個數字，再回到第一台按「允許」。
4. 在「主控台」把螢幕拖到實際擺放的位置。
5. 把滑鼠推到螢幕邊緣，就會跑到另一台。
想先試試看，可以打開「練習場」。隨時按 Ctrl＋Alt＋Home，就能回到這台電腦。

手機、平板可以用瀏覽器打開線上版，看電腦畫面並操作。Mac 版請到本程式的網站下載。

【安全與隱私】
・配對要輸入 10 個數字，出碼的那台還要按「允許」。
・裝置之間點對點加密連線，畫面、剪貼簿和檔案不經過開發者。
・不記錄按了哪些鍵，沒有廣告，沒有使用統計。
・配對與連線時，會使用公用的牽線伺服器，它們看得到 IP 位址，但看不到內容。詳見隱私說明。

【做不到的事】
・Windows 的「使用者帳戶控制」確認畫面和鎖定畫面，不能從另一台操作。
・以系統管理員身分執行的視窗，不能從另一台操作。
・介面目前只有繁體中文。

【請注意】
移除本程式時，Windows 會一併刪除帳號、配對和紀錄。移除之前，請先在「系統」備份。

開發：吳玉柱 先生 與 Claude AI Opus 5.6

## 產品功能（每行一項）

滑鼠推到螢幕邊緣，就切換到另一台電腦
Windows 與 Mac 混用，Ctrl 與 ⌘ 自動對調
在這台看另一台的畫面並直接操作
文字、圖片、檔案跨裝置複製貼上
拖曳檔案就能傳到另一台
不同網段也能連線，裝置之間加密
可以設定每位使用者與每台裝置的權限
練習場與真人語音教學

## 搜尋字詞（最多 7 個）

共用鍵盤、共用滑鼠、KVM、遠端操作、跨裝置剪貼簿、傳檔、多台電腦

## 截圖與說明文字

| 檔案 | 說明文字 |
| --- | --- |
| 1-home.png | 主控台：把螢幕拖到實際擺放的位置，滑鼠就從那個方向移過去 |
| 2-practice.png | 練習場：用兩台虛擬電腦練習，不需要第二台裝置 |
| 3-devices.png | 配對裝置：輸入 10 個數字，並分開設定每台的權限 |
| 4-files.png | 剪貼簿與傳檔：複製貼上、拖曳傳檔，都有紀錄 |
| 5-guide.png | 語音教學：真人聲音，一步一步示範 |

商店圖示：icon-300.png（300×300）

## runFullTrust 用途說明（貼到「受限制的功能」）

This is a classic Win32 desktop application packaged as MSIX. It needs runFullTrust because its core feature, sharing one keyboard and mouse between the user's own paired computers, uses Win32 APIs that are not available to sandboxed apps: low-level keyboard and mouse hooks (SetWindowsHookEx) to detect when the pointer reaches the screen edge, SendInput to replay input received from a paired computer, desktop capture so the user can view a paired computer, and clipboard access for copy and paste between devices. It also runs a bundled local MariaDB process that listens only on 127.0.0.1 and stores accounts, pairings and settings. The app does not request elevation, does not install drivers or services, and does not log keystrokes. A computer can only be controlled after the user pairs it with a 10-digit code and approves the request on that computer.

## 給審查人員的說明（Notes for certification）

The user interface is in Traditional Chinese. No online account is needed. One PC is enough to test the main feature.

1. Start the app. On first run, create a local account (any user name and password). It is stored only on this PC.
2. Open 練習場 (Practice, the fifth tab) and press the blue button. Two virtual computers appear to the left and right of your screen.
3. Push the mouse to the right edge of the screen. The pointer moves into the virtual Windows PC, and the keyboard types there.
4. Press Ctrl+Alt+Home at any time to return to this PC.
5. To test with two PCs: install the app on both, open 配對裝置 (Devices, second tab), press 產生配對碼 (Generate code) on the first PC, enter the 10 digits on the second PC, then press 允許 (Allow) on the first PC. Windows may ask to allow network access.

UAC prompts, the lock screen and elevated windows cannot be controlled remotely. This is by design. Updates are handled by the Store.
