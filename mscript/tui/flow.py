"""首页的两个图: 流量去向(节点 → 出站的线条, 粗细表示速率)和按去向着色的流量图"""

from __future__ import annotations

from mscript.i18n import tr

import math
import time
from dataclasses import dataclass, field
from typing import Optional

from rich.cells import cell_len
from textual.binding import Binding
from textual.message import Message

from .cells import BOLD, CellWidget, ease, fit
from .theme import code_for, color_for, slot_of
from .visual import human_rate

CHANGE = 0.45           # 数值变化时的过渡时长(秒)
GLIDE = 0.22            # 选中项移动的时长
APPEAR = 0.45           # 新节点出现的时长
LIGHT_FPS = 8
SMOOTH_FPS = 20
MIB = 1024 * 1024


@dataclass
class NodeView:
    """流向图左侧的一个节点"""
    name: str
    label: str = ''
    port: str = ''
    security: str = ''
    state: str = 'off'          # 'ok' 监听中 / 'bad' 未监听 / 'off' 未知或已停止
    state_text: str = ''
    count: Optional[int] = 0    # 连接数, 不知道时为 None
    devices: int = 0
    down: float = 0.0
    up: float = 0.0
    history: list = field(default_factory=list)
    sites: list = field(default_factory=list)   # 正在访问的目标, 按速率排序


@dataclass
class OutView:
    """流向图右侧的一个出站"""
    name: str
    via: str = ''               # 当前选择的成员或说明
    delay: str = ''
    extra: str = ''
    reason: str = ''            # 哪些规则走这里
    count: int = 0
    down: float = 0.0
    slot: object = None


def delay_ink(colors, text):
    """延迟文字(如 "38 ms")的颜色; 不是数字时是测速失败"""
    number = text.split(" ")[0]
    return colors.speed(int(number) if number.isdigit() else 0) if text else colors.muted


