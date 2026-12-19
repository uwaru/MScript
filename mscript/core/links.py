"""解析分享链接和订阅内容, 转换成 mihomo 的 proxy 字典

支持的链接: ss / vmess / vless / trojan / hysteria2(hy2) / tuic / anytls / socks5 / http(s)
订阅内容: 每行一个链接, 整体 base64 编码的链接列表, 或含 proxies 的 mihomo YAML。
"""

from __future__ import annotations

from mscript.i18n import tr

import base64
import binascii
import json
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote

from . import yamlio
from .errors import ConfigError


def b64decode(data):
    """解码 base64(标准或 URL 安全字母表, 可以没有补齐的 '=')

    Raises:
        ValueError
    """
    data = data.strip().replace('\n', '').replace('\r', '')
    data += '=' * (-len(data) % 4)
    try:
        if '-' in data or '_' in data:
            return base64.urlsafe_b64decode(data).decode('utf-8')
        return base64.b64decode(data, validate=True).decode('utf-8')
    except (binascii.Error, UnicodeDecodeError) as e:
        raise ValueError(tr('无法解码 base64: {e}').format(e=e)) from e


@dataclass
class Link:
    scheme: str
    userinfo: str
    host: str
    port: int
    params: dict
    name: str


def split_link(link):
    """scheme://userinfo@host:port?query#name 拆分成各部分

    用户信息中可能有未编码的 @ ? # 等字符, 因此从右往左找名称分隔符 '#' 和主机分隔符 '@'。
    """
    scheme, sep, rest = link.strip().partition('://')
    if not sep:
        raise ValueError(tr('不是分享链接(缺少 ://)'))
    name = ''
    if '#' in rest:
        rest, _, name = rest.rpartition('#')
    userinfo, at, hostpart = rest.rpartition('@')
    if not at:
        hostpart = rest
    hostport, _, query = hostpart.partition('?')
    host, port = split_host_port(hostport.rstrip('/'))
    params = {key: values[-1] for key, values in parse_qs(query, keep_blank_values=True).items()}
    return Link(scheme.lower(), unquote(userinfo), host, port, params, unquote(name).strip())


def split_host_port(hostport):
    if hostport.startswith('['):
        host, _, rest = hostport[1:].partition(']')
        port = rest.lstrip(':')
    else:
        host, _, port = hostport.rpartition(':')
    if not host or not port:
        raise ValueError(tr('缺少服务器地址或端口'))
    try:
        port = int(port)
    except ValueError:
        raise ValueError(tr('端口 {port} 不是数字').format(port=port)) from None
    if not 0 < port < 65536:
        raise ValueError(tr('端口 {port} 超出范围').format(port=port))
    return host, port


def _flag(value):
    return str(value).strip().lower() in ('1', 'true', 'yes')


def _default_name(proxy_type, host, port):
    return f"{proxy_type}-{host}:{port}"


def _transport(proxy, params, network):
    """vless / trojan / vmess 的传输层(ws / grpc / xhttp / h2 / http)"""
    if network in ('ws', 'httpupgrade'):
        opts = {}
        if params.get('path'):
            opts['path'] = params['path']
        if params.get('host'):
            opts['headers'] = {'Host': params['host']}
        if network == 'httpupgrade':
            opts['v2ray-http-upgrade'] = True
        proxy['network'] = 'ws'
        if opts:
            proxy['ws-opts'] = opts
    elif network == 'grpc':
        proxy['network'] = 'grpc'
        proxy['grpc-opts'] = {'grpc-service-name': params.get('serviceName') or params.get('path') or ''}
    elif network == 'xhttp':
        proxy['network'] = 'xhttp'
        opts = {}
        if params.get('path'):
            opts['path'] = params['path']
        if params.get('host'):
            opts['host'] = params['host']
        if params.get('mode') and params['mode'] != 'auto':
            opts['mode'] = params['mode']
        if opts:
            proxy['xhttp-opts'] = opts
    elif network in ('h2', 'http'):
        proxy['network'] = 'h2'
        opts = {}
        if params.get('path'):
            opts['path'] = params['path']
        if params.get('host'):
            opts['host'] = [params['host']]
        if opts:
            proxy['h2-opts'] = opts
    elif network == 'tcp':
        proxy['network'] = 'tcp'


