# OpenAI Codex CLI 一键安装脚本

> 跨平台（Windows / Linux / macOS）的 Codex CLI 安装与配置工具，当前版本 **v1.0.1**。

[![Python](https://img.shields.io/badge/python-3.7%2B-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)](https://github.com/kiki0-zz/codex-cli-setup)

## 这版更新了什么

- 默认 OpenAI 模型更新为 `gpt-5.6`，同时提供 `gpt-5.6-sol`、`gpt-5.6-terra`、`gpt-5.6-luna`。
- DeepSeek 改为官方 **Responses API 直连**，不安装 LiteLLM，不启动本地代理，不需要 4000 端口。
- 自动生成 DeepSeek 所需的 `~/.codex/models.json` 模型目录。
- DeepSeek API Key 写入环境变量，`config.toml` 不保存 Key；Linux/macOS 会写入 shell rc 文件，Windows 会写入用户级环境变量。
- 支持 `CODEX_HOME`，可使用 Codex 的自定义配置目录。
- 当前 `@openai/codex` npm 包要求 Node.js **>= 16**。

## 快速安装

Linux / macOS：

```bash
curl -fsSL https://raw.githubusercontent.com/kiki0-zz/codex-cli-setup/main/install.sh | bash
```

Windows PowerShell：

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm https://raw.githubusercontent.com/kiki0-zz/codex-cli-setup/main/install.ps1 | iex
```

上面的命令会下载并运行 `setup_codex.py`。入口脚本会优先使用 GitHub 官方源；GitHub 访问失败时才尝试 gh-proxy.com。这个镜像只用于下载安装脚本，不会参与 Codex 或 DeepSeek 的模型请求。

## 手动运行

```bash
git clone https://github.com/kiki0-zz/codex-cli-setup.git
cd codex-cli-setup
python3 setup_codex.py
```

Windows CMD / PowerShell：

```powershell
git clone https://github.com/kiki0-zz/codex-cli-setup.git
cd codex-cli-setup
python setup_codex.py
```

## 配置菜单

| 选项 | 配置方式 | 写入内容 |
| --- | --- | --- |
| 1 | ChatGPT 账号登录 | 不写 API Key，首次运行 Codex 时浏览器登录 |
| 2 | OpenAI 官方 API Key | `OPENAI_API_KEY` 环境变量 |
| 3 | DeepSeek 官方直连 | `DEEPSEEK_API_KEY`、`models.json`、`config.toml` |
| 4 | 自定义 provider | API Key 环境变量和 Responses API provider 配置 |
| 5 | 跳过配置 | 只安装 Codex，后续手动配置 |

## GPT-5.6 模型

OpenAI 菜单默认选择：

- `gpt-5.6`：官方别名，路由到 `gpt-5.6-sol`。
- `gpt-5.6-sol`：旗舰能力。
- `gpt-5.6-terra`：能力与成本平衡。
- `gpt-5.6-luna`：高并发、低成本。

官方说明见 [GPT-5.6 model guidance](https://developers.openai.com/api/docs/guides/latest-model)。

## DeepSeek 官方直连

DeepSeek 官方现在支持 Responses API，脚本会按官方 Codex 配置写入：

```toml
model = "deepseek-v4-flash"
model_provider = "deepseek"
preferred_auth_method = "apikey"
forced_login_method = "api"
model_reasoning_effort = "high"
model_catalog_json = "~/.codex/models.json"

[model_providers.deepseek]
name = "DeepSeek"
base_url = "https://api.deepseek.com/"
env_key = "DEEPSEEK_API_KEY"
wire_api = "responses"
```

脚本会生成两个模型目录条目：

- `deepseek-v4-flash`：快速、便宜，默认选项。
- `deepseek-v4-pro`：更强，适合复杂编程任务。

配置完成后：

```bash
source ~/.bashrc
codex
```

Windows 重新打开 PowerShell 或 CMD 后直接运行：

```powershell
codex
```

不需要再开第二个终端，也不需要运行任何 LiteLLM 启动器。官方说明见 [DeepSeek Codex integration](https://api-docs.deepseek.com/quick_start/agent_integrations/codex)。

### DeepSeek Key 与请求链路

选择菜单 `3` 后：

1. 脚本隐藏读取 `DEEPSEEK_API_KEY`。
2. Linux/macOS 写入 `~/.bashrc` 或 `~/.zshrc`；Windows 使用 `setx` 写入用户级环境变量。
3. `config.toml` 只记录 `env_key = "DEEPSEEK_API_KEY"`，不记录 Key 本身。
4. `models.json` 只保存 Codex 识别模型所需的本地元数据，不包含 Key。
5. 真正运行 `codex` 后，Codex CLI 才会通过 `https://api.deepseek.com/` 直接请求 DeepSeek Responses API。

安装脚本本身不会调用 DeepSeek 模型，也不会安装 LiteLLM 或启动本地代理。请注意：为了让 Codex 后续读取环境变量，Key 当前会以明文保存在本机 shell rc 文件或 Windows 用户环境变量中，请妥善保护本机账户。

## 自定义第三方 provider

Codex 当前支持自定义 `model_providers.<id>`。自定义服务必须提供 OpenAI Responses API，并使用：

```toml
[model_providers.custom]
name = "Custom"
base_url = "https://api.example.com/v1"
env_key = "OPENAI_API_KEY"
wire_api = "responses"
```

只提供 `/chat/completions` 而没有 `/responses` 的服务不能直接用于当前 Codex CLI。

## 配置文件

默认位置：

- Linux / macOS：`~/.codex/config.toml`、`~/.codex/models.json`
- Windows：`%USERPROFILE%/.codex/config.toml`、`%USERPROFILE%/.codex/models.json`
- 设置 `CODEX_HOME` 后，使用该目录下的配置文件。

脚本只更新自己维护的标记区块：

```text
# >>> codex-setup >>>
...
# <<< codex-setup <<<
```

已有 MCP、项目设置等其他配置会保留。

## 排查

检查 Codex 版本：

```bash
codex --version
```

检查配置、provider 和网络可达性：

```bash
codex doctor
```

如果刚执行完脚本，Linux / macOS 需要先 `source ~/.bashrc`（zsh 使用 `source ~/.zshrc`）；Windows 需要重新打开终端。

如果旧版本曾经配置过 LiteLLM，重新运行本工具并选择 DeepSeek 直连后，脚本管理区会改为 `model_provider = "deepseek"`。旧的 LiteLLM 文件即使还在，也不会被新配置使用。

## 许可证

MIT License