def spread(rows, block, count):
    """count 个 block 行高的块均匀分布在 rows 行中, 返回每块的起始行"""
    if count <= 1:
        return [max(0, (rows - block) // 2)] * count
    gap = (rows - block * count) / (count - 1)
    return [round(index * (block + gap)) for index in range(count)]


class FlowMap(CellWidget, can_focus=True):
    """节点 → 出站的流向图; 上下键或点击选择节点, 选中节点的线条高亮并有光点移动

    show() 传入新的数据; 数值、选中项和新出现的节点都有过渡。
    """

    BINDINGS = [
        Binding('up', 'move(-1)', tr('选择节点'), show=False),
        Binding('down', 'move(1)', tr('选择节点'), show=False),
        Binding('home', 'move(-99)', show=False),
        Binding('end', 'move(99)', show=False),
        Binding('enter', 'open', tr('节点详情'), show=False),
    ]
    MIN_RIBBON = 0.25

    class Selected(Message):
        """选中了另一个节点"""

        def __init__(self, widget, name):
            super().__init__()
            self.widget, self.name = widget, name

        @property
        def control(self):
            return self.widget

    class Opened(Selected):
        """打开节点详情(Enter 或点击已选中的节点)"""

    class OutboundOpened(Selected):
        """点击了右侧的出站"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.nodes, self.outs = [], []
        self.rates, self.before, self.target = {}, {}, {}
        self.live = False
        self.hint = ''
        self.selected = 0
        self.previous = 0
        self.first = 0
        self.peak = 0.0
        self.changed = self.glided = self.appeared = -10.0
        self.fresh = set()
        self.started = time.monotonic()
        self.still = None           # 不含光点的画布
        self.lit = set()
        self.boxes = []             # 可以点击的区域: (x, y, 宽, 高, 'node' / 'out', 序号)

    def on_mount(self):
        self.set_interval(1 / LIGHT_FPS, self._tick)
        self.smooth = self.set_interval(1 / SMOOTH_FPS, self._smooth, pause=True)

    # ============================= 数据 =============================

    def show(self, nodes, outs, rates, live=True, hint=''):
        """
        Args:
            rates: {(节点名称, 出站名称): 字节/秒}
            live: 有实时数据; 没有时画出静态的连接关系
        """
        known = [node.name for node in self.nodes]
        name = self.selected_name
        now = time.monotonic()
        # 没有名称的一行是其它入站, 出现时不算新节点
        self.fresh = {node.name for node in nodes if known and node.name and node.name not in known}
        if self.fresh:
            self.appeared = now
        self.nodes, self.outs, self.live, self.hint = list(nodes), list(outs), live, hint
        names = [node.name for node in self.nodes]
        fresh = next((index for index, item in enumerate(names) if item in self.fresh), None)
        self.selected = fresh if fresh is not None else names.index(name) if name in names else \
            max(0, min(self.selected, len(names) - 1))
        self.previous = self.selected
        self.before = dict(self.rates)
        self.target = dict(rates)
        self.changed = now
        totals = {}
        for (node, out), rate in rates.items():
            totals['n', node] = totals.get(('n', node), 0) + rate
            totals['o', out] = totals.get(('o', out), 0) + rate
        self.peak = max([*totals.values(), self.peak * 0.985, 64 * 1024])
        self._redraw()
        if self.moving():
            self.smooth.resume()

    @property
    def selected_name(self):
        return self.nodes[self.selected].name if self.selected < len(self.nodes) else None

    def select(self, name):
        names = [node.name for node in self.nodes]
        if name in names:
            self._choose(names.index(name))

    # ============================= 操作 =============================

    def _choose(self, index):
        if index == self.selected or not self.nodes:
            return
        self.previous, self.selected = self.selected, index
        self.glided = time.monotonic()
        self._redraw()
        if self.moving():
            self.smooth.resume()
        self.post_message(self.Selected(self, self.selected_name))

    def action_move(self, delta):
        if self.nodes:
            self._choose(max(0, min(len(self.nodes) - 1, self.selected + delta)))

    def action_open(self):
        if self.nodes:
            self.post_message(self.Opened(self, self.selected_name))

    def _box_at(self, x, y):
        return next((box for box in self.boxes if box[0] <= x < box[0] + box[2] and box[1] <= y < box[1] + box[3]), None)

    def on_click(self, event):
        self.focus()
        box = self._box_at(event.x, event.y)
        if box is None:
            return
        if box[4] == 'out':
            self.post_message(self.OutboundOpened(self, self.outs[box[5]].name))
        elif box[5] == self.selected:
            self.action_open()
        else:
            self._choose(box[5])

    def on_mouse_move(self, event):
        box = self._box_at(event.x, event.y)
        if box is None:
            text = None
        elif box[4] == 'node':
            text = tr('点一下选中, 再点一下看全部参数')
        else:
            text = tr('点一下看哪些规则走这里')
        if self.tooltip != text:
            self.tooltip = text

    # ============================= 动效 =============================

    def _progress(self, started, duration):
        return min((time.monotonic() - started) / duration, 1.0) if self.moving() else 1.0

    def _smooth(self):
        """数值、选中项和新节点的过渡"""
        now = time.monotonic()
        ends = (self.changed + CHANGE, self.glided + GLIDE, self.appeared + APPEAR)
        gliding = now < ends[1] or now < ends[2]
        step = int((now - self.changed) / CHANGE * 2)
        if now >= max(ends):
            self.smooth.pause()
            self._redraw()
        elif gliding or step != getattr(self, '_step', None):
            # 线条粗细分两步过渡, 选中项和新节点逐帧过渡
            self._step = step
            self._redraw()

    def _tick(self):
        if self.live and self.still is not None and self.moving('full'):
            self._draw_lights()

    # ============================= 绘制 =============================

    def draw(self, canvas, colors):
        self._draw_still(canvas, colors)

    def repaint(self, force=False):
        if not self.size.width or not self.size.height or not self.is_attached:
            return
        canvas = self.blank()
        self._draw_still(canvas, self.tones)
        self.still, self.lit = canvas, set()
        self.present(self._copy(canvas), force)

    def _redraw(self):
        self.repaint()
        if self.live and self.moving('full'):
            self._draw_lights()

    @staticmethod
    def _copy(canvas):
        clone = object.__new__(type(canvas))
        clone.width, clone.height, clone.steps = canvas.width, canvas.height, canvas.steps
        for name in ('chars', 'inks', 'grounds', 'flags'):
            setattr(clone, name, [row[:] for row in getattr(canvas, name)])
        return clone

    def _layout(self, width, height):
        """各部分的位置; 节点放不下时只显示选中项附近的一段"""
        top, rows = 2, max(height - 2, 2)
        left, right = max(28, min(46, round(width * .37))), max(23, min(38, round(width * .29)))
        count = len(self.nodes)
        block = next((size for size in (5, 4, 3, 2) if count * size + (count - 1) * (size > 3) <= rows), 2)
        shown = min(count, max(1, rows // block))
        if count * block <= rows:
            shown = count
        self.first = max(0, min(self.first, count - shown))
        if self.selected < self.first:
            self.first = self.selected
        elif self.selected >= self.first + shown:
            self.first = self.selected - shown + 1
        out_sizes = self._out_sizes(rows)
        return {'top': top, 'rows': rows, 'left': left, 'right': right, 'block': block, 'shown': shown,
                'node_tops': spread(rows, block, shown), 'out_sizes': out_sizes, 'out_shown': len(out_sizes),
                'out_tops': self._out_tops(rows, out_sizes)}

    def _out_sizes(self, rows):
        """每个出站占用的行数: 拦截等没有流量的 2 行, 其余按空间 5 到 2 行; 放不下的不显示"""
        for size in (5, 4, 3, 2):
            sizes = [2 if out.slot == 'bad' else size for out in self.outs]
            if sum(sizes) <= rows:
                return sizes
        return [2] * min(len(self.outs), rows // 2)

    @staticmethod
    def _out_tops(rows, sizes):
        gap = (rows - sum(sizes)) / (len(sizes) - 1) if len(sizes) > 1 else 0
        return [round(sum(sizes[:index]) + index * gap) for index in range(len(sizes))]

    def _current_rates(self):
        progress = self._progress(self.changed, CHANGE)
        if progress < 1:
            progress = min(int(progress * 2 + 1) / 2 * .8, 1.0)
        eased = ease(progress)
        keys = set(self.before) | set(self.target)
        self.rates = {key: self.before.get(key, 0.0) + (self.target.get(key, 0.0) - self.before.get(key, 0.0)) * eased
                      for key in keys if key in self.target or eased < 1}
        return self.rates

    def _ribbons(self, layout):
        """每条线两端的位置和粗细(行, 小数): {(节点序号, 出站序号): (左, 右, 粗细, 速率)}"""
        nodes = {node.name: index for index, node in enumerate(self.nodes)}
        outs = {out.name: index for index, out in enumerate(self.outs[:layout['out_shown']])}
        block = layout['block']
        flows = {}
        if self.live:
            for (node, out), rate in self._current_rates().items():
                if node in nodes and out in outs and (rate > 1 or (node, out) in self.target):
                    flows[nodes[node], outs[out]] = rate
        else:
            flows = {(node, out): 0.0 for node in range(len(self.nodes)) for out in outs.values()
                     if self.outs[out].slot != 'bad'}
        scale = (min([block, *(size for size in layout['out_sizes'] if size > 2)]) + .2) / self.peak
        thick = {key: max(rate * scale, self.MIN_RIBBON if self.live else .14) for key, rate in flows.items()}
        centers = {self.first + index: top + block / 2 for index, top in enumerate(layout['node_tops'])}
        out_centers = [top + size / 2 for top, size in zip(layout['out_tops'], layout['out_sizes'])]
        result, right = {}, {}
        for out in outs.values():
            position = out_centers[out] - sum(size for key, size in thick.items() if key[1] == out and key[0] in centers) / 2
            for node in range(len(self.nodes)):
                if (node, out) in thick and node in centers:
                    right[node, out] = position
                    position += thick[node, out]
        for node, center in centers.items():
            position = center - sum(size for key, size in thick.items() if key[0] == node) / 2
            for out in range(len(self.outs)):
                if (node, out) in thick:
                    result[node, out] = (position, right[node, out], thick[node, out], flows[node, out])
                    position += thick[node, out]
        return result

    def _weights(self):
        """节点序号 → 线条的高亮程度(0 到 1)"""
        progress = ease(self._progress(self.glided, GLIDE))
        weights = {index: 0.0 for index in range(len(self.nodes))}
        if self.nodes:
            weights[self.previous] = 1 - progress
            weights[self.selected] = progress if self.previous != self.selected else 1.0
            if self.nodes[self.selected].state == 'bad' or not self.live:
                weights = {index: max(.55, weight) if self.live else weight for index, weight in weights.items()}
        return weights

    def _column(self, canvas, colors, layout, ribbons, weights, x, column, width, lights=None):
        """画一列线条"""
        top, rows = layout['top'], layout['rows']

        def height(ends, position):
            smooth = position * position * (3 - 2 * position)
            return ends[0] + (ends[1] - ends[0]) * smooth
        spans = []
        for key in sorted(ribbons, key=lambda item: (weights[item[0]], -ribbons[item][3])):
            ends, size = ribbons[key][:2], ribbons[key][2]
            start, end = height(ends, column / width), height(ends, (column + 1) / width)
            lit = weights[key[0]]
            along = round((column + .5) / width * 7) / 7
            slot = self.outs[key[1]].slot
            color = colors.shade(slot, .2 + lit * (.22 + .5 * along)) if self.live else colors.shade(slot, .22 + lit * .4)
            if lights:
                distance = min((abs(column - position) for position in lights.get(key, ())), default=9)
                if distance < 1.5:
                    color = colors.light(color, .55 if distance < .75 else .22)
            spans.append((min(start, end), max(start, end) + size, color))
        for row in range(rows):
            canvas.put(x + column, top + row, " ", colors.text, colors.card)
        canvas.spans(x + column, top, rows, spans, colors.card)

    def _draw_still(self, canvas, colors):
        width, height = canvas.width, canvas.height
        focused = self.has_focus
        canvas.text(1, 0, tr('流量去向'), colors.heading, flags=BOLD)
        canvas.right(width - 1, 0, self.hint, colors.faint, width=width - 16)
        self.boxes = []
        if not self.nodes or height < 4:
            return
        layout = self._layout(width, height)
        top, block = layout['top'], layout['block']
        left, right = layout['left'], layout['right']
        ribbons, weights = self._ribbons(layout), self._weights()
        self._geometry = (layout, ribbons, weights)
        x, span = left + 1, width - left - right - 2
        for column in range(span):
            self._column(canvas, colors, layout, ribbons, weights, x, column, span)
        self._draw_nodes(canvas, colors, layout, ribbons, weights, focused)
        self._draw_outs(canvas, colors, layout, ribbons)
        hidden = len(self.nodes) - layout['shown']
        if hidden:
            canvas.text(1 + cell_len(tr('流量去向')) + 2, 0, tr('另有 {n} 个节点, 按 ↑↓ 查看').format(n=hidden), colors.muted)

    def _draw_nodes(self, canvas, colors, layout, ribbons, weights, focused):
        top, block, left = layout['top'], layout['block'], layout['left']
        tops = layout['node_tops']
        glide = ease(self._progress(self.glided, GLIDE))
        slot = self.selected - self.first
        old = max(0, min(len(tops) - 1, self.previous - self.first))
        position = round(tops[old] + (tops[slot] - tops[old]) * glide)
        lit = {top + position + row for row in range(block)}
        for row in lit:
            canvas.fill(0, row, left, 1, colors.raised)
            if focused:
                canvas.put(0, row, "▌", colors.signal, colors.raised)
        for index, node_top in enumerate(tops):
            number = self.first + index
            node = self.nodes[number]
            row = top + node_top
            self.boxes.append((0, row, left, block, 'node', number))
            grounds = [colors.raised if row + line in lit else colors.card for line in range(block)]
            show = ease(self._progress(self.appeared, APPEAR)) if node.name in self.fresh else 1.0
            slip = round((1 - show) * 3)

            def ink(color, line, show=show, grounds=grounds):
                return colors.mix(grounds[line], color, show)
            end = left - 2
            rate = f"↓ {human_rate(node.down)}" if self.live else ''
            canvas.right(end, row, rate, ink(colors.heading, 0), grounds[0])
            fill = colors.tag(color_for(node.label))
            stop = canvas.chip(2 + slip, row, code_for(node.label), ink(fill, 0), ink("#ffffff", 0)) + 1
            canvas.text(stop, row, node.name or node.label, ink(colors.heading, 0), grounds[0], BOLD, width=max(6, end - 1 - cell_len(rate) - stop))
            symbol, tint = {'ok': ("●", colors.ok), 'bad': ("▲", colors.bad)}.get(node.state, ("○", colors.faint))
            canvas.put(2 + slip, row + 1, symbol, ink(tint, 1), grounds[1], BOLD)
            bad = node.state == 'bad'
            devices = tr('{n} 连接 · {m} 设备').format(n=node.count, m=node.devices) if node.count else \
                tr('没有连接') if node.count is not None else ''
            if bad:
                devices = node.state_text
            last = min(block, 4) - 1
            second = devices if block <= 2 else f"↑ {human_rate(node.up)}" if self.live else ''
            if block <= 2 and node.count and cell_len(node.label) + cell_len(devices) > left - 7:
                second = tr('{n} 连接').format(n=node.count)
            start = canvas.right(end, row + 1, second, ink(colors.bad if bad and block <= 2 else colors.muted, 1), grounds[1])
            stop = canvas.text(4 + slip, row + 1, node.label, ink(colors.muted, 1), grounds[1], width=start - 5 - slip)
            badge = tr(' 新 ')
            if (node.name in self.fresh or getattr(self, 'newest', None) == node.name) and stop + cell_len(badge) + 2 <= start:
                canvas.text(stop + 1, row + 1, badge, colors.on_signal, colors.mix(grounds[1], colors.signal, show), BOLD)
            if block > 2:
                if not bad and node.count:
                    devices = fit((devices, tr('{n} 连接').format(n=node.count)), left - 14)
                start = canvas.right(end, row + last, devices, ink(colors.bad if bad else colors.muted, last), grounds[last],
                                     BOLD if bad else 0)
                room = (left if block > 3 else start) - 5 - slip
                full = " · ".join(part for part in (node.port, node.security) if part)
                short = " · ".join(part for part in (node.port, node.security.split(" · ")[0]) if part)
                canvas.text(4 + slip, row + 2, fit((full, short, node.port), room), ink(colors.faint, 2), grounds[2])
                if block > 3 and self.live and not bad and start - 6 >= 4:
                    canvas.spark(4, row + 3, start - 6, node.history, ink(colors.bright(fill), 3), grounds[3])
                if block > 4 and (node.sites or bad):
                    canvas.text(4 + slip, row + 4, tr('按 f 查原因') if bad else tr('在看 {sites}').format(sites=", ".join(node.sites)),
                                ink(colors.faint, 4), grounds[4], width=left - 6 - slip)
            size = sum(item[2] for key, item in ribbons.items() if key[0] == number)
            if size and self.live:
                center = node_top + block / 2
                canvas.spans(left, top, layout['rows'], [(center - size / 2, center + size / 2, colors.bright(fill))], colors.card)
            for line in range(block):
                canvas.arrows(row + line, colors.down, colors.up)

    def _draw_outs(self, canvas, colors, layout, ribbons):
        top, right, width = layout['top'], layout['right'], canvas.width
        total = sum(out.down for out in self.outs) or 1
        for index, out_top in enumerate(layout['out_tops']):
            out, row, block = self.outs[index], top + out_top, layout['out_sizes'][index]
            color = colors.out(out.slot)
            x, end = width - right + 1, width - 1
            self.boxes.append((x - 2, row, right + 1, block, 'out', index))
            size = sum(item[2] for key, item in ribbons.items() if key[1] == index)
            center = out_top + block / 2
            if out.slot == 'bad' or not self.live or not size:
                canvas.spans(width - right - 1, top, layout['rows'], [(out_top, out_top + min(block, 2), color)], colors.card)
            else:
                canvas.spans(width - right - 1, top, layout['rows'], [(center - size / 2, center + size / 2, color)], colors.card)
            rate = human_rate(out.down) if self.live and out.slot != 'bad' else ''
            start = canvas.right(end, row, rate, colors.heading) if rate else end
            stop = canvas.chip(x, row, code_for(out.name), colors.tag(color_for(out.name))) + 1
            canvas.text(stop, row, out.name, colors.heading, flags=BOLD, width=max(4, start - stop - 1))
            aside = out.delay or (out.extra if block == 2 and cell_len(out.via + out.extra) + 2 <= end - x else '')
            start = canvas.right(end, row + 1, aside, delay_ink(colors, out.delay) if out.delay else colors.faint) if aside else end
            canvas.text(x, row + 1, out.via, colors.muted, width=max(4, start - x - 1))
            if block > 2 and self.live and out.slot != 'bad':
                share = out.down / total
                canvas.bar(x, row + 2, end - x - 6, share, color, colors.track)
                canvas.right(end, row + 2, f"{share * 100:.0f}%", colors.muted)
            if block > 3 or (block > 2 and not self.live):
                canvas.text(x, row + (3 if self.live else 2), out.extra, colors.faint, width=end - x)
            if block > 4 and out.reason:
                canvas.text(x, row + (4 if self.live else 3), out.reason, colors.faint, width=end - x)

    def _draw_lights(self):
        """在静止的画布上画出光点: 每条高亮的线一个, 速率越高移动越快"""
        layout, ribbons, weights = getattr(self, '_geometry', (None, {}, {}))
        if not ribbons:
            return
        colors = self.tones
        x, span = layout['left'] + 1, self.still.width - layout['left'] - layout['right'] - 2
        peak = max([item[3] for item in ribbons.values()] + [1.0])
        clock, lights, columns = time.monotonic() - self.started, {}, set()
        for key, item in ribbons.items():
            if weights[key[0]] > .5 and item[3] > 256:
                loop = span + 6
                position = (clock * (7 + 14 * math.sqrt(item[3] / peak)) + key[0] * 6 + key[1] * 11) % loop
                lights[key] = (position,)
                columns.update(column for column in range(int(position) - 1, int(position) + 3) if 0 <= column < span)
        if not columns and not self.lit:
            return
        canvas = self._copy(self.still)
        for column in columns:
            self._column(canvas, colors, layout, ribbons, weights, x, column, span, lights)
        self.lit = columns
        self.present(canvas)

    def _watch_has_focus(self):
        self.repaint()


# ============================= 流量图 =============================

def nice_ceiling(value):
    """不小于 value 的整齐刻度"""
    power = 10 ** math.floor(math.log10(max(value, 1e-9)))
    return next((step * power for step in (1, 2, 3, 4, 5, 6, 8, 10) if value <= step * power * 1.0001), 10 * power)


def split_rate(value):
    """速率 → (数字, 单位), 大号数字使用"""
    if value >= MIB:
        size = value / MIB
        return (f"{size:.1f}" if size < 100 else f"{size:.0f}"), "MiB/s"
    return f"{value / 1024:.0f}", "KiB/s"


class TrafficChart(CellWidget):
    """左侧是下载速率等数字, 右侧是最近几分钟的下载速率, 按去向堆叠着色; 鼠标移到图上显示那一刻的数值"""

    LEFT = 28

    def __init__(self, hub, **kwargs):
        super().__init__(**kwargs)
        self.hub = hub
        self.order = []
        self.facts = []
        self.arrived = -10.0
        self.shown = self.last_shown = 0.0
        self.hover: Optional[int] = None

    def on_mount(self):
        self.roll = self.set_interval(1 / 12, self._roll, pause=True)

    def show(self, order, facts):
        """
        Args:
            order: 出站名称, 从下到上堆叠
            facts: 左侧数字下方的说明 [(名称, 内容)]; 内容可以是从详细到简短的几种写法
        """
        self.order, self.facts = list(order), list(facts)
        self.last_shown, self.shown = self.shown, self.hub.samples[-1].down if self.hub.samples else 0.0
        self.arrived = time.monotonic()
        self.repaint()
        if self.moving():
            self.roll.resume()

    def _roll(self):
        if time.monotonic() - self.arrived >= CHANGE or not self.moving():
            self.roll.pause()
        self.repaint()

    # ============================= 悬停 =============================

    def on_mouse_move(self, event):
        plot_x, plot_width = self._plot()
        column = event.x - plot_x
        hover = column if 0 <= column < plot_width else None
        if hover is not None and plot_width - hover > len(self.hub.samples):
            hover = None
        if hover != self.hover:
            self.hover = hover
            self.repaint()

    def on_leave(self):
        if self.hover is not None:
            self.hover = None
            self.repaint()

    def _plot(self):
        return self.LEFT + 6, max(self.size.width - self.LEFT - 7, 1)

    # ============================= 绘制 =============================

    def draw(self, canvas, colors):
        progress = min((time.monotonic() - self.arrived) / CHANGE, 1.0) if self.moving() else 1.0
        self._draw_numbers(canvas, colors, progress)
        if canvas.width > self.LEFT + 30:
            self._draw_chart(canvas, colors, ease(progress))

    def _draw_numbers(self, canvas, colors, progress):
        canvas.text(1, 0, tr('下载'), colors.heading, flags=BOLD)
        number, unit = split_rate(self.shown)
        before, old_unit = split_rate(self.last_shown)
        end = canvas.number(1, 1, number, colors.down, before if unit == old_unit else None, progress)
        canvas.text(end + 1, 3, unit, colors.muted)
        width = max([cell_len(label) for label, _ in self.facts] + [4]) + 2
        for index, (label, value) in enumerate(self.facts):
            row = 5 + index
            if row < canvas.height:
                canvas.text(1, row, label, colors.faint)
                room = self.LEFT - width - 2
                canvas.text(1 + width, row, value if isinstance(value, str) else fit(value, room) or value[-1], colors.text, width=room)
                canvas.arrows(row, colors.down, colors.up)

    def _layers(self, sample):
        """一次读数的分层: [(名称, 速率, 颜色编号)]; 没有归到任何去向的部分('rest')放在最上面"""
        if not sample.outs:
            return [(None, sample.down, None)] if sample.down else []
        layers = [(name, sample.outs.get(name, 0.0), slot_of(name)) for name in self.order if sample.outs.get(name)]
        layers += [(name, rate, slot_of(name)) for name, rate in sample.outs.items() if name not in self.order and rate]
        rest = sample.down - sum(rate for _, rate, _ in layers)
        if rest > sample.down * .03:
            layers.append((None, rest, 'rest'))
        return layers

    def _draw_chart(self, canvas, colors, grow):
        plot_x, plot_width = self._plot()
        top, rows = 1, canvas.height - 2
        samples = list(self.hub.samples)[-plot_width:]
        offset = plot_width - len(samples)
        ceiling = nice_ceiling(max([sample.down for sample in samples] + [128 * 1024]) / MIB) * MIB
        grid = colors.mix(colors.card, colors.rule, .8)
        ticks = {0: ceiling, rows // 2: ceiling / 2} if rows >= 6 and rows % 2 == 0 else {0: ceiling}
        for row, value in ticks.items():
            text = f"{value / MIB:g}M" if value >= MIB else f"{value / 1024:.0f}K"
            canvas.right(plot_x - 1, top + row, text, colors.faint)
        canvas.right(plot_x - 1, top + rows - 1, "0", colors.faint)
        live = self.hub.state == 'ok'
        layers = [self._layers(sample) for sample in samples]
        # 始终很薄的一层用一种颜色, 其它的带亮边; 同一层在所有列上画法相同
        thick = {name for column in layers for name, rate, _ in column if rate / ceiling * rows >= 1.6}
        for column in range(plot_width):
            base, spans = float(rows), []
            scale = grow if column == plot_width - 1 else 1.0
            for name, rate, slot in (layers[column - offset] if column >= offset else ()):
                height = rate / ceiling * rows * scale
                head = base - height
                if name not in thick:
                    spans.append((head, base, colors.shade(slot, .62)))
                else:
                    spans.append((head, base, lambda row, slot=slot: colors.shade(slot, .5 - .2 * row / rows)))
                    spans.append((head, min(head + .3, base), colors.shade(slot, .94)))
                base = head
            for row in ticks:
                if row + 1 <= base:
                    canvas.put(plot_x + column, top + row, "▔", grid)
            canvas.spans(plot_x + column, top, rows, spans, colors.card, crisp=True)
        self._draw_axis(canvas, colors, plot_x, plot_width, top + rows)
        picked = None
        if self.hover is not None and 0 <= self.hover - offset < len(samples):
            picked = samples[self.hover - offset]
            for row in range(rows):
                y = top + row
                canvas.put(plot_x + self.hover, y, "│", colors.heading, canvas.grounds[y][plot_x + self.hover])
        self._draw_legend(canvas, colors, plot_x, samples, picked, live)

    def _draw_axis(self, canvas, colors, plot_x, plot_width, row):
        canvas.right(plot_x + plot_width, row, tr('现在'), colors.faint)
        step = 30 if plot_width < 70 else 60
        seconds = step
        while seconds / 2 <= plot_width - 5:
            column = plot_x + plot_width - round(seconds / 2)
            canvas.text(column, row, f"-{seconds // 60}:{seconds % 60:02d}", colors.faint)
            seconds += step

    def _draw_legend(self, canvas, colors, plot_x, samples, picked, live):
        """图例和数值: 平时是最新一次读数, 悬停时是所指时刻"""
        sample = picked or (samples[-1] if samples else None)
        if sample is None:
            return
        end = canvas.width - 1
        moment = f"{sample.moment:%H:%M:%S}  {human_rate(sample.down)}" if picked else '' if live else tr('整台服务器的网卡流量')
        start = canvas.right(end, 0, moment, colors.heading if picked else colors.faint)
        layers = list(reversed(self._layers(sample)))
        scale, unit = (MIB, "MiB/s") if max([rate for _, rate, _ in layers] + [0]) >= MIB / 10 else (1024, "KiB/s")
        labels = [(slot, name or (tr('其它') if live else tr('全部')), f" {rate / scale:.1f}") for name, rate, slot in layers]
        # 图的上方放不下时向左延伸, 仍然放不下时省略后面的
        size = sum(cell_len(label + value) + 4 for _, label, value in labels) + (0 if picked else len(unit))
        x = max(min(plot_x, start - size - 1), 8)
        for slot, label, value in labels:
            if x + cell_len(label + value) + 2 > start:
                break
            x = canvas.text(x, 0, "■ ", colors.out(slot))
            x = canvas.text(x, 0, label, colors.muted)
            x = canvas.text(x, 0, value, colors.text) + 2
        if not picked and x + len(unit) < start:
            canvas.text(x, 0, unit, colors.faint)
