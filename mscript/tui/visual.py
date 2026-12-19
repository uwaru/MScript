"""界面的视觉元素: 主题、Logo、徽标、进度条、数值格式化、协议标签"""

from __future__ import annotations

from mscript.i18n import tr

import zlib

from rich.text import Text
from textual.theme import Theme

from ..core import yamlio
from ..core.errors import ConfigError

# ============================= 主题 =============================

MSCRIPT_THEME = Theme(
    name="mscript",
    primary="#38BDF8",
    secondary="#A78BFA",
    accent="#F472B6",
    warning="#FBBF24",
    error="#F87171",
    success="#34D399",
    foreground="#E2E8F0",
    background="#0B1120",
    surface="#0F172A",
    panel="#1E293B",
    dark=True,
)
DEFAULT_THEME = MSCRIPT_THEME.name


def load_theme(path):
    """界面偏好中保存的主题名, 没有时返回 None"""
    try:
        data = yamlio.to_plain(yamlio.loads(path.read_text(encoding='utf-8')))
    except (OSError, ConfigError):
        return None
    theme = data.get('theme') if isinstance(data, dict) else None
    return theme if isinstance(theme, str) else None


def save_theme(path, theme):
    from ..i18n import save_preference
    save_preference(path, 'theme', theme)


# ============================= Logo =============================

LOGO = (
    "█▀▄▀█ █▀ █▀▀ █▀█ █ █▀█ ▀█▀",
    "█ ▀ █ ▄█ █▄▄ █▀▄ █ █▀▀  █ ",
)


def hex_to_rgb(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def blend(start, end, fraction):
    a, b = hex_to_rgb(start), hex_to_rgb(end)
    return "#" + "".join(f"{round(x + (y - x) * fraction):02x}" for x, y in zip(a, b))


def gradient(line, start, end):
    """按列从 start 渐变到 end 的文字"""
    text = Text()
    width = max(len(line) - 1, 1)
    for index, char in enumerate(line):
        text.append(char, style=f"bold {blend(start, end, index / width)}")
    return text


def logo(start="#38BDF8", end="#F472B6"):
    text = Text()
    for index, line in enumerate(LOGO):
        if index:
            text.append("\n")
        text.append_text(gradient(line, start, end))
    return text


# ============================= 徽标与进度条 =============================

PALETTE = ("#38BDF8", "#A78BFA", "#F472B6", "#34D399", "#FBBF24", "#FB923C", "#22D3EE", "#C084FC", "#4ADE80",
           "#F87171")
TARGET_COLORS = {'DIRECT': "#34D399", 'REJECT': "#F87171", 'REJECT-DROP': "#F87171", 'PASS': "#94A3B8",
                 'COMPATIBLE': "#94A3B8"}


def color_for(name):
    """名称对应的固定颜色(同一个名称每次颜色相同)"""
    if name in TARGET_COLORS:
        return TARGET_COLORS[name]
    return PALETTE[zlib.crc32(str(name).encode('utf-8')) % len(PALETTE)]


def badge(label, color=None):
    """带底色的标签"""
    color = color or color_for(label)
    return Text(f" {label} ", style=f"bold #0B1120 on {color}")


def badges(*labels):
    text = Text()
    for index, label in enumerate(labels):
        if index:
            text.append(" ")
        text.append_text(label if isinstance(label, Text) else badge(label))
    return text


def level_color(fraction):
    if fraction >= 0.9:
        return "#F87171"
    if fraction >= 0.7:
        return "#FBBF24"
    return "#34D399"


def meter(fraction, width=16, color=None):
    """横向进度条: ███████░░░░"""
    fraction = min(max(fraction, 0.0), 1.0)
    filled = round(fraction * width)
    text = Text()
    text.append("█" * filled, style=color or level_color(fraction))
    text.append("░" * (width - filled), style="#334155")
    return text


SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


# ============================= 数值格式化 =============================

def pad(text, width):
    """按显示宽度补空格(中文等全角字符占 2 格)"""
    from rich.cells import cell_len
    return text + " " * max(width - cell_len(text), 0)


def label_width(labels, minimum=0):
    """一组标签对齐所需的宽度: 最宽的标签 + 2"""
    from rich.cells import cell_len
    return max([minimum] + [cell_len(label) + 2 for label in labels])


def human_bytes(value):
    value = float(value or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"


def human_rate(value):
    return f"{human_bytes(value)}/s"


def human_duration(seconds):
    seconds = int(seconds or 0)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if days:
        return tr('{days} 天 {hours} 小时').format(days=days, hours=hours)
    if hours:
        return tr('{hours} 小时 {minutes} 分').format(hours=hours, minutes=minutes)
    if minutes:
        return tr('{minutes} 分 {seconds} 秒').format(minutes=minutes, seconds=seconds)
    return tr('{seconds} 秒').format(seconds=seconds)


# ============================= 协议标签 =============================

TRANSPORT_LABELS = {('tcp',): "TCP", ('udp',): "UDP", ('tcp', 'udp'): "TCP+UDP"}
PROTOCOL_HIGHLIGHTS = {
    'vless': tr('推荐'),
    'hysteria2': tr('弱网加速'),
    'tuic': "QUIC",
    'shadowsocks': tr('兼容性好'),
    'vless-encryption': tr('后量子加密'),
    'shadowquic': "QUIC",
    'trusttunnel': "HTTP/3",
}


def protocol_highlight(protocol):
    """协议的特点标签(如「推荐」), 没有时返回 None"""
    highlight = PROTOCOL_HIGHLIGHTS.get(protocol.key)
    if not highlight:
        return None
    return badge(highlight, "#F472B6" if highlight == tr('推荐') else "#A78BFA")


def protocol_tags(protocol):
    """协议卡片上的标签: 传输层、是否需要证书、可选 CDN 传输等"""
    from ..core.ports import LISTENER_TRANSPORTS
    tags = []
    transports = LISTENER_TRANSPORTS.get(protocol.listener_type, ('tcp', 'udp'))
    tags.append(badge(TRANSPORT_LABELS.get(tuple(transports), "TCP+UDP"), "#38BDF8"))
    modes = tuple(protocol.security_modes)
    if 'reality' in modes:
        tags.append(badge(tr('Reality免域名'), "#34D399"))
    if 'camouflage' in modes:
        tags.append(badge(tr('伪装'), "#22D3EE"))
    if modes == ('tls',):
        tags.append(badge(tr('需证书·可自签'), "#FBBF24"))
    extra = {kind for kinds in (protocol.transports or {}).values() for kind in kinds}
    if extra & {'ws', 'grpc', 'xhttp'}:
        tags.append(badge("CDN", "#FB923C"))
    return badges(*tags)


def protocol_color(name):
    return color_for(name)
