"""首页: Logo、实时状态卡片(服务/系统/流量/节点)、节点列表与预览、快捷操作"""

from __future__ import annotations

from mscript.i18n import tr

import re
import time

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from datetime import datetime

from textual.widgets import Button, DataTable, Digits, Footer, Static

from ... import __version__
from ...core import yamlio
from ...core.describe import listener_ports, listener_security
from ...core.errors import ConfigError
from ...core.ports import listener_transports
from ...system import service, stats
from ..cards import Card, CardGrid
from ..dialogs import QRDialog
from ..base import MScreen
from ..theme import tone
from .. import motion
from ..charts import mirror, sparkline
from ..live import LiveTracker
from ..visual import (TAG_COLORS, blend, chip, code_chip, code_chip_text, human_bytes, human_duration, human_rate, ink,
                      label_width, level_tone, lines, logo, pad, relative_time, segments, short_rate, signal)
from ..components import HintBar, hint_bar
from ..widgets import header
from .common import delete_node

METHOD_NAMES = {'systemd': 'systemd', 'docker': 'Docker'}
LIVE_INTERVAL = 2.0

# 没有节点时推荐的协议: (协议, 表单初始值, 标题, 说明, 标签)
QUICK_STARTS = (
    ('vless', {'security_mode': 'reality'}, "Vless + Reality", tr('不需要域名和证书, 部署最省事'), tr('推荐')),
    ('hysteria2', {}, "Hysteria2", tr('基于 UDP, 网络不稳定时速度更好'), tr('弱网加速')),
    ('shadowsocks', {}, "Shadowsocks 2022", tr('客户端兼容性最好'), tr('兼容性好')),
    ('anytls', {}, "AnyTLS", tr('TLS 或 ShadowTLS 等伪装, 流量特征少'), tr('伪装')),
)


def status_text(method, running, version, config_file):
    """服务状态的一段文字(服务管理页面使用)"""
    if not method:
        state = ("—", "$faint")
    elif running:
        state = (tr('● 运行中'), "bold $ok")
    else:
        state = (tr('○ 未运行'), "bold $bad")
    return ink((tr('部署方式 '), "$muted"), (METHOD_NAMES.get(method, tr('未部署')), "bold $heading"),
               (tr('   状态 '), "$muted"), state,
               ("   mihomo ", "$muted"), (version or tr('未安装'), "bold $heading"),
               (tr('\n配置文件 '), "$muted"), (str(config_file), "$foreground"))


def short_version(version):
    """mihomo -v 输出中的版本号, 如 v1.19.35"""
    if not version:
        return tr('未安装')
    match = re.search(r'v\d+\.\d+\.\d+\S*', version)
    return match.group(0) if match else version


def service_card(method, running, version, process, pulse=None):
    """pulse: 0..1, 运行中圆点的明暗(呼吸动效), None 时为正常亮度"""
    if not method:
        return lines(ink((tr('○ 未部署'), "bold $faint")),
                     ink((tr('部署第一个节点后自动安装'), "$muted")))
    if running:
        dot = "bold $ok" if pulse is None else f"bold {blend(tone('ok'), tone('surface'), 0.65 * pulse)}"
        label = tr('● 运行中')
        state = [(label[:1], dot), (label[1:], "bold $ok")]
    else:
        state = [(tr('○ 未运行'), "bold $bad")]
    rows = [ink(*state, ("  " + METHOD_NAMES[method], "$muted")),
            ink(("mihomo ", "$muted"), (short_version(version), "bold $heading"))]
    if process:
        rows.append(ink((tr('运行 '), "$muted"), (human_duration(process.uptime), "$heading")))
        rows.append(ink((tr('内存 '), "$muted"), (human_bytes(process.rss), "$heading")))
    return lines(*rows)


def system_card(system, load_history=(), mem_history=()):
    if not system:
        return ink((tr('无法读取系统信息'), "$faint"))
    return lines(
        ink((system.hostname, "bold $heading")),
        ink((tr('负载 '), "$muted"), segments(system.load_fraction, 8),
            (tr(' {load1:.2f}/{cpus}核').format(load1=system.load1, cpus=system.cpus), "$heading")),
        ink((tr('内存 '), "$muted"), segments(system.mem_fraction, 8), (f" {human_bytes(system.mem_used)}", "$heading")),
        ink((tr('开机 '), "$muted"), (human_duration(system.uptime), "$heading")),
        ink(sparkline(load_history, 10, f"${level_tone(system.load_fraction)}", scale=1.0), "  ",
            sparkline(mem_history, 10, f"${level_tone(system.mem_fraction)}", scale=1.0)))


