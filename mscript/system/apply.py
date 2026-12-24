"""应用编辑会话: 校验(mihomo -t) → 备份并写入 config.yaml → 热重载或重启服务; 从备份恢复; 导出文件"""

from __future__ import annotations

from mscript.i18n import tr

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from ..core import inbounds, yamlio
from ..core.errors import CommandError, ConfigError, DownloadError
from ..core.profile import MSCRIPT_DIR
from . import net, service
from .runner import DEFAULT_RUNNER

CANDIDATE_NAME = "candidate.yaml"
EXPORT_DIR = "exports"
CONTAINER_DIR = "/root/.config/mihomo"


@dataclass
class CheckResult:
    """
    Attributes:
        ok: True 校验通过 / False 校验失败 / None 没有可用的 mihomo, 未校验
        method: 'mihomo'(本机程序) / 'docker'(mihomo 镜像) / ''
    """
    ok: Optional[bool]
    output: str
    method: str = ''


def check_method(paths, runner=DEFAULT_RUNNER):
    """校验配置的方式: ('mihomo', 程序路径) / ('docker', 镜像) / (None, None)"""
    binary = runner.which("mihomo") or (str(paths.mihomo_bin) if paths.mihomo_bin.exists() else None)
    if binary:
        return 'mihomo', binary
    if runner.which("docker"):
        return 'docker', paths.mihomo_image
    return None, None


def _listeners(text):
    try:
        data = yamlio.loads(text)
    except ConfigError:
        return []
    found = data.get('listeners') if isinstance(data, dict) else None
    return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []


def check_text(text, paths, runner=DEFAULT_RUNNER, timeout=120):
    """用 mihomo -t 校验配置内容(不修改 config.yaml)

    内容先写到工作目录下的 mscript/candidate.yaml, 让配置中的相对路径(证书、规则文件)与正式配置一致。
    Docker 部署时宿主机上没有 mihomo, 用 mihomo 镜像校验(首次需要拉取镜像)。
    """
    crash = [f"{item.get('name')}: {error}" for item in _listeners(text) for error in inbounds.crash_errors(item)]
    if crash:
        return CheckResult(False, "\n".join(crash))
    method, target = check_method(paths, runner)
    if not method:
        return CheckResult(None, tr('本机没有 mihomo 程序或 Docker, 跳过 mihomo -t 校验'))
    candidate = paths.config_dir / MSCRIPT_DIR / CANDIDATE_NAME
    yamlio.write_text_atomic(candidate, text, mode=0o600)
    if method == 'mihomo':
        args = [target, "-t", "-d", str(paths.config_dir), "-f", str(candidate)]
    else:
        args = ["docker", "run", "--rm", "-v", f"{paths.config_dir}:{CONTAINER_DIR}", target,
                "-t", "-d", CONTAINER_DIR, "-f", f"{CONTAINER_DIR}/{MSCRIPT_DIR}/{CANDIDATE_NAME}"]
        timeout = max(timeout, 300)
    try:
        result = runner.run(args, timeout=timeout, merge_stderr=True)
    except CommandError as e:
        return CheckResult(False, e.output or str(e), method)
    finally:
        try:
            candidate.unlink()
        except OSError:
            pass
    return CheckResult(result.ok, result.output.strip(), method)


def commit(session):
    """把草稿写入 config.yaml(写入前备份), 返回备份文件路径(原来没有文件时为 None)

    Raises:
        ConfigError: config.yaml 在编辑期间被其它操作修改过
    """
    if session.disk_changed():
        raise ConfigError(tr('config.yaml 在编辑期间被其它操作修改过(如部署或删除节点); 请放弃当前修改, 重新打开后再编辑'))
    text = session.candidate_text()
    backup = session.profile.save()
    session.mark_saved(text)
    return backup


# ============================= 重新加载 =============================

