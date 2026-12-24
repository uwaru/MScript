"""把日志中的警告和错误翻译成日常语言, 并合并重复的内容

一个 Event 是「最近动静」中的一行: 什么时候、发生了什么、可以怎么处理。
"""

from __future__ import annotations

from mscript.i18n import tr

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

WINDOW = timedelta(minutes=10)      # 判断「最近有没有报错」的时间范围

# 错误原文中的关键字 → (原因, 建议); 按顺序匹配
REASONS = (
    (r'address already in use', tr('端口被别的程序占用'), tr('换一个端口重新部署, 或停掉占用它的程序(常见的是 nginx、Caddy)')),
    (r'permission denied', tr('没有权限'), tr('检查文件权限, 或者换一个 1024 以上的端口')),
    (r'i/o timeout|deadline exceeded|timed? ?out', tr('等了很久没有回应'), tr('对方服务器或线路可能断了, 在「分流」里换一个去向试试')),
    (r'connection refused', tr('对方拒绝连接'), tr('检查那台服务器上的服务是否在运行、端口是否正确')),
    (r'connection reset|broken pipe|unexpected eof', tr('连接被对方中断'), tr('偶尔出现是正常的; 一直出现说明线路不稳定')),
    (r'no such host|couldn\'t find ip|dns resolve failed|resolve .* failed', tr('域名解析不出来'),
     tr('检查「配置」里的 DNS 服务器')),
    (r'network is unreachable|no route to host', tr('网络不通'), tr('服务器可能没有 IPv6 或路由有问题')),
    (r'certificate has expired|certificate is not valid|unknown authority|bad certificate', tr('证书有问题'),
     tr('检查证书是否过期, 以及域名是否和证书一致')),
    (r'authentication failed|auth failed|invalid user|unauthorized|wrong password', tr('密码或 UUID 不对'),
     tr('让客户端重新导入分享链接')),
    (r'too many open files', tr('同时打开的连接太多'), tr('重启服务, 并提高系统的文件数上限')),
)
_REASONS = tuple((re.compile(pattern, re.IGNORECASE), reason, advice) for pattern, reason, advice in REASONS)

LINE = re.compile(r'time="(?P<time>[^"]+)"\s+level=(?P<level>\w+)\s+msg="(?P<message>.*)"\s*$')
_DIAL = re.compile(r'\[(?:TCP|UDP)\] dial (?P<out>.+?)(?: \(match (?P<rule>[^)]*)\))? \S+ --> (?P<host>\S+) error: (?P<error>.*)')
_LISTEN = re.compile(r'Listener (?P<name>\S+) listen err: (?P<error>.*)', re.IGNORECASE)
_PROVIDER = re.compile(r'\[Provider\] (?P<name>\S+) (?:pull|update) error: (?P<error>.*)', re.IGNORECASE)
LEVELS = {'warning': 'warn', 'warn': 'warn', 'error': 'bad', 'fatal': 'bad'}


@dataclass
class Event:
    """
    Attributes:
        level: 'bad' / 'warn' / 'ok' / 'info'
        advice: 可以怎么处理, 没有建议时为空
        count: 合并了多少条相同的内容
        query: 在日志页面筛选这类内容时使用的关键字
    """
    moment: datetime
    level: str
    title: str
    advice: str = ''
    count: int = 1
    query: str = ''


def parse_moment(text):
    """日志中的时间 → 本地时区的 datetime, 无法解析时返回 None"""
    match = re.match(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?', text)
    if not match:
        return None
    zone = (match.group(2) or '').replace('Z', '+00:00')
    if zone and ':' not in zone:
        zone = zone[:3] + ':' + zone[3:]
    try:
        return datetime.fromisoformat(match.group(1) + zone).astimezone()
    except ValueError:
        return None


def explain(message):
    """错误原文 → (原因, 建议); 没有对应的解释时原因为 None"""
    for pattern, reason, advice in _REASONS:
        if pattern.search(message):
            return reason, advice
    return None, ''


def _host(address):
    """去掉目标地址中的端口"""
    host, _, port = address.rpartition(':')
    return host.strip('[]') if host and port.isdigit() else address


def _classify(message):
    """一条警告或错误 → (合并用的键, 目标, 标题模板, 建议, 筛选关键字)"""
    match = _DIAL.search(message)
    if match:
        reason, advice = explain(match.group('error'))
        reason = reason or match.group('error')[:60]
        return ('dial', match.group('out'), reason), _host(match.group('host')), (match.group('out'), reason), advice, \
            match.group('out')
    match = _LISTEN.search(message)
    if match:
        reason, advice = explain(match.group('error'))
        title = tr('{name} 没能开始监听: {reason}').format(name=match.group('name'), reason=reason or match.group('error')[:60])
        return ('listen', match.group('name')), None, title, advice, match.group('name')
    match = _PROVIDER.search(message)
    if match:
        reason, _ = explain(match.group('error'))
        title = tr('{name} 更新失败: {reason}').format(name=match.group('name'), reason=reason or match.group('error')[:60])
        return ('provider', match.group('name')), None, title, tr('不影响已经下载好的规则, 之后会自动重试'), match.group('name')
    reason, advice = explain(message)
    title = f"{reason}: {message}" if reason else message
    return ('other', message[:80]), None, title, advice, message[:24]


def digest(lines, limit=50):
    """日志行 → Event 列表(新的在前); 相同原因的合并成一条, 时间为最后一次出现"""
    groups = {}
    for line in lines:
        match = LINE.search(line)
        level = LEVELS.get(match.group('level').lower()) if match else None
        moment = parse_moment(match.group('time')) if level else None
        if moment is None:
            continue
        message = match.group('message').replace('\\"', '"')
        key, target, title, advice, query = _classify(message)
        group = groups.setdefault(key, {'targets': {}, 'count': 0, 'level': level})
        if target:
            group['targets'][target] = group['targets'].get(target, 0) + 1
        group.update(moment=moment, title=title, advice=advice, query=query)
        group['count'] += 1
        if level == 'bad':
            group['level'] = 'bad'
    events = []
    for group in groups.values():
        title = group['title']
        if isinstance(title, tuple):
            out, reason = title
            targets = sorted(group['targets'], key=lambda name: -group['targets'][name])
            title = (tr('{out} 连不上 {host}: {reason}').format(out=out, host=targets[0], reason=reason) if len(targets) == 1
                     else tr('{out} 连不上 {host} 等 {n} 个地址: {reason}').format(out=out, host=targets[0], n=len(targets),
                                                                          reason=reason))
        events.append(Event(group['moment'], group['level'], title, group['advice'], group['count'], group['query']))
    events.sort(key=lambda event: event.moment, reverse=True)
    return events[:limit]


def recent(events, now=None, window=WINDOW):
    """window 时间内的警告和错误"""
    now = now or datetime.now().astimezone()
    return [event for event in events if event.level in ('warn', 'bad') and now - event.moment <= window]
