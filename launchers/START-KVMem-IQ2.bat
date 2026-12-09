@echo off
setlocal
title KVMem - Qwen4-35B-A3B GSQ-RCO IQ2_S (low memory)
chcp 65001 >nul
cd /d "%~dp0kvmem-v0.20.poly1"

echo ============================================================
echo  KVMem 0.20.poly1  /  Qwen4-35B-A3B GSQ-RCO IQ2_S
echo  API : http://127.0.0.1:18200/v1   (model: kvmem-qwen4-iq2s)
echo  主干 12.47 GiB (比 IQ3_XXS 再省 2 GiB)，实测 34-40 tok/s
echo  Close this window to stop the service.
echo ============================================================
echo.

"%~dp0kvmem-v0.20.poly1\runtime\python\python.exe" -X utf8 tools\polystrata\server.py ^
 --source backends\polystrata ^
 --worker workers\polystrata\strata-poly.exe ^
 --model "%~dp0models\Qwen4-GSQ-RCO-IQ2_S\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf" ^
 --gpu GPU-00000000-0000-0000-0000-000000000000 ^
 --kvmem-block-tokens 32 ^
 --thinking-mode on --thinking-budget 0 --reasoning-effort low --preserve-thinking ^
 --budget 24576 --sink 8192 --recent 2048 ^
 --host 127.0.0.1 --port 18200 --host-mib 2048 ^
 --prefill 512 --context 262144 --reserve 3072 ^
 --vram-reserve-mib 256 --concurrency 1 --max-tokens 0 --retained-sessions 2 ^
 --model-alias kvmem-qwen4-iq2s ^
 --kv-type q8_0 --mtp-drafts 2 ^
 --query-scorer page-softmax --score-agg mean --graph-alpha 0.2 --no-lrfu ^
 --query-max-tokens 512 --replay-max-tokens 2048 ^
 -- --elastic-experts-headroom --elastic-headroom-mib 1024 --elastic-physical-reserve-mib 512

echo.
echo Service stopped (exit code %errorlevel%).
pause
