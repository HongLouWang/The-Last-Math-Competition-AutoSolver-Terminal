# TLMC AutoSolver Terminal（`tlmc-terminal`）— TUI 架构与设计规范

[English](./2026-12-25-terminal-tui-design.md)

> **演进说明：** 本文档定义的端点自动探测、TOFU TLS 证书钉扎、操作系统密钥环凭据库以及 Textual 外壳架构均继续沿用。原有的 `Accounts` 和 `Config` 视图随后已在父仓库的 `docs/design/2026-12-26-unified-ai-routing-and-account-design.md` 中演进为四标签页 `AI & Routing` 工作台（`[7]`）、独立的 `GitHub` 视图（`[g]`）以及精简后的 `Config` 视图（`[0]`）。

- **状态**：已批准的设计规范（2026-12-25）
- **范围**：跨平台 Python Rich + Textual TUI 客户端（`tlmc-terminal`）、智能 `IP:Port`（`80`/`443` 及 `HTTP`/`HTTPS`）端点发现、TOFU SHA-256 TLS 证书钉扎、原生操作系统凭据存储（macOS Keychain、Windows Credential Manager、Ubuntu GNOME Keyring / SecretService）、与 `tlmc-autosolver-dashboard-frontend` 的 100% 功能对等，以及独立 PyInstaller 打包
- **后端影响**：**零** — 仅消费 `The-Last-Math-Competition-AutoSolver-Dashboard-Server` 暴露的现有 `/healthz`、`/api/auth/*` 与 `/api/v1/*` HTTP 接口，不对后端或 Redis 控制协议作任何改动

---

## 1. 目标与非目标

### 1.1 目标

1. **与 Web Dashboard 前端 100% 功能对等**：在交互式 Rich + Textual 终端用户界面中完整交付 `The-Last-Math-Competition-AutoSolver-Dashboard-Server-Frontend` 提供的所有监控视图、详情检视器、侧滑抽屉、配置编辑器及受保护的运维控制（10 个一级导航视图、2 个深度实体详情屏、3 个右侧停靠检视抽屉以及所有受保护的运维模态框）。
2. **智能 `IP:Port` 与 `HTTP`/`HTTPS`（`80`/`443`）端点发现**：允许运维人员直接输入裸 IPv4/IPv6 地址、域名、`IP:Port` 字符串或完整 `http(s)://...` URL 进行登录。通过无需认证的 `GET /healthz` 自动探测候选协议（`https` 与 `http`）和默认端口（`443` 与 `80`），在协议探测阶段绝不发送敏感的 `Access Key`。
3. **面向裸 IP 与自签名部署的 TOFU（首次使用信任）TLS 安全机制**：默认强制执行严格 CA 校验；当遇到自签名或裸 IP HTTPS 服务器（`https://<ip>:443`）引发 `SSLCertVerificationError` 时，拦截错误并弹出交互式证书指纹确认对话框，按服务器配置档钉扎叶证书的 SHA-256 摘要（或接受自定义 CA 证书包），而绝不静默降级为明文 HTTP。
4. **原生操作系统凭据库集成与安全的无头回退**：使用确定性的原生操作系统凭据后端持久化会话令牌（以及仅在用户显式勾选时持久化 `Access Key`）：
   - **macOS**：macOS Keychain（`keyring.backends.macOS.Keyring`）
   - **Windows**：Windows Credential Manager（`keyring.backends.Windows.WinVaultKeyring`）
   - **Ubuntu / Linux**：GNOME Keyring / Freedesktop Secret Service（`keyring.backends.SecretService.Keyring`），在无头 SSH 会话中自动安全降级为内存临时存储（磁盘零明文密钥），并配合清晰 UI 提示与环境变量支持。
5. **精密科学控制台人体工学**：对齐 Web Dashboard 的高对比度暗色碳黑（Dark Carbon）与亮色学术纸面（Light Academic Paper）色板、表格等宽对齐、双语 `en` / `zh-CN` 切换（首次启动默认跟随操作系统语言）、三级响应式终端列宽适配（`>= 120`、`90–119`、`< 90` 列）、鼠标 + 键盘 + 命令面板（`Ctrl+P`）导航、双通道剪贴板复制（系统剪贴板 + 适用于 SSH 的 OSC 52），以及无缝唤起系统默认浏览器与 PDF 阅读器。
6. **零回归独立可执行文件**：通过 GitHub Actions 上的 PyInstaller 干净打包为单文件可执行程序（`tlmc-terminal-macos`、`tlmc-terminal-windows.exe`、`tlmc-terminal-ubuntu`），同时保持既有 `--version` 与 `--info` CLI 契约不变。

### 1.2 非目标

- 修改 `The-Last-Math-Competition-AutoSolver-Dashboard-Server` 路由、认证中间件，或 `The-Last-Math-Competition-AutoSolver` 中的 Redis Streams RPC 处理器。
- 从 `tlmc-terminal` 直连 PostgreSQL 或 Redis（所有流量一律仅经由 Dashboard Server HTTP/HTTPS API 传输）。
- 在任何操作系统或回退模式下，将 `Access Key` 或 Bearer `Session Token` 以明文形式持久化到本地文件系统。
- 在终端内构建嵌入式像素栅格 PDF 渲染器（PDF 报告采用流式下载至磁盘和/或通过宿主操作系统默认 PDF 阅读器打开）。

---

## 2. 端点发现、TLS 钉扎与凭据存储架构

### 2.1 灵活端点输入语法与候选探测

运维人员可以以下任意形式输入服务器目标（可选基础子路径如 `/tlmc` 会在所有生成的候选项中完整保留）：

| 用户输入形态 | 示例 | 有序预检探测候选（`GET <candidate>/healthz`） |
|---|---|---|
| 显式协议 + 显式端口 | `http://10.0.0.8:8080` 或 `https://[2001:db8::1]:8443` | `1. <scheme>://<host>:<port>[<path>]` |
| 显式 `https://`，无端口 | `https://tlmc.example.com` | `1. https://tlmc.example.com`（端口 `443`） |
| 显式 `http://`，无端口 | `http://10.0.0.8` | `1. http://10.0.0.8`（端口 `80`） |
| 无协议，端口 `443` | `10.0.0.8:443` | `1. https://10.0.0.8`（`:443`）→ `2. http://10.0.0.8:443` |
| 无协议，端口 `80` | `10.0.0.8:80` | `1. http://10.0.0.8`（`:80`）→ `2. https://10.0.0.8:80` |
| 无协议，自定义端口 | `10.0.0.8:8080` 或 `[::1]:8011` | `1. https://<host>:<port>` → `2. http://<host>:<port>` |
| 裸 IPv4 / IPv6 / 主机名（无协议、无端口） | `10.0.0.8`、`[2001:db8::1]`、`tlmc.example.com` | `1. https://<host>`（`:443`）→ `2. http://<host>`（`:80`）→ `3. https://<host>:80` → `4. http://<host>:443` |

#### 预检 `/healthz` 验证规则

```mermaid
flowchart TD
    Input["用户输入 Host / IP:Port / URL"] --> Parse["解析主机、可选协议、可选端口、可选路径"]
    Parse --> Candidates["生成有序候选基础 URL 列表"]
    Candidates --> Next["探测下一个候选：GET <base>/healthz（3.0s 超时，不携带任何凭据）"]
    Next --> Result{"响应结果"}
    Result -->|"HTTP 200/503 + JSON service == 'tlmc-autosolver-dashboard-server'"| Lock["锁定规范 base_url"]
    Result -->|"SSLCertVerificationError"| TlsModal["暂停探测并打开 TlsTrustModal（展示主题、有效期、SHA-256 指纹）"]
    TlsModal -->|"用户钉扎 SHA-256 或指定 CA 证书包"| RetryPinned["使用已钉扎 SHA-256 / 自定义 CA 重新校验 GET <base>/healthz"]
    RetryPinned --> Lock
    TlsModal -->|"用户选择 '改用 HTTP 重试'"| Next
    TlsModal -->|"用户取消"| Abort["返回 AuthGate，不发送 Access Key"]
    Result -->|"连接超时 / 连接被拒 / 非 TLMC HTTP 响应"| More{"还有更多候选？"}
    More -->|"是"| Next
    More -->|"否"| Err["展示列出所有已探测端点的结构化连接诊断"]
    Lock --> Login["POST <base_url>/api/auth/login { key }"]
```

1. **探测阶段零密钥泄露**：候选探测仅发送无需认证的 `GET <candidate>/healthz` 请求（`Accept: application/json`，`3.0s` 连接/读取超时）。在某个候选被确认是真正的 TLMC Dashboard Server（或 TLS 信任被显式批准）之前，绝不传输 `Access Key`。
2. **服务签名验证**：仅当响应解析为 JSON 对象且包含 `"service": "tlmc-autosolver-dashboard-server"`（匹配 `dashboard/views.py` 在 HTTP `200` 健康与 HTTP `503` 降级响应中的签名）时，该候选才视为成功。80 端口上的无关 Web 服务器或强制门户会被干净拒绝。
3. **规范 URL 归一化**：生成 `canonical_base_url` 时会去除标准默认端口（`https` 的 `:443`、`http` 的 `:80`）以及末尾斜杠（例如 `https://10.0.0.8:443/` 归一化为 `https://10.0.0.8`），避免密钥环条目与服务器配置档重复。

### 2.2 TOFU SHA-256 证书指纹钉扎与自定义 CA 支持

每个已保存的 `ServerProfile` 均携带一条 TLS 校验策略（`tls_mode`）：

