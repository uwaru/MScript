"""防火墙页面的组件: 外面的连接经过防火墙到达各个端口的图, 以及选中端口的说明"""

from __future__ import annotations

from mscript.i18n import tr

import time
from dataclasses import dataclass
from typing import Optional

from rich.cells import cell_len
from textual.binding import Binding
from textual.message import Message

from ..core.firewall import CLOSED, INTERNAL_REASONS, LIMITED, OPEN, Internal, Need, PortRule
from .cells import BOLD, clip, ease
from .panels import ActionPanel
from .theme import AMBER, GREEN, ORANGE, RED, SLATE, code_for, color_for

GLIDE = 0.25
KINDS = {'ufw': "ufw", 'firewalld': "firewalld", 'iptables': "iptables", 'nftables': "nftables"}
GROUPS = (('need', tr('要放行的端口')), ('other', tr('放行了但没用到')), ('internal', tr('只给本机用, 不能放行')))
INTERNAL_NAMES = {'controller': tr('mihomo 管理端口'), 'proxy': tr('本地代理'), 'dns': "DNS"}


@dataclass
class Entry:
    """图中的一行

    Attributes:
        kind: 'need' / 'other' / 'internal'
        state: 从外面能不能访问, 见 FirewallInfo.state()
        owner: 正在使用这个端口的程序
    """
    kind: str
    port: str
    title: str
    code: str
    color: str
    state: str
    need: Optional[Need] = None
    rule: Optional[PortRule] = None
    internal: Optional[Internal] = None
    owner: str = ''


def entries(state, owners=None):
    """FirewallState → [Entry]"""
    owners, result = owners or {}, []
    for item in state.ports:
        need = item.need
        title, code, color = {
            'subscription': (tr('订阅服务器'), "⇪", GREEN), 'acme': (tr('申请和续期证书'), "CE", AMBER), 'ssh': (tr('SSH 登录'), "SH", SLATE),
        }.get(need.purpose) or (need.name, code_for(need.label), color_for(need.label))
        result.append(Entry('need', need.text, title, code, color, item.state, need, item.rule))
    for rule in state.others:
        owner = owners.get(rule.low, '') if rule.low == rule.high else ''
        made = rule.note.removeprefix("mscript ") if rule.note.startswith("mscript ") else ''
        title = tr('所有端口') if rule.everything else tr('原来给 {name} 用的').format(name=made) if made else \
            rule.service or rule.note or owner or tr('没有备注')
        result.append(Entry('other', "*" if rule.everything else rule.text, title, "··", SLATE, LIMITED if rule.source else OPEN, rule=rule, owner=owner))
    exposed = set(state.exposed)
    for item in state.internal:
        result.append(Entry('internal', str(item.port), INTERNAL_NAMES[item.purpose], "✗", RED, OPEN if item in exposed else CLOSED, internal=item,
                            rule=state.info.rule_for(item.port, 'tcp')))
    return result


def entry_state(entry, filtering):
    """一行右侧的状态: (文字, 角色色名称)"""
    if entry.kind == 'internal':
        return (tr('▲ 外面能访问到'), 'bad') if entry.state == OPEN else (tr('✓ 外面访问不到'), 'ok')
    if not filtering:
        return tr('没有拦截'), 'muted'
    if entry.state == LIMITED:
        return tr('▲ 只对部分来源放行'), 'warn'
    if entry.kind == 'other':
        return tr('已放行'), 'muted'
    return (tr('✓ 已放行'), 'ok') if entry.state == OPEN else (tr('✗ 被拦住了'), 'bad')


