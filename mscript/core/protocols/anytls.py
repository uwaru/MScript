"""AnyTLS: TLS(可选 ECH) 或 ShadowTLS v3 / JLS / Restls 伪装"""

from __future__ import annotations

from mscript.i18n import tr

from pathlib import Path

from .. import forms, gen, security
from ..share import build_uri
from .base import ClientArtifacts, Protocol, credential_error

PADDING_SCHEME_DOC = "https://github.com/anytls/anytls-go/blob/main/docs/protocol.md#cmdupdatepaddingscheme"


def read_padding_scheme(path):
    """读取 padding-scheme 文件, 返回去掉首尾空白的内容; 读取失败或内容为空时抛 ValueError"""
    try:
        scheme = Path(path).expanduser().read_text(encoding='utf-8').strip()
    except OSError as e:
        raise ValueError(tr('无法读取文件: {e}').format(e=e)) from e
    if not scheme:
        raise ValueError(tr('文件内容为空'))
    return scheme


def padding_scheme_error(value, values, ctx):
    try:
        read_padding_scheme(value)
    except ValueError as e:
        return str(e)
    return None


class AnyTLS(Protocol):
    key = 'anytls'
    name = 'AnyTLS'
    description = tr('AnyTLS 协议 - TLS(可选 ECH) 或 ShadowTLS/JLS/Restls 伪装')
    listener_name = 'anytls-in-1'
    listener_type = 'anytls'
    form_options = {'password': 'password', 'padding_scheme': 'padding_scheme'}
    secret_option = 'password'
    security_modes = ('tls', 'camouflage')

    def make_options(self, security, port, password=None, padding_scheme=None, name=None):
        """padding_scheme: 自定义填充方案的文本内容(服务端下发给客户端), 留空使用默认方案"""
        opts = {
            'security': security,
            'port': port,
            'password': password or gen.random_uuid(),
            'padding_scheme': (padding_scheme or '').strip() or None,
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        return [
            forms.secret_field('password', tr('密码')),
            forms.Field('padding_scheme_file', tr('padding-scheme 文件'), placeholder=tr('留空使用默认方案'),
                        help=tr('自定义填充方案的文件路径, 服务端会下发给客户端; 格式见 {PADDING_SCHEME_DOC}').format(PADDING_SCHEME_DOC=PADDING_SCHEME_DOC),
                        check=padding_scheme_error),
        ]

    def edit_fields(self):
        """填充方案直接写内容, 不用文件"""
        return [forms.Field('padding_scheme', tr('填充方案'), 'area', help=tr('服务端下发给客户端的填充方案, 每行一条; 留空用默认方案。'))
                if f.key == 'padding_scheme_file' else f for f in self.form_fields()]

    def options_from_form(self, values, keys):
        sec = forms.build_security(self, values, keys)
        scheme_file = forms.text(values, 'padding_scheme_file')
        return self.make_options(sec, self.form_port(values), password=forms.text(values, 'password') or None,
                                 padding_scheme=read_padding_scheme(scheme_file) if scheme_file else values.get('padding_scheme'),
                                 name=self.form_name(values))

    def _validate(self, opts):
        error = credential_error(opts.get('password'), tr('密码'))
        return [error] if error else []

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'anytls',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'users': {
                'username1': opts['password']
            },
        }
        listener.update(security.listener_fields(opts['security']))
        if opts.get('padding_scheme'):
            listener['padding-scheme'] = opts['padding_scheme']
        return listener

    def build_client(self, opts, public_ip):
        sec = opts['security']
        server = security.client_server(sec, public_ip)
        host = security.host(sec, public_ip)
        if sec['mode'] == 'tls':
            name = f"{host}|AnyTLS"
        else:
            name = f"AnyTLS|{security.mode_name(sec)}|{host}"

        proxy = {
            'name': name,
            'type': 'anytls',
            'server': server,
            'port': opts['port'],
            'password': opts['password'],
            'udp': True,
            'tfo': True,
        }
        proxy.update(security.client_fields(sec, sni_key='sni'))

        # 分享链接只支持 TLS
        uris = []
        if sec['mode'] == 'tls':
            params = {
                'peer': sec['domain'],
                'insecure': '1' if sec['use_self_signed'] else '0',
                'fastopen': '1',
                'udp': '1',
            }
            uris = [build_uri('anytls', opts['password'], server, opts['port'], params, name)]

        notes = [note for note in (security.self_signed_warning(sec), security.ech_note(sec)) if note]
        return ClientArtifacts("AnyTLS", [proxy], uris, notes=notes, firewall=('tcp',))

    def summary(self, opts):
        result = security.summary(opts['security'])
        result.update({
            tr('端口'): opts['port'],
            tr('密码'): opts['password'],
            "padding-scheme": tr('自定义') if opts.get('padding_scheme') else tr('默认'),
        })
        return result
