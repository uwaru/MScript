"""TrustTunnel: HTTP/2 (TCP) + 可选 HTTP/3 (UDP), 需要证书, 可选 ECH"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, security, transport as tp
from .base import ClientArtifacts, Protocol, credential_error

H3_CHOICES = (
    (True, tr('HTTP/2 + HTTP/3 (TCP + UDP, 推荐)')),
    (False, tr('仅 HTTP/2 (TCP)')),
)

DEFAULT_USERNAME = "user1"


class TrustTunnel(Protocol):
    key = 'trusttunnel'
    name = 'TrustTunnel'
    description = tr('TrustTunnel 协议 - HTTP/2 + HTTP/3, 需要证书')
    listener_name = 'trusttunnel-in-1'
    listener_type = 'trusttunnel'
    form_options = {'username': 'username', 'password': 'password', 'bbr_profile': 'bbr_profile'}
    user_option, secret_option = 'username', 'password'
    security_modes = ('tls',)

    def make_options(self, security, port, enable_h3=True, username=None, password=None, bbr_profile=None,
                     name=None):
        """enable_h3: 同时监听 HTTP/3 (UDP); bbr-profile 只用于 HTTP/3"""
        opts = {
            'security': security,
            'network': ['tcp', 'udp'] if enable_h3 else ['tcp'],
            'port': port,
            'username': username or DEFAULT_USERNAME,
            'password': password or gen.random_uuid(),
            'bbr_profile': tp.normalize_bbr_profile(bbr_profile) if enable_h3 else None,
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def port_transports(self, values):
        return ('tcp', 'udp') if values.get('enable_h3', True) else ('tcp',)

    def extra_fields(self):
        return [
            forms.Field('enable_h3', tr('传输方式'), 'select', default=True, choices=list(H3_CHOICES)),
            forms.Field('username', tr('用户名'), default=DEFAULT_USERNAME, required=True),
            forms.secret_field('password', tr('密码')),
            forms.bbr_profile_field(visible=lambda values: bool(values.get('enable_h3', True))),
        ]

    def form_values(self, opts):
        return dict(super().form_values(opts), enable_h3='udp' in opts['network'])

    def options_from_form(self, values, keys):
        sec = forms.build_security(self, values, keys)
        return self.make_options(sec, self.form_port(values), enable_h3=bool(values.get('enable_h3', True)),
                                 username=forms.text(values, 'username') or None,
                                 password=forms.text(values, 'password') or None,
                                 bbr_profile=values.get('bbr_profile'), name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        for key, label in (('username', tr('用户名')), ('password', tr('密码'))):
            error = credential_error(opts.get(key), label)
            if error:
                errors.append(error)
        if opts.get('network') not in (['tcp', 'udp'], ['tcp']):
            errors.append(tr('传输方式无效'))
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'trusttunnel',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': opts['username'],
                    'password': opts['password']
                }
            ],
            **security.listener_fields(opts['security']),
            'network': list(opts['network']),
            'congestion-controller': 'bbr',
        }
        if opts['bbr_profile']:
            listener['bbr-profile'] = opts['bbr_profile']
        return listener

    def build_client(self, opts, public_ip):
        sec = opts['security']
        domain = sec['domain']
        enable_h3 = 'udp' in opts['network']
        proxy = {
            'name': f"TrustTunnel|{domain}",
            'type': 'trusttunnel',
            'server': security.client_server(sec, public_ip),
            'port': opts['port'],
            'username': opts['username'],
            'password': opts['password'],
            'health-check': True,
            'udp': True,
            **security.client_fields(sec, sni_key='sni', tls_flag=False),
        }
        if enable_h3:
            proxy['quic'] = True
            proxy['congestion-controller'] = 'bbr'
        notes = [note for note in (security.self_signed_warning(sec), security.ech_note(sec)) if note]
        return ClientArtifacts("TrustTunnel", [proxy], notes=notes, firewall=tuple(opts['network']))

    def summary(self, opts):
        enable_h3 = 'udp' in opts['network']
        result = security.summary(opts['security'])
        result.update({
            tr('传输方式'): "HTTP/2 + HTTP/3" if enable_h3 else tr('仅 HTTP/2'),
            tr('端口'): opts['port'],
            tr('用户名'): opts['username'],
            tr('密码'): opts['password'],
        })
        if enable_h3:
            result[tr('BBR 激进程度')] = opts['bbr_profile'] or "standard"
        return result
