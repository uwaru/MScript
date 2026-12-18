#!/usr/bin/env bash
# 启动 MScript 终端界面
set -e

cd "$(dirname "$0")"

if [ ! -x mscript-env/bin/python ]; then
    echo "❌ 未找到虚拟环境 mscript-env, 请先运行: bash install_dependencies.sh"
    exit 1
fi

exec mscript-env/bin/python -m mscript "$@"
