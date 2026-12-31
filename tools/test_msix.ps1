# 在 GitHub 的拋棄式建置機測試 Store 版：先裝一般版並建立帳號，再裝 Store 版，確認資料帶過來、兩版不會同時執行。
# 會安裝與移除程式，不要在自己的電腦執行。
$ErrorActionPreference = 'Stop'
if (-not $env:GITHUB_ACTIONS) { throw '只能在 GitHub Actions 執行' }
New-Item msix-test -ItemType Directory -Force | Out-Null
$legacy = "$env:LOCALAPPDATA\ZMSShareKVM"
function Kill-App { taskkill /IM ZMSShareKVM.exe /T /F 2>$null | Out-Null; Start-Sleep 3; taskkill /IM mariadbd.exe /F 2>$null | Out-Null; Start-Sleep 2 }
function Wait-State($port) {
  foreach ($i in 1..60) {
    Start-Sleep 1
    try { $s = Invoke-RestMethod "http://127.0.0.1:$port/api/state?k=dev" } catch { continue }
    if ($s.data.error) { throw $s.data.error }
    if ($s.data.ready) { return $s.data }
  }
  throw "port $port not ready"
}
trap {
  # 失敗時留下紀錄
  Get-ChildItem $legacy, "$env:LOCALAPPDATA\Packages\ZMS.ShareKVM.Test_*\LocalState\ZMSShareKVM" -Filter *.log -ErrorAction SilentlyContinue |
    ForEach-Object { "--- $($_.FullName)"; Get-Content $_.FullName -Tail 25 }
  Write-Host "::error::$_"; exit 1
}
function Check($ok, $text) { if (-not $ok) { throw "FAIL $text" }; "OK   $text" }

# 1. 一般版：安裝、建立帳號
$dir = "$env:RUNNER_TEMP\app"
$p = Start-Process (Get-Item dist-installer/*Setup*.exe).FullName "/CURRENTUSER /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$dir`"" -PassThru
$null = $p.Handle; if (-not $p.WaitForExit(120000)) { throw 'installer did not finish' }
Start-Sleep 5; Kill-App
# 安裝後自動打開的程式可能還在建立資料庫就被關掉：清掉不完整的資料，重新開始
Remove-Item $legacy -Recurse -Force
Start-Process "$dir\ZMSShareKVM.exe" '--web 9055'
$s = Wait-State 9055
Check (-not $s.store) '一般版不會被當成 Store 版'
$body = @{ uid = 'ci'; name = 'CI'; pw = 'ci-test-only'; password = 'ci-test-only' } | ConvertTo-Json
$r = Invoke-RestMethod 'http://127.0.0.1:9055/api/setup?k=dev' -Method Post -Body $body -ContentType 'application/json'
Check $r.ok '一般版建立帳號'
# 正常關閉資料庫，讓資料完整寫入
$st = Get-Content "$legacy\settings.json" -Raw | ConvertFrom-Json
& "$dir\mariadb\bin\mariadb-admin.exe" -h 127.0.0.1 -P $st.port -u $st.user "-p$($st.password)" shutdown
Start-Sleep 4; Kill-App
$before = (Get-FileHash "$legacy\settings.json").Hash

# 2. Store 版：安裝
$msix = (Get-Item dist-installer/*-test.msix).FullName
Add-AppxPackage -Path $msix -AllowUnsigned
$pkg = Get-AppxPackage ZMS.ShareKVM.Test
Check $pkg "安裝套件 $($pkg.PackageFullName)"
$data = "$env:LOCALAPPDATA\Packages\$($pkg.PackageFamilyName)\LocalState\ZMSShareKVM"

# 3. 帶入資料
Invoke-CommandInDesktopPackage -PackageFamilyName $pkg.PackageFamilyName -AppId App -Command "$($pkg.InstallLocation)\ZMSShareKVM.exe" -Args '--web 9056'
$s = Wait-State 9056
Check $s.store 'Store 版認得自己'
Check $s.has_users '帶入一般版的帳號'
Check (Test-Path "$data\settings.json") "資料放在套件的資料夾"
Check ((Get-FileHash "$legacy\settings.json").Hash -eq $before) '一般版的設定沒有更動'
$n = Get-Content "$data\settings.json" -Raw | ConvertFrom-Json
Check ($n.datadir -like "$data*") "資料庫在新位置"
$u = Invoke-RestMethod 'http://127.0.0.1:9056/api/update_check?k=dev&auto=1'
Check ($u.data.latest -and $u.data.note) '更新交給 Store'
Kill-App

# 4. 從開始功能表的方式打開（真正的視窗）
Start-Process "shell:AppsFolder\$($pkg.PackageFamilyName)!App"
$ok = $false
foreach ($i in 1..60) { Start-Sleep 1; if (Get-NetTCPConnection -LocalPort 48121 -State Listen -ErrorAction SilentlyContinue) { $ok = $true; break } }
Check $ok "視窗版啟動（$i 秒）"
Start-Sleep 15
$procs = Get-CimInstance Win32_Process -Filter "Name='ZMSShareKVM.exe' or Name='mariadbd.exe'" | Select-Object ProcessId, CommandLine
$procs | Format-List | Out-String -Width 300 | Set-Content msix-test/processes.txt
Check ($procs.CommandLine -match '--inputd') '輸入小程序執行中'
Check ($procs.CommandLine -match 'mariadbd') '資料庫執行中'
$w = Get-Process ZMSShareKVM | Where-Object MainWindowTitle
Check $w "視窗標題：$($w.MainWindowTitle)"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [Windows.Forms.SystemInformation]::VirtualScreen
$bmp = New-Object Drawing.Bitmap $b.Width, $b.Height
[Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [Drawing.Point]::Empty, $b.Size)
$bmp.Save("$PWD\msix-test\window.png")
Copy-Item "$data\app.log" msix-test/ -ErrorAction SilentlyContinue

# 5. Store 版開著時，一般版不能再開一份
$old = Start-Process "$dir\ZMSShareKVM.exe" -PassThru
Check ($old.WaitForExit(30000)) '一般版發現 Store 版開著，自己結束'
Kill-App

# 6. 移除
Remove-AppxPackage $pkg.PackageFullName
Start-Sleep 3
Check (-not (Get-AppxPackage ZMS.ShareKVM.Test)) '移除套件'
Check (Test-Path "$legacy\mariadb") '一般版的資料還在'
"已移除套件資料：$(-not (Test-Path $data))"
exit 0
