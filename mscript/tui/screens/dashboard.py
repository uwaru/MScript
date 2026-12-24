"""首页: 左侧是健康状况、流量、流量去向和最近动静, 右侧是选中的节点、正在访问的网站和服务器状态"""

from __future__ import annotations

from mscript.i18n import tr

import re

from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Static

from ...core import yamlio
from ...core.describe import listener_ports, listener_security
from ...core.errors import ConfigError
from ...core.ports import listener_transports, main_port
from ...core.settings import random_secret
from ..base import MScreen
from ..cards import Card, CardGrid
from ..dialogs import QRDialog
from ..events import Event
from ..flow import FlowMap, NodeView, OutView, TrafficChart
from ..health import port_state
from ..live import final_member
from ..panels import EventsPanel, HealthPanel, NodePanel, ServerPanel, SitesPanel
from ..theme import slot_of
from ..visual import chip, human_bytes, human_rate, ink, lines, parse_time, signal
from .common import delete_node, restart_service

WIDE = 136              # 达到这个宽度时在右侧显示节点详情和服务器状态
ROOMY = 160             # 达到这个宽度时右侧用完整宽度
CONTROLLER = "127.0.0.1:9090"

# 没有节点时推荐的协议: (协议, 表单初始值, 标题, 标签, 说明, 适合谁, 要准备什么)
QUICK_STARTS = (
    ('vless', {'security_mode': 'reality'}, "Vless + Reality", tr('推荐'), tr('别人探测时, 看到的是一个真实的大网站'),
     tr('大多数人的第一个节点'), tr('不用域名, 也不用证书')),
    ('hysteria2', {}, "Hysteria2", tr('网络差时更快'), tr('走 UDP, 丢包时也能跑满带宽'),
     tr('晚高峰卡顿、线路绕远'), tr('安全组要放行 UDP 端口')),
    ('shadowsocks', {}, "Shadowsocks 2022", tr('兼容性好'), tr('几乎所有客户端都支持'),
     tr('旧手机、路由器、各种小众客户端'), tr('不用域名, 也不用证书')),
    ('anytls', {}, "AnyTLS", tr('特征少'), tr('打乱数据长度, 不容易被识别'),
     tr('对隐蔽性要求高'), tr('客户端要比较新')),
)


def short_version(version):
    """mihomo -v 输出中的版本号, 如 v1.19.35"""
    if not version:
        return None
    match = re.search(r'v\d+\.\d+\.\d+\S*', version)
    return match.group(0) if match else version


def quick_card(title, tag, description, fits, needs):
    return lines(ink((title, "bold $heading"), "  ", signal(tag) if tag == tr('推荐') else chip(tag)),
                 ink((description, "$foreground")),
                 ink((tr('适合  '), "$faint"), (fits, "$muted")),
                 ink((tr('准备  '), "$faint"), (needs, "$muted")))


def rule_names(target):
    """指向这个出站的规则的简短名称: 规则集合去掉 geosite- / geoip- 前缀, 其它规则为匹配的内容"""
    names = []
    for _, line in target.rules:
        kind, _, rest = line.partition(',')
        if kind == 'MATCH':
            continue
        name = kind if kind in ('AND', 'OR', 'NOT', 'SUB-RULE') else re.sub(r'^(?:geosite|geoip)-', '', rest.split(',')[0])
        if name not in names:
            names.append(name)
    return names


def reason_text(target):
    """哪些流量走这个出站"""
    names = rule_names(target)
    if target.final:
        return tr('{names}, 以及没有匹配到规则的').format(names=", ".join(names)) if names else tr('没有匹配到规则的都走这里')
    return tr('规则 {names}').format(names=", ".join(names)) if names else ''


def node_views(setup, hub):
    """流向图左侧的节点"""
    reading, snapshot = hub.reading, hub.snapshot
    inbound = snapshot.by_inbound() if snapshot else {}
    ports = reading.ports if reading else None
    views = []
    for item in setup.nodes:
        listening = port_state(item, hub.running, ports)
        state, text = {True: ('ok', tr('监听中')), False: ('bad', tr('未监听'))}.get(
            listening, ('off', tr('已停止') if reading and not hub.running else "—"))
        count, down, up = inbound.get(item.name, (0, 0.0, 0.0))
        devices = len(snapshot.sources(item.name)) if snapshot else 0
        if snapshot is None:
            # 没有实时数据时只能从系统的连接表看到 TCP 连接
            clients = (reading.clients or {}).get(main_port(item.listener)) or {} if reading else {}
            count = sum(clients.values()) if 'tcp' in listener_transports(item.listener) else None
            devices = len(clients)
        security = listener_security(item.listener)
        views.append(NodeView(item.name, item.label, listener_ports(item.listener), security if security != "—" else '',
                              state, text, count, devices, down, up,
                              [sample.nodes.get(item.name, 0.0) for sample in hub.samples],
                              list(dict.fromkeys(usage.site for usage in snapshot.by_site(item.name))) if snapshot else []))
    known = {item.name for item in setup.nodes}
    others = [conn for conn in snapshot.connections if conn.inbound not in known] if snapshot else []
    if others:
        views.append(NodeView('', tr('其它入站'), tr('TUN、本地代理等'), '', 'off', '', len(others),
                              len({conn.source for conn in others}), sum(conn.down_rate for conn in others),
                              sum(conn.up_rate for conn in others), []))
    return views


