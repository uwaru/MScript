"""mihomo 服务管理(自动区分 systemd / Docker 部署)"""

from __future__ import annotations

from mscript.i18n import tr

from ..core.errors import CommandError
from .report import NULL_REPORTER
from .runner import DEFAULT_RUNNER


def detect_deployment(paths):
    """当前部署方式: 'docker' / 'systemd', 未部署时返回 None"""
    if paths.compose_file.exists():
        return 'docker'
    if paths.service_file.exists():
        return 'systemd'
    return None


def stop_running(runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """临时停止正在运行的 mihomo(systemd 服务和 Docker 容器), 如申请证书前释放 80 端口"""
    try:
        status = runner.run(["systemctl", "is-active", "mihomo"], timeout=10)
        if status.stdout.strip() == "active":
            reporter.info(tr('临时停止 mihomo 服务...'))
            runner.run(["systemctl", "stop", "mihomo"], timeout=60)
    except CommandError:
        pass

    try:
        running = runner.run(["docker", "ps", "-q", "--filter", "name=^mihomo$"], timeout=10)
        if running.stdout.strip():
            reporter.info(tr('临时停止 mihomo 容器...'))
            runner.run(["docker", "stop", "mihomo"], timeout=60)
    except CommandError:
        pass


def status_command(method):
    if method == 'docker':
        return ["docker", "ps", "-a", "--filter", "name=^mihomo$"]
    if method == 'systemd':
        return ["systemctl", "status", "mihomo", "--no-pager", "-l"]
    return None


def status(method, runner=DEFAULT_RUNNER):
    """运行状态; 未部署时返回 None, 否则返回 Result(ok 表示状态命令执行成功)"""
    cmd = status_command(method)
    if not cmd:
        return None
    try:
        return runner.run(cmd, timeout=15)
    except CommandError:
        return None


def is_running(method, runner=DEFAULT_RUNNER):
    """mihomo 是否在运行; 未部署或无法判断时返回 False"""
    try:
        if method == 'systemd':
            return runner.run(["systemctl", "is-active", "mihomo"], timeout=10).stdout.strip() == "active"
        if method == 'docker':
            result = runner.run(["docker", "inspect", "-f", "{{.State.Running}}", "mihomo"], timeout=10)
            return result.stdout.strip() == "true"
    except CommandError:
        pass
    return False


def restart(method, runner=DEFAULT_RUNNER):
    """重启 mihomo; 成功返回 True"""
    if method == 'docker':
        cmd = ["docker", "restart", "mihomo"]
    elif method == 'systemd':
        cmd = ["systemctl", "restart", "mihomo"]
    else:
        return False
    try:
        return runner.run(cmd, timeout=120).ok
    except CommandError:
        return False


def log_command(method):
    """查看实时日志的命令"""
    if method == 'docker':
        return ["docker", "logs", "-f", "--tail", "100", "mihomo"]
    if method == 'systemd':
        return ["journalctl", "-u", "mihomo", "-f", "--no-pager"]
    return None


def open_logs(method, runner=DEFAULT_RUNNER):
    """打开实时日志流(LineStream); 未部署时抛 CommandError"""
    cmd = log_command(method)
    if not cmd:
        raise CommandError(tr('未检测到 mihomo 部署, 无法查看日志'))
    return runner.open_stream(cmd)
