"""实时连接: 流量图、谁在用、所有连接; 选中一个连接时说明它从哪来、为什么走这条线"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import DataTable, Footer, Input, Static

from ..base import MScreen
from ..components import HintBar, hint_bar
from ..flow import TrafficChart
from ..ruletext import describe_live
from ..theme import tone
from ..usage import ConnectionPanel, DevicesPanel
from ..visual import clock_text, code_chip_text, human_bytes, human_rate, ink, parse_time, seconds_since, short_rate

SORTS = (('speed', tr('速率')), ('traffic', tr('流量')), ('time', tr('时长')))


class ConnectionsScreen(MScreen):
    SECTION = 'connections'
    SUB_TITLE = tr('实时连接')
    BINDINGS = [
        Binding('escape', 'back', tr('返回')),
        Binding('slash', 'search', tr('筛选')),
        Binding('s', 'sort', tr('切换排序')),
        Binding('d', 'only_device', tr('只看这台设备')),
        Binding('p', 'pause', tr('暂停/继续')),
        Binding('e', 'enable_live', tr('开启实时数据'), show=False),
    ]
    GUIDE = (
        ('#conn-chart', tr('总流量'), tr('颜色代表去向。鼠标移到图上可以看那一刻的数值。')),
        ('#conn-devices', tr('谁在用'), tr('每一行是一台设备, 底色越长占的带宽越多。点一下只看它的连接。')),
        ('#conns', tr('所有连接'), tr('最费流量的在最前面。按 ↑↓ 选一个, 按 d 只看同一台设备, 按 / 输入网站名来找。')),
        ('#conn-detail', tr('选中的连接'), tr('从哪台设备来, 符合哪条规则, 所以走了哪条线。')),
    )

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.snapshot = None
        self.devices, self.shown = [], []
        self.sort = 'speed'
        self.paused = False
        self.query_text = ''
        self.device = None          # 只看这台设备
        self.state = 'loading'

    def compose(self):
        from ..widgets import header
        yield header()
        with Horizontal(id='conn-top'):
            yield TrafficChart(self.app.hub, id='conn-chart', classes='box')
            yield DevicesPanel(id='conn-devices', classes='box')
        with Horizontal(id='conn-bar'):
            yield Static(id='conn-status')
            yield Input(placeholder=tr('/ 筛选: 目标、节点、出站或规则'), id='conn-filter')
        yield DataTable(id='conns', cursor_type='row', zebra_stripes=True)
        yield ConnectionPanel(id='conn-detail', classes='box')
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#conns', DataTable).add_columns(
            tr('网站'), tr('设备'), tr('节点'), tr('去向'), tr('符合的规则'), tr('↓ 速率'), tr('↑ 速率'), tr('流量'), tr('时长'))
        self.query_one('#conns', DataTable).focus()
        self.show_state()

    def restyle(self):
        super().restyle()
        self.render_all()

    def live_update(self):
        super().live_update()
        hub = self.app.hub
        if self.is_mounted and not self.paused:
            self.show_snapshot(hub.snapshot, hub.state if hub.reading else 'loading')

    def show_snapshot(self, snapshot, state):
        first = self.snapshot is None and snapshot is not None
        self.state = state
        if snapshot is not None:
            self.snapshot = snapshot
        self.render_all()
        if first:
            # 表格在第一批内容加入之后才算出列宽, 需要按新的列宽再画一次
            self.call_after_refresh(self.render_all)

    def show_state(self):
        parts = [(tr(' 已暂停 '), "bold $on-signal on $signal")] if self.paused else \
            [(tr(' ● 实时 '), "bold $surface on $ok")] if self.state == 'ok' else [(f" ○ {tr('未开启实时数据')} ", "$muted on $panel")]
        label = dict(SORTS)[self.sort]
        parts.append((tr('  排序: {label}').format(label=label), "bold $heading"))
        if self.query_text:
            parts.append((tr('  筛选: {query_text}').format(query_text=self.query_text), "bold $info"))
        if self.device:
            parts.append((tr('  只看 {device}, 按 Esc 看全部').format(device=self.device), "bold $info"))
        self.query_one('#conn-status', Static).update(ink(*parts))

    def render_all(self):
        self.show_state()
        hint = self.query_one('#hint', HintBar)
        table = self.query_one('#conns', DataTable)
        if self.state == 'off':
            hint.urgent(tr('还没有开启实时数据: 按 e 一键开启, 这里就会显示每个连接'))
            self.query_one('#conn-devices', DevicesPanel).show([], live=False)
            table.clear()
            return
        if self.state == 'down':
            hint.urgent(tr('外部控制器没有响应: mihomo 未运行或地址/密钥不对'))
            return
        snapshot = self.snapshot
        if snapshot is None:
            hint.calm(tr('正在读取连接…'))
            return
        self.render_summary(snapshot)
        self.render_table(snapshot)
        hint.calm(tr('共 {n} 个连接 · s 切换排序 · / 筛选 · p 暂停').format(n=len(snapshot.connections)))

    def render_summary(self, snapshot):
        hub = self.app.hub
        sample = hub.samples[-1] if hub.samples else None
        facts = [(tr('上传'), human_rate(sample.up if sample else 0)), (tr('平均'), human_rate(hub.average())),
                 (tr('累计'), f"↓ {human_bytes(snapshot.download_total)}"), ('', f"↑ {human_bytes(snapshot.upload_total)}"),
                 (tr('连接'), (tr('{n} 个 · {m} 台设备').format(n=len(snapshot.connections), m=len(snapshot.sources())),
                               str(len(snapshot.connections))))]
        order = sorted(snapshot.by_outbound(), key=lambda name: name == 'DIRECT', reverse=True)
        self.query_one('#conn-chart', TrafficChart).show(order, facts)
        devices = {}
        for conn in snapshot.connections:
            entry = devices.setdefault(conn.source or "?", [set(), 0, 0.0, 0])
            entry[0].add(conn.inbound or tr('其它入站'))
            entry[1] += 1
            entry[2] += conn.down_rate + conn.up_rate
            entry[3] += conn.download + conn.upload
        self.devices = sorted(((address, sorted(nodes), count, rate, total) for address, (nodes, count, rate, total) in devices.items()),
                              key=lambda item: -item[3])
        self.query_one('#conn-devices', DevicesPanel).show(self.devices, self.device)

    def visible(self, conn):
        if self.device and conn.source != self.device:
            return False
        if not self.query_text:
            return True
        text = f"{conn.host} {conn.source} {conn.inbound} {conn.route} {conn.rule} {describe_live(conn.rule)}".lower()
        return all(word in text for word in self.query_text.lower().split())

    def render_table(self, snapshot):
        table = self.query_one('#conns', DataTable)
        current = None
        if table.row_count:
            current = table.coordinate_to_cell_key(table.cursor_coordinate)[0].value
        conns = [conn for conn in snapshot.connections if self.visible(conn)]
        if self.sort == 'speed':
            conns.sort(key=lambda c: -(c.down_rate + c.up_rate))
        elif self.sort == 'traffic':
            conns.sort(key=lambda c: -(c.download + c.upload))
        else:
            conns.sort(key=lambda c: c.start)
        table.clear()
        peak = max([c.down_rate for c in conns] + [1])
        labels = {item.name: item.label for item in self.app.setup.nodes}
        for conn in conns[:500]:
            route = code_chip_text(conn.outbound)
            route.append(f" {conn.route}", style=tone('heading'))
            started = parse_time(conn.start)
            down = Text(f"{short_rate(conn.down_rate):>6} ", style=f"bold {tone('down')}" if conn.down_rate else tone('faint'))
            down.append("▮" * max(0, round(conn.down_rate / peak * 5)), style=tone('down'))
            label = labels.get(conn.inbound)
            inbound = code_chip_text(label) if label else Text()
            inbound.append(f" {conn.inbound or '—'}", style=tone('foreground'))
            table.add_row(
                Text(conn.host.removesuffix(":443"), style=f"bold {tone('heading')}"),
                Text(conn.source or "—", style=tone('muted')),
                inbound, route,
                Text(describe_live(conn.rule) if conn.rule else "—", style=tone('muted')), down,
                Text(f"{short_rate(conn.up_rate):>6}", style=tone('up') if conn.up_rate else tone('faint')),
                Text(human_bytes(conn.download + conn.upload), style=tone('foreground')),
                Text(clock_text(seconds_since(started)) if started else "—", style=tone('muted')),
                key=conn.id)
        self.shown = conns[:500]
        ids = [conn.id for conn in self.shown]
        if current in ids:
            table.move_cursor(row=ids.index(current), animate=False)
        self.show_detail()

    @property
    def selected(self):
        table = self.query_one('#conns', DataTable)
        row = table.cursor_row
        return self.shown[row] if table.row_count and row < len(self.shown) else None

    @on(DataTable.RowHighlighted, '#conns')
    def show_detail(self):
        self.query_one('#conn-detail', ConnectionPanel).show(self.selected)

    def action_device(self, index):
        """只看「谁在用」里的一台设备, 再点一次看全部"""
        if index < len(self.devices):
            address = self.devices[index][0]
            self.device = None if self.device == address else address
            self.render_all()

    def action_only_device(self):
        conn = self.selected
        if self.device:
            self.device = None
        elif conn is not None:
            self.device = conn.source
        self.render_all()

    def action_back(self):
        """先取消筛选, 再返回"""
        if self.device or self.query_text:
            self.device = None
            self.query_one('#conn-filter', Input).value = ''
            self.render_all()
            self.query_one('#conns', DataTable).focus()
        else:
            self.app.pop_screen()

    def action_search(self):
        self.query_one('#conn-filter', Input).focus()

    @on(Input.Changed, '#conn-filter')
    def _filter(self, event):
        self.query_text = event.value.strip()
        self.render_all()

    @on(Input.Submitted, '#conn-filter')
    def _filter_done(self):
        self.query_one('#conns', DataTable).focus()

    def action_sort(self):
        keys = [key for key, _ in SORTS]
        self.sort = keys[(keys.index(self.sort) + 1) % len(keys)]
        self.render_all()

    def action_enable_live(self):
        self.app.home.action_enable_live()

    def action_pause(self):
        self.paused = not self.paused
        self.show_state()
