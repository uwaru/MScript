"""界面的视觉元素: 主题偏好、Logo、色块与标签、进度条、数值与时间格式化、协议标签

返回 Content 的函数使用 $变量 引用语义色(切换主题时自动变化); 名称以 _text 结尾的函数返回 Rich Text,
给 DataTable、Tree 等只能使用 Rich 样式的组件使用。
"""

from __future__ import annotations

from mscript.i18n import tr

from datetime import datetime, timezone

from rich.text import Text
from textual.content import Content

from ..core import yamlio
from ..core.errors import ConfigError
from .theme import DEFAULT_THEME, MSCRIPT_THEME, THEMES, code_for, color_for, ink_for, protocol_key, tone  # noqa: F401

# ============================= 主题偏好 =============================


def load_theme(path):
    """界面偏好中保存的主题名, 没有时返回 None"""
    return load_preference(path, 'theme', str)


def save_theme(path, theme):
    from ..i18n import save_preference
    save_preference(path, 'theme', theme)


def load_preference(path, key, kind=str):
    """界面偏好中的一项, 没有或类型不对时返回 None"""
    try:
        data = yamlio.to_plain(yamlio.loads(path.read_text(encoding='utf-8')))
    except (OSError, ConfigError):
        return None
    value = data.get(key) if isinstance(data, dict) else None
    return value if isinstance(value, kind) and not (kind is int and isinstance(value, bool)) else None


# ============================= 拼接 =============================

def ink(*parts):
    """把文字片段拼成 Content: 片段是字符串、Content 或 (文字, 样式); 文字中的方括号不按标记解析"""
    return Content.assemble(*[part for part in parts if part is not None and part != ''])


def lines(*rows):
    """多行 Content: 每行是 ink() 的结果或字符串"""
    return Content("\n").join(row if isinstance(row, Content) else Content(row) for row in rows)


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


def gradient(line, start, end, bold=True):
    """按列从 start 渐变到 end 的文字(Content)"""
    width = max(len(line) - 1, 1)
    prefix = "bold " if bold else ""
    return ink(*[(char, f"{prefix}{blend(start, end, index / width)}") for index, char in enumerate(line)])


def logo(start=None, end=None, highlight=None):
    """两行的 MSCRIPT 字样, 从信号黄渐变到标题色; highlight 为高亮扫过的列(启动动画使用)"""
    start = start or tone('signal')
    end = end or tone('heading')
    rows = []
    for line in LOGO:
        width = max(len(line) - 1, 1)
        parts = []
        for index, char in enumerate(line):
            color = blend(start, end, index / width)
            if highlight is not None and abs(index - highlight) <= 1:
                color = blend(color, "#FFFFFF", 0.7 if index == highlight else 0.4)
            parts.append((char, f"bold {color}"))
        rows.append(ink(*parts))
    return lines(*rows)


# ============================= 色块与标签 =============================

def chip(label, color=None, bold=True):
    """色块标签: 分类色填充, 白字(Content)"""
    color = color or color_for(label)
    return ink((f" {label} ", f"{'bold ' if bold else ''}$chip-text on {color}"))


def chip_text(label, color=None):
    """色块标签(Rich Text)"""
    color = color or color_for(label)
    text = Text()
    text.append(f" {label} ", style=f"bold {tone('chip-text')} on {color}")
    return text


def code_chip(name):
    """名称的代号色块, 如协议 VL、出站 AI(Content)"""
    return chip(code_for(name), color_for(name))


def code_chip_text(name):
    return chip_text(code_for(name), color_for(name))


def signal(label):
    """信号黄标签: 推荐项、需要操作的地方"""
    return ink((f" {label} ", "bold $on-signal on $signal"))


def badge(label, color=None):
    return chip(label, color)


def badges(*labels):
    parts = []
    for index, label in enumerate(labels):
        if index:
            parts.append(" ")
        parts.append(label if isinstance(label, Content) else chip(label))
    return ink(*parts)


def key_cap(key):
    """按键标签"""
    return ink((f" {key} ", "bold $on-signal on $signal"))


def dot(state):
    """状态圆点: 'ok' 运行 / 'bad' 停止 / 'warn' 注意 / 'off' 未部署"""
    symbol = {'ok': "●", 'bad': "●", 'warn': "▲", 'off': "○"}.get(state, "○")
    color = {'ok': "$ok", 'bad': "$bad", 'warn': "$warn"}.get(state, "$faint")
    return ink((symbol, f"bold {color}"))


# ============================= 进度条 =============================

EIGHTHS = " ▏▎▍▌▋▊▉█"


def level_tone(fraction):
    """占用率对应的语义色: 正常 ok / 偏高 warn / 很高 bad"""
    if fraction >= 0.9:
        return 'bad'
    if fraction >= 0.7:
        return 'warn'
    return 'ok'


