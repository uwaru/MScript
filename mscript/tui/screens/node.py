"""节点详情: 参数和讲解、客户端配置(YAML / Compact)、分享链接和二维码、服务端配置"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len
from rich.text import Text
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import Footer, Static, TabbedContent, TabPane

from ...core import deployments, hints, yamlio
from ...core.describe import cert_domain, listener_ports, listener_security
from ...core.errors import ConfigError, MScriptError
from ...core.firewall import OPEN
from ...core.ports import listener_transports
from .. import glossary
from ..dialogs import InputDialog, QRDialog
from ..base import MScreen
from ..cells import wrap
from ..health import CERT_WARN_DAYS, days_left
from ..theme import TAGS, color_for
from ..visual import chip, code_chip, ink, lines as rows_of, load_preference, pad, relative_time, yaml_text as yaml_view
from ..widgets import header, qr_text
from .common import delete_node

VALUE_WIDTH = 46        # 参数内容一栏的最大宽度, 更长的折行


def node_fields(item, cert, reveal=False):
    """节点的参数: (连接时要填的, 其它的), 每项为 (名称, 内容, 语义色); 密码类的默认打码, 没有使用的省略"""
    listener, state = item.listener, item.state or {}
    layer, _, target = listener_security(listener).partition(" · ")
    transports = "+".join(name.upper() for name in listener_transports(listener))
    main = [(tr('服务器地址'), str(state['public_ip']), 'heading')] if state.get('public_ip') else []
    main.append((tr('端口'), f"{listener.get('port')}/{transports}", 'heading'))
    if layer != "—":
        main.append((tr('安全层'), layer, 'heading'))
    if cert:
        left = days_left(cert[1])
        text = tr('读不到') if left is None else tr('已过期') if left < 0 else tr('还有 {n} 天到期').format(n=left)
        main.append((tr('域名'), cert[0], 'heading'))
        main.append((tr('证书'), text, 'bad' if left is None or left < 0 else 'warn' if left <= CERT_WARN_DAYS else 'heading'))
    elif target:
        main.append((tr('伪装成'), target, 'heading'))
    others = []
    options = state.get('options') or {}
    if options.get('more_users'):
        others.append((tr('更多用户'), ", ".join(options['more_users']), 'foreground'))
    skip = {tr('模式'), tr('端口'), tr('伪装目标'), tr('域名'), tr('证书'), *glossary.HIDDEN}
    if item.protocol and state.get('options'):
        for label, value in item.protocol.summary(state['options']).items():
            value = str(value)
            if label in skip or value in glossary.UNUSED or value.startswith(tr('未启用')):
                continue
            hide = label in glossary.SECRET and not reveal
            others.append((label, glossary.masked(value) if hide else value, 'foreground'))
    return main, others


class ParameterTable(Static):
    """参数表, 宽度变化时(包括出现滚动条)重新排列"""

    columns = 0

    def on_resize(self):
        if self.size.width != self.columns:
            self.columns = self.size.width
            self.call_after_refresh(self.screen.load)


class NodeDetailScreen(MScreen):
    RAIL = 'home'
    SUB_TITLE = tr('节点详情')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('e', 'edit', tr('编辑')),
        Binding('c', 'copy_uri', tr('复制链接')),
        Binding('v', 'show_qr', tr('二维码')),
        Binding('y', 'copy_yaml', tr('复制 YAML')),
        Binding('o', 'copy_compact', tr('复制 Compact')),
        Binding('x', 'reveal', tr('显示/隐藏密码')),
        Binding('i', 'explain', tr('显示/收起讲解'), show=False),
        Binding('u', 'copy_uri', show=False),
        Binding('g', 'regenerate', tr('重新生成')),
        Binding('n', 'cdn', tr('CDN 设置')),
        Binding('w', 'app.section("firewall")', tr('防火墙'), show=False),
        Binding('d', 'delete', tr('删除节点')),
    ]

    def __init__(self, ctx, node_name):
        super().__init__()
        self.ctx = ctx
        self.node_name = node_name
        self.reveal = False
        self.explain = load_preference(ctx.paths.ui_file, 'explain', bool) is not False
        self.error = None
        try:
            self.item = ctx.find(node_name)
        except ConfigError as e:
            self.item = None
            self.error = tr('无法读取 config.yaml: {e}').format(e=e)
        if self.item is None and not self.error:
            self.error = tr('没有找到节点 {node_name}').format(node_name=node_name)
        self.client = self.item.client if self.item else None

    # ============================= 内容 =============================

    def parameters(self):
        """参数表: 名称、内容和讲解三栏, 窄窗口中讲解在内容下方"""
        item, state = self.item, self.item.state or {}
        main, others = node_fields(item, self.app.setup.certs.get(item.name), self.reveal)
        if not state:
            others.append((tr('类型'), str(item.listener.get('type')), 'foreground'))
        times = [(tr('部署时间'), self.when(state['created']), 'foreground')] if state.get('created') else []
        if state.get('updated') and state.get('updated') != state.get('created'):
            times.append((tr('更新时间'), self.when(state['updated']), 'foreground'))
        fields = main + others + times
        labels = max(cell_len(label) for label, _, _ in fields) + 2
        values = min(max(cell_len(value) for _, value, _ in fields), VALUE_WIDTH) + 2
        room = self.query_one('#params').size.width - labels - values
        rows = []
        for title, group in ((tr('客户端连接时要用的'), main), (tr('其它参数'), others + times)):
            if not group:
                continue
            rows += [ink(''), ink((title, "bold $heading"))]
            for label, value, color in group:
                note = glossary.explain(label) if self.explain else ''
                notes = wrap(note, room if room >= 24 else values) if note else []
                content = wrap(value, values - 2)
                aside = notes if room >= 24 else []
                for index in range(max(len(content), len(aside))):
                    rows.append(ink((pad(label if index == 0 else '', labels), "$faint"),
                                    (pad(content[index] if index < len(content) else '', values), f"${color}"),
                                    (aside[index] if index < len(aside) else '', "$muted")))
                if notes and not aside:
                    rows += [ink((" " * labels + line, "$muted")) for line in notes]
        return rows_of(*rows[1:])

    @staticmethod
    def when(value):
        """时间和多久之前, 如 2026-12-19 22:10 · 3 天前"""
        if not value:
            return value
        return f"{str(value).replace('T', ' ')[:16]}  ·  {relative_time(value)}"

    def notes_text(self):
        item, client = self.item, self.client
        lines = []
        if client:
            lines += [f"• {note}" for note in client.notes]
        else:
            lines.append(tr('• 没有保存的客户端配置: 这个节点没有部署记录, 重新部署后可以在这里查看'))

        port = item.listener.get('port')
        transports = tuple(client.firewall) if client else listener_transports(item.listener)
        info = self.ctx.firewall.info
        if info.filtering:
            lines += ["", tr('防火墙({kind}):').format(kind=info.kind)]
            lines += [(tr('  ✓ {port} 已放行') if info.state(int(port), proto) == OPEN else tr('  ✗ {port} 被拦住了, 按 w 去放行')).format(
                port=f"{port}/{proto.upper()}") for proto in transports]
        else:
            lines += ["", tr('这台服务器没有拦截端口; 云服务商的安全组要放行 {port} ({v0})').format(port=port, v0='/'.join(t.upper() for t in transports))]

        lines += ["", tr('服务管理:')]
        lines += [f"  {label}: {command}" for label, command in hints.service_commands(self.ctx.deployment())]

        domain = cert_domain(item.listener)
        if domain:
            cert_file, key_file = self.ctx.paths.cert_paths(domain)
            lines += ["", tr('证书: {cert_file}').format(cert_file=cert_file), tr('私钥: {key_file}').format(key_file=key_file)]
            sec = (item.state or {}).get('options', {}).get('security') or {}
            if sec.get('mode') == 'tls' and not sec.get('use_self_signed'):
                lines += [f"  {label}: {command}"
                          for label, command in hints.cert_renew_commands(self.ctx.paths.acme_sh, domain)]
        return Text("\n".join(lines))

    def yaml_text(self):
        return yamlio.dump_block(self.client.proxies) if self.client else ''

    def compact_text(self):
        if not self.client:
            return ''
        return "\n".join("- " + yamlio.dump_flow(proxy) for proxy in self.client.proxies)

    def uri_text(self):
        return "\n".join(self.client.uris) if self.client else ''

    # ============================= 界面 =============================

    def compose(self):
        yield header()
        if self.error:
            yield Static(ink((self.error, "$bad")), classes='panel')
            yield Footer()
            return
        listener = self.item.listener
        title = ink(code_chip(self.item.label), " ", (self.item.name, "bold $heading"), "   ",
                    chip(self.item.label, color_for(self.item.label)), " ", chip(listener_ports(listener), TAGS['transport']), " ",
                    chip(listener_security(listener), TAGS['security']))
        yield Static(title, classes='protocol-title')
        with TabbedContent(id='tabs'):
            with TabPane(tr('参数'), id='tab-summary'):
                with VerticalScroll():
                    yield ParameterTable(id='params')
                    yield Static(self.notes_text(), id='notes')
            if self.client:
                with TabPane(tr('客户端 YAML'), id='tab-yaml'):
                    with VerticalScroll():
                        yield Static(yaml_view(self.yaml_text()))
                with TabPane("Compact", id='tab-compact'):
                    with VerticalScroll():
                        yield Static(self.compact_text(), markup=False)
                if self.client.uris:
                    with TabPane(tr('分享链接 / 二维码'), id='tab-uri'):
                        with VerticalScroll():
                            for uri in self.client.uris:
                                yield Static(uri, markup=False, classes='uri')
                                yield Static(qr_text(uri), classes='qr')
                for index, (label, text) in enumerate(self.client.extras.items()):
                    with TabPane(tr('{label} 格式').format(label=label), id=f"tab-extra-{index}"):
                        with VerticalScroll():
                            yield Static(text, markup=False)
            with TabPane(tr('服务端配置'), id='tab-server'):
                with VerticalScroll():
                    yield Static(yaml_view(yamlio.dump_block(yamlio.to_plain(self.item.listener))))
        yield Footer()

    def load(self):
        """参数按当前宽度排列"""
        for table in self.query('#params'):
            if self.item is not None and table.size.width:
                table.update(self.parameters())

    # ============================= 操作 =============================

    def action_edit(self):
        """修改这个节点的设置; 没有部署记录的(手写的入站)在「入站」中编辑"""
        if self.item is None:
            return
        if self.item.state and self.item.protocol:
            from .deploy import NodeEditScreen
            self.app.push_screen(NodeEditScreen(self.ctx, self.item))
            return
        from .collections import InboundsScreen
        screen = InboundsScreen(self.ctx)
        self.app.push_screen(screen)
        screen.call_after_refresh(screen.open_editor, self.node_name)

    def action_reveal(self):
        self.reveal = not self.reveal
        self.load()

    def action_explain(self):
        """显示或收起参数的讲解(会保存)"""
        from ...i18n import save_preference
        self.explain = not self.explain
        save_preference(self.ctx.paths.ui_file, 'explain', self.explain)
        self.load()
        self.notify(tr('已显示讲解') if self.explain else tr('已收起讲解, 按 i 可以再打开'))

    def _copy(self, text, what):
        if not text:
            self.notify(tr('没有可复制的{what}').format(what=what), severity='warning')
            return
        self.app.copy_to_clipboard(text)
        self.notify(tr('已复制{what}(需要终端支持 OSC 52; 不支持时可按住 Shift 用鼠标选择文本)').format(what=what))

    def action_copy_yaml(self):
        self._copy(self.yaml_text(), tr('客户端 YAML'))

    def action_copy_compact(self):
        self._copy(self.compact_text(), tr(' Compact 配置'))

    def action_copy_uri(self):
        self._copy(self.uri_text(), tr('分享链接'))

    def action_show_qr(self):
        if not (self.client and self.client.uris):
            self.notify(tr('这个节点没有通用的分享链接'), severity='warning')
            return
        self.app.push_screen(QRDialog(f"{self.item.label} · {self.node_name}", self.client.uris))

    def action_cdn(self):
        """修改是否经过 CDN: 开启时填写 CDN 域名, 关闭时客户端直连服务器 IP"""
        from ...core import validators
        from ...core.forms import Field
        from ...core.transport import cdn_domain
        from .editors import FormScreen
        entry = self.item.state if self.item else None
        if not entry:
            self.notify(tr('这个节点没有部署记录, 无法修改'), severity='warning')
            return
        if not deployments.cdn_supported(entry):
            self.notify(tr('只有 WS / gRPC / XHTTP 传输层(TLS 或无 TLS)的节点可以经过 CDN'), severity='warning')
            return
        current = cdn_domain(entry['options']['transport'])
        fields = [
            Field('cdn', tr('通过 CDN 访问'), 'bool', default=bool(current), section="CDN",
                  help=tr('关闭时客户端直连服务器 IP; 开启时客户端连接 CDN 域名(SNI 和 Host 也使用该域名)')),
            Field('cdn_domain', tr('CDN 域名'), default=current or '', required=True, section="CDN",
                  placeholder=tr('已在 CDN 上开启代理并回源到本机的域名'), visible=lambda v: bool(v.get('cdn')),
                  check=lambda value, v, ctx: validators.domain_error(value)),
        ]

        def save(values):
            cdn = (values.get('cdn_domain') or '').strip() if values.get('cdn') else None
            try:
                deployments.set_cdn(self.ctx.paths.config_dir, self.node_name, cdn)
            except (KeyError, MScriptError) as e:
                return str(e)
            self.app.call_later(self.reopen, cdn)
            return None
        self.app.push_screen(FormScreen(tr('CDN 设置 · {node_name}').format(node_name=self.node_name), fields, {}, save,
                                        description=tr('只修改客户端配置, 服务端不变; 修改后请重新生成订阅使用的客户端配置文件'),
                                        saved_message='', save_label=tr('保存')))

    def reopen(self, cdn):
        self.app.switch_screen(NodeDetailScreen(self.ctx, self.node_name))
        self.app.notify(tr('客户端已改为经过 CDN {cdn} 连接').format(cdn=cdn) if cdn else tr('客户端已改为直连服务器 IP'))

    def action_regenerate(self):
        if not (self.item and self.item.state):
            self.notify(tr('这个节点没有部署记录, 无法重新生成'), severity='warning')
            return

        def regenerate(public_ip):
            if not public_ip:
                return
            try:
                deployments.regenerate_client(self.ctx.paths.config_dir, self.node_name, public_ip)
            except (KeyError, MScriptError) as e:
                self.notify(tr('重新生成失败: {e}').format(e=e), severity='error')
                return
            self.app.switch_screen(NodeDetailScreen(self.ctx, self.node_name))
            self.app.notify(tr('已按服务器地址 {public_ip} 重新生成客户端配置').format(public_ip=public_ip))

        self.app.push_screen(InputDialog(
            tr('重新生成客户端配置'), tr('按新的服务器公网 IP 重新生成客户端配置(客户端 server 使用这个地址, TLS 节点的 SNI 仍是证书域名):'),
            value=self.item.state.get('public_ip') or ''), regenerate)

    def action_delete(self):
        if self.item:
            delete_node(self, self.ctx, self.node_name, on_done=self.app.pop_screen)
