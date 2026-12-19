"""客户端配置: 选择节点和模板 → 预览完整配置 → 保存到文件 / 复制 / 创建订阅链接"""

from __future__ import annotations

from mscript.i18n import tr

from rich.syntax import Syntax
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Footer, Static

from ...core import client_config, subscription, validators, yamlio
from ...core.errors import ConfigError
from ...core.forms import Field, text
from ...core.settings import random_secret
from ...system import apply
from .. import motion
from ..base import MScreen
from ..visual import ink
from ..widgets import header
from .editors import FormScreen


def node_choices(ctx):
    """有客户端配置的已部署节点: [(名称, 说明)] 和 {名称: proxies}"""
    choices, proxies = [], {}
    for item in ctx.listeners():
        client = item.client
        if client and client.proxies:
            choices.append((item.name, tr('{name} ({label}, {v0} 个客户端)').format(name=item.name, label=item.label, v0=len(client.proxies))))
            proxies[item.name] = client.proxies
    return choices, proxies


def export_fields(choices):
    def port_check(value, values, ctx):
        return validators.port_error(value)
    return [
        Field('nodes', tr('节点'), 'multi', default=[value for value, _ in choices], choices=choices, required=True,
              section=tr('节点'), help=tr('使用部署时保存的客户端配置')),
        Field('template', tr('分流模板'), 'select', default='standard', choices=client_config.TEMPLATES,
              section=tr('分流')),
        Field('dns_mode', tr('DNS 模式'), 'select', default='fake-ip', section=tr('DNS 与 TUN'),
              choices=(('fake-ip', tr('fake-ip (推荐)')), ('redir-host', 'redir-host'))),
        Field('tun', tr('启用 TUN(需要客户端以管理员权限或服务模式运行)'), 'bool', default=False, section=tr('DNS 与 TUN')),
        Field('sniffer', tr('启用嗅探'), 'bool', default=True, section=tr('DNS 与 TUN')),
        Field('ipv6', "IPv6", 'bool', default=False, section=tr('DNS 与 TUN')),
        Field('mixed_port', tr('本地代理端口(HTTP + SOCKS5)'), 'int', default=7890, section=tr('本地端口'), check=port_check),
        Field('allow_lan', tr('允许局域网设备连接'), 'bool', default=False, section=tr('本地端口')),
        Field('controller', tr('外部控制器地址'), default='127.0.0.1:9090', section=tr('本地端口'),
              placeholder=tr('留空不启用')),
        Field('secret', tr('控制器密钥'), default=random_secret(), section=tr('本地端口'),
              visible=lambda v: bool(text(v, 'controller'))),
        Field('file_name', tr('文件名'), default='client', section=tr('保存'), required=True,
              check=lambda value, v, ctx: subscription.export_name_error(value),
              help=tr('保存为 exports/<文件名>.yaml; 同名文件会被覆盖, 使用这个文件的订阅链接会自动更新')),
    ]


class ClientExportScreen(FormScreen):
    SAVE_LABEL = tr('生成配置')

    def __init__(self, ctx, then_subscribe=False):
        try:
            choices, proxies = node_choices(ctx)
            error = None if choices else tr('没有带客户端配置的节点, 请先在首页部署节点')
        except ConfigError as e:
            choices, proxies, error = [], {}, str(e)
        super().__init__(tr('生成客户端配置'), export_fields(choices) if choices else [], {},
                         description=error or tr('用已部署节点的客户端配置生成可以直接导入 mihomo 客户端(Clash Verge Rev、Mihomo Party、FlClash 等)的完整配置'))
        self.ctx = ctx
        self.proxies = proxies
        self.unavailable = error
        self.then_subscribe = then_subscribe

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
        self.app.push_screen(ClientPreviewScreen(self.ctx, yamlio.dump_block(config), text(values, 'file_name'),
                                                 then_subscribe=self.then_subscribe))


class ClientPreviewScreen(MScreen):
    SUB_TITLE = tr('客户端配置')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('s', 'save', tr('保存到文件')),
        Binding('b', 'subscribe', tr('创建订阅链接')),
        Binding('y', 'copy', tr('复制')),
    ]

    def __init__(self, ctx, text, file_name='client', then_subscribe=False):
        super().__init__()
        self.ctx = ctx
        self.text = text
        self.file_name = file_name
        self.then_subscribe = then_subscribe
        self.saved = None

    def compose(self):
        yield header()
        yield Static(tr('客户端配置预览'), classes='screen-title')
        yield Static(tr('s 保存到服务器上的文件 · b 保存并创建订阅链接(客户端填写链接即可导入和更新) · y 复制到剪贴板'),
                     classes='hint')
        with VerticalScroll():
            yield Static(Syntax(self.text, 'yaml', theme='ansi_dark', background_color='default', word_wrap=True))
        yield Static('', id='saved', classes='panel')
        with Horizontal(classes='buttons'):
            yield Button(tr('保存到文件 (s)'), id='save')
            yield Button(tr('创建订阅链接 (b)'), variant='primary', id='subscribe')
            yield Button(tr('复制 (y)'), id='copy')
        yield Footer()

    def on_mount(self):
        self.query_one('#saved').display = False

    @on(Button.Pressed)
    def _pressed(self, event):
        getattr(self, f"action_{event.button.id}")()

    def action_save(self):
        self.saved = apply.export_named(self.ctx.paths, self.file_name, self.text)
        label = self.query_one('#saved', Static)
        parts = [(tr('✓ 已保存到 '), "bold $ok"), (str(self.saved), "$heading")]
        try:
            config = subscription.load(subscription.config_path(self.ctx.paths.config_dir))
            using = subscription.subscriptions_using(config, self.saved.name)
        except ConfigError:
            using = []
        if using:
            parts.append((tr('\n订阅 {v0} 使用这个文件, 客户端下次更新订阅时会拿到新的配置').format(v0=', '.join(using)), "$ok"))
        else:
            parts.append((tr('\n可以用 scp 下载后以本地文件导入; 也可以按 b 创建订阅链接, 客户端填写链接即可导入'), "$muted"))
        label.update(ink(*parts))
        label.display = True
        motion.flash(label, "$ok")
        self.notify(tr('已保存到 {saved}').format(saved=self.saved))
        if self.then_subscribe and not using:
            self.then_subscribe = False
            self.action_subscribe()

    def action_subscribe(self):
        if self.saved is None:
            self.then_subscribe = False
            self.action_save()
        from .subscription import open_new_subscription
        open_new_subscription(self.app, self.saved.name)

    def action_copy(self):
        self.app.copy_to_clipboard(self.text)
        self.notify(tr('已复制客户端配置(需要终端支持 OSC 52)'))
