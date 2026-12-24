"""Vless: TLS / Reality / TLS 伪装, 可选 WebSocket / gRPC / XHTTP 传输、ECH 和 sing-mux"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, security, transport as tp
from ..share import build_uri
from .base import ClientArtifacts, Protocol, credential_error

VISION_FLOW = 'xtls-rprx-vision'


def derive_flow(sec, transport):
    """xtls-rprx-vision 流控只能用于 TCP 传输 + TLS/Reality, 且不能与多路复用同时使用"""
    return VISION_FLOW if transport['type'] == 'tcp' and sec['mode'] != 'camouflage' else None


class Vless(Protocol):
    key = 'vless'
    name = 'Vless'
    description = tr('Vless 协议 - TLS/Reality/TLS 伪装, 可选 WS/gRPC/XHTTP 传输')
    listener_name = 'vless-in-1'
    listener_type = 'vless'
    security_modes = ('tls', 'reality', 'camouflage')
    # Reality 不支持 WebSocket, TLS 伪装只能走 TCP
    transports = {
        'tls': ('tcp', 'ws', 'grpc', 'xhttp'),
        'reality': ('tcp', 'grpc', 'xhttp'),
        'camouflage': ('tcp',),
    }
    supports_mux = True
    short_id_length = 12
    form_options = {'uuid': 'uuid'}
    secret_option = 'uuid'

    def matches(self, listener):
        # VLESS Encryption 也是 vless 类型的 listener, 区别是带 decryption
        return listener.get('type') == 'vless' and not listener.get('decryption')

    def make_options(self, security, port, uuid=None, transport=None, mux=None, name=None):
        """流控由安全模式和传输层自动决定; 启用 Vision 流控时忽略多路复用"""
        transport = transport or tp.make_transport('tcp')
        flow = derive_flow(security, transport)
        opts = {
            'security': security,
            'transport': transport,
            'flow': flow,
            'mux': None if flow else mux,
            'port': port,
            'uuid': uuid or gen.random_uuid(),
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def mux_available(self, values):
        """启用 Vision 流控(TCP 传输 + TLS/Reality)时不能使用多路复用"""
        return (forms.transport_kind(self, values) != 'tcp'
                or forms.security_mode(self, values) == 'camouflage')

    def extra_fields(self):
        return [forms.secret_field('uuid', 'UUID')]

    def options_from_form(self, values, keys):
        sec = forms.build_security(self, values, keys)
        transport = forms.build_transport(self, values)
        mux = forms.build_mux(self, values, self.mux_available(values))
        return self.make_options(sec, self.form_port(values), uuid=forms.text(values, 'uuid') or None,
                                 transport=transport, mux=mux, name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        # UUID 只要求非空, 不检查格式
        error = credential_error(opts.get('uuid'), "UUID")
        if error:
            errors.append(error)
        if opts.get('flow') and opts.get('mux'):
            errors.append(tr('Vision 流控不能与多路复用同时使用'))
        return errors

    def build_listener(self, opts):
        user = {'username': 'user1', 'uuid': opts['uuid']}
        if opts['flow']:
            user['flow'] = opts['flow']

        listener = {
            'name': self.name_of(opts),
            'type': 'vless',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': [user],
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
        name = f"Vless|{mode_name}|{security.host(sec, public_ip)}"

        proxy = {
            'name': name,
            'type': 'vless',
            'server': server,
            'port': opts['port'],
            'uuid': opts['uuid'],
            'udp': True,
        }
        proxy.update(tp.transport_client_fields(transport, host=sec.get('domain')))
        if opts['flow']:
            proxy['flow'] = opts['flow']
        proxy.update(security.client_fields(sec, sni_key='servername', cdn=cdn))
        proxy.update(tp.mux_client_fields(opts['mux']))

        # 分享链接只支持 TLS / Reality
        uris = []
        if sec['mode'] in ('tls', 'reality'):
            params = {'encryption': 'none'}
            if opts['flow']:
                params['flow'] = opts['flow']
            params['security'] = sec['mode']
            params['sni'] = proxy['servername']
            params['fp'] = 'chrome'
            if sec['mode'] == 'reality':
                params['pbk'] = sec['public_key']
                params['sid'] = sec['short_id']
            params.update(tp.transport_uri_params(transport, host=sec.get('domain')))
            if sec['mode'] == 'tls':
                params['insecure'] = '1' if sec['use_self_signed'] and not cdn else '0'
            uris = [build_uri('vless', opts['uuid'], server, opts['port'], params, name)]

        notes = [note for note in (security.self_signed_warning(sec) if not cdn else None, security.ech_note(sec),
                                   tp.cdn_note(transport)) if note]
        return ClientArtifacts(tr('Vless ({mode_name} 模式)').format(mode_name=mode_name), [proxy], uris, notes=notes, firewall=('tcp',))

    def summary(self, opts):
        result = security.summary(opts['security'])
        result.update({
            tr('传输层'): tp.transport_summary(opts['transport']),
            tr('流控'): opts['flow'] or tr('无'),
            tr('多路复用'): tp.mux_summary(opts['mux']),
            tr('端口'): opts['port'],
            "UUID": opts['uuid'],
        })
        return result