def traffic_card(state, up=0.0, down=0.0, connections=0):
    """state: 'off' 未设置外部控制器 / 'down' 无法连接 / 'ok'"""
    if state == 'off':
        return lines(ink((tr('未开启外部控制器'), "bold $muted")),
                     ink((tr('开启后在这里显示实时流量'), "$faint")),
                     ink((tr('m → 常规设置 → 外部控制器'), "$faint")))
    if state == 'down':
        return lines(ink((tr('等待外部控制器响应…'), "bold $muted")),
                     ink((tr('mihomo 未运行或地址/密钥不对'), "$faint")))
    return lines(ink((tr('↓ 下载 '), "bold $info"), (human_rate(down), "bold $heading"),
                     (tr('  连接 '), "$muted"), (str(connections), "bold $heading")),
                 ink((tr('↑ 上传 '), "bold $warn"), (human_rate(up), "bold $heading")))


def preview_text(item, live=None):
    """选中节点的预览; live 为 (连接数, 下载速率, 上传速率)"""
    listener, client, state = item.listener, item.client, item.state or {}
    transports = "/".join(t.upper() for t in listener_transports(listener))
    rows = [ink(code_chip(item.label), " ", (item.label, "bold $heading"), "  ",
                chip(transports, TAG_COLORS['transport']), " ", chip(listener_security(listener), TAG_COLORS['feature']))]
    fields = [(tr('名称'), item.name), (tr('端口'), f"{listener.get('port')} ({transports})")]
    if state.get('public_ip'):
        fields.append((tr('服务器'), state['public_ip']))
    if state.get('created'):
        fields.append((tr('部署于'), f"{str(state['created']).replace('T', ' ')[:16]}  ·  {relative_time(state['created'])}"))
    fields.append((tr('客户端'), tr('{v0} 个配置').format(v0=len(client.proxies)) if client else tr('没有保存(重新部署后可查看)')))
    if live:
        count, down, up = live
        fields.append((tr('实时'), tr('{count} 个连接 · ↓ {down} · ↑ {up}').format(
            count=count, down=human_rate(down), up=human_rate(up))))
    rows.append(ink(""))
    width = label_width([label for label, _ in fields])
    for label, value in fields:
        rows.append(ink((pad(label, width), "$muted"), (str(value), "$heading")))
    if client and client.uris:
        uri = client.uris[0]
        rows += [ink(""), ink((tr('分享链接'), "bold $heading")),
                 ink((uri if len(uri) <= 140 else uri[:137] + "…", "$info"))]
    rows.append(ink(""))
    keys = (("Enter", tr('详情')), ("c", tr('复制链接')), ("y", tr('复制 YAML')), ("v", tr('二维码')))
    for index in range(0, len(keys), 2):
        parts = []
        for key, label in keys[index:index + 2]:
            parts += [(f" {key:^5} ", "bold $on-signal on $signal"), (" " + pad(label, 12), "$foreground")]
        rows.append(ink(*parts))
    return lines(*rows)


def quick_card(title, description, tag):
    return lines(ink((title, "bold $heading"), "  ", signal(tag) if tag == tr('推荐') else chip(tag, TAG_COLORS['feature'])),
                 ink((description, "$muted")))


def greeting():
    hour = datetime.now().hour
    if 5 <= hour < 12:
        return tr('早上好')
    if 12 <= hour < 18:
        return tr('下午好')
    return tr('晚上好')


def node_state(item, running, ports):
    """节点状态: ('ok', 监听中) / ('bad', 未监听) / ('off', 已停止); ports 为 None 时未知"""
    if not running:
        return 'off', tr('已停止')
    if ports is None:
        return 'off', "—"
    port = item.listener.get('port')
    try:
        port = int(port)
    except (TypeError, ValueError):
        return 'off', "—"
    return ('ok', tr('监听中')) if port in ports else ('bad', tr('未监听'))