- `"strict"`（默认）：使用操作系统 / `certifi` 信任库执行标准 `ssl.create_default_context()` 校验。
- `"custom_ca"`：锚定到用户指定的 PEM 证书包路径（`ca_bundle_path` 或 `TLMC_CA_BUNDLE` 环境变量）的标准主机名/证书链校验，支持私有企业根 CA。
- `"pinned_sha256"`：当运维人员在 `TlsTrustModal` 中显式批准不受信任的自签名或裸 IP 证书时启用。
  - 在首次探测失败时，`tlmc-terminal` 提取对端 DER 编码的叶证书（`ssl.get_server_certificate` / `SSLSocket.getpeercert(binary_form=True)`），解析 X.509 元数据（`subject`、`issuer`、`not_before`、`not_after`、`SANs`），并计算 `sha256_hex = hashlib.sha256(der_bytes).hexdigest()`。
  - 一旦批准，该配置档的 `tls_pin_sha256` 会保存至 `profiles.json`。
  - 此后对该配置档发起的每一次 HTTPS 请求，`httpx.AsyncHTTPTransport` 内部自定义的 `httpcore.AsyncNetworkBackend` 包装器都会使用隔离的 `ssl.SSLContext`（`check_hostname = False`、`verify_mode = ssl.CERT_NONE`）完成 `start_tls(...)`，**在将流返回给 `httpcore` 之前（即在发送哪怕一个 HTTP 请求头或凭据字节之前）** 从 `extra_info["ssl_object"]` 句柄提取 `ssl_object.getpeercert(binary_form=True)`，并校验 `hmac.compare_digest(actual_sha256, expected_sha256)`（不匹配时立即关闭流并抛出 `TlsPinMismatchError`）。
  - 如果服务器证书轮换或遭到中间人劫持（指纹不匹配），请求会在发送任何载荷前中止，并弹出带醒目 **证书指纹已变更（Certificate Fingerprint Changed）** 警告的 `TlsTrustModal`，并排对比原先钉扎的指纹与新观测到的指纹。

### 2.3 跨平台原生凭据库与无头回退

#### 确定性操作系统密钥环映射

为避免依赖隐式运行时入口点发现（在打包后的可执行文件中容易失效或误选第三方明文密钥环插件），`tlmc-terminal` 根据 `sys.platform` 显式实例化原生平台后端：

| 平台 | `sys.platform` | 显式 `keyring` 后端类 | 底层原生操作系统设施 | 无头 / 回退行为 |
|---|---|---|---|---|
| **macOS** | `darwin` | `keyring.backends.macOS.Keyring` | **macOS Keychain**（`Security.framework`） | 若 Keychain 锁定/拒绝访问，回退至 `EphemeralMemoryBackend` 并显示 UI 横幅 |
| **Windows** | `win32` | `keyring.backends.Windows.WinVaultKeyring` | **Windows Credential Manager**（Windows Vault `CredWriteW` / `CredReadW`） | 若 Vault 会话不可用，回退至 `EphemeralMemoryBackend` 并显示 UI 横幅 |
| **Ubuntu / Linux** | `linux` | `keyring.backends.SecretService.Keyring` | **GNOME Keyring / Freedesktop Secret Service**（基于纯 Python `jeepney` D-Bus + `cryptography` 的 `org.freedesktop.secrets`） | 在无头 SSH 环境下（无 `$DBUS_SESSION_BUS_ADDRESS` 或密钥环锁定），自动降级为 `EphemeralMemoryBackend` + 环境变量支持 |

#### 非敏感配置与凭据库密钥的严格隔离

1. **本地非敏感配置（`platformdirs.user_config_dir("tlmc-terminal")`）**：
   - 在 POSIX 系统上以临时文件原子重命名方式写入，文件权限 `0600`（目录权限 `0700`）。
   - `settings.json`：
     ```json
     {
       "version": 1,
       "locale": "zh",
       "theme": "dark",
       "sidebar_collapsed": false,
       "auto_poll": true,
       "active_profile_id": "prof_9f3a2c1b",
       "pdf_download_dir": null
     }
     ```
   - `profiles.json`：
     ```json
     {
       "version": 1,
       "profiles": [
         {
           "id": "prof_9f3a2c1b",
           "label": "10.0.0.8",
           "raw_input": "10.0.0.8",
           "base_url": "https://10.0.0.8",
           "remember_key": false,
           "tls_mode": "pinned_sha256",
           "tls_pin_sha256": "a3f1...9c02",
           "ca_bundle_path": null,
           "last_connected_at": "2026-12-25T10:30:00Z"
         }
       ]
     }
     ```
   - **不变量**：`settings.json` 与 `profiles.json` 中永远不包含任何 `token` 或 `access_key`。

2. **操作系统密钥环条目（`service_name = "tlmc-autosolver-terminal"`）**：
   - `username = "session::<canonical_base_url>"` → JSON 字符串 `{"token": "<raw_token>", "expires_at": "<iso8601>"}`。登录成功后始终写入，使重启 `tlmc-terminal` 可无缝延续 30 天滚动会话；同时在 `System → Active Sessions` 撤销会话时客户端会立即失效。
   - `username = "access_key::<canonical_base_url>"` → 原始 `Access Key` 字符串。**仅当**用户显式勾选 `Remember Access Key`（`记住 Access Key`）时才写入。取消勾选、点击 `Log out`（含忘记密钥选项）或运行 `tlmc-terminal --logout` 会立即删除这两条密钥环记录。

3. **启动重连与单飞（Single-Flight）`401` 自动重登**：
   - 未传入 `--logout` 启动时：
     1. 按优先级解析目标服务器：`--server` / `TLMC_SERVER` → `--profile` → `settings.active_profile_id`。
     2. 若存在已保存的 `session` 令牌（或 `TLMC_TOKEN`），调用 `GET /api/auth/me`。若返回 `200 OK`，直接进入 `AppShellScreen`（`OverviewView`）。
     3. 若 `GET /api/auth/me` 返回 `401`（或不存在会话令牌）**且**存在已保存的 `access_key`（或 `TLMC_ACCESS_KEY`），执行一次 `POST /api/auth/login`，持久化新签发的 `session` 令牌，然后进入 `AppShellScreen`。
     4. 否则打开 `AuthGateScreen`，预填当前激活配置档的服务器地址。
   - 在 TUI 运行期间，若任意 `/api/*` 调用返回 `401`：
     - 通过 `asyncio.Lock` 保护单飞续期检查：若 `remember_key` 已在系统密钥环中保存了 `access_key`，`TlmcApiClient` 尝试静默执行一次 `POST /api/auth/login` 并透明重试失败请求；若未保存 `access_key`（默认与 Web 对等的安全模式）或续期返回 `401`/`429`/`503`，则清除已存 `session` 令牌并平滑跳转至 `AuthGateScreen`，提示 `"Session expired. Please enter the access key again."`。

---

## 3. 视觉设计系统、本地化（`i18n`）与响应式人体工学

### 3.1 三态主题系统（`dark` | `light` | `system`）

`tlmc-terminal` 通过 Textual TCSS 设计 Token 与 Rich `Style` 映射精确复刻 Web Dashboard 的语义色板：

| 语义 Token | 暗色控制台（`dark`，默认回退） | 亮色学术纸面（`light`） | TUI 用途 |
|---|---|---|---|
| `$bg-canvas` | `#09090b` | `#fafafa` | 根屏幕与工作区背景 |
| `$bg-sidebar` | `#0c0c0f` | `#f4f4f5` | 左侧可折叠导航栏与表头 |
| `$bg-surface` | `#121215` | `#ffffff` | 卡片、面板、输入框、抽屉、模态框 |
| `$bg-elevated` | `#18181b` | `#e4e4e7` | 聚焦/选中行、当前导航项、日志槽 |
| `$border-subtle` | `#27272a` | `#d4d4d8` | 细框线（`tall` / `round` / `solid`）、分隔线 |
| `$border-strong` | `#3f3f46` | `#a1a1aa` | 激活焦点框、抽屉边缘、模态边框 |
| `$fg-primary` | `#fafafa` | `#09090b` | 主文本、KPI 数值、活跃标识符 |
| `$fg-secondary` | `#a1a1aa` | `#52525b` | 次级元数据、时间戳、正文 |
| `$fg-muted` | `#71717a` | `#71717a` | 占位符、禁用控件、弱化提示 |
| `$accent-primary` | `#10b981` | `#059669` | 主要正向按钮（`Approve`、`Save`）、存活脉冲 |
| `$accent-info` | `#0ea5e9` | `#0284c7` | 实体链接、选中轮次/标签高亮、信息徽章 |
| `$status-ok` | `#34d399` | `#065f46` | `merged`、`ok`、`none`、`SUBMITTED`、`available`、`active` |
| `$status-info` | `#38bdf8` | `#075985` | `PROVING`、`CHECKING`、`REVIEWING`、`QUEUED`、`in_progress`、`open` |
| `$status-ready` | `#6ee7b7` | `#047857` | `READY_TO_SUBMIT`、`ready_to_submit`（置顶可操作高亮） |
| `$status-warn` | `#fbbf24` | `#92400e` | `DRY RUN`、`drain`、`PAUSED_*`、`reworking`、`pending`、配置脏边框 |
| `$status-err` | `#f87171` | `#991b1b` | `stop`、`CRASHED`、`FAILED_*`、`ABORTED`、`exhausted`、`closed`、`BLOCKER` |
| `$status-muted` | `#a1a1aa` | `#52525b` | `UNPROVABLE`、`unprovable`、`solved_upstream`、`superseded` |

