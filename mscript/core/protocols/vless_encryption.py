"""VLESS Encryption: 后量子混合密钥交换(mlkem768x25519plus), 可选 WebSocket / gRPC / XHTTP 和 sing-mux

服务端 decryption 与客户端 encryption 字符串由下列部分用 '.' 连接(空的部分省略):
    decryption: mlkem768x25519plus.{加密方式}.{票据时间}.{padding}.{X25519 PrivateKey}.{ML-KEM-768 Seed}
    encryption: mlkem768x25519plus.{加密方式}.{RTT 模式}.{padding}.{X25519 Password}.{ML-KEM-768 Client}
"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, security, transport as tp, validators
from .base import ClientArtifacts, Protocol, credential_error

KEX = "mlkem768x25519plus"
ENCRYPTION_MODES = {
    'native': tr('native  - 原始外观'),
    'xorpub': tr('xorpub  - 只 XOR 公钥 (默认)'),
    'random': tr('random  - 全随机数'),
}
DEFAULT_ENCRYPTION_MODE = 'xorpub'
RTT_MODES = {
    '0rtt': tr('0rtt - 启用 0-RTT'),
    '1rtt': tr('1rtt - 启用 1-RTT'),
}
DEFAULT_RTT_MODE = '1rtt'
DEFAULT_TICKET_TIME = '0s'  # 0s 禁用 0-RTT; 自定义时为 300s-600s
DEFAULT_PADDING = "100-111-1111.75-0-111.50-0-3333"


def build_strings(encryption_mode, ticket_time, rtt_mode, padding, x25519_private, x25519_password,
                  mlkem768_seed, mlkem768_client):
    """返回 (服务端 decryption, 客户端 encryption)"""
    decryption = '.'.join(filter(None, [KEX, encryption_mode, ticket_time, padding, x25519_private, mlkem768_seed]))
    encryption = '.'.join(filter(None, [KEX, encryption_mode, rtt_mode, padding, x25519_password, mlkem768_client]))
    return decryption, encryption


class VlessEncryption(Protocol):
    key = 'vless-encryption'
    name = 'VLESS Encryption'
    description = tr('VLESS Encryption - 后量子安全加密协议')
    listener_name = 'vless-encryption-in-1'
    listener_type = 'vless'
    form_options = {'encryption_mode': 'encryption_mode', 'ticket_time': 'ticket_time', 'rtt_mode': 'rtt_mode', 'padding': 'padding_config',
                    'uuid': 'uuid'}
    secret_option = 'uuid'
    # 不使用 TLS, 传输层可放在 CDN/反代之后
    transports = {None: ('tcp', 'ws', 'grpc', 'xhttp')}
    supports_mux = True
    supports_brutal = False  # 包装过的连接不支持 TCP Brutal

    def matches(self, listener):
        return listener.get('type') == 'vless' and bool(listener.get('decryption'))

    def make_options(self, port, x25519, mlkem768, uuid=None, encryption_mode=DEFAULT_ENCRYPTION_MODE,
                     ticket_time=DEFAULT_TICKET_TIME, rtt_mode=DEFAULT_RTT_MODE, padding=DEFAULT_PADDING,
                     transport=None, mux=None, name=None):
        """
        Args:
            x25519: (PrivateKey, Password), 见 core.keys.parse_vless_x25519
            mlkem768: (Seed, Client), 见 core.keys.parse_vless_mlkem768
        """
        x25519_private, x25519_password = x25519
        mlkem768_seed, mlkem768_client = mlkem768
        padding = padding or DEFAULT_PADDING
        decryption, encryption = build_strings(encryption_mode, ticket_time, rtt_mode, padding,
                                               x25519_private, x25519_password, mlkem768_seed, mlkem768_client)
        opts = {
            'encryption_mode': encryption_mode,
            'rtt_mode': rtt_mode,
            'ticket_time': ticket_time,
            'padding_config': padding,
            'x25519_private': x25519_private,
            'x25519_password': x25519_password,
            'mlkem768_seed': mlkem768_seed,
            'mlkem768_client': mlkem768_client,
            'decryption_str': decryption,
            'encryption_str': encryption,
            'transport': transport or tp.make_transport('tcp'),
            'mux': mux,
            'port': port,
            'uuid': uuid or gen.random_uuid(),
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        return [
            forms.Field('encryption_mode', tr('加密方式'), 'select', default=DEFAULT_ENCRYPTION_MODE,
                        choices=list(ENCRYPTION_MODES.items())),
            forms.Field('ticket_time', tr('服务端票据时间'), default=DEFAULT_TICKET_TIME, required=True,
                        help=tr('0s 禁用 0-RTT; 启用时填 300s-600s'),
                        check=lambda v, values, ctx: validators.ticket_time_error(v)),
            forms.Field('rtt_mode', tr('客户端 RTT 模式'), 'select', default=DEFAULT_RTT_MODE,
                        choices=list(RTT_MODES.items())),
            forms.Field('padding', 'Padding', default=DEFAULT_PADDING, required=True,
                        help=tr('padding 与 delay 块交替, 用 . 连接, 每块格式 probability-min-max; 第一块必须是 100% 概率且最小长度 >= 35'),
                        check=lambda v, values, ctx: validators.padding_chain_error(v)),
            forms.secret_field('uuid', 'UUID'),
        ]

    def extra_key_requests(self, values):
        return [('vless-x25519',), ('vless-mlkem768',)]

    def kept_keys(self, opts):
        return {'vless-x25519': (opts['x25519_private'], opts['x25519_password']), 'vless-mlkem768': (opts['mlkem768_seed'], opts['mlkem768_client'])}

    def options_from_form(self, values, keys):
        uuid = forms.text(values, 'uuid') or gen.random_uuid()
        transport = forms.build_transport(self, values)
        return self.make_options(self.form_port(values), keys['vless-x25519'], keys['vless-mlkem768'], uuid=uuid,
                                 encryption_mode=values.get('encryption_mode') or DEFAULT_ENCRYPTION_MODE,
                                 ticket_time=forms.text(values, 'ticket_time', DEFAULT_TICKET_TIME),
                                 rtt_mode=values.get('rtt_mode') or DEFAULT_RTT_MODE,
                                 padding=forms.text(values, 'padding', DEFAULT_PADDING),
                                 transport=transport, mux=forms.build_mux(self, values), name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        if opts.get('encryption_mode') not in ENCRYPTION_MODES:
            errors.append(tr('加密方式无效'))
        if opts.get('rtt_mode') not in RTT_MODES:
            errors.append(tr('RTT 模式无效'))
        for check, value in ((validators.ticket_time_error, opts.get('ticket_time') or ''),
                             (validators.padding_chain_error, opts.get('padding_config') or '')):
            error = check(value)
            if error:
                errors.append(error)
        for key, label in (('x25519_private', "X25519 PrivateKey"), ('x25519_password', "X25519 Password"),
                           ('mlkem768_seed', "ML-KEM-768 Seed"), ('mlkem768_client', "ML-KEM-768 Client"),
                           ('uuid', "UUID")):
            error = credential_error(opts.get(key), label)
            if error:
                errors.append(error)
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'vless',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': 'user1',
                    'uuid': opts['uuid']
                }
            ],
            'decryption': opts['decryption_str'],
        }
        listener.update(tp.transport_listener_fields(opts['transport']))
        listener.update(tp.mux_listener_fields(opts['mux']))
        return listener

    def build_client(self, opts, public_ip):
        proxy = {
            'name': f'VlessEnc|{opts["encryption_mode"]}|{opts["rtt_mode"]}',
            'server': security.client_server(None, public_ip, tp.cdn_domain(opts['transport'])),
            'type': 'vless',
            'port': opts['port'],
            'uuid': opts['uuid'],
            **tp.transport_client_fields(opts['transport']),
            'udp': True,
            'encryption': opts['encryption_str'],
            'tls': False,
            **tp.mux_client_fields(opts['mux']),
        }
        notes = [note for note in (tp.cdn_note(opts['transport']),) if note]
        notes.append(tr('VLESS Encryption 不使用 TLS, 加密完全依赖协议自身的混合量子密钥交换'))
        return ClientArtifacts("VLESS Encryption", [proxy], notes=notes, firewall=('tcp',))

    def summary(self, opts):
        return {
            tr('加密方式'): opts['encryption_mode'],
            tr('服务端票据时间'): opts['ticket_time'] or tr('(未设置)'),
            tr('客户端 RTT 模式'): opts['rtt_mode'] or tr('(未设置)'),
            "Padding": opts['padding_config'],
            "X25519 PrivateKey": opts['x25519_private'],
            "X25519 Password": opts['x25519_password'],
            "ML-KEM-768 Seed": opts['mlkem768_seed'],
            "ML-KEM-768 Client": opts['mlkem768_client'],
            tr('传输层'): tp.transport_summary(opts['transport']),
            tr('多路复用'): tp.mux_summary(opts['mux']),
            tr('端口'): opts['port'],
            "UUID": opts['uuid'],
        }
