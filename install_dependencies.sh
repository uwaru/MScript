#!/usr/bin/env bash
# 安装 MScript 的系统依赖, 并用 uv 创建 Python 3.12 虚拟环境 mscript-env
# uv 程序、uv 下载的 Python 和缓存都放在脚本目录下的 .uv/ 中
set -euo pipefail

cd "$(dirname "$0")"
SCRIPT_DIR="$(pwd)"
PYTHON_VERSION="3.12"
VENV_DIR="$SCRIPT_DIR/mscript-env"
UV_HOME="$SCRIPT_DIR/.uv"
UV_BIN="$UV_HOME/bin/uv"

# curl: 下载 uv 和 acme.sh; socat: acme.sh standalone 验证; openssl: 证书; cron: acme.sh 自动续期
BASE_PKGS=(curl openssl socat tar ca-certificates)

if [ "$(id -u)" -ne 0 ]; then
    echo "❌ 请使用 root 用户运行"
    exit 1
fi

echo "🔧 安装系统依赖..."
if command -v apt-get >/dev/null 2>&1; then
    apt-get update -y
    apt-get install -y "${BASE_PKGS[@]}" cron
elif command -v dnf >/dev/null 2>&1; then
    dnf install -y "${BASE_PKGS[@]}" cronie
elif command -v yum >/dev/null 2>&1; then
    yum install -y "${BASE_PKGS[@]}" cronie
elif command -v pacman >/dev/null 2>&1; then
    pacman -Syu --noconfirm --needed "${BASE_PKGS[@]}" cronie
elif command -v apk >/dev/null 2>&1; then
    apk add --no-cache "${BASE_PKGS[@]}"
else
    echo "❌ 无法识别包管理器, 请手动安装: ${BASE_PKGS[*]} cron"
    exit 1
fi

missing=()
for cmd in curl openssl socat crontab; do
    command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
done
if [ ${#missing[@]} -gt 0 ]; then
    echo "❌ 缺少命令: ${missing[*]}"
    exit 1
fi

echo "📦 安装 uv..."
export UV_INSTALL_DIR="$UV_HOME/bin"
export UV_NO_MODIFY_PATH=1 INSTALLER_NO_MODIFY_PATH=1
export UV_PYTHON_INSTALL_DIR="$UV_HOME/python"
export UV_CACHE_DIR="$UV_HOME/cache"
if [ ! -x "$UV_BIN" ]; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi
"$UV_BIN" --version

echo "🐍 创建 Python $PYTHON_VERSION 虚拟环境..."
rm -rf "$VENV_DIR"
"$UV_BIN" venv --python "$PYTHON_VERSION" "$VENV_DIR"

echo "📦 安装 Python 依赖..."
"$UV_BIN" pip install --python "$VENV_DIR/bin/python" -r requirements.txt
"$VENV_DIR/bin/python" -c "import textual, ruamel.yaml, segno"

echo ""
echo "✅ 依赖安装完成"
echo "   虚拟环境: $VENV_DIR ($("$VENV_DIR/bin/python" --version))"
echo "   启动: bash run.sh"