class FirewallMap(ActionPanel, can_focus=True):
    """左边是外面, 中间是防火墙, 右边是这台服务器上的端口; 放行的线穿过去, 没放行的停在墙上"""

    BINDINGS = [
        Binding('up', 'move(-1)', show=False),
        Binding('down', 'move(1)', show=False),
        Binding('enter', 'toggle', tr('放行 / 关闭')),
        Binding('space', 'toggle', show=False),
    ]

    class Picked(Message):
        pass

    class Toggled(Message):
        pass

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.entries, self.filtering, self.loaded = [], False, False
        self.selected = self.previous = self.first = 0
        self.glided = -10.0
        self.clock = 0

    def on_mount(self):
        self.set_interval(1 / 10, self._tick)

    def _tick(self):
        gliding = time.monotonic() - self.glided < GLIDE + .2
        if self.moving('full') or (gliding and self.moving()):
            self.clock += 1
            self.repaint()

    def show(self, rows, filtering):
        """filtering: 防火墙会拦截没有放行的端口"""
        key = self.entry and (self.entry.kind, self.entry.port, self.entry.title)
        self.entries, self.filtering, self.loaded = rows, filtering, True
        self.selected = next((index for index, item in enumerate(rows) if (item.kind, item.port, item.title) == key),
                             next((index for index, item in enumerate(rows) if item.kind == 'need' and item.state != OPEN), 0))
        self.previous = self.selected
        self.repaint()

    @property
    def entry(self):
        return self.entries[self.selected] if self.selected < len(self.entries) else None

    def pick(self, index):
        index = max(0, min(index, len(self.entries) - 1))
        if self.entries and index != self.selected:
            self.previous, self.selected, self.glided = self.selected, index, time.monotonic()
            self.repaint()
            self.post_message(self.Picked())

    def action_move(self, delta):
        self.pick(self.selected + delta)

    def action_toggle(self):
        if self.entry is not None:
            self.post_message(self.Toggled())

    def on_click(self, event):
        self.focus()
        zone = self._zone_at(event)
        if zone:
            index = int(zone[3])
            self.action_toggle() if index == self.selected else self.pick(index)

    def _watch_has_focus(self):
        self.repaint()

    # ============================= 绘制 =============================

    def _rows(self, height):
        """[('title', 文字) / ('entry', 序号) / ('gap', None)], 每项占一行; 放得下时各项之间空一行"""
        shown = [(kind, title, [index for index, item in enumerate(self.entries) if item.kind == kind]) for kind, title in GROUPS]
        shown = [group for group in shown if group[2]]
        for spaced in (True, False):
            rows = []
            for _, title, numbers in shown:
                rows += ([('gap', None)] if rows else []) + [('title', title)] + ([('gap', None)] if spaced else [])
                for position, number in enumerate(numbers):
                    rows += ([('gap', None)] if spaced and position else []) + [('entry', number)]
            if len(rows) <= height:
                return rows
        return rows

    def draw(self, canvas, colors):
        self.zones = []
        width, height = canvas.width, canvas.height
        wall = max(18, round(width * .27))
        canvas.text(2, 0, tr('外面'), colors.heading, flags=BOLD)
        canvas.text(wall - cell_len(tr('防火墙')) // 2 + 1, 0, tr('防火墙'), colors.heading, flags=BOLD)
        canvas.text(wall + 11, 0, tr('这台服务器'), colors.heading, flags=BOLD)
        if not self.loaded:
            canvas.text(2, 2, tr('正在检查防火墙…'), colors.muted)
            return
        rows = self._rows(height - 2)
        places = {number: index for index, (kind, number) in enumerate(rows) if kind == 'entry'}
        room = height - 2
        focus = places.get(self.selected, 0)
        self.first = max(0, min(self.first, max(len(rows) - room, 0)))
        self.first = min(self.first, max(focus - 1, 0)) if focus < self.first + 1 else max(self.first, focus - room + 1)
        progress = ease((time.monotonic() - self.glided) / GLIDE) if self.moving() else 1.0
        before = places.get(self.previous, focus)
        bar = 2 + round(before + (focus - before) * progress) - self.first
        if self.entries:
            canvas.fill(0, bar, width, 1, colors.raised)
            canvas.put(0, bar, "▌", colors.signal if self.has_focus else colors.rule, colors.raised)
        self._draw_wall(canvas, colors, wall, height)
        for index, (kind, value) in enumerate(rows[self.first:self.first + room]):
            row = 2 + index
            if kind == 'title':
                canvas.text(wall + 11, row, value, colors.faint, width=width - wall - 13)
            elif kind == 'entry':
                self._draw_entry(canvas, colors, row, value, wall, colors.raised if row == bar else colors.card)

    def _draw_wall(self, canvas, colors, wall, height):
        """墙: 起作用时是实心的砖, 没有开启时是虚线"""
        brick = colors.tag(ORANGE)
        for row in range(2, height):
            if not self.filtering:
                canvas.text(wall + 1, row, "┆", colors.faint)
                continue
            for column in range(3):
                shade = brick if (column + row) % 3 else colors.mix(colors.card, brick, .62)
                canvas.put(wall + column, row, " ", colors.text, shade)

    def _draw_entry(self, canvas, colors, row, number, wall, ground):
        item, width = self.entries[number], canvas.width
        text, tone = entry_state(item, self.filtering)
        passes = item.state == OPEN or (item.kind != 'internal' and not self.filtering)
        if item.kind == 'internal':
            tint = colors.bad if passes else colors.faint
        else:
            tint = colors.ok if passes else colors.warn if item.state == LIMITED else colors.bad
        line = tint if passes else colors.mix(ground, tint, .7)
        start, stop, target = 2, wall, wall + 9
        for x in range(start, stop):
            canvas.put(x, row, "━" if item.kind != 'internal' or passes else "╌", line, ground)
        if passes:
            for x in range(wall, wall + 3):
                canvas.put(x, row, "━", line, ground)
        elif self.filtering:
            canvas.put(wall + 1, row, "✗" if item.state == CLOSED else "◐", "#ffffff", colors.tag(ORANGE), BOLD)
        for x in range(wall + 3, target - 1):
            canvas.put(x, row, "━" if passes else "╌", line if passes else colors.rule, ground)
        canvas.put(target - 1, row, "▶", line if passes else colors.rule, ground)
        if self.moving('full') and item.kind != 'internal':
            # 光点从外面过来: 放行的一直走到服务器, 没放行的停在墙前
            end = target - 1 if passes else stop
            place = (self.clock + number * 9) % (target + 10)
            for x in (place - 1, place):
                if start <= x < end:
                    canvas.put(x, row, "━", colors.light(line, .8 if x == place else .35), ground)
        end = canvas.right(width - 2, row, text, getattr(colors, tone), ground)
        x = canvas.text(target + 2, row, f"{item.port:<{max(9, *(len(entry.port) for entry in self.entries))}}", colors.heading, ground, BOLD) + 1
        x = max(canvas.chip(x, row, item.code, colors.tag(item.color)), x + 4) + 1
        canvas.text(x, row, clip(item.title, max(end - x - 2, 4)), colors.text, ground)
        self.zone(0, row, width, str(number))


class PortPanel(ActionPanel):
    """选中的端口是做什么的、现在怎么样、可以怎么办; 下面是防火墙本身的状态"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.entry, self.state = None, None
        self.busy = ''

    def show(self, entry, state, busy=''):
        """busy: 正在执行的操作"""
        self.entry, self.state, self.busy = entry, state, busy
        self.repaint()

    def purpose(self):
        """这个端口是做什么的"""
        item = self.entry
        if item.kind == 'internal':
            return INTERNAL_REASONS[item.internal.purpose].format(port=item.port) + tr('。')
        if item.kind == 'other':
            used = tr('现在是 {name} 在用它。').format(name=item.owner) if item.owner else ''
            return tr('这个端口放行了, 但节点和订阅都没有用到。') + used + tr('如果你也不认识它, 可以关掉。')
        return {
            'node': tr('设备连接 {name} 用的端口。没有放行的话, 设备会一直连不上。').format(name=item.title),
            'subscription': tr('设备更新订阅用的端口。没有放行的话, 设备拿不到新的配置。'),
            'acme': tr('申请和自动续期证书时, 证书机构要访问这个端口。平时没有程序在用它, 放行也没关系。'),
            'ssh': tr('你就是通过它管理这台服务器的, 所以这里不会关掉它。'),
        }[item.need.purpose]

    def draw(self, canvas, colors):
        self.zones = []
        width, height, info = canvas.width, canvas.height, self.state.info if self.state else None
        row = 0
        if self.entry is not None:
            x = canvas.chip(1, 0, self.entry.code, colors.tag(self.entry.color)) + 1
            canvas.text(x, 0, f"{self.entry.port}  {self.entry.title}", colors.heading, flags=BOLD, width=width - x - 1)
            row = canvas.paragraph(1, 2, width - 2, self.purpose(), colors.text) + 1
            filtering = bool(info and info.filtering)
            text, tone = entry_state(self.entry, filtering)
            canvas.text(1, row, text, getattr(colors, tone), flags=BOLD)
            if self.entry.rule is not None and self.entry.rule.source:
                canvas.text(1, row + 1, tr('只放行了 {source}').format(source=self.entry.rule.source), colors.muted, width=width - 2)
                row += 1
            row += 2
            label = self.main_action(filtering)
            if label:
                closing = self.entry.kind != 'internal' and self.entry.state == OPEN
                self.key(canvas, colors, 1, row, "↵", label, 'toggle', main=not closing)
                row += 2
        if info is None:
            return
        row = max(row + 1, 2)
        canvas.text(1, row, tr('现在的防火墙'), colors.heading, flags=BOLD)
        row += 2
        facts = self.facts(info)
        size = min(max(cell_len(label) for label, *_ in facts) + 2, width // 2)
        for label, value, tone in facts:
            canvas.text(1, row, label, colors.faint, width=size - 1)
            row = canvas.paragraph(1 + size, row, width - size - 2, value, getattr(colors, tone), limit=2)
        row += 1
        row = canvas.paragraph(1, row, width - 2, tr('云服务商的安全组不归这里管: 要在服务商的网页控制台里另外放行同样的端口。'), colors.warn) + 1
        if self.busy:
            canvas.text(1, height - 4, self.busy, colors.key, flags=BOLD)
        self._draw_keys(canvas, colors, info)

    def main_action(self, filtering):
        """Enter 会做什么; 没有可以做的时为空"""
        item = self.entry
        if item.kind == 'internal':
            return tr('让外面访问不到') if item.state == OPEN else ''
        if not filtering:
            return ''
        if item.kind == 'need' and item.state != OPEN:
            return tr('放行 {port}').format(port=item.port)
        return '' if item.need and item.need.purpose == 'ssh' else tr('关闭 {port}').format(port=item.port)

    def facts(self, info):
        """[(名称, 内容, 角色色名称)]"""
        if info.error:
            return [(tr('状态'), tr('读不出来: {error}').format(error=info.error), 'bad')]
        if not info.kind:
            return [(tr('状态'), tr('没有找到正在拦截的防火墙, 所有端口都能访问'), 'text')]
        rows = [(tr('类型'), KINDS[info.kind] + (tr(' (区域 {zone})').format(zone=info.place) if info.kind == 'firewalld' and info.place else ''), 'text'),
                (tr('状态'), tr('已开启') if info.active else tr('装了但没有开启'), 'ok' if info.active else 'muted')]
        if info.active:
            rows.append((tr('没放行的端口'), tr('拦截') if info.blocking else tr('也能访问'), 'text' if info.blocking else 'warn'))
            rows.append((tr('重启之后'), tr('放行的端口仍然有效') if info.permanent else
                         tr('在这里放行的会失效。装上 iptables-persistent 就能保存') if info.kind == 'iptables' else
                         tr('在这里放行的会失效, 要写进 /etc/nftables.conf'), 'text' if info.permanent else 'warn'))
        return rows

    def _draw_keys(self, canvas, colors, info):
        """底部的操作"""
        blocked = len(self.state.blocked)
        keys = []
        if info.filtering:
            if blocked > 1:
                keys.append(("a", tr('全部放行 ({n})').format(n=blocked), 'allow_all', True))
            keys.append(("n", tr('放行别的端口'), 'custom', False))
        if info.kind in ('ufw', 'firewalld'):
            keys.append(("x", tr('停用防火墙'), 'disable', False) if info.active else ("o", tr('开启防火墙'), 'enable', False))
        keys.append(("r", tr('重新检查'), 'recheck', False))
        x, y = 1, canvas.height - 1 - (2 if sum(cell_len(label) + 7 for _, label, _, _ in keys) > canvas.width else 0)
        for key, label, action, main in keys:
            if x + cell_len(label) + 5 > canvas.width:
                x, y = 1, y + 2
            x = self.key(canvas, colors, x, y, key, label, action, main=main) + 3
