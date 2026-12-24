"""「我想…」: 用日常语言描述想做的事, 选中后直接打开对应的页面并带好选项"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass
from typing import Callable

from rich.cells import cell_len
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from .base import MDialog
from .cells import clip
from .theme import BLUE, GREEN, PURPLE, RED, fill, tone
from .visual import ink, pad


@dataclass(frozen=True)
class Goal:
    """
    Attributes:
        words: 搜索时额外匹配的词
        run: 在界面线程中执行, 参数为 app
        needs_node: 需要先有节点
    """
    group: str
    title: str
    note: str
    words: str
    run: Callable
    needs_node: bool = False


def _home(action):
    """回到首页后执行首页的 action"""
    def run(app):
        app.action_section('home')
        app.call_later(app.home.run_action, action)
    return run


def _wizard(**values):
    def run(app):
        app.action_section('overview')
        app.call_later(app.open_wizard, values)
    return run


def _new_profile(app):
    """打开新建客户端配置的表单"""
    app.action_section('profiles')
    app.call_later(app.screen.run_action, 'new')


def _edit_node(key):
    """编辑总览中选中的节点, 并把焦点放到某一项"""
    def go(app):
        name = app.home.flow.selected_name if app.home.flow.selected_name else app.setup.nodes[0].name
        item = app.ctx.find(name)
        if item is None or not (item.state and item.protocol):
            app.open_module('inbounds')
            return
        from .screens.deploy import NodeEditScreen
        app.push_screen(NodeEditScreen(app.ctx, item, focus=key))
    return go


DEVICES, TROUBLE, ROUTES, OTHERS = tr('让设备用上'), tr('出问题了'), tr('改流量去向'), tr('其它')
GROUP_COLORS = {DEVICES: GREEN, TROUBLE: RED, ROUTES: BLUE, OTHERS: PURPLE}
GOALS = (
    Goal(DEVICES, tr('把节点装到手机上'), tr('显示选中节点的二维码, 手机客户端扫一扫'), "phone qr 二维码 扫码 手机", _home('show_qr'), True),
    Goal(DEVICES, tr('把节点发到电脑或发给别人'), tr('复制分享链接, 粘贴到客户端就能导入'), "link copy 链接 电脑 朋友 分享", _home('copy_uri'), True),
    Goal(DEVICES, tr('再开一个节点'), tr('选协议, 填两三项, 一分钟左右部署好'), "deploy new 部署 新建 朋友", lambda app: app.open_screen('deploy')),
    Goal(DEVICES, tr('给别人单独开一个账号'), tr('每个人有自己的密码和链接, 不想给他用了就删掉那一行'), "user account password 用户 账号 密码 朋友 多用户",
         _edit_node('more_users'), True),
    Goal(DEVICES, tr('改节点的端口、密码或加密方式'), tr('打开选中节点的设置, 没有改动的保持不变'), "edit change port password 修改 编辑 端口 密码",
         _edit_node('port'), True),
    Goal(DEVICES, tr('给手机、电脑或路由器做一份配置'), tr('选好设备就能建, 分流规则已经配好, 可以顺便建订阅链接'),
         "client profile clash 客户端 配置 手机 电脑 路由器 新建", _new_profile, True),
    Goal(DEVICES, tr('让所有设备自动更新配置'), tr('建一个订阅链接, 以后改配置不用再逐台导入'), "subscription 订阅 更新",
         lambda app: app.action_section('subscription'), True),
    Goal(TROUBLE, tr('连不上了, 查一下原因'), tr('逐项检查服务、端口、证书和线路, 告诉你哪里不对'), "broken check 连不上 断网 体检 诊断",
         _home('checkup')),
    Goal(TROUBLE, tr('端口被防火墙拦住了'), tr('看哪些端口没放行, 按一下就能放行'), "firewall port ufw 防火墙 端口 放行 开放",
         lambda app: app.action_section('firewall')),
    Goal(TROUBLE, tr('网速慢, 看看谁在占带宽'), tr('按速度排列现在的所有连接'), "slow speed 慢 卡 带宽 占用",
         lambda app: app.action_section('connections')),
    Goal(TROUBLE, tr('看看最近报了什么错'), tr('只显示日志里的警告和错误'), "log error 日志 报错 错误", lambda app: app.open_logs(warnings=True)),
    Goal(TROUBLE, tr('重启一下试试'), tr('重启 mihomo, 现在的连接会断开约 2 秒'), "restart 重启", _home('restart')),
    Goal(TROUBLE, tr('回到之前能用的配置'), tr('从备份里选一个时间点恢复, 恢复前会先备份现在的'), "backup restore undo 备份 恢复 撤销 回滚",
         lambda app: app.open_module('backups')),
    Goal(ROUTES, tr('让 ChatGPT、Claude 走指定线路'), tr('规则已经选好, 只要选走哪条线'), "ai openai claude chatgpt gemini 解锁",
         _wizard(presets=['geosite-category-ai-!cn'])),
    Goal(ROUTES, tr('让 Netflix、YouTube 走指定线路'), tr('规则已经选好, 只要选走哪条线'), "netflix youtube disney 流媒体 解锁",
         _wizard(presets=['geosite-netflix', 'geosite-youtube', 'geosite-disney'])),
    Goal(ROUTES, tr('屏蔽广告'), tr('把常见的广告域名直接拦掉'), "ads block 广告 拦截",
         _wizard(presets=['geosite-category-ads-all'], target='REJECT')),
    Goal(ROUTES, tr('加一条出口线路(WARP 或另一台服务器)'), tr('粘贴分享链接就能加进来'), "warp proxy relay 落地 中转 出站",
         lambda app: app.open_module('proxies')),
    Goal(ROUTES, tr('改手机或电脑上的分流'), tr('改的是设备用的配置, 保存后设备自动更新'), "client rules 客户端 分流 规则",
         lambda app: app.action_section('routes')),
    Goal(OTHERS, tr('看看服务器还撑不撑得住'), tr('服务状态、占用和运行详情'), "server cpu memory 服务器 内存 状态",
         lambda app: app.action_section('service')),
    Goal(OTHERS, tr('换界面的颜色、动画或语言'), tr('修改后马上生效并保存'), "theme color motion language 主题 语言 外观",
         lambda app: app.action_ui_settings()),
)


def matching(query, has_nodes=True):
    """符合搜索文字的条目; 没有节点时去掉需要节点的"""
    words = query.lower().split()
    return [goal for goal in GOALS if (has_nodes or not goal.needs_node)
            and all(word in f"{goal.title} {goal.note} {goal.words} {goal.group}".lower() for word in words)]


class GoalsDialog(MDialog):
    """说出想做的事; 返回选中的 Goal, 取消时返回 None"""

    DEFAULT_CSS = """
    GoalsDialog { align: center middle; }
    GoalsDialog #goal-list { height: auto; max-height: 26; border: none; padding: 0; }
    GoalsDialog #goal-input { margin: 1 0; }
    """
    BINDINGS = [
        Binding('escape', 'cancel', tr('取消')),
        Binding('down', 'move(1)', show=False, priority=True),
        Binding('up', 'move(-1)', show=False, priority=True),
    ]

    def compose(self):
        with Vertical(classes='dialog'):
            yield Static(ink(("▌", "$signal"), (tr(' 我想…'), "bold $heading")), classes='dialog-title')
            yield Input(placeholder=tr('随便打几个字, 比如 手机、慢、广告、备份'), id='goal-input')
            yield OptionList(id='goal-list')
            yield Static(ink(("↑↓ ", "bold $heading"), (tr('选择   '), "$muted"), ("Enter ", "bold $heading"),
                             (tr('去做   '), "$muted"), ("Esc ", "bold $heading"), (tr('返回'), "$muted")))

    def on_mount(self):
        self.has_nodes = bool(self.app.setup.nodes)
        self.fill('')
        self.query_one('#goal-input', Input).focus()

    def on_resize(self):
        """说明按列表的实际宽度截短"""
        self.call_after_refresh(lambda: self.fill(self.query_one('#goal-input', Input).value.strip()))

    def fill(self, query):
        self.shown = matching(query, self.has_nodes)
        width = max([cell_len(goal.title) for goal in GOALS])
        room = self.query_one('#goal-list', OptionList).scrollable_content_region.width or 100
        options, group = [], None
        for index, goal in enumerate(self.shown):
            if goal.group != group:
                if group is not None:
                    options.append(None)
                group = goal.group
                options.append(Option(Text.assemble(("▌", fill(GROUP_COLORS[group])), (goal.group, tone('muted'))), disabled=True))
            text = Text("  " + pad(goal.title, width) + "  ", style=f"bold {tone('heading')}")
            text.append(clip(goal.note, max(room - width - 8, 10)), style=f"not bold {tone('muted')}")
            options.append(Option(text, id=str(index)))
        if not options:
            options.append(Option(Text(tr('没有找到。换个说法试试, 或按 Esc 后用 Ctrl+P 搜索所有功能'), style=tone('muted')), disabled=True))
        listing = self.query_one('#goal-list', OptionList)
        listing.clear_options()
        listing.add_options(options)
        listing.highlighted = next((index for index in range(listing.option_count)
                                    if not listing.get_option_at_index(index).disabled), None)

    @on(Input.Changed, '#goal-input')
    def _typed(self, event):
        self.fill(event.value.strip())

    @on(Input.Submitted, '#goal-input')
    def _submitted(self):
        self.query_one('#goal-list', OptionList).action_select()

    @on(OptionList.OptionSelected, '#goal-list')
    def _selected(self, event):
        self.dismiss(self.shown[int(event.option.id)])

    def action_move(self, delta):
        listing = self.query_one('#goal-list', OptionList)
        listing.action_cursor_down() if delta > 0 else listing.action_cursor_up()

    def action_cancel(self):
        self.dismiss(None)
