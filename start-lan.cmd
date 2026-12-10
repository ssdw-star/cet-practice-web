@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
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

REM Discover single private LAN IPv4 (strictly exclude loopback 127.*, APIPA 169.254.*, Tailscale/CGNAT 100.64.0.0/10, and virtual adapters)
set "BIND_IP="
for /f "usebackq delims=" %%A in (`powershell -NoProfile -Command "$ips = Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $ip = $_.IPAddress; $a = $_.InterfaceAlias; if ($ip -like '127.*' -or $ip -like '169.254.*') { return $false }; $o = $ip.Split('.'); if ([int]$o[0] -eq 100 -and [int]$o[1] -ge 64 -and [int]$o[1] -le 127) { return $false }; if ($a -match 'Loopback|Tailscale|WSL|Hyper-V|vEthernet|Docker|VMware|VirtualBox|ZeroTier') { return $false }; return $true } | Sort-Object @{Expression={if ($_.InterfaceAlias -match 'WLAN|Wi-Fi|WiFi|无线') { 0 } else { 1 }}}, InterfaceIndex; if ($ips.Count -eq 1) { Write-Output ('SINGLE|' + $ips[0].IPAddress + '|' + $ips[0].InterfaceAlias) } elseif ($ips.Count -gt 1) { foreach ($item in $ips) { Write-Output ('MULTI|' + $item.IPAddress + '|' + $item.InterfaceAlias) } } else { Write-Output 'NONE||' }"`) do (
    for /f "tokens=1,2,3 delims=|" %%K in ("%%A") do (
        if "%%K"=="SINGLE" (
            set "BIND_IP=%%L"
            set "BIND_ALIAS=%%M"
        ) else if "%%K"=="MULTI" (
            set /a IP_COUNT+=1
            set "CAND_IP_!IP_COUNT!=%%L"
            set "CAND_ALIAS_!IP_COUNT!=%%M"
        )
    )
)

if not defined BIND_IP (
    if defined IP_COUNT (
        echo ============================================================
        echo   检测到多个局域网网卡，为避免暴露到多余网段，严禁监听 0.0.0.0。
        echo   请选择要绑定的单一家庭 Wi-Fi 局域网 IPv4（或直接输入 IPv4）：
        for /L %%I in (1,1,!IP_COUNT!) do (
            echo     [%%I] !CAND_IP_%%I!  ^(!CAND_ALIAS_%%I!^)
        )
        echo ============================================================
        set /p "PICK=请输入序号 [1-!IP_COUNT!] 或单一 IPv4 地址（回车默认选 1）: "
        if "!PICK!"=="" set "PICK=1"
        if defined CAND_IP_!PICK! (
            for %%P in (!PICK!) do (
                set "BIND_IP=!CAND_IP_%%P!"
                set "BIND_ALIAS=!CAND_ALIAS_%%P!"
            )
        ) else (
            set "BIND_IP=!PICK!"
            set "BIND_ALIAS=手动指定"
        )
    ) else (
        echo [WARN] 未自动识别到家庭 Wi-Fi 局域网 IPv4（已排除回环与 Tailscale 100.64/10）。
        set /p "BIND_IP=请手动输入单一局域网 IPv4 地址（例如 192.168.1.100，严禁输入 0.0.0.0）: "
        set "BIND_ALIAS=手动指定"
    )
)

if "!BIND_IP!"=="" (
    echo [ERROR] 未指定有效的局域网 IPv4，启动已取消。
    pause
    exit /b 1
)
if "!BIND_IP!"=="0.0.0.0" (
    echo [ERROR] 安全策略禁止绑定 0.0.0.0 全网卡，请指定单一家庭 Wi-Fi IPv4。
    pause
    exit /b 1
)

REM Generate random one-time 6-digit PIN via cryptographic RNG
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "$bytes = New-Object byte[] 4; [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes); $num = ([BitConverter]::ToUInt32($bytes, 0) %% 900000) + 100000; Write-Output $num"`) do set "LAN_PIN=%%P"

set "CET_LAN_MODE=1"
set "CET_ACCESS_TOKEN=!LAN_PIN!"
set "CET_CORS_ORIGINS=http://127.0.0.1:8000,http://localhost:8000,http://!BIND_IP!:8000"

echo ============================================================
echo   [安全警告] 家庭局域网受保护模式（单一网卡 + 一次性 PIN 鉴权）
echo   仅限家庭可信 Wi-Fi 自用，严禁映射到公网或对外公开分发！
echo ============================================================
echo   绑定网卡: !BIND_ALIAS! ^(!BIND_IP!^)
echo   访问地址: http://!BIND_IP!:8000
echo   一次性 PIN 密码: !LAN_PIN!
echo   说明: 手机/电脑打开后输入上方 6 位 PIN 即可解锁，关闭窗口后 PIN 失效。
echo ============================================================
"backend\.venv\Scripts\uvicorn.exe" backend.main:app --host !BIND_IP! --port 8000