@dataclass
class ReloadResult:
    """
    Attributes:
        method: 'hot' 外部控制器热重载 / 'restart' 重启服务 / 'none' 未部署服务
    """
    method: str
    ok: bool
    message: str


def controller_endpoint(data):
    """配置中外部控制器的地址和密钥: (http://host:port, secret), 没有设置时返回 None"""
    address = str((data or {}).get('external-controller') or '').strip()
    if not address:
        return None
    host, _, port = address.rpartition(':')
    if not port.isdigit():
        return None
    host = host.strip('[]')
    if host in ('', '0.0.0.0', '::'):
        host = '127.0.0.1'
    if ':' in host:
        host = f"[{host}]"
    return f"http://{host}:{port}", str(data.get('secret') or '')


def hot_reload(endpoint, request=None, timeout=10):
    """调用外部控制器 PUT /configs?force=true, 让 mihomo 重新读取默认配置文件

    Raises:
        DownloadError
    """
    request = request or net.http_request
    base, secret = endpoint
    headers = {'Content-Type': 'application/json'}
    if secret:
        headers['Authorization'] = f"Bearer {secret}"
    request('PUT', f"{base}/configs?force=true", json.dumps({'path': '', 'payload': ''}), headers, timeout)


def reload_service(paths, runner=DEFAULT_RUNNER, data=None, request=None):
    """让 mihomo 使用新的配置

    systemd 部署且设置了外部控制器时先尝试热重载, 失败再重启服务;
    Docker 部署单独挂载了 config.yaml, 替换文件后容器内看到的仍是旧文件, 需要重启容器。
    """
    method = service.detect_deployment(paths)
    if not method:
        return ReloadResult('none', True, tr('未部署 mihomo 服务, 配置会在服务启动时生效'))
    note = ''
    endpoint = controller_endpoint(data) if method == 'systemd' else None
    if endpoint:
        try:
            hot_reload(endpoint, request)
            return ReloadResult('hot', True, tr('已通过外部控制器热重载配置'))
        except DownloadError as e:
            note = tr('热重载失败({e}), 改为重启服务; ').format(e=e)
    if service.restart(method, runner):
        return ReloadResult('restart', True, note + tr('服务已重启'))
    return ReloadResult('restart', False, note + tr('服务重启失败, 请在服务管理中查看日志'))


# ============================= 备份 =============================

def restore_backup(session, backup):
    """用备份替换 config.yaml(替换前备份当前文件, 恢复操作本身也可以撤销), 并重新读取草稿

    Returns:
        Path | None: 恢复前的备份
    """
    text = backup.read_bytes().decode('utf-8')
    profile = session.profile
    before = profile.backup() if profile.path.exists() else None
    yamlio.write_text_atomic(profile.path, text, mode=0o600)
    session.reload()
    return before


def backup_diff(session, backup, context=3):
    """当前文件 → 备份的差异"""
    import difflib
    current = session.file_text.splitlines(keepends=True)
    target = backup.read_bytes().decode('utf-8').splitlines(keepends=True)
    return ''.join(difflib.unified_diff(current, target, tr('{name} (当前)').format(name=session.path.name), f"{backup.name}", n=context))


# ============================= 导出 =============================

def export_file(paths, prefix, text, now=None):
    """把内容写到工作目录下的 mscript/exports/<prefix>-<时间>.yaml(权限 600), 返回路径"""
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    target = paths.config_dir / MSCRIPT_DIR / EXPORT_DIR / f"{prefix}-{stamp}.yaml"
    yamlio.write_text_atomic(target, text, mode=0o600)
    return target


def export_named(paths, name, text):
    """把内容写到工作目录下的 mscript/exports/<name>.yaml(权限 600, 覆盖同名文件), 返回路径"""
    target = paths.config_dir / MSCRIPT_DIR / EXPORT_DIR / f"{name}.yaml"
    yamlio.write_text_atomic(target, text, mode=0o600)
    return target
