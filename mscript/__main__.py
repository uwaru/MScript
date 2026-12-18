"""启动 MScript 终端界面: python -m mscript"""

from __future__ import annotations

import argparse
import sys

from . import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mscript", description="Mihomo 服务端部署与管理")
    parser.add_argument('--version', action='version', version=f"MScript {__version__}")
    parser.parse_args(argv)

    from .system import host
    if not host.is_root():
        print("请使用 root 用户运行 MScript", file=sys.stderr)
        return 1

    from .tui.app import MScriptApp
    MScriptApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
