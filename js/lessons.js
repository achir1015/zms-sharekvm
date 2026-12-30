/* 語音動態教學的內容（tools/make_voice.py 也會讀這個檔，產生每一句的真人語音 MP3）。
 * sel：聚光框指出的地方；do：講這一句之前先做的動作
 *   go:頁面[:參數]、sub:子分頁、click:選擇器
 * mac：在 Mac 上改唸這一句（語音檔名多 -mac）；only:'mac' 只有 Mac 才有的課
 * 注意：句子裡不要用半形引號（make_voice.py 會把單引號換成雙引號來讀）。 */
window.KM_LESSONS = [
  { id: 'start', title: '認識主控台', desc: '共用開關、螢幕排列、紀錄', steps: [
    { sel: '.brand', do: 'go:home', say: '歡迎使用資料助秘共用鍵盤滑鼠螢幕工具！我是小柯，接下來用語音一步一步帶你認識這套工具。' },
    { sel: '#kvStatus', do: '', say: '這裡告訴你，現在鍵盤和滑鼠正在操作哪一台。左邊的開關，可以隨時暫停或繼續共用。' },
    { sel: '#kvBoard', do: '', say: '這是螢幕排列。每台電腦在桌上怎麼擺，就把它拖到一樣的位置，滑鼠就會從那個方向移過去。' },
    { sel: '#kvDevs', do: '', say: '下面是所有裝置，可以直接按切換過去、看畫面，或是傳檔案。' },
  ] },
  { id: 'macperm', title: '開啟 Mac 權限', desc: '輔助使用、螢幕錄製', only: 'mac', steps: [
    { sel: '#macPerm', do: 'go:admin:machine', say: '在 Mac 上第一次使用，要先打開兩個系統權限。按去開啟，系統設定會自動跳出來，在清單裡找到這個程式，把右邊的開關打開。' },
    { sel: '#macPerm', do: '', say: '輔助使用，是為了共用鍵盤和滑鼠。螢幕與系統錄音，是為了讓別台看到這台的畫面，打開之後，記得把這個程式重新啟動。' },
  ] },
  { id: 'practice', title: '先用虛擬電腦練習', desc: '不用第二台電腦就能練習', steps: [
    { sel: '#pracGo', do: 'go:practice', say: '還沒有第二台電腦也沒關係。在練習場按開啟虛擬電腦，畫面上就會多出兩台練習用的電腦。' },
    { sel: '#pracStage', do: '', say: '把滑鼠一直往螢幕右邊推，就會進到虛擬的 Windows 電腦；往左邊推，就會進到虛擬的 Mac。' },
    { sel: '#pracNext', do: '', say: '照著上面的提示一項一項做，完成會自動打勾。如果卡住了，按 Control 加 Alt 加 Home，一定會回到這台電腦。', mac: '照著上面的提示一項一項做，完成會自動打勾。如果卡住了，按 Control 加 Option 加 Escape，一定會回到這台 Mac。' },
  ] },
  { id: 'pair', title: '配對另一台電腦', desc: '配對碼、固定碼、IP 直連', steps: [
    { sel: '#pairMake', do: 'go:devices', say: '要連接另一台電腦，兩台都要安裝這個程式。在其中一台按產生配對碼，畫面會出現十個數字。' },
    { sel: '#pairJoin', do: '', say: '在另一台輸入這十個數字，再按加入。最後回到第一台按允許，就配對完成了。以後開機會自動連上，不用再輸入。' },
    { sel: '#pairFixed', do: '', say: '如果都是自己的電腦，也可以每台輸入同一組固定碼，就會自動連在一起。知道固定碼的人就能操作你的電腦，所以要當成密碼保管。' },
    { sel: '#pairDirect', do: '', say: '兩台電腦在不同的網段，一樣會自動打通。如果公司沒有對外網路，可以打開 I P 直連，輸入對方的位址來連線。' },
    { sel: '#pairList', do: '', say: '每一台裝置都能分開設定：能不能操作這台、看畫面、同步剪貼簿，還有收它的檔案。' },
  ] },
  { id: 'switch', title: '切換鍵盤滑鼠', desc: '推到邊緣、快速鍵、鎖定', steps: [
    { sel: '#kvBoard', do: 'go:home', say: '配對好以後，把滑鼠推到螢幕邊緣，就會跑到旁邊那台，鍵盤也會跟著過去。推回來，就回到這台。' },
    { sel: '#kvBoard', do: '', say: '也可以用快速鍵：按 Control 加 Alt 加 1 回到這台，加 2 到 9 切換到其他台，號碼就寫在螢幕圖上。', mac: '也可以用快速鍵：按 Control 加 Option 加 1 回到這台，加 2 到 9 切換到其他台，號碼就寫在螢幕圖上。' },
    { sel: '#kvLock', do: '', say: '玩遊戲或畫圖的時候，不希望滑鼠跑掉，就按鎖定。再按一次就解除。' },
  ] },
  { id: 'files', title: '剪貼簿與傳檔', desc: '複製貼上、拖曳傳檔', steps: [
    { sel: '#fileClip', do: 'go:files', say: '在這台按 Control C 複製，到另一台按 Control V 就能貼上，文字、圖片和檔案都可以。', mac: '在這台按 Command C 複製，到另一台一樣可以貼上，文字、圖片和檔案都行。如果另一台是 Windows，這台的 Command 鍵會自動變成 Control 鍵。' },
    { sel: '#fileZones', do: '', say: '要傳檔案，就把檔案拖到裝置上。平常也可以直接拖著檔案靠近螢幕邊緣，放到出現的放置區，就會傳過去。' },
  ] },
  { id: 'view', title: '只用一個螢幕', desc: '看別台的畫面並直接操作', steps: [
    { sel: '#viewBar', do: 'go:view', say: '如果桌上只有一個螢幕，就用看畫面。選擇要看的電腦，再按開始看。' },
    { sel: '#viewStage', do: '', say: '對方的畫面會出現在這裡。點一下畫面，就能用這台的滑鼠和鍵盤操作它，也可以放大成全螢幕。' },
  ] },
  { id: 'admin', title: '設定與更新', desc: '開機啟動、權限、版本更新', steps: [
    { sel: '.subtabs', do: 'go:admin', say: '在系統裡，可以檢查更新、建立桌面捷徑，也能設定開機自動啟動、切換的靈敏度，還有每位同事的使用權限。' },
    { sel: '#btnGuide', do: '', say: '以後想再聽一次，隨時按右上角的語音教學。祝你使用愉快！' },
  ] },
];
