"""TUIC V5: 基于 QUIC, 可选 ECH 和 bbr-profile"""

from __future__ import annotations

from mscript.i18n import tr

from urllib.parse import quote

from .. import forms, gen, security, transport as tp, validators
from ..share import build_uri
from .base import ClientArtifacts, Protocol, credential_error

CONGESTION_LABELS = {
    'bbr': tr('bbr (推荐) - 适合大部分场景'),
    'cubic': tr('cubic - 传统算法'),
    'new_reno': tr('new_reno - 保守算法'),
}


class Tuic(Protocol):
    key = 'tuic'
    name = 'TUIC V5'
    description = tr('TUIC V5 协议 - 基于 QUIC 的高性能代理')
    listener_name = 'tuicv5-in'
    listener_type = 'tuic'
    form_options = {'uuid': 'uuid', 'password': 'password', 'congestion_controller': 'congestion_controller', 'bbr_profile': 'bbr_profile'}
    user_option, secret_option = 'uuid', 'password'
    security_modes = ('tls',)

    def make_options(self, security, port, uuid=None, password=None, congestion_controller='bbr',
                     bbr_profile=None, name=None):
        """mihomo 的 TUIC 用户名必须是标准 UUID; bbr-profile 只在 bbr 下生效"""
        opts = {
            'security': security,
            'port': port,
            'uuid': uuid or gen.random_uuid(),
            'password': password or gen.random_uuid(),
            'congestion_controller': congestion_controller,
            'bbr_profile': tp.normalize_bbr_profile(bbr_profile) if congestion_controller == 'bbr' else None,
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        return [
            forms.Field('uuid', 'UUID', placeholder=forms.RANDOM_PLACEHOLDER, help=tr('必须是标准 UUID 格式'),
                        check=lambda v, values, ctx: validators.uuid_error(v)),
            forms.secret_field('password', tr('密码')),
            forms.Field('congestion_controller', tr('拥塞控制'), 'select', default='bbr',
                        choices=list(CONGESTION_LABELS.items())),
            forms.bbr_profile_field(visible=lambda values: values.get('congestion_controller') == 'bbr'),
        ]

    def options_from_form(self, values, keys):
        sec = forms.build_security(self, values, keys)
        return self.make_options(sec, self.form_port(values), uuid=forms.text(values, 'uuid') or None,
                                 password=forms.text(values, 'password') or None,
                                 congestion_controller=values.get('congestion_controller') or 'bbr',
                                 bbr_profile=values.get('bbr_profile'), name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        error = validators.uuid_error(opts.get('uuid') or '')
        if error:
            errors.append(error)
        error = credential_error(opts.get('password'), tr('密码'))
        if error:
            errors.append(error)
        if opts.get('congestion_controller') not in CONGESTION_LABELS:
            errors.append(tr('拥塞控制算法无效'))
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'tuic',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': {
                opts['uuid']: opts['password']
            },
            **security.listener_fields(opts['security']),
            'congestion-controller': opts['congestion_controller'],
            'max-idle-time': 15000,
            'authentication-timeout': 1000,
            'alpn': ['h3'],
            'max-udp-relay-packet-size': 1500
        }
        if opts['bbr_profile']:
            listener['bbr-profile'] = opts['bbr_profile']
        return listener

    def build_client(self, opts, public_ip):
        sec = opts['security']
        domain = sec['domain']
        name = f"{domain}|TUIC-V5"

        proxy = {
            'name': name,
            'type': 'tuic',
            'server': security.client_server(sec, public_ip),
            'port': opts['port'],
            'uuid': opts['uuid'],
            'password': opts['password'],
            **security.client_fields(sec, sni_key='sni', tls_flag=False, fingerprint=False),
            'alpn': ['h3'],
            'congestion-controller': opts['congestion_controller'],
            'udp-relay-mode': 'native',
            'udp': True,
            'disable-sni': False,
        }

        params = {
            'sni': domain,
            'alpn': 'h3',
            'congestion_control': opts['congestion_controller'],
            'allow_insecure': '1' if sec['use_self_signed'] else '0',
        }
        userinfo = f"{quote(opts['uuid'], safe='')}:{quote(opts['password'], safe='')}"
        uris = [build_uri('tuic', userinfo, proxy['server'], opts['port'], params, name)]

        notes = [note for note in (security.self_signed_warning(sec), security.ech_note(sec)) if note]
        # TUIC 主要使用 UDP, 同时开放 TCP 以防万一
        return ClientArtifacts("TUIC V5", [proxy], uris, notes=notes, firewall=('tcp', 'udp'))

    def summary(self, opts):
        result = security.summary(opts['security'])
        result.update({
            tr('端口'): opts['port'],
            "UUID": opts['uuid'],
            tr('密码'): opts['password'],
            tr('拥塞控制'): opts['congestion_controller'] + (f" ({opts['bbr_profile']})" if opts['bbr_profile'] else ""),
        })
        return result
