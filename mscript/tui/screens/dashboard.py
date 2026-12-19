"""首页: Logo、实时状态卡片(服务/系统/流量/节点)、节点列表与预览、快捷操作"""

from __future__ import annotations

from mscript.i18n import tr

import re
import time

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, DataTable, Digits, Footer, Sparkline, Static

from ... import __version__
from ...core import yamlio
from ...core.describe import listener_ports, listener_security
from ...core.errors import ConfigError
from ...core.ports import listener_transports
from ...system import service, stats
from ..cards import Card, CardGrid
from ..dialogs import QRDialog
from ..visual import (badge, badges, color_for, human_bytes, human_duration, human_rate, label_width, logo,
                      meter, pad)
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
    text = Text()
    text.append(tr('部署方式 '), style='bold')
    text.append(METHOD_NAMES.get(method, tr('未部署')))
    text.append(tr('   状态 '), style='bold')
    if not method:
        text.append("—")
    elif running:
        text.append(tr('● 运行中'), style='green')
    else:
        text.append(tr('○ 未运行'), style='red')
    text.append("   mihomo ", style='bold')
    text.append(version or tr('未安装'))
    text.append(tr('\n配置文件 '), style='bold')
    text.append(str(config_file))
    return text


def short_version(version):
    """mihomo -v 输出中的版本号, 如 v1.19.35"""
    if not version:
        return tr('未安装')
    match = re.search(r'v\d+\.\d+\.\d+\S*', version)
    return match.group(0) if match else version


def service_card(method, running, version, process):
    text = Text()
    if not method:
        text.append(tr('○ 未部署\n'), style='bold #94A3B8')
        text.append(tr('部署第一个节点后自动安装\n'), style='#64748B')
    elif running:
        text.append(tr('● 运行中'), style='bold #34D399')
        text.append(f"  {METHOD_NAMES[method]}\n")
    else:
        text.append(tr('○ 未运行'), style='bold #F87171')
        text.append(f"  {METHOD_NAMES[method]}\n")
    text.append("mihomo ", style='#94A3B8')
    text.append(f"{short_version(version)}\n")
    if process:
        text.append(tr('运行 '), style='#94A3B8')
        text.append(human_duration(process.uptime))
        text.append(tr('\n内存 '), style='#94A3B8')
        text.append(human_bytes(process.rss))
    return text


def system_card(system):
    text = Text()
    if not system:
        text.append(tr('无法读取系统信息'), style='#64748B')
        return text
    text.append(f"{system.hostname}\n", style='bold')
    text.append(tr('负载 '), style='#94A3B8')
    text.append_text(meter(system.load_fraction, 10))
    text.append(tr(' {load1:.2f}/{cpus}核\n').format(load1=system.load1, cpus=system.cpus))
    text.append(tr('内存 '), style='#94A3B8')
    text.append_text(meter(system.mem_fraction, 10))
    text.append(f" {human_bytes(system.mem_used)}\n")
    text.append(tr('开机 '), style='#94A3B8')
    text.append(human_duration(system.uptime))
    return text


def traffic_card(state, up=0.0, down=0.0, connections=0):
    """state: 'off' 未设置外部控制器 / 'down' 无法连接 / 'ok'"""
    text = Text()
    if state == 'off':
        text.append(tr('未开启外部控制器\n'), style='#94A3B8')
        text.append(tr('开启后在这里显示实时流量\n'), style='#64748B')
        text.append(tr('m → 常规设置 → 外部控制器'), style='#64748B')
    elif state == 'down':
        text.append(tr('等待外部控制器响应…\n'), style='#94A3B8')
        text.append(tr('mihomo 未运行或地址/密钥不对'), style='#64748B')
    else:
        text.append(tr('↑ 上传 '), style='bold #F472B6')
        text.append(human_rate(up))
        text.append(tr('\n↓ 下载 '), style='bold #38BDF8')
        text.append(human_rate(down))
        text.append(tr('  连接 '), style='#94A3B8')
        text.append(str(connections))
    return text


