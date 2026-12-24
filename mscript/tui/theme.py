"""主题与配色: 三套主题、界面角色色, 协议、出站和功能区域的固定颜色, 以及协议和出站的字母代号

颜色分两类:
    角色色  随主题变化: 状态(ok / warn / bad)、焦点(signal)、下载和上传、文字和底色
    分类色  所有主题相同, 用作标签和图标的底色, 上面是白字: 协议、出站、标签、功能区域

界面文字用 textual 的 Content 并以 $变量 引用角色色(切换主题时自动变化);
DataTable、Tree、RichLog 只能使用 Rich 样式, 通过 tone() 取当前主题下的颜色值;
在字符格上绘图的组件通过 palette() 取颜色。
"""

from __future__ import annotations

import re
import zlib

from textual.color import Color
from textual.theme import Theme

from .palette import contrast, mix, nearest256

# 角色色(textual 主题之外的变量):
#   signal / on-signal  信号黄: 选中、焦点、主按钮; 及其上面的文字颜色
#   on-bad              红底上的文字
#   chip-text           中性标签上的文字
#   heading / muted / faint  标题、次要文字、更弱的文字
#   rule / track        分隔线、进度条的空槽
#   ok / warn / bad / info   状态和链接的文字颜色
#   down / up           下载和上传
#   key                 按键
#   choice / on-choice  选中的选项; 及其上面的文字颜色
#   focus               焦点框颜色
#   rail                侧栏底色
#   direct              直连流量
#   out-1 .. out-6      出站(代理组、代理)的颜色
OUT_SLOTS = 6
SEMANTIC = ('signal', 'on-signal', 'on-bad', 'chip-text', 'heading', 'muted', 'faint', 'rule', 'track', 'ok', 'warn',
            'bad', 'info', 'down', 'up', 'key', 'choice', 'on-choice', 'focus', 'rail', 'direct',
            *(f'out-{slot}' for slot in range(1, OUT_SLOTS + 1)))

