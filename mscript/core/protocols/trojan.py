"""Trojan: TLS / Reality / TLS 伪装, 可选 WebSocket / gRPC 传输、ECH 和 sing-mux"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, security, transport as tp
from ..share import build_uri
from .base import ClientArtifacts, Protocol, credential_error


class Trojan(Protocol):
    key = 'trojan'
    name = 'Trojan'
    description = tr('Trojan 协议 - TLS/Reality/TLS 伪装, 可选 WS/gRPC 传输')
    listener_name = 'trojan-in-1'
    listener_type = 'trojan'
    form_options = {'password': 'password'}
    secret_option = 'password'
    security_modes = ('tls', 'reality', 'camouflage')
    # Trojan listener 支持 WebSocket / gRPC; Reality 不支持 WebSocket, TLS 伪装只能走 TCP
    transports = {
        'tls': ('tcp', 'ws', 'grpc'),
        'reality': ('tcp', 'grpc'),
        'camouflage': ('tcp',),
    }
    supports_mux = True

    def make_options(self, security, port, password=None, transport=None, mux=None, name=None):
        opts = {
            'security': security,
            'transport': transport or tp.make_transport('tcp'),
            'mux': mux,
            'port': port,
            'password': password or gen.random_uuid(),
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        return [forms.secret_field('password', tr('密码'))]

    def options_from_form(self, values, keys):
        sec = forms.build_security(self, values, keys)
        transport = forms.build_transport(self, values)
        mux = forms.build_mux(self, values)
        return self.make_options(sec, self.form_port(values), password=forms.text(values, 'password') or None,
                                 transport=transport, mux=mux, name=self.form_name(values))

    def _validate(self, opts):
        error = credential_error(opts.get('password'), tr('密码'))
        return [error] if error else []

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'trojan',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': 'user1',
                    'password': opts['password']
                }
            ],
        }
        listener.update(tp.transport_listener_fields(opts['transport']))
        listener.update(security.listener_fields(opts['security']))
        listener.update(tp.mux_listener_fields(opts['mux']))
        return listener

    def build_client(self, opts, public_ip):
        sec = opts['security']
        transport = opts['transport']
        cdn = tp.cdn_domain(transport)
        server = security.client_server(sec, public_ip, cdn)
        mode_name = security.mode_name(sec)
        name = f"Trojan|{mode_name}|{security.host(sec, public_ip)}"

        proxy = {
            'name': name,
            'type': 'trojan',
            'server': server,
            'port': opts['port'],
            'password': opts['password'],
            'udp': True,
        }
        if transport['type'] != 'tcp':
            proxy.update(tp.transport_client_fields(transport, host=sec.get('domain')))
        # Trojan 固定使用 TLS, 不需要 tls: true
        proxy.update(security.client_fields(sec, sni_key='sni', tls_flag=False, cdn=cdn))
        proxy.update(tp.mux_client_fields(opts['mux']))

        # 分享链接只支持 TLS / Reality
        uris = []
        if sec['mode'] in ('tls', 'reality'):
            params = {'security': sec['mode'], 'sni': proxy['sni'], 'fp': 'chrome'}
            if sec['mode'] == 'reality':
                params['pbk'] = sec['public_key']
                params['sid'] = sec['short_id']
            params.update(tp.transport_uri_params(transport, host=sec.get('domain')))
            if sec['mode'] == 'tls':
                params['insecure'] = '1' if sec['use_self_signed'] and not cdn else '0'
            uris = [build_uri('trojan', opts['password'], server, opts['port'], params, name)]

        notes = [note for note in (security.self_signed_warning(sec) if not cdn else None, security.ech_note(sec),
                                   tp.cdn_note(transport)) if note]
        return ClientArtifacts(tr('Trojan ({mode_name} 模式)').format(mode_name=mode_name), [proxy], uris, notes=notes, firewall=('tcp',))

    def summary(self, opts):
        result = security.summary(opts['security'])
        result.update({
            tr('传输层'): tp.transport_summary(opts['transport']),
            tr('多路复用'): tp.mux_summary(opts['mux']),
            tr('端口'): opts['port'],
            tr('密码'): opts['password'],
        })
        return result
