"""listener 端口: 实际监听的传输层协议与端口冲突检查

TCP 和 UDP 可以共用同一个端口号(如 Vless 与 Hysteria2 都用 443), 不算冲突。
"""

from __future__ import annotations

# 各类型 listener 实际监听的传输层协议; mieru/trusttunnel 由配置字段决定, 未知类型按 TCP+UDP 处理
LISTENER_TRANSPORTS = {
    'anytls': ('tcp',),
    'vless': ('tcp',),
    'trojan': ('tcp',),
    'vmess': ('tcp',),
    'snell': ('tcp',),
    'sudoku': ('tcp',),
    'tuic': ('udp',),
    'hysteria2': ('udp',),
    'shadowquic': ('udp',),
}


def listener_transports(listener):
    """listener 实际监听的传输层协议, 如 ('tcp',)"""
    if listener.get('type') == 'mieru':
        return (str(listener.get('transport', 'TCP')).lower(),)
    if listener.get('type') == 'trusttunnel':
        # network 含 udp 时额外监听 HTTP/3
        return tuple(n for n in ('tcp', 'udp') if n == 'tcp' or n in (listener.get('network') or []))
    return LISTENER_TRANSPORTS.get(listener.get('type'), ('tcp', 'udp'))


def find_port_conflict(port, transports, listeners, exclude_name=None):
    """查找与给定端口冲突的 listener, 没有返回 None

    Args:
        transports: 新 listener 监听的传输层协议
        listeners: 要检查的 listener 列表
        exclude_name: 跳过的 listener 名称(会被新配置替换的同名 listener)
    """
    for other in listeners:
        if other.get('name') == exclude_name:
            continue
        try:
            other_port = int(other.get('port'))
        except (TypeError, ValueError):
            continue
        if other_port == int(port) and set(transports) & set(listener_transports(other)):
            return other
    return None


def used_listener_ports(listeners):
    """已部署 listener 占用的端口号(无法解析的端口跳过)"""
    ports = set()
    for listener in listeners:
        try:
            ports.add(int(listener.get('port')))
        except (TypeError, ValueError):
            continue
    return ports
