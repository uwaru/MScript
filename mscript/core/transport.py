"""传输层(TCP / WebSocket / gRPC / XHTTP)、sing-mux 多路复用、BBR 激进程度

传输层选项: {'type': 'tcp'} / {'type': 'ws'|'xhttp', 'path'} / {'type': 'grpc', 'service_name'}
多路复用选项: None(不启用) / {'brutal': None 或 {'up', 'down'}}, 带宽为服务器视角, 单位 Mbps
"""

from __future__ import annotations

from . import gen

TRANSPORT_LABELS = {
    'tcp': 'TCP (直连)',
    'ws': 'WebSocket (可套 CDN)',
    'grpc': 'gRPC (可套 CDN)',
    'xhttp': 'XHTTP (可套 CDN)',
}

BBR_PROFILES = {
    'standard': 'standard - 标准',
    'conservative': 'conservative - 保守, 减少对其他流量的影响',
    'aggressive': 'aggressive - 激进, 丢包线路上抢带宽',
}

CONGESTION_CONTROLLERS = ('bbr', 'cubic', 'new_reno')


# ============================= 传输层 =============================

def make_transport(kind='tcp', path=None, service_name=None):
    """构造传输层选项; path / service_name 留空随机生成, 路径会补上开头的 '/'"""
    if kind in ('ws', 'xhttp'):
        path = (path or '').strip() or gen.random_path()
        if not path.startswith('/'):
            path = '/' + path
        return {'type': kind, 'path': path}
    if kind == 'grpc':
        return {'type': 'grpc', 'service_name': (service_name or '').strip() or gen.random_service_name()}
    return {'type': 'tcp'}


def transport_summary(transport):
    """传输层摘要"""
    if transport['type'] in ('ws', 'xhttp'):
        return f"{TRANSPORT_LABELS[transport['type']].split(' ')[0]} (路径 {transport['path']})"
    if transport['type'] == 'grpc':
        return f"gRPC (服务名 {transport['service_name']})"
    return "TCP"


def transport_listener_fields(transport):
    """服务端传输层字段"""
    if transport['type'] == 'ws':
        return {'ws-path': transport['path']}
    if transport['type'] == 'grpc':
        return {'grpc-service-name': transport['service_name']}
    if transport['type'] == 'xhttp':
        return {'xhttp-config': {'path': transport['path'], 'mode': 'auto'}}
    return {}


def transport_client_fields(transport, host=None):
    """客户端传输层字段; host 为 HTTP Host(经过 CDN 时需要)"""
    if transport['type'] == 'ws':
        opts = {'path': transport['path']}
        if host:
            opts['headers'] = {'Host': host}
        return {'network': 'ws', 'ws-opts': opts}
    if transport['type'] == 'grpc':
        return {'network': 'grpc', 'grpc-opts': {'grpc-service-name': transport['service_name']}}
    if transport['type'] == 'xhttp':
        opts = {'path': transport['path']}
        if host:
            opts['host'] = host
        return {'network': 'xhttp', 'xhttp-opts': opts}
    return {'network': 'tcp'}


def transport_uri_params(transport, host=None):
    """分享链接中的传输层参数(v2rayN 格式)"""
    if transport['type'] == 'ws':
        params = {'type': 'ws', 'path': transport['path']}
    elif transport['type'] == 'grpc':
        params = {'type': 'grpc', 'serviceName': transport['service_name'], 'mode': 'gun'}
    elif transport['type'] == 'xhttp':
        params = {'type': 'xhttp', 'path': transport['path'], 'mode': 'auto'}
    else:
        return {'type': 'tcp', 'headerType': 'none'}
    if host and transport['type'] in ('ws', 'xhttp'):
        params['host'] = host
    return params


def cdn_note(transport):
    """非 TCP 传输层经过 CDN 时的提示"""
    if transport['type'] == 'tcp':
        return None
    return (f"如果通过 CDN/反代访问: 客户端 server 改为 CDN 域名, 设置 tls: true 和 servername, "
            f"并在 {transport['type']}-opts 中填写 Host; 服务端端口需要是 CDN 支持回源的端口")


# ============================= 多路复用 =============================

def make_mux(enabled=True, brutal_up=None, brutal_down=None):
    """构造多路复用选项; 同时给出上/下行带宽时启用 TCP Brutal"""
    if not enabled:
        return None
    brutal = None
    if brutal_up is not None and brutal_down is not None:
        brutal = {'up': int(brutal_up), 'down': int(brutal_down)}
    return {'brutal': brutal}


def mux_summary(mux):
    """多路复用摘要"""
    if not mux:
        return "未启用"
    if mux['brutal']:
        return f"已启用 (TCP Brutal 上行 {mux['brutal']['up']} / 下行 {mux['brutal']['down']} Mbps)"
    return "已启用"


def mux_listener_fields(mux):
    """服务端 mux-option 字段"""
    if not mux:
        return {}
    option = {'padding': True}
    if mux['brutal']:
        option['brutal'] = {'enabled': True, 'up': mux['brutal']['up'], 'down': mux['brutal']['down']}
    return {'mux-option': option}


def mux_client_fields(mux):
    """客户端 smux 字段(Brutal 带宽为客户端视角: 客户端上行 = 服务器下行)"""
    if not mux:
        return {}
    smux = {'enabled': True, 'protocol': 'h2mux', 'padding': True}
    if mux['brutal']:
        smux['brutal-opts'] = {'enabled': True, 'up': mux['brutal']['down'], 'down': mux['brutal']['up']}
    return {'smux': smux}


# ============================= BBR =============================

def normalize_bbr_profile(profile):
    """bbr-profile: standard 是默认值, 不写入配置(返回 None)"""
    return None if not profile or profile == 'standard' else profile