# ============================= 各协议 =============================

def parse_ss(link):
    body = link.strip()[len('ss://'):]
    if '@' not in body.split('#')[0]:
        # 旧格式: ss://base64(method:password@host:port)#name
        encoded, _, name = body.partition('#')
        encoded, _, query = encoded.partition('?')
        decoded = b64decode(unquote(encoded))
        link = f"ss://{decoded}" + (f"?{query}" if query else "") + (f"#{name}" if name else "")
    parts = split_link(link)
    userinfo = parts.userinfo
    if ':' not in userinfo:
        userinfo = b64decode(userinfo)
    cipher, _, password = userinfo.partition(':')
    if not cipher or not password:
        raise ValueError(tr('缺少加密方式或密码'))
    proxy = {'name': parts.name or _default_name('ss', parts.host, parts.port), 'type': 'ss',
             'server': parts.host, 'port': parts.port, 'cipher': cipher, 'password': password, 'udp': True}
    plugin = parts.params.get('plugin')
    if plugin:
        name, *items = plugin.split(';')
        opts = dict(item.split('=', 1) if '=' in item else (item, 'true') for item in items)
        if name in ('obfs-local', 'simple-obfs', 'obfs'):
            proxy['plugin'] = 'obfs'
            proxy['plugin-opts'] = {'mode': opts.get('obfs', 'http'), 'host': opts.get('obfs-host', '')}
        elif name in ('v2ray-plugin',):
            plugin_opts = {'mode': 'websocket'}
            if 'host' in opts:
                plugin_opts['host'] = opts['host']
            if 'path' in opts:
                plugin_opts['path'] = opts['path']
            if 'tls' in opts:
                plugin_opts['tls'] = True
            if 'mux' in opts:
                plugin_opts['mux'] = _flag(opts['mux'])
            proxy['plugin'] = 'v2ray-plugin'
            proxy['plugin-opts'] = plugin_opts
        else:
            raise ValueError(tr('不支持的 SS 插件 {name}').format(name=name))
    return proxy


def parse_vmess(link):
    try:
        data = json.loads(b64decode(link.strip()[len('vmess://'):].split('#')[0]))
    except (ValueError, json.JSONDecodeError) as e:
        raise ValueError(tr('VMess 链接内容不是 base64 编码的 JSON: {e}').format(e=e)) from None
    if not isinstance(data, dict):
        raise ValueError(tr('VMess 链接内容格式不正确'))
    server = str(data.get('add') or '')
    try:
        port = int(data.get('port'))
    except (TypeError, ValueError):
        raise ValueError(tr('VMess 链接缺少端口')) from None
    if not server or not data.get('id'):
        raise ValueError(tr('VMess 链接缺少服务器地址或 UUID'))
    proxy = {'name': str(data.get('ps') or _default_name('vmess', server, port)), 'type': 'vmess',
             'server': server, 'port': port, 'uuid': str(data['id']), 'alterId': int(data.get('aid') or 0),
             'cipher': str(data.get('scy') or 'auto'), 'udp': True}
    network = str(data.get('net') or 'tcp')
    params = {'path': data.get('path') or '', 'host': data.get('host') or '', 'serviceName': data.get('path') or ''}
    _transport(proxy, params, network)
    if str(data.get('tls') or '') == 'tls':
        proxy['tls'] = True
        servername = data.get('sni') or data.get('host')
        if servername:
            proxy['servername'] = str(servername)
        if 'allowInsecure' in data or 'insecure' in data:
            proxy['skip-cert-verify'] = _flag(data.get('allowInsecure') or data.get('insecure'))
    if data.get('fp'):
        proxy['client-fingerprint'] = str(data['fp'])
    if data.get('alpn'):
        proxy['alpn'] = [item.strip() for item in str(data['alpn']).split(',') if item.strip()]
    return proxy


