# OpenAI Codex CLI 一键安装脚本

> 跨平台 (Windows / Linux / macOS) 的 Python 脚本,一键完成 OpenAI Codex CLI 安装 + 认证配置。

[![Python](https://img.shields.io/badge/python-3.7%2B-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)]()

---

## ✨ 特性

- 🔍 **自动检查依赖**:Node.js (≥22)、npm 缺啥提示啥
- 📦 **自动安装** `@openai/codex`(已装则可选升级)
- 🇨🇳 **国内网络优化**:自动探测 npmjs 速度,慢则询问切阿里云镜像,装完自动还原
- 🎯 **多种认证方式可选**:
  - ChatGPT 账号登录(免 API Key,推荐新手)
  - OpenAI 官方 API Key
  - 自定义 OpenAI 兼容代理(支持 Responses API 的端点)
  - 跳过配置(只装不配)
- 🔐 **隐藏输入 API Key**:防止屏幕/录屏泄漏
- 💾 **永久写入环境变量**
  - Windows → `setx`(用户级注册表)
  - Linux/macOS → `~/.bashrc` 或 `~/.zshrc`(带标记块,可重复执行覆盖)
- 📝 **自动生成 `~/.codex/config.toml`**(自定义代理模式)
- 🩺 **自动验证** `codex --version`
- 🖥️ **可选装桌面端 GUI**(Win/Mac 通用,装完 CLI 后询问,默认跳过)

---

## 🚀 真·一行命令安装(推荐)

> 不用 clone、不用下载、不用 cd、**Python/Node.js 都自动装** —— 整段复制粘贴就完事 ✨

### Linux / macOS
```bash
curl -fsSL https://raw.githubusercontent.com/kiki0-zz/codex-cli-setup/main/install.sh | bash
```

### Windows PowerShell(复制整行,粘贴回车即可)
```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm https://raw.githubusercontent.com/kiki0-zz/codex-cli-setup/main/install.ps1 | iex
```

> ⚠️ **务必复制整行**,前两段是绕开 Windows PowerShell 的两个静默坑(ExecutionPolicy 限制 + TLS1.2 默认禁用)。详见底部「常见问题」。

### 🇨🇳 国内加速版(无需梯子)

```bash
# Linux / macOS
curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/kiki0-zz/codex-cli-setup/main/install.sh | bash
```

```powershell
# Windows PowerShell (复制整行)
Set-ExecutionPolicy -Scope Process Bypass -Force; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm https://gh-proxy.com/https://raw.githubusercontent.com/kiki0-zz/codex-cli-setup/main/install.ps1 | iex
```

> 入口脚本会**先尝试 GitHub 官方源,失败时自动切到 gh-proxy.com 镜像**,所以国内用户用上面任意一条都行。

### 📦 Windows 自动安装的依赖

入口脚本会用 `winget`(Win10 1809+ / Win11 自带)**自动**装这些,你不用动手:

| 依赖 | winget Id |
|------|-----------|
| Python 3.12 | `Python.Python.3.12` |
| Node.js LTS(自带 npm,Codex 要求 ≥22) | `OpenJS.NodeJS.LTS` |

> 老版本 Win10(没 winget)会提示官网下载链接,装完重跑命令即可。

---

## 🐢 备用方式:手动下载后运行

```bash
# Linux / macOS
git clone https://github.com/kiki0-zz/codex-cli-setup.git
cd codex-cli-setup
python3 setup_codex.py
```

```cmd
:: Windows (CMD)
git clone https://github.com/kiki0-zz/codex-cli-setup.git
cd codex-cli-setup
python setup_codex.py
```

---

## 🎯 四种认证方式怎么选?

启动脚本后会让你在菜单里挑一种:

| # | 方式 | 适合谁 | 写入什么 |
|---|------|--------|---------|
| 1 | **ChatGPT 账号登录** | 已有 ChatGPT Plus/Pro/Team/Edu/Enterprise 订阅 | 啥也不写,首次跑 `codex` 时浏览器登录 |
| 2 | **OpenAI 官方 API Key** | 海外用户、有 OpenAI API 充值 | 环境变量 `OPENAI_API_KEY` |
| 3 | **DeepSeek (via LiteLLM)** | 国内用户,只想花 DeepSeek 的钱 | 自动装 LiteLLM 本地代理 + 一堆配置(详见下方) |
| 4 | **自定义 OpenAI 兼容代理** | 通过其他 Responses API 代理服务用 Codex | `~/.codex/config.toml` + `OPENAI_API_KEY` 环境变量 |
| 5 | **跳过配置** | 想自己手动配 | 啥也不写 |

---

## 🇨🇳 DeepSeek 方案怎么跑(方式 3 详解)

**问题**:Codex CLI 0.131+ 只发 OpenAI Responses API (`/v1/responses`),DeepSeek 只接 Chat Completions (`/v1/chat/completions`)。两个协议不一样,直连会 404。

**解法**:在你电脑本地起一个 LiteLLM 代理做翻译。

```
                   ┌─────────────────────────────┐
Codex CLI ──POST──▶│  LiteLLM 代理 (本地 :4000)   │──POST──▶ DeepSeek API
   /v1/responses   │  Responses API ↔ Chat API   │  /v1/chat/completions
                   └─────────────────────────────┘
```

### 脚本帮你做的

选方式 3 后,脚本会:

1. 用 `pip install --user litellm[proxy]` 装好翻译代理(~200MB,第一次比较慢)
2. 让你粘 DeepSeek API Key、选模型、定端口(默认 4000)
3. 写 `~/.codex/litellm_config.yaml`(LiteLLM 用)
4. 写 `~/.codex/config.toml`(让 Codex 指向 `http://127.0.0.1:4000/v1`)
5. 写环境变量 `DEEPSEEK_API_KEY`(setx 或 .bashrc/.zshrc)
6. 生成启动器脚本 `~/.codex/start-litellm-deepseek.sh`(Windows 是 `.cmd`)

### 怎么用(每次开 codex 都要这两步)

> 👉 这就是 DeepSeek 方案唯一的「成本」:每次都要先开个终端跑代理。

**第一个终端 — 跑 LiteLLM 代理(保持开着别关)**:
```bash
# Linux / macOS
bash ~/.codex/start-litellm-deepseek.sh
```
```cmd
:: Windows
%USERPROFILE%\.codex\start-litellm-deepseek.cmd
```
看到 `Uvicorn running on http://0.0.0.0:4000` 就 OK 了。

**第二个终端 — 正常跑 codex**:
```bash
codex
```
Codex 会自动把请求发给本地 4000 端口,LiteLLM 翻译后转给 DeepSeek。

### 想换主模型?
直接编辑 `~/.codex/config.toml` 把 `model = "..."` 改成下面这些之一即可,不用重跑脚本:
- `deepseek-v4-pro`(旗舰)
- `deepseek-v4-flash`(轻量便宜)
- `deepseek-chat`(老 V3 兼容)
- `deepseek-reasoner`(推理强化)

---

## ⚠️ 关于「自定义 OpenAI 兼容代理」(方式 4)

Codex CLI **0.131+ 版本已经移除了 `wire_api = "chat"`**,只支持 OpenAI 的 **Responses API** 协议(`/v1/responses` 端点)。

| 想用什么 | 走哪条路 |
|---------|---------|
| OpenAI 官方 API | 方式 2 |
| **DeepSeek** | **方式 3**(走 LiteLLM 翻译) |
| 智谱 / 月之暗面 / 通义千问 | 没有现成的菜单选项;参考方式 3 的思路自己改 LiteLLM 配置文件加 model_list 条目 |
| 支持 Responses API 的代理(api-openai-hk 等) | 方式 4,直接填 base_url |

> 想用 **Claude Code + DeepSeek**(走 Anthropic 兼容端点,不用 LiteLLM 那么麻烦)? 用姊妹项目 [claude-code-deepseek-setup](https://github.com/kiki0-zz/claude-code-deepseek-setup)。

---

## 📋 脚本会写入的内容

### 方式 1:ChatGPT 账号登录
什么都不写,只是装好 `codex`。

### 方式 2:OpenAI 官方 API Key
只写一个环境变量:

| 变量名 | 作用 |
|--------|------|
| `OPENAI_API_KEY` | 你的 OpenAI API Key |

### 方式 3:DeepSeek (via LiteLLM)

| 写入的位置 | 作用 |
|-----------|------|
| 环境变量 `DEEPSEEK_API_KEY` | LiteLLM 用它请求 DeepSeek;Codex 也用它做内部 token |
| `~/.codex/litellm_config.yaml` | LiteLLM 的 model 列表 + 上游配置 |
| `~/.codex/config.toml` | 让 Codex 指向 `http://127.0.0.1:4000/v1`,`wire_api = "responses"` |
| `~/.codex/start-litellm-deepseek.{sh,cmd}` | LiteLLM 启动器,优先 `litellm` 命令,兜底 `python -m litellm` |
| pip 全局(`pip install --user litellm[proxy]`) | LiteLLM 本身 |

### 方式 4:自定义 OpenAI 兼容代理

写入两处:

**1. 环境变量**:

| 变量名 | 作用 |
|--------|------|
| `OPENAI_API_KEY` | 你的代理服务 API Key |

**2. `~/.codex/config.toml`**(脚本带标记块,可重复执行覆盖):

```toml
# >>> codex-setup >>>
model = "gpt-5.5"
model_provider = "custom"

[model_providers.custom]
name = "Custom"
base_url = "https://api-openai.example.com/v1"
env_key = "OPENAI_API_KEY"
wire_api = "responses"
# <<< codex-setup <<<
```

---

## 🖥️ 桌面端 GUI 可选安装

CLI 装完后,脚本会问一句:

```
是否安装桌面端? [y/N]:
```

- 选 `y` → 调用 `codex app`,浏览器会自动下载安装包(Win 是 `.msi`,Mac 是 `.dmg`),下载完去 Downloads 文件夹双击运行即可
- 选 `N`(默认)→ 跳过,以后想装直接命令行敲 `codex app` 即可

> 桌面端跟 CLI **共享 `~/.codex/config.toml`**,所以模型、代理、AGENTS.md 这些不用再配一遍;首次启动可能会让你确认下身份,按 GUI 提示走一次就好。

---

## 🛠️ 前置要求

- **Python 3.8+**(脚本本身仅依赖标准库;方式 3 还会用 pip 装 litellm,litellm 要求 Python ≥ 3.8)
- **Node.js ≥ 22**:[官网下载](https://nodejs.org/) 或用 [nvm](https://github.com/nvm-sh/nvm)
- **认证凭据**(四选一):
  - ChatGPT 付费订阅账号
  - OpenAI API Key([platform.openai.com/api-keys](https://platform.openai.com/api-keys))
  - DeepSeek API Key([platform.deepseek.com](https://platform.deepseek.com/))
  - 第三方 Responses API 兼容代理服务的 Key + base_url

---

## ❓ 常见问题

### Q0: Windows 下 `irm ... | iex` 没反应,光标直接回到提示符?
A: 这是 Windows 上**最常见**的坑,根本原因有两个:
1. PowerShell 默认 `ExecutionPolicy=Restricted`,会**静默拒绝**远程脚本
2. PowerShell 5.1(Win10/11 自带版)默认禁用 TLS1.2,`Invoke-RestMethod` 拿不到 HTTPS 内容

✅ **解决办法:用本 README 顶部的整行命令**,前两段就是用来解决这两个问题的。`-Scope Process` 表示**只对当前 PowerShell 窗口生效**,关掉就恢复,不会改你系统设置 ✅

### Q1: setx 设置完了 echo 还是空的?
A: `setx` 写入的是**永久变量**,但**当前终端窗口看不到**。必须**关掉重开**新终端才会生效。

### Q2: Linux/macOS 跑完没效果?
A: 需要先 `source ~/.bashrc`(或 `~/.zshrc`),或重开终端。

### Q3: npm install 失败 (Linux/macOS)?
A: 常见两种原因:
- **权限问题**(EACCES):脚本会自动诊断并提示用 nvm 或修改 prefix
- **网络问题**:脚本会自动探测 npmjs 速度,慢的话询问切阿里云镜像

### Q4: Codex 启动后报错 "wire_api ... only `responses` is supported"?
A: 你在 `~/.codex/config.toml` 里写了 `wire_api = "chat"`。新版本只支持 `responses`。把 `wire_api` 改成 `"responses"`(或干脆删除这行,默认就是 `responses`)。

### Q5: Codex 报错 "Connection refused" / "Failed to connect to 127.0.0.1:4000"(DeepSeek 方式)?
A: LiteLLM 代理没启动。先开一个终端跑 `bash ~/.codex/start-litellm-deepseek.sh`(Win 用 `.cmd`),保持那个终端开着,再开 codex。

### Q6: LiteLLM 启动后报错 "DEEPSEEK_API_KEY not set" 或 "Invalid API Key"?
A:
- 检查环境变量是不是真写进去了:Linux/macOS 跑 `echo $DEEPSEEK_API_KEY`,Windows 跑 `echo %DEEPSEEK_API_KEY%`
- 如果是空的:Windows 要重开终端(setx 不影响当前窗口);Linux/macOS 要 `source ~/.bashrc`
- 如果是 Invalid:去 [platform.deepseek.com](https://platform.deepseek.com/) 重新生成一个 key,重跑本脚本方式 3

### Q7: pip install litellm 太慢?
A: 加国内镜像:
```bash
pip install --user -i https://pypi.tuna.tsinghua.edu.cn/simple 'litellm[proxy]'
```
然后重跑本脚本方式 3,脚本会检测到 litellm 已存在直接跳过 pip 安装步骤。

### Q8: 想切换认证方式?
A: 重跑本脚本即可,菜单选新的方式。脚本写入 `~/.codex/config.toml` 时带 `# >>> codex-setup >>>` 标记块,会**覆盖**而不是追加。如果你想完全清掉配置:
- Windows:`setx OPENAI_API_KEY ""` 和 `setx DEEPSEEK_API_KEY ""` 然后重开终端
- Linux/macOS:删掉 `~/.bashrc` 中带 `openai-codex` 标记的整段
- 删掉 `~/.codex/config.toml` 里 `# >>> codex-setup >>>` 到 `# <<< codex-setup <<<` 之间的内容
- 不再用 LiteLLM 的话:`pip uninstall litellm`,删掉 `~/.codex/litellm_config.yaml` 和 `~/.codex/start-litellm-deepseek.*`

### Q9: 我已经登录了 ChatGPT,怎么换成 API Key 模式?
A: 重跑本脚本选方式 2 即可,或者手动:
```bash
codex logout    # 退出 ChatGPT 登录
export OPENAI_API_KEY=sk-...
```

---

## 🔒 安全说明

- ✅ 脚本**不会**把 API Key 上传到任何地方,只本地写入环境变量
- ✅ Key 输入采用 `getpass` 隐藏显示
- ⚠️ 请勿把你本地配置过的 `~/.bashrc` 或 `~/.codex/config.toml` 提交到 GitHub

---

## 📄 License

[MIT](./LICENSE)
