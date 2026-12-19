#!/usr/bin/env bash
# 启动 MScript 终端界面
set -e

cd "$(dirname "$0")"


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
        ru:no_venv) text='❌ Виртуальное окружение mscript-env не найдено, сначала выполните: bash install_dependencies.sh' ;;
        fa:no_venv) text='❌ محیط مجازی mscript-env پیدا نشد، ابتدا اجرا کنید: bash install_dependencies.sh' ;;
        zh_Hant:no_venv) text='❌ 找不到虛擬環境 mscript-env, 請先執行: bash install_dependencies.sh' ;;
        zh_Hans:no_venv) text='❌ 未找到虚拟环境 mscript-env, 请先运行: bash install_dependencies.sh' ;;
        *:no_venv) text='❌ Virtual environment mscript-env not found, run first: bash install_dependencies.sh' ;;
        *) text="$key" ;;
    esac
    # shellcheck disable=SC2059
    printf "$text\n" "$@"
}

if [ ! -x mscript-env/bin/python ]; then
    msg no_venv
    exit 1
fi

exec mscript-env/bin/python -m mscript "$@"