DARK = {
    'signal': "#FFDA39", 'on-signal': "#101D32", 'on-bad': "#2A0B09", 'chip-text': "#F8F7EE", 'heading': "#F8F7EE",
    'muted': "#A3B2CA", 'faint': "#8A9CB8", 'rule': "#2A4066", 'track': "#24385A",
    'ok': "#2FC48D", 'warn': "#F59E3B", 'bad': "#FF6F67", 'info': "#6FA8FF", 'down': "#6FA8FF", 'up': "#F59E3B",
    'key': "#FFDA39", 'choice': "#155CCA", 'on-choice': "#FFFFFF", 'focus': "#FFDA39",
    'rail': "#0E1A2E", 'direct': "#30A890",
    'out-1': "#1866E0", 'out-2': "#E76624", 'out-3': "#C175FC", 'out-4': "#C13B9F", 'out-5': "#8DC4F5", 'out-6': "#E3B831",
}
DAY = {
    'signal': "#FFDA39", 'on-signal': "#101D32", 'on-bad': "#FFFFFF", 'chip-text': "#101D32", 'heading': "#101D32",
    'muted': "#46566E", 'faint': "#55637A", 'rule': "#D6D2C2", 'track': "#DDD9CA",
    'ok': "#046B4E", 'warn': "#96440A", 'bad': "#B42318", 'info': "#155CCA", 'down': "#155CCA", 'up': "#B04A05",
    'key': "#155CCA", 'choice': "#155CCA", 'on-choice': "#FFFFFF", 'focus': "#101D32",
    'rail': "#ECEADF", 'direct': "#20A594",
    'out-1': "#0056CF", 'out-2': "#DE680F", 'out-3': "#9D6DF9", 'out-4': "#900281", 'out-5': "#3F7FB0", 'out-6': "#7A5C00",
}
CONTRAST = {
    'signal': "#FFDA39", 'on-signal': "#000000", 'on-bad': "#000000", 'chip-text': "#FFFFFF", 'heading': "#FFFFFF",
    'muted': "#D4D4D4", 'faint': "#B4B4B4", 'rule': "#666666", 'track': "#4A4A4A",
    'ok': "#4ADE80", 'warn': "#FFB020", 'bad': "#FF7B7B", 'info': "#7CC4FF", 'down': "#7CC4FF", 'up': "#FFB020",
    'key': "#FFDA39", 'choice': "#7CC4FF", 'on-choice': "#000000", 'focus': "#FFDA39",
    'rail': "#0A0A0A", 'direct': "#3FD0B3",
    'out-1': "#4C8DFF", 'out-2': "#FF8A3D", 'out-3': "#D3A0FF", 'out-4': "#F06AD0", 'out-5': "#A8DCFF", 'out-6': "#FFD23F",
}
# 256 色终端中深色主题的颜色, 都是调色板里的原色
DARK_256 = {
    'signal': "#FFD75F", 'on-signal': "#1C1C1C", 'on-bad': "#1C1C1C", 'chip-text': "#EEEEEE", 'heading': "#EEEEEE",
    'muted': "#B2B2B2", 'faint': "#9E9E9E", 'rule': "#3A3A3A", 'track': "#3A3A3A",
    'ok': "#5FD787", 'warn': "#FFAF5F", 'bad': "#FF8787", 'info': "#87AFFF", 'down': "#87AFFF", 'up': "#FFAF5F",
    'key': "#FFD75F", 'choice': "#005FD7", 'on-choice': "#FFFFFF", 'focus': "#FFD75F",
    'rail': "#1C1C1C", 'direct': "#00AF87",
    'out-1': "#0087FF", 'out-2': "#D75F00", 'out-3': "#AF5FD7", 'out-4': "#D70087", 'out-5': "#87AFD7", 'out-6': "#D7AF00",
}
# 256 色终端中每个出站颜色的四档: 压暗、填充、线条、高亮
OUT_STEPS = {
    0: ("#4e4e4e", "#005faf", "#0087ff", "#5fafff"), 1: ("#4e4e4e", "#af5f00", "#d75f00", "#ff8700"),
    2: ("#4e4e4e", "#875faf", "#af5fd7", "#d787ff"), 3: ("#4e4e4e", "#87005f", "#d70087", "#ff5faf"),
    4: ("#4e4e4e", "#5f87af", "#87afd7", "#afd7ff"), 5: ("#4e4e4e", "#af8700", "#d7af00", "#ffd75f"),
    'direct': ("#4e4e4e", "#008787", "#00af87", "#00d7af"), None: ("#444444", "#626262", "#949494", "#bcbcbc"),
    'bad': ("#4e4e4e", "#870000", "#ff8787", "#ffafaf"),
}


def widget_variables(colors, panel, surface, background):
    """textual 内置组件使用的变量: 光标和焦点用信号黄, 分隔线和滚动条用 rule"""
    return {
        'block-cursor-background': panel, 'block-cursor-foreground': colors['heading'],
        'block-cursor-text-style': "bold", 'block-cursor-blurred-background': panel,
        'block-cursor-blurred-foreground': colors['heading'], 'block-cursor-blurred-text-style': "none",
        'block-hover-background': panel, 'border': colors['focus'], 'border-blurred': colors['rule'],
        'input-cursor-background': colors['signal'], 'input-cursor-foreground': colors['on-signal'],
        'input-selection-background': colors['signal'] + "55", 'footer-background': background,
        'footer-key-foreground': colors['key'],
        'footer-key-background': background, 'footer-description-foreground': colors['muted'],
        'footer-description-background': background, 'footer-item-background': background,
        'scrollbar': colors['rule'], 'scrollbar-hover': colors['faint'], 'scrollbar-active': colors['signal'],
        'scrollbar-background': surface, 'scrollbar-background-hover': surface,
        'scrollbar-background-active': surface, 'scrollbar-corner-color': surface,
        'button-focus-text-style': "bold", 'link-color': colors['info'],
    }


def _theme(name, colors, background, surface, panel, foreground, dark=True):
    return Theme(name=name, primary=colors['info'], secondary=colors['muted'],
                 accent=colors['signal'] if dark else colors['info'], warning=colors['warn'], error=colors['bad'],
                 success=colors['ok'], foreground=foreground, background=background, surface=surface, panel=panel,
                 dark=dark, variables={**colors, **widget_variables(colors, panel, surface, background)})


