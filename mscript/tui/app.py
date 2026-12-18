"""MScript 终端界面"""

from __future__ import annotations

from textual.app import App

from .context import AppContext
from .screens.dashboard import DashboardScreen


class MScriptApp(App):
    TITLE = "MScript"
    SUB_TITLE = "Mihomo 服务端部署与管理"
    CSS_PATH = "mscript.tcss"
    ENABLE_COMMAND_PALETTE = False

    def __init__(self, ctx=None):
        super().__init__()
        self.ctx = ctx or AppContext()

    def get_default_screen(self):
        return DashboardScreen(self.ctx)
