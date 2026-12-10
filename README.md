# cet-practice-web（英语四六级历年真题刷题网）

面向**本机与可信家庭 Wi-Fi 局域网个人学习自用**的大学英语四六级（CET-4 / CET-6）刷题 Web 应用，提供护眼纸感学术风双栏布局、HTTP `206` 精听播放器（变速 / A-B 复读 / 键盘快捷键 / 原文依据高亮）、自由刷题与全真模考（710 分制估分）、以及错题本与生词本闭环。

## 开源版权与免责声明

- **仅含代码与合成测试夹具**：本仓库仅提供前后端源代码以及用于单元测试的极简合成夹具（`backend/fixtures/sample_cet4.json` 与 `sample_cet4.wav`），**不包含任何受版权保护的历年真题 PDF、DOCX、解析文本或听力 MP3 音频文件**。
- **个人学习使用边界**：用户需自行准备本地学习资料或按需运行导入脚本，所有导入数据、音频缓存与 SQLite 记录均落在 `.gitignore` 忽略的 `data/` 目录（可通过 `CET_DATA_DIR` 覆盖）。请遵守所在地区版权法规，**严禁将受版权保护的真题与音频提交至公开仓库、二次分发或暴露至公网**。
- **本地目录只读**：本地导入脚本仅对用户通过环境变量指定的目录执行只读扫描与索引，绝不移动、修改或删除原始文件。
- **开源协议**：本项目源代码采用 [MIT License](LICENSE) 开源许可。

## 技术栈

- **前端（`frontend/`）**：Vite 6 + React 19 + TypeScript + Tailwind CSS v4（护眼纸感 `#FAF8F4` + 一键深色模式、宽屏双栏分屏 + 375px 手机响应式）
- **后端（`backend/`）**：FastAPI + Uvicorn + SQLite + Pydantic v2 + `pypdf` + `python-docx`（单端口同时托管 REST API 与 `frontend/dist` 静态产物，严格支持 HTTP `Range` 206 音频流与宿主机路径脱敏）

## 快速开始（Windows PowerShell 5.1）

### 1. 安装后端环境

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install fastapi uvicorn pypdf python-docx pytest httpx
```

### 2. 配置环境变量（参考 `.env.example`）

仓库根目录提供了 [`.env.example`](.env.example)。按需在当前 PowerShell 会话中设置环境变量（留空则自动跳过对应本地源，不会报错）：

```powershell
# 可选：指定你自己的本地四级真题与听力讲义目录（只读扫描）
$env:CET_LOCAL_CET4_DIR = "你的本地四级真题目录路径"
$env:CET_LOCAL_LECTURE_DIR = "你的本地四六级听力讲义目录路径"

# 可选：自定义运行期数据目录（默认 ./data，已被 .gitignore 忽略）
# $env:CET_DATA_DIR = "你的自定义数据目录"

# 可选：自定义允许的 CORS Origin（逗号分隔，禁止使用 *）
# $env:CET_CORS_ORIGINS = "http://127.0.0.1:8000,http://localhost:8000"
```

### 3. 导入真题与音频（写入 git 忽略的 `data/`）

```powershell
# 执行本地只读导入（如已配置环境变量）+ 可选公开开源 GitHub 仓库补充，并生成导入报告
backend\.venv\Scripts\python.exe -m backend.ingest.report

# 或按需单独运行
backend\.venv\Scripts\python.exe -m backend.ingest.import_local
backend\.venv\Scripts\python.exe -m backend.ingest.import_web_supplement
```

导入完成后可在本地 `data/import_report.json` 与 `data/DATA_SOURCES.md` 查看完整来源明细、套卷覆盖度与扫描件跳过记录；通过 HTTP API（`/api/stats`、`/api/sources`）读取时，所有宿主机盘符绝对路径均会自动脱敏为 `local://<tail>`。

### 4. 构建前端产物

```powershell
Set-Location frontend; npm.cmd install; npm.cmd run build; Set-Location ..
```

### 5. 运行后端自动化测试

测试使用独立临时 `CET_DATA_DIR` 与合成测试夹具（`backend/fixtures/`），不依赖真实题库也不会污染本地数据：

```powershell
backend\.venv\Scripts\pytest.exe -v
```

### 6. 启动应用

- **本机自用（推荐，默认绑定 `127.0.0.1:8000`，本地免密无感使用）**：
  ```cmd
  start-local.cmd
  ```
  浏览器打开 `http://127.0.0.1:8000`（纯离线本地字体栈，0 对外网络请求）。
- **同家庭 Wi-Fi 手机刷题（单一局域网 IPv4 + 一次性 6 位 PIN 密码鉴权，严禁暴露公网）**：
  ```cmd
  start-lan.cmd
  ```
  脚本会自动排除回环与 Tailscale（`100.64/10`）网段并绑定单一家庭 Wi-Fi IPv4（禁止监听 `0.0.0.0`），同时生成随机一次性 PIN 注入 `CET_LAN_MODE=1` / `CET_ACCESS_TOKEN`，并在前端以 `HttpOnly; SameSite=Strict` 会话 Cookie 解锁。

## 精听与刷题快捷键

| 快捷键 | 功能 |
| --- | --- |
| `Space` | 播放 / 暂停听力音频 |
| `←` / `→` | 快退 3 秒 / 快进 5 秒 |
| `R` | 重听最近 5 秒（若已设 A-B 循环则重播 A-B 段） |
| `T` | 切换听力原文 3 态（盲听隐藏 → 英文原文 → 解析+依据高亮） |
| `A–D` 或 `1–4` | 为当前聚焦题选择对应选项 |
| `J` / `K` | 下一题 / 上一题 |

## 里程碑进展

- **M0**：初始化仓库骨架、`.gitignore`、`orca.yaml`、`README.md`、`ARCHITECTURE.md`。
- **M1（已完成）**：实现全栈前后端、基于环境变量的本地只读导入 + 公开开源补充、HTTP 206 精听播放器、710 分制估分与错题/生词闭环，通过全量单元测试与桌面/移动端浏览器验证。
- **M2（规划）**：接入本地 Whisper 逐句时间轴对齐，实现点句播放与同步高亮。
- **M3（规划）**：生词本导出与外部词书联动，写作/翻译接入本地 Ollama 批改点拨。

## License

[MIT License](LICENSE) © 2026 ssdw-star
