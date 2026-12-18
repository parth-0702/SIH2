@echo off
title Netra Screen - GPU Training - Keep open
cd /d "%~dp0"
echo Netra Screen - CUDA training. Keep this window open.
services\ml\.venv\Scripts\python.exe -u services\ml\r2_train.py %*
echo Trainer exited with code %errorlevel%
pause
