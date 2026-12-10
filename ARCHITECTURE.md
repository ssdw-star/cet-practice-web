# ARCHITECTURE · 英语四六级历年真题刷题网架构说明

## 1. 三层架构与目录布局

```text
cet-practice-web/
├── backend/
│   ├── config.py                  # 动态路径解析（支持 CET_LOCAL_CET4_DIR / CET_LOCAL_LECTURE_DIR / CET_DATA_DIR）
│   ├── schemas.py                 # 标准化 CET-4/CET-6 六大题型 + 听力原文 Pydantic Schema
│   ├── scoring.py                 # 客观题判分与 710 分制加权估分算法
│   ├── database.py                # SQLite 持久化（attempts / mistakes / vocab）
│   ├── repository.py              # 试卷加载、本地/缓存音频解析、导入报告读取
│   ├── main.py                    # FastAPI REST API + HTTP Range 206 流式音频 + 路径脱敏 + SPA 静态托管
│   ├── ingest/
│   │   ├── parser_utils.py        # PDF/DOCX/Markdown 真题与解析原文提取、扫描件检测
│   │   ├── import_local.py        # 基于环境变量的本地四六级真题与听力讲义只读导入（未配置时自动跳过）
│   │   ├── import_web_supplement.py # 可选公开开源 GitHub 仓库补充导入
│   │   └── report.py              # 生成 data/import_report.json 与 data/DATA_SOURCES.md
│   ├── fixtures/                  # 仅用于 pytest 的极简合成夹具（sample_cet4.json + .wav）
│   └── tests/
│       └── test_api_and_ingest.py # Schema、解析、710 估分、206 Range、脱敏、降级与 CRUD 全量测试
├── frontend/
│   └── src/
│       ├── api.ts                 # 类型安全 REST 客户端
│       ├── types.ts               # 前后端共享类型定义
│       └── components/
│           ├── DashboardView.tsx  # 首页备考仪表盘、筛选与继续上次刷题
│           ├── AudioPlayerBar.tsx # 吸顶精听播放器（变速 / -3s +5s / A-B 循环 / 快捷键提示）
│           ├── PracticeWorkspace.tsx # 双栏分屏 / 手机标签页切换 / 划词生词 / 710 复盘
│           ├── MistakesView.tsx   # 错题本筛选、打标、笔记与「只重刷错题」
│           ├── VocabView.tsx      # 生词本检索与管理
│           └── SourcesModal.tsx   # 数据覆盖与来源透明说明弹窗
├── data/                          # (.gitignore 忽略) 运行期导入题库、音频索引/文件、报告与 SQLite
├── .env.example                   # 环境变量配置示例（无真实本地路径与凭据）
├── LICENSE                        # MIT License
├── start-local.cmd                # 本机启动脚本（127.0.0.1:8000）
└── start-lan.cmd                  # 家庭可信 Wi-Fi 启动脚本（单一局域网 IPv4 + 一次性 PIN 鉴权）
```

## 2. 核心接口与协议设计

- **REST API**：
  - `GET /api/health`：返回服务状态与题库计数（不包含任何宿主机路径）。
  - `GET /api/papers`：支持 `level`、`year`、`has_audio`、`coverage`、`q` 筛选，并聚合用户历史完成度、最高正确率与最高估分。
  - `GET /api/papers/{paper_id}`：返回标准化六大题型（写作、听力+`transcript_segments`、选词填空、长篇匹配、仔细阅读、翻译）。
  - `GET /api/audio/{paper_id}`：严格解析 HTTP `Range` 请求头，返回 `206 Partial Content`、`Accept-Ranges: bytes`、`Content-Range` 与对应 MIME（`audio/mpeg` / `audio/mp4` / `audio/wav`）；越界 Range 返回 `416`。
  - `POST /api/attempts` & `GET /api/attempts`：服务端客观题判分、710 分制加权估分（听力 35% / 阅读 35% / 写作翻译 30%），并自动将答错题目写入 `mistakes` 表（支持重复错题计数累加）。
  - `GET / PATCH / DELETE /api/mistakes`：支持错因标签（`没听清|生词|定位偏|干扰项`）、个人笔记与掌握状态切换。
  - `GET / POST / DELETE /api/vocab`：管理划词收藏生词及原句语境。
  - `GET /api/stats` & `GET /api/sources`：返回总体备考统计、继续上次刷题入口与经过路径脱敏的透明导入报告。
- **单端口 SPA 托管**：FastAPI 在 `/api/*` 路由之后挂载 `frontend/dist/assets` 与 SPA history fallback，确保电脑端与家庭局域网手机端只需访问单一端口即可完整使用。

## 3. 数据导入与开源合规边界

1. **零内置受版权内容**：本开源仓库仅包含应用程序代码与极简合成测试夹具（`backend/fixtures/`），**不包含**任何受版权保护的历年真题、解析或音频文件。
2. **基于环境变量的本地只读来源（绝不修改源目录）**：
   - `CET_LOCAL_CET4_DIR`：可选，指向用户自行准备的本地四级真题与音频目录。
   - `CET_LOCAL_LECTURE_DIR`：可选，指向用户自行准备的本地四六级听力讲义与音频目录。
   - `CET_DATA_DIR`：可选，覆盖运行期题库、音频缓存与 SQLite 数据库目录（默认 `./data`，已被 `.gitignore` 严格忽略）。
   - 未设置本地环境变量时，导入脚本会自动优雅跳过对应本地源并记录跳过说明，不会报错崩溃；配置后仅以只读方式扫描，音频通过 `data/audio_index.json` 映射，不改动原始文件。
3. **可选公开开源补充来源（无登录墙、无验证码、非付费墙）**：
   - `https://github.com/wamich/english-exem-md`
   - `https://github.com/0609x/CET46-Resources`
   - 下载缓存同样仅写入 `.gitignore` 忽略的 `data/` 目录，仅供用户本地个人学习使用。
4. **透明留痕与路径脱敏**：
   - 所有因纯图扫描 PDF 或旧版 `.doc` 无法提取文字的文件均如实记录于本地 `data/import_report.json` 与 `data/DATA_SOURCES.md`，绝不虚构任何真题或原文。
   - `/api/health`、`/api/stats`、`/api/sources`（含 `report` JSON 与 `markdown` 正文）均通过 `sanitize_host_paths()` 将所有 Windows 盘符绝对路径（含空格、中文、括号与 Markdown 行内代码）统一脱敏为 `local://<tail>` 安全别名，绝不向 HTTP 响应泄露宿主机目录或用户名。
5. **网络与安全边界**：
   - 默认绑定 `127.0.0.1:8000`（`start-local.cmd`），CORS 仅放行本机回环源（可通过 `CET_CORS_ORIGINS` 显式覆盖，绝不使用通配符 `*`）。
   - `start-lan.cmd` 严禁监听 `0.0.0.0`：自动识别/选择单一家庭 Wi-Fi IPv4（排除回环与 Tailscale `100.64/10`），并生成随机一次性 PIN 开启 `CET_LAN_MODE=1` 鉴权（未认证返回 `401`，支持 `X-CET-Token` / `Authorization: Bearer` / `POST /api/auth/unlock` 签发的 `HttpOnly; SameSite=Strict` Cookie）。

## 4. 开源协议

本项目基于 **MIT License** 开源，详见根目录 [LICENSE](LICENSE)。