MSCRIPT_THEME = _theme("mscript", DARK, "#0B1526", "#101D32", "#182B48", "#E6E7E1")
DAY_THEME = _theme("mscript-day", DAY, "#F8F7EE", "#FFFFFF", "#ECEADF", "#22304A", dark=False)
CONTRAST_THEME = _theme("mscript-contrast", CONTRAST, "#000000", "#121212", "#2C2C2C", "#FFFFFF")
THEMES = (MSCRIPT_THEME, DAY_THEME, CONTRAST_THEME)
DEFAULT_THEME = MSCRIPT_THEME.name
_MSCRIPT_256 = _theme("mscript", DARK_256, "#121212", "#1C1C1C", "#303030", "#D0D0D0")
# 256 色中最接近的颜色对比度不够时改用的颜色
ADJUST_256 = {'mscript-day': {'warn': "#875F00"}}


def _nearest(value):
    text = str(value)
    return nearest256(text[:7]) + text[7:] if re.fullmatch(r'#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?', text) else value


def theme_256(theme):
    """主题在 256 色终端中的版本: 每个颜色都换成调色板中的颜色"""
    if theme.name == MSCRIPT_THEME.name:
        return _MSCRIPT_256
    adjust = ADJUST_256.get(theme.name, {})
    return Theme(name=theme.name, primary=_nearest(theme.primary), secondary=_nearest(theme.secondary),
                 accent=_nearest(theme.accent), warning=adjust.get('warn') or _nearest(theme.warning), error=_nearest(theme.error),
                 success=_nearest(theme.success), foreground=_nearest(theme.foreground),
                 background=_nearest(theme.background), surface=_nearest(theme.surface), panel=_nearest(theme.panel),
                 dark=theme.dark, variables={**{key: _nearest(value) for key, value in theme.variables.items()}, **adjust})


def _hex(value):
    try:
        return Color.parse(value).hex6
    except Exception:
        return None


def derived_variables(variables):
    """其它主题(textual 内置主题)没有定义的角色色, 按主题的基本颜色推算"""
    background = Color.parse(variables.get('background', "#000000"))
    foreground = Color.parse(variables.get('foreground', "#FFFFFF"))
    accent = Color.parse(variables.get('accent', "#FFDA39"))
    surface = Color.parse(variables.get('surface', "#181818"))
    panel = Color.parse(variables.get('panel', variables.get('surface', "#202020")))
    dark = background.brightness < 0.5
    base = DARK if dark else DAY
    bad = Color.parse(_hex(variables.get('error', base['bad'])))
    return {
        'signal': accent.hex6, 'on-signal': accent.get_contrast_text(1.0).hex6,
        'on-bad': bad.get_contrast_text(1.0).hex6, 'chip-text': foreground.hex6,
        'heading': foreground.hex6, 'muted': background.blend(foreground, 0.68).hex6,
        'faint': background.blend(foreground, 0.58).hex6,
        'rule': background.blend(foreground, 0.2).hex6,
        'track': panel.blend(foreground, 0.12).hex6,
        'ok': _hex(variables.get('success', base['ok'])), 'warn': _hex(variables.get('warning', base['warn'])),
        'bad': bad.hex6, 'info': _hex(variables.get('primary', base['info'])),
        **{name: base[name] for name in ('down', 'up', 'choice', 'on-choice', 'direct')}, 'key': accent.hex6,
        'focus': accent.hex6, 'rail': background.blend(surface, 0.5).hex6,
        **{f'out-{slot}': base[f'out-{slot}'] for slot in range(1, OUT_SLOTS + 1)},
    }


def complete_variables(variables):
    """补全角色色(主题已定义的保持不变)"""
    missing = [name for name in SEMANTIC if name not in variables]
    if missing:
        derived = derived_variables(variables)
        variables = {**variables, **{name: derived[name] for name in missing}}
    return variables


def _active_app():
    try:
        from textual._context import active_app
        return active_app.get()
    except (ImportError, LookupError):
        return None


def tone(name):
    """当前主题下角色色或 textual 颜色变量的值(#RRGGBB), 给只能使用 Rich 样式的组件用"""
    value = getattr(_active_app(), 'theme_variables', {}).get(name)
    if value is None:
        value = DARK.get(name) or getattr(MSCRIPT_THEME, name.replace('-', '_'), None) or "#FFFFFF"
    return _hex(value) or value


# ============================= 分类色 =============================

