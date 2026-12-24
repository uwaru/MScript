"""启动动画: Logo 光泽扫过, 同时显示真实的启动自检(读取配置、检测部署方式、统计节点); 任意键跳过"""

from __future__ import annotations

from mscript.i18n import tr

from textual import events, work
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Static

from ... import __version__
from ...core.errors import ConfigError
from ..visual import ink, lines, logo

SWEEP = 0.035       # 光泽每列移动的间隔(秒)
HOLD = 0.45         # 自检完成后停留的时间


class SplashScreen(Screen):
    DEFAULT_CSS = """
    SplashScreen {
        align: center middle;
        background: $background;
    }
    SplashScreen > #splash-box {
        width: 52;
        height: auto;
        border-left: outer $signal;
        padding: 0 2;
    }
    SplashScreen #splash-logo { height: 2; margin-bottom: 1; }
    SplashScreen #splash-sub { height: 1; margin-bottom: 1; }
    SplashScreen #splash-checks { height: auto; min-height: 4; }
    """

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.column = -2
        self.checks = []
        self.finished = False
        self.swept = False
        self.closing = False

    def compose(self):
        with Vertical(id='splash-box'):
            yield Static(logo(highlight=-5), id='splash-logo')
            yield Static(ink((tr('Mihomo 服务端部署与管理'), "bold $heading"), "  ", (f"v{__version__}", "$muted")),
                         id='splash-sub')
            yield Static(id='splash-checks')

    def on_mount(self):
        self.timer = self.set_interval(SWEEP, self.sweep)
        self.run_checks()

    def sweep(self):
        self.column += 1
        if self.column > 28:
            self.timer.stop()
            self.query_one('#splash-logo', Static).update(logo())
            self.swept = True
            self.maybe_close()
            return
        self.query_one('#splash-logo', Static).update(logo(highlight=self.column))

    @work(thread=True, exclusive=True, group='splash')
    def run_checks(self):
        ctx = self.ctx
        try:
            count = len(ctx.listeners())
            self.add(('ok', tr('读取配置'), tr('{n} 个节点').format(n=count)))
        except ConfigError:
            self.add(('bad', tr('读取配置'), tr('config.yaml 无法解析')))
        method = ctx.deployment()
        self.add(('ok' if method else 'warn', tr('检测部署方式'), method or tr('未部署')))
        self.add(('ok' if ctx.controller() else 'off', tr('外部控制器'),
                  tr('已开启') if ctx.controller() else tr('未开启')))
        self.app.call_from_thread(self.checks_done)

    def add(self, check):
        self.checks.append(check)
        self.app.call_from_thread(self.draw)

    def draw(self):
        rows = []
        for state, label, value in self.checks:
            symbol = {'ok': "✓", 'warn': "▲", 'bad': "✗"}.get(state, "○")
            color = {'ok': "$ok", 'warn': "$warn", 'bad': "$bad"}.get(state, "$faint")
            rows.append(ink((f" {symbol} ", f"bold {color}"), (label, "$heading"), (f"  {value}", "$muted")))
        # 按键跳过动画后画面已经移除, 后台检查可能还没有结束
        for panel in self.query('#splash-checks').results(Static):
            panel.update(lines(*rows))

    def checks_done(self):
        self.finished = True
        self.maybe_close()

    def maybe_close(self):
        if self.finished and self.swept and not self.closing:
            self.closing = True
            self.set_timer(HOLD, self.close)

    def close(self):
        """上面打开了别的页面时先不关闭, 等它关闭后再关"""
        if self.app.screen is self:
            self.app.pop_screen()

    def on_screen_resume(self):
        if self.closing:
            self.close()

    def on_key(self, event: events.Key):
        event.stop()
        self.close()

    def on_click(self):
        self.close()
