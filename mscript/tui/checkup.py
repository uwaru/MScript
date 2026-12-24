"""体检: 逐项显示检查结果, 选中一项查看影响、原因和处理办法"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import Static

from . import motion
from .base import MDialog
from .cells import BOLD
from .health import ORDER, evaluate, report
from .panels import SYMBOLS, ActionPanel, level_color
from .visual import SPINNER, ink

REVEAL = 0.09           # 每一项出结果的间隔(秒)
DETAIL_ROWS = 7


def actions_of(check):
    """在体检里可以执行的处理办法(不含「打开体检」本身)"""
    return [item for item in (check.actions if check else ()) if item[2] != 'checkup']


class CheckupList(ActionPanel, can_focus=True):
    """检查项列表和选中项的说明"""

    BINDINGS = [
        Binding('up', 'move(-1)', show=False),
        Binding('down', 'move(1)', show=False),
    ]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.checks, self.index, self.done, self.frame = [], 0, 0, 0

    def show(self, checks, animate=True):
        self.checks = checks
        urgent = [index for index, check in enumerate(checks) if check.state in ('bad', 'warn')]
        self.index = min(urgent, key=lambda index: ORDER[checks[index].state], default=0)
        self.done = 0 if animate and motion.allowed(self.app) else len(checks)
        self.repaint()
        if self.done < len(checks):
            self.set_timer(REVEAL, self._advance)

    def _advance(self):
        self.frame += 1
        self.done += 1
        self.repaint()
        if self.done < len(self.checks):
            self.set_timer(REVEAL, self._advance)
        elif isinstance(self.screen, CheckupDialog):
            self.screen.finished()

    @property
    def selected(self):
        return self.checks[self.index] if self.checks else None

    def action_move(self, delta):
        if self.checks:
            self.index = max(0, min(len(self.checks) - 1, self.index + delta))
            self.repaint()

    def on_click(self, event):
        if 0 <= event.y < len(self.checks):
            self.index = event.y
            self.repaint()
        else:
            super().on_click(event)

    def draw(self, canvas, colors):
        width = canvas.width
        self.zones = []
        labels = max([cell_len(check.label) for check in self.checks] + [4]) + 2
        for row, check in enumerate(self.checks):
            on = row == self.index and self.done >= len(self.checks)
            ground = colors.raised if on else colors.card
            if on:
                canvas.fill(0, row, width, 1, ground)
                canvas.put(0, row, "▌", colors.signal, ground)
            if row > self.done:
                canvas.text(2, row, "·", colors.faint, ground)
                canvas.text(5, row, check.label, colors.faint, ground)
                continue
            if row == self.done:
                canvas.text(2, row, SPINNER[self.frame % len(SPINNER)], colors.focus, ground, BOLD)
                canvas.text(5, row, check.label, colors.heading, ground)
                continue
            canvas.text(2, row, SYMBOLS[check.state], level_color(colors, check.state), ground, BOLD)
            canvas.text(5, row, check.label, colors.heading, ground, BOLD if check.state in ('bad', 'warn') else 0)
            x = canvas.text(5 + labels, row, check.value, level_color(colors, check.state) if check.state in ('bad', 'warn')
                            else colors.text, ground)
            canvas.text(max(x + 2, 5 + labels + 18), row, check.title, colors.muted, ground, width=width - max(x + 2, 5 + labels + 18) - 1)
        if self.done >= len(self.checks) and self.selected:
            self._draw_detail(canvas, colors, len(self.checks) + 1)

    def _draw_detail(self, canvas, colors, row):
        check, width = self.selected, canvas.width
        for x in range(width):
            canvas.put(x, row - 1, "─", colors.rule)
        canvas.text(2, row, check.title or check.label, colors.heading, flags=BOLD, width=width - 4)
        row += 1
        for label, text in ((tr('影响'), check.impact), (tr('说明'), check.detail)):
            if text and row < canvas.height - 1:
                canvas.text(2, row, label, colors.faint)
                row = canvas.paragraph(2 + cell_len(label) + 2, row, width - cell_len(label) - 6, text, colors.text,
                                       limit=max(canvas.height - row - 2, 1))
        x, row = 2, canvas.height - 1
        for key, label, action in actions_of(check):
            x = self.key(canvas, colors, x, row, key, label, f"choose('{action}')") + 3


class CheckupDialog(MDialog):
    """返回要在首页执行的动作名称, 关闭时返回 None"""

    DEFAULT_CSS = """
    CheckupDialog { align: center middle; }
    CheckupDialog CheckupList { height: 20; }
    CheckupDialog #checkup-keys { margin-top: 1; }
    """
    BINDINGS = [
        Binding('escape', 'close', tr('返回')),
        Binding('f', 'close', show=False),
        Binding('r', 'again', tr('重新检查')),
        Binding('c', 'copy', tr('复制诊断信息')),
    ]

    def compose(self):
        with Vertical(classes='dialog'):
            yield Static(id='checkup-title', classes='dialog-title')
            yield CheckupList(id='checkup-list')
            yield Static(ink(("↑↓ ", "bold $heading"), (tr('看每一项   '), "$muted"), ("c ", "bold $heading"),
                             (tr('复制诊断信息(不含密码)   '), "$muted"), ("r ", "bold $heading"), (tr('重新检查   '), "$muted"),
                             ("Esc ", "bold $heading"), (tr('返回'), "$muted")), id='checkup-keys')

    def on_mount(self):
        self.begin()

    def begin(self):
        app = self.app
        self.checks = evaluate(app.setup, app.hub, app.draft)
        listing = self.query_one(CheckupList)
        listing.styles.height = len(self.checks) + 1 + DETAIL_ROWS
        self.query_one('#checkup-title', Static).update(ink(("▌", "$signal"), (tr(' 正在体检…'), "bold $heading")))
        self.call_after_refresh(self._show)
        listing.focus()

    def _show(self):
        listing = self.query_one(CheckupList)
        listing.show(self.checks)
        if listing.done >= len(self.checks):
            self.finished()

    def finished(self):
        urgent = [check for check in self.checks if check.state in ('bad', 'warn')]
        text = tr(' 体检完成: {n} 件事要处理').format(n=len(urgent)) if urgent else tr(' 体检完成: 一切正常')
        self.query_one('#checkup-title', Static).update(ink(("▌", "$bad" if urgent else "$ok"), (text, "bold $heading")))

    def on_key(self, event):
        """选中项的处理办法可以直接按对应的键"""
        check = self.query_one(CheckupList).selected
        for key, _, action in actions_of(check):
            if event.character == key or (key == "↵" and event.key == 'enter'):
                event.stop()
                self.dismiss(action)
                return

    def action_choose(self, action):
        self.dismiss(action)

    def action_again(self):
        self.app.refresh_setup()
        self.begin()

    def action_copy(self):
        self.app.copy_to_clipboard(report(self.checks, self.app.setup, self.app.hub))
        self.notify(tr('已复制诊断信息, 里面没有密码和密钥'))

    def action_close(self):
        self.dismiss(None)
