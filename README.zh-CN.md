# The-Last-Math-Competition-AutoSolver-Terminal

[English](./README.md) | [架构百科 Wiki](https://honglouwang.github.io/The-Last-Math-Competition-AutoSolver/zh/terminal/)（[仓库 Markdown 版](https://github.com/HongLouWang/The-Last-Math-Competition-AutoSolver/blob/main/docs/wiki/zh/terminal/index.md)） | [全栈统一架构 Wiki](https://honglouwang.github.io/The-Last-Math-Competition-AutoSolver/zh/fullstack/)

面向非官方项目 **[TLMC AutoSolver](https://github.com/HongLouWang/The-Last-Math-Competition-AutoSolver)**（[The Last Math Competition](https://github.com/RSI-Labs/The-Last-Math-Competition)）的跨平台 Python **Rich + Textual** 终端（TUI）客户端，与 `The-Last-Math-Competition-AutoSolver-Dashboard-Server-Frontend` 保持 100% 功能对齐，并通过 PyInstaller 打包为 macOS、Windows 与 Ubuntu 独立单文件可执行程序。

> **免责声明**：本项目与 RSI-Labs 无任何隶属、赞助或官方合作关系。请遵守比赛规则以及你所接入的各第三方 AI 服务商或平台的服务条款。

## 核心特性

- **智能 `IP:Port`（`80`/`443` 与 `HTTP`/`HTTPS`）自动发现**：支持裸 IPv4/IPv6、域名、`IP:Port` 或显式 `http(s)://` URL。在发送任何凭据前先通过免认证 `GET /healthz` 探测协议，支持自签名或裸 IP HTTPS 服务器的 **TOFU SHA-256 证书指纹钉扎**与自定义 CA 证书包。
- **系统原生凭据安全存储**：
  - **macOS**：macOS 钥匙串（`keyring.backends.macOS.Keyring`）
  - **Windows**：Windows 凭据管理器（`keyring.backends.Windows.WinVaultKeyring`）
  - **Ubuntu / Linux**：GNOME Keyring / SecretService（`keyring.backends.SecretService.Keyring`），在无头 SSH 服务器上安全降级为内存临时会话，绝不向磁盘写入明文密钥。
- **与 Web Dashboard 完全功能对齐（全部 78 个端点：69 个 Facade 路由 + 9 个认证/审计/PDF/健康检查路由）**：
  - 监控视图：`Overview`（核心 KPI、Unicode 生命周期漏斗、活跃任务、统一托管推理额度/美元花费池）、`Problems` 与 `ProblemDetail`（Rich Markdown + Unicode 数学转写 / 原始 LaTeX 切换、`UNPROVABLE.md`）、`Tasks` 与 4 标签页 `TaskDetail`（Pipeline、Artifacts 支持下载 `report.pdf` 并调用系统阅读器打开、Agent Trace 展示 6 维缓存 Token 与 `$cost_usd`、Events，以及 `Pin / Unpin` 调试钉死弹窗）、`Pull Requests` + 共享 `PrDetailDrawer`、`Context` 全文检索与 Trace 深度跳转、`Activity` 实时事件流与审计日志。
  - 控制视图：4 标签页 `AI & Routing` 工作台（`Providers & Models` 含 6 项美元单价编辑与 `/models` 自动探测、`Accounts` + `AccountDetailDrawer` 含盲文点阵额度历史图与限额/预算编辑器、`Profiles` 预设管理、`Role Routing` 角色路由与脱敏拓扑导入导出）、独立 `GitHub` 凭据池视图（`GitHubModal` + PAT 探测）、`Rework` 返工策略中心、`System` 守护进程/水位线/同步记录/会话吊销，以及瘦身版 `Config` 配置中心（纯静态系统/安全参数、`StringListModal`、受保护项审计确认、版本差异对比）。
- **终端交互体验**：支持 `EN / 中文` 双语切换、`Dark / Light / System` 三态主题、三档终端宽度自适应布局（`>=120`、`90–119`、`<90` 列）、`Ctrl+P` 命令面板、`1–0` 与 `g` 快捷键（`7` 为 `AI & Routing`，`g` 为 `GitHub`）、双通道剪贴板复制（原生剪贴板 + 适用于 SSH 的 OSC 52），以及系统浏览器/PDF 交接打开。

## CLI 用法

```bash
tlmc-terminal                                # 启动 TUI 并自动重连上次活跃服务器
tlmc-terminal --server 10.0.0.8              # 连接 IP（自动探测 HTTPS:443 / HTTP:80）
tlmc-terminal --server 10.0.0.8:8080         # 连接自定义端口（自动探测 HTTPS / HTTP）
tlmc-terminal --profile prod                 # 按 ID 或标签激活已保存的服务器配置
tlmc-terminal --ca-bundle /path/to/ca.pem    # 指定用于 TLS 校验的自定义 PEM CA 证书包
tlmc-terminal --lang zh --theme dark         # 覆盖界面语言与配色主题
tlmc-terminal --logout                       # 清除当前活跃服务器保存的令牌/密钥
tlmc-terminal --logout --all                 # 清除所有已保存服务器配置的凭据
tlmc-terminal --version                      # 打印版本号
tlmc-terminal --info                         # 打印操作系统、Python 与当前 keyring 后端信息
```

支持的环境变量：`TLMC_SERVER`、`TLMC_CA_BUNDLE`、`TLMC_ACCESS_KEY`、`TLMC_TOKEN`。

## 本地开发与测试

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -v
```

## GitHub Actions 工作流

1. **`.github/workflows/ci.yml`（`CI`）** — 在 `pull_request` 和推送至 `main` 时运行：在 Ubuntu 上执行 Gitleaks 密钥扫描、Python 字节码编译检查与无头 `pytest -v`。
2. **`.github/workflows/build.yml`（`Build Executables`）** — 在推送至 `main`、`v*` 标签或 `workflow_dispatch` 时运行：执行 `pytest -v`，在 `macos-latest`、`windows-latest` 与 `ubuntu-latest` 上构建独立单文件可执行程序，进行 `--version` / `--info` / `--help` 冒烟测试并上传构建产物。
3. **`.github/workflows/package-bundle.yml`（`Package Release Bundle`）** — 将三大平台二进制文件连同 `SHA256SUMS.txt` 与 `manifest.json` 汇总打包为 `tlmc-terminal-bundle`。

## 开源协议

本项目基于 [GNU General Public License v3.0 (GPL-3.0)](./LICENSE) 协议开源。
