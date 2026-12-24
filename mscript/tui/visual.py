"""界面的视觉元素: 主题偏好、Logo、色块与标签、趋势图、数值与时间格式化、YAML 和差异着色、协议标签

返回 Content 的函数使用 $变量 引用语义色(切换主题时自动变化); 名称以 _text 结尾的函数返回 Rich Text,
给 DataTable、Tree 等只能使用 Rich 样式的组件使用。
"""

from __future__ import annotations

from mscript.i18n import tr

import re
from datetime import datetime, timezone

from rich.text import Text
from textual.content import Content

from ..core import yamlio
from ..core.errors import ConfigError
from .palette import mix as blend  # noqa: F401
from .theme import DEFAULT_THEME, TAGS, code_for, color_for, fill, ink_on, tone  # noqa: F401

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
    """标签(Content): color 是分类色, 不给出时为中性底色"""
    if color:
        color = fill(color)
    style = f"{ink_on(color)} on {color}" if color else "$chip-text on $rule"
    return ink((f" {label} ", f"{'bold ' if bold else ''}{style}"))


def chip_text(label, color=None):
    """标签(Rich Text)"""
    text = Text()
    ground = fill(color) if color else tone('rule')
    text.append(f" {label} ", style=f"bold {ink_on(ground) if color else tone('chip-text')} on {ground}")
    return text


def code_chip(name):
    """名称的代号标签, 如协议 VL、出站 AI(Content)"""
    return chip(code_for(name), color_for(name))


def code_chip_text(name):
    return chip_text(code_for(name), color_for(name))


def signal(label):
    """信号黄标签: 推荐项、需要操作的地方"""
    return ink((f" {label} ", "bold $on-signal on $signal"))


def badges(*labels):
    parts = []
    for index, label in enumerate(labels):
        if index:
            parts.append(" ")
        parts.append(label if isinstance(label, Content) else chip(label))
    return ink(*parts)


# ============================= 动画和趋势 =============================

SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
SPARK = "▁▂▃▄▅▆▇█"


def sparkline(values, width, color="$muted"):
    """一行的趋势图(Content), 右端是最新的值"""
    values = [max(float(value or 0), 0.0) for value in list(values)[-width:]]
    values = [0.0] * (width - len(values)) + values
    peak = max(values, default=0)
    if peak <= 0:
        return ink(("▁" * width, "$track"))
    return ink(("".join(SPARK[round(value / peak * (len(SPARK) - 1))] for value in values), color))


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
    """带单位的大小, 最多三位有效数字左右, 如 1.5 KiB、468 KiB、0.9 MiB"""
    value = float(value or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 999.5 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" or value >= 99.95 else f"{value:.1f} {unit}"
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


def clock_text(seconds):
    """紧凑的时长, 如 2:40、1:02:03; 一天以上按天和小时"""
    seconds = int(seconds or 0)
    if seconds >= 86400:
        return human_duration(seconds)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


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


# ============================= YAML 和差异 =============================

_YAML_KEY = re.compile(r'^(\s*(?:- )*)([^\s:#][^:]*?)(:)(?=\s|$)')
_YAML_NUMBER = re.compile(r'^-?\d+(?:\.\d+)?$')


def _yaml_value(value):
    """YAML 内容的颜色: 开关、数字、文字"""
    word = value.strip().strip('"\'')
    if word in ('true', 'false', 'null', '~'):
        return tone('ok' if word == 'true' else 'bad' if word == 'false' else 'faint')
    return tone('up') if _YAML_NUMBER.match(word) else tone('heading')


def yaml_text(text):
    """YAML 着色: 键、文字、数字、开关和注释用不同颜色(Rich Text)"""
    result = Text()
    for index, line in enumerate(text.rstrip("\n").split("\n")):
        if index:
            result.append("\n")
        match = _YAML_KEY.match(line)
        if line.lstrip().startswith('#'):
            result.append(line, style=tone('faint'))
        elif match:
            result.append(match.group(1), style=tone('faint'))
            result.append(match.group(2), style=tone('info'))
            result.append(match.group(3), style=tone('faint'))
            result.append(line[match.end():], style=_yaml_value(line[match.end():]))
        else:
            head = len(line) - len(line.lstrip(' -'))
            result.append(line[:head], style=tone('faint'))
            result.append(line[head:], style=_yaml_value(line[head:]))
    return result


def diff_text(diff):
    """差异着色: 新增、删除的行用状态色, 其余为暗色(Rich Text)"""
    result = Text()
    for index, line in enumerate(diff.rstrip("\n").split("\n")):
        color = 'faint' if line.startswith(('+++', '---', '@@')) else 'ok' if line.startswith('+') else 'bad' if line.startswith('-') else 'muted'
        result.append(("\n" if index else "") + line, style=tone(color))
    return result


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
    return signal(highlight) if highlight == tr('推荐') else chip(highlight, TAGS['feature'])


def protocol_tag_list(protocol):
    """协议的标签: [(文字, 颜色)]: 传输层、是否需要证书、可选 CDN 传输等"""
    from ..core.ports import LISTENER_TRANSPORTS
    tags = []
    transports = LISTENER_TRANSPORTS.get(protocol.listener_type, ('tcp', 'udp'))
    tags.append((TRANSPORT_LABELS.get(tuple(transports), "TCP+UDP"), TAGS['transport']))
    modes = tuple(protocol.security_modes)
    if 'reality' in modes:
        tags.append((tr('Reality免域名'), TAGS['reality']))
    if 'camouflage' in modes:
        tags.append((tr('伪装'), TAGS['camouflage']))
    if modes == ('tls',):
        tags.append((tr('需证书·可自签'), TAGS['cert']))
    extra = {kind for kinds in (protocol.transports or {}).values() for kind in kinds}
    if extra & {'ws', 'grpc', 'xhttp'}:
        tags.append(("CDN", TAGS['cdn']))
    return tags


def protocol_tags(protocol):
    return badges(*[chip(label, color) for label, color in protocol_tag_list(protocol)])
