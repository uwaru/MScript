"""执行外部命令

所有外部命令都通过 Runner 执行: 参数用列表传递(不经过 shell, 没有注入问题),
默认带超时, 输出按 UTF-8 解码。测试时可以换成记录命令的假 Runner。
"""

from __future__ import annotations

from mscript.i18n import tr

import shutil
import subprocess
from dataclasses import dataclass

from ..core.errors import CommandError

DEFAULT_TIMEOUT = 60


@dataclass
class Result:
    args: list
    returncode: int
    stdout: str = ''
    stderr: str = ''

    @property
    def ok(self):
        return self.returncode == 0

    @property
    def output(self):
        """stdout 和 stderr 合在一起, 用于展示给用户"""
        return "\n".join(part for part in (self.stdout.strip(), self.stderr.strip()) if part)


def _format(args):
    return " ".join(str(arg) for arg in args)


class Runner:
    """执行外部命令的默认实现"""

    def run(self, args, *, timeout=DEFAULT_TIMEOUT, input=None, cwd=None, env=None, capture=True,
            merge_stderr=False, check=False):
        """执行命令并等待结束

        Args:
            capture: False 时输出直接显示在终端(不捕获)
            merge_stderr: stderr 合并到 stdout(保持两者的先后顺序)
            check: 退出码非 0 时抛 CommandError
        Raises:
            CommandError: 命令不存在、无法执行、超时, 或 check=True 且退出码非 0
        """
        args = [str(arg) for arg in args]
        if capture:
            stdout, stderr = subprocess.PIPE, (subprocess.STDOUT if merge_stderr else subprocess.PIPE)
        else:
            stdout = stderr = None
        try:
            proc = subprocess.run(args, input=input, cwd=cwd, env=env, timeout=timeout, stdout=stdout,
                                  stderr=stderr, text=True, encoding='utf-8', errors='replace')
        except FileNotFoundError as e:
            raise CommandError(tr('找不到命令: {v0}').format(v0=args[0]), args) from e
        except subprocess.TimeoutExpired as e:
            output = e.output if isinstance(e.output, str) else ''
            raise CommandError(tr('命令执行超时({timeout} 秒): {v0}').format(timeout=timeout, v0=_format(args)), args, output=output) from e
        except OSError as e:
            raise CommandError(tr('无法执行 {v0}: {e}').format(v0=args[0], e=e), args) from e

        result = Result(args, proc.returncode, proc.stdout or '', proc.stderr or '')
        if check and not result.ok:
            raise CommandError(tr('命令执行失败(退出码 {returncode}): {v0}').format(returncode=result.returncode, v0=_format(args)),
                               args, result.returncode, result.output)
        return result

    def which(self, name):
        """命令的完整路径, 不存在时返回 None"""
        return shutil.which(name)

    def open_stream(self, args, *, cwd=None):
        """启动长时间运行的命令(如 journalctl -f), 返回 LineStream 逐行读取输出

        Raises:
            CommandError: 命令无法启动
        """
        args = [str(arg) for arg in args]
        try:
            proc = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    encoding='utf-8', errors='replace', bufsize=1)
        except OSError as e:
            raise CommandError(tr('无法执行 {v0}: {e}').format(v0=args[0], e=e), args) from e
        return LineStream(proc)


class LineStream:
    """命令输出流: 迭代得到每一行(不含换行符); stop() 结束命令, 可以在其它线程调用"""

    def __init__(self, proc):
        self.proc = proc

    def __iter__(self):
        try:
            for line in self.proc.stdout:
                yield line.rstrip('\n')
        finally:
            self.stop()

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


DEFAULT_RUNNER = Runner()
