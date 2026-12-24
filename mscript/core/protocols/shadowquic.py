"""ShadowQUIC: QUIC + JLS, 无需证书, 未通过认证的连接被转发给真实的 HTTP/3 网站"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, transport as tp
from ..security import split_target
from .base import ClientArtifacts, Protocol, credential_error

DEFAULT_TARGET = "www.cloudflare.com"
DEFAULT_USERNAME = "user1"
CONGESTION_LABELS = {
    'bbr': tr('bbr (推荐)'),
    'cubic': 'cubic',
    'new_reno': 'new_reno',
}


class ShadowQuic(Protocol):
    key = 'shadowquic'
    name = 'ShadowQUIC'
    description = tr('ShadowQUIC 协议 - QUIC + JLS 伪装, 无需证书')
    listener_name = 'shadowquic-in-1'
    listener_type = 'shadowquic'
    form_options = {'username': 'username', 'password': 'password', 'congestion_controller': 'congestion_controller', 'bbr_profile': 'bbr_profile'}
    user_option, secret_option = 'username', 'password'

    def make_options(self, port, target=DEFAULT_TARGET, username=None, password=None,
                     congestion_controller='bbr', bbr_profile=None, name=None):
        """target: 伪装网站(必须支持 HTTP/3), 可带端口"""
        host, upstream = split_target(target or DEFAULT_TARGET)
        opts = {
            'host': host,
            'upstream': upstream,
            'port': port,
            'username': username or DEFAULT_USERNAME,
            'password': password or gen.random_uuid(),
            'congestion_controller': congestion_controller,
            'bbr_profile': tp.normalize_bbr_profile(bbr_profile) if congestion_controller == 'bbr' else None,
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        return [
            forms.Field('target', tr('伪装网站'), default=DEFAULT_TARGET, required=True,
                        help=tr('未通过认证的连接被转发到这个网站, 必须支持 HTTP/3 (QUIC); 可带端口'),
                        check=lambda v, values, ctx: forms.target_error(v)),
            forms.Field('username', tr('用户名'), default=DEFAULT_USERNAME, required=True),
            forms.secret_field('password', tr('密码')),
            forms.Field('congestion_controller', tr('拥塞控制'), 'select', default='bbr',
                        choices=list(CONGESTION_LABELS.items())),
            forms.bbr_profile_field(visible=lambda values: values.get('congestion_controller') == 'bbr'),
        ]

    def form_values(self, opts):
        return dict(super().form_values(opts), target=forms.target_text(opts['upstream']))

    def options_from_form(self, values, keys):
        return self.make_options(self.form_port(values), target=forms.text(values, 'target', DEFAULT_TARGET),
                                 username=forms.text(values, 'username') or None,
                                 password=forms.text(values, 'password') or None,
                                 congestion_controller=values.get('congestion_controller') or 'bbr',
                                 bbr_profile=values.get('bbr_profile'), name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        for key, label in (('host', tr('伪装网站域名')), ('username', tr('用户名')), ('password', tr('密码'))):
            error = credential_error(opts.get(key), label)
            if error:
                errors.append(error)
        if opts.get('congestion_controller') not in CONGESTION_LABELS:
            errors.append(tr('拥塞控制算法无效'))
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'shadowquic',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': opts['username'],
                    'password': opts['password']
                }
            ],
            'jls-upstream': {
                'addr': opts['upstream']
            },
            'alpn': ['h3'],
            'congestion-controller': opts['congestion_controller'],
        }
        if opts['bbr_profile']:
            listener['bbr-profile'] = opts['bbr_profile']
        return listener

    def build_client(self, opts, public_ip):
        proxy = {
            'name': f"ShadowQUIC|{opts['host']}",
            'type': 'shadowquic',
            'server': public_ip,
            'port': opts['port'],
            'username': opts['username'],
            'password': opts['password'],
            'sni': opts['host'],
            'alpn': ['h3'],
            'congestion-controller': opts['congestion_controller'],
            'udp': True,
        }
        notes = [tr('ShadowQUIC 始终启用 JLS, 客户端无需额外配置 jls-opts')]
        return ClientArtifacts("ShadowQUIC", [proxy], notes=notes, firewall=('udp',))

    def summary(self, opts):
        return {
            tr('伪装目标'): opts['upstream'],
            tr('端口'): opts['port'],
            tr('用户名'): opts['username'],
            tr('密码'): opts['password'],
            tr('拥塞控制'): opts['congestion_controller'] + (f" ({opts['bbr_profile']})" if opts['bbr_profile'] else ""),
        }
