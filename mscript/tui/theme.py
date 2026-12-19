"""主题与配色: MScript 的三套主题、界面语义色, 以及协议和出站的固定颜色与字母代号

界面文字用 textual 的 Content 并以 $变量 引用语义色(切换主题时自动变化);
DataTable、Tree、RichLog 只能使用 Rich 样式, 通过 tone() 取当前主题下的颜色值。
"""

from __future__ import annotations

import re
import zlib

from textual.color import Color
from textual.theme import Theme

# 语义色(textual 主题之外的变量):
#   signal / on-signal  信号黄: 选中、焦点、需要操作的提示; 及其上面的文字颜色
#   chip-text           分类色块上的文字
#   heading / muted / faint  标题、次要文字、更弱的文字
#   rule / track        分隔线、进度条的空槽
#   ok / warn / bad / info   状态文字颜色
#   focus               焦点框颜色
SEMANTIC = ('signal', 'on-signal', 'chip-text', 'heading', 'muted', 'faint', 'rule', 'track', 'ok', 'warn', 'bad',
            'info', 'focus')

DARK = {
    'signal': "#FFDA39", 'on-signal': "#101D32", 'chip-text': "#FFFFFF", 'heading': "#F8F7EE",
    'muted': "#93A3BC", 'faint': "#5C6E8A", 'rule': "#24385A", 'track': "#1C2E4C",
    'ok': "#2FC48D", 'warn': "#F59E3B", 'bad': "#F0524A", 'info': "#6FA8FF", 'focus': "#FFDA39",
}
DAY = {
    'signal': "#FFDA39", 'on-signal': "#101D32", 'chip-text': "#FFFFFF", 'heading': "#101D32",
    'muted': "#4A5B74", 'faint': "#8A97AA", 'rule': "#D6D2C2", 'track': "#E4E1D4",
    'ok': "#047857", 'warn': "#B45309", 'bad': "#B42318", 'info': "#155CCA", 'focus': "#101D32",
}
CONTRAST = {
    'signal': "#FFDA39", 'on-signal': "#000000", 'chip-text': "#FFFFFF", 'heading': "#FFFFFF",
    'muted': "#D4D4D4", 'faint': "#A3A3A3", 'rule': "#8A8A8A", 'track': "#333333",
    'ok': "#4ADE80", 'warn': "#FFB020", 'bad': "#FF6B6B", 'info': "#7CC4FF", 'focus': "#FFDA39",
}



def widget_variables(colors, panel, surface):
    """textual 内置组件使用的变量: 光标和焦点用信号黄, 分隔线和滚动条用 rule"""
    return {
        'block-cursor-background': colors['signal'], 'block-cursor-foreground': colors['on-signal'],
        'block-cursor-text-style': "bold", 'block-cursor-blurred-background': panel,
        'block-cursor-blurred-foreground': colors['heading'], 'block-cursor-blurred-text-style': "none",
        'block-hover-background': colors['rule'], 'border': colors['focus'], 'border-blurred': colors['rule'],
        'input-cursor-background': colors['signal'], 'input-cursor-foreground': colors['on-signal'],
        'input-selection-background': colors['signal'] + "55", 'footer-background': surface,
        'footer-key-foreground': colors['signal'] if colors['focus'] == colors['signal'] else colors['info'],
        'footer-key-background': surface, 'footer-description-foreground': colors['muted'],
        'footer-description-background': surface, 'footer-item-background': surface,
        'scrollbar': colors['rule'], 'scrollbar-hover': colors['faint'], 'scrollbar-active': colors['signal'],
        'scrollbar-background': surface, 'scrollbar-background-hover': surface,
        'scrollbar-background-active': surface, 'scrollbar-corner-color': surface,
        'button-focus-text-style': "bold", 'link-color': colors['info'],
    }


MSCRIPT_THEME = Theme(
    name="mscript", primary="#4F8EF7", secondary="#8FA3BF", accent="#FFDA39", warning="#F59E3B",
    error="#F0524A", success="#2FC48D", foreground="#F8F7EE", background="#0B1526", surface="#101D32",
    panel="#182B48", dark=True, variables={**DARK, **widget_variables(DARK, "#182B48", "#101D32")},
)
DAY_THEME = Theme(
    name="mscript-day", primary="#155CCA", secondary="#40516A", accent="#155CCA", warning="#B45309",
    error="#B42318", success="#047857", foreground="#101D32", background="#F8F7EE", surface="#FFFFFF",
    panel="#ECEADF", dark=False, variables={**DAY, **widget_variables(DAY, "#E2DFD2", "#FFFFFF")},
)
CONTRAST_THEME = Theme(
    name="mscript-contrast", primary="#FFDA39", secondary="#D4D4D4", accent="#FFDA39", warning="#FFB020",
    error="#FF6B6B", success="#4ADE80", foreground="#FFFFFF", background="#000000", surface="#0A0A0A",
    panel="#1F1F1F", dark=True, variables={**CONTRAST, **widget_variables(CONTRAST, "#333333", "#0A0A0A")},
)
THEMES = (MSCRIPT_THEME, DAY_THEME, CONTRAST_THEME)
DEFAULT_THEME = MSCRIPT_THEME.name


def _hex(value):
    try:
        return Color.parse(value).hex6
    except Exception:
        return None


