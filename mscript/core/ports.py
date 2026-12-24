"""listener 端口: 实际监听的传输层协议与端口冲突检查

TCP 和 UDP 可以共用同一个端口号(如 Vless 与 Hysteria2 都用 443), 不算冲突。
"""

from __future__ import annotations

FIRST, LAST = 1, 65535

# 各类型 listener 实际监听的传输层协议; mieru/trusttunnel 等由配置字段决定, 未知类型按 TCP+UDP 处理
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
    'http': ('tcp',),
    'redir': ('tcp',),
    'hysteria2-realm': ('tcp',),
    'tun': (),
}


def port_ranges(value):
    """端口的写法 → [(起始, 结束)]: 443、"443,8443"、"200/204/401-429"; 无法识别时为空"""
    result = []
    for part in str(value if value is not None else '').replace('/', ',').split(','):
        low, dash, high = part.strip().partition('-')
        if not low.isdigit() or dash and not high.isdigit():
            return []
        span = int(low), int(high or low)
        if not FIRST <= span[0] <= span[1] <= LAST:
            return []
        result.append(span)
    return result


def main_port(listener):
    """listener 的第一个端口, 没有或无法识别时返回 None"""
    ranges = port_ranges((listener or {}).get('port'))
    return ranges[0][0] if ranges else None


def listener_transports(listener):
    """listener 实际监听的传输层协议, 如 ('tcp',)"""
    if listener.get('type') == 'mieru':
        return (str(listener.get('transport', 'TCP')).lower(),)
    if listener.get('type') == 'trusttunnel':
        # network 含 udp 时额外监听 HTTP/3
        return tuple(n for n in ('tcp', 'udp') if n == 'tcp' or n in (listener.get('network') or []))
    if listener.get('type') == 'tunnel':
        return tuple(n for n in ('tcp', 'udp') if n in (listener.get('network') or ['tcp', 'udp']))
    if listener.get('type') in ('mixed', 'socks', 'tproxy') and listener.get('udp') is False:
        return ('tcp',)
    return LISTENER_TRANSPORTS.get(listener.get('type'), ('tcp', 'udp'))


def find_port_conflict(port, transports, listeners, exclude_name=None):
    """查找与给定端口冲突的 listener, 没有返回 None

    Args:
        port: 端口或几段端口, 见 port_ranges
        transports: 新 listener 监听的传输层协议
        listeners: 要检查的 listener 列表
        exclude_name: 跳过的 listener 名称(会被新配置替换的同名 listener)
    """
    wanted = port_ranges(port)
    for other in listeners:
        if other.get('name') == exclude_name:
            continue
        overlap = any(low <= last and first <= high for low, high in wanted for first, last in port_ranges(other.get('port')))
        if overlap and set(transports) & set(listener_transports(other)):
            return other
    return None


def used_listener_ports(listeners):
    """已部署 listener 占用的端口号(无法解析的端口跳过)"""
    return {port for listener in listeners for low, high in port_ranges(listener.get('port')) for port in range(low, high + 1)}