def _tls_params(proxy, params, sni_key):
    """vless / trojan 的安全层参数"""
    security = params.get('security', '')
    if params.get('sni'):
        proxy[sni_key] = params['sni']
    if security == 'reality':
        proxy['reality-opts'] = {'public-key': params.get('pbk', '')}
        if params.get('sid'):
            proxy['reality-opts']['short-id'] = params['sid']
    elif 'insecure' in params or 'allowInsecure' in params:
        proxy['skip-cert-verify'] = _flag(params.get('insecure') or params.get('allowInsecure'))
    if params.get('fp'):
        proxy['client-fingerprint'] = params['fp']
    if params.get('alpn'):
        proxy['alpn'] = [item for item in params['alpn'].split(',') if item]
    return security


def parse_vless(link):
    parts = split_link(link)
    if not parts.userinfo:
        raise ValueError(tr('缺少 UUID'))
    params = parts.params
    proxy = {'name': parts.name or _default_name('vless', parts.host, parts.port), 'type': 'vless',
             'server': parts.host, 'port': parts.port, 'uuid': parts.userinfo, 'udp': True}
    if params.get('encryption') and params['encryption'] != 'none':
        proxy['encryption'] = params['encryption']
    if params.get('flow'):
        proxy['flow'] = params['flow']
    _transport(proxy, params, params.get('type', 'tcp'))
    security = params.get('security', '')
    if security in ('tls', 'reality'):
        proxy['tls'] = True
    _tls_params(proxy, params, 'servername')
    return proxy


def parse_trojan(link):
    parts = split_link(link)
    if not parts.userinfo:
        raise ValueError(tr('缺少密码'))
    params = parts.params
    proxy = {'name': parts.name or _default_name('trojan', parts.host, parts.port), 'type': 'trojan',
             'server': parts.host, 'port': parts.port, 'password': parts.userinfo, 'udp': True}
    network = params.get('type', 'tcp')
    if network != 'tcp':
        _transport(proxy, params, network)
    _tls_params(proxy, params, 'sni')
    return proxy


def parse_hysteria2(link):
    parts = split_link(link)
    params = parts.params
    proxy = {'name': parts.name or _default_name('hysteria2', parts.host, parts.port), 'type': 'hysteria2',
             'server': parts.host, 'port': parts.port, 'password': parts.userinfo or params.get('auth', '')}
    if params.get('mport'):
        proxy['ports'] = params['mport']
    if params.get('sni'):
        proxy['sni'] = params['sni']
    if 'insecure' in params:
        proxy['skip-cert-verify'] = _flag(params['insecure'])
    if params.get('obfs'):
        proxy['obfs'] = params['obfs']
        proxy['obfs-password'] = params.get('obfs-password', '')
    if params.get('alpn'):
        proxy['alpn'] = [item for item in params['alpn'].split(',') if item]
    proxy['udp'] = True
    return proxy


def parse_tuic(link):
    parts = split_link(link)
    uuid, _, password = parts.userinfo.partition(':')
    if not uuid or not password:
        raise ValueError(tr('缺少 UUID 或密码'))
    params = parts.params
    proxy = {'name': parts.name or _default_name('tuic', parts.host, parts.port), 'type': 'tuic',
             'server': parts.host, 'port': parts.port, 'uuid': uuid, 'password': password}
    if params.get('sni'):
        proxy['sni'] = params['sni']
    if 'allow_insecure' in params or 'insecure' in params:
        proxy['skip-cert-verify'] = _flag(params.get('allow_insecure') or params.get('insecure'))
    if params.get('alpn'):
        proxy['alpn'] = [item for item in params['alpn'].split(',') if item]
    if params.get('congestion_control'):
        proxy['congestion-controller'] = params['congestion_control']
    proxy['udp-relay-mode'] = params.get('udp_relay_mode') or 'native'
    if 'disable_sni' in params:
        proxy['disable-sni'] = _flag(params['disable_sni'])
    proxy['udp'] = True
    return proxy