当 `theme == "system"` 时，`tlmc-terminal` 检测终端背景亮度（通过 Textual ANSI 背景查询 / 操作系统暗色模式提示），若无法检测则平稳回退至 `"dark"`。

### 3.2 双语本地化（`en` / `zh-CN`）

- **首次启动语言检测**：当 `settings.json` 尚未持久化 `locale` 时，`tlmc-terminal` 依次检查 `TLMC_LANG`、`LC_ALL`、`LC_MESSAGES`、`LANG` 及操作系统区域元数据。以 `zh` 开头的环境默认 `"zh"`，其余默认 `"en"`。在侧边栏底部、`AuthGateScreen` 或命令面板中切换 `[EN | 中文]` 会响应式更新所有已挂载组件并持久化至 `settings.json`。
- **技术术语保真规则**：
  - `"en"` 模式：与 Web Dashboard 一致的简洁英文标签（`Problems`、`Pull Requests`、`Max Parallel Workers`、`READY_TO_SUBMIT`）。
  - `"zh"` 模式：外壳、标题、筛选提示、空状态、确认对话框及 Toast 通知均渲染为简体中文（`题目与分诊`、`拉取请求`、`最大并发工作进程`），同时保留规范技术标识符：
    - 状态徽章在详情头部与宽屏上下文中将中文标签与原枚举并排展示（例如 `待审批 · READY_TO_SUBMIT`），在紧凑表格列中使用简洁中文徽章。
    - 配置项始终同时展示中文标题与精确的等宽点分键名（`最大并发工作进程  max_parallel`）。

### 3.3 响应式终端断点

| 终端宽度层级 | 列数 | 侧边栏行为 | 详情与分栏视图 | 数据表格 |
|---|---|---|---|---|
| **宽屏控制台** | `>= 120 cols` | 展开 `24-col` 分组侧边栏（手动按 `[` 可折叠为 `6-col` 窄轨） | `ProblemDetail` 65% / 35% 左右并排；`TaskDetail` 左侧轮次轨 + 双栏 `Checks` / `Review`；`68-col` 右侧抽屉 | 显示全部标准列 |
| **紧凑分屏** | `90 – 119 cols` | 自动折叠为 `6-col` 图标/热键窄轨（可按 `[` 展开） | `ProblemDetail` 上下堆叠（陈述与标签页在诊断与运维卡片上方）；`TaskDetail` 水平轮次条 + 双栏分割；`56-col` 右侧抽屉 | 显示优先列 + 水平滚动 |
| **窄屏 / SSH 分屏** | `< 90 cols` | 隐藏常驻窄轨；`Ctrl+B` / `[` 打开浮层导航抽屉 | 所有详情面板采用单栏纵向堆叠；抽屉扩展为 `92%` 宽度的模态面板 | 紧凑关键列 + 行展开详情摘要 |

### 3.4 统一键盘、鼠标与命令面板人体工学

全界面同时支持完整鼠标点击/滚动与键盘优先导航：

- **全局视图跳转**：`1` Overview、`2` Problems、`3` Tasks、`4` Pull Requests、`5` Context、`6` Activity、`7` Accounts、`8` Rework、`9` System、`0` Config。
- **命令面板（`Ctrl+P`）**：支持模糊搜索的 Textual 命令提供器，可跳转任意视图、切换服务器配置档、切换 `EN / 中文`、切换 `Dark / Light / System` 主题、设置全局 `Pause`（`none` / `drain` / `stop`）、开关自动刷新或退出登录。
- **通用列表与详情快捷键**：
  - `j` / `k` 或 `↑` / `↓`、`PgUp` / `PgDn`、`Home`（`g`） / `End`（`G`）：表格与滚动导航。
  - `Enter`：下钻至选中的 Problem / Task / PR 抽屉 / Account 抽屉 / Trace 步骤。
  - `Esc` / `Backspace`（非输入焦点时）：关闭当前模态框/抽屉，或弹出视图历史栈并**精确恢复先前的筛选胶囊、搜索词及分页偏移量**。
  - `/`：聚焦当前视图的搜索框或主筛选控件。
  - `r` / `F5`：立即手动刷新全局遥测与当前视图资源。
  - `[` 或 `Ctrl+B`：折叠/展开左侧导航栏。
  - `y`：通过双通道剪贴板复制主标识符或当前聚焦的代码/日志块（原生系统剪贴板 `pyperclip` + 适用于远程 SSH 终端的 ANSI OSC 52 转义序列 `\x1b]52;c;<b64>\a`）。
  - `o`：在系统默认浏览器/阅读器中打开关联外部 GitHub URL（或已下载的 `report.pdf`）；若处于无头环境或无法唤起，自动复制 URL/路径并弹出信息 Toast。
  - `?`：开关上下文快捷键速查表模态框。

---

## 4. 内部软件架构、SWR 资源存储与容错韧性

### 4.1 分层单向数据架构

```mermaid
flowchart TD
    CLI["cli.py（argparse: --version, --info, --server, --profile, --logout）"] --> App["TlmcTerminalApp（Textual App）"]
    App --> ConfigStore["LocalConfigStore（settings.json, profiles.json — 0600）"]
    App --> Vault["CredentialStore（macOS Keychain / Win Credential Manager / Ubuntu SecretService / MemoryFallback）"]
    App --> ApiClient["TlmcApiClient（httpx.AsyncClient + EndpointResolver + TofuTlsTransport）"]
    ApiClient --> Store["ResourceManager & TelemetryStore（SWR 轮询、去重、503/504 过期快照）"]
    Store --> Gate["AuthGateScreen（+ TlsTrustModal）"]
    Store --> Shell["AppShellScreen"]
    Shell --> TopBar["GlobalTelemetryBar + 条件显示 DegradedChannelBanner"]
    Shell --> Sidebar["CollapsibleSidebar（Monitor 1-6 | Control 7-0 | 底部控件）"]
    Shell --> Stack["WorkspaceNavigator（保留筛选状态的视图历史栈）"]
    Shell --> Modals["共享抽屉与防护模态框（PrDetailDrawer, AccountDetailDrawer, AgentRunTraceDrawer, ConfirmModal）"]
```

### 4.2 Stale-While-Revalidate（`ResourceController[T]`）与静默轮询

直接对标 Web Dashboard 的 `useResource.ts` 与 `TelemetryContext.tsx`：

1. **轮询频率**：
   - 全局 `TelemetryStore`：`GET /api/v1/status` 每 `10s`，`GET /healthz` 每 `30s`。
   - `OverviewView`：`GET /api/v1/quota` 每 `30s`，`GET /api/v1/events?limit=8` 在挂载/刷新时拉取。
   - `TasksView` 与 `TaskDetailView`：`GET /api/v1/tasks...` / `GET /api/v1/tasks/:id` 每 `15s`。
   - `ActivityView`（`Events` 标签页开启 `Live Tail` 时）：`GET /api/v1/events?after_id=<cursor>&limit=100` 每 `8s`。
   - 在 `GlobalTelemetryBar` 中暂停 `Auto-Poll` 将全局停止所有周期定时器，同时保持手动 `Refresh`（`r`）可用。
2. **零干扰 DOM/组件更新**：
   - 后台重验按行键（`id` / `name`）原地更新表格行，而非清空重挂组件。
   - **不变量**：当前 `DataTable` 光标行、垂直/水平滚动偏移、展开的构建日志折叠块、激活标签页，以及 `TaskDetailView` 中用户选中的 `Round #n` 在每次 `10s` / `15s` 后台轮询中均严格保持不变。
3. **瞬态 `503` / `504` 控制通道容错**：
   - 当 `status`、`healthz` 或当前视图轮询在**已加载过有效快照（`data is not None`）之后**遭遇 `502`/`503`/`504` 或瞬态网络超时，`ResourceController` 保留最近一次有效 `data` 快照并设置 `is_stale_error = True`。
   - `AppShellScreen` 在 `GlobalTelemetryBar` 正下方展示琥珀色 `DegradedChannelBanner`：
     `⚠ Control channel temporarily unreachable (504 gateway_timeout) — showing snapshot from 22s ago  [Retry]`。
4. **受保护写操作与 Toast 反馈**：
   - 所有高影响变更在发送 HTTP 请求前均须通过 `ConfirmModal` 显式确认：
     - `POST /api/v1/pause {"level": "stop"}`（切换至 `none` 或 `drain` 立即执行并带乐观忙碌指示；`stop` 需模态框确认）。
     - `POST /api/v1/problems/:id/reset`（破坏性确认）。
     - `POST /api/v1/problems/:id/rework/unlock`（支持输入可选显式新提交上限或默认 `+1` 的模态框）。
     - `POST /api/v1/submissions/:task_id/approve`（展示题目 ID、任务短 UUID、轮次编号及当前 `DRY RUN` / `LIVE SUBMIT` 模式）。
     - `POST /api/v1/tasks/:id/resume` 与 `POST /api/v1/tasks/:id/rebind-account`。
     - `POST /api/v1/accounts/:name/disable`（附可选原因输入）与 `DELETE /api/v1/accounts/:name`（包含两阶段 `409 pinned_tasks` 强制移除确认 + `purge_sandbox` 复选框）。
     - `POST /api/auth/sessions/:id/revoke` 与 `POST /api/auth/sessions/revoke-others`。
     - 受保护配置键的 `PUT /api/v1/config`（需显式解锁、非空审计 `reason` 及确认复选框）。
   - 每次变更操作均弹出非阻塞 Textual Toast 通知（`severity="information"` 或 `"error"`），并在活跃表单上显示行内错误提示。

