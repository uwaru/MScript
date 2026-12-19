"""MScript 的异常类型

core / system 层不 print、不 sys.exit, 出错时抛这里的异常;
str(异常) 是给用户看的中文说明。
"""

from __future__ import annotations

from mscript.i18n import tr


class MScriptError(Exception):
    """所有可预期错误的基类"""


class ValidationError(MScriptError):
    """选项取值不合法

    Attributes:
        errors: 所有错误说明(一个选项可能同时有多处问题)
    """

    def __init__(self, errors):
        if isinstance(errors, str):
            errors = [errors]
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


class ConfigError(MScriptError):
    """config.yaml 或状态文件无法解析、格式不正确"""


class PortConflictError(ConfigError):
    """端口与已部署的 listener 冲突

    Attributes:
        port: 冲突的端口
        conflict: 占用该端口的 listener
    """

    def __init__(self, port, conflict):
        self.port = port
        self.conflict = conflict
        super().__init__(tr('端口 {port} 已被已部署的 listener {v0} 使用').format(port=port, v0=conflict.get('name')))


class CommandError(MScriptError):
    """外部命令执行失败

    Attributes:
        cmd: 执行的命令(参数列表)
        returncode: 退出码, 命令无法启动或超时时为 None
        output: 命令输出(stdout + stderr), 用于展示给用户排查问题
    """

    def __init__(self, message, cmd=None, returncode=None, output=""):
        self.cmd = list(cmd) if cmd else []
        self.returncode = returncode
        self.output = output or ""
        super().__init__(message)


class KeygenError(MScriptError):
    """密钥生成失败或无法解析生成结果"""


class DownloadError(MScriptError):
    """下载失败(网络错误、超时、HTTP 错误)"""


class UnsupportedArchError(MScriptError):
    """不支持的 CPU 架构"""
