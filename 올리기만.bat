@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
title Sohee paper
call :findpy
if not defined PY (
  echo [STOP] Python을 찾지 못했어요. ComfyUI가 설치된 PC에서 실행해 주세요.
  pause & exit /b 1
)
"%PY%" -c "import sys;sys.path.insert(0,'tools');import gen_art as g;g.publish()"
pause
exit /b

:findpy
set "PY="
for /f "delims=" %%p in ('where /r "%LOCALAPPDATA%\Comfy-Desktop" python.exe 2^>nul') do if not defined PY set "PY=%%p"
if not defined PY for /f "delims=" %%p in ('where /r "%USERPROFILE%\Documents\ComfyUI" python.exe 2^>nul') do if not defined PY set "PY=%%p"
if not defined PY for /f "delims=" %%p in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PY set "PY=%%p"
exit /b
