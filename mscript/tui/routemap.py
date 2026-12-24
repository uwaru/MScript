"""分流图: 节点 → 规则 → 去向, 线条粗细表示速率; 选中一条规则时它的线亮起来, 下方用一句话说明"""

from __future__ import annotations

from mscript.i18n import tr

import math
import time
from dataclasses import dataclass, field

from rich.cells import cell_len
from textual.binding import Binding
from textual.message import Message

from .cells import BOLD, ease
from .flow import GLIDE, LIGHT_FPS, SMOOTH_FPS, FlowMap, delay_ink, spread
from .panels import ActionPanel
from .theme import code_for, color_for
from .visual import human_rate

THIN = .14              # 没有流量的线条的粗细(行)


@dataclass
class RuleView:
    """
    Attributes:
        index: 在规则列表中的位置
        title / text: 日常语言的说法; 规则原文
        out: 去向的名称
        rates: 节点名称 → 速率, 只包含正在用到这条规则的节点
        problem: 规则有问题时的说明
    """
    index: int
    title: str
    text: str
    out: str
    count: int = 0
    rates: dict = field(default_factory=dict)
    sites: list = field(default_factory=list)
    problem: str = ''


class RouteMap(ActionPanel, can_focus=True):
    """
    show() 传入节点、规则和去向; 上下键或点击选择规则, Enter 编辑。
    """

    BINDINGS = [
        Binding('up', 'pick(-1)', show=False),
        Binding('down', 'pick(1)', show=False),
        Binding('pageup', 'pick(-10)', show=False),
        Binding('pagedown', 'pick(10)', show=False),
        Binding('home', 'pick(-9999)', show=False),
        Binding('end', 'pick(9999)', show=False),
        Binding('enter', 'open', show=False),
    ]

    class Picked(Message):
        """选中了另一条规则"""

    class Opened(Message):
        """按 Enter 或点击已选中的规则"""

    def __init__(self, client=False, **kwargs):
        """client: 画的是客户端配置, 左侧是使用它的设备"""
        super().__init__(**kwargs)
        self.client = client
        self.chips = {}
        self.nodes, self.rules, self.outs = [], [], []
        self.live = False
        self.selected = self.previous = self.first = 0
        self.glided = -10.0
        self.started = time.monotonic()
        self.still, self.lit, self.bands = None, False, []

    def on_mount(self):
        self.set_interval(1 / LIGHT_FPS, self._tick)
        self.smooth = self.set_interval(1 / SMOOTH_FPS, self._smooth, pause=True)

    def show(self, nodes, rules, outs, live, selected=None, chips=None):
        """
        Args:
            nodes: [(名称, 协议, 速率)]
            outs: [flow.OutView]
            chips: 名称 → (代号, 颜色), 不给出时按协议
        """
        self.chips = chips or {}
        self.nodes, self.rules, self.outs, self.live = list(nodes), list(rules), list(outs), live
        if selected is not None:
            self.selected = selected
        self.selected = self.previous = max(0, min(self.selected, len(self.rules) - 1))
        self.repaint()

    @property
    def rule(self):
        return self.rules[self.selected] if self.rules else None

    def pick(self, index):
        index = max(0, min(index, len(self.rules) - 1))
        if self.rules and index != self.selected:
            self.previous, self.selected, self.glided = self.selected, index, time.monotonic()
            self.repaint()
            if self.moving():
                self.smooth.resume()
            self.post_message(self.Picked())

    def action_pick(self, delta):
        self.pick(self.selected + delta)

    def action_open(self):
        if self.rules:
            self.post_message(self.Opened())

    def on_click(self, event):
        self.focus()
        zone = self._zone_at(event)
        if zone:
            index = int(zone[3])
            self.action_open() if index == self.selected else self.pick(index)

    def _watch_has_focus(self):
        self.repaint()

    # ============================= 动效 =============================

    def _smooth(self):
        if time.monotonic() - self.glided >= GLIDE:
            self.smooth.pause()
        self.repaint()

    def _tick(self):
        """在静止的画布上画出选中规则的光点"""
        if self.still is None or not self.live or not self.moving('full'):
            return
        rule = self.rule
        if not (rule and rule.rates) and not self.lit:
            return
        canvas, clock = FlowMap._copy(self.still), time.monotonic() - self.started
        self.lit = bool(rule and rule.rates)
        for x, width, ribbons in self.bands:
            for ribbon in ribbons:
                if ribbon['key'][0] == self.selected and ribbon['rate'] > 256:
                    speed = 7 + 14 * math.sqrt(ribbon['rate'] / self.peak)
                    place = (clock * speed + x) % (width + 6)
                    for column in range(max(0, int(place) - 1), min(width, int(place) + 3)):
                        self._column(canvas, self.tones, x, column, width, ribbons, place)
        self.present(canvas)

    def repaint(self, force=False):
        if not self.size.width or not self.size.height or not self.is_attached:
            return
        canvas = self.blank()
        self.draw(canvas, self.tones)
        self.still = canvas
        self.present(FlowMap._copy(canvas), force)

    # ============================= 绘制 =============================

    def _weight(self, index):
        """规则的线条的高亮程度"""
        progress = ease((time.monotonic() - self.glided) / GLIDE) if self.moving() else 1.0
        if index == self.selected:
            return progress if self.previous != self.selected else 1.0
        return 1 - progress if index == self.previous else 0.0

    def _column(self, canvas, colors, x, column, width, ribbons, light=None):
        spans = []
        for ribbon in ribbons:
            def at(position, ribbon=ribbon):
                smooth = position * position * (3 - 2 * position)
                return ribbon['start'] + (ribbon['end'] - ribbon['start']) * smooth
            one, two, lit = at(column / width), at((column + 1) / width), self._weight(ribbon['key'][0])
            strength = (.12 if not ribbon['rate'] else .22) + (.55 if ribbon['rate'] else .3) * lit
            color = colors.shade(ribbon['slot'], strength)
            if light is not None and ribbon['key'][0] == self.selected and abs(column - light) < 1.5:
                color = colors.light(color, .55 if abs(column - light) < .75 else .22)
            spans.append((min(one, two), max(one, two) + ribbon['size'], color))
        for row in range(self.rows):
            canvas.put(x + column, 2 + row, " ", colors.text, colors.card)
        canvas.spans(x + column, 2, self.rows, spans, colors.card)

    def draw(self, canvas, colors):
        self.zones, self.bands = [], []
        width, self.rows = canvas.width, max(canvas.height - 2, 2)
        if not self.rules:
            canvas.text(2, 1, tr('还没有分流规则, 设备的所有流量都直接访问') if self.client else
                        tr('还没有分流规则, 所有流量都直接从这台服务器出去'), colors.heading, flags=BOLD)
            canvas.paragraph(2, 3, min(width - 4, 90), tr('分流可以让不同的网站走不同的线路, 比如让 ChatGPT 走 WARP、屏蔽广告。按 w 打开向导, '
                                                         '选好网站和线路就行, 不用自己写规则。'), colors.muted)
            return
        node_w = max(20, min(28, max([cell_len(name) for name, _, _ in self.nodes] + [8]) + 8))
        out_w = 28 if width >= 120 else 22
        rule_w = max(34, min(54, round(width * .34)))
        gap = width - node_w - rule_w - out_w
        left, right = round(gap * .52), gap - round(gap * .52)
        rule_x, out_x = node_w + left, node_w + left + rule_w + right
        for x, title in ((1, tr('设备') if self.client else tr('节点')), (rule_x + 2, tr('规则: 从上往下比对, 第一条符合的说了算')),
                         (out_x + 2, tr('去向'))):
            canvas.text(x, 0, title, colors.faint, width=rule_w if x == rule_x + 2 else 20)

        step = 3 if len(self.rules) * 3 - 1 <= self.rows else 2
        shown = min(len(self.rules), (self.rows + step - 2) // step)
        self.first = max(0, min(self.first, len(self.rules) - shown))
        self.first = min(self.first, self.selected) if self.selected < self.first else max(self.first, self.selected - shown + 1)
        visible = self.rules[self.first:self.first + shown]
        rule_tops = {rule.index: index * step for index, rule in enumerate(visible)}
        # 规则不多时, 两侧只分布在规则所在的高度内
        area = min(self.rows, max(len(visible) * step - 1, len(self.nodes) * 4 - 1, len(self.outs) * 4 - 2))
        node_tops = dict(zip([name for name, _, _ in self.nodes], spread(area, 3, min(len(self.nodes), area // 3))))
        out_tops = dict(zip([out.name for out in self.outs], spread(area, 2, min(len(self.outs), area // 2))))
        slots = {out.name: out.slot for out in self.outs}

        self.peak = max([sum(rule.rates.values()) for rule in self.rules] + [256 * 1024])
        scale = 1.9 / self.peak
        first = self._node_ribbons(visible, node_tops, rule_tops, slots, scale)
        second = self._out_ribbons(visible, rule_tops, out_tops, slots, scale)
        for x, size, ribbons in ((node_w, left, first), (rule_x + rule_w, right, second)):
            ribbons.sort(key=lambda ribbon: (self._weight(ribbon['key'][0]), -ribbon['rate']))
            self.bands.append((x, size, ribbons))
            for column in range(size):
                self._column(canvas, colors, x, column, size, ribbons)
        self._draw_nodes(canvas, colors, node_tops, node_w)
        self._draw_rules(canvas, colors, visible, rule_tops, rule_x, rule_w, slots)
        self._draw_outs(canvas, colors, out_tops, out_x, width)

    def _node_ribbons(self, visible, node_tops, rule_tops, slots, scale):
        links = [(rule, name, rate) for rule in visible for name, rate in rule.rates.items() if name in node_tops]
        size = {(rule.index, name): max(rate * scale, .2) for rule, name, rate in links}
        start = {name: top + 1.5 - sum(value for key, value in size.items() if key[1] == name) / 2 for name, top in node_tops.items()}
        end = {index: top + 1 - sum(value for key, value in size.items() if key[0] == index) / 2 for index, top in rule_tops.items()}
        result = []
        for rule, name, rate in links:
            thick = size[rule.index, name]
            result.append({'key': (rule.index, name), 'start': start[name], 'end': end[rule.index], 'size': thick, 'rate': rate,
                           'slot': slots.get(rule.out)})
            start[name] += thick
            end[rule.index] += thick
        return result

    def _out_ribbons(self, visible, rule_tops, out_tops, slots, scale):
        totals = {rule.index: sum(rule.rates.values()) for rule in visible}
        size = {rule.index: max(totals[rule.index] * scale, THIN) for rule in visible}
        end = {name: top + 1 - sum(size[rule.index] for rule in visible if rule.out == name) / 2 for name, top in out_tops.items()}
        result = []
        for rule in visible:
            if rule.out not in end:
                continue
            thick = size[rule.index]
            result.append({'key': (rule.index, 'out'), 'start': rule_tops[rule.index] + 1 - thick / 2, 'end': end[rule.out], 'size': thick,
                           'rate': totals[rule.index], 'slot': slots.get(rule.out)})
            end[rule.out] += thick
        return result

    def _draw_nodes(self, canvas, colors, tops, width):
        used = self.rule.rates if self.rule else {}
        for name, label, rate in self.nodes:
            if name not in tops:
                continue
            row, on = 2 + tops[name], name in used
            code, color = self.chips.get(name) or (code_for(label), color_for(label))
            tag = colors.tag(color)
            x = canvas.chip(1, row, code, tag if on else colors.mix(colors.card, tag, .7)) + 1
            canvas.text(x, row, name, colors.heading if on else colors.muted, flags=BOLD if on else 0, width=width - x - 1)
            canvas.text(x, row + 1, label, colors.muted if on else colors.faint, width=width - x - 1)
            canvas.text(x, row + 2, f"↓ {human_rate(rate)}" if self.live else '', colors.text if on else colors.faint, width=width - x - 1)
            canvas.arrows(row + 2, colors.down, colors.up)

    def _draw_rules(self, canvas, colors, visible, tops, x, width, slots):
        progress = ease((time.monotonic() - self.glided) / GLIDE) if self.moving() else 1.0
        new = tops.get(self.selected, 0)
        old = tops.get(self.previous, new)
        bar = 2 + round(old + (new - old) * progress)
        for row in (bar, bar + 1):
            canvas.fill(x, row, width, 1, colors.raised)
            canvas.put(x, row, "▌", colors.signal if self.has_focus else colors.rule, colors.raised)
        for rule in visible:
            row = 2 + tops[rule.index]
            grounds = [colors.raised if line in (bar, bar + 1) else colors.card for line in (row, row + 1)]
            canvas.right(x + 5, row, str(rule.index + 1), colors.faint, grounds[0])
            note = tr('{n} 连接').format(n=rule.count) if rule.count else tr('没用到') if self.live else ''
            start = canvas.right(x + width - 2, row, note, colors.text if rule.count else colors.faint, grounds[0])
            canvas.text(x + 6, row, rule.title, colors.heading, grounds[0], BOLD, width=max(start - x - 7, 4))
            canvas.text(x + 6, row + 1, rule.problem or rule.text, colors.bad if rule.problem else colors.faint, grounds[1], width=width - 8)
            for line in (0, 1):
                canvas.put(x + width - 1, row + line, "▐", colors.out(slots.get(rule.out)), grounds[line])
            for line in (0, 1):
                self.zone(x, row + line, width, str(rule.index))
        hidden = len(self.rules) - len(visible)
        if hidden:
            canvas.right(x + width - 1, 0, f"{self.first + 1}–{self.first + len(visible)} / {len(self.rules)}", colors.muted)

    def _draw_outs(self, canvas, colors, tops, x, width):
        current = self.rule.out if self.rule else None
        for out in self.outs:
            if out.name not in tops:
                continue
            row, on = 2 + tops[out.name], out.name == current
            for line in (0, 1):
                canvas.put(x, row + line, "▌", colors.out(out.slot))
            start = canvas.right(width - 1, row, human_rate(out.down) if self.live and out.slot != 'bad' else '', colors.muted)
            tag = colors.tag(color_for(out.name))
            stop = canvas.chip(x + 2, row, code_for(out.name), tag if on else colors.mix(colors.card, tag, .7)) + 1
            canvas.text(stop, row, out.name, colors.heading if on else colors.muted, flags=BOLD if on else 0, width=max(start - stop - 1, 4))
            start = canvas.right(width - 1, row + 1, out.delay, delay_ink(colors, out.delay))
            canvas.text(x + 2, row + 1, out.via, colors.muted if on else colors.faint, width=max(start - x - 3, 4))


class RulePanel(ActionPanel):
    """选中的规则说的是什么: 哪些流量、去哪、现在谁在用"""

    def __init__(self, client=False, **kwargs):
        super().__init__(**kwargs)
        self.client = client
        self.rule = self.out = None
        self.live = False

    def show(self, rule, out, live):
        self.rule, self.out, self.live = rule, out, live
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        rule, out, width = self.rule, self.out, canvas.width
        if rule is None:
            self.key(canvas, colors, 1, 0, "w", tr('分流向导'), 'wizard', main=True)
            return
        last = rule.text.startswith('MATCH')
        x = canvas.text(1, 0, tr('上面都不符合的') if last else tr('访问 '), colors.muted)
        if not last:
            x = canvas.text(x, 0, rule.title, colors.heading, flags=BOLD, width=max(width - x - 40, 10))
        x = canvas.text(x, 0, "  →  ", colors.faint)
        x = canvas.chip(x, 0, code_for(rule.out), colors.tag(color_for(rule.out)) if out else colors.bad) + 1
        x = canvas.text(x, 0, rule.out, colors.heading, flags=BOLD)
        direct = tr('设备直接访问, 不经过节点') if self.client else tr('从这台服务器直接访问')
        note = tr('直接拦掉, 打不开') if rule.out.startswith('REJECT') else direct if rule.out == 'DIRECT' else \
            tr('现在用 {member}').format(member=out.via[2:]) + (tr(', 延迟 {delay}').format(delay=out.delay) if out.delay else '') \
            if out and out.via.startswith("→ ") else out.via if out else tr('这个去向不存在, 要改掉')
        canvas.text(x + 3, 0, note, colors.bad if out is None else colors.text, width=max(width - x - 4, 0))
        if self.client:
            text, tint = (tr('这是一个代理组, 可以在客户端里随时换成别的成员') if out and out.count is None else ''), colors.muted
        elif rule.sites:
            text, tint = tr('正在用: {sites}').format(sites="   ".join(rule.sites)), colors.text
        else:
            text, tint = (tr('现在没有连接用到这条规则') if self.live else tr('开启实时数据后, 这里会显示谁在用这条规则')), colors.muted
        canvas.text(1, 2, text, tint, width=width - 2)
        x = 1
        for key, label, action in (("e", tr('编辑'), 'edit'), ("[ ]", tr('调整顺序'), ''), ("a", tr('新增'), 'add'), ("d", tr('删除'), 'delete'),
                                   ("z", tr('撤销'), 'undo'), ("s", tr('保存') if self.client else tr('应用修改'), 'apply')):
            x = self.key(canvas, colors, x, canvas.height - 1, key, label, action) + 3