def _group_view(target, hub, count, down):
    """代理组: 当前选择的成员、延迟和其它成员"""
    states, state = hub.proxies, hub.proxies.get(target.name)
    if state is None or not state.now:
        return OutView(target.name, target.detail, '', tr('{n} 条规则').format(n=len(target.rules)), reason_text(target), count, down,
                       slot_of(target.name))
    member = states.get(final_member(states, target.name))
    delay = tr('测速失败') if member and member.delay == 0 else f"{member.delay} ms" if member and member.delay else ''
    spare = []
    for name in state.members:
        if name != state.now:
            other = states.get(final_member(states, name))
            spare.append(f"{name} {other.delay} ms" if other and other.delay else name)
    extra = tr('备选 {names}').format(names=", ".join(spare[:3])) if spare else tr('没有备选')
    return OutView(target.name, f"→ {state.now}", delay, extra, reason_text(target), count, down, slot_of(target.name))


def out_views(setup, hub):
    """流向图右侧的去向: 规则用到的出站, 直连和拦截排在后面"""
    snapshot = hub.snapshot
    usage = snapshot.by_outbound() if snapshot else {}
    views = []
    for target in setup.targets:
        count, down, up = usage.get(target.name, (0, 0.0, 0.0))
        rules, reason = tr('{n} 条规则').format(n=len(target.rules)), reason_text(target)
        if target.kind == 'group':
            views.append(_group_view(target, hub, count, down + up))
        elif target.kind == 'missing':
            views.append(OutView(target.name, tr('不存在'), '', rules, slot='bad'))
        elif target.name == 'DIRECT':
            views.append(OutView(target.name, tr('直接访问, 不经过代理'), '', reason or rules, '', count, down + up, 'direct'))
        elif slot_of(target.name) == 'bad':
            views.append(OutView(target.name, tr('拦截, 不让访问'), '', rules, slot='bad'))
        else:
            state = hub.proxies.get(target.name)
            delay = f"{state.delay} ms" if state and state.delay else ''
            views.append(OutView(target.name, target.detail, delay, rules, reason, count, down + up, slot_of(target.name)))
    known = {view.name for view in views}
    if setup.final is None and 'DIRECT' not in known:
        count, down, up = usage.get('DIRECT', (0, 0.0, 0.0))
        views.append(OutView('DIRECT', tr('直接访问, 不经过代理'), '', tr('没有匹配到规则的都走这里'), '', count, down + up, 'direct'))
        known.add('DIRECT')
    for name, (count, down, up) in usage.items():
        if name not in known:
            views.append(OutView(name, '', '', tr('{n} 个连接').format(n=count), '', count, down + up, slot_of(name)))
    return sorted(views, key=lambda view: (view.slot == 'bad', view.name == 'DIRECT'))


def timeline(setup, hub):
    """最近动静: 日志和运行中观察到的, 加上部署、修改配置和启动的记录; 新的在前"""
    items, deployed = hub.events(), []
    for item in setup.nodes:
        moment = parse_time((item.state or {}).get('created') or '')
        if moment is not None:
            moment = moment.astimezone()
            deployed.append(moment)
            items.append(Event(moment, 'info', tr('部署了 {name} ({label})').format(name=item.name, label=item.label)))
    # 部署时也会备份, 只记录单独修改配置的最近一次
    changed = next((moment for _, moment in setup.backups
                    if moment and all(abs((moment - other).total_seconds()) > 5 for other in deployed)), None)
    if changed:
        items.append(Event(changed, 'info', tr('改过配置, 之前的已备份'), tr('改坏了可以按 u 恢复')))
    reading = hub.reading
    if reading and reading.process:
        from datetime import timedelta
        items.append(Event(reading.moment - timedelta(seconds=reading.process.uptime), 'ok', tr('mihomo 启动')))
    return sorted(items, key=lambda event: event.moment, reverse=True)


