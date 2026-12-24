"""MScript 终端界面"""

from __future__ import annotations

from mscript.i18n import tr

from rich.color import ColorSystem
from textual import work
from textual.app import App, ScreenStackError, SystemCommand
from textual.binding import Binding

from ..core.errors import ConfigError
from . import health, motion, nav
from .base import MScreen
from .client import ClientContext
from .commands import MScriptCommands
from .context import AppContext
from .curtain import slices
from .hostinfo import os_name
from .live import INTERVAL, LiveHub
from .painter import Painter
from .screens.dashboard import DashboardScreen
from .terminal import color_depth
from .theme import DEFAULT_THEME, THEMES, complete_variables, outbound_names, set_outbounds, theme_256
from .visual import load_preference, load_theme, save_theme

SETUP_EVERY = 15        # 每几次运行数据更新一次配置信息


class MScriptApp(App):
    TITLE = "MScript"
    SUB_TITLE = tr('Mihomo 服务端部署与管理')
    CSS_PATH = "mscript.tcss"
    COMMANDS = App.COMMANDS | {MScriptCommands}
    BINDINGS = [
        Binding('ctrl+p', 'command_palette', tr('搜索'), show=False, priority=True,
                tooltip=tr('搜索任意功能、协议、节点和配置模块')),
        Binding('space', 'goals', tr('我想…'), key_display=tr('空格')),
        Binding('question_mark', 'help', tr('讲解')),
        Binding('f1', 'help', tr('讲解'), show=False),
        Binding('ctrl+t', 'change_theme', tr('主题'), show=False),
        Binding('f2', 'language', 'Language', show=False),
        Binding('f3', 'ui_settings', tr('界面设置'), show=False),
        Binding('ctrl+l', 'redraw', tr('重绘画面'), show=False),
        Binding(nav.SCOPE_KEY, 'scope', tr('切换服务端和客户端'), show=False),
        *[Binding(key, f"jump('{key}')", show=False) for key, _, _ in nav.SERVER_SECTIONS],
    ]

    def __init__(self, ctx=None):
        super().__init__()
        self.ctx = ctx or AppContext()
        self.clients = ClientContext(self.ctx)      # 客户端工作区
        self.hub = LiveHub(self.ctx)
        self.setup = health.Setup()
        self.checks = []
        self.draft = None               # 草稿中未应用的 (新增行数, 删除行数)
        self.version = None
        self.system_name = os_name()
        self.outbounds = []             # 服务端的出站名称, 决定它们的颜色
        self.colored = None             # 现在的颜色是给哪个工作区、哪份配置登记的
        self.turn = 0
        self.reading = False
        self.frame = None               # 换页前的画面: (各行内容, 是否进入下一层)
        self.hold_frame = False
        self.painter = Painter()
        self.color_depth = 'truecolor'
        self.theme_variables = {}
        self.use_color_depth(self.color_depth)
        saved = load_theme(self.ctx.paths.ui_file)
        self.theme = saved if saved in self.available_themes else DEFAULT_THEME
        if motion.env_level() is None:
            level = load_preference(self.ctx.paths.ui_file, 'motion', str)
            if level in motion.LEVELS:
                self.animation_level = level

    def run(self, *args, **kwargs):
        self.use_color_depth(color_depth(preference=load_preference(self.ctx.paths.ui_file, 'color', str)))
        return super().run(*args, **kwargs)

    def use_color_depth(self, depth):
        """设置终端的色彩: 真彩, 或 256 色(使用专门的配色)"""
        self.color_depth = depth
        for theme in THEMES:
            self.register_theme(theme_256(theme) if depth == '256' else theme)
        self.console._color_system = ColorSystem.EIGHT_BIT if depth == '256' else ColorSystem.TRUECOLOR
        if self.is_running:
            self._invalidate_css()
            self.refresh_css(animate=False)
            self.call_after_refresh(self.restyle_screens)

    def get_css_variables(self):
        variables = complete_variables(super().get_css_variables())
        self.theme_variables = variables
        return variables

    def get_default_screen(self):
        return DashboardScreen(self.ctx)

    def on_mount(self):
        self.theme_changed_signal.subscribe(self, self._theme_changed)
        self.app_resume_signal.subscribe(self, lambda _: self.painter.reset())
        self.poll()
        self.refresh_setup()
        self.set_interval(INTERVAL, self.poll)
        if motion.allowed(self, 'full') and load_preference(self.ctx.paths.ui_file, 'splash', bool) is not False:
            from .screens.splash import SplashScreen
            self.push_screen(SplashScreen(self.ctx))

    # ============================= 输出 =============================

    def _display(self, screen, renderable):
        super()._display(screen, self.painter.wrap(renderable, self.size))

    def on_resize(self):
        self.painter.reset()

    def action_redraw(self):
        """重新发送整个画面: 其它程序的输出弄乱终端时使用"""
        self.painter.reset()
        self.screen.refresh()

    def _theme_changed(self, theme):
        save_theme(self.ctx.paths.ui_file, theme.name)
        self.call_after_refresh(self.restyle_screens)

    def restyle_screens(self):
        """切换主题后重绘直接使用颜色值的内容"""
        for screen in self.screen_stack:
            restyle = getattr(screen, 'restyle', None)
            if callable(restyle):
                restyle()

    # ============================= 工作区 =============================

    @property
    def scope(self):
        """当前的工作区: 'server' / 'client'"""
        return nav.current_scope(self)

    @property
    def active(self):
        """当前工作区的运行环境"""
        return self.clients if self.scope == 'client' else self.ctx

    # ============================= 运行数据 =============================

    @property
    def home(self):
        """首页"""
        return self.screen_stack[0]

    def poll(self):
        """读取一次运行数据; 上一次还没有读完时跳过"""
        self.turn += 1
        if self.turn % SETUP_EVERY == 0:
            self.refresh_setup()
        if not self.reading:
            self.reading = True
            self._read_live()

    @work(thread=True, group='live-data', exit_on_error=False)
    def _read_live(self):
        try:
            reading = self.hub.read()
        finally:
            self.reading = False
        self.call_from_thread(self.accept_live, reading)

    def accept_live(self, reading):
        self.hub.accept(reading)
        self.update_checks()

    @work(thread=True, exclusive=True, group='setup-data', exit_on_error=False)
    def refresh_setup(self):
        """重新读取节点、规则、证书、订阅、备份、客户端配置和 mihomo 版本"""
        from ..core.session import ConfigSession
        try:
            session = ConfigSession(self.ctx.paths.config_dir)
            names = outbound_names(session)
        except ConfigError:
            session, names = None, []
        setup = health.read_setup(self.ctx, session)
        synced = self.clients.follow_server()
        setup.profiles = self.clients.summaries()
        _, _, version = self.ctx.service_info()
        self.call_from_thread(self.accept_setup, setup, names, version, synced)

    def accept_setup(self, setup, names, version, synced=()):
        self.outbounds = names
        ports = [{(item.name, item.listener.get('port')) for item in entry.nodes} for entry in (self.setup, setup)]
        if self.setup.loaded and ports[1] - ports[0]:
            self.hub.forget_ports()
        self.setup, self.version = setup, version
        self.ctx.firewall = setup.firewall
        self.clients.fetches = setup.requests
        self.clients.accept(setup.profiles)
        self.color_outbounds()
        if synced:
            self.notify(self.clients.synced_text(synced), title=tr('客户端配置跟着服务器更新了'))
        self.update_checks()

    def enter_scope(self):
        """换到另一个工作区时, 出站的颜色跟着换"""
        if self.colored != (self.scope, self.clients.file):
            self.color_outbounds()

    def color_outbounds(self):
        """登记当前工作区里的出站, 决定它们的颜色"""
        self.colored = (self.scope, self.clients.file)
        names = self.outbounds
        if self.scope == 'client':
            try:
                names = outbound_names(self.clients.session())
            except ConfigError:
                names = []
        set_outbounds(names)

    def update_checks(self):
        """根据最新的数据重新判断各项是否正常, 并更新正在显示的页面"""
        self.draft = self.ctx.draft_count()
        self.checks = health.evaluate(self.setup, self.hub, self.draft)
        for screen in reversed(self.screen_stack):
            if isinstance(screen, MScreen):
                screen.live_update()
                break

    # ============================= 换页 =============================

    def _lift(self, forward):
        """记录当前画面, 新页面打开时用作幕布"""
        if self.hold_frame:
            return
        self.frame = None
        try:
            screen = self.screen
        except ScreenStackError:
            return
        if isinstance(screen, MScreen) and screen.size.width > nav.WIDTH and motion.allowed(self):
            self.frame = (screen._compositor.render_strips(), forward)

    def take_curtain(self):
        """用记录的画面生成幕布, 没有画面时为空"""
        frame, self.frame = self.frame, None
        if frame is None or self.hold_frame:
            self.frame = frame
            return []
        return slices(frame[0], nav.WIDTH, self.size.width, frame[1])

    def push_screen(self, screen, *args, **kwargs):
        if isinstance(screen, MScreen):
            self._lift(True)
        return super().push_screen(screen, *args, **kwargs)

    def switch_screen(self, screen):
        if isinstance(screen, MScreen):
            self._lift(True)
        return super().switch_screen(screen)

    def pop_screen(self):
        stack = self.screen_stack
        if len(stack) > 1 and isinstance(stack[-1], MScreen) and isinstance(stack[-2], MScreen):
            self._lift(False)
            self._cover(stack[-2])
        return super().pop_screen()

    def _cover(self, screen):
        """在即将重新显示的页面上盖好幕布"""
        curtain = self.take_curtain()
        if curtain:
            screen.curtain = curtain
            screen.mount(*curtain)

    # ============================= 导航 =============================

    def action_jump(self, key):
        """按数字键切换到当前工作区的一个页面"""
        self.action_section(next(section for number, section, _ in nav.SECTIONS[self.scope] if number == key))

    def action_scope(self, scope=None):
        """切换服务端和客户端; 不给出时切换到另一个"""
        scope = scope or ('server' if self.scope == 'client' else 'client')
        if scope != self.scope:
            self.action_section(nav.SECTIONS[scope][0][1])

    def action_section(self, key):
        """切换到侧栏中的一个页面: 已经打开的退回到它, 否则从所在工作区的首页打开; 往下切换时从左揭开, 往上时从右揭开"""
        stack = self.screen_stack
        if any(getattr(screen, 'busy', False) for screen in stack):
            self.notify(tr('正在执行操作, 请等它完成'), severity='warning')
            return
        client = nav.scope_of(key) == 'client'
        if client and key not in ('profiles', 'subscription') and self.clients.file is None:
            self.notify(tr('还没有客户端配置, 先新建一份'), severity='warning')
            key = 'profiles'
        depth = next((index for index, screen in enumerate(stack) if getattr(screen, 'SECTION', None) == key), None)
        if depth == len(stack) - 1:
            return
        order = [name for sections in nav.SECTIONS.values() for _, name, _ in sections]
        self._lift(order.index(key) > order.index(nav.section_of(self)))
        frame = self.frame
        # 客户端的页面都在配置列表之上打开
        base = next((index + 1 for index, screen in enumerate(stack) if getattr(screen, 'SECTION', None) == 'profiles'), 1) if client else 1
        self.hold_frame = True
        try:
            while len(self.screen_stack) > (base if depth is None else depth + 1):
                self.pop_screen()
            if client and base == 1 and key != 'profiles':
                self.open_section('profiles')
        finally:
            self.hold_frame = False
        if depth is not None:
            self._cover(self.screen_stack[-1])
        else:
            self.open_section(key)
            # 打开页面时记录的是工作区的首页, 换回离开的那个页面的画面
            self.frame = frame
        self.enter_scope()

    def open_section(self, key):
        """打开侧栏中一个页面"""
        from .screens import clients, firewall, subscription
        pages = {'firewall': lambda: firewall.FirewallScreen(self.ctx), 'subscription': lambda: subscription.SubscriptionScreen(self.clients),
                 'profiles': lambda: clients.ProfilesScreen(self.clients), 'nodes': lambda: clients.NodesScreen(self.clients),
                 'routes': lambda: clients.RoutesScreen(self.clients), 'groups': lambda: clients.GroupsPage(self.clients),
                 'settings': lambda: clients.SettingsHub(self.clients), 'preview': lambda: clients.PreviewScreen(self.clients)}
        if key not in pages:
            self.open_screen(key) if key in self.SCREEN_KEYS else self.open_module(key)
            return
        try:
            self.push_screen(pages[key]())
        except ConfigError as error:
            self.notify(str(error), severity='error')

    SCREEN_KEYS = ('deploy', 'modules', 'apply', 'service', 'logs', 'connections')

    def open_screen(self, key):
        """打开某个功能页面(命令面板、侧栏、首页使用)"""
        if key == 'deploy':
            from .screens.deploy import ProtocolPickerScreen
            self.push_screen(ProtocolPickerScreen(self.ctx))
        elif key == 'modules':
            from .screens.config import ConfigHubScreen
            self.push_screen(ConfigHubScreen(self.ctx))
        elif key == 'apply':
            from .screens.config import ApplyScreen, open_apply
            if not isinstance(self.screen, ApplyScreen):
                open_apply(self)
        elif key == 'service':
            from .screens.service import ServiceScreen
            self.push_screen(ServiceScreen(self.ctx))
        elif key == 'logs':
            self.open_logs()
        elif key == 'connections':
            from .screens.connections import ConnectionsScreen
            self.push_screen(ConnectionsScreen(self.ctx))

    def open_logs(self, warnings=False, query=''):
        """打开实时日志; warnings 只看警告和错误, query 筛选关键字"""
        from .screens.service import LogScreen
        self.push_screen(LogScreen(self.ctx, warnings=warnings, query=query))

    def open_module(self, key):
        from .screens.config import module_screen
        screen = module_screen(self, self.active, key)
        if screen is not None:
            self.push_screen(screen)

    def open_wizard(self, values):
        """打开分流向导并填好选项"""
        from .screens.wizard import RouteWizardScreen
        self.push_screen(RouteWizardScreen(self.active, values))

    def deploy_protocol(self, key, values=None):
        from ..core import protocols
        from .screens.deploy import DeployFormScreen
        self.push_screen(DeployFormScreen(self.ctx, protocols.get(key), values=values))

    def new_subscription(self):
        from .screens.subscription import open_new_subscription
        open_new_subscription(self)

    def open_node(self, name):
        from .screens.node import NodeDetailScreen
        self.push_screen(NodeDetailScreen(self.ctx, name))

    def get_system_commands(self, screen):
        yield SystemCommand(tr('我想…'), tr('用日常语言说出想做的事, 直接打开对应的页面'), self.action_goals)
        yield SystemCommand(tr('界面设置'), tr('主题、色彩、动效、启动动画(会保存)'), self.action_ui_settings)
        yield SystemCommand(tr('切换主题'), tr('选择界面配色(会保存)'), self.action_change_theme)
        yield SystemCommand(f"Language / {tr('切换语言')}", "English · Русский · فارسی · 繁體中文 · 简体中文",
                            self.action_language)
        yield SystemCommand(tr('讲解这个页面'), tr('每个区域是什么、怎么用, 以及可用的按键'), self.action_help)
        yield SystemCommand(tr('退出'), tr('退出 MScript'), self.action_quit)

    # ============================= 帮助与设置 =============================

    def action_goals(self):
        from .goals import GoalsDialog
        if not isinstance(self.screen, MScreen):
            return

        def chosen(goal):
            if goal is not None:
                goal.run(self)
        self.push_screen(GoalsDialog(), chosen)

    def help_rows(self):
        """当前页面的按键: [(按键, 说明)]"""
        rows, seen = [], set()
        sections = {f"jump('{key}')" for key, _, _ in nav.SERVER_SECTIONS} | {'scope'}
        for key, active in self.screen.active_bindings.items():
            binding = active.binding
            if not binding.description or binding.action in sections or binding.action in (
                    'help', 'change_theme', 'command_palette', 'language', 'ui_settings', 'goals', 'redraw', 'quit', 'help_quit',
                    'app.focus_next', 'app.focus_previous', 'screen.copy_text'):
                continue
            # 组件自带的按键(如表格的翻页)只列出在底栏显示的
            if active.node is not self.screen and active.node is not self and not binding.show:
                continue
            label = self.get_key_display(binding)
            if (label, binding.description) in seen:
                continue
            seen.add((label, binding.description))
            rows.append((label, binding.description))
        return rows

    def action_help(self):
        from .dialogs import HelpDialog
        screen = self.screen
        if isinstance(screen, HelpDialog):
            return
        notes = screen.guide_notes() if isinstance(screen, MScreen) else []
        if notes:
            from .guide import GuideScreen
            self.push_screen(GuideScreen(notes, self.help_rows()))
            return
        title = getattr(screen, 'HELP_TITLE', '') or screen.sub_title or self.SUB_TITLE
        self.push_screen(HelpDialog(title, self.help_rows()))

    def action_ui_settings(self):
        from .dialogs import UISettingsDialog
        if not isinstance(self.screen, UISettingsDialog):
            self.push_screen(UISettingsDialog())

    def set_motion(self, level):
        from ..i18n import save_preference
        if level in motion.LEVELS:
            self.animation_level = level
            save_preference(self.ctx.paths.ui_file, 'motion', level)

    def set_color(self, choice):
        """色彩设置: 'auto' 自动识别(在启动时询问终端), 或 'truecolor' / '256'"""
        from ..i18n import save_preference
        save_preference(self.ctx.paths.ui_file, 'color', choice)
        if choice == 'auto':
            self.notify(tr('下次启动时会重新识别终端的色彩'))
        else:
            self.use_color_depth(choice)

    def leave(self, return_code=0):
        """退出程序; 草稿中有未应用的修改时先确认"""
        from .dialogs import ConfirmDialog
        count, unsaved = self.ctx.draft_count(), self.clients.unsaved()
        if not count and not unsaved:
            self.exit(return_code=return_code)
            return

        def answered(ok):
            if ok:
                self.exit(return_code=return_code)
        rows = []
        if count:
            rows.append(tr('草稿中有未应用的修改(+{added} -{removed} 行), 退出后这些修改会丢失。\n要保留修改, 请取消后在「配置模块」中按 a 应用。').format(
                added=count[0], removed=count[1]))
        if unsaved:
            rows.append(tr('这些客户端配置改了还没有保存: {names}。\n要保留修改, 请取消后到「客户端」里按 s 保存。').format(names=", ".join(unsaved)))
        self.push_screen(ConfirmDialog(tr('草稿还没有应用'), "\n\n".join(rows), tr('放弃修改并退出'), danger=True), answered)

    async def action_quit(self):
        self.leave()

    # ============================= 语言 =============================

    def change_language(self, code):
        """保存语言并重新启动程序"""
        from .. import i18n
        if code and code != i18n.language():
            i18n.save_language(self.ctx.paths.ui_file, code)
            self.leave(i18n.RESTART_CODE)

    def action_language(self):
        from .language import LanguageDialog
        self.push_screen(LanguageDialog(), self.change_language)
