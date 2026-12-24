"""部署进度页面的组件: 步骤和耗时、二维码、失败说明"""

from __future__ import annotations

from mscript.i18n import tr

import math
import random
import time

from rich.cells import cell_len

from .cells import BOLD, clip, ease
from .panels import ActionPanel
from .reporter import LogReporter
from .visual import SPINNER

REVEAL = 1.1            # 二维码显现的时长(秒)


class Timeline(ActionPanel):
    """步骤清单: 已完成的带耗时, 进行中的有动画, 还没开始的显示为暗色; 完成后是接下来要做的事"""

    def __init__(self, title, steps, **kwargs):
        """
        Args:
            steps: 预计会执行的步骤; 实际执行时可以多出或跳过几步
        """
        super().__init__(**kwargs)
        self.title = title
        self.steps = [{'name': name, 'state': 'waiting', 'took': 0.0} for name in steps]
        self.current, self.began = None, 0.0
        self.state, self.done_at = 'running', 0.0
        self.message, self.share, self.sizes = '', None, ''
        self.next_steps, self.keys = [], []

    def on_mount(self):
        self.set_interval(1 / 12, self._tick)

    def _tick(self):
        if self.state == 'running' or time.monotonic() - self.done_at < REVEAL:
            self.repaint()

    # ============================= 部署过程调用 =============================

    def start(self, name):
        self._close('done')
        index = next((index for index, step in enumerate(self.steps) if step['name'] == name and step['state'] == 'waiting'), None)
        if index is None:
            # 预计之外的步骤插在当前步骤之后
            index = self.steps.index(self.current) + 1 if self.current in self.steps else 0
            self.steps.insert(index, {'name': name, 'state': 'waiting', 'took': 0.0})
        # 跳过的步骤不再显示
        skipped = [step for step in self.steps[:index] if step['state'] == 'waiting']
        self.steps = [step for step in self.steps if step not in skipped]
        self.current = next(step for step in self.steps if step['name'] == name and step['state'] == 'waiting')
        self.current['state'], self.began = 'running', time.monotonic()
        self.message, self.share = '', None
        self.repaint()

    def _close(self, state):
        if self.current is not None and self.current['state'] == 'running':
            state = 'warn' if state == 'done' and self.current.get('note') else state
            self.current.update(state=state, took=time.monotonic() - self.began)

    def warn(self, message):
        """当前步骤没有完全成功, 但不影响后面的步骤"""
        if self.current is not None:
            self.current['note'] = message
            self.repaint()

    def say(self, message):
        """当前步骤下方的一行说明"""
        self.message = message
        self.repaint()

    def download(self, done, total):
        self.share = done / total if total else None
        self.sizes = f"{done / 1024 ** 2:.1f} / {total / 1024 ** 2:.1f} MiB" if total else ''

    def finish(self, ok, title, next_steps=(), keys=()):
        """
        Args:
            next_steps: 接下来要做的事
            keys: [(按键, 名称, action, 是否为主要操作)]
        """
        self._close('done' if ok else 'failed')
        self.steps = [step for step in self.steps if step['state'] != 'waiting']
        self.state, self.done_at, self.title = 'done' if ok else 'failed', time.monotonic(), title
        self.next_steps, self.keys = list(next_steps), list(keys)
        self.repaint()

    @property
    def stage(self):
        return self.current['name'] if self.current else ''

    # ============================= 绘制 =============================

    def draw(self, canvas, colors):
        self.zones = []
        width, now = canvas.width, time.monotonic()
        x = 1
        if self.state != 'running':
            ok = self.state == 'done'
            pop = ease((now - self.done_at) / .4) if self.moving() else 1.0
            fill = colors.mix(colors.card, colors.ok if ok else colors.bad, .3 + .7 * pop)
            x = canvas.text(1, 0, " ✓ " if ok else " ✗ ", colors.on_bad if not ok else colors.card, fill, BOLD) + 1
        canvas.text(x, 0, self.title, colors.heading, flags=BOLD, width=width - x - 1)
        row = 2
        for step in self.steps:
            if row >= canvas.height:
                return
            row = self._draw_step(canvas, colors, row, step, now)
        if self.state == 'done':
            self._draw_next(canvas, colors, row, now)

    def _draw_step(self, canvas, colors, row, step, now):
        width, state = canvas.width, step['state']
        symbol, tint, ink, flags = {
            'done': ("✓", colors.ok, colors.text, 0), 'failed': ("✗", colors.bad, colors.heading, BOLD),
            'warn': ("▲", colors.warn, colors.text, 0), 'waiting': ("·", colors.faint, colors.faint, 0)}.get(
                state, (SPINNER[int(now * 10) % len(SPINNER)], colors.focus, colors.heading, BOLD))
        canvas.text(1, row, symbol, tint, flags=BOLD)
        canvas.text(4, row, step['name'], ink, flags=flags)
        took = step['took'] if state != 'running' else now - self.began
        if state != 'waiting' and took >= .05:
            canvas.right(width - 1, row, f"{took:.1f}s", colors.faint)
        if state != 'running':
            if state == 'warn':
                row = canvas.paragraph(4, row + 1, width - 5, step['note'], colors.warn, limit=3) - 1
            return row + 1 + (self.state == 'running')
        if self.share is not None:
            canvas.bar(4, row + 1, width - 26, self.share, colors.signal, colors.track)
            canvas.right(width - 1, row + 1, self.sizes, colors.muted)
            return row + 3
        canvas.text(4, row + 1, clip(self.message, width - 5), colors.faint)
        return row + 3

    def _draw_next(self, canvas, colors, row, now):
        """完成后: 接下来要做的事依次浮现, 下面是操作"""
        passed = now - self.done_at if self.moving() else 99.0
        width, row = canvas.width, row + 2
        canvas.text(1, row, tr('接下来'), colors.heading, flags=BOLD)
        row += 2
        for index, text in enumerate(self.next_steps):
            show = ease((passed - .3 - index * .15) / .5)
            if show <= 0 or row >= canvas.height - 3:
                break
            canvas.text(1, row, str(index + 1), colors.mix(colors.card, colors.focus, show), flags=BOLD)
            row = canvas.paragraph(4, row, width - 5, text, colors.mix(colors.card, colors.text, show)) + 1
        x, y = 1, canvas.height - 1
        for key, label, action, main in self.keys:
            if x + cell_len(label) + 6 > width:
                x, y = 1, y - 2
            x = self.key(canvas, colors, x, y, {'enter': "↵"}.get(key, key), label, action, main=main) + 3


