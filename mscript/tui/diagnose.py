"""部署失败时用日常语言说明原因, 并给出可以直接执行的处理办法"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field

from ..core.errors import CommandError, ConfigError, DownloadError, ValidationError
from . import events
from .checks import check_domain
from .hostinfo import port_owner


@dataclass
class Diagnosis:
    """
    Attributes:
        title / text: 发生了什么; 原因和处理思路
        raw: 原始报错
        actions: [(按键, 名称, 补充说明, 页面的 action)], 第一个是推荐的做法
    """
    title: str
    text: str
    raw: str = ''
    actions: list = field(default_factory=list)


RETRY = ('r', tr('再试一次'), '', 'retry')
EDIT = ('e', tr('回去改设置'), '', 'back')


def since(lines, moment):
    """moment 之后的日志; 没有时间的行不包含"""
    result = []
    for line in lines:
        match = events.LINE.search(line)
        written = events.parse_moment(match.group('time')) if match else None
        if written is not None and written >= moment:
            result.append(line)
    return result


def _port_taken(port, free_port, proc, raw):
    owner = port_owner(port, proc)
    who = tr('占着它的是 {name} (进程 {pid})。').format(name=owner[1], pid=owner[0]) if owner and owner[1] != 'mihomo' else \
        tr('占着它的多半是 nginx、Caddy, 或者面板自带的网站服务。')
    return Diagnosis(tr('端口 {port} 已经被别的程序占用').format(port=port), tr('一个端口同一时间只能给一个程序用。') + who, raw,
                     [('enter', tr('换成 {port} 端口再试').format(port=free_port), tr('推荐, 现在空闲'), f'retry_port({free_port})'),
                      ('r', tr('已经处理好了, 用 {port} 再试').format(port=port), '', 'retry'), EDIT])


def not_listening(name, port, lines, free_port, proc, running):
    """服务启动了但节点没有在监听, 或者服务没有启动起来

    Args:
        lines: mihomo 最近的日志
    """
    found = events.digest(lines)
    cause = next((event for event in found if event.query == name), None)
    raw = next((line for line in reversed(lines) if name in line and 'listen' in line.lower()), '') or \
        next((line for line in reversed(lines) if 'level=fatal' in line or 'level=error' in line), '')
    if 'address already in use' in raw:
        return _port_taken(port, free_port, proc, raw)
    if not running:
        return Diagnosis(tr('mihomo 没有启动起来'), tr('服务启动后马上退出了, 所有节点现在都连不上。先撤销这次部署, 让原来的节点恢复。')
                         if not cause else cause.title, raw, [RETRY, EDIT])
    return Diagnosis(tr('{name} 没有在监听 {port} 端口').format(name=name, port=port),
                     f"{cause.title}。{cause.advice}" if cause else tr('服务已经启动, 但这个节点没有开始工作。看看日志里有没有提到它。'),
                     raw, [RETRY, EDIT])


def failed(error, stage, values, public_ip, probe, blocked=False):
    """部署过程中抛出的异常

    Args:
        stage: 出错时正在执行的步骤
        values: 表单的取值
        blocked: 申请证书用的 80 端口被这台服务器的防火墙拦住了
    """
    raw = getattr(error, 'output', '') or str(error)
    raw = "\n".join([line for line in raw.strip().splitlines() if line.strip()][-4:])
    if stage in (tr('申请 SSL 证书'), tr('安装 acme.sh')):
        finding = check_domain(str(values.get('domain') or ''), public_ip, probe) if probe is not None else None
        reason = tr('这台服务器的防火墙拦住了 80 端口, 证书机构访问不到。回去打开「顺便放行端口」, 或到「防火墙」里放行。') if blocked else \
            f"{finding.text}: {finding.detail}" if finding and finding.level != 'ok' else \
            tr('最常见的原因: 云服务器的安全组没有放行 80 端口, 或者域名刚改过还没有生效。')
        return Diagnosis(tr('证书没有申请下来'), reason, raw, [RETRY, ('s', tr('先用自签证书'), tr('马上能用, 客户端要允许不安全的证书'),
                                                                 'retry_self_signed'), EDIT])
    if isinstance(error, DownloadError):
        return Diagnosis(tr('下载没有成功'), tr('这台服务器访问 GitHub 不太顺畅。多试一次通常就好; 一直不行就换个时间再试。'), raw, [RETRY, EDIT])
    if isinstance(error, (ValidationError, ConfigError)):
        return Diagnosis(tr('设置里有不合适的地方'), str(error), '', [EDIT, RETRY])
    if isinstance(error, CommandError):
        reason, advice = events.explain(raw)
        return Diagnosis(tr('「{stage}」这一步没有成功').format(stage=stage) if stage else tr('有一步没有成功'),
                         tr('{reason}。{advice}').format(reason=reason, advice=advice) if reason else str(error), raw, [RETRY, EDIT])
    return Diagnosis(tr('「{stage}」这一步没有成功').format(stage=stage) if stage else tr('有一步没有成功'), str(error), '', [RETRY, EDIT])
