"""节点详情: 概要、客户端配置(YAML / Compact)、分享链接和二维码、服务端配置"""

from __future__ import annotations

from mscript.i18n import tr

from rich.syntax import Syntax
from rich.text import Text
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import Footer, Static, TabbedContent, TabPane

from ...core import deployments, hints, yamlio
from ...core.describe import cert_domain, listener_ports, listener_security
from ...core.errors import ConfigError, MScriptError
from ...core.ports import listener_transports
from ..dialogs import InputDialog, QRDialog
from ..base import MScreen
from ..visual import TAG_COLORS, chip, code_chip, ink, relative_time
from ..widgets import header, key_value_table, qr_text
from .common import delete_node


def yaml_view(text):
    return Syntax(text, 'yaml', theme='ansi_dark', background_color='default', word_wrap=True)


class NodeDetailScreen(MScreen):
    SUB_TITLE = tr('节点详情')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('y', 'copy_yaml', tr('复制 YAML')),
        Binding('c', 'copy_compact', tr('复制 Compact')),
        Binding('u', 'copy_uri', tr('复制链接')),
        Binding('v', 'show_qr', tr('二维码')),
        Binding('g', 'regenerate', tr('重新生成')),
        Binding('n', 'cdn', tr('CDN 设置')),
        Binding('d', 'delete', tr('删除节点')),
    ]

    def __init__(self, ctx, node_name):
        super().__init__()
        self.ctx = ctx
        self.node_name = node_name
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

    def summary_rows(self):
        item = self.item
        if item.state and item.protocol:
            rows = list(item.protocol.summary(item.state['options']).items())
            rows += [(tr('服务器地址'), item.state.get('public_ip')),
                     (tr('部署时间'), self.when(item.state.get('created'))),
                     (tr('更新时间'), self.when(item.state.get('updated')))]
            return rows
        return [(tr('类型'), item.listener.get('type')), (tr('端口'), listener_ports(item.listener)),
                (tr('安全层 / 伪装'), listener_security(item.listener))]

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
        lines += ["", tr('防火墙需要放行端口 {port} ({v0}):').format(port=port, v0='/'.join(t.upper() for t in transports))]
        for system, commands in hints.firewall_commands(port, transports).items():
            lines.append(f"  {system}:")
            lines += [f"    {command}" for command in commands]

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
                    chip(self.item.label, TAG_COLORS['transport']), " ", chip(listener_ports(listener), TAG_COLORS['transport']), " ",
                    chip(listener_security(listener), TAG_COLORS['feature']))
        yield Static(title, classes='protocol-title')
        with TabbedContent(id='tabs'):
            with TabPane(tr('概要'), id='tab-summary'):
                with VerticalScroll():
                    yield Static(key_value_table(self.summary_rows()))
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

    # ============================= 操作 =============================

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
