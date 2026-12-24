"""Mieru: 简单轻量的代理协议, 可选 traffic-pattern 和强制 user hint"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, validators
from .base import ClientArtifacts, Protocol, credential_error

TRANSPORTS = {'TCP': 'TCP', 'UDP': tr('UDP (推荐)')}
MULTIPLEXING_LEVELS = {
    'MULTIPLEXING_OFF': tr('关闭'),
    'MULTIPLEXING_LOW': tr('低'),
    'MULTIPLEXING_MIDDLE': tr('中'),
    'MULTIPLEXING_HIGH': tr('高'),
}
DEFAULT_USERNAME = 'user1'
DEFAULT_MULTIPLEXING = 'MULTIPLEXING_LOW'


class Mieru(Protocol):
    key = 'mieru'
    name = 'Mieru'
    description = tr('Mieru 协议 - 简单轻量的代理协议')
    listener_name = 'mieru-in-1'
    listener_type = 'mieru'
    form_options = {'mieru_transport': 'transport', 'username': 'username', 'password': 'password', 'traffic_pattern': 'traffic_pattern',
                    'user_hint_mandatory': 'user_hint_mandatory', 'multiplexing': 'multiplexing'}
    user_option, secret_option = 'username', 'password'

    def make_options(self, transport, port, username=None, password=None, traffic_pattern=None,
                     user_hint_mandatory=False, multiplexing=DEFAULT_MULTIPLEXING, name=None):
        """transport: 'TCP' / 'UDP'; traffic_pattern 为 base64 字符串, 服务端与客户端需一致"""
        opts = {
            'transport': transport,
            'port': port,
            'username': username or DEFAULT_USERNAME,
            'password': password or gen.random_uuid(),
            'traffic_pattern': (traffic_pattern or '').strip() or None,
            'user_hint_mandatory': bool(user_hint_mandatory),
            'multiplexing': multiplexing,
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def port_transports(self, values):
        return ((values.get('mieru_transport') or 'UDP').lower(),)

    def extra_fields(self):
        return [
            forms.Field('mieru_transport', tr('传输协议'), 'select', default='UDP', choices=list(TRANSPORTS.items())),
            forms.Field('username', tr('用户名'), default=DEFAULT_USERNAME, required=True),
            forms.secret_field('password', tr('密码')),
            forms.Field('traffic_pattern', 'traffic-pattern', placeholder=tr('留空不使用'),
                        help=tr('调整流量特征的 base64 字符串, 服务端与客户端需相同'),
                        check=lambda v, values, ctx: validators.base64_error(v)),
            forms.Field('user_hint_mandatory', tr('拒绝不发送 user hint 的客户端'), 'bool', default=False,
                        help=tr('user-hint-is-mandatory, 需要较新的客户端')),
            forms.Field('multiplexing', tr('客户端多路复用级别'), 'select', default=DEFAULT_MULTIPLEXING,
                        choices=list(MULTIPLEXING_LEVELS.items())),
        ]

    def options_from_form(self, values, keys):
        return self.make_options(values['mieru_transport'], self.form_port(values),
                                 username=forms.text(values, 'username') or None,
                                 password=forms.text(values, 'password') or None,
                                 traffic_pattern=forms.text(values, 'traffic_pattern') or None,
                                 user_hint_mandatory=bool(values.get('user_hint_mandatory')),
                                 multiplexing=values.get('multiplexing') or DEFAULT_MULTIPLEXING,
                                 name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        if opts.get('transport') not in TRANSPORTS:
            errors.append(tr('传输协议只能是 TCP 或 UDP'))
        for key, label in (('username', tr('用户名')), ('password', tr('密码'))):
            error = credential_error(opts.get(key), label)
            if error:
                errors.append(error)
        if opts.get('traffic_pattern'):
            error = validators.base64_error(opts['traffic_pattern'])
            if error:
                errors.append(error)
        if opts.get('multiplexing') not in MULTIPLEXING_LEVELS:
            errors.append(tr('客户端多路复用级别无效'))
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'mieru',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'transport': opts['transport'],
            'users': {
                opts['username']: opts['password']
            }
        }
        if opts['traffic_pattern']:
            listener['traffic-pattern'] = opts['traffic_pattern']
        if opts['user_hint_mandatory']:
            listener['user-hint-is-mandatory'] = True
        return listener

    def build_client(self, opts, public_ip):
        transport = opts['transport']
        proxy = {
            'name': f"Mieru|{transport}|{public_ip}",
            'server': public_ip,
            'type': 'mieru',
            'port': opts['port'],
            'transport': transport,
            'username': opts['username'],
            'password': opts['password'],
            'multiplexing': opts['multiplexing'],
            'udp': True,
        }
        if opts['traffic_pattern']:
            proxy['traffic-pattern'] = opts['traffic_pattern']
        notes = [tr('Mieru 协议不支持分享链接, 请在客户端手动添加节点配置')]
        return ClientArtifacts("Mieru", [proxy], notes=notes, firewall=(transport.lower(),))

    def summary(self, opts):
        return {
            tr('传输协议'): opts['transport'],
            tr('端口'): opts['port'],
            tr('用户名'): opts['username'],
            tr('密码'): opts['password'],
            "traffic-pattern": opts['traffic_pattern'] or tr('未使用'),
            tr('强制 user hint'): tr('是') if opts['user_hint_mandatory'] else tr('否'),
            tr('客户端多路复用'): opts['multiplexing'],
        }