BLUE, RED, GREEN, PURPLE, ORANGE = "#155CCA", "#CF302B", "#007555", "#7B3FB5", "#C2410C"
TEAL, AMBER, PINK, OLIVE, BROWN, SLATE = "#0E7490", "#9A6A00", "#BE185D", "#4D7C0F", "#8B5E34", "#40516A"
# 没有固定颜色的名称按内容从中选一种; 不含表示拦截和直连的红色、绿色
CATEGORY = (BLUE, PURPLE, ORANGE, TEAL, AMBER, PINK, OLIVE, BROWN)
# 协议: 键 → (代号, 颜色)
PROTOCOLS = {
    'anytls': ("AT", PURPLE), 'vless': ("VL", BLUE), 'mieru': ("MI", OLIVE), 'tuic': ("TU", TEAL), 'hysteria2': ("HY", ORANGE),
    'trojan': ("TJ", RED), 'vless-encryption': ("VE", BROWN), 'shadowsocks': ("SS", GREEN), 'vmess': ("VM", PINK),
    'snell': ("SN", AMBER), 'sudoku': ("SD", "#0F766E"), 'shadowquic': ("SQ", "#9F1239"), 'trusttunnel': ("TT", "#3F4FA8"),
}
# 标签的颜色
TAGS = {'transport': SLATE, 'reality': GREEN, 'camouflage': TEAL, 'cert': AMBER, 'cdn': ORANGE, 'feature': PURPLE,
        'security': PURPLE}
# 功能区域的颜色: 侧栏的编号、页面和模块的图标
AREAS = {
    'home': BLUE, 'connections': TEAL, 'overview': RED, 'firewall': ORANGE, 'modules': PURPLE, 'logs': AMBER, 'service': GREEN,
    'profiles': PURPLE, 'nodes': BLUE, 'routes': RED, 'groups': TEAL, 'settings': ORANGE, 'subscription': GREEN, 'preview': AMBER,
}


# 256 色终端中的分类色; 没有列出的使用调色板中最接近的颜色
FILLS_256 = {ORANGE: "#af5f00", RED: "#d70000", BROWN: "#875f5f", SLATE: "#4e4e4e"}


def fill_256(color):
    return FILLS_256.get(color.upper()) or nearest256(color.lower())


def fill(color):
    """分类色在当前终端中的颜色"""
    return fill_256(color) if getattr(_active_app(), 'color_depth', '') == '256' else color


# ============================= 出站的颜色 =============================

# 内置出站: 名称 → 代号
BUILTINS = {'DIRECT': "DR", 'REJECT': "RJ", 'REJECT-DROP': "RD", 'PASS': "PS", 'PASS-RULE': "PR", 'COMPATIBLE': "CP"}
BLOCKED = ('REJECT', 'REJECT-DROP')
# 标签底色: 前 6 种对应出站的颜色编号, 后面的给第 7 个起的出站
OUT_CHIPS = (BLUE, ORANGE, PURPLE, "#A3297F", "#2B6CA3", AMBER, TEAL, PINK, OLIVE, BROWN)
_order = {}         # 登记的出站 → 第几个


def set_outbounds(names):
    """登记出站名称: 按给出的顺序依次使用 6 种颜色, 同一个名称的颜色在整个界面中相同; 第 7 个起图形用中性色"""
    _order.clear()
    for name in names:
        if name not in BUILTINS:
            _order.setdefault(name, len(_order))


def outbound_names(session):
    """出站名称的登记顺序: 先是规则用到的(按出现顺序), 然后是其余的代理组和代理"""
    from ..core import routing
    summaries, _ = routing.summarize(session)
    return [item.name for item in summaries] + list(session.names('proxy-groups')) + list(session.names('proxies'))


def slot_of(name):
    """出站的颜色编号: 0-5 / 'direct' 直连 / 'bad' 拦截 / None 中性(没有登记的)"""
    if name in BLOCKED:
        return 'bad'
    index = _order.get(name, OUT_SLOTS)
    return 'direct' if name == 'DIRECT' else index if index < OUT_SLOTS else None