class DeployReporter(LogReporter):
    """把部署过程写进日志, 同时更新步骤清单"""

    def __init__(self, app, log, timeline):
        super().__init__(app, log, steps=timeline)
        self.timeline = timeline

    def info(self, message):
        super().info(message)
        self._call(self.timeline.say, message)

    def warn(self, message):
        super().warn(message)
        self._call(self.timeline.warn, message)

    def progress(self, done, total=None):
        super().progress(done, total)
        if total:
            self._call(self.timeline.download, done, total)


class QRPanel(ActionPanel):
    """二维码: 部署时是暗色的噪点, 成功后从中心向外显现"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.matrix, self.shown_at, self.note = None, 0.0, ''
        self.frame = 0

    def on_mount(self):
        self.set_interval(1 / 12, self._tick)

    def _tick(self):
        self.frame += 1
        revealing = self.matrix is not None and time.monotonic() - self.shown_at < REVEAL + .2
        if revealing or (self.matrix is None and not self.note and self.frame % 2 == 0 and self.moving('full')):
            self.repaint()

    def show(self, uri, animate=True):
        import segno
        code = segno.make(uri, error='l', micro=False)
        rows = [[bool(value) for value in row] for row in code.matrix_iter(scale=1, border=2)]
        self.matrix = rows + ([[False] * len(rows[0])] if len(rows) % 2 else [])
        self.shown_at = time.monotonic() if animate else -10.0
        self.repaint()

    def explain(self, note):
        """不显示二维码, 只显示一段说明"""
        self.note = note
        self.repaint()

    @property
    def fits(self):
        return self.matrix is None or (len(self.matrix[0]) <= self.size.width and len(self.matrix) // 2 <= self.size.height)

    def draw(self, canvas, colors):
        self.zones = []
        if self.note or not self.fits:
            text = self.note or tr('窗口太小, 放不下二维码。按 v 全屏显示。')
            canvas.paragraph(2, max(canvas.height // 2 - 1, 0), canvas.width - 4, text, colors.muted)
            return
        size = len(self.matrix[0]) if self.matrix else min(65, canvas.width)
        rows = len(self.matrix) if self.matrix else min(66, canvas.height * 2)
        x, y = (canvas.width - size) // 2, (canvas.height - rows // 2) // 2
        reveal = 0.0 if not self.matrix else (time.monotonic() - self.shown_at) / REVEAL if self.moving() else 1.0
        dim, faint = colors.mix(colors.card, colors.rule, .35), colors.mix(colors.card, colors.rule, .8)
        for row in range(0, rows - 1, 2):
            for column in range(size):
                distance = math.hypot(column - size / 2, row - size / 2) / (size * .72)
                if reveal >= 1 or distance < reveal * 1.2 - .08:
                    top, low = ("#000000" if self.matrix[line][column] else "#ffffff" for line in (row, row + 1))
                else:
                    noise = random.Random(row * 1009 + column * 7 + self.frame // 2).random()
                    top, low = faint if noise < .3 else dim, faint if noise > .72 else dim
                canvas.put(x + column, y + row // 2, "▀" if top != low else " ", top, low)


class FailurePanel(ActionPanel, can_focus=True):
    """失败说明: 发生了什么、为什么、可以怎么做"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.diagnosis = None

    def show(self, diagnosis):
        self.diagnosis = diagnosis
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        if self.diagnosis is None:
            return
        item, width = self.diagnosis, canvas.width
        row = canvas.paragraph(1, 0, width - 2, item.title, colors.heading)
        for x in range(width):
            canvas.flags[0][x] |= BOLD
        row = canvas.paragraph(1, row + 1, width - 2, item.text, colors.text) + 1
        canvas.text(1, row, tr('可以这样做'), colors.muted)
        row += 2
        for index, (key, label, note, action) in enumerate(item.actions):
            ground = colors.raised if index == 0 else colors.card
            if index == 0:
                canvas.fill(0, row, width, 1, ground)
                canvas.put(0, row, "▌", colors.signal, ground)
            x = self.key(canvas, colors, 1, row, {'enter': "↵"}.get(key, key), label, action, ground)
            canvas.text(x + 2, row, note, colors.muted, ground, width=max(width - x - 3, 0))
            row += 2
        if item.raw and row + 2 < canvas.height:
            canvas.text(1, row + 1, tr('原始报错'), colors.muted)
            canvas.paragraph(1, row + 2, width - 2, item.raw, colors.bad, limit=canvas.height - row - 2)
