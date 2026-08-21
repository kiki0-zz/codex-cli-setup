#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OpenAI Codex CLI 一键安装与配置脚本
================================================
跨平台支持: Windows / Linux / macOS
版本: v1.0.1

功能:
  1. 检查前置依赖 (Node.js >= 16, npm)
  2. Windows 下用 winget 自动补齐缺失依赖
  3. 国内网络优化: 探测 npmjs 慢则询问是否切阿里云镜像 (用完自动还原)
  4. 全局安装 @openai/codex (如已安装则可选升级)
  5. 交互式选择登录方式:
       a) ChatGPT 账号登录 (免 API Key, 推荐新手)
       b) OpenAI 官方 API Key (写入 OPENAI_API_KEY 环境变量)
       c) DeepSeek 官方 Responses API 直连
       d) 自定义 OpenAI 兼容 provider (写入 ~/.codex/config.toml)
       e) 跳过配置 (装完不动)
  6. 验证 codex --version

用法:
    python setup_codex.py
"""

import json
import os
import re
import sys
import time
import shutil
import platform
import subprocess
import urllib.request
from getpass import getpass
from pathlib import Path


SETUP_VERSION = "1.0.1"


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
NODE_MIN_MAJOR = 16  # @openai/codex 当前 package engine 要求 Node 16+
DEEPSEEK_MIN_CODEX_VERSION = (0, 144, 0)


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
# Codex 的第三方 provider 使用 Responses API。
# GPT-5.6 的无后缀别名由官方路由到 gpt-5.6-sol。

OPENAI_DEFAULT_MODELS = [
    ("gpt-5.6",        "GPT-5.6       官方别名, 默认路由到 gpt-5.6-sol"),
    ("gpt-5.6-sol",    "GPT-5.6 Sol   旗舰能力"),
    ("gpt-5.6-terra",  "GPT-5.6 Terra  能力与成本平衡"),
    ("gpt-5.6-luna",   "GPT-5.6 Luna   高并发、低成本"),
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
    """方式 A: ChatGPT 账号登录 — 保持内置 provider 并固定 GPT-5.6。"""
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
    return {
        "method": "chatgpt",
        "config_toml": {
            "model": "gpt-5.6",
            "model_provider": "openai",
            "providers": {},
        },
    }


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
        "config_toml": {
            "model": "gpt-5.6",
            "model_provider": "openai",
            "providers": {},
        },
        # 使用内置 openai provider，不生成 [model_providers.openai]。
    }


# ---------------------------------------------------------------------------
# 方式 C: DeepSeek (官方 Responses API 直连)
# ---------------------------------------------------------------------------
# DeepSeek 官方现在原生支持 Responses API，Codex 可直接访问
# https://api.deepseek.com/，不需要 LiteLLM、本地端口或额外代理。
# ---------------------------------------------------------------------------

DEEPSEEK_MODELS = [
    ("deepseek-v4-flash", "DeepSeek-V4 Flash  快速、便宜 (默认)"),
    ("deepseek-v4-pro",   "DeepSeek-V4 Pro    旗舰, 复杂编程任务"),
]

DEEPSEEK_BASE_URL = "https://api.deepseek.com/"
DEEPSEEK_MODEL_CATALOG_FILENAME = "models.json"

DEEPSEEK_COMMON_MODEL_METADATA = {
    "prefer_websockets": False,
    "support_verbosity": True,
    "default_verbosity": "low",
    "apply_patch_tool_type": "freeform",
    "web_search_tool_type": "text",
    "input_modalities": ["text"],
    "supports_image_detail_original": False,
    "truncation_policy": {"mode": "tokens", "limit": 10000},
    "supports_parallel_tool_calls": True,
    "tool_mode": None,
    "multi_agent_version": "v2",
    "use_responses_lite": False,
    "include_skills_usage_instructions": False,
    "auto_review_model_override": None,
    "context_window": 1048576,
    "max_context_window": 1048576,
    "effective_context_window_percent": 95,
    "auto_compact_token_limit": None,
    "comp_hash": "3000",
    "reasoning_summary_format": "experimental",
    "default_reasoning_summary": "none",
    "default_reasoning_level": "high",
    "supported_reasoning_levels": [
        {"effort": "low", "description": "Fast responses with lighter reasoning"},
        {"effort": "high", "description": "Extra high reasoning depth for complex problems"},
        {"effort": "max", "description": "Maximum reasoning depth for the hardest problems"},
    ],
    "shell_type": "shell_command",
    "visibility": "list",
    "minimal_client_version": "0.144.0",
    "supported_in_api": True,
    "availability_nux": None,
    "upgrade": None,
    "experimental_supported_tools": [],
    "supports_search_tool": True,
    "default_service_tier": None,
    "supports_reasoning_summaries": True,
    "base_instructions": (
        "You are Codex, an AI coding agent. Work with the user in the shared "
        "workspace to complete the requested task. Inspect relevant files, make "
        "focused changes, verify the result, and report any remaining limitations."
    ),
}


def codex_home_dir():
    """返回 Codex 配置目录，支持官方的 CODEX_HOME 覆盖。"""
    configured = os.environ.get("CODEX_HOME", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".codex"


def build_deepseek_model_catalog():
    """构造 Codex 需要的 DeepSeek 模型元数据目录。"""
    display_names = {
        "deepseek-v4-flash": "DeepSeek-V4-Flash",
        "deepseek-v4-pro": "DeepSeek-V4-Pro",
    }
    descriptions = {
        "deepseek-v4-flash": "Latest frontier agentic coding model.",
        "deepseek-v4-pro": "Most capable frontier agentic coding model.",
    }
    catalog = []
    for priority, (slug, _) in enumerate(DEEPSEEK_MODELS, 1):
        model = dict(DEEPSEEK_COMMON_MODEL_METADATA)
        model.update({
            "slug": slug,
            "display_name": display_names[slug],
            "description": descriptions[slug],
            "priority": priority,
        })
        catalog.append(model)
    return {"models": catalog}


def write_deepseek_models_json():
    """生成官方 DeepSeek 直连所需的 ~/.codex/models.json。"""
    codex_dir = codex_home_dir()
    codex_dir.mkdir(parents=True, exist_ok=True)
    path = codex_dir / DEEPSEEK_MODEL_CATALOG_FILENAME
    catalog = build_deepseek_model_catalog()
    path.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    ok(f"DeepSeek 模型目录已写入 {path}")
    return path


def deepseek_catalog_config_value():
    """返回写入 config.toml 的模型目录路径。"""
    path = codex_home_dir() / DEEPSEEK_MODEL_CATALOG_FILENAME
    if os.environ.get("CODEX_HOME"):
        return str(path)
    return "~/.codex/models.json"


def check_deepseek_client_version():
    """DeepSeek 官方模型目录要求 Codex CLI 至少为 0.144.0。"""
    if not have("codex"):
        return True
    _, output = run(["codex", "--version"], capture=True)
    match = re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", output)
    if not match:
        warn("无法读取 Codex CLI 版本，将继续配置；完成后请运行 codex doctor。")
        return True
    version = tuple(int(part) for part in match.groups())
    if version < DEEPSEEK_MIN_CODEX_VERSION:
        err("当前 Codex CLI 版本过低，DeepSeek 官方直连要求 >= 0.144.0。")
        warn("请在上一步选择升级到最新版后，再重新运行本脚本。")
        return False
    return True


def configure_deepseek():
    """方式 C: DeepSeek 官方 Responses API 直连。"""
    if not check_deepseek_client_version():
        return None
    print()
    print(f"{C.BOLD}DeepSeek (官方 Responses API 直连){C.END}")
    print()
    print(f"{C.B}接口:{C.END} {DEEPSEEK_BASE_URL}")
    print(f"{C.B}协议:{C.END} Responses API (wire_api = \"responses\")")
    print(f"{C.B}模型:{C.END} deepseek-v4-flash / deepseek-v4-pro")
    print(f"{C.G}无需 LiteLLM、无需本地代理、无需单独启动端口。{C.END}")
    print()

    cont = input(f"{C.Y}继续? [Y/n]: {C.END}").strip().lower()
    if cont == "n":
        warn("已取消")
        return None

    print()
    print("请粘贴 DeepSeek API Key (输入时不会显示, 粘贴后直接回车):")
    print(f"{C.B}获取地址: https://platform.deepseek.com/api_keys{C.END}")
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

    main_model = choose_from_list(
        "请选择 DeepSeek 主模型 (Codex 默认会用这个):",
        DEEPSEEK_MODELS,
        default_idx=1,
    )

    return {
        "method": "deepseek",
        "env": {"DEEPSEEK_API_KEY": key},
        "write_model_catalog": True,
        "config_toml": {
            "model": main_model,
            "model_provider": "deepseek",
            "preferred_auth_method": "apikey",
            "forced_login_method": "api",
            "model_reasoning_effort": "high",
            "model_catalog_json": deepseek_catalog_config_value(),
            "providers": {
                "deepseek": {
                    "name": "DeepSeek",
                    "base_url": DEEPSEEK_BASE_URL,
                    "env_key": "DEEPSEEK_API_KEY",
                    "wire_api": "responses",
                }
            }
        },
    }



def configure_custom_endpoint():
    """方式 D: 自定义 OpenAI Responses API provider。"""
    print()
    print(f"{C.Y}{C.BOLD}⚠️  重要提示{C.END}")
    print(f"{C.Y}Codex 第三方 provider 只支持 wire_api=\"responses\" (Responses API)。{C.END}")
    print(f"{C.Y}你的 base_url 对应的服务必须提供 /responses 端点, 否则 Codex 会报错。{C.END}")
    print()
    print(f"{C.B}常见第三方 provider (供参考, 自行确认接口兼容性):{C.END}")
    print("  • 兼容 Responses API 的第三方模型服务")
    print("  • 自建 OneAPI / NewAPI 网关 (需打开 Responses 兼容)")
    print()
    print(f"{C.B}想用 DeepSeek? 上一级菜单选「DeepSeek 官方 Responses API 直连」。{C.END}")
    print()
    cont = input(f"{C.Y}理解后继续? [y/N]: {C.END}").strip().lower()
    if cont != "y":
        warn("已取消自定义代理配置")
        return None

    print()
    print(f"{C.B}下面只需填 3 项: provider 地址、API Key、模型。{C.END}")
    print()

    while True:
        base_url = input("provider base_url (例: https://api.example.com/v1): ").strip()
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
    print(f"  3. {C.G}DeepSeek 官方直连{C.END}     Responses API, 不装本地代理")
    print(f"  4. {C.G}自定义 provider{C.END}       高级, 自定义 base_url (要求支持 Responses API)")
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
        cfg = configure_deepseek()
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
    """写入 Codex 配置; 保留用户已有内容, 用注释块标记本脚本管理段。"""
    codex_dir = codex_home_dir()
    codex_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = codex_dir / "config.toml"

    marker_begin = "# >>> codex-setup >>>"
    marker_end   = "# <<< codex-setup <<<"

    existing = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    if marker_begin in existing and marker_end in existing:
        before = existing.split(marker_begin)[0].rstrip()
        after  = existing.split(marker_end)[1].lstrip()
        existing = (before + "\n" + after).rstrip() + "\n"

    def toml_string(value):
        return json.dumps(str(value), ensure_ascii=False)

    lines = [marker_begin]
    lines.append(f'model = {toml_string(toml_cfg["model"])}')
    lines.append(f'model_provider = {toml_string(toml_cfg["model_provider"])}')
    for key in (
        "preferred_auth_method",
        "forced_login_method",
        "model_reasoning_effort",
        "model_catalog_json",
    ):
        if key in toml_cfg:
            lines.append(f'{key} = {toml_string(toml_cfg[key])}')
    for pid, p in toml_cfg.get("providers", {}).items():
        lines.append("")
        lines.append(f"[model_providers.{pid}]")
        lines.append(f'name = {toml_string(p["name"])}')
        lines.append(f'base_url = {toml_string(p["base_url"])}')
        lines.append(f'env_key = {toml_string(p["env_key"])}')
        lines.append(f'wire_api = {toml_string(p["wire_api"])}')
    lines.append(marker_end)

    new_content = (existing.rstrip() + "\n\n" + "\n".join(lines) + "\n").lstrip("\n")
    cfg_path.write_text(new_content, encoding="utf-8")
    ok(f"配置已写入 {cfg_path}")


def apply_config(cfg):
    if cfg.get("method") in (None, "skip"):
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
        if cfg.get("write_model_catalog"):
            write_deepseek_models_json()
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
    print(  f"║   OpenAI Codex CLI  一键安装 & 配置脚本  v{SETUP_VERSION:<8}║")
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
        if method == "deepseek":
            print("下一步:")
            if IS_WIN:
                print("  1. 关闭当前终端, 重新打开一个 PowerShell 或 CMD")
            else:
                print("  1. 执行: source ~/.bashrc   (或 ~/.zshrc)")
            print("  2. 运行: codex")
            print(f"     → 直接通过 {DEEPSEEK_BASE_URL} 的 Responses API 请求 DeepSeek")
            print(f"     → 模型目录: {codex_home_dir() / DEEPSEEK_MODEL_CATALOG_FILENAME}")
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
