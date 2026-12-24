"""选协议页面的组件: 使用者的情况、会重新排序的协议列表、选中协议的说明"""

from __future__ import annotations

from mscript.i18n import tr

import time

from rich.cells import cell_len
from textual.binding import Binding
from textual.message import Message

from . import advice
from .cells import BOLD, ease
from .panels import ActionPanel
from .theme import code_for, color_for
from .visual import TRANSPORT_LABELS, protocol_tag_list

MOVE = 0.5              # 重新排序的时长(秒)
TRAITS = (tr('免域名'), tr('抗丢包'), tr('过 CDN'), tr('伪装'))


def transport_label(protocol):
    from ..core.ports import LISTENER_TRANSPORTS
    return TRANSPORT_LABELS.get(tuple(LISTENER_TRANSPORTS.get(protocol.listener_type, ('tcp', 'udp'))), "TCP+UDP")


def segmented(canvas, colors, x, y, options, active, focused=False):
    """并排的几个选项, 选中的填色; 返回 (结束列号, [(起始列, 宽度)])"""
    places = []
    for index, label in enumerate(options):
        on = index == active
        fill = (colors.signal if focused else colors.choice) if on else colors.raised
        color = (colors.on_signal if focused else colors.on_choice) if on else colors.muted
        start = x
        x = canvas.text(x, y, f" {label} ", color, fill, BOLD if on else 0)
        places.append((start, x - start))
    return x, places


class Conditions(ActionPanel):
    """使用者的情况: 三个两选一的问题, 按对应的键或点击切换"""

    class Changed(Message):
        pass

    def __init__(self, answers, **kwargs):
        super().__init__(**kwargs)
        self.answers = dict(answers)

    def answer(self, key, value):
        if self.answers.get(key) != value:
            self.answers[key] = value
            self.repaint()
            self.post_message(self.Changed())

    def toggle(self, key):
        options = next(options for name, _, _, options in advice.QUESTIONS if name == key)
        self.answer(key, next(value for value, _ in options if value != self.answers[key]))

    def draw(self, canvas, colors):
        self.zones = []
        x = canvas.text(1, 0, tr('你的情况'), colors.heading, flags=BOLD) + 3
        for key, letter, title, options in advice.QUESTIONS:
            x = canvas.text(x, 0, f" {letter} ", colors.key, colors.rule, BOLD)
            x = canvas.text(x, 0, f" {title} ", colors.muted)
            values = [value for value, _ in options]
            x, places = segmented(canvas, colors, x, 0, [label for _, label in options], values.index(self.answers[key]))
            for value, (start, width) in zip(values, places):
                self.zone(start, 0, width, f"answer('{key}', '{value}')")
            x += 4
        count = sum(not advice.unmet(key, self.answers) for key in advice.ADVICE)
        if self.answers == advice.DEFAULTS:
            note, color = tr('改一下条件, 下面会重新排序'), colors.faint
        elif self.answers['cdn'] == 'yes' and self.answers['domain'] == 'no':
            note, color = tr('经过 CDN 需要一个域名'), colors.warn
        elif count:
            note, color = tr('{n} 个适合你').format(n=count), colors.ok
        else:
            note, color = tr('没有同时满足的, 按接近程度排列'), colors.warn
        if x + cell_len(note) + 1 < canvas.width:
            canvas.right(canvas.width - 1, 0, note, color)


