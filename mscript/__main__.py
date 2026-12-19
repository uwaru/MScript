"""启动 MScript 终端界面: python -m mscript

第一次启动时先选择界面语言; 语言在导入界面模块之前设置。
在界面中切换语言后程序以 i18n.RESTART_CODE 退出, 这里重新执行自身以加载新的语言。
"""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__, i18n


def without_language(argv):
    """去掉 --language 参数(重新启动时使用保存的语言)"""
    result, skip = [], False
    for arg in argv:
        if skip:
            skip = False
        elif arg == '--language':
            skip = True
        elif not arg.startswith('--language='):
            result.append(arg)
    return result


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="mscript", description="MScript / M-TUI - Mihomo server panel")
    parser.add_argument('--version', action='version', version=f"MScript {__version__}")
    parser.add_argument('--language', choices=i18n.CODES, help="interface language (saved for later runs)")
    args = parser.parse_args(argv)

    from .system import host
    from .system.paths import Paths
    paths = Paths()
    code = args.language or i18n.load_language(paths.ui_file)
    if not host.is_root():
        i18n.set_language(code or i18n.DEFAULT)
        print(i18n.tr("请使用 root 用户运行 MScript"), file=sys.stderr)
        return 1
    if code is None:
        from .tui.language import pick_language
        code = pick_language()
    if code != i18n.load_language(paths.ui_file):
        i18n.save_language(paths.ui_file, code)
    i18n.set_language(code)

    from .tui.app import MScriptApp
    app = MScriptApp()
    app.run()
    if app.return_code == i18n.RESTART_CODE:
        os.execv(sys.executable, [sys.executable, '-m', 'mscript', *without_language(argv)])
    return app.return_code or 0


if __name__ == "__main__":
    sys.exit(main())
