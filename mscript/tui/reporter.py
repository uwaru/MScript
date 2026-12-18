"""把系统操作的进度写进界面上的 RichLog"""

from __future__ import annotations

import threading

from rich.text import Text

from ..system.report import Reporter


class LogReporter(Reporter):
    """可以在任意线程调用: 不在界面线程时通过 call_from_thread 转交"""

    def __init__(self, app, log):
        self.app = app
        self.log = log
        self.thread_id = threading.get_ident()
        self.last_percent = -1

    def _write(self, text, style=''):
        renderable = Text(text, style=style)
        if threading.get_ident() == self.thread_id:
            self.log.write(renderable)
        else:
            self.app.call_from_thread(self.log.write, renderable)

    def step(self, message):
        self._write(f"▶ {message}", 'bold')

    def info(self, message):
        self._write(f"  {message}")

    def success(self, message):
        self._write(f"✔ {message}", 'green')

    def warn(self, message):
        self._write(f"⚠ {message}", 'yellow')

    def error(self, message):
        self._write(f"✘ {message}", 'bold red')

    def output(self, text):
        """命令输出原文(暗色)"""
        for line in text.splitlines():
            self._write(f"    {line}", 'dim')

    def progress(self, done, total=None):
        """下载进度, 每 25% 写一行"""
        if not total:
            return
        percent = done * 100 // total
        if percent >= self.last_percent + 25 or (done >= total and self.last_percent < 100):
            self.last_percent = percent
            self._write(f"  已下载 {percent}%  ({done // 1024} / {total // 1024} KiB)", 'dim')
