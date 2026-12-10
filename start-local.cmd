@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\uvicorn.exe" (
    echo [ERROR] 未找到 backend\.venv，请先按照 README.md 安装后端虚拟环境。
    pause
    exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo [INFO] 未检测到 frontend\dist，正在自动构建前端产物...
    pushd frontend
    call npm.cmd run build
    if errorlevel 1 (
        popd
        echo [ERROR] 前端构建失败。
        pause
        exit /b 1
    )
    popd
)

echo ============================================================
echo   CET Practice Web (本机自用模式)
echo   访问地址: http://127.0.0.1:8000
echo   边界提示: 仅绑定本机回环地址，供个人学习自用。
echo ============================================================
"backend\.venv\Scripts\uvicorn.exe" backend.main:app --host 127.0.0.1 --port 8000
