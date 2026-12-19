"""命令面板(Ctrl+P): 搜索并直接打开任意功能、协议部署、节点和配置模块"""

from __future__ import annotations

from mscript.i18n import tr

from functools import partial

from textual.command import DiscoveryHit, Hit, Provider

from ..core import protocols
from ..core.errors import ConfigError


class MScriptCommands(Provider):
    """MScript 的导航命令"""

    async def startup(self):
        self.entries = self.build_entries()

    def build_entries(self):
        """[(标题, 说明, 回调, 空搜索时是否显示)]"""
        app = self.app
        entries = [
            (tr('首页'), tr('返回首页: 服务状态和节点列表'), app.go_home, True),
            (tr('部署节点'), tr('选择协议部署新节点'), partial(app.open_screen, 'deploy'), True),
            (tr('配置模块'), tr('分流、出站代理、代理组、规则、DNS 等'), partial(app.open_screen, 'modules'), True),
            (tr('分流总览'), tr('图形化查看流量的去向: 规则 → 出站 → 代理'), partial(app.open_module, 'overview'), True),
            (tr('应用配置修改'), tr('预览草稿的差异, 校验后写入并重新加载'), partial(app.open_screen, 'apply'), True),
            (tr('服务管理'), tr('运行状态、重启、卸载'), partial(app.open_screen, 'service'), True),
            (tr('实时日志'), tr('查看 mihomo 的实时日志'), partial(app.open_screen, 'logs'), True),
            (tr('实时连接'), tr('当前连接的目标、节点、出站和速率'), partial(app.open_screen, 'connections'), True),
            (tr('订阅链接'), tr('管理订阅链接: 新建、二维码、age 加密、服务器设置'), partial(app.open_module, 'subscription'),
             True),
            (tr('新建订阅链接'), tr('用客户端配置生成 HTTPS 订阅链接'), app.new_subscription, False),
        ]
        from .screens.config import MODULES
        for key, name, description in MODULES:
            entries.append((tr('配置 · {name}').format(name=name), description, partial(app.open_module, key), False))
        for protocol in protocols.PROTOCOLS:
            entries.append((tr('部署 · {name}').format(name=protocol.name), protocol.description,
                            partial(app.deploy_protocol, protocol.key), False))
        try:
            nodes = app.ctx.listeners()
        except ConfigError:
            nodes = []
        for item in nodes:
            entries.append((tr('节点 · {name}').format(name=item.name), tr('{label} · 端口 {v0}').format(label=item.label, v0=item.listener.get('port')),
                            partial(app.open_node, item.name), True))
        return entries

    async def discover(self):
        for title, help_text, callback, show in self.entries:
            if show:
                yield DiscoveryHit(title, callback, help=help_text)

    async def search(self, query):
        matcher = self.matcher(query)
        for title, help_text, callback, _ in self.entries:
            score = max(matcher.match(title), matcher.match(help_text) * 0.5)
            if score > 0:
                yield Hit(score, matcher.highlight(title), callback, text=title, help=help_text)
