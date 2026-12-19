"""把系统操作的进度写进界面上的 RichLog, 并同步到步骤清单和下载进度条"""

from __future__ import annotations

from mscript.i18n import tr

import threading

from rich.text import Text

from ..system.report import Reporter
from .theme import tone


class LogReporter(Reporter):
    """可以在任意线程调用: 不在界面线程时通过 call_from_thread 转交

    Args:
        steps: 步骤清单(StepList), 每个 step() 新增一项
        bar: 下载进度条(ProgressBar)
    """

    def __init__(self, app, log, steps=None, bar=None):
        self.app = app
        self.log = log
        self.steps = steps
        self.bar = bar
        self.thread_id = threading.get_ident()
        self.last_percent = -1

    def _call(self, func, *args):
        if threading.get_ident() == self.thread_id:
            func(*args)
        else:
            self.app.call_from_thread(func, *args)

    def _write(self, text, style=''):
        self._call(self.log.write, Text(text, style=style))

    def _write_tagged(self, tag, tag_style, text, style=''):
        line = Text(tag, style=tag_style)
        line.append(" " + text, style=style)
        self._call(self.log.write, line)

    def step(self, message):
        self._write_tagged(" ▶ ", f"bold {tone('on-signal')} on {tone('signal')}", message, f"bold {tone('heading')}")
        if self.steps is not None:
            self._call(self.steps.start, message)

    def info(self, message):
        self._write(f"    {message}", tone('foreground'))

    def success(self, message):
        self._write_tagged(" ✓ ", f"bold {tone('ok')}", message, tone('ok'))

    def warn(self, message):
        self._write_tagged(" ▲ ", f"bold {tone('warn')}", message, tone('warn'))

    def error(self, message):
        self._write_tagged(" ✗ ", f"bold {tone('chip-text')} on {tone('bad')}", message, f"bold {tone('bad')}")

    def output(self, text):
        """命令输出原文(暗色)"""
        for line in text.splitlines():
            self._write(f"      {line}", tone('faint'))

    def progress(self, done, total=None):
        """下载进度: 更新进度条, 每 25% 在日志中写一行"""
        if not total:
            return
        if self.bar is not None:
            self._call(self._update_bar, done, total)
        percent = done * 100 // total
        if percent >= self.last_percent + 25 or (done >= total and self.last_percent < 100):
            self.last_percent = percent
            self._write(tr('  已下载 {percent}%  ({v0} / {v1} KiB)').format(percent=percent, v0=done // 1024, v1=total // 1024), tone('faint'))

    def _update_bar(self, done, total):
        self.bar.display = True
        self.bar.update(total=total, progress=done)