---

## 5. 分屏功能与组件规范

### 5.1 `AuthGateScreen` 与 `TlsTrustModal`

```text
+----------------------------------------------------------------------------------+
|                                                      [EN | 中文]  [Theme: Dark]  |
|                +------------------------------------------------+                |
|                |  Σ  TLMC AutoSolver Terminal                 |                |
|                |  Precision Scientific Mission-Control TUI      |                |
|                |------------------------------------------------|                |
|                |  Saved Server   [10.0.0.8 (https)          v]  |                |
|                |  Server Address [10.0.0.8                   ]  |                |
|                |  Access Key     [••••••••••••••••••••] [Show]  |                |
|                |  [ ] Remember Access Key in OS Keychain        |                |
|                |                                                |                |
|                |  [               Unlock / Connect            ] |                |
|                |------------------------------------------------|                |
|                |  ● Backend & Redis OK (https://10.0.0.8)       |                |
|                |  🔒 Vault: macOS Keychain                      |                |
|                +------------------------------------------------+                |
+----------------------------------------------------------------------------------+
```

- **控件**：
  - `Saved Server` 选择器（`Select`）：列出 `profiles.json` 中已保存的配置档，外加 `+ New Server Connection` 与 `Forget Selected Profile`。选中配置档会自动回填 `Server Address` 与 `Remember Access Key`。
  - `Server Address`（`Input`）：支持 `IP`、`Domain`、`IP:Port`、`[IPv6]:Port` 或 `http(s)://...`。防抖后台 `/healthz` 探针实时更新底部可达性指示（`● PG · Redis OK (<resolved_url>)` 或降级/不可达状态），且绝不发送任何凭据。
  - `Access Key`（`Input(password=True)`）+ 行内 `Show / Hide` 切换按钮。
  - `Remember Access Key`（`Checkbox`）：默认不勾选（仅存储 Bearer `Session Token`）。勾选后将 `Access Key` 持久化至原生系统凭据库，用于 `401` 时自动续期。
  - 凭据库后端指示器：展示当前活跃凭据后端（`macOS Keychain`、`Windows Credential Manager`、`GNOME Keyring / SecretService`，或琥珀色 `Memory-Only Session (Keyring Unavailable)`）。
  - 结构化错误提示条（`role="alert"` 风格），明确区分：
    - `401 invalid_key`：访问密钥无效；
    - `429 rate_limited`：展示 `Retry-After` 倒计时（`60s`）；
    - `503 not_configured`：服务端尚未配置访问密钥哈希；
    - `401` 驱逐后的会话过期横幅；
    - 当全部 `http`/`https` × `80`/`443` 探测均失败时，展示详尽的多候选端点探测诊断信息。

### 5.2 `OverviewView`（`1`）— 四层指挥中心

消费 `TelemetryStore.status`（`10s`）、`GET /api/v1/quota`（`30s`）及 `GET /api/v1/events?limit=8`。

1. **第一层 — 4 列 KPI 条与交互式 Unicode `LifecycleFunnelBar`**：
   - KPI 卡片：`Problems Synced`（`sum(status.problems)`）、`Active Tasks`（`len(status.running)`）、`Ready to Approve`（`status.tasks.READY_TO_SUBMIT`，`> 0` 时翠绿高亮边框）以及 `Merged / Submitted`（`problems.merged / problems.submitted`）。
   - `LifecycleFunnelBar`：全宽按比例堆叠水平条，使用 Rich 彩色方块字符（`█`）呈现各生命周期状态（`available`、`in_progress`、`ready_to_submit`、`submitted`、`merged`、`resubmit_exhausted`、`unprovable`），配交互式图例胶囊显示精确计数与百分比。激活任意分段直接跳转至预筛选 `local_status=<status>` 的 `ProblemsView`。
2. **第二层 — 活跃与未完成任务表（`status.running`）**：
   - 排序优先级与 Web 完全一致：`READY_TO_SUBMIT` 置顶，其次是心跳丢失/暂停异常（`not alive` 或 `pause_reason is not None`），最后是活跃的 `PROVING` / `CHECKING` / `REVIEWING` / `QUEUED` 工作任务。
   - 列项：`Task`（8 位 UUID + `y` 复制）、`Problem`（11 位 ID）、`State`（`StatusBadge`）、`Round`（`#n`）、`Alive`（翠绿 `●` / 警告 `○`）、`Pause Reason` 与快捷操作（`READY_TO_SUBMIT` 行提供 `Review & Approve →`，直达 `TaskDetailView`）。
3. **第三层 — 自适应 `QuotaPanel`**：
   - **`mode == "single_account"`**：3 张角色卡片（`triage`、`prover`、`reviewer`），渲染 `provider`、`ok` 徽章、`reason`/`error`、配置下限（`weekly_min`、`five_hour_min`）以及每个 `readings[]` 窗口的 Rich 进度条（`window`、剩余 `%`、格式化 `reset_at` 倒计时）。
   - **`mode == "managed"`**：顶部 **可用健康槽位条（Available Healthy Slots Strip）**（来自 `quota.slots` 的 `triage`、`prover`、`reviewer`、`sync`、`submit`）+ **托管账号矩阵（Managed Account Matrix）**（`name`、`provider`、`status` 徽章、`roles[]`、并发计量条 `active_leases / max_concurrent`、`day_tokens / daily_token_limit` 与 `week_tokens / weekly_token_limit` 计量条以及窗口 `readings[]`）。在账号行按 `Enter` 打开 `AccountDetailDrawer`。
4. **第四层 — `RecentActivityCard`**：
   - 来自 `GET /api/v1/events?limit=8` 的紧凑 8 条动态流，配彩色事件分类徽章、题目/任务跳转触发器及跳转至 `ActivityView` 的 `View All Activity →` 按钮。

### 5.3 `ProblemsView`（`2`）

消费 `GET /api/v1/problems`，在详情下钻与返回间完整保留筛选状态。

- **筛选栏**：
  - 快捷 `local_status` 筛选胶囊：`All`、`available`、`in_progress`、`ready_to_submit`、`submitted`、`merged`、`resubmit_exhausted`、`unprovable`，与 `Local status` `Select` 同步。
  - `Upstream status` `Select`：`All`、`open`、`proven`、`disproven`。
  - `Min triage` 数字输入框（`0.00–1.00`）。
  - `Search problems`（快捷键 `/`），带 **300ms 异步防抖**、清空按钮及 `Reset Filters` 操作。
- **表格列与分页**：
  - `ID`（11 位等宽）、`Local`（`StatusBadge`）、`Upstream`（`StatusBadge` + 存在时显示 `@first_solver` 标注）、`Triage`（`0.85` + 8 格 Unicode 进度条 `▰▰▰▰▰▰▱▱` + 当 `triage_notes.likely_false == True` 时显示琥珀色 `⚠`）、`Difficulty`（`est_difficulty` 芯片）、`Ext PRs`（当 `len(foreign_open_prs) > 0` 时显示琥珀色 `N ext PR` 徽章）、`Submissions`（`submissions / (rework_max_submissions or "def")`）、`Synced`（相对时间）。
  - 标准 `DataTablePager`（`limit=50`、`offset`、`Prev` / `Next`、`Showing X–Y of Total`）。

### 5.4 `ProblemDetailView`（`/problems/:id`）

消费 `GET /api/v1/problems/:id`、条件性拉取 `GET /api/v1/problems/:id/unprovable-report`，以及写操作 `PUT .../rework/limit`、`POST .../rework/unlock`、`POST .../reset`。

- **左侧主栏（`>= 120 cols` 时占 `65%` 宽度，较窄终端置于顶部）**：
  1. **猜想陈述阅读器（Conjecture Statement Reader）**：
     - 工具栏：`statement_truncated == True` 时显示 `TRUNCATED` 警告胶囊、`[Rendered | Raw Markdown]` 分段开关及 `Copy` 按钮。
     - **`Rendered` 模式**：安全 Rich Markdown 渲染器，内置确定性 **LaTeX 转 Unicode 数学转写器**，处理 `$...$` 与 `$$...$$` 片段（转换希腊字母 `\alpha..\Omega`、运算符 `\forall \exists \in \notin \subseteq \cup \cap \leq \geq \neq \equiv \approx \to \mapsto \iff \sum \prod \int \infty \mathbb{N,Z,Q,R,C}`、上下标 `x^2, a_n`，并将块级公式 `$$...$$` 渲染为居中缩进数学块，同时对围栏 Lean 代码块启用 Rich `Syntax(..., "lean4")` 语法高亮）。
     - **`Raw Markdown` 模式**：使用 Rich `Syntax(..., "markdown")` 渲染自动换行的原始等宽源码，便于无歧义检视 LaTeX。
  2. **条件性不可证报告卡片（`UNPROVABLE.md`）**：
     - 当 `local_status == "unprovable"` 或 `unprovable_category` 非空时自动拉取；显示文件路径、截断徽章、`Copy` 按钮及渲染后的数学/Markdown 内容。
  3. **三标签页关联检视器（`Tasks (N)` | `Submissions (N)` | `Rejections (N)`）**：
     - `Tasks`：`Task`（短 UUID → 跳转 `TaskDetailView`）、`State`、`Round`、`Model`、`Outcome`、`Rework`（`of #id`）、`Pause Reason`、`Created / Finished`。
     - `Submissions`：`Attempt`（`#attempt_no`）、`PR`（`PR #n ↗` + `o` 浏览器打开）、`State`、`Branch`（可复制）、`Task` 跳转、时间戳，以及打开 `PrDetailDrawer(s.id)` 的 `Details` 操作。
     - `Rejections`：`Status`、`Kind`、`Category`、`Summary`、结构化分点 `action_items[]` 以及 `Detected At`。
