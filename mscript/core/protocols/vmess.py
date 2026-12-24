"""VMess: TLS / Reality / TLS 伪装 / 无 TLS, 可选 WebSocket / gRPC 传输、ECH 和 sing-mux"""

from __future__ import annotations

from mscript.i18n import tr

import base64
import json

from .. import forms, gen, security, transport as tp
from .base import ClientArtifacts, Protocol, credential_error


def share_link(opts, name, server):
    """v2rayN 格式的 vmess:// 分享链接(只支持 TLS / 无 TLS)"""
    sec, transport = opts['security'], opts['transport']
    if sec['mode'] not in ('tls', 'none'):
        return None

    domain = tp.cdn_domain(transport) or sec.get('domain', '')
    data = {
        'v': '2',
        'ps': name,
        'add': server,
        'port': str(opts['port']),
        'id': opts['uuid'],
        'aid': '0',
        'scy': 'auto',
        'net': transport['type'],
        'type': 'gun' if transport['type'] == 'grpc' else 'none',
        'host': domain if transport['type'] == 'ws' else '',
        'path': transport.get('path') or transport.get('service_name') or '',
        'tls': 'tls' if sec['mode'] == 'tls' else '',
        'sni': domain,
        'alpn': '',
        'fp': 'chrome' if sec['mode'] == 'tls' else '',
    }
    encoded = base64.b64encode(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()).decode()
    return f"vmess://{encoded}"


class Vmess(Protocol):
    key = 'vmess'
    name = 'VMess'
    description = tr('VMess 协议 - TLS/Reality/TLS 伪装/无 TLS, 可选 WS/gRPC 传输')
    listener_name = 'vmess-in-1'
    listener_type = 'vmess'
    form_options = {'uuid': 'uuid'}
    secret_option = 'uuid'
    security_modes = ('tls', 'reality', 'camouflage', 'none')
    # VMess listener 支持 WebSocket / gRPC; Reality 不支持 WebSocket, TLS 伪装只能走 TCP
    transports = {
        'tls': ('tcp', 'ws', 'grpc'),
        'none': ('tcp', 'ws', 'grpc'),
        'reality': ('tcp', 'grpc'),
        'camouflage': ('tcp',),
    }
    supports_mux = True

    def make_options(self, security, port, uuid=None, transport=None, mux=None, name=None):
        opts = {
            'security': security,
            'transport': transport or tp.make_transport('tcp'),
            'mux': mux,
            'port': port,
            'uuid': uuid or gen.random_uuid(),
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        return [forms.secret_field('uuid', 'UUID')]

    def options_from_form(self, values, keys):
        sec = forms.build_security(self, values, keys)
        transport = forms.build_transport(self, values)
        mux = forms.build_mux(self, values)
        return self.make_options(sec, self.form_port(values), uuid=forms.text(values, 'uuid') or None,
                                 transport=transport, mux=mux, name=self.form_name(values))

    def _validate(self, opts):
        error = credential_error(opts.get('uuid'), "UUID")
        return [error] if error else []

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'vmess',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': 'user1',
                    'uuid': opts['uuid'],
                    'alterId': 0  # 0 表示使用 VMess AEAD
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
        name = f"VMess|{mode_name}|{security.host(sec, public_ip)}"

        proxy = {
            'name': name,
            'type': 'vmess',
            'server': server,
            'port': opts['port'],
            'uuid': opts['uuid'],
            'alterId': 0,
            'cipher': 'auto',
            'udp': True,
        }
        proxy.update(tp.transport_client_fields(transport, host=sec.get('domain')))
        proxy.update(security.client_fields(sec, sni_key='servername', cdn=cdn))
        proxy.update(tp.mux_client_fields(opts['mux']))

        uri = share_link(opts, name, server)
        notes = [note for note in (security.self_signed_warning(sec) if not cdn else None, security.ech_note(sec),
                                   tp.cdn_note(transport)) if note]
        if sec['mode'] == 'tls' and sec['use_self_signed'] and not cdn:
            notes.append(tr('使用自签证书时, 导入分享链接后请在客户端中开启「跳过证书验证」'))
        return ClientArtifacts(tr('VMess ({mode_name} 模式)').format(mode_name=mode_name), [proxy], [uri] if uri else [], notes=notes,
                               firewall=('tcp',))

    def summary(self, opts):
        result = security.summary(opts['security'])
        result.update({
            tr('传输层'): tp.transport_summary(opts['transport']),
            tr('多路复用'): tp.mux_summary(opts['mux']),
            tr('端口'): opts['port'],
            "UUID": opts['uuid'],
        })
        return result