def derived_variables(variables):
    """其它主题(textual 内置主题)没有定义的语义色, 按主题的基本颜色推算"""
    background = Color.parse(variables.get('background', "#000000"))
    foreground = Color.parse(variables.get('foreground', "#FFFFFF"))
    accent = Color.parse(variables.get('accent', "#FFDA39"))
    panel = Color.parse(variables.get('panel', variables.get('surface', "#202020")))
    dark = background.brightness < 0.5
    return {
        'signal': accent.hex6, 'on-signal': accent.get_contrast_text(1.0).hex6, 'chip-text': "#FFFFFF",
        'heading': foreground.hex6, 'muted': background.blend(foreground, 0.62).hex6,
        'faint': background.blend(foreground, 0.4).hex6,
        'rule': background.blend(foreground, 0.16 if dark else 0.2).hex6,
        'track': panel.blend(foreground, 0.08).hex6,
        'ok': _hex(variables.get('success', "#2FC48D")), 'warn': _hex(variables.get('warning', "#F59E3B")),
        'bad': _hex(variables.get('error', "#F0524A")), 'info': _hex(variables.get('primary', "#4F8EF7")),
        'focus': accent.hex6,
    }


def complete_variables(variables):
    """补全语义色(主题已定义的保持不变)"""
    missing = [name for name in SEMANTIC if name not in variables]
    if missing:
        derived = derived_variables(variables)
        variables = {**variables, **{name: derived[name] for name in missing}}
    return variables


def tone(name):
    """当前主题下语义色或 textual 颜色变量的值(#RRGGBB), 给只能使用 Rich 样式的组件用"""
    try:
        from textual._context import active_app
        value = active_app.get().theme_variables.get(name)
    except (LookupError, AttributeError):
        value = None
    if value is None:
        value = DARK.get(name) or getattr(MSCRIPT_THEME, name.replace('-', '_'), None) or "#FFFFFF"
    return _hex(value) or value


# ============================= 分类色与代号 =============================

CATEGORY = ("#155CCA", "#CF302B", "#007555", "#7B3FB5", "#C2410C", "#0E7490", "#9A6A00", "#BE185D", "#4D7C0F",
            "#8B5E34")

# 协议: 键 → (代号, 颜色)
PROTOCOLS = {
    'anytls': ("AT", "#7B3FB5"), 'vless': ("VL", "#155CCA"), 'mieru': ("MI", "#4D7C0F"),
    'tuic': ("TU", "#0E7490"), 'hysteria2': ("HY", "#C2410C"), 'trojan': ("TJ", "#CF302B"),
    'vless-encryption': ("VE", "#8B5E34"), 'shadowsocks': ("SS", "#007555"), 'vmess': ("VM", "#BE185D"),
    'snell': ("SN", "#9A6A00"), 'sudoku': ("SD", "#0F766E"), 'shadowquic': ("SQ", "#9F1239"),
    'trusttunnel': ("TT", "#3F4FA8"),
}
# 内置出站: 名称 → (代号, 颜色)
BUILTINS = {
    'DIRECT': ("DR", "#007555"), 'REJECT': ("RJ", "#CF302B"), 'REJECT-DROP': ("RD", "#CF302B"),
    'PASS': ("PS", "#5C6E8A"), 'COMPATIBLE': ("CP", "#5C6E8A"),
}
_PROTOCOL_NAMES = {}


def _protocol_names():
    if not _PROTOCOL_NAMES:
        from ..core import protocols
        for protocol in protocols.PROTOCOLS:
            _PROTOCOL_NAMES[protocol.name.lower()] = protocol.key
    return _PROTOCOL_NAMES


def protocol_key(name):
    """协议键或显示名称(如 Hysteria2) → 协议键; 不是已知协议时返回 None"""
    lowered = str(name).lower()
    if lowered in PROTOCOLS:
        return lowered
    return _protocol_names().get(lowered)


def code_for(name):
    """名称的两字母代号: 协议使用固定代号, 其它名称取单词首字母或前两个字符"""
    key = protocol_key(name)
    if key:
        return PROTOCOLS[key][0]
    if name in BUILTINS:
        return BUILTINS[name][0]
    text = str(name).strip()
    words = [word for word in re.split(r'[\s\-_./·]+', text) if word]
    if len(words) >= 2 and words[0][:1].isascii() and words[1][:1].isascii():
        return (words[0][0] + words[1][0]).upper()
    if text[:1] and not text[:1].isascii():
        return text[:1]
    return text[:2].upper() or "?"


def color_for(name):
    """名称对应的固定填充色(同一个名称每次相同)"""
    key = protocol_key(name)
    if key:
        return PROTOCOLS[key][1]
    if name in BUILTINS:
        return BUILTINS[name][1]
    return CATEGORY[zlib.crc32(str(name).encode('utf-8')) % len(CATEGORY)]


def ink_for(name):
    """名称对应颜色的文字版本: 在当前主题背景上可读"""
    fill = Color.parse(color_for(name))
    background = Color.parse(tone('background'))
    if background.brightness < 0.5:
        return fill.blend(Color.parse("#FFFFFF"), 0.38).hex6
    return fill.blend(Color.parse("#000000"), 0.1).hex6