- **右侧运维栏（占 `35%` 宽度）**：
  1. **状态与归属卡片**：`local_status`、`upstream_status`、`@first_solver`、`unprovable_category`、`last_synced_at`。
  2. **`TriageDiagnosticsCard`**：可视化评分条、`est_difficulty`、`well_defined` 徽章、`likely_false` 警告徽章、`small_counterexample_hint`、可点击的 `Triage Run #agent_run_id`（打开 `AgentRunTraceDrawer` 进行单次运行步骤检视！）以及可折叠 `Raw JSON` 视图。
  3. **外部未关闭 PR 警告卡片**：每当 `len(foreign_open_prs) > 0` 时展示，列出外部 PR 编号、标题、`@author` 与 `o` 浏览器打开触发器。
  4. **运维控制与返工策略卡片**：显示 `effective_rework_limit`、覆盖数字输入框 + `Save Limit`（`PUT problems/:id/rework/limit`，留空重置为 `null` 全局默认）、`Unlock Rework` 按钮（弹出支持可选自定义上限的模态框）以及破坏性 `Reset Problem` 按钮（弹出 `ConfirmModal`）。

### 5.5 `TasksView`（`3`）

消费 `GET /api/v1/tasks`（`15s` 静默轮询）。

- **筛选栏**：快捷胶囊（`All`、`READY_TO_SUBMIT`、`PROVING`、`REVIEWING`、`PAUSED_QUOTA`、`CRASHED`），与完整 13 状态 `Task state` `Select`（`QUEUED`、`PROVING`、`CHECKING`、`REVIEWING`、`READY_TO_SUBMIT`、`SUBMITTED`、`PAUSED_QUOTA`、`PAUSED_MANUAL`、`CRASHED`、`UNPROVABLE`、`FAILED_CHECKS`、`FAILED_REVIEW`、`ABORTED`）同步。
- **列项**：`Task`（8 位 UUID + 复制）、`Problem`（11 位 ID）、`State`（`StatusBadge`）、`Round`（`#n`）、`Prover`（`provider / model`）、`Rework`（`of #id`）、`Crashes`（`crash_count > 0` 时绯红徽章）、`Alive`（`●` / `○`）、`Created / Duration`（相对时间戳 + 耗时）。

### 5.6 `TaskDetailView`（`/tasks/:id`）— 四标签页工作区与流水线检视器

消费 `GET /api/v1/tasks/:id`（`15s` 静默轮询）、可选 `GET /api/v1/config`（用于解析 GitHub 证明文件链接），以及写操作 `POST /api/v1/submissions/:id/approve`、`POST /api/v1/tasks/:id/resume`、`POST /api/v1/tasks/:id/rebind-account`。

- **顶部操作与条件横幅**：
  - 操作按钮：
    - `Resume Task`（当 `not data.alive` 且 `state in {"PAUSED_QUOTA", "PAUSED_MANUAL", "CRASHED"}` 时显示）→ 打开 `ConfirmModal` → `POST tasks/:id/resume`。
    - `Rebind Account`（当 `not data.alive` 且 `finished_at is None` 时显示）→ 打开 `RebindAccountModal`，提供与 Web 对话框一致的三项单选：（1）`Auto-select on next run`（`{"auto": True}`）、（2）来自 `GET /api/v1/accounts?role=prover` 的证明器账号列表（`{"account": "<selected>"}`）、（3）手动输入账号名（`{"account": "<manual>"}`）→ `POST tasks/:id/rebind-account`。
    - `Refresh` 按钮。
  - **翠绿色 `READY_TO_SUBMIT` 审批横幅**：醒目提示条配 `Approve Submission` 主按钮，点击打开 `ConfirmModal`（汇总 `problem_id`、短 `task_id`、`round` 及 `DRY RUN` / `LIVE SUBMIT` 模式）→ `POST submissions/:id/approve`。
  - **元数据条**：`Problem` 链接、`Round`、`Outcome`、`Prover`、`Alive` 脉冲、`Crashes`、条件显示 `pause_reason`、`resume_stage · resume_after`、关联 `PR #n` 胶囊（打开 `PrDetailDrawer`）+ 外部 GitHub 证明快捷链接（`Main.lean ↗`、`report.tex ↗`、`report.pdf ↗`、`Commit ↗`，经由与 `src/utils/githubLinks.ts` 对齐的 `build_github_proof_links` 构建），以及可折叠 `Rework Context`。
- **四标签页检视器**：
  1. **`Pipeline`（`RoundPipelineInspector`）**：
     - 轮次选择列表（`Round #n`、`StatusBadge`、`reviewer_model`、轮次耗时）。用户选中的轮次**绝不会被 15s 后台轮询重置**。
     - `[Structured | Raw JSON]` 切换开关。
     - **`ChecksMatrix`（`check_result`）**：总体 `6 / 6 Passed` 或 `Failed` 徽章 + 6 项校验行（`forbidden_tokens`、`lake_build`、`axioms`、`latex`、`layout`、`scripts`）配 `✔` / `✖` 图标。简短详情行内显示；多行构建日志渲染于可折叠深色等宽面板（`ok == False` 时自动展开）并附 `Copy Log` 按钮。
     - **`ReviewVerdictPane`（`review_verdict`）**：4 枚门禁徽章（`Pass`、`Compiled`、`Semantic Match`、`Format OK`）、`summary` 正文面板，以及按严重级别排序的 `ReviewIssue` 卡片（`BLOCKER` 绯红、`MAJOR` 琥珀、`MINOR` 青色/中性），突出等宽 `location` 与 `fix_hint`（旧版结构优雅降级为格式化键值 JSON）。
  2. **`Artifacts`（`ArtifactExplorerPane`）**：
     - `Source` 下拉选择（`available_sources`，默认 `"workspace"`），查询 `GET tasks/:id/artifacts?source=...`。
     - 分栏文件浏览器（`path`、`kind` 芯片、`format_byte_size`）+ 内容查看器：
       - `lean` / `latex` / `json` / `text`：带行号的 Rich `Syntax` 代码查看器（`GET tasks/:id/artifacts/text`），含截断徽章与 `Copy File` 按钮。
       - `markdown`：双模式 `[Rendered | Raw Markdown]` 数学/Markdown 查看器 + `Copy File`。
       - `pdf`（`report.pdf`）：专用 **PDF 产物操作面板**，流式拉取 `GET /api/v1/tasks/:id/artifacts/pdf?source=...` 并显示进度、字节大小与 SHA-256 摘要，提供两项主操作：
         - **`Save PDF As…`**（默认路径 `<Downloads>/tlmc-<problem_id>-<task_short>-report.pdf`，支持编辑目标路径）；
         - **`Open in System PDF Viewer`**（保存至目标/临时文件并调用 macOS `open`、Windows `os.startfile` 或 Ubuntu 桌面 `xdg-open`；无头 SSH 下通过 Toast 清晰提示已保存文件路径）。
  3. **`Trace`（`AgentTracePane`）**：
     - 左侧运行列表（`GET ctx/runs?task_id=:id&limit=50`）：`#run.id`、`R<round_n>`、`agent · role`、`account_name`、`exit <code>` 或 `Unarchived` 徽章、Token 用量（`in / out`）、`step_count`。
     - 右侧分页步骤查看器（`GET ctx/runs/:run_id/steps?kind=...&limit=100&offset=...`）：类型筛选胶囊（`All`、`thinking`、`text`、`tool_call`、`tool_result`）、`#step_idx`、时间戳、`Copy` 按钮、等宽步骤内容；从 `ContextView` 深链跳转而来（携带 `run_id` 与 `step_idx`）时自动滚动定位并高亮对应步骤。
  4. **`Events`**：
     - 带时间戳的任务事件时间线，渲染 `event.type` 徽章、行内 `key=value` 载荷芯片，以及复杂对象的可折叠 `Raw JSON` 块。

### 5.7 `PullRequestsView`（`4`）与共享 `PrDetailDrawer`

- **`PullRequestsView`**：
  - 状态胶囊与 `Select`：`All`、`open`、`merged`、`closed`、`superseded` + `DataTablePager`。
  - 列项：`PR`（`#pr_number ↗` 或 `sub-<id>`）、`Problem`、`Attempt`（`#attempt_no`）、`PR State`（`StatusBadge`）、`Branch`（可复制）、`Comments`（`comments_count`）、`Rejection`（`StatusBadge(rejection.status)` + `category`）、`Timestamps` 与 `Details` 触发器。
