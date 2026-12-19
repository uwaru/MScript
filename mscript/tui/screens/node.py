"""节点详情: 概要、客户端配置(YAML / Compact)、分享链接和二维码、服务端配置"""

from __future__ import annotations

from rich.syntax import Syntax
from rich.text import Text
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Static, TabbedContent, TabPane

from ...core import deployments, hints, yamlio
from ...core.describe import cert_domain, listener_ports, listener_security
from ...core.errors import ConfigError, MScriptError
from ...core.ports import listener_transports
from ..dialogs import InputDialog, QRDialog
from ..visual import badge, badges, color_for
from ..widgets import header, key_value_table, qr_text
from .common import delete_node


def yaml_view(text):
    return Syntax(text, 'yaml', theme='ansi_dark', background_color='default', word_wrap=True)


class NodeDetailScreen(Screen):
    SUB_TITLE = "节点详情"
    BINDINGS = [
        Binding('escape', 'app.pop_screen', '返回'),
        Binding('y', 'copy_yaml', '复制 YAML'),
        Binding('c', 'copy_compact', '复制 Compact'),
        Binding('u', 'copy_uri', '复制链接'),
        Binding('v', 'show_qr', '二维码'),
        Binding('g', 'regenerate', '重新生成'),
        Binding('n', 'cdn', 'CDN 设置'),
        Binding('d', 'delete', '删除节点'),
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
            self.error = f"无法读取 config.yaml: {e}"
        if self.item is None and not self.error:
            self.error = f"没有找到节点 {node_name}"
        self.client = self.item.client if self.item else None

    # ============================= 内容 =============================

    def summary_rows(self):
        item = self.item
        if item.state and item.protocol:
            rows = list(item.protocol.summary(item.state['options']).items())
            rows += [("服务器地址", item.state.get('public_ip')), ("部署时间", item.state.get('created')),
                     ("更新时间", item.state.get('updated'))]
            return rows
        return [("类型", item.listener.get('type')), ("端口", listener_ports(item.listener)),
                ("安全层 / 伪装", listener_security(item.listener))]

    def notes_text(self):
        item, client = self.item, self.client
        lines = []
        if client:
            lines += [f"• {note}" for note in client.notes]
        else:
            lines.append("• 没有保存的客户端配置: 这个节点没有部署记录, 重新部署后可以在这里查看")

        port = item.listener.get('port')
        transports = tuple(client.firewall) if client else listener_transports(item.listener)
        lines += ["", f"防火墙需要放行端口 {port} ({'/'.join(t.upper() for t in transports)}):"]
        for system, commands in hints.firewall_commands(port, transports).items():
            lines.append(f"  {system}:")
            lines += [f"    {command}" for command in commands]

        lines += ["", "服务管理:"]
        lines += [f"  {label}: {command}" for label, command in hints.service_commands(self.ctx.deployment())]

        domain = cert_domain(item.listener)
        if domain:
            cert_file, key_file = self.ctx.paths.cert_paths(domain)
            lines += ["", f"证书: {cert_file}", f"私钥: {key_file}"]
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
            yield Static(Text(self.error, style='red'), classes='panel')
            yield Footer()
            return
        listener = self.item.listener
        title = Text()
        title.append_text(badges(badge(self.item.label, color_for(self.item.label)),
                                 badge(listener_ports(listener), "#38BDF8"),
                                 badge(listener_security(listener), "#A78BFA")))
        title.append(f"  {self.item.name}", style='bold')
        yield Static(title, classes='protocol-title')
        with TabbedContent(id='tabs'):
            with TabPane("概要", id='tab-summary'):
                with VerticalScroll():
                    yield Static(key_value_table(self.summary_rows()))
                    yield Static(self.notes_text(), id='notes')
            if self.client:
                with TabPane("客户端 YAML", id='tab-yaml'):
                    with VerticalScroll():
                        yield Static(yaml_view(self.yaml_text()))
                with TabPane("Compact", id='tab-compact'):
                    with VerticalScroll():
                        yield Static(self.compact_text(), markup=False)
                if self.client.uris:
                    with TabPane("分享链接 / 二维码", id='tab-uri'):
                        with VerticalScroll():
                            for uri in self.client.uris:
                                yield Static(uri, markup=False, classes='uri')
                                yield Static(qr_text(uri), classes='qr')
                for index, (label, text) in enumerate(self.client.extras.items()):
                    with TabPane(f"{label} 格式", id=f"tab-extra-{index}"):
                        with VerticalScroll():
                            yield Static(text, markup=False)
            with TabPane("服务端配置", id='tab-server'):
                with VerticalScroll():
                    yield Static(yaml_view(yamlio.dump_block(yamlio.to_plain(self.item.listener))))
        yield Footer()

    # ============================= 操作 =============================

    def _copy(self, text, what):
        if not text:
            self.notify(f"没有可复制的{what}", severity='warning')
            return
        self.app.copy_to_clipboard(text)
        self.notify(f"已复制{what}(需要终端支持 OSC 52; 不支持时可按住 Shift 用鼠标选择文本)")

    def action_copy_yaml(self):
        self._copy(self.yaml_text(), "客户端 YAML")

    def action_copy_compact(self):
        self._copy(self.compact_text(), " Compact 配置")

    def action_copy_uri(self):
        self._copy(self.uri_text(), "分享链接")

    def action_show_qr(self):
        if not (self.client and self.client.uris):
            self.notify("这个节点没有通用的分享链接", severity='warning')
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
            self.notify("这个节点没有部署记录, 无法修改", severity='warning')
            return
        if not deployments.cdn_supported(entry):
            self.notify("只有 WS / gRPC / XHTTP 传输层(TLS 或无 TLS)的节点可以经过 CDN", severity='warning')
            return
        current = cdn_domain(entry['options']['transport'])
        fields = [
            Field('cdn', "通过 CDN 访问", 'bool', default=bool(current), section="CDN",
                  help="关闭时客户端直连服务器 IP; 开启时客户端连接 CDN 域名(SNI 和 Host 也使用该域名)"),
            Field('cdn_domain', "CDN 域名", default=current or '', required=True, section="CDN",
                  placeholder="已在 CDN 上开启代理并回源到本机的域名", visible=lambda v: bool(v.get('cdn')),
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
        self.app.push_screen(FormScreen(f"CDN 设置 · {self.node_name}", fields, {}, save,
                                        description="只修改客户端配置, 服务端不变; 修改后请重新生成订阅使用的客户端配置文件",
                                        saved_message='', save_label="保存"))

    def reopen(self, cdn):
        self.app.switch_screen(NodeDetailScreen(self.ctx, self.node_name))
        self.app.notify(f"客户端已改为经过 CDN {cdn} 连接" if cdn else "客户端已改为直连服务器 IP")

    def action_regenerate(self):
        if not (self.item and self.item.state):
            self.notify("这个节点没有部署记录, 无法重新生成", severity='warning')
            return

        def regenerate(public_ip):
            if not public_ip:
                return
            try:
                deployments.regenerate_client(self.ctx.paths.config_dir, self.node_name, public_ip)
            except (KeyError, MScriptError) as e:
                self.notify(f"重新生成失败: {e}", severity='error')
                return
            self.app.switch_screen(NodeDetailScreen(self.ctx, self.node_name))
            self.app.notify(f"已按服务器地址 {public_ip} 重新生成客户端配置")

        self.app.push_screen(InputDialog(
            "重新生成客户端配置", "按新的服务器公网 IP 重新生成客户端配置(客户端 server 使用这个地址, TLS 节点的 SNI 仍是证书域名):",
            value=self.item.state.get('public_ip') or ''), regenerate)

    def action_delete(self):
        if self.item:
            delete_node(self, self.ctx, self.node_name, on_done=self.app.pop_screen)
