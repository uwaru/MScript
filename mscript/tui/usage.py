"""连接和服务页面的组件: 谁在用、选中的连接、占用的历史"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len

from .cells import BOLD
from .panels import ActionPanel, shorten
from .ruletext import describe_live
from .theme import PURPLE, slot_of
from .visual import clock_text, human_bytes, human_rate, parse_time, seconds_since


class DevicesPanel(ActionPanel):
    """正在使用的设备: 按速率排序, 点击只看这台设备的连接"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.devices, self.chosen, self.live = [], None, True

    def show(self, devices, chosen=None, live=True):
        """
        Args:
            devices: [(来源 IP, 节点名称列表, 连接数, 速率, 用量)]
            chosen: 正在筛选的设备
            live: 有实时数据
        """
        self.devices, self.chosen, self.live = devices, chosen, live
        self.repaint()

    def draw(self, canvas, colors):
        width, rows = canvas.width, canvas.height - 1
        self.zones = []
        self.heading(canvas, colors, tr('谁在用'), (tr('{n} 台设备, 点一下只看它').format(n=len(self.devices)),
                                                 tr('{n} 台设备').format(n=len(self.devices))) if self.devices else ())
        if not self.devices:
            canvas.paragraph(1, 2, width - 2, tr('现在没有人在用') if self.live else tr('开启实时数据后, 这里会列出每台设备用了多少流量。'),
                             colors.muted)
            return
        peak = max([rate for *_, rate, _ in self.devices] + [1])
        rates = max(cell_len(human_rate(rate)) for *_, rate, _ in self.devices[:rows])
        for index, (address, nodes, count, rate, total) in enumerate(self.devices[:rows]):
            row, on = 1 + index, address == self.chosen
            canvas.fill(1, row, max(1, round((width - 2) * rate / peak)), 1, colors.mix(colors.card, colors.down, .26))
            canvas.put(1, row, "▌", colors.signal if on else colors.down)
            canvas.right(width - 1, row, human_rate(rate), colors.heading)
            x = canvas.text(3, row, shorten(address, 24), colors.heading, flags=BOLD if on else 0)
            note = f"{', '.join(nodes)} · {tr('{n} 个连接').format(n=count)}"
            canvas.text(max(x + 2, 21), row, note, colors.muted, width=max(width - rates - max(x + 2, 21) - 3, 0))
            self.zone(0, row, width, f"device({index})", tr('已用 {total}').format(total=human_bytes(total)))


class ConnectionPanel(ActionPanel):
    """选中的连接: 从哪台设备来、符合哪条规则、走哪条线"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.conn = None

    def show(self, conn):
        self.conn = conn
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        conn, width = self.conn, canvas.width
        if conn is None:
            canvas.text(1, 0, tr('选中一个连接, 这里会说明它从哪来、为什么走这条线'), colors.muted)
            return
        steps = [(tr('设备'), conn.source or "?", None), (tr('节点'), conn.inbound or tr('其它入站'), None),
                 (tr('符合的规则'), describe_live(conn.rule) if conn.rule else "—", None),
                 (tr('去向'), conn.route, slot_of(conn.outbound)), (tr('网站'), conn.host, None)]
        x = 1
        for index, (label, value, slot) in enumerate(steps):
            size = max(cell_len(label), min(cell_len(value), 40)) + (2 if index == 3 else 0)
            if x + size > width:
                break
            canvas.text(x, 0, label, colors.faint)
            end = canvas.text(x, 1, "■ ", colors.out(slot)) if index == 3 else x
            canvas.text(end, 1, value, colors.down if index == 4 else colors.heading, flags=BOLD, width=40)
            x += size
            if index < len(steps) - 1:
                x = canvas.text(x + 2, 1, "→", colors.faint) + 2
        started = parse_time(conn.start)
        facts = [conn.network.upper(), tr('下载 {size}').format(size=human_bytes(conn.download)), tr('上传 {size}').format(size=human_bytes(conn.upload))]
        if started:
            facts.append(tr('已经连了 {time}').format(time=clock_text(seconds_since(started))))
        canvas.text(1, 3, " · ".join(facts), colors.muted, width=width - 2)


class HistoryChart(ActionPanel):
    """CPU、内存和网卡最近几分钟的变化"""

    def __init__(self, hub, **kwargs):
        super().__init__(**kwargs)
        self.hub = hub

    def show(self):
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        hub, width, height = self.hub, canvas.width, canvas.height
        if hub.reading is None:
            return
        canvas.text(1, 0, tr('最近几分钟'), colors.heading, flags=BOLD)
        samples = list(hub.samples)[-(width - 2):]
        system, host = hub.reading.system, hub.reading.host
        nic = [sample.down for sample in samples]
        charts = [("CPU", [sample.cpu or 0 for sample in samples], .2, f"{(host.cpu or 0) * 100:.0f}%"),
                  (tr('内存'), [sample.memory or 0 for sample in samples], 1.0,
                   f"{human_bytes(system.mem_used)} / {human_bytes(system.mem_total)}" if system else "—"),
                  (tr('下载'), nic, max([*nic, 1024]), human_rate(nic[-1] if nic else 0))]
        size = max((height - 2) // len(charts), 3)
        tints = (colors.ok, colors.bright(colors.tag(PURPLE)), colors.down)
        for index, (label, values, floor, now) in enumerate(charts):
            top = 2 + index * size
            if top + size > height:
                return
            highest = max(values, default=0)
            x = canvas.text(canvas.text(1, top, "■ ", tints[index]), top, label, colors.muted)
            canvas.text(x + 2, top, tr('最高 {value}').format(value=human_rate(highest) if index == 2 else f"{highest * 100:.0f}%"), colors.faint)
            canvas.right(width - 1, top, now, colors.heading)
            peak, rows = max(highest, floor), size - 2
            for column, value in enumerate(values):
                x = width - 1 - len(values) + column
                fraction = value / peak
                tint = tints[index] if index == 2 or value < .75 else colors.level(value)
                canvas.spans(x, top + 1, rows, [(rows - fraction * rows, rows, colors.mix(colors.card, tint, .45)),
                                                (rows - fraction * rows, min(rows - fraction * rows + .3, rows), tint)], colors.card, crisp=True)
            for x in range(1, width - 1):
                canvas.put(x, top + 1 + rows, "▔", colors.rule)
