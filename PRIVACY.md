# 隱私說明 Privacy policy

[English](#english)

## 中文

本程式沒有廣告、沒有使用統計，也不會把您的資料傳給開發者。

**只留在您裝置上的資料**：帳號、設定、配對的裝置、操作紀錄、傳檔紀錄。電腦版存在這台電腦的 MariaDB，線上版與手機版存在瀏覽器或 App 裡。不記錄按了哪些鍵；剪貼簿的文字、圖片只經過記憶體；複製的檔案暫存三天後刪除。

**您配對的裝置之間**：滑鼠鍵盤操作、畫面、剪貼簿、檔案，以點對點加密連線直接傳送，不經過開發者。

**會連線的外部主機**

| 時機 | 主機 | 對方看得到什麼 | 怎麼關閉 |
| --- | --- | --- | --- |
| 打開電腦版時檢查新版本；按「檢查更新」；下載新版 | api.github.com、github.com | IP 位址、程式名稱 | 安裝時不勾「自動檢查新版本」，或在「系統 → 這台電腦」關閉。Microsoft Store 版由 Store 更新，不會連線檢查 |
| 配對過程中，以及配對後讓裝置互相找到 | 0.peerjs.com、broker.emqx.io、broker.hivemq.com | IP 位址、隨機代號、加密過的連線資料 | 在「系統 → 連線」改用自架的伺服器；沒有配對就不會連線 |
| 建立點對點連線 | stun.l.google.com、stun.cloudflare.com | IP 位址 | 沒有配對就不會連線 |
| 您自己填了 TURN 中繼伺服器 | 您填的主機 | IP 位址、加密過的內容 | 清空該設定 |
| 使用線上版、手機安裝頁、手機版檢查更新 | achir1015.github.io（GitHub Pages） | IP 位址、瀏覽器資訊 | 不使用線上版；手機版打開時會檢查 |

這些主機由各自的公司經營，適用它們自己的隱私權政策，請到各家網站查看：[GitHub](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement)、[PeerJS](https://peerjs.com/)、[EMQX](https://www.emqx.com/)、[HiveMQ](https://www.hivemq.com/)、[Google](https://policies.google.com/privacy)、[Cloudflare](https://www.cloudflare.com/privacypolicy/)。

**刪除資料**：解除安裝不會刪除資料，請自行刪除 `%LOCALAPPDATA%\ZMSShareKVM`（Mac 的位置顯示在程式裡）。線上版在「系統 → 這台裝置」清除。Microsoft Store 版相反：移除程式時，Windows 會一併刪除資料，請先備份。

有問題請到 [GitHub Issues](https://github.com/achir1015/zms-sharekvm/issues) 提出。

## English

This program has no advertising and no usage analytics, and it does not send your data to the developer.

**Kept on your device only:** accounts, settings, paired devices, the activity log and the transfer log. The desktop version stores them in a local MariaDB database, the web and mobile versions in the browser or app. Keystrokes are not logged. Clipboard text and images only pass through memory. Copied files are cached and deleted after three days.

**Between the devices you pair:** mouse and keyboard input, screen images, clipboard content and files travel over an encrypted peer-to-peer connection. They do not pass through the developer.

**External hosts contacted**

| When | Host | What the host can see | How to turn it off |
| --- | --- | --- | --- |
| Checking for a new version when the desktop version opens; pressing "Check for updates"; downloading an update | api.github.com, github.com | IP address, program name | Clear the update-check option in the installer, or turn it off in System → This computer. The Microsoft Store version is updated by the Store and does not make this check |
| While pairing, and afterwards so paired devices can find each other | 0.peerjs.com, broker.emqx.io, broker.hivemq.com | IP address, random identifiers, encrypted connection data | Enter your own server in System → Connection. Nothing is contacted while unpaired |
| Setting up the peer-to-peer connection | stun.l.google.com, stun.cloudflare.com | IP address | Nothing is contacted while unpaired |
| Only if you enter your own TURN relay | The host you enter | IP address, encrypted content | Clear that setting |
| Using the web version or the mobile install pages; update check in the mobile apps | achir1015.github.io (GitHub Pages) | IP address, browser information | Do not use the web version; the mobile apps check when they open |

These hosts are run by their own operators under their own privacy policies, linked above.

**Deleting your data:** uninstalling keeps your data. Delete `%LOCALAPPDATA%\ZMSShareKVM` yourself to remove it. The Microsoft Store version is different: Windows deletes its data when you uninstall it, so make a backup first.