class ProtocolTable(ActionPanel, can_focus=True):
    """协议列表: 条件变化时各行滑到新的位置"""

    BINDINGS = [
        Binding('up', 'move(-1)', show=False),
        Binding('down', 'move(1)', show=False),
        Binding('home', 'move(-99)', show=False),
        Binding('end', 'move(99)', show=False),
        Binding('enter', 'choose', tr('用这个协议')),
    ]

    class Highlighted(Message):
        pass

    class Chosen(Message):
        pass

    def __init__(self, protocols, answers, deployed=None, **kwargs):
        """
        Args:
            deployed: 协议键 → 已部署的节点数量
        """
        super().__init__(**kwargs)
        self.protocols = {protocol.key: protocol for protocol in protocols}
        self.answers, self.deployed = dict(answers), deployed or {}
        self.order = self.before = [key for key in advice.order(self.answers) if key in self.protocols]
        self.chosen = self.order[0]
        self.moved = -10.0

    def on_mount(self):
        self.timer = self.set_interval(1 / 20, self._step, pause=True)

    def _step(self):
        if time.monotonic() - self.moved >= MOVE:
            self.timer.pause()
        self.repaint()

    def show(self, answers):
        """按新的条件排序, 选中最适合的"""
        self.answers = dict(answers)
        self.before, self.order = self.order, [key for key in advice.order(self.answers) if key in self.protocols]
        self.chosen = self.order[0]
        self.moved = time.monotonic()
        self.repaint()
        if self.moving():
            self.timer.resume()
        self.post_message(self.Highlighted())

    def select(self, key):
        if key != self.chosen:
            self.chosen = key
            self.repaint()
            self.post_message(self.Highlighted())

    def action_move(self, delta):
        index = self.order.index(self.chosen) + delta
        self.select(self.order[max(0, min(index, len(self.order) - 1))])

    def action_choose(self):
        self.post_message(self.Chosen())

    def on_click(self, event):
        self.focus()
        size = self.row_height()
        index = (event.y - 2) // size
        if event.y >= 2 and index < len(self.order):
            key = self.order[index]
            self.action_choose() if key == self.chosen else self.select(key)

    def row_height(self):
        return 2 if self.size.height >= 2 + 2 * len(self.order) else 1

    def _watch_has_focus(self):
        self.repaint()

    def draw(self, canvas, colors):
        width, size = canvas.width, self.row_height()
        wanted = (self.answers['domain'] == 'no', self.answers['network'] == 'lossy', self.answers['cdn'] == 'yes', False)
        # 从右往左排, 每列只占自己需要的宽度, 剩下的留给协议名称
        columns, x = [], width + 1
        for index, label in reversed(list(enumerate(TRAITS))):
            x -= max(cell_len(label), 5, cell_len(tr('自签')) if index == 0 else 0) + 2
            columns.insert(0, x)
        self.transport_x = columns[0] - max(cell_len(tr('传输')), 7) - 2
        canvas.text(2, 0, tr('协议'), colors.faint)
        canvas.text(self.transport_x, 0, tr('传输'), colors.faint)
        for x, label, need in zip(columns, TRAITS, wanted):
            canvas.text(x, 0, label, colors.heading if need else colors.faint, flags=BOLD if need else 0)
        progress = ease((time.monotonic() - self.moved) / MOVE) if self.moving() else 1.0

        def place(key):
            old, new = self.before.index(key), self.order.index(key)
            return 2 + round((old + (new - old) * progress) * size)
        # 移动得远的最后画, 经过其它行时盖在上面
        for key in sorted(self.order, key=lambda item: (item == self.chosen, abs(self.before.index(item) - self.order.index(item)))):
            self._draw_row(canvas, colors, key, place(key), size, columns, wanted)

    def _draw_row(self, canvas, colors, key, row, size, columns, wanted):
        item, protocol = advice.ADVICE[key], self.protocols[key]
        fits, on = not advice.unmet(key, self.answers), key == self.chosen
        ground = colors.raised if on else colors.card
        canvas.fill(0, row, canvas.width, size, ground)
        if on:
            for line in range(size):
                canvas.put(0, row + line, "▌", colors.signal if self.has_focus else colors.rule, ground)
        tag = colors.tag(color_for(protocol.key))
        canvas.chip(2, row, code_for(protocol.key), tag if fits else colors.mix(ground, tag, .45), "#ffffff" if fits else colors.faint)
        x = canvas.text(7, row, protocol.name, colors.heading if fits else colors.faint, ground, BOLD if fits else 0)
        count = self.deployed.get(key)
        if count:
            text = tr('已有 {n} 个').format(n=count)
            if x + 2 + cell_len(text) >= self.transport_x:
                text = f"×{count}"
            canvas.text(x + 2, row, text, colors.ok if fits else colors.faint, ground)
        if size == 2:
            canvas.text(7, row + 1, item.line, colors.muted if fits else colors.faint, ground, width=canvas.width - 9)
        canvas.text(self.transport_x, row, transport_label(protocol), colors.muted if fits else colors.faint, ground)
        for x, has, need in zip(columns, (item.free, item.loss, item.cdn, item.hide), wanted):
            if x == columns[0] and not has:
                canvas.text(x, row, tr('自签'), colors.warn if need else colors.faint, ground)
            else:
                canvas.text(x + 2, row, "✓" if has else "–", colors.ok if has and fits else colors.faint, ground, BOLD if has and need else 0)