def preview_text(item):
    """选中节点的预览"""
    listener, client, state = item.listener, item.client, item.state or {}
    transports = "/".join(t.upper() for t in listener_transports(listener))
    text = Text()
    text.append_text(badges(badge(item.label, color_for(item.label)), badge(transports, "#38BDF8"),
                            badge(listener_security(listener), "#A78BFA")))
    rows = [(tr('名称'), item.name), (tr('端口'), f"{listener.get('port')} ({transports})")]
    if state.get('public_ip'):
        rows.append((tr('服务器'), state['public_ip']))
    if state.get('created'):
        rows.append((tr('部署于'), str(state['created']).replace('T', ' ')[:16]))
    rows.append((tr('客户端'), tr('{v0} 个配置').format(v0=len(client.proxies)) if client else tr('没有保存(重新部署后可查看)')))
    text.append("\n")
    width = label_width([label for label, _ in rows])
    for label, value in rows:
        text.append("\n" + pad(label, width), style='#94A3B8')
        text.append(str(value))
    if client and client.uris:
        uri = client.uris[0]
        text.append(tr('\n\n分享链接\n'), style='bold')
        text.append(uri if len(uri) <= 140 else uri[:137] + "…", style='#38BDF8')
    text.append("\n")
    for index, (key, label) in enumerate((("Enter", tr('详情')), ("c", tr('复制链接')), ("y", tr('复制 YAML')), ("v", tr('二维码')))):
        text.append("\n" if index % 2 == 0 else "  ")
        text.append(f" {key:^5} ", style='bold #0B1120 on #38BDF8')
        text.append(" " + pad(label, 12))
    return text


def quick_card(title, description, tag):
    text = Text()
    text.append(title, style='bold')
    text.append("  ")
    text.append_text(badge(tag, "#F472B6" if tag == tr('推荐') else "#A78BFA"))
    text.append(f"\n{description}", style='#94A3B8')
    return text


