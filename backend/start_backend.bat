@echo off
chcp 65001 >nul
echo ========================================
echo 启动 Mini Mango 后端服务
echo ========================================
cd /d d:\mini_mango\backend
echo.
echo 正在激活后端虚拟环境...
call venv\Scripts\activate.bat
echo.
echo 正在检查数据库迁移...
python manage.py migrate
echo.
echo 正在启动 Daphne 服务器 (端口 8000)...
daphne -p 8000 mini_mango_backend.asgi:application
pause
