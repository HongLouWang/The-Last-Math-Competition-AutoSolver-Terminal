# The-Last-Math-Competition-AutoSolver-Terminal

[English](./README.md)

面向 The Last Math Competition AutoSolver 的跨平台 Python **Rich + Textual** 终端（TUI）客户端，与 `The-Last-Math-Competition-AutoSolver-Dashboard-Server-Frontend` 保持 100% 功能对齐，并通过 PyInstaller 打包为 macOS、Windows 与 Ubuntu 独立单文件可执行程序。

## 核心特性

- **智能 `IP:Port`（`80`/`443` 与 `HTTP`/`HTTPS`）自动发现**：支持裸 IPv4/IPv6、域名、`IP:Port` 或显式 `http(s)://` URL。在发送任何凭据前先通过免认证 `GET /healthz` 探测协议，支持自签名或裸 IP HTTPS 服务器的 **TOFU SHA-256 证书指纹钉扎**与自定义 CA 证书包。
- **系统原生凭据安全存储**：
  - **macOS**：macOS 钥匙串（`keyring.backends.macOS.Keyring`）
  - **Windows**：Windows 凭据管理器（`keyring.backends.Windows.WinVaultKeyring`）
  - **Ubuntu / Linux**：GNOME Keyring / SecretService（`keyring.backends.SecretService.Keyring`），在无头 SSH 服务器上安全降级为内存临时会话，绝不向磁盘写入明文密钥。
- **与 Web Dashboard 完全功能对齐（全部 45 个端点）**：
  - 监控视图：`Overview`（核心 KPI、Unicode 生命周期漏斗、活跃任务、单账号/托管额度池）、`Problems` 与 `ProblemDetail`（Rich Markdown + Unicode 数学转写 / 原始 LaTeX 切换、`UNPROVABLE.md`）、`Tasks` 与 4 标签页 `TaskDetail`（Pipeline、Artifacts 支持下载 `report.pdf` 并调用系统阅读器打开、Agent Trace、Events）、`Pull Requests` + 共享 `PrDetailDrawer`、`Context` 全文检索与 Trace 深度跳转、`Activity` 实时事件流与审计日志。
  - 控制视图：`Accounts` 账号池 + `AccountDetailDrawer`（盲文点阵额度历史图、限额编辑器、两步确认的 `409 pinned_tasks` 删除）、`Rework` 返工策略中心、`System` 守护进程/水位线/同步记录/会话吊销，以及涵盖 60+ 字段的 `Config` 配置中心（`FallbackChainModal`、`StringListModal`、受保护项审计确认、版本差异对比）。
- **终端交互体验**：支持 `EN / 中文` 双语切换、`Dark / Light / System` 三态主题、三档终端宽度自适应布局（`>=120`、`90–119`、`<90` 列）、`Ctrl+P` 命令面板、`1–0` 数字快捷键、双通道剪贴板复制（原生剪贴板 + 适用于 SSH 的 OSC 52），以及系统浏览器/PDF 交接打开。

## CLI 用法

```bash
tlmc-terminal                                # 启动 TUI 并自动重连上次活跃服务器
tlmc-terminal --server 10.0.0.8              # 连接 IP（自动探测 HTTPS:443 / HTTP:80）
tlmc-terminal --server 10.0.0.8:8080         # 连接自定义端口（自动探测 HTTPS / HTTP）
tlmc-terminal --lang zh --theme dark         # 覆盖界面语言与配色主题
tlmc-terminal --logout                       # 清除当前活跃服务器保存的令牌/密钥
tlmc-terminal --logout --all                 # 清除所有已保存服务器配置的凭据
tlmc-terminal --version                      # 打印版本号
tlmc-terminal --info                         # 打印操作系统、Python 与当前 keyring 后端信息
```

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
