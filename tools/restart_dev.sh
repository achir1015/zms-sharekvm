#!/bin/sh
# 開發用：重開兩個測試實例（只停佔用 9051、9052 的程式與它們的資料庫）。用法：sh tools/restart_dev.sh [real]；real＝第一台用真的滑鼠鍵盤
export PYTHONUTF8=1
for p in 9051 9052; do
  P=$(netstat -ano | grep "127.0.0.1:$p .*LISTEN" | awk '{print $5}' | head -1)
  if [ -n "$P" ]; then
    M=$(powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"ParentProcessId=$P\").ProcessId" | tr -d '\r')
    taskkill //F //PID $P >/dev/null; for m in $M; do taskkill //F //PID $m >/dev/null 2>&1; done
  fi
done
sleep 1
if [ "$1" = real ]; then (.venv/Scripts/python tools/dev_server.py 9051 > data/dev.log 2>&1 &); else (.venv/Scripts/python tools/isolated_dev.py 9051 devdata > data/dev.log 2>&1 &); fi
sleep 3
(.venv/Scripts/python tools/isolated_dev.py 9052 devdata2 fake > data/dev2.log 2>&1 &)
for p in 9051 9052; do for i in $(seq 1 30); do curl -s "http://127.0.0.1:$p/api/state?k=dev" | grep -q '"ready": true' && break; sleep 1; done; echo "$p ready"; done