class DashboardScreen(Screen):
    SUB_TITLE = tr('首页')
    BINDINGS = [
        Binding('n', 'deploy', tr('部署节点')),
        Binding('m', 'modules', tr('配置模块')),
        Binding('o', 'overview', tr('分流总览')),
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
        self.meter = stats.TrafficMeter()
        self.mihomo_pid = None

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
                yield Sparkline([0], id='traffic-spark')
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
        yield Static(id='hint', classes='hint')
        with Horizontal(id='actions'):
            yield Button(tr('✚ 部署节点'), variant='primary', id='act-deploy')
            yield Button(tr('◈ 配置模块'), id='act-modules')
            yield Button(tr('◉ 分流总览'), id='act-overview')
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
        self.query_one('#tagline', Static).update(Text.assemble(
            (tr('Mihomo 服务端部署与管理'), 'bold'), "  ", (f"v{__version__}", '#94A3B8'), "\n",
            (tr('Ctrl+P 命令面板 · ? 快捷键 · Ctrl+T 主题'), '#64748B')))
        self.query_one('#nodes', DataTable).add_columns(tr('名称'), tr('协议'), tr('端口'), tr('安全层 / 伪装'), tr('客户端'))
        self.query_one('#traffic', Static).update(traffic_card('off'))
        self.query_one('#traffic-spark').display = False
        self.update_layout()
        self.action_refresh()
        self.set_interval(LIVE_INTERVAL, self.collect_live)

    def on_screen_resume(self):
        self.action_refresh()

    def on_resize(self):
        self.update_layout()

    def update_layout(self):
        width, height = self.size.width or self.app.size.width, self.size.height or self.app.size.height
        self.set_class(width < 110, '-narrow')
        self.set_class(height < 30, '-short')

    # ============================= 数据 =============================

    def action_refresh(self):
        self.load_nodes()
        self.load_status()
        self.collect_live()

    def load_nodes(self):
        table = self.query_one('#nodes', DataTable)
        hint = self.query_one('#hint', Static)
        current = self.selected_name()
        table.clear()
        self.items = {}
        try:
            items = self.ctx.listeners()
        except ConfigError as e:
            hint.update(Text(tr('无法读取 config.yaml: {e}').format(e=e), style='red'))
            items = []
        for item in items:
            self.items[item.name] = item
            table.add_row(
                Text(item.name, style='bold'), Text(f"● {item.label}", style=color_for(item.label)),
                Text(listener_ports(item.listener)), Text(listener_security(item.listener)),
                Text(tr('✓ 已保存'), style='#34D399') if item.client else Text("—", style='#64748B'),
                key=item.name)
        names = list(self.items)
        if current in names:
            table.move_cursor(row=names.index(current))
        has_nodes = bool(items)
        self.set_class(not has_nodes, '-empty')
        self.query_one('#node-count', Digits).update(str(len(items)))
        kinds = len({item.label for item in items})
        self.query_one('#nodes-info', Static).update(Text.assemble(
            (tr('个节点\n'), 'bold'), (tr('{kinds} 种协议\n').format(kinds=kinds), '#94A3B8'), (tr('{v0} 条分流规则').format(v0=self.rule_count()), '#94A3B8')))
        focused = self.focused
        if has_nodes:
            hint.update(tr('↑↓ 选择节点 · Enter 详情 · c 复制链接 · v 二维码 · m 配置分流、出站、DNS 等模块'))
            self.show_preview()
            if focused is None or isinstance(focused, Card):
                table.focus()
        else:
            if focused is None or focused is table:
                self.query_one('#quick-starts', CardGrid).focus_first()
            hint.update(tr('尚未部署任何节点, 按 n 部署 · m 配置分流、出站、DNS 等模块'))
            self.query_one('#welcome-title', Static).update(Text.assemble(
                (tr('还没有部署节点'), 'bold #38BDF8'), "\n",
                (tr('选择一个开始(方向键 + Enter, 或鼠标点击):'), '#94A3B8')))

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
        self.query_one('#status', Static).update(service_card(method, running, version, None))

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
        traffic = None
        if endpoint and running:
            traffic = stats.traffic_totals(endpoint, self.ctx.http_request)
        self.app.call_from_thread(self.show_live, method, running, system, process, endpoint, traffic)

    def show_live(self, method, running, system, process, endpoint, traffic):
        self.method, self.running = method, running
        self.query_one('#status', Static).update(service_card(method, running, self.version, process))
        self.query_one('#system', Static).update(system_card(system))
        spark = self.query_one('#traffic-spark', Sparkline)
        traffic_label = self.query_one('#traffic', Static)
        if not endpoint:
            traffic_label.update(traffic_card('off'))
            spark.display = False
            return
        up, down = self.meter.update(traffic, time.monotonic())
        if traffic is None:
            traffic_label.update(traffic_card('down'))
            spark.display = False
            return
        traffic_label.update(traffic_card('ok', up, down, traffic.connections))
        spark.display = True
        spark.data = [u + d for u, d in zip(self.meter.up_rates, self.meter.down_rates)] or [0]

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
            preview.update(preview_text(item))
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
        self.notify(tr('已复制 {name} 的分享链接').format(name=item.name))

    def action_copy_yaml(self):
        item, client = self._client()
        if client:
            self.app.copy_to_clipboard(yamlio.dump_block(client.proxies))
            self.notify(tr('已复制 {name} 的客户端 YAML').format(name=item.name))

    def action_show_qr(self):
        item, client = self._client()
        if not client:
            return
        if not client.uris:
            self.notify(tr('{label} 没有通用的分享链接, 无法生成二维码').format(label=item.label), severity='warning')
            return
        self.app.push_screen(QRDialog(f"{item.label} · {item.name}", client.uris))