class ProtocolDetail(ActionPanel):
    """选中协议的说明: 适合的理由、要准备的东西、路上的人看到的样子"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.protocol, self.answers, self.best = None, advice.DEFAULTS, False
        self.clock = 0

    def on_mount(self):
        self.set_interval(1 / 8, self._tick)

    def _tick(self):
        if self.moving('full'):
            self.clock += 1
            self.repaint()

    def show(self, protocol, answers, best):
        """best: 是最适合当前条件的协议"""
        self.protocol, self.answers, self.best = protocol, dict(answers), best
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        if self.protocol is None:
            return
        item, width = advice.ADVICE[self.protocol.key], canvas.width
        x = canvas.chip(1, 0, code_for(self.protocol.key), colors.tag(color_for(self.protocol.key))) + 1
        canvas.text(x, 0, item.title or self.protocol.name, colors.heading, flags=BOLD)
        if self.best:
            canvas.right(width - 1, 0, tr(' 推荐 '), colors.on_signal, colors.signal, BOLD)
        x = 1
        for label, color in protocol_tag_list(self.protocol):
            if x + cell_len(label) + 2 < width:
                x = canvas.chip(x, 2, label, colors.tag(color)) + 1
        row = canvas.paragraph(1, 4, width - 2, item.summary, colors.text) + 1
        sections = ((tr('为什么适合你') if not advice.unmet(self.protocol.key, self.answers) else tr('它的特点'), "✓", colors.ok,
                     advice.reasons(self.protocol.key, self.answers)),
                    (tr('要留意'), "▲", colors.warn, advice.warnings(self.protocol.key, self.answers)),
                    (tr('要准备什么'), "·", colors.muted, item.needs))
        bottom = canvas.height - 3
        for title, symbol, tint, texts in sections:
            if not texts or row + 1 >= bottom:
                continue
            canvas.text(1, row, title, colors.muted)
            row += 1
            for text in texts:
                if row >= bottom:
                    break
                canvas.text(1, row, symbol, tint, flags=BOLD)
                row = canvas.paragraph(3, row, width - 4, text, colors.text, limit=bottom - row)
            row += 1
        chosen = advice.preset_text(advice.presets(self.protocol, self.answers))
        if chosen and row + 2 < bottom:
            canvas.text(1, row, tr('下一步会先帮你选好'), colors.muted)
            canvas.text(1, row + 1, chosen, colors.text, width=width - 2)
            row += 3
        if row + 4 < bottom:
            self._draw_route(canvas, colors, row, item.seen)
        self.key(canvas, colors, 1, canvas.height - 1, "↵", tr('用这个协议'), 'choose', main=True)

    def _draw_route(self, canvas, colors, row, seen):
        """设备 → 服务器 → 网站, 第一段是路上的人能看到的"""
        canvas.text(1, row, tr('路上的人看到的'), colors.muted)
        x = canvas.text(1, row + 2, f" {tr('手机')} ", colors.heading, colors.raised)
        start = x + 1
        gap = max((canvas.width - 4 - cell_len(tr('手机') + tr('服务器') + tr('网站')) - 8) // 2, 6)
        for index in range(gap):
            lit = self.moving('full') and (self.clock - index) % (gap + 4) in (0, 1)
            canvas.put(start + index, row + 2, "━", colors.heading if lit else colors.ok)
        x = canvas.text(start + gap + 1, row + 2, f" {tr('服务器')} ", colors.heading, colors.raised) + 1
        for index in range(gap):
            canvas.put(x + index, row + 2, "─", colors.rule)
        canvas.text(x + gap + 1, row + 2, f" {tr('网站')} ", colors.heading, colors.raised)
        canvas.text(start, row + 3, seen, colors.text, width=canvas.width - start - 1)
