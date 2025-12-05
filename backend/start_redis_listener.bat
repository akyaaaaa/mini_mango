@echo off
chcp 65001 >nul
echo ========================================
echo 启动 Redis 监听器
echo ========================================
cd /d d:\mini_mango\backend
echo.
echo 正在激活后端虚拟环境...
call venv\Scripts\activate.bat
echo.
echo 正在启动 Redis Pub/Sub 监听器...
python manage.py listen_for_updates
pause
