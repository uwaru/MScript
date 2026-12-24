"""端口转发(tunnels): 把本机端口的流量转发到固定的地址, 可以经过某条线路

配置中有两种写法, 编辑时保持原来的写法:
    "tcp/udp,127.0.0.1:6553,8.8.8.8:53,线路"
    {network: [tcp, udp], address: 127.0.0.1:6553, target: 8.8.8.8:53, proxy: 线路}
"""

from __future__ import annotations

from mscript.i18n import tr

from . import yamlio
from .forms import Field
from .ports import port_ranges

NETWORKS = (('tcp', "TCP"), ('udp', "UDP"))


def parse(entry):
    """两种写法 → {network, address, target, proxy}"""
    entry = yamlio.to_plain(entry)
    if isinstance(entry, dict):
        network = entry.get('network') or ['tcp', 'udp']
        return {'network': [network] if isinstance(network, str) else list(network), 'address': str(entry.get('address') or ''),
                'target': str(entry.get('target') or ''), 'proxy': str(entry.get('proxy') or '')}
    parts = [part.strip() for part in str(entry).split(',')] + [''] * 4
    return {'network': [name for name in parts[0].split('/') if name], 'address': parts[1], 'target': parts[2], 'proxy': parts[3]}


def dump(values, original=None):
    """{network, address, target, proxy} → 配置中的写法; 没有改动时返回原来的内容"""
    if original is not None and parse(original) == values:
        return original
    if isinstance(original, str):
        return ",".join(filter(None, ["/".join(values['network']), values['address'], values['target'], values['proxy']]))
    entry = {**(yamlio.to_plain(original) if isinstance(original, dict) else {}), **values}
    if not values['proxy']:
        del entry['proxy']
    return entry


def proxy_of(entry):
    return parse(entry)['proxy']


def with_proxy(entry, name):
    return yamlio.to_yaml_data(dump(dict(parse(entry), proxy=name or ''), entry))


def address_error(value):
    host, _, port = str(value).rpartition(':')
    if not host or len(port_ranges(port)) != 1 or '-' in port:
        return tr('写成 地址:端口, 如 127.0.0.1:6553')
    return None


def form_fields(targets):
    """
    Args:
        targets: 可以选的出站名称
    """
    check = lambda value, values, ctx: address_error(value)
    return [
        Field('network', tr('协议'), 'multi', default=['tcp', 'udp'], choices=NETWORKS, required=True, section=tr('端口转发')),
        Field('address', tr('监听地址'), required=True, section=tr('端口转发'), placeholder="127.0.0.1:6553", check=check,
              help=tr('这台服务器上的地址和端口。只给本机用写 127.0.0.1, 给别的设备用写 0.0.0.0。')),
        Field('target', tr('转发到'), required=True, section=tr('端口转发'), placeholder="example.com:443", check=check),
        Field('proxy', tr('经过哪条线路'), 'select', default='', section=tr('端口转发'),
              choices=[('', tr('按规则决定'))] + [(name, name) for name in [*targets, 'DIRECT']]),
    ]
