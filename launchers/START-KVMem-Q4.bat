@echo off
setlocal
title KVMem - Qwen4-35B-A3B UD-Q4_K_M
cd /d "%~dp0kvmem-v0.20.poly1"

echo ============================================================
echo  KVMem 0.20.poly1  /  Qwen4-35B-A3B UD-Q4_K_M  (32.77 GiB)
echo  API   : http://127.0.0.1:18200/v1
echo  Model : kvmem-qwen4-35b-a3b
echo  Reference tier: original 4-bit weights, ~5 tok/s (RAM bound).
echo  Close this window to stop the service.
echo ============================================================
echo.

"%~dp0kvmem-v0.20.poly1\runtime\python\python.exe" -X utf8 "%~dp0..\stop-kvmem.py"

start "" /b "%~dp0kvmem-v0.20.poly1\runtime\python\python.exe" -X utf8 "%~dp0..\ui\uiserver.py"
timeout /t 1 >nul
start "" http://127.0.0.1:18201/


"%~dp0kvmem-v0.20.poly1\runtime\python\python.exe" -X utf8 tools\polystrata\server.py ^
 --source backends\polystrata ^
 --worker workers\polystrata\strata-poly.exe ^
 --model "%~dp0models\Qwen4-35B-A3B-UD-Q4_K_M\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf" ^
 --gpu GPU-00000000-0000-0000-0000-000000000000 ^
 --kvmem-block-tokens 32 ^
 --thinking-mode on --thinking-budget 0 --reasoning-effort low --preserve-thinking ^
 --budget 32768 --sink 10240 ^
 --host 127.0.0.1 --port 18200 --host-mib 4096 ^
 --prefill 512 --context 262144 --reserve 4096 ^
 --vram-reserve-mib 256 --concurrency 1 --max-tokens 0 --retained-sessions 2 ^
 --model-alias kvmem-qwen4-35b-a3b ^
 --kv-type q8_0 --mtp-drafts 2 ^
 --query-scorer page-softmax --score-agg mean --graph-alpha 0.2 --no-lrfu ^
 --query-max-tokens 512 --replay-max-tokens 2048 ^
 -- --elastic-experts-headroom --elastic-headroom-mib 1024 --elastic-physical-reserve-mib 512

echo.
echo Service stopped (exit code %errorlevel%).
pause
