"""Snell: v4 / v5 / v6, 可选 http/tls 混淆或 ShadowTLS v3 / JLS / Restls 伪装"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, security, validators
from .base import ClientArtifacts, Protocol

VERSIONS = {
    4: tr('v4 (兼容性最好)'),
    5: 'v5',
    6: tr('v6 (最新, 不支持 http/tls 混淆)'),
}
V6_MODES = {
    'default': tr('default - 默认'),
    'unshaped': tr('unshaped - 不做流量整形'),
    'unsafe-raw': tr('unsafe-raw - 不加密的原始模式, 不推荐'),
}
OBFS_LABELS = {
    'none': tr('不混淆'),
    'http': tr('http 混淆'),
    'tls': tr('tls 混淆'),
    'shadow-tls': tr('ShadowTLS v3 (TLS 伪装, 推荐)'),
    'jls': tr('JLS (TLS 伪装)'),
    'restls': tr('Restls (TLS 伪装)'),
}
CAMOUFLAGE_OBFS = ('shadow-tls', 'jls', 'restls')
DEFAULT_OBFS_HOST = "bing.com"


def obfs_choices(version):
    """v6 不支持 http/tls 混淆"""
    return tuple(k for k in OBFS_LABELS if not (version == 6 and k in ('http', 'tls')))


def client_obfs_opts(obfs, obfs_config):
    """客户端 obfs-opts"""
    if obfs in ('http', 'tls'):
        return {'mode': obfs, 'host': obfs_config['host']}
    if obfs == 'shadow-tls':
        return {'mode': 'shadow-tls', 'host': obfs_config['host'],
                'password': obfs_config['password'], 'version': 3}
    if obfs == 'jls':
        return {'mode': 'jls', 'host': obfs_config['host'],
                'username': obfs_config['username'], 'password': obfs_config['password']}
    if obfs == 'restls':
        return {'mode': 'restls', 'host': obfs_config['host'],
                'password': obfs_config['password'], 'version-hint': 'tls13'}
    return None


def surge_line(opts, name, server):
    """Surge 配置行(Surge 支持 v4/v5, 以及 http/tls 混淆和 ShadowTLS)"""
    obfs, obfs_config = opts['obfs'], opts['obfs_config']
    if opts['version'] not in (4, 5) or obfs in ('jls', 'restls'):
        return None
    line = f"{name} = snell, {server}, {opts['port']}, psk={opts['psk']}, version={opts['version']}"
    if obfs in ('http', 'tls'):
        line += f", obfs={obfs}, obfs-host={obfs_config['host']}"
    elif obfs == 'shadow-tls':
        line += (f", shadow-tls-password={obfs_config['password']}, shadow-tls-sni={obfs_config['host']}"
                 f", shadow-tls-version=3")
    return line


class Snell(Protocol):
    key = 'snell'
    name = 'Snell'
    description = tr('Snell 协议 - v4/v5/v6, 可选 http/tls 混淆或 ShadowTLS 伪装')
    listener_name = 'snell-in-1'
    listener_type = 'snell'
    form_options = {'version': 'version', 'psk': 'psk', 'obfs': 'obfs'}

    def make_options(self, port, version=4, psk=None, mode=None, obfs='none', obfs_config=None, name=None):
        """
        Args:
            mode: 只用于 v6 (default / unshaped / unsafe-raw), 其它版本忽略
            obfs_config: http/tls 混淆为 {'host'}, TLS 伪装为 security.camouflage_config(); 留空按默认值生成
        """
        if obfs_config is None:
            if obfs in ('http', 'tls'):
                obfs_config = {'host': DEFAULT_OBFS_HOST}
            elif obfs in CAMOUFLAGE_OBFS:
                obfs_config = security.camouflage_config(obfs)
        opts = {
            'version': version,
            'port': port,
            'psk': psk or gen.random_password(32),
            'mode': (mode or 'default') if version == 6 else None,
            'obfs': obfs,
            'obfs_config': obfs_config,
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        def version(values):
            return values.get('version') or 4

        def obfs_is(*kinds):
            return lambda values: values.get('obfs') in kinds

        return [
            forms.Field('version', tr('Snell 版本'), 'select', default=4, choices=list(VERSIONS.items()),
                        help=tr('需与客户端一致')),
            forms.Field('psk', 'PSK', placeholder=forms.RANDOM_PLACEHOLDER, help=tr('v6 要求 12-255 字节'),
                        check=lambda v, values, ctx: validators.snell_psk_error(v, version(values))),
            forms.Field('v6_mode', tr('v6 模式'), 'select', default='default', choices=list(V6_MODES.items()),
                        visible=lambda values: version(values) == 6, help=tr('需与客户端一致')),
            forms.Field('obfs', tr('混淆方式'), 'select', default='none',
                        choices=lambda values: [(k, OBFS_LABELS[k]) for k in obfs_choices(version(values))]),
            forms.Field('obfs_host', tr('混淆域名'), default=DEFAULT_OBFS_HOST, required=True,
                        visible=obfs_is('http', 'tls')),
            forms.Field('camouflage_target', tr('伪装网站'), default=security.DEFAULT_CAMOUFLAGE_TARGET, required=True,
                        visible=obfs_is(*CAMOUFLAGE_OBFS), help=tr('支持 TLS 1.3 的 HTTPS 网站'),
                        check=lambda v, values, ctx: forms.target_error(v)),
        ]

    def form_values(self, opts):
        config = opts.get('obfs_config') or {}
        values = dict(super().form_values(opts), v6_mode=opts.get('mode') or 'default')
        if opts['obfs'] in ('http', 'tls'):
            values['obfs_host'] = config['host']
        elif config:
            values['camouflage_target'] = forms.target_text(config['dest'])
        return values

    def kept_keys(self, opts):
        return {'camouflage': opts['obfs_config']} if opts['obfs'] in CAMOUFLAGE_OBFS else {}

    def options_from_form(self, values, keys):
        version = values.get('version') or 4
        psk = forms.text(values, 'psk') or gen.random_password(32)
        obfs = values.get('obfs') or 'none'
        obfs_config = None
        if obfs in ('http', 'tls'):
            obfs_config = {'host': forms.text(values, 'obfs_host', DEFAULT_OBFS_HOST)}
        elif obfs in CAMOUFLAGE_OBFS:
            obfs_config = security.camouflage_config(obfs, forms.text(values, 'camouflage_target'), forms.kept_password(keys, obfs))
        return self.make_options(self.form_port(values), version=version, psk=psk,
                                 mode=values.get('v6_mode') if version == 6 else None, obfs=obfs,
                                 obfs_config=obfs_config, name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        version = opts.get('version')
        if version not in VERSIONS:
            return [tr('Snell 版本只能是 4、5 或 6')]
        error = validators.snell_psk_error(opts.get('psk') or '', version)
        if error:
            errors.append(error)
        if opts.get('mode') and opts['mode'] not in V6_MODES:
            errors.append(tr('v6 模式无效'))
        obfs = opts.get('obfs')
        if obfs not in obfs_choices(version):
            errors.append(tr('Snell v{version} 不支持 {obfs} 混淆').format(version=version, obfs=obfs))
        elif obfs != 'none' and not opts.get('obfs_config'):
            errors.append(tr('缺少混淆配置'))
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'snell',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'psk': opts['psk'],
            'version': opts['version'],
            'udp': True,
        }
        if opts['mode'] and opts['mode'] != 'default':
            listener['mode'] = opts['mode']

        obfs, obfs_config = opts['obfs'], opts['obfs_config']
        if obfs in ('http', 'tls'):
            listener['obfs-opts'] = {'mode': obfs, 'host': obfs_config['host']}
        elif obfs != 'none':
            listener.update(security.camouflage_listener_fields(obfs_config))
        return listener

    def build_client(self, opts, public_ip):
        name = f"Snell|v{opts['version']}|{public_ip}"
        proxy = {
            'name': name,
            'type': 'snell',
            'server': public_ip,
            'port': opts['port'],
            'psk': opts['psk'],
            'version': opts['version'],
            'udp': True,
        }
        if opts['mode'] and opts['mode'] != 'default':
            proxy['mode'] = opts['mode']
        obfs_opts = client_obfs_opts(opts['obfs'], opts['obfs_config'])
        if obfs_opts:
            if opts['obfs'] in CAMOUFLAGE_OBFS:
                proxy['client-fingerprint'] = 'chrome'
            proxy['obfs-opts'] = obfs_opts

        extras = {}
        surge = surge_line(opts, name, public_ip)
        if surge:
            extras['Surge'] = surge
        notes = [tr('Snell 的 UDP 通过 TCP 隧道转发, 只需开放 TCP 端口')]
        return ClientArtifacts("Snell", [proxy], extras=extras, notes=notes, firewall=('tcp',))

    def summary(self, opts):
        result = {
            tr('版本'): f"v{opts['version']}",
            tr('端口'): opts['port'],
            "PSK": opts['psk'],
            tr('混淆'): OBFS_LABELS[opts['obfs']],
        }
        if opts['mode']:
            result[tr('v6 模式')] = opts['mode']
        if opts['obfs'] in ('http', 'tls'):
            result[tr('混淆域名')] = opts['obfs_config']['host']
        elif opts['obfs_config']:
            result[tr('伪装目标')] = opts['obfs_config']['dest']
        return result
