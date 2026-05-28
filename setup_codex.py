#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OpenAI Codex CLI 一键安装与配置脚本
================================================
跨平台支持: Windows / Linux / macOS

功能:
  1. 检查前置依赖 (Node.js >= 22, npm)
  2. Windows 下用 winget 自动补齐缺失依赖
  3. 国内网络优化: 探测 npmjs 慢则询问是否切阿里云镜像 (用完自动还原)
  4. 全局安装 @openai/codex (如已安装则可选升级)
  5. 交互式选择登录方式:
       a) ChatGPT 账号登录 (免 API Key, 推荐新手)
       b) OpenAI 官方 API Key (写入 OPENAI_API_KEY 环境变量)
       c) 自定义 OpenAI 兼容代理 (写入 ~/.codex/config.toml)
       d) 跳过配置 (装完不动)
  6. 验证 codex --version

用法:
    python setup_codex.py
"""

import os
import sys
import time
import shutil
import platform
import subprocess
import urllib.request
from getpass import getpass
from pathlib import Path


# ---------------------------------------------------------------------------
# 终端彩色输出 (Windows 10+ / Linux / macOS 均支持 ANSI)
# ---------------------------------------------------------------------------
class C:
    R = "\033[31m"      # red
    G = "\033[32m"      # green
    Y = "\033[33m"      # yellow
    B = "\033[36m"      # cyan
    BOLD = "\033[1m"
    END = "\033[0m"

def info(msg):  print(f"{C.B}[INFO]{C.END}  {msg}")
def ok(msg):    print(f"{C.G}[ OK ]{C.END}  {msg}")
def warn(msg):  print(f"{C.Y}[WARN]{C.END}  {msg}")
def err(msg):   print(f"{C.R}[FAIL]{C.END}  {msg}")
def title(msg):
    bar = "=" * 60
    print(f"\n{C.BOLD}{bar}\n  {msg}\n{bar}{C.END}")


# ---------------------------------------------------------------------------
# 平台识别
# ---------------------------------------------------------------------------
SYSTEM = platform.system()        # 'Windows' | 'Linux' | 'Darwin'
IS_WIN = SYSTEM == "Windows"
IS_MAC = SYSTEM == "Darwin"
IS_LINUX = SYSTEM == "Linux"


# ---------------------------------------------------------------------------
# 通用命令执行封装
# ---------------------------------------------------------------------------
def run(cmd, check=False, capture=False, shell=None):
    """执行命令; 返回 (returncode, stdout)。"""
    if shell is None:
        shell = IS_WIN  # Windows 下用 shell=True 才能找到 .cmd 包装器
    try:
        result = subprocess.run(
            cmd,
            shell=shell,
            check=check,
            text=True,
            capture_output=capture,
        )
        return result.returncode, (result.stdout or "")
    except FileNotFoundError:
        return 127, ""
    except subprocess.CalledProcessError as e:
        return e.returncode, (e.stdout or "")


def have(cmd):
    """检查可执行命令是否在 PATH 中。"""
    return shutil.which(cmd) is not None


def refresh_path_from_registry():
    """
    Windows 专用: 从注册表重新读取 PATH 并合并到当前进程,
    用于刚通过 winget 装完工具后立即识别新命令 (否则需要重开终端)。
    """
    if not IS_WIN:
        return
    try:
        import winreg  # 标准库, 仅 Windows 可用
        paths = []
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") as k:
                paths.append(winreg.QueryValueEx(k, "Path")[0])
        except OSError:
            pass
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as k:
                paths.append(winreg.QueryValueEx(k, "Path")[0])
        except OSError:
            pass
        if paths:
            os.environ["PATH"] = ";".join(p for p in paths if p) + ";" + os.environ.get("PATH", "")
    except Exception:
        pass


# Windows winget 自动安装的依赖映射
WINGET_PACKAGES = {
    "node": ("OpenJS.NodeJS.LTS", "Node.js LTS"),
}


def winget_install(cmd_name):
    """用 winget 静默安装某个依赖, 装完后刷新 PATH 并重新探测。"""
    if not IS_WIN or not have("winget"):
        return False
    pkg = WINGET_PACKAGES.get(cmd_name)
    if not pkg:
        return False
    winget_id, display = pkg

    info(f"正在用 winget 自动安装 {display} ({winget_id}) ...")
    info("  (首次使用 winget 可能弹窗要求同意条款, 选 Y 即可)")
    code, _ = run(
        f'winget install --id {winget_id} --exact --silent '
        f'--accept-package-agreements --accept-source-agreements --scope user',
        shell=True,
    )
    refresh_path_from_registry()
    if have(cmd_name):
        ok(f"{display} 安装成功")
        return True
    warn(f"{display} 安装命令已执行 (winget exit={code}), 但当前会话仍找不到命令")
    warn("请关闭并重新打开终端后再跑一次本脚本")
    return False


# ---------------------------------------------------------------------------
# 国内网络优化: npm 镜像探测与切换
# ---------------------------------------------------------------------------
NPM_OFFICIAL_REGISTRY = "https://registry.npmjs.org/"
NPM_CN_MIRROR         = "https://registry.npmmirror.com/"

def is_npmjs_slow(timeout=4.0):
    url = "https://registry.npmjs.org/-/ping"
    info(f"正在探测 {url} (timeout={timeout}s) ...")
    start = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "codex-setup"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(64)
        cost = time.time() - start
        if cost > 3.0:
            warn(f"npmjs.org 响应较慢 ({cost:.1f}s), 建议使用国内镜像")
            return True
        ok(f"npmjs.org 响应正常 ({cost:.1f}s)")
        return False
    except Exception as e:
        cost = time.time() - start
        warn(f"无法访问 npmjs.org ({cost:.1f}s): {type(e).__name__}")
        return True


def get_npm_registry():
    code, out = run(["npm", "config", "get", "registry"], capture=True)
    return out.strip() if code == 0 else ""


def set_npm_registry(url):
    code, _ = run(["npm", "config", "set", "registry", url], capture=True)
    return code == 0


def maybe_switch_to_cn_mirror():
    title("Step 1.5 / 5  网络环境探测 (npm 镜像)")
    original = get_npm_registry()
    info(f"当前 npm registry: {original}")

    if "npmmirror" in original or "taobao" in original or "cnpmjs" in original:
        ok("已使用国内镜像, 跳过探测")
        return False, original

    if not is_npmjs_slow():
        return False, original

    print()
    print(f"{C.Y}检测到访问 npmjs.org 较慢, 推荐切换到阿里云镜像 (registry.npmmirror.com){C.END}")
    print(f"{C.Y}该镜像与官方源完全同步, 安装完成后脚本会自动还原.{C.END}")
    ans = input("是否切换? [Y/n]: ").strip().lower()
    if ans == "n":
        warn("用户拒绝切换, 继续使用原 registry (可能会很慢或失败)")
        return False, original

    if set_npm_registry(NPM_CN_MIRROR):
        ok(f"已临时切换到 {NPM_CN_MIRROR}")
        return True, original
    err("切换失败, 继续使用原 registry")
    return False, original


def restore_npm_registry(original):
    if set_npm_registry(original or NPM_OFFICIAL_REGISTRY):
        ok(f"已还原 npm registry: {original or NPM_OFFICIAL_REGISTRY}")
    else:
        warn(f"还原 npm registry 失败, 请手动执行: npm config set registry {original or NPM_OFFICIAL_REGISTRY}")


# ---------------------------------------------------------------------------
# Step 1: 依赖检查
# ---------------------------------------------------------------------------
NODE_MIN_MAJOR = 22  # Codex CLI 当前要求 Node 22+


def check_dependencies():
    title("Step 1 / 5  检查前置依赖")

    win_auto = IS_WIN and have("winget")
    if win_auto:
        info("检测到 winget, 缺失依赖将自动安装 (无需手动下载)")

    missing = []

    # Node.js
    if not have("node") and win_auto:
        winget_install("node")
    if have("node"):
        _, out = run(["node", "-v"], capture=True)
        ver = out.strip().lstrip("v")
        try:
            major = int(ver.split(".")[0])
        except ValueError:
            major = 0
        if major >= NODE_MIN_MAJOR:
            ok(f"Node.js 已安装: v{ver}")
        else:
            err(f"Node.js 版本过低 (v{ver}), Codex 要求 >= {NODE_MIN_MAJOR}")
            missing.append(f"node>={NODE_MIN_MAJOR}")
    else:
        err("未检测到 Node.js")
        missing.append("node")

    # npm (随 Node.js 一起来)
    if have("npm"):
        _, out = run(["npm", "-v"], capture=True)
        ok(f"npm 已安装: v{out.strip()}")
    else:
        err("未检测到 npm")
        missing.append("npm")

    if missing:
        print()
        err("以下依赖缺失或不满足: " + ", ".join(missing))
        print()
        if IS_WIN:
            if have("winget"):
                print("  自动安装失败, 请手动执行:")
                print("    winget install --id OpenJS.NodeJS.LTS -e")
                print("  装完后【关闭并重新打开】终端, 再跑本脚本。")
            else:
                print(f"  • Node.js (>= {NODE_MIN_MAJOR}): https://nodejs.org/  (选 LTS 版本即可)")
        elif IS_MAC:
            print("  • 推荐用 Homebrew: brew install node")
            print("  • 或用 nvm:        https://github.com/nvm-sh/nvm")
        else:
            print(f"  • 推荐用 nvm 装 >= {NODE_MIN_MAJOR}:")
            print("    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash")
            print("    source ~/.bashrc && nvm install --lts && nvm use --lts")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Step 2: 安装 Codex
# ---------------------------------------------------------------------------
def diagnose_npm_failure(stderr_text):
    lower = (stderr_text or "").lower()

    perm_keywords = ["eacces", "eperm", "permission denied", "operation not permitted"]
    if any(k in lower for k in perm_keywords):
        print()
        err("🔍 诊断: npm 全局目录权限不足 (EACCES/EPERM)")
        print()
        print(f"{C.Y}原因{C.END}: 默认 npm 全局目录需要 root 权限, 普通用户无法写入。")
        print()
        print(f"{C.G}{C.BOLD}推荐解决方案 (二选一, 不要用 sudo!){C.END}")
        print()
        print(f"  {C.BOLD}方案 A: 把 npm 全局目录改到家目录{C.END}")
        print( "    mkdir -p ~/.npm-global")
        print( "    npm config set prefix ~/.npm-global")
        print( "    echo 'export PATH=~/.npm-global/bin:$PATH' >> ~/.bashrc")
        print( "    source ~/.bashrc")
        print()
        print(f"  {C.BOLD}方案 B: 用 nvm 管理 Node{C.END}")
        print( "    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash")
        print( "    source ~/.bashrc && nvm install --lts && nvm use --lts")
        print()
        print(f"{C.R}❌ 不要用 sudo 跑本脚本{C.END} —— 会把环境变量写到 root 的 ~/.bashrc, 你普通用户用不到。")
        return "permission"

    net_keywords = ["etimedout", "econnrefused", "network", "fetch failed",
                    "tunneling socket", "getaddrinfo", "enotfound"]
    if any(k in lower for k in net_keywords):
        print()
        err("🔍 诊断: 网络访问 npm 仓库失败")
        print()
        print(f"{C.G}{C.BOLD}解决方案:{C.END}")
        print( "  1. 切换国内镜像后重试:")
        print( "       npm config set registry https://registry.npmmirror.com")
        print()
        print( "  2. 或检查代理 (有梯子的话):")
        print( "       npm config set proxy http://127.0.0.1:7890")
        print( "       npm config set https-proxy http://127.0.0.1:7890")
        return "network"

    print()
    err("🔍 诊断: 未识别的 npm 错误, 请把上面的完整报错信息提交 Issue")
    return "unknown"


def install_codex():
    title("Step 2 / 5  安装 OpenAI Codex CLI")

    if have("codex"):
        _, out = run(["codex", "--version"], capture=True)
        ok(f"Codex CLI 已安装: {out.strip()}")
        ans = input(f"{C.Y}是否重新安装/升级到最新版? [y/N]: {C.END}").strip().lower()
        if ans != "y":
            return

    info("正在执行: npm install -g @openai/codex")
    try:
        result = subprocess.run(
            "npm install -g @openai/codex",
            shell=True, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        output = result.stdout or ""
        print(output)
        code = result.returncode
    except Exception as e:
        err(f"执行 npm 命令时异常: {e}")
        sys.exit(1)

    if code != 0:
        err(f"npm 全局安装失败 (exit code {code})")
        diagnose_npm_failure(output)
        sys.exit(1)

    if have("codex"):
        _, out = run(["codex", "--version"], capture=True)
        ok(f"Codex CLI 安装完成: {out.strip()}")
    else:
        warn("已执行安装, 但当前 PATH 暂未识别到 codex 命令。")
        warn("请运行 'npm config get prefix' 查看 npm 全局目录,")
        warn("把其中的 bin 子目录加到 PATH 后重开终端即可。")


# ---------------------------------------------------------------------------
# Step 3: 配置登录方式
# ---------------------------------------------------------------------------
# Codex 默认走 OpenAI 的 /v1/responses 端点。
# 重要: Codex 0.131+ 已移除 wire_api = "chat", 自定义 base_url 必须支持
#       OpenAI 的 Responses API 协议, 仅支持 /v1/chat/completions 的端点
#       (DeepSeek / 智谱 / 月之暗面等大多数国产 API) 不能直连。

OPENAI_DEFAULT_MODELS = [
    ("gpt-5.5",        "GPT-5.5       最新旗舰, 编程能力最强 (默认)"),
    ("gpt-5",          "GPT-5         上一代旗舰"),
    ("gpt-5-codex",    "GPT-5 Codex   专门为编程优化"),
    ("gpt-5-mini",     "GPT-5 mini    轻量, 便宜"),
    ("o4-mini",        "o4-mini       上一代轻量推理"),
]


def choose_from_list(prompt, options, default_idx=1):
    """通用菜单选择; options 为 [(value, desc), ...]; 返回选中的 value。"""
    print(f"\n{C.BOLD}{prompt}{C.END}")
    for i, (name, desc) in enumerate(options, 1):
        print(f"  {i}. {C.G}{name:18}{C.END}  {desc}")
    print(f"  {len(options) + 1}. 自定义输入")

    while True:
        raw = input(f"输入序号 [默认 {default_idx}]: ").strip()
        if raw == "":
            return options[default_idx - 1][0]
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(options):
                return options[idx - 1][0]
            if idx == len(options) + 1:
                custom = input("请输入自定义值: ").strip()
                if custom:
                    return custom
        warn("输入无效, 请重试。")


def configure_chatgpt_login():
    """方式 A: ChatGPT 账号登录 — 不写任何配置, 让用户首次跑 codex 时登录。"""
    print()
    ok("已选择 ChatGPT 账号登录方式")
    print()
    print(f"{C.BOLD}下一步:{C.END}")
    print("  1. 关闭当前终端, 重新打开 (让 PATH 生效)")
    print("  2. 直接运行: codex")
    print("  3. 在欢迎界面里选 \"Sign in with ChatGPT\", 浏览器会弹出登录页")
    print("  4. 用你的 ChatGPT Plus / Pro / Team / Enterprise 账号登录即可")
    print()
    info("无需 API Key, 也无需付费 (前提是你已有 ChatGPT 付费订阅)")
    return {"method": "chatgpt"}


def configure_openai_official():
    """方式 B: OpenAI 官方 API Key — 写入 OPENAI_API_KEY 环境变量。"""
    print()
    print("请粘贴你的 OpenAI API Key (输入时不会显示, 粘贴后直接回车):")
    print(f"{C.B}获取地址: https://platform.openai.com/api-keys{C.END}")
    while True:
        key = getpass("API Key: ").strip()
        if not key:
            warn("Key 不能为空。")
            continue
        if not key.startswith("sk-"):
            warn("OpenAI Key 通常以 'sk-' 开头, 请确认是否正确。")
            again = input("仍要使用此 Key? [y/N]: ").strip().lower()
            if again != "y":
                continue
        break

    return {
        "method": "openai_official",
        "env": {"OPENAI_API_KEY": key},
        "config_toml": None,  # 不需要写 config, 用默认 openai provider
    }


# ---------------------------------------------------------------------------
# 方式 C: DeepSeek (via LiteLLM 本地代理)
# ---------------------------------------------------------------------------
# 原理: Codex 只会发 OpenAI Responses API (/v1/responses) 协议, DeepSeek 官方
# 只有 Chat Completions (/v1/chat/completions)。所以本地起一个 LiteLLM 代理,
# 让它在 127.0.0.1:4000 上接收 Responses API 请求, 翻译成 Chat Completions
# 转发给 DeepSeek, 再把结果转回来。
#
# 用户最终要跑两个东西:
#   1. LiteLLM 代理 (本脚本会写一个 launcher, 用户开个终端跑)
#   2. codex (在另一个终端正常跑)
# ---------------------------------------------------------------------------

# DeepSeek V4 系列, 配合 LiteLLM 用 deepseek/<model> 前缀
DEEPSEEK_MODELS = [
    ("deepseek-v4-pro",   "DeepSeek-V4 Pro    旗舰, 复杂编程任务 (推荐)"),
    ("deepseek-v4-flash", "DeepSeek-V4 Flash  轻量, 便宜"),
    ("deepseek-chat",     "DeepSeek-Chat      老的 V3 chat 端点 (兼容性兜底)"),
    ("deepseek-reasoner", "DeepSeek-Reasoner  推理强化版"),
]

LITELLM_DEFAULT_PORT = 4000
LITELLM_CONFIG_FILENAME = "litellm_config.yaml"


def get_pip_cmd():
    """找到能用的 pip 命令, 优先 pip3, 兜底 'python -m pip'。"""
    for c in ("pip3", "pip"):
        if have(c):
            return [c]
    # 用 python -m pip 作为兜底, 'python' 命令在 check_dependencies 里已经打过了
    for py in ("python3", "python", "py"):
        if have(py):
            code, _ = run([py, "-m", "pip", "--version"], capture=True)
            if code == 0:
                return [py, "-m", "pip"]
    return None


def pip_install_litellm():
    """用 pip install --user 装 litellm[proxy]。返回 True/False。"""
    pip_cmd = get_pip_cmd()
    if not pip_cmd:
        err("找不到 pip / pip3, 也无法 'python -m pip' 兜底。")
        warn("请先安装 pip:  python -m ensurepip --upgrade")
        return False

    info(f"使用 pip: {' '.join(pip_cmd)}")
    info("正在安装 litellm[proxy] (含依赖, 大约 200MB+, 需要几分钟)...")

    # --user 装到家目录, 避免 EACCES; --upgrade 让重跑能拉到最新
    cmd = pip_cmd + ["install", "--user", "--upgrade", "litellm[proxy]"]

    try:
        result = subprocess.run(cmd, text=True)
        code = result.returncode
    except Exception as e:
        err(f"pip 安装异常: {e}")
        return False

    if code != 0:
        err(f"pip install 失败 (exit code {code})")
        warn("常见原因:")
        warn("  • 网络问题 → 用国内镜像: " + " ".join(pip_cmd) +
             " install -i https://pypi.tuna.tsinghua.edu.cn/simple --user 'litellm[proxy]'")
        warn("  • Python 版本太老 → litellm 要 Python >= 3.8")
        return False

    ok("litellm[proxy] 安装完成")
    # 探测 litellm 命令是否进了 PATH
    if not have("litellm"):
        warn("litellm 命令未进 PATH (这是 pip --user 常见情况)")
        if IS_WIN:
            warn(r"  请把 %APPDATA%\Python\Python3X\Scripts 加到 PATH")
        else:
            warn("  请把 ~/.local/bin 加到 PATH:")
            warn("    echo 'export PATH=$HOME/.local/bin:$PATH' >> ~/.bashrc && source ~/.bashrc")
        warn("  也可以直接用 'python -m litellm' 启动代理 (launcher 脚本会做这个兜底)")
    return True


def write_litellm_config_yaml(main_model):
    """生成 ~/.codex/litellm_config.yaml。"""
    codex_dir = Path.home() / ".codex"
    codex_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = codex_dir / LITELLM_CONFIG_FILENAME

    # 把所有 DeepSeek 候选模型都列出来, 用户改 ~/.codex/config.toml 里的 model 名就能切
    yaml_lines = [
        "# Auto-generated by codex-setup. 把 Codex 的 Responses API 请求翻译成",
        "# DeepSeek 的 Chat Completions API。",
        "model_list:",
    ]
    for name, _ in DEEPSEEK_MODELS:
        yaml_lines += [
            f"  - model_name: {name}",
            "    litellm_params:",
            f"      model: deepseek/{name}",
            "      api_key: os.environ/DEEPSEEK_API_KEY",
        ]
    # 提示当前选中的主模型
    yaml_lines += [
        "",
        f"# Codex 默认会请求 model = '{main_model}' (在 ~/.codex/config.toml 里改)",
    ]
    cfg_path.write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")
    ok(f"LiteLLM 配置已写入 {cfg_path}")
    return cfg_path


def write_litellm_launcher(port):
    """写一个启动 LiteLLM 的 launcher 脚本, 给用户在另一个终端跑。"""
    codex_dir = Path.home() / ".codex"
    codex_dir.mkdir(parents=True, exist_ok=True)

    if IS_WIN:
        path = codex_dir / "start-litellm-deepseek.cmd"
        # cmd 脚本: 检查 env, 优先 litellm 命令, 兜底 python -m
        # 注意 Windows cmd 中 % 要转义为 %%
        body = f"""@echo off
