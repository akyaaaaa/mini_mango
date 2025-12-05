@echo off
chcp 65001 >nul
echo ========================================
echo 启动 Mini Mango 执行器 GUI
echo ========================================
cd /d d:\mini_mango\executor
echo.
echo 正在激活执行器虚拟环境...
call venv\Scripts\activate.bat
echo.
echo 正在启动执行器 GUI 界面...
python gui_app.py
pause
