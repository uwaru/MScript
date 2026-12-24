"""订阅服务器的系统操作: 证书、systemd 服务(mscript-sub)、应用配置"""

from __future__ import annotations

from mscript.i18n import tr

import re
import ssl
import sys
from datetime import datetime, timezone
from pathlib import Path

from ..core import subscription
from ..core.errors import CommandError, MScriptError
from . import certs, service
from .mihomo import PROJECT_DIR
from .report import NULL_REPORTER
from .runner import DEFAULT_RUNNER

SERVICE_NAME = "mscript-sub"
# journalctl -o short-unix 中的一次成功的请求: 1766500000.123456 主机 python3[12]: 198.51.100.7 GET /abc… 200
REQUEST = re.compile(r'^(?P<time>\d+(?:\.\d+)?) .*?: (?P<source>[0-9A-Fa-f.:]+) GET (?P<path>/\S+) 200$')


def unit_text(paths, python=None, project_dir=PROJECT_DIR):
    """mscript-sub.service 的内容: 用 MScript 的 Python 运行 mscript.subserver"""
    python = python or sys.executable
    config_file = subscription.config_path(paths.config_dir)
    return f"""[Unit]
Description=MScript subscription server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory={project_dir}
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart={python} -m mscript.subserver --config {config_file}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
"""


def install_service(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, python=None):
    """写入 systemd 服务文件并(重新)启动订阅服务器

    Raises:
        CommandError
    """
    reporter.step(tr('启动订阅服务器'))
    if not runner.which("systemctl"):
        raise MScriptError(tr('没有找到 systemctl, 订阅服务器需要 systemd'))
    text = unit_text(paths, python)
    service_file = paths.sub_service_file
    changed = not service_file.exists() or service_file.read_text(encoding='utf-8') != text
    if changed:
        service_file.parent.mkdir(parents=True, exist_ok=True)
        service_file.write_text(text, encoding='utf-8')
        runner.run(["systemctl", "daemon-reload"], timeout=30, check=True)
    runner.run(["systemctl", "enable", SERVICE_NAME], timeout=30)
    runner.run(["systemctl", "restart", SERVICE_NAME], timeout=60, check=True)
    if not is_running(runner):
        result = runner.run(["journalctl", "-u", SERVICE_NAME, "-n", "20", "--no-pager"], timeout=15)
        raise CommandError(tr('订阅服务器启动失败'), output=result.output)
    reporter.success(tr('订阅服务器已启动'))


def is_running(runner=DEFAULT_RUNNER):
    try:
        return runner.run(["systemctl", "is-active", SERVICE_NAME], timeout=10).stdout.strip() == "active"
    except CommandError:
        return False


def recent_requests(runner=DEFAULT_RUNNER, lines=500):
    """订阅服务器日志中成功的请求: {隐藏后的访问路径: {来源 IP: 最近一次时间}}; 读不到日志时为空"""
    try:
        text = runner.run(["journalctl", "-u", SERVICE_NAME, "-n", str(lines), "--no-pager", "-o", "short-unix"], timeout=15).stdout
    except CommandError:
        return {}
    result = {}
    for line in text.splitlines():
        match = REQUEST.match(line)
        if match:
            moment = datetime.fromtimestamp(float(match.group('time')), timezone.utc).astimezone()
            result.setdefault(match.group('path'), {})[match.group('source')] = moment
    return result


def restart(runner=DEFAULT_RUNNER):
    try:
        return runner.run(["systemctl", "restart", SERVICE_NAME], timeout=60).ok
    except CommandError:
        return False


def stop(runner=DEFAULT_RUNNER):
    try:
        return runner.run(["systemctl", "stop", SERVICE_NAME], timeout=60).ok
    except CommandError:
        return False


def remove_service(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """停止并删除订阅服务器的服务文件(卸载时使用)"""
    if not paths.sub_service_file.exists():
        return False
    try:
        runner.run(["systemctl", "disable", "--now", SERVICE_NAME], timeout=60)
    except CommandError:
        pass
    paths.sub_service_file.unlink()
    try:
        runner.run(["systemctl", "daemon-reload"], timeout=30)
    except CommandError:
        pass
    reporter.success(tr('已删除订阅服务器'))
    return True


# ============================= 证书 =============================

def certificate_expiry(cert_file):
    """证书的到期时间(UTC), 无法读取时返回 None"""
    try:
        info = ssl._ssl._test_decode_cert(str(cert_file))
        return datetime.strptime(info['notAfter'], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def certificate_valid(cert_file, key_file, min_days=1):
    cert_file, key_file = Path(cert_file), Path(key_file)
    if not (cert_file.exists() and key_file.exists()):
        return False
    expiry = certificate_expiry(cert_file)
    return expiry is not None and (expiry - datetime.now(timezone.utc)).days >= min_days


def ensure_certificate(server, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, reuse=True):
    """按证书模式准备证书, 写入 server.cert / server.key; 已有有效的同名证书时直接使用, 不加密时不需要

    Returns:
        bool: 申请证书时是否临时停止了 mihomo(需要之后重新启动)
    """
    if not server.encrypted:
        server.cert = server.key = ''
        return False
    cert_file, key_file = paths.cert_paths(server.host)
    server.cert, server.key = str(cert_file), str(key_file)
    if reuse and certificate_valid(cert_file, key_file) and server.cert_mode != 'self-signed':
        reporter.step(tr('证书'))
        reporter.success(tr('使用已有的证书 {cert_file}').format(cert_file=cert_file))
        return False
    if server.cert_mode == 'self-signed':
        if reuse and cert_file.exists() and key_file.exists():
            reporter.step(tr('证书'))
            reporter.success(tr('使用已有的自签证书 {cert_file}').format(cert_file=cert_file))
            return False
        certs.generate_self_signed(server.host, paths, runner, reporter)
        return False
    certs.install_acme(server.email, paths, runner, reporter)
    if server.cert_mode == 'ip':
        certs.issue_ip_certificate(server.host, server.email, paths, runner, reporter)
    else:
        certs.issue_certificate(server.host, server.email, paths, runner, reporter)
    return True


def apply(config, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, certificate=True):
    """准备证书、保存订阅配置、启动订阅服务器

    Args:
        certificate: 是否检查/申请证书(只修改订阅条目时不需要)
    """
    stopped = False
    if certificate:
        stopped = ensure_certificate(config.server, paths, runner, reporter)
    reporter.step(tr('保存订阅配置'))
    subscription.save(config, subscription.config_path(paths.config_dir))
    reporter.success(tr('已保存到 {v0}').format(v0=subscription.config_path(paths.config_dir)))
    try:
        install_service(paths, runner, reporter)
    finally:
        if stopped:
            method = service.detect_deployment(paths)
            if method:
                reporter.info(tr('重新启动 mihomo(申请证书时临时停止)...'))
                service.restart(method, runner)