REM Auto-generated by codex-setup. Starts LiteLLM proxy for DeepSeek.
chcp 65001 >nul 2>&1
if "%DEEPSEEK_API_KEY%"=="" (
    echo [FAIL] DEEPSEEK_API_KEY environment variable is not set.
    echo        Please close this window, open a NEW PowerShell/CMD, then re-run.
    pause
    exit /b 1
)
set CFG=%USERPROFILE%\\.codex\\{LITELLM_CONFIG_FILENAME}
if "%LITELLM_PORT%"=="" set LITELLM_PORT={port}
echo ============================================================
echo  LiteLLM proxy for DeepSeek (Codex backend)
echo  Port: %LITELLM_PORT%
echo  Config: %CFG%
echo  Codex will send requests to http://127.0.0.1:%LITELLM_PORT%
echo  Press Ctrl+C to stop.
echo ============================================================
where litellm >nul 2>&1
if %ERRORLEVEL%==0 (
    litellm --config "%CFG%" --port %LITELLM_PORT%
) else (
    python -m litellm --config "%CFG%" --port %LITELLM_PORT%
)
"""
        path.write_text(body, encoding="utf-8")
    else:
        path = codex_dir / "start-litellm-deepseek.sh"
        body = f"""#!/usr/bin/env bash
# Auto-generated by codex-setup. Starts LiteLLM proxy for DeepSeek.
set -e