class DashboardScreen(MScreen):
    SUB_TITLE = tr('首页')
    BINDINGS = [
        Binding('n', 'deploy', tr('部署节点')),
        Binding('m', 'modules', tr('配置模块')),
        Binding('o', 'overview', tr('分流总览')),
        Binding('k', 'connections', tr('实时连接')),
        Binding('s', 'service', tr('服务管理')),
        Binding('l', 'logs', tr('日志')),
        Binding('b', 'subscription', tr('订阅链接')),
        Binding('c', 'copy_uri', tr('复制链接')),
        Binding('y', 'copy_yaml', tr('复制 YAML'), show=False),
        Binding('v', 'show_qr', tr('二维码')),
        Binding('d', 'delete', tr('删除节点'), show=False),
        Binding('r', 'refresh', tr('刷新'), show=False),
        Binding('q', 'app.quit', tr('退出')),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.items = {}
        self.method = None
        self.version = None
        self.running = False
        self.meter = stats.TrafficMeter(history=240)
        self.tracker = LiveTracker()
        self.mihomo_pid = None
        self.process = None
        self.ports = None
        self.per_node = {}
        self.load_history = []
        self.mem_history = []
        self.traffic_state = 'off'
        self.rates = (0.0, 0.0, 0)
        self.pulse = 0
        self.columns = []

    # ============================= 布局 =============================

    def compose(self):
        yield header()
        with Horizontal(id='banner'):
            yield Static(logo(), id='logo')
            yield Static(id='tagline')
        with Horizontal(id='cards'):
            with Vertical(id='card-service', classes='stat-card'):
                yield Static(id='status')
            with Vertical(id='card-system', classes='stat-card'):
                yield Static(id='system')
            with Vertical(id='card-traffic', classes='stat-card'):
                yield Static(id='traffic')
                yield Static(id='traffic-spark')
            with Horizontal(id='card-nodes', classes='stat-card'):
                yield Digits('0', id='node-count')
                yield Static(id='nodes-info')
        with Horizontal(id='main'):
            with Vertical(id='nodes-pane'):
                yield DataTable(id='nodes', cursor_type='row', zebra_stripes=True)
                with VerticalScroll(id='welcome'):
                    yield Static(id='welcome-title')
                    cards = [Card(key, quick_card(title, description, tag), search_text=title, id=f"quick-{index}",
                                  classes='card')
                             for index, (key, _, title, description, tag) in enumerate(QUICK_STARTS)]
                    cards.append(Card('*', quick_card(tr('全部 13 种协议'), tr('浏览并选择任意协议'), tr('更多')),
                                      id='quick-all', classes='card'))
                    yield CardGrid(*cards, id='quick-starts', card_width=32, card_height=4)
            yield Static(id='preview')
        yield hint_bar()
        with Horizontal(id='actions'):
            yield Button(tr('✚ 部署节点'), variant='primary', id='act-deploy')
            yield Button(tr('◈ 配置模块'), id='act-modules')
            yield Button(tr('◉ 分流总览'), id='act-overview')
            yield Button(tr('⇅ 实时连接'), id='act-connections')
            yield Button(tr('▶ 服务管理'), id='act-service')
            yield Button(tr('≡ 实时日志'), id='act-logs')
            yield Button(tr('⇪ 订阅链接'), id='act-subscription')
        yield Footer()

    def on_mount(self):
        titles = {'#card-service': tr('◆ 服务'), '#card-system': tr('◆ 系统'), '#card-traffic': tr('◆ 实时流量'),
                  '#card-nodes': tr('◆ 节点')}
        for selector, title in titles.items():
            self.query_one(selector).border_title = title
        self.query_one('#preview').border_title = tr('节点预览')
        self.update_tagline()
        self.columns = self.query_one('#nodes', DataTable).add_columns(
            tr('名称'), tr('协议'), tr('端口'), tr('状态'), tr('实时'), tr('安全层 / 伪装'))
        self.query_one('#traffic', Static).update(traffic_card('off'))
        self.query_one('#traffic-spark').display = False
        self.update_layout()
        self.action_refresh()
        self.set_interval(LIVE_INTERVAL, self.collect_live)
        if motion.allowed(self.app, 'full'):
            self.set_interval(0.15, self.breathe)

    def on_screen_resume(self):
        self.action_refresh()

    def restyle(self):
        self.query_one('#logo', Static).update(logo())
        self.load_nodes()
        self.show_service()

    def on_resize(self):
        self.update_layout()

    def update_layout(self):
        width, height = self.size.width or self.app.size.width, self.size.height or self.app.size.height
        self.set_class(width < 110, '-narrow')
        self.set_class(height < 30, '-short')

    # ============================= 状态一句话 =============================

    def status_sentence(self):
        """(语义色, 一句话状态); 有需要处理的问题时语义色为 bad / warn"""
        if not self.method:
            if self.items:
                return 'warn', tr('节点已写入配置, 但还没有检测到 mihomo 部署 · 按 s 查看服务')
            return 'warn', tr('还没有部署 mihomo · 按 n 部署第一个节点')
        if not self.running:
            return 'bad', tr('mihomo 未运行 · 按 s 前往服务管理重启')
        silent = [name for name, item in self.items.items() if node_state(item, True, self.ports)[0] == 'bad']
        if silent:
            return 'bad', tr('{n} 个节点没有在监听端口: {names} · 按 l 查看日志').format(
                n=len(silent), names=", ".join(silent[:3]))
        uptime = human_duration(self.process.uptime) if self.process else ''
        text = tr('一切正常 · {n} 个节点在线').format(n=len(self.items))
        if uptime:
            text += tr(' · mihomo 已运行 {uptime}').format(uptime=uptime)
        return 'ok', text

    def update_tagline(self):
        level, sentence = self.status_sentence()
        symbol = {'ok': "●", 'warn': "▲", 'bad': "●"}[level]
        self.query_one('#tagline', Static).update(lines(
            ink((tr('Mihomo 服务端部署与管理'), "bold $heading"), "  ", (f"v{__version__}", "$muted")),
            ink((f"{greeting()}  ", "$muted"), (f"{symbol} ", f"bold ${level}"), (sentence, f"${level}"))))
        hint = self.query_one('#hint', HintBar)
        if level == 'bad' and self.items:
            hint.urgent(sentence)
        elif self.items:
            hint.calm(tr('↑↓ 选择节点 · Enter 详情 · c 复制链接 · v 二维码 · k 实时连接 · m 配置分流、出站、DNS 等模块'))

    # ============================= 数据 =============================

    def action_refresh(self):
        self.load_nodes()
        self.load_status()
        self.collect_live()

    def load_nodes(self):
        table = self.query_one('#nodes', DataTable)
        hint = self.query_one('#hint', HintBar)
        current = self.selected_name()
        table.clear()
        self.items = {}
        try:
            items = self.ctx.listeners()
        except ConfigError as e:
            hint.urgent(tr('无法读取 config.yaml: {e}').format(e=e))
            items = []
        for item in items:
            self.items[item.name] = item
            protocol = code_chip_text(item.label)
            protocol.append(f" {item.label}", style=tone('heading'))
            table.add_row(
                Text(item.name, style=f"bold {tone('heading')}"), protocol,
                Text(listener_ports(item.listener), style=tone('foreground')),
                self.state_cell(item), self.live_cell(item.name),
                Text(listener_security(item.listener), style=tone('muted')),
                key=item.name)
        names = list(self.items)
        if current in names:
            table.move_cursor(row=names.index(current))
        has_nodes = bool(items)
        self.set_class(not has_nodes, '-empty')
        self.query_one('#node-count', Digits).update(str(len(items)))
        kinds = len({item.label for item in items})
        chips = [code_chip(label) for label in sorted({item.label for item in items})][:6]
        self.query_one('#nodes-info', Static).update(lines(
            ink((tr('个节点'), "bold $heading")),
            ink((tr('{kinds} 种协议').format(kinds=kinds), "$muted")),
            ink((tr('{v0} 条分流规则').format(v0=self.rule_count()), "$muted")),
            ink(*[part for chip_ in chips for part in (chip_, " ")])))
        focused = self.focused
        if has_nodes:
            self.show_preview()
            if focused is None or isinstance(focused, Card):
                table.focus()
            motion.stagger([table], dx=0, dy=1)
        else:
            if focused is None or focused is table:
                self.query_one('#quick-starts', CardGrid).focus_first()
            hint.urgent(tr('尚未部署任何节点, 按 n 部署 · m 配置分流、出站、DNS 等模块'))
            self.query_one('#welcome-title', Static).update(lines(
                ink(("▌", "$signal"), (tr(' 还没有部署节点'), "bold $heading")),
                ink((tr('选择一个开始(方向键 + Enter, 或鼠标点击):'), "$muted"))))
            motion.stagger(list(self.query('#quick-starts Card')), dx=0, dy=1)
        self.update_tagline()

    def state_cell(self, item):
        state, label = node_state(item, self.running, self.ports)
        symbol = {'ok': "●", 'bad': "▲"}.get(state, "○")
        return Text(f"{symbol} {label}", style=f"bold {tone(state)}" if state != 'off' else tone('faint'))

    def live_cell(self, name):
        count, down, up = self.per_node.get(name, (0, 0.0, 0.0))
        if self.traffic_state != 'ok':
            return Text("—", style=tone('faint'))
        text = Text(f"{count:>3} ", style=f"bold {tone('heading')}")
        text.append(f"↓{short_rate(down):>5}", style=tone('info'))
        return text

    def rule_count(self):
        try:
            return len(self.ctx.session().rules())
        except ConfigError:
            return 0

    @work(thread=True, exclusive=True, group='dashboard-status')
    def load_status(self):
        method, running, version = self.ctx.service_info()
        self.app.call_from_thread(self.show_status, method, running, version)

    def show_status(self, method, running, version):
        self.method, self.running, self.version = method, running, version
        self.app.set_service_state(method, running)
        self.show_service()
        self.update_tagline()

    @work(thread=True, exclusive=True, group='dashboard-live')
    def collect_live(self):
        method = self.ctx.deployment()
        running = service.is_running(method, self.ctx.runner) if method else False
        system = stats.system_stats(self.ctx.proc)
        process = None
        if running:
            if not self.mihomo_pid or not stats.process_stats(self.mihomo_pid, self.ctx.proc):
                self.mihomo_pid = stats.find_process("mihomo", self.ctx.proc)
            process = stats.process_stats(self.mihomo_pid, self.ctx.proc) if self.mihomo_pid else None
        endpoint = self.ctx.controller()
        snapshot = self.tracker.fetch(self.ctx) if endpoint and running else None
        try:
            ports = set(self.ctx.local_ports())
        except Exception:
            ports = None
        self.app.call_from_thread(self.show_live, method, running, system, process, endpoint, snapshot, ports)

    def show_live(self, method, running, system, process, endpoint, snapshot, ports):
        self.method, self.running, self.process, self.ports = method, running, process, ports
        self.app.set_service_state(method, running)
        self.show_service()
        if system:
            self.load_history = (self.load_history + [system.load_fraction])[-30:]
            self.mem_history = (self.mem_history + [system.mem_fraction])[-30:]
        self.query_one('#system', Static).update(system_card(system, self.load_history, self.mem_history))
        spark = self.query_one('#traffic-spark', Static)
        traffic_label = self.query_one('#traffic', Static)
        if not endpoint:
            self.traffic_state = 'off'
            traffic_label.update(traffic_card('off'))
            spark.display = False
        else:
            totals = stats.TrafficTotals(snapshot.upload_total, snapshot.download_total,
                                         len(snapshot.connections)) if snapshot else None
            up, down = self.meter.update(totals, time.monotonic())
            if snapshot is None:
                self.traffic_state = 'down'
                traffic_label.update(traffic_card('down'))
                spark.display = False
            else:
                self.traffic_state = 'ok'
                self.rates = (up, down, len(snapshot.connections))
                self.per_node = snapshot.by_inbound()
                traffic_label.update(traffic_card('ok', up, down, len(snapshot.connections)))
                spark.display = True
                width = max((spark.size.width or 30), 10)
                spark.update(mirror(self.meter.down_rates, self.meter.up_rates, width, height_top=2,
                                    height_bottom=1))
        self.refresh_cells()
        self.show_preview()
        self.update_tagline()

    def refresh_cells(self):
        """只更新状态和实时两列(不重建表格, 保留光标位置)"""
        table = self.query_one('#nodes', DataTable)
        if len(self.columns) < 5:
            return
        for name, item in self.items.items():
            try:
                table.update_cell(name, self.columns[3], self.state_cell(item))
                table.update_cell(name, self.columns[4], self.live_cell(name), update_width=True)
            except Exception:
                continue

    def show_service(self, pulse=None):
        self.query_one('#status', Static).update(
            service_card(self.method, self.running, self.version, self.process, pulse=pulse))

    def breathe(self):
        """运行中的状态圆点缓慢明暗变化"""
        if not self.running or self.app.screen is not self:
            return
        self.pulse = (self.pulse + 1) % 24
        self.show_service(pulse=abs(12 - self.pulse) / 12)

    # ============================= 节点预览 =============================

    def selected_name(self):
        table = self.query_one('#nodes', DataTable)
        if table.row_count == 0:
            return None
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        return row_key.value

    def selected_item(self):
        name = self.selected_name()
        return self.items.get(name) if name else None

    @on(DataTable.RowHighlighted, '#nodes')
    def _highlighted(self):
        self.show_preview()

    def show_preview(self):
        item = self.selected_item()
        preview = self.query_one('#preview', Static)
        if item:
            preview.update(preview_text(item, self.per_node.get(item.name) if self.traffic_state == 'ok' else None))
            preview.border_title = tr('节点预览 · {name}').format(name=item.name)

    # ============================= 操作 =============================

    @on(DataTable.RowSelected, '#nodes')
    def _open(self, event):
        self.app.open_node(event.row_key.value)

    @on(Card.Selected, '#quick-starts Card')
    def _quick_start(self, event):
        if event.card.key == '*':
            self.action_deploy()
            return
        index = int(event.card.id.split('-')[1])
        key, values = QUICK_STARTS[index][:2]
        self.app.deploy_protocol(key, values=values)

    @on(Button.Pressed, '#actions Button')
    def _action_button(self, event):
        getattr(self, f"action_{event.button.id.removeprefix('act-')}")()

    def action_deploy(self):
        self.app.open_screen('deploy')

    def action_modules(self):
        self.app.open_screen('modules')

    def action_overview(self):
        self.app.open_module('overview')

    def action_connections(self):
        self.app.open_screen('connections')

    def action_service(self):
        self.app.open_screen('service')

    def action_logs(self):
        self.app.open_screen('logs')

    def action_subscription(self):
        self.app.open_module('subscription')

    def action_delete(self):
        name = self.selected_name()
        if not name:
            self.notify(tr('没有可删除的节点'), severity='warning')
            return
        delete_node(self, self.ctx, name, on_done=self.action_refresh)

    def _client(self):
        item = self.selected_item()
        if not item:
            self.notify(tr('还没有节点'), severity='warning')
            return None, None
        if not item.client:
            self.notify(tr('{name} 没有保存的客户端配置').format(name=item.name), severity='warning')
            return item, None
        return item, item.client

    def action_copy_uri(self):
        item, client = self._client()
        if not client:
            return
        if not client.uris:
            self.notify(tr('{label} 没有通用的分享链接, 按 y 复制 YAML').format(label=item.label), severity='warning')
            return
        self.app.copy_to_clipboard("\n".join(client.uris))
        motion.flash(self.query_one('#preview'), "$ok")
        self.notify(tr('已复制 {name} 的分享链接').format(name=item.name))

    def action_copy_yaml(self):
        item, client = self._client()
        if client:
            self.app.copy_to_clipboard(yamlio.dump_block(client.proxies))
            motion.flash(self.query_one('#preview'), "$ok")
            self.notify(tr('已复制 {name} 的客户端 YAML').format(name=item.name))

    def action_show_qr(self):
        item, client = self._client()
        if not client:
            return
        if not client.uris:
            self.notify(tr('{label} 没有通用的分享链接, 无法生成二维码').format(label=item.label), severity='warning')
            return
        self.app.push_screen(QRDialog(f"{item.label} · {item.name}", client.uris))
