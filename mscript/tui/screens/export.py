"""客户端配置: 选择节点和模板 → 预览完整配置 → 保存到文件 / 复制"""

from __future__ import annotations

from rich.syntax import Syntax
from rich.text import Text
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Static

from ...core import client_config, validators, yamlio
from ...core.errors import ConfigError
from ...core.forms import Field, text
from ...core.settings import random_secret
from ...system import apply
from ..widgets import header
from .editors import FormScreen


def node_choices(ctx):
    """有客户端配置的已部署节点: [(名称, 说明)] 和 {名称: proxies}"""
    choices, proxies = [], {}
    for item in ctx.listeners():
        client = item.client
        if client and client.proxies:
            choices.append((item.name, f"{item.name} ({item.label}, {len(client.proxies)} 个客户端)"))
            proxies[item.name] = client.proxies
    return choices, proxies


def export_fields(choices):
    def port_check(value, values, ctx):
        return validators.port_error(value)
    return [
        Field('nodes', "节点", 'multi', default=[value for value, _ in choices], choices=choices, required=True,
              section="节点", help="使用部署时保存的客户端配置"),
        Field('template', "分流模板", 'select', default='standard', choices=client_config.TEMPLATES,
              section="分流"),
        Field('dns_mode', "DNS 模式", 'select', default='fake-ip', section="DNS 与 TUN",
              choices=(('fake-ip', 'fake-ip (推荐)'), ('redir-host', 'redir-host'))),
        Field('tun', "启用 TUN(需要客户端以管理员权限或服务模式运行)", 'bool', default=False, section="DNS 与 TUN"),
        Field('sniffer', "启用嗅探", 'bool', default=True, section="DNS 与 TUN"),
        Field('ipv6', "IPv6", 'bool', default=False, section="DNS 与 TUN"),
        Field('mixed_port', "本地代理端口(HTTP + SOCKS5)", 'int', default=7890, section="本地端口", check=port_check),
        Field('allow_lan', "允许局域网设备连接", 'bool', default=False, section="本地端口"),
        Field('controller', "外部控制器地址", default='127.0.0.1:9090', section="本地端口",
              placeholder="留空不启用"),
        Field('secret', "控制器密钥", default=random_secret(), section="本地端口",
              visible=lambda v: bool(text(v, 'controller'))),
    ]


class ClientExportScreen(FormScreen):
    SAVE_LABEL = "生成配置"

    def __init__(self, ctx):
        try:
            choices, proxies = node_choices(ctx)
            error = None if choices else "没有带客户端配置的节点, 请先在首页部署节点"
        except ConfigError as e:
            choices, proxies, error = [], {}, str(e)
        super().__init__("生成客户端配置", export_fields(choices) if choices else [], {},
                         description=error or "用已部署节点的客户端配置生成可以直接导入 mihomo 客户端"
                                              "(Clash Verge Rev、Mihomo Party、FlClash 等)的完整配置")
        self.ctx = ctx
        self.proxies = proxies
        self.unavailable = error

    def action_save(self):
        if self.unavailable:
            self.notify(self.unavailable, severity='warning')
            return
        values = self.collect()
        if values is None:
            return
        selected = [self.proxies[name] for name in values['nodes']]
        options = client_config.ClientOptions(
            template=values['template'], dns_mode=values['dns_mode'], tun=bool(values['tun']),
            sniffer=bool(values['sniffer']), ipv6=bool(values['ipv6']), mixed_port=int(values['mixed_port']),
            allow_lan=bool(values['allow_lan']), controller=text(values, 'controller'),
            secret=text(values, 'secret'))
        config = client_config.build(client_config.collect_proxies(selected), options)
        self.app.push_screen(ClientPreviewScreen(self.ctx, yamlio.dump_block(config)))


class ClientPreviewScreen(Screen):
    SUB_TITLE = "客户端配置"
    BINDINGS = [
        Binding('escape', 'app.pop_screen', '返回'),
        Binding('s', 'save', '保存到文件'),
        Binding('y', 'copy', '复制'),
    ]

    def __init__(self, ctx, text):
        super().__init__()
        self.ctx = ctx
        self.text = text
        self.saved = None

    def compose(self):
        yield header()
        yield Static("客户端配置预览", classes='screen-title')
        yield Static("s 保存到服务器上的文件(下载后导入客户端) · y 复制到剪贴板", classes='hint')
        with VerticalScroll():
            yield Static(Syntax(self.text, 'yaml', theme='ansi_dark', background_color='default', word_wrap=True))
        yield Static('', id='saved', classes='panel')
        yield Footer()

    def on_mount(self):
        self.query_one('#saved').display = False

    def action_save(self):
        self.saved = apply.export_file(self.ctx.paths, "client", self.text)
        label = self.query_one('#saved', Static)
        label.update(Text.assemble(("✓ 已保存到 ", 'green'), str(self.saved),
                                   "\n可以用 scp 下载, 或在客户端中以本地文件导入"))
        label.display = True
        self.notify(f"已保存到 {self.saved}")

    def action_copy(self):
        self.app.copy_to_clipboard(self.text)
        self.notify("已复制客户端配置(需要终端支持 OSC 52)")
