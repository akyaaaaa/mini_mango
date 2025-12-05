@echo off
chcp 65001 >nul
echo ========================================
echo 启动 Mini Mango 完整项目
echo ========================================
echo.
echo 将依次启动以下服务：
echo 1. 后端服务 (Django + Daphne)
echo 2. Redis 监听器
echo 3. 前端服务 (Vue + Vite)
echo 4. 执行器 GUI
echo.
echo 每个服务将在独立的窗口中运行
echo ========================================
echo.

echo 启动后端服务...
start "Mini Mango - 后端" cmd /k "chcp 65001 >nul && cd /d d:\mini_mango\backend && call venv\Scripts\activate.bat && python manage.py migrate && daphne -p 8000 mini_mango_backend.asgi:application"

timeout /t 3 /nobreak >nul

echo 启动 Redis 监听器...
start "Mini Mango - Redis 监听器" cmd /k "chcp 65001 >nul && cd /d d:\mini_mango\backend && call venv\Scripts\activate.bat && python manage.py listen_for_updates"

timeout /t 2 /nobreak >nul

echo 启动前端服务...
start "Mini Mango - 前端" cmd /k "chcp 65001 >nul && cd /d d:\mini_mango\frontend\frontend-app && npm run dev"

timeout /t 2 /nobreak >nul

echo 启动执行器 GUI...
start "Mini Mango - 执行器" cmd /k "chcp 65001 >nul && cd /d d:\mini_mango\executor && call venv\Scripts\activate.bat && python gui_app.py"

echo.
echo ========================================
echo 所有服务已启动！
echo ========================================
echo.
echo 访问地址：
echo - 前端: http://localhost:5173
echo - 后端: http://127.0.0.1:8000
echo.
echo 按任意键关闭此窗口（不会关闭服务）
pause >nul
