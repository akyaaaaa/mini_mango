@echo off
chcp 65001 >nul
echo ========================================
echo 启动 Mini Mango 前端
echo ========================================
cd /d d:\mini_mango\frontend\frontend-app
echo.
echo 正在启动 Vite 开发服务器...
npm run dev
pause