def level_color(fraction):
    return tone(level_tone(fraction))


def meter(fraction, width=16, color=None):
    """横向进度条, 精度为 1/8 格; 空槽用 $track 底色(Content)"""
    fraction = min(max(fraction, 0.0), 1.0)
    color = color or f"${level_tone(fraction)}"
    total = round(fraction * width * 8)
    full, partial = divmod(total, 8)
    parts = [("█" * full, color)] if full else []
    if partial and full < width:
        parts.append((EIGHTHS[partial], f"{color} on $track"))
        full += 1
    if width - full:
        parts.append((" " * (width - full), "on $track"))
    return ink(*parts)


def segments(fraction, width=10, color=None):
    """分段条: ▮▮▮▯▯ 形式, 用于负载、内存等"""
    fraction = min(max(fraction, 0.0), 1.0)
    color = color or f"${level_tone(fraction)}"
    filled = round(fraction * width)
    if fraction > 0 and filled == 0:
        filled = 1
    return ink(("▮" * filled, color), ("▮" * (width - filled), "$track"))


SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


# ============================= 数值与时间 =============================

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


def short_rate(value):
    """紧凑的速率: 1.2M、340K、12B(图表刻度使用)"""
    value = float(value or 0)
    for unit in ("B", "K", "M", "G"):
        if value < 1000 or unit == "G":
            return f"{value:.0f}{unit}" if value >= 10 or unit == "B" else f"{value:.1f}{unit}"
        value /= 1024
    return f"{value:.1f}G"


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


def parse_time(value):
    """状态文件中的时间(ISO 格式字符串或 datetime) → datetime, 无法解析时返回 None"""
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).strip().replace('Z', '+00:00'))
    except ValueError:
        return None


def seconds_since(moment, now=None):
    """从 moment 到现在的秒数(不小于 0)"""
    if now is None:
        now = datetime.now(moment.tzinfo) if moment.tzinfo else datetime.now()
    return max((now - moment).total_seconds(), 0)


def relative_time(value, now=None):
    """多久之前: 刚刚 / 5 分钟前 / 3 小时前 / 2 天前; 超过 30 天显示日期"""
    moment = parse_time(value)
    if moment is None:
        return str(value or '')
    if now is None:
        now = datetime.now(moment.tzinfo or None) if moment.tzinfo else datetime.now()
    elif moment.tzinfo and not now.tzinfo:
        now = now.replace(tzinfo=timezone.utc)
    seconds = (now - moment).total_seconds()
    if seconds < 60:
        return tr('刚刚')
    if seconds < 3600:
        return tr('{n} 分钟前').format(n=int(seconds // 60))
    if seconds < 86400:
        return tr('{n} 小时前').format(n=int(seconds // 3600))
    if seconds < 86400 * 30:
        return tr('{n} 天前').format(n=int(seconds // 86400))
    return moment.strftime("%Y-%m-%d")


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
TAG_COLORS = {'transport': "#40516A", 'reality': "#007555", 'camouflage': "#0E7490", 'cert': "#9A6A00",
              'cdn': "#C2410C", 'feature': "#7B3FB5", 'added': "#007555", 'removed': "#CF302B"}


def protocol_highlight(protocol):
    """协议的特点标签(如「推荐」), 没有时返回 None"""
    highlight = PROTOCOL_HIGHLIGHTS.get(protocol.key)
    if not highlight:
        return None
    return signal(highlight) if highlight == tr('推荐') else chip(highlight, TAG_COLORS['feature'])


def protocol_tag_list(protocol):
    """协议卡片上的标签: [(文字, 颜色)]: 传输层、是否需要证书、可选 CDN 传输等"""
    from ..core.ports import LISTENER_TRANSPORTS
    tags = []
    transports = LISTENER_TRANSPORTS.get(protocol.listener_type, ('tcp', 'udp'))
    tags.append((TRANSPORT_LABELS.get(tuple(transports), "TCP+UDP"), TAG_COLORS['transport']))
    modes = tuple(protocol.security_modes)
    if 'reality' in modes:
        tags.append((tr('Reality免域名'), TAG_COLORS['reality']))
    if 'camouflage' in modes:
        tags.append((tr('伪装'), TAG_COLORS['camouflage']))
    if modes == ('tls',):
        tags.append((tr('需证书·可自签'), TAG_COLORS['cert']))
    extra = {kind for kinds in (protocol.transports or {}).values() for kind in kinds}
    if extra & {'ws', 'grpc', 'xhttp'}:
        tags.append(("CDN", TAG_COLORS['cdn']))
    return tags


def protocol_tags(protocol):
    return badges(*[chip(label, color) for label, color in protocol_tag_list(protocol)])


def protocol_color(name):
    return color_for(name)