class Palette:
    """一个主题下绘图用的颜色; 属性与角色色同名(连字符换成下划线), 另有 base / card / raised / text 四个底色和正文色"""

    def __init__(self, variables, dark=True, steps=False):
        for name in SEMANTIC:
            setattr(self, name.replace('-', '_'), _hex(variables[name]).lower())
        self.base, self.card, self.raised, self.text = (
            _hex(variables[name]).lower() for name in ('background', 'surface', 'panel', 'foreground'))
        self.dark = dark
        self.steps = steps          # 256 色终端: 出站颜色只用固定的几档, 不现场混合

    def mix(self, start, end, fraction):
        color = mix(start, end, fraction)
        return nearest256(color) if self.steps else color

    def out(self, slot):
        """出站颜色(图例、线条)"""
        if slot == 'bad':
            return self.bad
        if slot == 'rest':
            return self.mix(self.card, self.muted, .4)
        if self.steps:
            return OUT_STEPS[slot][2]
        return self.muted if slot is None else self.direct if slot == 'direct' else getattr(self, f'out_{slot + 1}')

    def shade(self, slot, strength, ground=None):
        """出站颜色以 strength(0 到 1)的浓度画在底色上"""
        if slot == 'rest':
            return self.mix(ground or self.card, self.muted, strength * .5)
        if self.steps:
            return OUT_STEPS[slot][0 if strength < .3 else 1 if strength < .6 else 2 if strength < .95 else 3]
        return mix(ground or self.card, self.out(slot), strength)

    def tag(self, color):
        """分类色作为底色"""
        return fill_256(color) if self.steps else color.lower()

    def bright(self, color):
        """分类色用作线条和趋势图: 在底色上更醒目的版本"""
        return self.mix(color, "#ffffff" if self.dark else "#000000", .34 if self.dark else .1)

    def speed(self, delay):
        """延迟(毫秒)的颜色: 快、一般、慢或测速失败"""
        return self.muted if delay is None else self.bad if delay <= 0 or delay >= 500 else self.warn if delay >= 200 else self.ok

    def level(self, fraction):
        """占用率的颜色"""
        return self.bad if fraction >= .92 else self.warn if fraction >= .75 else self.ok

    def light(self, color, amount):
        """线条上移动的光点"""
        if self.steps:
            return self.heading if amount > .4 else color
        return mix(color, "#ffffff" if self.dark else self.heading, amount)


def palette(app):
    """当前主题的 Palette"""
    variables = getattr(app, 'theme_variables', None) or complete_variables(
        {**MSCRIPT_THEME.to_color_system().generate(), **MSCRIPT_THEME.variables})
    cached = getattr(app, '_palette', None)
    if cached is None or cached[0] is not variables:
        steps = getattr(app, 'color_depth', 'truecolor') == '256'
        cached = (variables, Palette(variables, app.current_theme.dark if app else True, steps))
        if app is not None:
            app._palette = cached
    return cached[1]


# ============================= 代号与颜色 =============================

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
    lowered = {'ss': 'shadowsocks', 'hysteria': 'hysteria2'}.get(lowered, lowered)
    if lowered in PROTOCOLS:
        return lowered
    return _protocol_names().get(lowered)


def code_for(name):
    """名称的两字母代号: 协议使用固定代号, 其它名称取单词首字母或前两个字符"""
    key = protocol_key(name)
    if key:
        return PROTOCOLS[key][0]
    if name in BUILTINS:
        return BUILTINS[name]
    text = str(name).strip()
    words = [word for word in re.split(r'[\s\-_./·]+', text) if word]
    if len(words) >= 2 and words[0][:1].isascii() and words[1][:1].isascii():
        return (words[0][0] + words[1][0]).upper()
    if text[:1] and not text[:1].isascii():
        return text[:1]
    return text[:2].upper() or "?"


def color_for(name):
    """名称对应的标签底色: 协议和出站使用固定的颜色, 其它名称每次得到同一种颜色"""
    slot = slot_of(name)
    if slot in ('bad', 'direct'):
        return RED if slot == 'bad' else GREEN
    key = protocol_key(name)
    if key:
        return PROTOCOLS[key][1]
    if name in _order:
        return OUT_CHIPS[_order[name] % len(OUT_CHIPS)]
    return SLATE if name in BUILTINS else CATEGORY[zlib.crc32(str(name).encode('utf-8')) % len(CATEGORY)]


def ink_on(fill):
    """填充色上的文字颜色: 在标题色、深色和浅色中取对比度最高的"""
    return max(("#FFFFFF", "#101010"), key=lambda ink: contrast(fill, ink))
