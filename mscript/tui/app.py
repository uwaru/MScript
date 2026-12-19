"""MScript 终端界面"""

from __future__ import annotations

from mscript.i18n import tr

from textual.app import App, SystemCommand
from textual.binding import Binding

from . import motion
from .commands import MScriptCommands
from .context import AppContext
from .screens.dashboard import DashboardScreen
from .theme import DEFAULT_THEME, THEMES, complete_variables
from .visual import load_preference, load_theme, save_theme


class MScriptApp(App):
    TITLE = "MScript"
    SUB_TITLE = tr('Mihomo 服务端部署与管理')
    CSS_PATH = "mscript.tcss"
    COMMANDS = App.COMMANDS | {MScriptCommands}
    BINDINGS = [
        Binding('ctrl+p', 'command_palette', tr('命令面板'), show=False, priority=True,
                tooltip=tr('搜索任意功能、协议、节点和配置模块')),
        Binding('question_mark', 'help', tr('帮助')),
        Binding('f1', 'help', tr('帮助'), show=False),
        Binding('ctrl+t', 'change_theme', tr('主题'), show=False),
        Binding('f2', 'language', 'Language', show=False),
        Binding('f3', 'ui_settings', tr('界面设置'), show=False),
    ]

    def __init__(self, ctx=None):
        super().__init__()
        self.ctx = ctx or AppContext()
        # 服务状态: None 未知 / 'off' 未部署 / 'running' 运行中 / 'stopped' 未运行(首页定时刷新)
        self.service_state = None
        for theme in THEMES:
            self.register_theme(theme)
        saved = load_theme(self.ctx.paths.ui_file)
        self.theme = saved if saved in self.available_themes else DEFAULT_THEME
        if motion.env_level() is None:
            level = load_preference(self.ctx.paths.ui_file, 'motion', str)
            if level in motion.LEVELS:
                self.animation_level = level

    def get_css_variables(self):
        variables = complete_variables(super().get_css_variables())
        self.theme_variables = variables
        return variables

    def get_default_screen(self):
        return DashboardScreen(self.ctx)

    def on_mount(self):
        self.theme_changed_signal.subscribe(self, self._theme_changed)
        if motion.allowed(self, 'full') and load_preference(self.ctx.paths.ui_file, 'splash', bool) is not False:
            from .screens.splash import SplashScreen
            self.push_screen(SplashScreen(self.ctx))

    def _theme_changed(self, theme):
        save_theme(self.ctx.paths.ui_file, theme.name)
        self.call_after_refresh(self.restyle_screens)

    def restyle_screens(self):
        """切换主题后重绘只能使用 Rich 样式的内容"""
        for screen in self.screen_stack:
            restyle = getattr(screen, 'restyle', None)
            if callable(restyle):
                restyle()

    def set_service_state(self, method, running):
        self.service_state = 'off' if not method else ('running' if running else 'stopped')

    def get_system_commands(self, screen):
        yield SystemCommand(tr('界面设置'), tr('主题、动效、启动动画(会保存)'), self.action_ui_settings)
        yield SystemCommand(tr('切换主题'), tr('选择界面配色(会保存)'), self.action_change_theme)
        yield SystemCommand(f"Language / {tr('切换语言')}", "English · Русский · فارسی · 繁體中文 · 简体中文",
                            self.action_language)
        yield SystemCommand(tr('快捷键帮助'), tr('当前页面和全局可用的按键'), self.action_help)
        yield SystemCommand(tr('退出'), tr('退出 MScript'), self.action_quit)

    # ============================= 帮助与设置 =============================

    def action_help(self):
        from .dialogs import HelpDialog
        if isinstance(self.screen, HelpDialog):
            return
        rows, seen = [], set()
        for key, active in self.screen.active_bindings.items():
            binding = active.binding
            if not binding.description or binding.action in ('help', 'change_theme', 'command_palette', 'language',
                                                             'ui_settings'):
                continue
            # 组件自带的按键(如表格的翻页)只列出在底栏显示的
            if active.node is not self.screen and active.node is not self and not binding.show:
                continue
            label = self.get_key_display(binding)
            if (label, binding.description) in seen:
                continue
            seen.add((label, binding.description))
            rows.append((label, binding.description))
        title = getattr(self.screen, 'HELP_TITLE', '') or self.screen.sub_title or self.SUB_TITLE
        self.push_screen(HelpDialog(title, rows))

    def action_ui_settings(self):
        from .dialogs import UISettingsDialog
        if not isinstance(self.screen, UISettingsDialog):
            self.push_screen(UISettingsDialog())

    def set_motion(self, level):
        from ..i18n import save_preference
        if level in motion.LEVELS:
            self.animation_level = level
            save_preference(self.ctx.paths.ui_file, 'motion', level)

    async def action_quit(self):
        """退出; 草稿中有未应用的修改时先确认"""
        from .components import draft_count
        from .dialogs import ConfirmDialog
        count = draft_count(self)
        if not count:
            self.exit()
            return

        def answered(ok):
            if ok:
                self.exit()
        added, removed = count
        self.push_screen(ConfirmDialog(
            tr('草稿还没有应用'),
            tr('草稿中有未应用的修改(+{added} -{removed} 行), 退出后这些修改会丢失。\n要保留修改, 请取消后在「配置模块」中按 a 应用。').format(
                added=added, removed=removed),
            tr('放弃修改并退出'), danger=True), answered)

    # ============================= 语言 =============================

    def action_language(self):
        """切换界面语言: 保存后重新启动程序"""
        from .. import i18n
        from .language import LanguageDialog

        def chosen(code):
            if not code or code == i18n.language():
                return
            i18n.save_language(self.ctx.paths.ui_file, code)
            self.exit(return_code=i18n.RESTART_CODE)
        self.push_screen(LanguageDialog(), chosen)

    # ============================= 导航 =============================

    def go_home(self):
        from .screens.common import back_to_dashboard
        back_to_dashboard(self)

    def open_screen(self, key):
        """打开某个功能页面(命令面板、首页按钮使用)"""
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
            from .screens.service import LogScreen
            self.push_screen(LogScreen(self.ctx))
        elif key == 'connections':
            from .screens.connections import ConnectionsScreen
            self.push_screen(ConnectionsScreen(self.ctx))

    def open_module(self, key):
        from .screens.config import module_screen
        screen = module_screen(self, key)
        if screen is not None:
            self.push_screen(screen)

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
