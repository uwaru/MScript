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

# 提示文字的语言: MSCRIPT_LANG(en / ru / fa / zh_Hant / zh_Hans), 否则按系统的 LANG, 默认英语
detect_lang() {
    local value="${MSCRIPT_LANG:-${LC_ALL:-${LANG:-}}}"
    case "$value" in
        en|ru|fa|zh_Hant|zh_Hans) echo "$value" ;;
        zh_TW*|zh_HK*|zh_MO*) echo zh_Hant ;;
        zh*) echo zh_Hans ;;
        ru*) echo ru ;;
        fa*) echo fa ;;
        *) echo en ;;
    esac
}
MSG_LANG="$(detect_lang)"

# msg <键> [参数...]: 当前语言的提示文字(用 printf 填入参数)
msg() {
    local key="$1"; shift
    local text
    case "$MSG_LANG:$key" in
        ru:need_root) text='❌ Запустите от имени root' ;;
        fa:need_root) text='❌ لطفاً با کاربر root اجرا کنید' ;;
        zh_Hant:need_root) text='❌ 請使用 root 使用者執行' ;;
        zh_Hans:need_root) text='❌ 请使用 root 用户运行' ;;
        *:need_root) text='❌ Please run as root' ;;
        ru:install_sys) text='🔧 Установка системных зависимостей...' ;;
        fa:install_sys) text='🔧 در حال نصب وابستگی‌های سیستم...' ;;
        zh_Hant:install_sys) text='🔧 安裝系統相依套件...' ;;
        zh_Hans:install_sys) text='🔧 安装系统依赖...' ;;
        *:install_sys) text='🔧 Installing system dependencies...' ;;
        ru:no_pm) text='❌ Неизвестный менеджер пакетов, установите вручную: %s' ;;
        fa:no_pm) text='❌ مدیر بسته شناسایی نشد، به‌صورت دستی نصب کنید: %s' ;;
        zh_Hant:no_pm) text='❌ 無法識別套件管理器, 請手動安裝: %s' ;;
        zh_Hans:no_pm) text='❌ 无法识别包管理器, 请手动安装: %s' ;;
        *:no_pm) text='❌ Unknown package manager, please install manually: %s' ;;
        ru:missing) text='❌ Отсутствуют команды: %s' ;;
        fa:missing) text='❌ دستورهای موجود نیستند: %s' ;;
        zh_Hant:missing) text='❌ 缺少指令: %s' ;;
        zh_Hans:missing) text='❌ 缺少命令: %s' ;;
        *:missing) text='❌ Missing commands: %s' ;;
        ru:install_uv) text='📦 Установка uv...' ;;
        fa:install_uv) text='📦 در حال نصب uv...' ;;
        zh_Hant:install_uv) text='📦 安裝 uv...' ;;
        zh_Hans:install_uv) text='📦 安装 uv...' ;;
        *:install_uv) text='📦 Installing uv...' ;;
        ru:create_venv) text='🐍 Создание виртуального окружения Python %s...' ;;
        fa:create_venv) text='🐍 در حال ساخت محیط مجازی Python %s...' ;;
        zh_Hant:create_venv) text='🐍 建立 Python %s 虛擬環境...' ;;
        zh_Hans:create_venv) text='🐍 创建 Python %s 虚拟环境...' ;;
        *:create_venv) text='🐍 Creating Python %s virtual environment...' ;;
        ru:install_py) text='📦 Установка зависимостей Python...' ;;
        fa:install_py) text='📦 در حال نصب وابستگی‌های Python...' ;;
        zh_Hant:install_py) text='📦 安裝 Python 相依套件...' ;;
        zh_Hans:install_py) text='📦 安装 Python 依赖...' ;;
        *:install_py) text='📦 Installing Python dependencies...' ;;
        ru:done) text='✅ Зависимости установлены' ;;
        fa:done) text='✅ وابستگی‌ها نصب شدند' ;;
        zh_Hant:done) text='✅ 相依套件安裝完成' ;;
        zh_Hans:done) text='✅ 依赖安装完成' ;;
        *:done) text='✅ Dependencies installed' ;;
        ru:venv) text='   Виртуальное окружение: %s' ;;
        fa:venv) text='   محیط مجازی: %s' ;;
        zh_Hant:venv) text='   虛擬環境: %s' ;;
        zh_Hans:venv) text='   虚拟环境: %s' ;;
        *:venv) text='   Virtual environment: %s' ;;
        ru:start) text='   Запуск: bash run.sh' ;;
        fa:start) text='   اجرا: bash run.sh' ;;
        zh_Hant:start) text='   啟動: bash run.sh' ;;
        zh_Hans:start) text='   启动: bash run.sh' ;;
        *:start) text='   Start: bash run.sh' ;;
        *) text="$key" ;;
    esac
    # shellcheck disable=SC2059
    printf "$text\n" "$@"
}

if [ "$(id -u)" -ne 0 ]; then
    msg need_root
    exit 1
fi

msg install_sys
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
    msg no_pm "${BASE_PKGS[*]} cron"
    exit 1
fi

missing=()
for cmd in curl openssl socat crontab; do
    command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
done
if [ ${#missing[@]} -gt 0 ]; then
    msg missing "${missing[*]}"
    exit 1
fi

msg install_uv
export UV_INSTALL_DIR="$UV_HOME/bin"
export UV_NO_MODIFY_PATH=1 INSTALLER_NO_MODIFY_PATH=1
export UV_PYTHON_INSTALL_DIR="$UV_HOME/python"
export UV_CACHE_DIR="$UV_HOME/cache"
if [ ! -x "$UV_BIN" ]; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi
"$UV_BIN" --version

msg create_venv "$PYTHON_VERSION"
rm -rf "$VENV_DIR"
"$UV_BIN" venv --python "$PYTHON_VERSION" "$VENV_DIR"

msg install_py
"$UV_BIN" pip install --python "$VENV_DIR/bin/python" -r requirements.txt
"$VENV_DIR/bin/python" -c "import textual, ruamel.yaml, segno"

echo ""
msg done
msg venv "$VENV_DIR ($("$VENV_DIR/bin/python" --version))"
msg start