- **共享右侧停靠 `PrDetailDrawer`（`GET /api/v1/prs/:id`）**：
  - 在 `PullRequestsView`、`ProblemDetailView`（`Submissions` 标签页）、`TaskDetailView`（提交胶囊）及 `ReworkView` 间复用。
  - **四段式结构**：
    1. **标题与 Git 元数据**：`PR #n`、`StatusBadge(pr_state)`、`Attempt #k`、`Problem` 与 `Task` 跳转按钮、`Open PR on GitHub ↗` + 证明文件链接（`Main.lean`、`report.tex`、`report.pdf`、`Commit`），以及可复制的 `branch`、`commit_sha`、`submission_dir`。
    2. **AI 拒稿诊断（`rejection`）**：`StatusBadge`、`kind`、`category`、`summary`、`action_items[]` 清单；当 `rejection.status == "exhausted"` 时显示行内 `Unlock Rework` 按钮。
    3. **同题提交历史（`history[]`）**：交互式时间线 `#1 .. #k`，展示 `PR #n`、`pr_state`、`created_at`；选中任意其他尝试可原地切换抽屉至对应提交 ID。
    4. **GitHub 审查与评论（`pr_comments[]`）**：按时间顺序展示 `@author`、审查状态徽章（`CHANGES_REQUESTED`、`APPROVED`、`COMMENTED`）、时间戳及 Rich Markdown 正文。

### 5.8 `ContextView`（`5`）— Agent 步骤全文检索

消费 `GET /api/v1/ctx/search`。

- 搜索表单：关键词输入 `q` + 4 个可选筛选条件（`Problem ID`、`Task UUID`、`Agent` `[All | zcode | agy | codex]`、`Step Kind` `[All | thinking | text | tool_call | tool_result]`）。
- 结果卡片：显示 `#run_id`、`step <step_idx>`、`agent`、`role`、`kind` 徽章、`R<round_n>`、可点击的 `problem_id` 跳转，以及 **`Open in Trace →`** 按钮（直接跳转至 `TaskDetailView(hit.task_id, tab="trace", run_id=hit.run_id, step_idx=hit.step_idx)`）。
- **安全高亮渲染**：将 FTS 的 `<<...>>` 标记拆分为带琥珀色高亮样式的 `rich.text.Text` 片段，绝不解释不受信任 Agent 输出中的任何 Rich 标记标签。

### 5.9 `ActivityView`（`6`）— 实时事件与审计日志

- **标签页 1 — `Events`（`GET /api/v1/events?after_id=<cursor>&limit=100`）**：
  - `Live Tail` 开关（每 `8s` 增量轮询并追加至去重的 500 条降序环形缓冲区）+ 手动 `Refresh`。
  - 与 Web 一致的 6 个客户端事件分类胶囊（`All`、`Transitions`、`Accounts`、`PRs & Sync`、`Control Audit`、`Errors`），复用相同的 `classify_event_category(ev.type)` 规则 + 即时实体/载荷子串搜索框。
  - 行内容：`#id`、UTC 时间戳、彩色 `type` 徽章、`problem_id` / `task_id` 跳转链接以及 `key=value` 载荷芯片。
- **标签页 2 — `Audit Logs`（`GET /api/v1/audit-logs`）**：
  - 筛选器：`HTTP Method`（`All`、`GET`、`POST`、`PUT`、`DELETE`）、`HTTP Status` 数字输入及 `200ms` 防抖 `q` 搜索 + `DataTablePager`（`limit=50`）。
  - 列项：`Timestamp`、`Session ID`、`Method`、`Path`、按颜色区分的 `Status`（`2xx` 翠绿 / `>=400` 绯红）以及格式化 JSON `Detail`。

### 5.10 `AccountsView`（`7`）、`AccountDetailDrawer` 与 `AccountLimitsModal`

- **`AccountsView`（`GET /api/v1/accounts`）**：
  - 筛选 `Select`：`Provider`（`zcode`、`agy`、`codex`、`github`）、`Role`（`triage`、`prover`、`reviewer`、`sync`、`submit`）、`Status`（`active`、`cooldown`、`exhausted`、`disabled`、`needs_reauth`）以及 `Reset Filters`。
  - 当 `mode == "single_account"` 时，渲染信息性 `Single-Account Mode` 卡片说明 `tlmc account` 账号池工作原理。
  - 当 `mode == "managed"` 时，渲染完整账号表格（`Name` + 角色芯片、`Provider`、`Subject`、`Status`、`Priority`、`Leases`、紧凑 `Usage / Limit`、`Token Expiry`、`Cooldown`、`Details`）。
- **`AccountDetailDrawer`（`GET /api/v1/accounts/:name`）**：
  - 操作工具栏：`Enable`（`POST .../enable`）、`Disable`（带可选原因的模态框 → `POST .../disable`）、`Force Refresh`（`POST .../refresh`）、`Edit Limits`（打开 `AccountLimitsModal`）以及 `Remove`（`DELETE /api/v1/accounts/:name`）。
  - **两阶段 `409 pinned_tasks` 移除流程**：初始移除模态框包含 `Purge account sandbox directory` 复选框（`force=False`）。若服务端返回 `409 pinned_tasks`，自动过渡至二阶段 **强制移除（Force Remove）** 确认模态框，展示 `data.pinned_tasks` 数量后再发送带 `{"force": True, "purge_sandbox": ...}` 的 `DELETE` 请求。
  - **`AccountLimitsModal`（`PUT /api/v1/accounts/:name/limits`）**：多选 `roles` 复选框（`triage`、`prover`、`reviewer`、`sync`、`submit`）、整数输入 `priority` 与 `max_concurrent`、可选浮点下限 `weekly_min` / `five_hour_min`（`0.00–1.00`）以及可选整数上限 `daily_token_limit`、`weekly_token_limit`、`daily_request_limit`（留空提交 `null`）。
  - **Unicode `QuotaSnapshotsChart`（`data.snapshots`）**：按 `window`（`five_hour`、`weekly` 等）分组历史 `QuotaSnapshotItem` 数据点，使用 Rich 盲文点阵字符（`⠀..⣿`）渲染多序列百分比时间序列折线图（`0%–100%`），附带系列色标图例、最新剩余 `%` 及重置时间戳。
  - **最近账号事件**：可滚动的 `data.recent_events` 动态流，附带题目/任务跳转链接。

### 5.11 `ReworkView`（`8`）

消费 `GET /api/v1/rework/settings`、`GET /api/v1/prs?limit=50`、`PUT /api/v1/config` 及 `POST /api/v1/problems/:id/rework/unlock`。

- **拒稿状态 KPI 条**：高对比度计数卡片，展示 `rework.rejections` 各分桶（`pending`、`reworking`、`exhausted`、`reason_unknown` 等）。
- **服务策略卡片**：带脏状态追踪的表单控件，涵盖 `rework.enabled`（`Switch`）、`rework.mode`（`Select`：继承 `null` / `auto` / `manual`）、`rework.detect`（`closed` | `changes_requested` | `both`）、`rework.resubmit_strategy`（`new_pr` | `update_or_new` | `reopen`）、`rework.max_submissions_per_problem` 及 `rework.poll_minutes` + `Save Rework Settings` 按钮（`PUT /api/v1/config`）。
- **已追踪拒稿表格**：筛选出 `rejection` 非空的 PR，展示 `Problem` 跳转、`PR #n` + `Details`（`PrDetailDrawer`）、`Status`、`Category`、`Summary`，以及当 `rejection.status == "exhausted"` 时的行内 `Unlock` 按钮。

### 5.12 `SystemView`（`9`）

消费 `GET /api/v1/system/health`、`GET /api/v1/sync-runs?limit=20&offset=...`、`GET /api/auth/sessions`、`POST /api/auth/sessions/:id/revoke` 及 `POST /api/auth/sessions/revoke-others`。

- **Supervisor 警告条**：当 `supervisor_available == False` 时显示琥珀色横幅。
- **守护进程网格（`health.daemons`）**：为 `account-manager`、`scheduler`、`resumer`、`pr-tracker`、`archiver`、`control` 等守护进程渲染卡片，展示 `ALIVE` / `STALE` 徽章、`PID`、`Age (s)`、`Lock Held`、`Supervisor State` 及最近 `heartbeat_ts`。
- **Redis 水位卡片（`health.redis`）**：`Pause` 徽章 + 4 张带 Unicode 进度条的指标卡片（`lake_slots_used / lake_slots_total`、`pr_rate_last_hour / pr_rate_limit`、`effective_concurrency / max_parallel` 以及 `archive_queue_len`）。
- **同步运行记录表（Sync Runs）**：分页（`limit=20`）展示上游同步历史（`#id`、`started_at`、10 位 `upstream_sha`、`new_problems`、`newly_solved`、`statement_changed`、`foreign_pr_problems`、`error`）。
- **活跃认证会话卡片（Active Auth Sessions）**：列出所有 Web 与终端会话（`#id`、`ip`、`created_at`、`last_seen_at`、`expires_at`、`Current` / `Active` / `Revoked` 徽章），非当前活跃会话提供行级破坏性 `Revoke` 按钮，顶部提供 `Revoke All Others` 按钮（均由 `ConfirmModal` 保护）。

### 5.13 `ConfigView`（`0`）— 完整 60+ 字段域编辑器与可视化审计日志

消费 `GET /api/v1/config`、`GET /api/v1/config/schema`、`GET /api/v1/config/revisions` 以及 `PUT /api/v1/config`。

