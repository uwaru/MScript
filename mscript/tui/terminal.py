"""识别终端能显示的颜色数量: 真彩(1600 万色)或 256 色

SSH 默认不转发 COLORTERM, 只看环境变量会把支持真彩的终端当成 256 色; 这里在启动界面之前直接询问终端:
设置一个真彩背景色, 再用 DECRQSS 查询当前样式, 回答中带有同样的数值就说明支持真彩。
"""

from __future__ import annotations

import os
import re
import time

DEPTHS = ('truecolor', '256')
TRUECOLOR_TERMS = ('xterm-kitty', 'xterm-ghostty', 'alacritty', 'foot', 'wezterm', 'contour')
TIMEOUT = 0.8                       # 等待终端回答的最长时间(秒)
PROBE = b"\x1b[48;2;1;2;3m\x1bP$qm\x1b\\\x1b[0m\x1b[c"
_RGB = re.compile(rb"1\$r[^\x1b]*48[:;]2[:;]+(?:\d*:)?1[:;]2[:;]3")
_DEVICE = re.compile(rb"\x1b\[\?[\d;]*c")


def color_depth(environ=None, preference=None, ask=None):
    """'truecolor' 或 '256'

    Args:
        preference: 用户在界面设置中的选择, 优先于自动识别
        ask: 询问终端的函数, 返回 True / False
    """
    environ = os.environ if environ is None else environ
    if preference in DEPTHS:
        return preference
    if environ.get('COLORTERM', '').strip().lower() in ('truecolor', '24bit'):
        return 'truecolor'
    term = environ.get('TERM', '').strip().lower()
    if term.endswith('-direct') or term.startswith(TRUECOLOR_TERMS) or environ.get('LC_TERMINAL') == 'iTerm2':
        return 'truecolor'
    return 'truecolor' if (ask or ask_terminal)() else '256'


def supports_rgb(reply):
    return bool(_RGB.search(reply))


def ask_terminal(timeout=TIMEOUT):
    """向终端发送查询并等待回答; 没有终端或没有回答时返回 False"""
    try:
        import select
        import termios
        import tty
        descriptor = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except (ImportError, OSError):
        return False
    try:
        saved = termios.tcgetattr(descriptor)
        try:
            tty.setraw(descriptor)
            os.write(descriptor, PROBE)
            reply, deadline = b"", time.monotonic() + timeout
            # 所有终端都会回答最后的设备属性查询, 收到它就不用再等
            while not _DEVICE.search(reply):
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([descriptor], [], [], left)[0]:
                    break
                reply += os.read(descriptor, 1024)
            return supports_rgb(reply)
        finally:
            termios.tcsetattr(descriptor, termios.TCSAFLUSH, saved)
    except (OSError, termios.error):
        return False
    finally:
        os.close(descriptor)