def parse_anytls(link):
    parts = split_link(link)
    if not parts.userinfo:
        raise ValueError(tr('缺少密码'))
    params = parts.params
    proxy = {'name': parts.name or _default_name('anytls', parts.host, parts.port), 'type': 'anytls',
             'server': parts.host, 'port': parts.port, 'password': parts.userinfo, 'udp': True}
    sni = params.get('sni') or params.get('peer')
    if sni:
        proxy['sni'] = sni
    if 'insecure' in params:
        proxy['skip-cert-verify'] = _flag(params['insecure'])
    if params.get('fp'):
        proxy['client-fingerprint'] = params['fp']
    return proxy


def parse_socks(link):
    parts = split_link(link)
    proxy = {'name': parts.name or _default_name('socks5', parts.host, parts.port), 'type': 'socks5',
             'server': parts.host, 'port': parts.port}
    userinfo = parts.userinfo
    if userinfo and ':' not in userinfo:
        try:
            userinfo = b64decode(userinfo)
        except ValueError:
            pass
    if userinfo:
        username, _, password = userinfo.partition(':')
        proxy['username'] = username
        proxy['password'] = password
    proxy['udp'] = True
    return proxy


def parse_http(link):
    parts = split_link(link)
    proxy = {'name': parts.name or _default_name('http', parts.host, parts.port), 'type': 'http',
             'server': parts.host, 'port': parts.port}
    if parts.userinfo:
        username, _, password = parts.userinfo.partition(':')
        proxy['username'] = username
        proxy['password'] = password
    if parts.scheme == 'https':
        proxy['tls'] = True
        if parts.params.get('sni'):
            proxy['sni'] = parts.params['sni']
    return proxy


PARSERS = {
    'ss': parse_ss,
    'vmess': parse_vmess,
    'vless': parse_vless,
    'trojan': parse_trojan,
    'hysteria2': parse_hysteria2,
    'hy2': parse_hysteria2,
    'tuic': parse_tuic,
    'anytls': parse_anytls,
    'socks': parse_socks,
    'socks5': parse_socks,
    'socks5h': parse_socks,
    'http': parse_http,
    'https': parse_http,
}


def parse_link(link):
    """解析一个分享链接

    Raises:
        ValueError: 不支持的链接或格式不正确
    """
    scheme = link.strip().partition('://')[0].lower()
    parser = PARSERS.get(scheme)
    if not parser:
        raise ValueError(tr('不支持的链接类型 {scheme}://').format(scheme=scheme))
    return parser(link.strip())


# ============================= 订阅内容 =============================

@dataclass
class ImportResult:
    proxies: list = field(default_factory=list)
    errors: list = field(default_factory=list)   # [说明, ...]


def _yaml_proxies(text):
    """含 proxies 的 YAML 或 proxy 列表; 不是这种格式时返回 None"""
    try:
        data = yamlio.to_plain(yamlio.loads(text))
    except ConfigError:
        return None
    if isinstance(data, dict) and isinstance(data.get('proxies'), list):
        data = data['proxies']
    elif isinstance(data, dict) and 'type' in data and 'name' in data:
        data = [data]
    if isinstance(data, list) and data and all(isinstance(item, dict) for item in data):
        return data
    return None


def import_text(text):
    """解析粘贴的内容或订阅内容(YAML / 链接列表 / base64 编码的链接列表)"""
    text = text.strip()
    result = ImportResult()
    if not text:
        return result
    if '://' not in text:
        proxies = _yaml_proxies(text)
        if proxies is not None:
            result.proxies = proxies
            return result
        try:
            text = b64decode(text)
        except ValueError:
            result.errors.append(tr('无法识别的内容: 不是 YAML、分享链接或 base64 编码的订阅'))
            return result
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        try:
            result.proxies.append(parse_link(line))
        except ValueError as e:
            result.errors.append(tr('第 {number} 行: {e}').format(number=number, e=e))
    return result


def unique_name(name, taken):
    """name 已被使用时加上序号: name 2, name 3, ..."""
    if name not in taken:
        return name
    index = 2
    while f"{name} {index}" in taken:
        index += 1
    return f"{name} {index}"
