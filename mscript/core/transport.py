"""传输层(TCP / WebSocket / gRPC / XHTTP)、sing-mux 多路复用、BBR 激进程度

传输层选项: {'type': 'tcp'} / {'type': 'ws'|'xhttp', 'path'} / {'type': 'grpc', 'service_name'}
多路复用选项: None(不启用) / {'brutal': None 或 {'up', 'down'}}, 带宽为服务器视角, 单位 Mbps
"""

from __future__ import annotations

from mscript.i18n import tr

from . import gen

TRANSPORT_LABELS = {
    'tcp': tr('TCP (直连)'),
    'ws': tr('WebSocket (可套 CDN)'),
    'grpc': tr('gRPC (可套 CDN)'),
    'xhttp': tr('XHTTP (可套 CDN)'),
}

BBR_PROFILES = {
    'standard': tr('standard - 标准'),
    'conservative': tr('conservative - 保守, 减少对其他流量的影响'),
    'aggressive': tr('aggressive - 激进, 丢包线路上抢带宽'),
}

CONGESTION_CONTROLLERS = ('bbr', 'cubic', 'new_reno')


# ============================= 传输层 =============================

CDN_TRANSPORTS = ('ws', 'grpc', 'xhttp')


def make_transport(kind='tcp', path=None, service_name=None, cdn=None):
    """构造传输层选项; path / service_name 留空随机生成, 路径会补上开头的 '/'

    Args:
        cdn: 客户端经过的 CDN 域名(只对 WS / gRPC / XHTTP 有效), None 表示直连服务器 IP
    """
    if kind in ('ws', 'xhttp'):
        path = (path or '').strip() or gen.random_path()
        if not path.startswith('/'):
            path = '/' + path
        transport = {'type': kind, 'path': path}
    elif kind == 'grpc':
        transport = {'type': 'grpc', 'service_name': (service_name or '').strip() or gen.random_service_name()}
    else:
        return {'type': 'tcp'}
    return with_cdn(transport, cdn)


def cdn_domain(transport):
    """客户端经过的 CDN 域名, 不经过 CDN 时返回 None"""
    if not isinstance(transport, dict) or transport.get('type') not in CDN_TRANSPORTS:
        return None
    return transport.get('cdn') or None


def with_cdn(transport, cdn):
    """设置或清除 CDN 域名, 返回新的传输层选项"""
    result = {key: value for key, value in transport.items() if key != 'cdn'}
    cdn = (cdn or '').strip()
    if cdn and result.get('type') in CDN_TRANSPORTS:
        result['cdn'] = cdn
    return result


def transport_summary(transport):
    """传输层摘要"""
    if transport['type'] in ('ws', 'xhttp'):
        text = tr('{v0} (路径 {v1})').format(v0=TRANSPORT_LABELS[transport['type']].split(' ')[0], v1=transport['path'])
    elif transport['type'] == 'grpc':
        text = tr('gRPC (服务名 {v0})').format(v0=transport['service_name'])
    else:
        return "TCP"
    cdn = cdn_domain(transport)
    return tr('{text}, 经过 CDN {cdn}').format(text=text, cdn=cdn) if cdn else text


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
    """客户端传输层字段; host 为 HTTP Host, 经过 CDN 时使用 CDN 域名"""
    host = cdn_domain(transport) or host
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
    """分享链接中的传输层参数(v2rayN 格式); 经过 CDN 时 host 使用 CDN 域名"""
    host = cdn_domain(transport) or host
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
    """CDN 相关提示: 经过 CDN 时提醒 CDN 的设置, 可以经过 CDN 但未开启时说明如何开启"""
    if transport['type'] not in CDN_TRANSPORTS:
        return None
    cdn = cdn_domain(transport)
    if cdn:
        return (tr('客户端经过 CDN 域名 {cdn} 连接: 请在 CDN 中为该域名开启代理(Cloudflare 的橙色云朵)和 {v0} 支持, 回源到本机这个端口(端口需要是 CDN 支持回源的端口)').format(cdn=cdn, v0=TRANSPORT_LABELS[transport['type']].split(' ')[0]))
    return tr('客户端直连服务器 IP; 需要经过 CDN 时在节点详情中按 n 填写 CDN 域名')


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
        return tr('未启用')
    if mux['brutal']:
        return tr('已启用 (TCP Brutal 上行 {v0} / 下行 {v1} Mbps)').format(v0=mux['brutal']['up'], v1=mux['brutal']['down'])
    return tr('已启用')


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