- **顶部模式开关**：`[Basic | Advanced]` 切换 + 顶部 `Save Changes` 按钮。
- **5 张可编辑域卡片**（与 `src/features/config/configFields.ts` 中全部字段一一对应）：
  1. `Concurrency & Pause`：`max_parallel`、`adaptive_concurrency`、`pause`。
  2. `Triage`：`triage.enabled`、`triage.batch_size`（+ Advanced：`triage.cli`、`triage.model`、`triage.reasoning_level`、`triage.effort`、`triage.selection_policy`、`triage.fallbacks`）。
  3. `Models & Review Policy`：`prover.model`、`reviewer.model`、`review.mode`、`review.max_rounds`（+ Advanced：`prover.{cli,reasoning_level,effort,timeout_hours,session_db_per_task,selection_policy,fallbacks}`、`reviewer.{cli,reasoning_level,effort,timeout_hours,isolated_project,selection_policy,fallbacks}`、`review.require_distinct_provider`）。
  4. `Quota Thresholds`：`quota.weekly_min`、`quota.five_hour_min`（+ Advanced：`quota.cache_seconds`、按角色的 `quota.{triage,prover,reviewer}.{weekly_min,five_hour_min}` 可空浮点数）。
  5. `Submission, Resumer & Rework`：`submit.mode`、`submit.max_prs_per_hour`、`pr_tracker.poll_minutes`、`resumer.interval_seconds`（+ Advanced：`submit.recheck_upstream`、`resumer.{max_crash_retries,unknown_reset_probe_minutes}`、`rework.{enabled,mode,detect,resubmit_strategy,max_submissions_per_problem,poll_minutes}`）。
- **结构化嵌套编辑器**：
  - **`FallbackChainModal`（`type == "fallbacks"`）**：行内显示摘要徽章（`N fallback entries [Edit…]`）；打开模态框可新增、编辑、排序（`Move Up` / `Move Down`）及删除 `{cli, model, reasoning_level, effort}` 条目并校验（`cli in {"zcode", "agy", "codex"}`、`model` 非空）。
  - **`StringListModal`（`type == "string_list"`）**：用于 `isolation.blocked_urls` 与 `isolation.extra_blocked_paths` 的结构化列表编辑器（增删与排序）。
- **脏字段追踪与 `UnsavedChangesBar`**：
  - 已修改字段显示琥珀色左边框、`was <original>` 指示及单字段 `↺ Revert` 按钮。
  - 每当 `len(editable_patch) > 0` 时底部吸底展示 `UnsavedChangesBar`，显示修改字段计数、`Discard` 与 `Save Changes`（发送 `PUT /api/v1/config`，载荷 `{"patch": editable_patch}`）。
- **受保护安全设置卡片**（`dry_run`、`isolation.enabled`，外加横跨 `isolation.*`、`github_id`、`fork_repo`、`upstream_repo`、`lean.*`、`quota.glm_*`、`accounts.*`、`control.*` 的 22 个高级受保护键）：
  - 默认以琥珀色警告边框锁定为只读。
  - 点击 `Edit Protected…` 解锁控件并展开必填 `Reason for protected change` 输入框、确认复选框及 `Save Protected Changes` 按钮（发送 `PUT /api/v1/config`，载荷 `{"patch": protected_patch, "confirm": True, "reason": reason}`）。
- **可折叠 Schema 规则（`config/schema`）**：双栏前缀徽章摘要（`Editable Prefixes` vs `Protected Prefixes`）+ 原始 JSON 折叠块。
- **可视化修订历史表（`config/revisions`）**：列项 `#id`、`Time`、`Actor` 与 `Changes`，将 `r.diff` 中每个键渲染为 `[old_value]`（绯红删除线）`→` `[new_value]`（翠绿粗体）。

---

## 6. CLI 接口、包目录布局、PyInstaller 打包与测试

### 6.1 CLI 参数与环境变量

`tlmc-terminal` 在新增运维参数的同时，与现有 CI 冒烟测试保持 100% 向后兼容：

```text
usage: tlmc-terminal [-h] [-V] [--info] [--server SERVER] [--profile PROFILE]
                     [--lang {en,zh}] [--theme {dark,light,system}]
                     [--ca-bundle PATH] [--logout] [--all]
```

| 参数 / 环境变量 | 行为 |
|---|---|
| （无参数） | 启动全屏 Textual TUI，若存在有效凭据则自动连接上次活跃的服务器配置档 |
| `-V`, `--version` | 打印 `tlmc-terminal <version>` 并以退出码 `0` 退出（现有 CI 契约） |
| `--info` | 打印单行运行时与密钥环后端摘要（`tlmc-terminal <ver> \| os=... arch=... python=... keyring=...`）并以 `0` 退出（兼容现有 CI 契约） |
| `--server`, `TLMC_SERVER` | 启动时要连接的目标 `IP`、`IP:Port`、主机名或 `http(s)://...` URL |
| `--profile` | 启动时激活的 `profiles.json` 中的配置档 ID 或标签 |
| `TLMC_ACCESS_KEY` / `TLMC_TOKEN` | 供无头 SSH / 自动化使用的临时凭据注入（绝不写入磁盘） |
| `--ca-bundle`, `TLMC_CA_BUNDLE` | 用于 TLS 校验的自定义 PEM CA 证书包路径 |
| `--lang {en,zh}`, `TLMC_LANG` | 覆盖当前会话的 UI 语言 |
| `--theme {dark,light,system}` | 覆盖当前会话的 TUI 配色主题 |
| `--logout [--server S \| --all]` | 从操作系统凭据库中清除目标/当前活跃服务器（传入 `--all` 时清除全部已保存配置档）的 `session` 令牌与 `access_key`，并以 `0` 退出 |

### 6.2 Python 包目录布局（`The-Last-Math-Competition-AutoSolver-Terminal`）

```text
The-Last-Math-Competition-AutoSolver-Terminal/
  entrypoint.py                            # 现有 PyInstaller 入口文件
  pyproject.toml                           # Python >=3.12 包元数据与依赖
  requirements.txt                         # 锁定运行时依赖
  requirements-build.txt                   # PyInstaller 与测试/开发依赖
  src/tlmc_terminal/
    __init__.py                            # 包版本号
    cli.py                                 # CLI 解析器、--version/--info/--logout、App 启动器
    types.py                               # 与后端 JSON 1:1 对应的类型化 dataclass / TypedDict
    config/
      paths.py                             # platformdirs 配置/下载路径与 0600 原子写入器
      settings.py                          # UserSettings 与 ServerProfile 模型及持久化
    auth/
      keyring_store.py                     # 显式 macOS/Windows/SecretService 绑定 + MemoryFallback
    api/
      discovery.py                         # IP:Port / 80 / 443 候选生成器与 /healthz 验证器
      tls.py                               # 对端证书 SHA-256 提取器与 TOFU 钉扎 httpx transport
      client.py                            # 异步 TlmcApiClient、401 单飞自动重登、PDF 流式下载
    state/
      resource.py                          # 泛型异步 SWR ResourceController[T] 与 503/504 过期保留
      telemetry.py                         # 共享 status（10s）与 healthz（30s）存储及全局 Pause 操作
    i18n/
      en.py                                # 规范英文文案词典
      zh.py                                # 简体中文文案词典
      translator.py                        # 操作系统语言检测、I18nManager、双语枚举格式化器
    utils/
      clipboard.py                         # 双通道剪贴板（pyperclip + OSC 52 转义序列）
      external.py                          # 跨平台浏览器 URL 与 PDF 阅读器启动器
      github_links.py                      # 证明产物与提交的 GitHub URL 构建器
      math_markdown.py                     # 安全 Rich Markdown + LaTeX 转 Unicode 数学转写器
      unicode_charts.py                    # 按比例漏斗条与盲文点阵时序折线图渲染器
    ui/
      theme.py                             # 暗色碳黑与亮色学术纸面 Textual 主题及 TCSS
      app.py                               # TlmcTerminalApp、全局快捷键绑定、CommandPalette 提供器
      shell.py                             # AppShellScreen、GlobalTelemetryBar、Sidebar、ViewHistoryStack
      widgets/
        status_badge.py                    # 语义 StatusBadge 组件
        pager.py                           # DataTablePager 组件
        markdown_math.py                   # 双模式 [Rendered | Raw] Markdown/数学查看器组件
        code_viewer.py                     # 带行号 Rich Syntax 代码查看器组件
      modals/
        confirm.py                         # 受保护 ConfirmModal（支持附加子输入框/复选框）
        tls_trust.py                       # TlsTrustModal（X.509 详情 + SHA-256 TOFU 钉扎 / CA 证书包）
        account_limits.py                  # AccountLimitsModal
        rebind_account.py                  # RebindAccountModal
        fallback_chain.py                  # FallbackChainModal（增/改/排/删回退链条目）
        string_list.py                     # StringListModal
        help_sheet.py                      # 快捷键速查表模态框
      drawers/
        pr_detail.py                       # 共享四段式 PrDetailDrawer
        account_detail.py                  # AccountDetailDrawer + QuotaSnapshotsChart
        agent_trace.py                     # 共享 AgentTracePane 与单次运行 AgentRunTraceDrawer
      views/
        auth_gate.py                       # AuthGateScreen
        overview.py                        # OverviewView
        problems.py                        # ProblemsView
        problem_detail.py                  # ProblemDetailView
        tasks.py                           # TasksView
        task_detail.py                     # TaskDetailView + RoundPipelineInspector + ArtifactExplorerPane
        prs.py                             # PullRequestsView
        context.py                         # ContextView
        activity.py                        # ActivityView（Events 实时追踪 + Audit Logs）
        accounts.py                        # AccountsView
        rework.py                          # ReworkView
        system.py                          # SystemView
        config_fields.py                   # 完整 60+ 可编辑与受保护字段注册表
        config.py                          # ConfigView + UnsavedChangesBar + RevisionDiffTable
  tests/
    test_cli.py                            # --version、--info、--logout CLI 契约测试
    test_discovery_and_tls.py              # IP:Port 80/443 矩阵、/healthz 签名、TOFU SHA-256 钉扎与不匹配
    test_keyring_store.py                  # macOS/Windows/SecretService 后端选择、无头内存回退、隔离性
    test_api_client_and_swr.py             # Bearer 认证、401 单飞重登、503/504 过期保留、PDF 流式下载
    test_i18n_and_utils.py                 # 语言检测、LaTeX 转 Unicode 数学、OSC 52、盲文图表、GitHub 链接
    test_tui_auth_and_shell.py             # Textual Pilot 无头测试：AuthGate、侧边栏、遥测栏、Pause 防护
    test_tui_monitor_views.py              # Textual Pilot 测试：Overview、Problems/Detail、Tasks/Detail、PRs、Context、Activity
    test_tui_control_views.py              # Textual Pilot 测试：Accounts/409 移除、Rework、System/sessions、Config/Fallbacks
```