class DashboardScreen(MScreen):
    AUTO_FOCUS = None
    SECTION = 'home'
    SUB_TITLE = tr('总览')
    BINDINGS = [
        Binding('n', 'deploy', tr('部署节点')),
        Binding('f', 'checkup', tr('体检')),
        Binding('c', 'copy_uri', tr('复制链接')),
        Binding('v', 'show_qr', tr('二维码')),
        Binding('y', 'copy_yaml', tr('复制 YAML'), show=False),
        Binding('d', 'delete', tr('删除节点'), show=False),
        Binding('t', 'restart', tr('重启服务'), show=False),
        Binding('e', 'enable_live', tr('开启实时数据'), show=False),
        Binding('a', 'apply', tr('应用修改'), show=False),
        Binding('u', 'backups', tr('备份与恢复'), show=False),
        Binding('b', 'subscription', tr('订阅链接'), show=False),
        Binding('m', 'modules', show=False),
        Binding('o', 'overview', show=False),
        Binding('k', 'connections', show=False),
        Binding('s', 'service', show=False),
        Binding('l', 'logs', show=False),
        Binding('r', 'refresh', show=False),
        Binding('q', 'app.quit', tr('退出')),
    ]
    GUIDE = (
        ('NavRail', tr('导航'), tr('按数字键 1–7 切换页面, 每一项下面是它现在的状态。')),
        ('#health', tr('有没有事'), tr('平时是一句「一切正常」。出了问题, 这里会说清楚影响、原因和该按哪个键。')),
        ('#traffic', tr('用了多少流量'), tr('颜色代表流量去了哪。鼠标移到图上, 可以看那一刻的数值。')),
        ('#flow', tr('流量去了哪'), tr('左边是节点, 右边是去向, 线越粗越快。按 ↑↓ 选一个节点, 它的线会亮起来。')),
        ('#events', tr('最近动静'), tr('报错会翻译成日常语言, 下面一行是处理建议。点一下可以看日志原文。')),
        ('#node', tr('选中的节点'), tr('常用操作, 和现在谁在用它。按 Enter 看全部参数, 每一项都有讲解。')),
        ('#sites', tr('正在访问'), tr('现在连着哪些网站、走哪条线。亮的是选中节点的。')),
        ('#server', tr('服务器'), tr('CPU、内存、磁盘够不够用, mihomo 占了多少。')),
    )

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    # ============================= 布局 =============================

    def compose(self):
        with Vertical(id='home-top'):
            yield HealthPanel(id='health')
        with Horizontal(id='home'):
            with Vertical(id='home-main'):
                with VerticalScroll(id='welcome', can_focus=False):
                    yield Static(id='welcome-title')
                    cards = [Card(key, quick_card(title, *texts), id=f"quick-{index}", classes='card')
                             for index, (key, _, title, *texts) in enumerate(QUICK_STARTS)]
                    cards.append(Card('*', quick_card(tr('全部 13 种协议'), tr('更多'), tr('说出你的情况, 帮你挑合适的'),
                                                      tr('想自己比较一下'), tr('什么都不用, 先看看也行')),
                                      id='quick-all', classes='card'))
                    yield CardGrid(*cards, id='quick-starts', card_width=40, card_height=6)
                yield TrafficChart(self.app.hub, id='traffic', classes='box')
                yield FlowMap(id='flow', classes='box')
                yield EventsPanel(id='events', classes='box')
            with Vertical(id='home-side'):
                yield NodePanel(id='node', classes='box')
                yield SitesPanel(id='sites', classes='box')
                yield ServerPanel(self.app.hub, id='server', classes='box')
        yield Footer()

    def on_mount(self):
        self.query_one('#welcome-title', Static).update(lines(
            ink((tr('三步就能用上'), "bold $heading")),
            ink((" 1 ", "bold $on-signal on $signal"), (tr(' 选一个协议   '), "$foreground"),
                (" 2 ", "bold $on-signal on $signal"), (tr(' 看一眼设置, 都有默认值   '), "$foreground"),
                (" 3 ", "bold $on-signal on $signal"), (tr(' 手机扫码导入'), "$foreground")),
            ink(""),
            ink((tr('方向键选择, Enter 开始, 大约一分钟。不知道选哪个就选第一个。'), "$muted"))))
        self.update_layout()
        self.live_update()

    @property
    def shows_server(self):
        """右侧已经有服务器状态, 侧栏不再重复"""
        return not self.has_class('-narrow')

    def on_resize(self):
        self.update_layout()

    def update_layout(self):
        width = self.size.width or self.app.size.width
        self.set_class(width < WIDE, '-narrow')
        self.set_class(width < ROOMY, '-compact')

    def on_screen_resume(self):
        self.app.refresh_setup()

    def body_widgets(self):
        """首页的各个面板依次入场"""
        return [widget for widget in self.query('#health, #traffic, #node, #flow, #sites, #events, #server').results()
                if widget.display]

    # ============================= 数据 =============================

    @property
    def flow(self):
        return self.query_one('#flow', FlowMap)

    def live_update(self):
        super().live_update()
        if not self.is_mounted:
            return
        app, hub, setup = self.app, self.app.hub, self.app.setup
        empty = setup.loaded and not setup.nodes and not setup.error
        self.set_class(empty, '-empty')
        self.call_after_refresh(self.keep_focus)
        self.query_one('#health', HealthPanel).show(
            app.checks, tr('一切正常') if setup.nodes else tr('服务器准备好了'), self.summary())
        self.query_one('#server', ServerPanel).show(setup, short_version(app.version), app.system_name)
        if empty:
            return
        nodes, outs = node_views(setup, hub), out_views(setup, hub)
        live = hub.state == 'ok'
        rates = {pair: down + up for pair, (_, down, up) in hub.snapshot.by_pair().items()} if live else {}
        known = {node.name for node in nodes}
        merged = {}
        for (inbound, out), rate in rates.items():
            key = (inbound if inbound in known else '', out)
            merged[key] = merged.get(key, 0.0) + rate
        hint = tr('线越粗越快, 光点表示正在传输') if live else tr('这是配置里的连接关系; 开启实时数据后会显示速度')
        self.query_one('#traffic', TrafficChart).show([out.name for out in reversed(outs)], self.traffic_facts())
        self.flow.show(nodes, outs, merged, live, hint)
        self.query_one('#events', EventsPanel).show(timeline(setup, hub))
        self.show_node()

    def keep_focus(self):
        """焦点始终在看得见的主要内容上: 有节点时是流向图, 没有时是推荐的协议"""
        focused = self.focused
        if focused is not None and focused.region.height:
            return
        if self.has_class('-empty'):
            self.query_one('#quick-starts', CardGrid).focus_first()
        else:
            self.flow.focus()

    def summary(self):
        """一切正常时的一句话"""
        setup, hub = self.app.setup, self.app.hub
        if not setup.nodes:
            return tr('还没有节点, 从下面选一个协议开始')
        parts = [tr('{n} 个节点都在监听').format(n=len(setup.nodes))]
        if hub.state == 'ok':
            devices = len(hub.snapshot.sources())
            parts.append(tr('{n} 台设备在用').format(n=devices) if devices else tr('现在没有人在用'))
        parts.append(tr('最近 10 分钟没有报错'))
        return " · ".join(parts)

    def traffic_facts(self):
        """流量图左侧的数字: [(名称, 内容)]"""
        hub, reading = self.app.hub, self.app.hub.reading
        sample = hub.samples[-1] if hub.samples else None
        facts = [(tr('上传'), human_rate(sample.up if sample else 0))]
        if hub.peak[1]:
            facts.append((tr('峰值'), (f"{human_rate(hub.peak[0])} · {hub.peak[1]:%H:%M}", human_rate(hub.peak[0]))))
        snapshot = hub.snapshot
        if snapshot:
            facts += [(tr('累计'), f"↓ {human_bytes(snapshot.download_total)}"), ('', f"↑ {human_bytes(snapshot.upload_total)}"),
                      (tr('连接'), (tr('{n} 个 · {m} 台设备').format(n=len(snapshot.connections), m=len(snapshot.sources())),
                                    str(len(snapshot.connections))))]
        elif reading and reading.host.nic_received is not None:
            facts += [(tr('开机后'), f"↓ {human_bytes(reading.host.nic_received)}"), ('', f"↑ {human_bytes(reading.host.nic_sent)}")]
        return facts

    # ============================= 选中的节点 =============================

    @property
    def selected_item(self):
        name = self.flow.selected_name
        return next((item for item in self.app.setup.nodes if item.name == name), None)

    def show_node(self):
        """右侧的节点和「正在访问」随流向图中选中的节点变化"""
        hub, setup, flow = self.app.hub, self.app.setup, self.flow
        snapshot, item = hub.snapshot, self.selected_item
        node = flow.nodes[flow.selected] if flow.nodes else None
        chosen = {item.name} if item else set(snapshot.by_inbound()) - {entry.name for entry in setup.nodes} if snapshot else set()
        self.query_one('#sites', SitesPanel).show(snapshot.by_site() if snapshot else [], chosen, hub.state)
        panel = self.query_one('#node', NodePanel)
        panel.display = node is not None
        if node is None:
            return
        if snapshot:
            sources = [(address, count, down + up) for address, (count, down, up) in snapshot.sources(*chosen).items()]
        else:
            clients = (hub.reading.clients or {}).get(main_port(item.listener), {}) if hub.reading and item else {}
            sources = [(address, count, 0.0) for address, count in clients.items()]
        panel.show(item, node, sorted(sources, key=lambda entry: (-entry[2], -entry[1])), setup.certs.get(node.name))

    @on(FlowMap.Selected, '#flow')
    def _selected(self, event):
        if type(event) is FlowMap.Selected:
            self.show_node()

    @on(FlowMap.Opened, '#flow')
    def _opened(self):
        self.action_detail()

    @on(FlowMap.OutboundOpened, '#flow')
    def _outbound(self):
        self.action_overview()

    @on(Card.Selected, '#quick-starts Card')
    def _quick_start(self, event):
        if event.card.key == '*':
            self.action_deploy()
            return
        key, values = QUICK_STARTS[int(event.card.id.split('-')[1])][:2]
        self.app.deploy_protocol(key, values=values)

    # ============================= 操作 =============================

    def action_deploy(self):
        self.app.open_screen('deploy')

    def action_detail(self):
        item = self.chosen_node()
        if item:
            self.app.open_node(item.name)

    def action_overview(self):
        self.app.action_section('overview')

    def action_modules(self):
        self.app.action_section('modules')

    def action_connections(self):
        self.app.action_section('connections')

    def action_service(self):
        self.app.action_section('service')

    def action_subscription(self):
        self.app.action_section('subscription')

    def action_firewall(self):
        self.app.action_section('firewall')

    def action_profiles(self):
        self.app.action_section('profiles')

    def action_logs(self):
        self.app.open_logs(warnings=bool(self.app.hub.problems()))

    def action_backups(self):
        self.app.open_module('backups')

    def action_apply(self):
        self.app.open_screen('apply')

    def action_refresh(self):
        self.app.refresh_setup()
        self.app.poll()

    def action_checkup(self):
        from ..checkup import CheckupDialog

        def chosen(action):
            if action:
                self.call_later(self.run_action, action)
        self.app.push_screen(CheckupDialog(), chosen)

    def action_restart(self):
        restart_service(self, self.ctx, on_done=self.action_refresh)

    def action_enable_live(self):
        """在草稿中开启外部控制器(只监听本机, 随机密钥), 然后打开应用页面确认"""
        if self.app.hub.state != 'off':
            self.notify(tr('实时数据已经开启了'))
            return
        try:
            session = self.ctx.session()
        except ConfigError as error:
            self.notify(str(error), severity='error')
            return
        session.set_section('external-controller', CONTROLLER)
        if not session.data.get('secret'):
            session.set_section('secret', random_secret())
        self.app.open_screen('apply')

    def action_event_log(self, index):
        """在日志页面查看「最近动静」中一条报错的原文"""
        items = self.query_one('#events', EventsPanel).items
        if index < len(items):
            self.app.open_logs(warnings=True, query=items[index].query)

    def action_delete(self):
        item = self.chosen_node()
        if item:
            delete_node(self, self.ctx, item.name, on_done=self.action_refresh)

    def chosen_node(self):
        """选中的节点; 没有节点或选中的是其它入站时提示, 返回 None"""
        item = self.selected_item
        if item is None:
            self.notify(tr('其它入站不是节点, 按 ↑↓ 选一个节点') if self.app.setup.nodes else tr('还没有节点'), severity='warning')
        return item

    def _client(self):
        item = self.chosen_node()
        if item is None:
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
        self.flash_node()
        self.notify(tr('到客户端里选「从剪贴板导入」就能用'), title=tr('已复制 {name} 的链接').format(name=item.name))

    def action_copy_yaml(self):
        item, client = self._client()
        if client:
            self.app.copy_to_clipboard(yamlio.dump_block(client.proxies))
            self.flash_node()
            self.notify(tr('粘贴到 mihomo 配置文件的 proxies 下面'), title=tr('已复制 {name} 的 YAML').format(name=item.name))

    def flash_node(self):
        from .. import motion
        motion.flash(self.query_one('#node'), "$ok")

    def action_show_qr(self):
        item, client = self._client()
        if not client:
            return
        if not client.uris:
            self.notify(tr('{label} 没有通用的分享链接, 无法生成二维码').format(label=item.label), severity='warning')
            return
        self.app.push_screen(QRDialog(f"{item.label} · {item.name}", client.uris))
