"""出站代理(proxies)的校验和说明"""

from __future__ import annotations

from mscript.i18n import tr

from .rules import BUILTIN_TARGETS

PROXY_TYPES = ('direct', 'dns', 'http', 'socks5', 'ss', 'ssr', 'snell', 'vmess', 'vless', 'trojan', 'anytls',
               'mieru', 'sudoku', 'hysteria', 'hysteria2', 'tuic', 'wireguard', 'ssh', 'shadowquic',
               'trusttunnel', 'masque', 'openvpn', 'gost-relay', 'tailscale', 'zerotier', 'easytier', 'rematch',
               'reject')
SERVERLESS_TYPES = ('direct', 'dns', 'reject', 'rematch', 'tailscale', 'zerotier', 'easytier')
PORT_ALTERNATIVES = ('ports', 'port-range', 'realm-opts')     # 有其中一项时可以不写 port


def name_error(name, taken=(), current=None):
    """代理名称: 不能与内置出站、其它代理或代理组同名"""
    if not str(name or '').strip():
        return tr('缺少名称(name)')
    if name in BUILTIN_TARGETS or name == 'GLOBAL':
        return tr('{name} 是内置出站, 不能作为代理名称').format(name=name)
    if name in taken and name != current:
        return tr('名称 {name} 已被其它代理或代理组使用').format(name=name)
    if ',' in name:
        return tr('名称中不能有逗号(规则用逗号分隔)')
    return None


def proxy_errors(proxy, taken=()):
    """检查一个 proxy 条目, 返回错误说明列表

    Args:
        taken: 已被其它代理或代理组使用的名称
    """
    if not isinstance(proxy, dict):
        return [tr('代理需要是一个映射(键: 值)')]
    errors = []
    error = name_error(proxy.get('name') if isinstance(proxy.get('name'), str) else '', taken)
    if error:
        errors.append(error)
    proxy_type = proxy.get('type')
    if proxy_type not in PROXY_TYPES:
        errors.append(tr('不支持的类型 {proxy_type}(可用: {v0})').format(proxy_type=proxy_type, v0=', '.join(PROXY_TYPES)))
    elif proxy_type not in SERVERLESS_TYPES and not (proxy_type == 'wireguard' and proxy.get('peers')):
        if not proxy.get('server'):
            errors.append(tr('缺少服务器地址(server)'))
        port = str(proxy.get('port'))
        if not (port.isdigit() and 0 < int(port) < 65536) and not any(proxy.get(key) for key in PORT_ALTERNATIVES):
            errors.append(tr('端口(port)需要是 1-65535 的整数'))
    for key, value in proxy.items():
        if isinstance(value, str) and value.startswith('<') and value.endswith('>'):
            errors.append(tr('{key} 还没有填写').format(key=key))
    return errors


def describe(proxy):
    """表格中显示的地址"""
    if proxy.get('server'):
        return f"{proxy.get('server')}:{proxy.get('port', proxy.get('ports', ''))}"
    return ''