if [ -z "${{DEEPSEEK_API_KEY:-}}" ]; then
    echo "[FAIL] DEEPSEEK_API_KEY 环境变量未设置"
    echo "       请先 source ~/.bashrc (或 ~/.zshrc), 再运行本脚本"
    exit 1
fi

CFG="$HOME/.codex/{LITELLM_CONFIG_FILENAME}"
PORT="${{LITELLM_PORT:-{port}}}"

echo "============================================================"
echo " LiteLLM proxy for DeepSeek (Codex backend)"
echo " Port:   $PORT"
echo " Config: $CFG"
echo " Codex will send requests to http://127.0.0.1:$PORT"
echo " Press Ctrl+C to stop."
echo "============================================================"

if command -v litellm >/dev/null 2>&1; then
    exec litellm --config "$CFG" --port "$PORT"
else
    # litellm 没进 PATH 时用 python -m 兜底
    exec python3 -m litellm --config "$CFG" --port "$PORT"
fi
"""
        path.write_text(body, encoding="utf-8")
        try:
            path.chmod(0o755)
        except Exception:
            pass
    ok(f"启动器已写入 {path}")
    return path


def configure_deepseek_litellm():
    """方式 C: 国内 DeepSeek (经 LiteLLM 把 Codex 的 Responses API 翻译成 Chat Completions)。"""
    print()
    print(f"{C.BOLD}DeepSeek (via LiteLLM 本地代理){C.END}")
    print()
    print(f"{C.B}原理:{C.END}")
    print( "  Codex CLI 只发 /v1/responses (OpenAI Responses API)")
    print( "  DeepSeek 只接 /v1/chat/completions (OpenAI Chat Completions)")
    print( "  → 本地起 LiteLLM 代理做翻译, Codex 通过它打 DeepSeek")
    print()
    print(f"{C.Y}注意:{C.END}")
    print( "  • 会用 pip 装 litellm[proxy] (~200MB), 走国内镜像加 -i 参数")
    print( "  • 之后每次用 codex, 都需要先开个终端跑 LiteLLM 代理 (脚本生成 launcher)")
    print()
    cont = input(f"{C.Y}继续? [Y/n]: {C.END}").strip().lower()
    if cont == "n":
        warn("已取消")
        return None

    # ---- 收 DeepSeek API Key ----
    print()
    print("请粘贴 DeepSeek API Key (输入时不会显示, 粘贴后直接回车):")
    print(f"{C.B}获取地址: https://platform.deepseek.com/{C.END}")
    while True:
        key = getpass("API Key: ").strip()
        if not key:
            warn("Key 不能为空")
            continue
        if not key.startswith("sk-"):
            warn("DeepSeek Key 通常以 'sk-' 开头, 请确认是否正确")
            again = input("仍要使用此 Key? [y/N]: ").strip().lower()
            if again != "y":
                continue
        break

    # ---- 选模型 ----
    main_model = choose_from_list(
        "请选择主模型 (Codex 默认会用这个):",
        DEEPSEEK_MODELS,
        default_idx=1,
    )

    # ---- 选端口 ----
    print()
    raw_port = input(f"LiteLLM 监听端口 [默认 {LITELLM_DEFAULT_PORT}]: ").strip()
    try:
        port = int(raw_port) if raw_port else LITELLM_DEFAULT_PORT
        if not (1 <= port <= 65535):
            raise ValueError
    except ValueError:
        warn(f"端口无效, 使用默认 {LITELLM_DEFAULT_PORT}")
        port = LITELLM_DEFAULT_PORT

    # ---- 安装 LiteLLM ----
    print()
    title("安装 LiteLLM")
    if not pip_install_litellm():
        err("LiteLLM 安装失败, 无法继续配置 DeepSeek")
        return None

    # ---- 写 LiteLLM 配置 + launcher ----
    print()
    title("生成 LiteLLM 配置 + 启动器")
    write_litellm_config_yaml(main_model)
    launcher = write_litellm_launcher(port)

    return {
        "method": "deepseek_litellm",
        "env": {"DEEPSEEK_API_KEY": key},
        "config_toml": {
            "model": main_model,
            "model_provider": "deepseek-litellm",
            "providers": {
                "deepseek-litellm": {
                    "name": "DeepSeek (via LiteLLM)",
                    "base_url": f"http://127.0.0.1:{port}/v1",
                    "env_key": "DEEPSEEK_API_KEY",
                    "wire_api": "responses",
                }
            }
        },
        "extra": {
            "launcher_path": str(launcher),
            "port": port,
        },
    }


def configure_custom_endpoint():
    """方式 D: 自定义 OpenAI 兼容代理 — 写 ~/.codex/config.toml。"""
    print()
    print(f"{C.Y}{C.BOLD}⚠️  重要提示{C.END}")
    print(f"{C.Y}Codex 0.131+ 只支持 wire_api=\"responses\" (OpenAI Responses API),{C.END}")
    print(f"{C.Y}已经移除了对 /v1/chat/completions 的支持。{C.END}")
    print(f"{C.Y}所以你的 base_url 必须暴露 /v1/responses 端点, 否则 Codex 会报错。{C.END}")
    print()
    print(f"{C.B}常见可用代理 (供参考, 自行斟酌):{C.END}")
    print("  • OpenAI 官方代理服务 (api-openai-proxy / openai-hk 等)")
    print("  • 自建 OneAPI / NewAPI 网关 (需打开 Responses 兼容)")
    print()
    print(f"{C.B}想用 DeepSeek? 上一级菜单选「DeepSeek (via LiteLLM 本地代理)」, 不要走这条。{C.END}")
    print()
    cont = input(f"{C.Y}理解后继续? [y/N]: {C.END}").strip().lower()
    if cont != "y":
        warn("已取消自定义代理配置")
        return None

    print()
    print(f"{C.B}下面只需填 3 项: 代理地址、API Key、模型。{C.END}")
    print()

    while True:
        base_url = input("代理地址 base_url (须带 /v1, 例: https://api-openai.example.com/v1): ").strip()
        if base_url:
            if not base_url.startswith(("http://", "https://")):
                warn("base_url 必须以 http:// 或 https:// 开头")
                continue
            break
        warn("base_url 不能为空")

    print()
    print("请粘贴 API Key (输入时不会显示):")
    while True:
        api_key = getpass("API Key: ").strip()
        if api_key:
            break
        warn("Key 不能为空。")

    print()
    model = choose_from_list(
        "请选择模型 (model):",
        OPENAI_DEFAULT_MODELS,
        default_idx=1,
    )

    return {
        "method": "custom",
        "env": {"OPENAI_API_KEY": api_key},
        "config_toml": {
            "model": model,
            "model_provider": "custom",
            "providers": {
                "custom": {
                    "name": "Custom",
                    "base_url": base_url,
                    "env_key": "OPENAI_API_KEY",
                    "wire_api": "responses",
                }
            }
        }
    }


def collect_config():
    title("Step 3 / 5  选择登录 / 配置方式")
    print()
    print(f"{C.BOLD}请选择 Codex 的认证方式:{C.END}")
    print(f"  1. {C.G}ChatGPT 账号登录{C.END}     免 API Key, 用 Plus/Pro/Team 订阅 ({C.BOLD}推荐新手{C.END})")
    print(f"  2. {C.G}OpenAI 官方 API Key{C.END}  写入 OPENAI_API_KEY 环境变量")
    print(f"  3. {C.G}DeepSeek (via LiteLLM){C.END} 国内推荐, 自动装 LiteLLM 本地代理")
    print(f"  4. {C.G}自定义 OpenAI 代理{C.END}    高级, 自定义 base_url (要求支持 Responses API)")
    print(f"  5. {C.Y}跳过配置{C.END}              只装不配, 后续自己改 ~/.codex/config.toml")

    while True:
        raw = input(f"输入序号 [默认 1]: ").strip() or "1"
        if raw in ("1", "2", "3", "4", "5"):
            choice = int(raw)
            break
        warn("输入无效, 请输入 1-5。")

    if choice == 1:
        return configure_chatgpt_login()
    if choice == 2:
        return configure_openai_official()
    if choice == 3:
        cfg = configure_deepseek_litellm()
        if cfg is None:
            warn("DeepSeek 配置已取消, 改为跳过配置")
            return {"method": "skip"}
        return cfg
    if choice == 4:
        cfg = configure_custom_endpoint()
        if cfg is None:
            warn("自定义配置已取消, 改为跳过配置")
            return {"method": "skip"}
        return cfg
    return {"method": "skip"}


# ---------------------------------------------------------------------------
# Step 4: 写入环境变量 + config.toml
# ---------------------------------------------------------------------------
def apply_env_windows(env_dict):
    """Windows: 用 setx 写入用户级永久环境变量。"""
    fail = []
    for k, v in env_dict.items():
        code, _ = run(f'setx {k} "{v}"', capture=True)
        if code == 0:
            ok(f"已写入环境变量 {k}")
        else:
            err(f"写入失败 {k}")
            fail.append(k)
    if fail:
        sys.exit(1)
    print()
    warn("Windows 注意: setx 写入的变量仅对【新打开】的终端生效。")
    warn("请关闭当前窗口后, 重新开一个 CMD/PowerShell 再运行 codex。")


def apply_env_unix(env_dict):
    """Linux/macOS: 写入对应 shell 的 rc 文件。"""
    home = Path.home()
    shell = os.environ.get("SHELL", "")
    if "zsh" in shell or IS_MAC:
        rc = home / ".zshrc"
    else:
        rc = home / ".bashrc"

    marker_begin = "# >>> openai-codex >>>"
    marker_end   = "# <<< openai-codex <<<"

    content = rc.read_text(encoding="utf-8") if rc.exists() else ""
    if marker_begin in content and marker_end in content:
        before = content.split(marker_begin)[0].rstrip()
        after  = content.split(marker_end)[1].lstrip()
        content = (before + "\n" + after).rstrip() + "\n"

    block = [marker_begin]
    for k, v in env_dict.items():
        # 单引号防止 shell 解析特殊字符; key 自身不含单引号
        block.append(f"export {k}='{v}'")
        ok(f"已配置 {k}")
    block.append(marker_end)

    new_content = (content.rstrip() + "\n\n" + "\n".join(block) + "\n").lstrip("\n")
    rc.write_text(new_content, encoding="utf-8")
    ok(f"环境变量已写入 {rc}")
    print()
    warn(f"请执行  source {rc}  或重开终端后, 再运行 codex。")


def write_config_toml(toml_cfg):
    """写入 ~/.codex/config.toml; 保留用户已有内容, 用注释块标记本脚本管理段。"""
    codex_dir = Path.home() / ".codex"
    codex_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = codex_dir / "config.toml"

    marker_begin = "# >>> codex-setup >>>"
    marker_end   = "# <<< codex-setup <<<"

    existing = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    if marker_begin in existing and marker_end in existing:
        before = existing.split(marker_begin)[0].rstrip()
        after  = existing.split(marker_end)[1].lstrip()
        existing = (before + "\n" + after).rstrip() + "\n"

    lines = [marker_begin]
    lines.append(f'model = "{toml_cfg["model"]}"')
    lines.append(f'model_provider = "{toml_cfg["model_provider"]}"')
    for pid, p in toml_cfg["providers"].items():
        lines.append("")
        lines.append(f"[model_providers.{pid}]")
        lines.append(f'name = "{p["name"]}"')
        lines.append(f'base_url = "{p["base_url"]}"')
        lines.append(f'env_key = "{p["env_key"]}"')
        lines.append(f'wire_api = "{p["wire_api"]}"')
    lines.append(marker_end)

    new_content = (existing.rstrip() + "\n\n" + "\n".join(lines) + "\n").lstrip("\n")
    cfg_path.write_text(new_content, encoding="utf-8")
    ok(f"配置已写入 {cfg_path}")


def apply_config(cfg):
    if cfg.get("method") in (None, "chatgpt", "skip"):
        return  # 不需要写任何东西
    title("Step 4 / 5  写入环境变量 / config.toml")

    env_dict = cfg.get("env") or {}
    if env_dict:
        if IS_WIN:
            apply_env_windows(env_dict)
        else:
            apply_env_unix(env_dict)
        # 同时给当前 Python 进程注入, 便于稍后跑 codex --version
        for k, v in env_dict.items():
            os.environ[k] = v

    if cfg.get("config_toml"):
        write_config_toml(cfg["config_toml"])


# ---------------------------------------------------------------------------
# Step 5: 验证
# ---------------------------------------------------------------------------
def verify():
    title("Step 5 / 5  验证安装")
    if not have("codex"):
        warn("当前 shell 未识别 codex 命令, 跳过验证。请重开终端后手动运行: codex --version")
        return
    info("执行: codex --version")
    print("-" * 60)
    run(["codex", "--version"])
    print("-" * 60)
    ok("验证完成。")


# ---------------------------------------------------------------------------
# 可选: 桌面端安装 (codex app)
# ---------------------------------------------------------------------------
def maybe_install_desktop_app():
    """可选: 顺便安装 Codex 桌面端 (Win / Mac 通用), 默认 N。"""
    if not have("codex"):
        return

    print()
    title("可选  安装 Codex 桌面端 (GUI)")
    print()
    print(f"{C.B}Codex 还提供桌面端 GUI, Win 和 Mac 通用。{C.END}")
    print("  • 选 y: 调用 codex app, 浏览器会自动下载安装包, 下载完去 Downloads 文件夹双击运行")
    print("  • 选 N: 跳过 (之后想装命令行敲 'codex app' 即可)")
    print()
    ans = input("是否安装桌面端? [y/N]: ").strip().lower()
    if ans != "y":
        return

    print()
    print(f"{C.B}正在调用 'codex app'...{C.END}")
    print(f"{C.Y}注意: 浏览器会自动打开下载页 / 下载安装包 (Win 是 .msi, Mac 是 .dmg),{C.END}")
    print(f"{C.Y}下载完成后请去 Downloads 文件夹双击运行安装包。{C.END}")
    print()
    code, _ = run(["codex", "app"])
    if code == 0:
        ok("已触发桌面端下载, 请去浏览器或 Downloads 文件夹查看安装包")
    else:
        warn(f"codex app 退出码 {code}, 触发下载可能失败")
        warn("稍后可命令行重试: codex app")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    if IS_WIN:
        os.system("")  # 启用 ANSI 颜色

    print(f"{C.BOLD}\n╔══════════════════════════════════════════════════════════╗")
    print(  f"║   OpenAI Codex CLI  一键安装 & 配置脚本                  ║")
    print(  f"║   平台: {SYSTEM:<48} ║")
    print(  f"╚══════════════════════════════════════════════════════════╝{C.END}")

    try:
        check_dependencies()

        # Step 1.5: 国内网络优化
        switched, original_registry = maybe_switch_to_cn_mirror()
        try:
            install_codex()
        finally:
            if switched:
                restore_npm_registry(original_registry)

        cfg = collect_config()
        apply_config(cfg)
        verify()
        maybe_install_desktop_app()

        title("✅ 全部完成")
        method = cfg.get("method", "skip")
        if method == "deepseek_litellm":
            # DeepSeek 模式比较特殊, 需要额外开一个终端跑 LiteLLM, 单独处理
            extra = cfg.get("extra") or {}
            launcher = extra.get("launcher_path", "")
            port = extra.get("port", LITELLM_DEFAULT_PORT)
            print("下一步 (这次比较特殊, 需要两个终端):")
            print()
            if IS_WIN:
                print("  1. 关闭当前终端, 重新打开两个新的 PowerShell/CMD 窗口")
            else:
                print("  1. 关闭当前终端, 重新打开两个新的终端窗口")
            print()
            print(f"  2. 在{C.BOLD}第一个{C.END}终端启动 LiteLLM 代理 (会阻塞, 别关):")
            if IS_WIN:
                print(f"     {C.G}{launcher}{C.END}")
            else:
                print(f"     {C.G}bash {launcher}{C.END}")
            print(f"     → 看到 'Uvicorn running on http://0.0.0.0:{port}' 就成功了")
            print()
            print(f"  3. 在{C.BOLD}第二个{C.END}终端运行 Codex:")
            print(f"     {C.G}codex{C.END}")
            print(f"     → Codex 会向 http://127.0.0.1:{port} 发请求, LiteLLM 转给 DeepSeek")
            print()
            print(f"{C.B}今后每次想用 codex, 都要先开第一个终端跑 LiteLLM。{C.END}")
        else:
            print("下一步:")
            if IS_WIN:
                print("  1. 关闭当前终端, 重新打开一个 CMD 或 PowerShell")
            else:
                print("  1. 执行: source ~/.bashrc   (或 ~/.zshrc)")
            print("  2. 运行: codex")
            if method == "chatgpt":
                print("     → 在欢迎界面选 \"Sign in with ChatGPT\" 完成登录")
            elif method == "openai_official":
                print("     → 已写入 OPENAI_API_KEY, 应自动用官方 API")
            elif method == "custom":
                print("     → 已写入 ~/.codex/config.toml, 应自动走你的代理")
            elif method == "skip":
                print("     → 你选了跳过配置, 首次运行会引导你登录")
        print()
        try:
            input(f"{C.B}━━━ 按回车键退出脚本 (此终端窗口不会自动关闭) ━━━{C.END}")
        except (KeyboardInterrupt, EOFError):
            pass
    except KeyboardInterrupt:
        print()
        warn("用户中断, 已退出。")
        sys.exit(130)


if __name__ == "__main__":
    main()
