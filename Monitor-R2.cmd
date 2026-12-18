@echo off
title Netra Screen - Live training monitor
cd /d "%~dp0"
powershell.exe -NoProfile -Command "while ($true) {Clear-Host; Get-Date; nvidia-smi --query-gpu=name,utilization.gpu,memory.used,temperature.gpu --format=csv; Write-Host 'Training log (last update below)'; Get-Item services/ml/runs/r2_gpu/live.log | Select-Object -ExpandProperty LastWriteTime; Get-Content services/ml/runs/r2_gpu/live.log -Tail 14; Start-Sleep -Seconds 3}"
