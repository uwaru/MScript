"""用日常语言说明两份配置之间改了什么"""

from __future__ import annotations

from mscript.i18n import tr

import difflib

from rich.cells import cell_len

from ..core import rules, yamlio
from ..core.options import label_of
from ..core.protocols import detect
from .cells import BOLD
from .panels import ActionPanel
from .ruletext import describe, set_label

# 一组带名称的条目: 配置键 → 说法
NAMED = {'listeners': tr('入站'), 'proxies': tr('线路'), 'proxy-groups': tr('代理组')}
MAPPED = {'proxy-providers': tr('代理集合'), 'rule-providers': tr('规则集合'), 'sub-rules': tr('子规则')}
SINGLE = {'mode': tr('运行模式'), 'log-level': tr('日志等级'), 'ipv6': "IPv6", 'external-controller': tr('实时数据的地址'),
          'allow-lan': tr('允许局域网连接'), 'mixed-port': tr('本地代理端口'), 'dns': "DNS", 'tun': "TUN", 'sniffer': tr('嗅探'),
          'tunnels': tr('端口转发'), 'ntp': tr('时间同步'), 'tls': tr('证书'), 'experimental': tr('实验功能'), 'profile': tr('缓存')}
HIDDEN = {'secret': tr('实时数据的密钥')}


def _load(text):
    data = yamlio.to_plain(yamlio.loads(text)) if text.strip() else {}
    return data if isinstance(data, dict) else {}


def _listener_label(item):
    """入站的说法: 代理协议是节点, 其它是入站"""
    return tr('节点') if detect(item) else NAMED['listeners']


def rule_sentence(line):
    try:
        rule = rules.parse(line)
    except ValueError:
        return line
    return f"{describe(rule)} → {rule.target}"


def _entries(value):
    """条目名称 → 内容"""
    if isinstance(value, dict):
        return value
    return {str(item.get('name')): item for item in value or [] if isinstance(item, dict)}


def explain(before, after):
    """[(符号, 说明)], 符号为 '+' 新增 / '-' 删除 / '~' 修改

    Args:
        before / after: 两份 config.yaml 的内容(文本)
    """
    old, new = _load(before), _load(after)
    result = []
    for key, label in {**NAMED, **MAPPED}.items():
        first, second = _entries(old.get(key)), _entries(new.get(key))
        if key == 'rule-providers':
            title = lambda name: f"{label} {set_label(name)}"
        elif key == 'listeners':
            title = lambda name: f"{_listener_label(second.get(name) or first.get(name))} {name}"
        else:
            title = lambda name: f"{label} {name}"
        result += [('+', title(name)) for name in second if name not in first]
        result += [('-', title(name)) for name in first if name not in second]
        result += [('~', title(name)) for name in second if name in first and first[name] != second[name]]
    first, second = [str(line) for line in old.get('rules') or []], [str(line) for line in new.get('rules') or []]
    added, removed = [], []
    for tag, start, end, start2, end2 in difflib.SequenceMatcher(None, first, second, autojunk=False).get_opcodes():
        if tag != 'equal':
            removed += first[start:end]
            added += second[start2:end2]
    moved = [line for line in added if line in removed]
    result += [('+', f"{tr('规则')} {rule_sentence(line)}") for line in added if line not in moved]
    result += [('-', f"{tr('规则')} {rule_sentence(line)}") for line in removed if line not in moved]
    result += [('~', tr('规则 {text} 换了位置').format(text=rule_sentence(line))) for line in moved]
    known = {*NAMED, *MAPPED, 'rules'}
    for key in dict.fromkeys([*old, *new]):
        if key in known or old.get(key) == new.get(key):
            continue
        label = SINGLE.get(key) or HIDDEN.get(key) or label_of((key,))
        one, two = old.get(key), new.get(key)
        simple = key not in HIDDEN and all(value is None or isinstance(value, (str, int, bool, float)) for value in (one, two))
        if two is None:
            result.append(('-', label))
        elif simple:
            result.append(('~' if one is not None else '+', f"{label}: {tr('未设置') if one is None else one} → {two}"))
        else:
            result.append(('~' if one is not None else '+', label))
    return result


class ChangesPanel(ActionPanel):
    """修改清单"""

    def __init__(self, title=tr('改了什么'), empty=tr('内容相同, 没有区别'), **kwargs):
        super().__init__(**kwargs)
        self.title, self.empty, self.items = title, empty, None

    def show(self, items):
        self.items = items
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        width = canvas.width
        canvas.text(1, 0, self.title, colors.heading, flags=BOLD)
        if self.items is None:
            return
        if not self.items:
            canvas.text(1, 2, self.empty, colors.muted)
            return
        canvas.right(width - 1, 0, tr('共 {n} 处').format(n=len(self.items)), colors.faint)
        size = max(cell_len(text) for text in (tr('新增'), tr('删除'), tr('修改'), tr('跳过'), tr('注意'))) + 1
        row = 2
        for index, (sign, text) in enumerate(self.items):
            left = len(self.items) - index
            if row >= canvas.height - 1 and left > 1:
                canvas.text(1, row, tr('还有 {n} 处, 右边是完整的差异').format(n=left), colors.muted)
                return
            label, tint = {'+': (tr('新增'), colors.ok), '-': (tr('删除'), colors.bad), '=': (tr('跳过'), colors.faint),
                           '!': (tr('注意'), colors.warn)}.get(sign, (tr('修改'), colors.info))
            canvas.text(1, row, label, tint, flags=BOLD)
            row = canvas.paragraph(2 + size, row, width - size - 3, text, colors.text, limit=3)
