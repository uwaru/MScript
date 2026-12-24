"""防火墙: 看哪些端口被拦住了, 直接放行或关闭; mihomo 的管理端口不能放行"""

from __future__ import annotations

from mscript.i18n import tr

from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Footer

from ...core import firewall as rules
from ...core.errors import CommandError, ConfigError, MScriptError
from ...core.firewall import OPEN
from ...core.ports import main_port
from ...core.profile import ServerProfile
from ...system import firewall
from ..base import MScreen
from ..components import HintBar, hint_bar
from ..dialogs import ConfirmDialog, InputDialog
from ..hostinfo import port_owner, public_ports
from ..wall import FirewallMap, PortPanel, entries
from ..widgets import header


def failure_text(error):
    """操作失败的说明, 带上命令的输出"""
    output = error.output.strip() if isinstance(error, CommandError) and error.output else ''
    return f"{error}\n{output}" if output else str(error)


class FirewallScreen(MScreen):
    SECTION = 'firewall'
    SUB_TITLE = tr('防火墙')
    AUTO_FOCUS = '#wall'
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('a', 'allow_all', tr('全部放行')),
        Binding('n', 'custom', tr('放行别的端口')),
        Binding('o', 'enable', tr('开启防火墙'), show=False),
        Binding('x', 'disable', tr('停用防火墙'), show=False),
        Binding('r', 'recheck', tr('重新检查')),
        Binding('enter', 'toggle', show=False),
    ]
    GUIDE = (
        ('#wall', tr('谁能进来'), tr('每条线是一个端口。绿线穿过墙, 表示外面能连上; 红线停在墙上, 表示被拦住了。按 ↑↓ 选一条, Enter 放行或关闭。')),
        ('#port', tr('这个端口是什么'), tr('说明它是给谁用的、现在怎么样。mihomo 的管理端口只给本机用, 这里不会让它放行。')),
    )

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.owners = {}            # 放行了但没用到的端口 → 正在使用它的程序
        self.busy = ''

    def compose(self):
        yield header()
        with Horizontal(id='firewall-main'):
            yield FirewallMap(id='wall', classes='box')
            yield PortPanel(id='port', classes='box')
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.show()
        self.recheck()

    def live_update(self):
        super().live_update()
        if self.is_mounted and not self.busy:
            self.show()

    # ============================= 内容 =============================

    @property
    def state(self):
        return self.app.setup.firewall

    @property
    def wall(self):
        return self.query_one('#wall', FirewallMap)

    def show(self):
        state, hint = self.state, self.query_one('#hint', HintBar)
        if not state.loaded:
            return
        self.wall.show(entries(state, self.owners), state.info.filtering)
        self.show_port()
        blocked = state.blocked
        if state.exposed:
            hint.urgent(rules.INTERNAL_REASONS[state.exposed[0].purpose].format(port=state.exposed[0].port))
        elif blocked and state.info.filtering:
            names = ", ".join(item.need.text for item in blocked[:4])
            hint.urgent(tr('{ports} 被防火墙拦住了, 外面连不上 · 按 a 全部放行').format(ports=names))
        elif state.info.filtering:
            hint.calm(tr('用到的端口都放行了 · ↑↓ 选择, Enter 放行或关闭'))
        else:
            hint.calm(tr('防火墙没有开启, 端口都能访问 · 设备还是连不上的话, 检查云服务商的安全组'))

    @on(FirewallMap.Picked)
    def show_port(self):
        self.query_one('#port', PortPanel).show(self.wall.entry, self.state if self.state.loaded else None, self.busy)

    # ============================= 执行 =============================

    def nodes(self):
        try:
            return self.ctx.listeners()
        except ConfigError:
            return []

    def action_recheck(self):
        self.recheck(notify=True)

    @work(thread=True, exclusive=True, group='firewall')
    def recheck(self, notify=False):
        state = firewall.read(self.ctx.paths, self.nodes(), self.ctx.runner)
        owners = {rule.low: owner[1] for rule in state.others if rule.low == rule.high for owner in [port_owner(rule.low, self.ctx.proc)] if owner}
        self.app.call_from_thread(self.accept, state, owners, tr('已重新检查') if notify else '')

    def accept(self, state, owners=None, message=''):
        self.busy = ''
        self.app.setup.firewall = self.app.ctx.firewall = state
        if owners is not None:
            self.owners = owners
        self.app.update_checks()
        if self.is_attached:
            self.show()
        if message:
            self.notify(message)

    def change(self, busy, message, operation):
        """在后台执行 operation() → FirewallInfo, 完成后更新显示"""
        if self.busy:
            self.notify(tr('正在执行操作, 请等它完成'), severity='warning')
            return
        self.busy = busy
        self.show_port()

        def run():
            try:
                info = operation()
            except MScriptError as error:
                self.app.call_from_thread(self.failed, failure_text(error))
                return
            state = firewall.read(self.ctx.paths, self.nodes(), self.ctx.runner, info)
            self.app.call_from_thread(self.accept, state, None, message)
        self.run_worker(run, thread=True, exclusive=True, group='firewall')

    def failed(self, message):
        self.busy = ''
        self.notify(message, severity='error', title=tr('没有成功'), timeout=12)
        self.recheck()

    def allow(self, ports):
        """ports: [(起始, 结束, 协议, 备注)]"""
        names = ", ".join(rules.PortRule(low, high, proto).text for low, high, proto, _ in ports)
        self.change(tr('正在放行 {ports}…').format(ports=names), tr('已放行 {ports}').format(ports=names),
                    lambda: firewall.allow(self.ctx.paths, ports, self.ctx.runner))

    def close(self, rule, message):
        def confirmed(ok):
            if ok:
                self.change(tr('正在关闭 {ports}…').format(ports=rule.text), tr('已关闭 {ports}').format(ports=rule.text),
                            lambda: firewall.close(rule, self.ctx.runner, keep=firewall.ssh_ports()))
        self.app.push_screen(ConfirmDialog(tr('关闭 {port}').format(port=rule.text), message, tr('关闭端口'), danger=True), confirmed)

    # ============================= 操作 =============================

    @on(FirewallMap.Toggled)
    def action_toggle(self):
        """放行或关闭选中的端口"""
        entry, info = self.wall.entry, self.state.info
        if entry is None or not self.state.loaded:
            return
        if entry.kind == 'internal':
            self.hide_internal(entry)
        elif not info.filtering:
            self.notify(tr('防火墙没有开启, 端口本来就能访问, 不需要放行'))
        elif entry.kind == 'need' and entry.state != OPEN:
            self.allow([(entry.need.port, entry.need.last, entry.need.proto, entry.need.name or entry.need.purpose)])
        elif entry.need is not None and entry.need.purpose == 'ssh':
            self.notify(tr('这是 SSH 用的端口, 关掉后你就连不上这台服务器了'), severity='warning')
        elif entry.rule is not None:
            shared = [item.need.text for item in self.state.ports if entry.rule.covers(item.need.port, item.need.proto)]
            self.close(entry.rule, tr('关闭之后外面就连不上这些端口了: {ports}').format(ports=", ".join(shared)) if shared
                       else tr('关闭之后外面就访问不到它了。确定没有别的程序需要它吗?'))

    def hide_internal(self, entry):
        """让内部端口不能从外面访问: 有放行规则时关掉规则, 否则改成只监听本机"""
        if entry.state != OPEN:
            self.notify(rules.INTERNAL_REASONS[entry.internal.purpose].format(port=entry.port))
            return
        if self.state.info.filtering and entry.rule is not None and not entry.rule.everything:
            self.close(entry.rule, tr('关闭之后只有这台服务器自己能访问它, 界面里的实时数据不受影响。'))
            return
        session = self.ctx.session()
        purpose, port = entry.internal.purpose, entry.internal.port
        if purpose == 'controller':
            for key in ('external-controller', 'external-controller-tls'):
                if str(session.section(key) or '').endswith(f":{port}"):
                    session.set_section(key, f"127.0.0.1:{port}")
        elif purpose == 'proxy':
            inbound = next((item for _, item in session.items('listeners') if main_port(item) == port), None)
            if inbound is not None:
                session.put('listeners', inbound['name'], dict(session.get_plain('listeners', inbound['name']), listen='127.0.0.1'))
            else:
                session.set_section('allow-lan', False)
        else:
            dns = dict(session.section('dns') or {})
            dns['listen'] = f"127.0.0.1:{port}"
            session.set_section('dns', dns)
        self.app.open_screen('apply')

    def action_allow_all(self):
        if not self.state.loaded or not self.state.info.filtering:
            self.notify(tr('防火墙没有开启, 端口本来就能访问, 不需要放行'))
            return
        blocked = [item.need for item in self.state.blocked]
        if not blocked:
            self.notify(tr('用到的端口都放行了'))
            return
        self.allow([(need.port, need.last, need.proto, need.name or need.purpose) for need in blocked])

    def action_custom(self):
        if not self.state.loaded or not self.state.info.filtering:
            self.notify(tr('防火墙没有开启, 端口本来就能访问, 不需要放行'))
            return
        try:
            internal = rules.internal_ports(ServerProfile.load(self.ctx.paths.config_dir).data)
        except ConfigError as error:
            self.notify(str(error), severity='error')
            return

        def check(text):
            spans = rules.parse_ports(text.replace(" ", ""))
            if not spans:
                return tr('写成 8080/tcp、5000-5010/udp 或 8080 这样, 端口在 1 到 65535 之间')
            return next((reason for low, high, _ in spans for reason in [rules.refusal(low, high, internal)] if reason), None)

        def entered(text):
            if text:
                self.allow([(low, high, proto, "custom") for low, high, proto in rules.parse_ports(text.replace(" ", ""))])
        self.app.push_screen(InputDialog(tr('放行别的端口'), tr('写端口和协议, 比如 8080/tcp、5000-5010/udp; 不写协议时 TCP 和 UDP 都放行。\nmihomo 的管理端口不能放行。'),
                                         placeholder="8080/tcp", check=check), entered)

    def action_enable(self):
        info = self.state.info
        if info.active or info.kind not in ('ufw', 'firewalld'):
            self.notify(tr('没有可以开启的防火墙') if not info.active else tr('防火墙已经开启了'), severity='warning')
            return
        wanted = [f"  • {item.need.text}  {item.need.name or {'ssh': tr('SSH 登录'), 'subscription': tr('订阅服务器'), 'acme': tr('申请和续期证书')}[item.need.purpose]}"
                  for item in self.state.ports]
        used = {(item.need.port, item.need.proto) for item in self.state.ports}
        others = [f"  • {port}/{proto.upper()}  {(port_owner(port, self.ctx.proc) or (0, tr('不知道是什么程序')))[1]}"
                  for port, proto in public_ports(self.ctx.proc) if (port, proto) not in used]
        message = tr('开启 {name} 之后, 只有下面这些端口能从外面访问:').format(name=info.kind) + "\n" + "\n".join(wanted)
        if others:
            message += "\n\n" + tr('这些端口现在也有程序在用, 开启后会被拦住, 需要的话之后按 n 放行:') + "\n" + "\n".join(others[:10])

        def confirmed(ok):
            if ok:
                self.change(tr('正在开启防火墙…'), tr('防火墙已开启'), lambda: firewall.enable(self.ctx.paths, self.nodes(), self.ctx.runner))
        self.app.push_screen(ConfirmDialog(tr('开启防火墙'), message, tr('开启')), confirmed)

    def action_disable(self):
        info = self.state.info
        if not info.active or info.kind not in ('ufw', 'firewalld'):
            self.notify(tr('这个防火墙不能在这里停用') if info.active else tr('防火墙没有开启'), severity='warning')
            return

        def confirmed(ok):
            if ok:
                self.change(tr('正在停用防火墙…'), tr('防火墙已停用'), lambda: firewall.disable(self.ctx.runner))
        self.app.push_screen(ConfirmDialog(tr('停用防火墙'), tr('停用之后, 这台服务器上所有正在监听的端口都能从外面访问。放行规则会保留, 下次开启时继续使用。'),
                                           tr('停用'), danger=True), confirmed)
