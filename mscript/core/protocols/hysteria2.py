"""Hysteria2: 专为不稳定网络优化, 可选 Salamander 混淆、HTTP/3 伪装站、ECH 和 bbr-profile"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, security, transport as tp, validators
from ..share import build_uri
from .base import ClientArtifacts, Protocol, credential_error

MASQUERADE_LABELS = {
    'none': tr('不伪装 (返回 404 Not Found)'),
    'proxy': tr('反向代理一个网站 (如 https://www.bing.com)'),
    'file': tr('本地静态文件目录 (如 /var/www)'),
}
DEFAULT_MASQUERADE_DIR = "/var/www"
DEFAULT_BANDWIDTH = 1000
OBFS_TYPE = 'salamander'


def masquerade_value(kind, value=None):
    """HTTP/3 伪装(masquerade)字段的值

    Args:
        kind: 'none' / 'proxy'(value 为网址) / 'file'(value 为目录, 留空使用 /var/www)
    """
    if kind == 'proxy':
        return (value or '').strip()
    if kind == 'file':
        path = (value or '').strip() or DEFAULT_MASQUERADE_DIR
        return f"file://{path}" if path.startswith('/') else path
    return ""


class Hysteria2(Protocol):
    key = 'hysteria2'
    name = 'Hysteria2'
    description = tr('Hysteria2 协议 - 专为不稳定网络优化')
    listener_name = 'hy2-in'
    listener_type = 'hysteria2'
    form_options = {'username': 'username', 'password': 'password', 'up_mbps': 'up_mbps', 'down_mbps': 'down_mbps',
                    'ignore_client_bandwidth': 'ignore_client_bandwidth', 'bbr_profile': 'bbr_profile', 'obfs_password': 'obfs_password'}
    user_option, secret_option = 'username', 'password'
    security_modes = ('tls',)

    def make_options(self, security, port, username=None, password=None, up_mbps=DEFAULT_BANDWIDTH,
                     down_mbps=DEFAULT_BANDWIDTH, ignore_client_bandwidth=False, bbr_profile=None,
                     obfs=False, obfs_password=None, masquerade='', name=None):
        """up/down 为服务器视角的带宽(Mbps); 启用 QUIC 混淆后不能再使用 HTTP/3 伪装

        Args:
            masquerade: masquerade 字段的值, 可用 masquerade_value() 构造
        """
        opts = {
            'security': security,
            'port': port,
            'username': username or gen.random_uuid(),
            'password': password or gen.random_uuid(),
            'up_mbps': int(up_mbps),
            'down_mbps': int(down_mbps),
            'ignore_client_bandwidth': bool(ignore_client_bandwidth),
            'bbr_profile': tp.normalize_bbr_profile(bbr_profile),
            'obfs_type': OBFS_TYPE if obfs else None,
            'obfs_password': (obfs_password or gen.random_uuid()) if obfs else None,
            'masquerade': "" if obfs else (masquerade or ""),
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        def obfs_on(values):
            return bool(values.get('obfs'))

        def kind(values):
            return values.get('masquerade_kind')

        return [
            forms.secret_field('username', tr('用户名')),
            forms.secret_field('password', tr('密码')),
            forms.Field('up_mbps', tr('服务器上行带宽 (Mbps)'), 'int', default=DEFAULT_BANDWIDTH, check=forms.min_one,
                        help=tr('按服务器实际带宽填写')),
            forms.Field('down_mbps', tr('服务器下行带宽 (Mbps)'), 'int', default=DEFAULT_BANDWIDTH, check=forms.min_one),
            forms.Field('ignore_client_bandwidth', tr('忽略客户端带宽'), 'bool', default=False,
                        help=tr('ignore-client-bandwidth: 不按客户端设置的带宽发送, 始终使用 BBR')),
            forms.bbr_profile_field(),
            forms.Field('obfs', tr('QUIC 混淆 (Salamander)'), 'bool', default=False,
                        help=tr('启用后不能使用 HTTP/3 伪装')),
            forms.Field('obfs_password', tr('混淆密码'), placeholder=forms.RANDOM_PLACEHOLDER, visible=obfs_on),
            forms.Field('masquerade_kind', tr('HTTP/3 伪装'), 'select', default='none',
                        choices=list(MASQUERADE_LABELS.items()), visible=lambda values: not obfs_on(values),
                        help=tr('浏览器等普通客户端访问时看到的内容')),
            forms.Field('masquerade_url', tr('伪装网址'), required=True, placeholder="https://www.bing.com",
                        visible=lambda values: not obfs_on(values) and kind(values) == 'proxy',
                        check=lambda v, values, ctx: validators.http_url_error(v)),
            forms.Field('masquerade_dir', tr('静态文件目录'), default=DEFAULT_MASQUERADE_DIR, required=True,
                        visible=lambda values: not obfs_on(values) and kind(values) == 'file'),
        ]

    def form_values(self, opts):
        masquerade = opts.get('masquerade') or ''
        kind = 'none' if not masquerade else 'proxy' if '://' in masquerade and not masquerade.startswith('file://') else 'file'
        values = dict(super().form_values(opts), obfs=bool(opts.get('obfs_type')), masquerade_kind=kind)
        if kind != 'none':
            values['masquerade_url' if kind == 'proxy' else 'masquerade_dir'] = masquerade.removeprefix('file://')
        return values

    def options_from_form(self, values, keys):
        sec = forms.build_security(self, values, keys)
        obfs = bool(values.get('obfs'))
        masquerade = ""
        if not obfs:
            kind = values.get('masquerade_kind') or 'none'
            value = forms.text(values, 'masquerade_url' if kind == 'proxy' else 'masquerade_dir')
            masquerade = masquerade_value(kind, value)
        return self.make_options(sec, self.form_port(values), username=forms.text(values, 'username') or None,
                                 password=forms.text(values, 'password') or None,
                                 up_mbps=forms.parse_int(values['up_mbps']),
                                 down_mbps=forms.parse_int(values['down_mbps']),
                                 ignore_client_bandwidth=bool(values.get('ignore_client_bandwidth')),
                                 bbr_profile=values.get('bbr_profile'), obfs=obfs,
                                 obfs_password=forms.text(values, 'obfs_password') or None,
                                 masquerade=masquerade, name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        for key, label in (('username', tr('用户名')), ('password', tr('密码'))):
            error = credential_error(opts.get(key), label)
            if error:
                errors.append(error)
        for key, label in (('up_mbps', tr('上行带宽')), ('down_mbps', tr('下行带宽'))):
            error = validators.int_range_error(opts.get(key), minimum=1)
            if error:
                errors.append(f"{label}: {error}")
        masquerade = opts.get('masquerade') or ''
        if masquerade and not masquerade.startswith('file://') and '://' in masquerade:
            error = validators.http_url_error(masquerade)
            if error:
                errors.append(error)
        if opts.get('obfs_type') and masquerade:
            errors.append(tr('启用 QUIC 混淆后不能使用 HTTP/3 伪装'))
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'hysteria2',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': {
                opts['username']: opts['password']
            },
            'up': opts['up_mbps'],
            'down': opts['down_mbps'],
            'ignore-client-bandwidth': opts['ignore_client_bandwidth'],
            'masquerade': opts['masquerade'],
            'alpn': ['h3'],
            **security.listener_fields(opts['security'])
        }
        if opts['bbr_profile']:
            listener['bbr-profile'] = opts['bbr_profile']

        if opts['obfs_type'] and opts['obfs_password']:
            listener['obfs'] = opts['obfs_type']
            listener['obfs-password'] = opts['obfs_password']
        return listener

    def build_client(self, opts, public_ip):
        sec = opts['security']
        domain = sec['domain']
        name = f"{domain}|Hysteria2"

        proxy = {
            'name': name,
            'type': 'hysteria2',
            'server': security.client_server(sec, public_ip),
            'port': opts['port'],
            'password': opts['password'],
            **security.client_fields(sec, sni_key='sni', tls_flag=False, fingerprint=False),
            'alpn': ['h3'],
        }
        if opts['obfs_type'] and opts['obfs_password']:
            proxy['obfs'] = opts['obfs_type']
            proxy['obfs-password'] = opts['obfs_password']
        # 客户端带宽是客户端视角: 客户端上行 = 服务器下行
        proxy['up'] = opts['down_mbps']
        proxy['down'] = opts['up_mbps']
        proxy['udp'] = True

        params = {
            'sni': domain,
            'insecure': '1' if sec['use_self_signed'] else '0',
        }
        if opts['obfs_type'] and opts['obfs_password']:
            params['obfs'] = opts['obfs_type']
            params['obfs-password'] = opts['obfs_password']
        uris = [build_uri('hysteria2', opts['password'], proxy['server'], opts['port'], params, name)]

        notes = [note for note in (security.self_signed_warning(sec), security.ech_note(sec)) if note]
        notes.append(tr('客户端配置中的 up/down 是客户端视角(客户端上行 = 服务器下行), 建议设置为实际带宽的 80-90%'))
        # Hysteria2 主要使用 UDP, 同时开放 TCP 以防万一
        return ClientArtifacts("Hysteria2", [proxy], uris, notes=notes, firewall=('tcp', 'udp'))

    def summary(self, opts):
        result = security.summary(opts['security'])
        result.update({
            tr('端口'): opts['port'],
            tr('用户名'): opts['username'],
            tr('密码'): opts['password'],
            tr('上行带宽'): f"{opts['up_mbps']} Mbps",
            tr('下行带宽'): f"{opts['down_mbps']} Mbps",
            tr('忽略客户端带宽'): tr('是') if opts['ignore_client_bandwidth'] else tr('否'),
            tr('BBR 激进程度'): opts['bbr_profile'] or "standard",
            tr('QUIC 混淆'): (tr('已启用 ({v0}), 密码 {v1}').format(v0=opts['obfs_type'], v1=opts['obfs_password'])
                        if opts['obfs_type'] else tr('未启用')),
            tr('HTTP/3 伪装'): opts['masquerade'] or tr('未启用 (返回 404)'),
        })
        return result
