/* 語音動態教學的內容（tools/make_voice.py 也會讀這個檔，產生每一句的真人語音 MP3）。
 * sel：聚光框指出的地方；do：講這一句之前先做的動作
 *   go:頁面[:參數]、sub:子分頁、click:選擇器
 * mac：在 Mac 上改唸這一句（語音檔名多 -mac）；only：這一課只在哪個版本出現（見 guide.js lessonList）
 * 注意：句子裡不要用半形引號（make_voice.py 會把單引號換成雙引號來讀）。 */
window.KM_LESSONS = [
  { id: 'start', title: '認識主控台', desc: '共用開關、螢幕排列、紀錄', only: 'desktop', steps: [
    { sel: '.brand', do: 'go:home', say: '歡迎使用資料助秘共用鍵盤滑鼠螢幕工具！我是小柯，接下來用語音一步一步帶你認識這套工具。' },
    { sel: '#kvStatus', do: '', say: '這裡告訴你，現在鍵盤和滑鼠正在操作哪一台。左邊的開關，可以隨時暫停或繼續共用。' },
    { sel: '#kvBoard', do: '', say: '這是螢幕排列。每台電腦在桌上怎麼擺，就把它拖到一樣的位置，滑鼠就會從那個方向移過去。' },
    { sel: '#kvDevs', do: '', say: '下面是所有裝置，可以直接按切換過去、看畫面，或是傳檔案。' },
  ] },
  { id: 'macperm', title: '開啟 Mac 權限', desc: '輔助使用、螢幕錄製', only: 'mac', steps: [
    { sel: '#macPerm', do: 'go:admin:machine', say: '在 Mac 上第一次使用，要先打開兩個系統權限。按去開啟，系統設定會自動跳出來，在清單裡找到這個程式，把右邊的開關打開。' },
    { sel: '#macPerm', do: '', say: '輔助使用，是為了共用鍵盤和滑鼠。螢幕與系統錄音，是為了讓別台看到這台的畫面，打開之後，記得把這個程式重新啟動。' },
  ] },
  { id: 'practice', title: '先用虛擬電腦練習', desc: '不用第二台電腦就能練習', only: 'desktop', steps: [
    { sel: '#pracGo', do: 'go:practice', say: '還沒有第二台電腦也沒關係。在練習場按開啟虛擬電腦，畫面上就會多出兩台練習用的電腦。' },
    { sel: '#pracStage', do: '', say: '把滑鼠一直往螢幕右邊推，就會進到虛擬的 Windows 電腦；往左邊推，就會進到虛擬的 Mac。' },
    { sel: '#pracNext', do: '', say: '照著上面的提示一項一項做，完成會自動打勾。如果卡住了，按 Control 加 Alt 加 Home，一定會回到這台電腦。', mac: '照著上面的提示一項一項做，完成會自動打勾。如果卡住了，按 Control 加 Option 加 Escape，一定會回到這台 Mac。' },
  ] },
  { id: 'pair', title: '配對另一台電腦', desc: '配對碼、固定碼、IP 直連', only: 'desktop', steps: [
    { sel: '#pairMake', do: 'go:devices', say: '要連接另一台電腦，兩台都要安裝這個程式。在其中一台按產生配對碼，畫面會出現十個數字。' },
    { sel: '#pairJoin', do: '', say: '在另一台輸入這十個數字，再按加入。最後回到第一台按允許，就配對完成了。以後開機會自動連上，不用再輸入。' },
    { sel: '#pairFixed', do: '', say: '如果都是自己的電腦，也可以每台輸入同一組固定碼，就會自動連在一起。知道固定碼的人就能操作你的電腦，所以要當成密碼保管。' },
    { sel: '#pairDirect', do: '', say: '兩台電腦在不同的網段，一樣會自動打通。如果公司沒有對外網路，可以打開 I P 直連，輸入對方的位址來連線。' },
    { sel: '#pairList', do: '', say: '每一台裝置都能分開設定：能不能操作這台、看畫面、同步剪貼簿，還有收它的檔案。' },
  ] },
  { id: 'switch', title: '切換鍵盤滑鼠', desc: '推到邊緣、快速鍵、鎖定', only: 'desktop', steps: [
    { sel: '#kvBoard', do: 'go:home', say: '配對好以後，把滑鼠推到螢幕邊緣，就會跑到旁邊那台，鍵盤也會跟著過去。推回來，就回到這台。' },
    { sel: '#kvBoard', do: '', say: '也可以用快速鍵：按 Control 加 Alt 加 1 回到這台，加 2 到 9 切換到其他台，號碼就寫在螢幕圖上。', mac: '也可以用快速鍵：按 Control 加 Option 加 1 回到這台，加 2 到 9 切換到其他台，號碼就寫在螢幕圖上。' },
    { sel: '#kvLock', do: '', say: '玩遊戲或畫圖的時候，不希望滑鼠跑掉，就按鎖定。再按一次就解除。' },
  ] },
  { id: 'files', title: '剪貼簿與傳檔', desc: '複製貼上、拖曳傳檔', only: 'desktop', steps: [
    { sel: '#fileClip', do: 'go:files', say: '在這台按 Control C 複製，到另一台按 Control V 就能貼上，文字、圖片和檔案都可以。', mac: '在這台按 Command C 複製，到另一台一樣可以貼上，文字、圖片和檔案都行。如果另一台是 Windows，這台的 Command 鍵會自動變成 Control 鍵。' },
    { sel: '#fileZones', do: '', say: '要傳檔案，就把檔案拖到裝置上。平常也可以直接拖著檔案靠近螢幕邊緣，放到出現的放置區，就會傳過去。' },
  ] },
  { id: 'view', title: '只用一個螢幕', desc: '看別台的畫面並直接操作', only: 'desktop', steps: [
    { sel: '#viewBar', do: 'go:view', say: '如果桌上只有一個螢幕，就用看畫面。選擇要看的電腦，再按開始看。' },
    { sel: '#viewStage', do: '', say: '對方的畫面會出現在這裡。點一下畫面，就能用這台的滑鼠和鍵盤操作它，也可以放大成全螢幕。' },
  ] },
  { id: 'admin', title: '設定與更新', desc: '開機啟動、權限、版本更新', only: 'desktop', steps: [
    { sel: '.subtabs', do: 'go:admin', say: '在系統裡，可以檢查更新、建立桌面捷徑，也能設定開機自動啟動、切換的靈敏度，還有每位同事的使用權限。' },
    { sel: '#btnGuide', do: '', say: '以後想再聽一次，隨時按右上角的語音教學。祝你使用愉快！' },
  ] },
  /* ---- 線上版、手機：local＝全部；touch＝手指操作；mouse＝電腦瀏覽器 ---- */
  { id: 'w-start', title: '認識線上版', desc: '不用安裝就能操作電腦', only: 'local', steps: [
    { sel: '.brand', do: 'go:home', say: '歡迎使用資料助秘共用鍵盤滑鼠螢幕工具的線上版！我是小柯。不用安裝，打開網頁就能看電腦的畫面，而且可以直接操作。' },
    { sel: '#kvDevs', do: '', say: '配對好的電腦會出現在這裡。每一台都可以看畫面並操作、傳檔案，或是把剪貼簿送過去。' },
    { sel: '#webNote', do: '', say: '要注意，瀏覽器沒有辦法接管整台電腦的滑鼠和鍵盤。如果想把滑鼠推到螢幕邊緣就換到另一台，兩台都要安裝電腦版。' },
  ] },
  { id: 'w-pair', title: '配對電腦', desc: '輸入 10 個數字', only: 'local', steps: [
    { sel: '#pairJoin', do: 'go:devices', say: '第一次要先配對。在電腦版打開配對裝置，按產生配對碼，把畫面上的十個數字輸入到這裡，再按加入。' },
    { sel: '#pairJoin', do: '', say: '接著回到電腦前面，按允許，就完成了。以後打開這個網頁，就會自動連上。' },
    { sel: '#pairFixed', do: '', say: '如果電腦已經設定了固定碼，在這裡輸入同一組，也會自動連在一起。固定碼就像密碼，不要告訴別人。' },
  ] },
  { id: 'w-view', title: '看畫面並操作', desc: '用滑鼠鍵盤操作對方電腦', only: 'mouse', steps: [
    { sel: '#viewBar', do: 'go:view', say: '在看畫面這一頁，選擇電腦，再按開始看，對方的畫面就會出現。' },
    { sel: '#viewStage', do: '', say: '點一下畫面，就能用你的滑鼠和鍵盤操作它。在畫面上按貼上的快速鍵，會把你這台複製的內容，直接貼到對方電腦。' },
    { sel: '#viewKb', do: '', say: '有些按鍵會被瀏覽器攔下來，例如切換視窗。這時候按這個按鍵的按鈕，就會出現特殊按鍵可以用。' },
  ] },
  { id: 'w-touch', title: '用手指操作電腦', desc: '點、拖曳、捲動、放大、打字', only: 'touch', steps: [
    { sel: '#viewBar', do: 'go:view', say: '在看畫面這一頁，選擇電腦，再按開始看，對方的畫面就會出現。手機橫著拿，會看得比較大。' },
    { sel: '#viewStage', do: '', say: '點一下就是按左鍵，長按就是按右鍵。用兩根手指上下滑動可以捲動，兩根手指張開可以放大畫面。' },
    { sel: '#viewStage', do: '', say: '要拖曳東西，就先點一下，再馬上按住同一個地方拖動。' },
    { sel: '#kbIn', do: '', say: '要打字，就點這個格子，用平常的輸入法打字，選好的字會直接出現在對方電腦上。' },
    { sel: '#kbBar', do: '', say: '下面這一排是電腦才有的按鍵，像是複製、貼上，還有方向鍵，可以左右滑動看到更多。如果覺得字太小點不準，可以換成觸控板，用手指移動游標。' },
  ] },
  { id: 'w-files', title: '剪貼簿與傳檔', desc: '和電腦互傳內容', only: 'local', steps: [
    { sel: '#fileZones', do: 'go:files', say: '要傳檔案到電腦，就在裝置下面按選檔案。電腦傳過來的檔案，也會出現在這一頁，記得按儲存。' },
    { sel: '#fileClip', do: '', say: '在電腦上複製的文字和圖片，會自動送到這裡。要把這台的內容送過去，就按送出這台剪貼簿的內容。' },
  ] },
  { id: 'w-practice', title: '用虛擬電腦練習', desc: '不用配對就能練習', only: 'local', steps: [
    { sel: '#pracGo', do: 'go:practice', say: '還沒有配對電腦，也可以先練習。按開始操作虛擬電腦，會打開一台練習用的電腦，照著提示一項一項做。' },
    { sel: '#pracTasks', do: '', say: '完成的項目會自動打勾。全部做完，操作真的電腦就沒問題了。' },
  ] },
  { id: 'w-admin', title: '設定與清除資料', desc: '畫質、加到主畫面、清除', only: 'local', steps: [
    { sel: '.subtabs', do: 'go:admin', say: '在系統裡，可以檢查更新，也可以把這個網頁加到主畫面，之後就像一般的程式一樣打開。' },
    { sel: '#webWipe', do: 'sub:web', say: '如果是用別人的電腦或公用電腦，用完一定要按清除資料，別人才不能連到你的電腦。' },
    { sel: '#btnGuide', do: '', say: '以後想再聽一次，隨時按右上角的語音教學。祝你使用愉快！' },
  ] },
];
