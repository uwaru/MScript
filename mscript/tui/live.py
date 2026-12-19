"""通过外部控制器只读获取运行数据: 连接列表(按节点、出站汇总速率)、代理组当前选择和延迟

只发送 GET 请求; 读取失败时返回 None, 不抛异常。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from ..core.errors import DownloadError
from ..system import net


def _get(ctx, path, timeout=3):
    endpoint = ctx.controller()
    if not endpoint:
        return None
    base, secret = endpoint
    headers = {'Authorization': f"Bearer {secret}"} if secret else {}
    request = ctx.http_request or net.http_request
    try:
        data = json.loads(request('GET', f"{base}{path}", None, headers, timeout))
    except (DownloadError, ValueError, TypeError, OSError):
        return None
    return data if isinstance(data, dict) else None


@dataclass
class Connection:
    id: str
    host: str             # 目标(域名或 IP):端口
    network: str          # tcp / udp
    inbound: str          # 入站节点名称
    rule: str             # 匹配的规则
    chains: list          # 出站链路(从最终代理到规则指定的出站)
    upload: int
    download: int
    start: str
    up_rate: float = 0.0
    down_rate: float = 0.0

    @property
    def outbound(self):
        """规则指定的出站(链路的最后一项)"""
        return self.chains[-1] if self.chains else "DIRECT"

    @property
    def route(self):
        return " → ".join(reversed(self.chains)) if self.chains else "DIRECT"


def parse_connection(item, index=0):
    meta = item.get('metadata') or {}
    host = meta.get('host') or meta.get('destinationIP') or meta.get('sniffHost') or '?'
    port = meta.get('destinationPort')
    rule = str(item.get('rule') or '')
    if item.get('rulePayload'):
        rule += f"({item['rulePayload']})"
    return Connection(
        id=str(item.get('id') or index), host=f"{host}:{port}" if port else str(host),
        network=str(meta.get('network') or '').lower(), inbound=str(meta.get('inboundName') or ''),
        rule=rule, chains=[str(c) for c in item.get('chains') or []],
        upload=int(item.get('upload') or 0), download=int(item.get('download') or 0), start=str(item.get('start') or ''))


@dataclass
class Snapshot:
    upload_total: int
    download_total: int
    connections: list = field(default_factory=list)

    def by_inbound(self):
        """节点名称 → (连接数, 下载速率, 上传速率)"""
        return _group(self.connections, lambda c: c.inbound)

    def by_outbound(self):
        return _group(self.connections, lambda c: c.outbound)


def _group(connections, key):
    result = {}
    for conn in connections:
        count, down, up = result.get(key(conn), (0, 0.0, 0.0))
        result[key(conn)] = (count + 1, down + conn.down_rate, up + conn.up_rate)
    return result


class LiveTracker:
    """定期读取 /connections, 用两次读数之差计算每个连接的速率"""

    def __init__(self):
        self.previous = {}
        self.previous_time = None

    def fetch(self, ctx):
        data = _get(ctx, "/connections")
        if data is None:
            self.previous, self.previous_time = {}, None
            return None
        now = time.monotonic()
        connections = [parse_connection(item, index) for index, item in enumerate(data.get('connections') or [])
                       if isinstance(item, dict)]
        elapsed = (now - self.previous_time) if self.previous_time else 0
        current = {}
        for conn in connections:
            last = self.previous.get(conn.id)
            if last and elapsed > 0:
                conn.up_rate = max(conn.upload - last[0], 0) / elapsed
                conn.down_rate = max(conn.download - last[1], 0) / elapsed
            current[conn.id] = (conn.upload, conn.download)
        self.previous, self.previous_time = current, now
        return Snapshot(int(data.get('uploadTotal') or 0), int(data.get('downloadTotal') or 0), connections)


def group_states(ctx):
    """代理组 → (当前选择, 当前选择最近一次延迟毫秒或 None); 无法读取时返回 None"""
    data = _get(ctx, "/proxies")
    if data is None:
        return None
    proxies = data.get('proxies') or {}
    result = {}
    for name, item in proxies.items():
        if not isinstance(item, dict) or not item.get('now'):
            continue
        current = proxies.get(item['now']) or {}
        history = current.get('history') or []
        delay = history[-1].get('delay') if history and isinstance(history[-1], dict) else None
        result[name] = (item['now'], delay or None)
    return result