### 6.3 精选依赖与 PyInstaller 跨平台兼容性

- **运行时依赖**：
  - `textual>=1.0.0` 与 `rich>=13.9.0`（TUI 引擎、语法高亮、表格、Markdown）
  - `httpx>=0.28.0` 与 `certifi>=2024.8.30`（异步 HTTP/HTTPS 客户端与 CA 证书包）
  - `keyring>=25.5.0`（在 `sys_platform == 'win32'` 上配合 `pywin32-ctypes`，在 `sys_platform == 'linux'` 上配合 `SecretStorage>=3.3.3`、`jeepney>=0.8.0`、`cryptography>=43.0.0`）
  - `platformdirs>=4.3.0`（操作系统原生用户配置与 Downloads 目录）
  - `pyperclip>=1.9.0`（操作系统剪贴板桥接，与内置 OSC 52 输出互补）
- **PyInstaller `--onefile` 打包规则（`.github/workflows/build.yml`）**：
  - 将全部 TCSS 样式表作为 Python 字符串常量内嵌在 `src/tlmc_terminal/ui/theme.py` 中，确保在 `sys._MEIPASS` 环境下不会出现任何外部 `.tcss` 文件路径解析问题。
  - 传入 `--collect-submodules rich._unicode_data` 与 `--collect-submodules textual.widgets`，确保动态加载的 Rich Unicode 宽度表与 Textual 组件始终被完整打包。
  - 按平台显式传入 `--hidden-import keyring.backends.macOS`（macOS）、`--hidden-import keyring.backends.Windows`（Windows）和 `--hidden-import keyring.backends.SecretService`（Ubuntu），确保打包二进制文件确定性解析原生凭据库而不受 `importlib.metadata` 缺失影响。
  - 扩展 CI 冒烟测试步骤，在三大操作系统 runner 上均执行 `--version`、`--info` 以及无头非交互式 `--help` 校验。

---

## 7. 完整 API 至 TUI 对等矩阵（全部 45 个接口）

| HTTP 方法与接口 | 轮询 / 触发方式 | 目标 TUI 屏幕 / 组件 |
|---|---|---|
| `GET /healthz` | 预检发现 + `30s` 静默轮询 | `EndpointResolver`、`AuthGateScreen` 底部、`GlobalTelemetryBar` |
| `POST /api/auth/login` | 解锁提交 / `401` 单飞自动重登 | `AuthGateScreen`、`TlmcApiClient` |
| `GET /api/auth/me` | 启动会话检查 | `TlmcTerminalApp` 启动流程 |
| `POST /api/auth/logout` | 侧边栏 `Log out` / `--logout` CLI | `AppShellScreen`、`cli.py` |
| `GET /api/auth/sessions` | 视图挂载 / 刷新 | `SystemView`（活跃认证会话表） |
| `POST /api/auth/sessions/:id/revoke` | 受保护行操作 | `SystemView` → `ConfirmModal` |
| `POST /api/auth/sessions/revoke-others` | 受保护顶部操作 | `SystemView` → `ConfirmModal` |
| `GET /api/v1/audit-logs` | 标签页激活 / 筛选 / 翻页（`200ms` 防抖） | `ActivityView`（`Audit Logs` 标签页） |
| `GET /api/v1/status` | `10s` 共享静默轮询 | `GlobalTelemetryBar`、`OverviewView`（`KPIs`、`LifecycleFunnelBar`、`ActiveTasksTable`） |
| `POST /api/v1/pause` | 顶栏点击 `none`/`drain`；`stop` 受保护 | `GlobalTelemetryBar`（`stop` 配合 `ConfirmModal`） |
| `GET /api/v1/quota` | `Overview` `30s` 静默轮询 | `OverviewView`（`QuotaPanel`：单账号与托管模式） |
| `GET /api/v1/events` | `Overview` 挂载（`limit=8`）；`Activity` `8s` 增量追踪（`after_id`） | `OverviewView`（`RecentActivityCard`）、`ActivityView`（`Events` 标签页） |
| `GET /api/v1/problems` | 筛选 / `300ms` 防抖搜索 / 翻页 | `ProblemsView` |
| `GET /api/v1/problems/:id` | 下钻挂载 / 刷新 | `ProblemDetailView`、`TriageDiagnosticsCard` |
| `GET /api/v1/problems/:id/unprovable-report` | 不可证状态条件挂载 | `ProblemDetailView`（`UNPROVABLE.md` 卡片） |
| `POST /api/v1/problems/:id/reset` | 破坏性受保护操作 | `ProblemDetailView` → `ConfirmModal` |
| `POST /api/v1/problems/:id/rework/unlock` | 受保护解锁模态框（可选上限） | `ProblemDetailView`、`PrDetailDrawer`、`ReworkView` |
| `PUT /api/v1/problems/:id/rework/limit` | 保存单题返工上限 | `ProblemDetailView` |
| `GET /api/v1/tasks` | `15s` 静默轮询 + 状态筛选 / 翻页 | `TasksView` |
| `GET /api/v1/tasks/:id` | 详情页 `15s` 静默轮询 | `TaskDetailView`、`RoundPipelineInspector`、`ChecksMatrix`、`ReviewVerdictPane` |
| `POST /api/v1/submissions/:task_id/approve` | `READY_TO_SUBMIT` 受保护审批弹窗 | `TaskDetailView` → `ConfirmModal` |
| `POST /api/v1/tasks/:id/resume` | 死亡暂停/崩溃任务受保护恢复 | `TaskDetailView` → `ConfirmModal` |
| `POST /api/v1/tasks/:id/rebind-account` | 非活跃未完成任务账号选择模态框 | `TaskDetailView` → `RebindAccountModal` |
| `GET /api/v1/tasks/:id/artifacts` | `Artifacts` 标签页 / 来源切换 | `ArtifactExplorerPane` |
| `GET /api/v1/tasks/:id/artifacts/text` | 选中非 PDF 产物 | `ArtifactExplorerPane`（`CodeViewer` / `MarkdownMathView`） |
| `GET /api/v1/tasks/:id/artifacts/pdf` | `Save PDF As…` / `Open in System PDF Viewer` | `ArtifactExplorerPane`（PDF 产物操作面板） |
| `GET /api/v1/prs` | 筛选 / 翻页（`PullRequestsView`、`ReworkView`） | `PullRequestsView`、`ReworkView` |
| `GET /api/v1/prs/:id` | 抽屉打开 | `PrDetailDrawer`（4 个视图共享） |
| `GET /api/v1/ctx/runs` | `TaskDetailView` `Trace` 标签页 | `AgentTracePane` |
| `GET /api/v1/ctx/runs/:id/steps` | 运行选择 / 类型筛选 / 翻页 / 单次运行检视 | `AgentTracePane`、`AgentRunTraceDrawer` |
| `GET /api/v1/ctx/search` | 搜索表单提交 | `ContextView` |
| `GET /api/v1/accounts` | 筛选变更 / `RebindAccountModal` 打开 | `AccountsView`、`RebindAccountModal` |
| `GET /api/v1/accounts/:name` | 抽屉打开 | `AccountDetailDrawer`、`QuotaSnapshotsChart` |
| `POST /api/v1/accounts/:name/enable` | 操作按钮 | `AccountDetailDrawer` |
| `POST /api/v1/accounts/:name/disable` | 带可选原因的受保护模态框 | `AccountDetailDrawer` → `ConfirmModal` |
| `POST /api/v1/accounts/:name/refresh` | 操作按钮 | `AccountDetailDrawer` |
| `PUT /api/v1/accounts/:name/limits` | 限额编辑器提交 | `AccountLimitsModal` |
| `DELETE /api/v1/accounts/:name` | 两阶段 `409 pinned_tasks` 受保护模态框 | `AccountDetailDrawer` → `ConfirmModal` |
| `GET /api/v1/rework/settings` | 视图挂载 / 刷新 | `ReworkView` |
| `GET /api/v1/system/health` | 视图挂载 / 刷新 | `SystemView`（守护进程网格与 Redis 水位） |
| `GET /api/v1/sync-runs` | 视图挂载 / 翻页 | `SystemView`（同步运行记录表） |
| `GET /api/v1/config` | `ConfigView` 挂载 / `TaskDetail` 证明链接解析 | `ConfigView`、`TaskDetailView`、`PrDetailDrawer` |
| `GET /api/v1/config/schema` | `ConfigView` 挂载 | `ConfigView`（可折叠 Schema 规则） |
| `GET /api/v1/config/revisions` | `ConfigView` 挂载 / 保存后 | `ConfigView`（`RevisionDiffTable`） |
| `PUT /api/v1/config` | 可编辑保存 / 受保护安全保存 / 返工设置保存 | `ConfigView`、`ReworkView` |
