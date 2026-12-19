"""实时连接: 通过外部控制器读取当前连接, 按速率 / 流量 / 时长排序, 按目标、节点、出站筛选; 出站占比与速率趋势"""

from __future__ import annotations

from mscript.i18n import tr

import time

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import DataTable, Footer, Input, Static

from ...system import stats
from ..base import MScreen
from ..charts import mirror, stacked
from ..components import HintBar, hint_bar
from ..live import LiveTracker
from ..theme import tone
from ..visual import (code_chip, code_chip_text, color_for, human_bytes, human_duration, human_rate, ink, lines,
                      parse_time, seconds_since, short_rate)

INTERVAL = 2.0
SORTS = (('speed', tr('速率')), ('traffic', tr('流量')), ('time', tr('时长')))


class ConnectionsScreen(MScreen):
    SUB_TITLE = tr('实时连接')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('slash', 'search', tr('筛选')),
        Binding('s', 'sort', tr('切换排序')),
        Binding('p', 'pause', tr('暂停/继续')),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.tracker = LiveTracker()
        self.meter = stats.TrafficMeter(history=240)
        self.snapshot = None
        self.sort = 'speed'
        self.paused = False
        self.query_text = ''
        self.state = 'loading'

    def compose(self):
        from ..widgets import header
        yield header()
        with Horizontal(id='conn-top'):
            yield Static(id='conn-summary', classes='panel')
            yield Static(id='conn-chart', classes='panel')
        with Horizontal(id='conn-bar'):
            yield Static(id='conn-status')
            yield Input(placeholder=tr('/ 筛选: 目标、节点、出站或规则'), id='conn-filter')
        yield DataTable(id='conns', cursor_type='row', zebra_stripes=True)
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#conn-summary').border_title = tr('出站分布')
        self.query_one('#conn-chart').border_title = tr('总速率')
        self.query_one('#conns', DataTable).add_columns(
            tr('目标'), tr('网络'), tr('节点'), tr('出站链路'), tr('规则'), tr('↓ 速率'), tr('↑ 速率'), tr('流量'), tr('时长'))
        self.query_one('#conns', DataTable).focus()
        self.show_state()
        self.fetch()
        self.set_interval(INTERVAL, self.fetch)

    def restyle(self):
        self.render_all()

    @work(thread=True, exclusive=True, group='connections')
    def fetch(self):
        if self.paused:
            return
        if not self.ctx.controller():
            self.app.call_from_thread(self.show_snapshot, None, 'off')
            return
        snapshot = self.tracker.fetch(self.ctx)
        self.app.call_from_thread(self.show_snapshot, snapshot, 'ok' if snapshot else 'down')

    def show_snapshot(self, snapshot, state):
        self.state = state
        if snapshot is not None:
            self.snapshot = snapshot
            self.meter.update(stats.TrafficTotals(snapshot.upload_total, snapshot.download_total,
                                                  len(snapshot.connections)), time.monotonic())
        self.render_all()

    def show_state(self):
        parts = [(tr(' ⏸ 已暂停 '), "bold $on-signal on $signal")] if self.paused else \
            [(tr(' ● 实时 '), "bold $surface on $ok")]
        label = dict(SORTS)[self.sort]
        parts.append((tr('  排序: {label}').format(label=label), "bold $heading"))
        if self.query_text:
            parts.append((tr('  筛选: {query_text}').format(query_text=self.query_text), "bold $info"))
        self.query_one('#conn-status', Static).update(ink(*parts))

    def render_all(self):
        self.show_state()
        hint = self.query_one('#hint', HintBar)
        table = self.query_one('#conns', DataTable)
        if self.state == 'off':
            hint.urgent(tr('未开启外部控制器: 在 m → 常规设置 → 外部控制器 中开启后, 这里会显示实时连接'))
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
        groups = sorted(snapshot.by_outbound().items(), key=lambda item: -item[1][0])
        width = max((self.query_one('#conn-summary').size.width or 50) - 4, 20)
        rows = [stacked([(count, color_for(name)) for name, (count, _, _) in groups], width)] if groups else \
            [ink((tr('当前没有连接'), "$muted"))]
        for name, (count, down, up) in groups[:4]:
            rows.append(ink(code_chip(name), (f" {name[:14]:<14}", "bold $heading"), (f" {count:>3} ", "$heading"),
                            (tr('个连接'), "$muted"), (f"  ↓ {human_rate(down)}", "$info")))
        self.query_one('#conn-summary', Static).update(lines(*rows))
        chart_width = max((self.query_one('#conn-chart').size.width or 40) - 4, 10)
        down = self.meter.down_rates[-1] if self.meter.down_rates else 0
        up = self.meter.up_rates[-1] if self.meter.up_rates else 0
        self.query_one('#conn-chart', Static).update(lines(
            ink((tr('↓ 下载 '), "bold $info"), (human_rate(down), "bold $heading"), "  ",
                (tr('↑ 上传 '), "bold $warn"), (human_rate(up), "bold $heading")),
            mirror(self.meter.down_rates, self.meter.up_rates, chart_width, height_top=2, height_bottom=1)))

    def visible(self, conn):
        if not self.query_text:
            return True
        text = f"{conn.host} {conn.inbound} {conn.route} {conn.rule}".lower()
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
        for conn in conns[:500]:
            route = code_chip_text(conn.outbound)
            route.append(f" {conn.route}", style=tone('heading'))
            started = parse_time(conn.start)
            down = Text(f"{short_rate(conn.down_rate):>6} ", style=f"bold {tone('info')}" if conn.down_rate else tone('faint'))
            down.append("▮" * max(0, round(conn.down_rate / peak * 5)), style=tone('info'))
            table.add_row(
                Text(conn.host, style=f"bold {tone('heading')}"),
                Text(conn.network.upper(), style=tone('muted')),
                Text(conn.inbound or "—", style=tone('foreground')), route,
                Text(conn.rule, style=tone('muted')), down,
                Text(f"{short_rate(conn.up_rate):>6}", style=tone('warn') if conn.up_rate else tone('faint')),
                Text(human_bytes(conn.download + conn.upload), style=tone('foreground')),
                Text(human_duration(seconds_since(started)) if started else "—", style=tone('muted')),
                key=conn.id)
        ids = [conn.id for conn in conns[:500]]
        if current in ids:
            table.move_cursor(row=ids.index(current), animate=False)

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

    def action_pause(self):
        self.paused = not self.paused
        self.show_state()
