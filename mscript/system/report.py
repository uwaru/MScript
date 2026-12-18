"""进度与提示的报告接口

系统操作(下载、申请证书、启动服务...)通过 Reporter 报告进度, 自己不 print。
命令行调试用 PrintReporter, TUI 会实现自己的 Reporter 把消息显示在日志面板里。
"""

from __future__ import annotations


class Reporter:
    """默认实现: 丢弃所有消息"""

    def step(self, message):
        """一个阶段开始, 如 "申请证书" """

    def info(self, message):
        pass

    def success(self, message):
        pass

    def warn(self, message):
        pass

    def error(self, message):
        pass

    def progress(self, done, total=None):
        """下载进度(字节); total 未知时为 None"""


class PrintReporter(Reporter):
    """输出到终端"""

    def step(self, message):
        print(f"\n▶ {message}")

    def info(self, message):
        print(f"  {message}")

    def success(self, message):
        print(f"✅ {message}")

    def warn(self, message):
        print(f"⚠️ {message}")

    def error(self, message):
        print(f"❌ {message}")

    def progress(self, done, total=None):
        if total:
            print(f"\r  {done * 100 // total:3d}%  {done // 1024} / {total // 1024} KiB", end='', flush=True)
            if done >= total:
                print()


class RecordingReporter(Reporter):
    """记录所有消息(测试用, 也可以作为界面日志的缓冲区)"""

    def __init__(self):
        self.messages = []

    def step(self, message):
        self.messages.append(('step', message))

    def info(self, message):
        self.messages.append(('info', message))

    def success(self, message):
        self.messages.append(('success', message))

    def warn(self, message):
        self.messages.append(('warn', message))

    def error(self, message):
        self.messages.append(('error', message))

    def texts(self, level=None):
        return [text for lvl, text in self.messages if level is None or lvl == level]


NULL_REPORTER = Reporter()
