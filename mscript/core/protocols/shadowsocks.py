"""Shadowsocks: 2022/传统 AEAD 加密, 多用户, simple-obfs / ShadowTLS v3 / JLS / Restls / KCP, sing-mux"""

from __future__ import annotations

from mscript.i18n import tr

import base64
from urllib.parse import quote

from .. import forms, gen, security, transport as tp, validators
from .base import ClientArtifacts, Protocol

CIPHERS = {
    '2022-blake3-aes-128-gcm': tr('2022-blake3-aes-128-gcm (推荐,需要 16 字节密码)'),
    '2022-blake3-aes-256-gcm': tr('2022-blake3-aes-256-gcm (推荐,需要 32 字节密码)'),
    '2022-blake3-chacha20-poly1305': tr('2022-blake3-chacha20-poly1305 (推荐,需要 32 字节密码)'),
    'aes-128-gcm': tr('aes-128-gcm (传统方法)'),
    'aes-256-gcm': tr('aes-256-gcm (传统方法)'),
    'chacha20-ietf-poly1305': tr('chacha20-ietf-poly1305 (传统方法)'),
    'xchacha20-ietf-poly1305': tr('xchacha20-ietf-poly1305 (传统方法)'),
}

# 传输层 / 插件
PLUGIN_LABELS = {
    'none': tr('直接传输 (无额外封装)'),
    'obfs': tr('simple-obfs (HTTP/TLS 混淆)'),
    'shadow-tls': tr('ShadowTLS v3 (TLS 伪装, 推荐)'),
    'jls': tr('JLS (TLS 伪装)'),
    'restls': tr('Restls (TLS 伪装)'),
    'kcp': tr('KCP (UDP 加速)'),
}
CAMOUFLAGE_PLUGINS = ('shadow-tls', 'jls', 'restls')

OBFS_MODES = ('http', 'tls')
DEFAULT_OBFS_HOST = "bing.com"

KCP_MODES = {
    'fast3': tr('fast3 (最快,适合高速网络)'),
    'fast2': tr('fast2 (较快)'),
    'fast': tr('fast  (快速,推荐)'),
    'normal': tr('normal (正常)'),
}
KCP_CRYPTS = {
    'aes': tr('aes     (推荐)'),
    'aes-128': 'aes-128',
    'aes-192': 'aes-192',
    'salsa20': 'salsa20',
    'none': tr('none    (无加密,最快)'),
}
MAX_USERS = 100


def is_2022(cipher):
    return cipher.startswith('2022')


def supports_multi_user(cipher):
    """多用户只支持传统 AEAD 方法和 2022-blake3-aes-*"""
    return cipher != '2022-blake3-chacha20-poly1305'


def make_users(cipher, count):
    """生成 count 个用户的密码: {用户名: 密码}"""
    if is_2022(cipher):
        return {f"user{i}": gen.ss2022_psk(cipher) for i in range(1, count + 1)}
    return {f"user{i}": gen.random_password() for i in range(1, count + 1)}


def obfs_config(mode='http', host=None):
    """simple-obfs 混淆配置"""
    return {'mode': mode, 'host': host or DEFAULT_OBFS_HOST}


def kcp_config(mode='fast', crypt='aes', key=None):
    """KCP 配置; 这些参数(如 datashard/parityshard/nocomp/smuxver)两端必须一致"""
    return {
        'enable': True,
        'key': key or gen.random_password(),
        'crypt': crypt,
        'mode': mode,
        'conn': 1,
        'autoexpire': 0,
        'scavengettl': 600,
        'mtu': 1350,
        'sndwnd': 128,
        'rcvwnd': 512,
        'datashard': 10,
        'parityshard': 3,
        'dscp': 0,
        'nocomp': False,
        'acknodelay': False,
        'nodelay': 0,
        'interval': 50,
        'resend': 0,
        'sockbuf': 4194304,
        'smuxver': 1,
        'smuxbuf': 4194304,
        'streambuf': 2097152,
        'keepalive': 10
    }


def client_plugin_fields(plugin, plugin_config):
    """客户端插件字段"""
    if plugin == 'obfs':
        return {'plugin': 'obfs', 'plugin-opts': {'mode': plugin_config['mode'], 'host': plugin_config['host']}}
    if plugin == 'shadow-tls':
        return {'client-fingerprint': 'chrome', 'plugin': 'shadow-tls', 'plugin-opts': {
            'host': plugin_config['host'], 'password': plugin_config['password'], 'version': 3}}
    if plugin == 'jls':
        return {'client-fingerprint': 'chrome', 'plugin': 'jls', 'plugin-opts': {
            'host': plugin_config['host'], 'username': plugin_config['username'],
            'password': plugin_config['password']}}
    if plugin == 'restls':
        return {'client-fingerprint': 'chrome', 'plugin': 'restls', 'plugin-opts': {
            'host': plugin_config['host'], 'password': plugin_config['password'], 'version-hint': 'tls13'}}
    if plugin == 'kcp':
        # KCP 参数两端必须一致, 全部照搬服务端
        return {'plugin': 'kcptun', 'plugin-opts': {k: v for k, v in plugin_config.items() if k != 'enable'}}
    return {}


def share_link(cipher, password, server, port, plugin, plugin_config, tag):
    """SIP002 分享链接; 只有直接传输和 simple-obfs 有通用格式"""
    if plugin not in ('none', 'obfs'):
        return None
    if is_2022(cipher):
        # 2022 方法的 userinfo 不做 base64, 使用百分号编码
        userinfo = f"{cipher}:{quote(password, safe='')}"
    else:
        userinfo = base64.urlsafe_b64encode(f"{cipher}:{password}".encode()).decode().rstrip('=')
    query = ""
    if plugin == 'obfs':
        query = "?plugin=" + quote(f"obfs-local;obfs={plugin_config['mode']};obfs-host={plugin_config['host']}",
                                   safe='')
    return f"ss://{userinfo}@{server}:{port}{query}#{quote(tag, safe='')}"


class ShadowSocks(Protocol):
    key = 'shadowsocks'
    name = 'Shadowsocks'
    description = tr('Shadowsocks 协议 - 2022/传统加密, 多用户, obfs/ShadowTLS/JLS/Restls/KCP')
    listener_name = 'ss-in'
    listener_type = 'shadowsocks'
    form_options = {'cipher': 'cipher', 'password': 'password', 'plugin': 'plugin'}
    supports_mux = True

    def make_options(self, cipher, port, password=None, users=None, plugin='none', plugin_config=None,
                     mux=None, name=None):
        """
        Args:
            password: 2022 方法为服务器 PSK(留空随机生成); 传统方法多用户时服务端密码留空
            users: None / 用户数量(int, 自动生成密码) / {用户名: 密码}
            plugin_config: obfs 用 obfs_config(), TLS 伪装用 security.camouflage_config(), KCP 用 kcp_config();
                           留空时按默认值生成
        """
        if isinstance(users, int):
            users = make_users(cipher, users) if users > 0 else None
        users = users or None

        if is_2022(cipher):
            password = password or gen.ss2022_psk(cipher)
        elif users:
            password = ""
        else:
            password = password or gen.random_uuid()

        if plugin_config is None:
            if plugin == 'obfs':
                plugin_config = obfs_config()
            elif plugin in CAMOUFLAGE_PLUGINS:
                plugin_config = security.camouflage_config(plugin)
            elif plugin == 'kcp':
                plugin_config = kcp_config()

        opts = {
            'cipher': cipher,
            'port': port,
            'password': password,
            'users': users,
            'plugin': plugin,
            'plugin_config': plugin_config,
            # KCP 自带 smux 多路复用
            'mux': None if plugin == 'kcp' else mux,
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def form_fields(self):
        """基本设置 → 加密与用户 → 传输层插件 → 多路复用"""
        return forms.basic_fields(self) + self.extra_fields() + forms.mux_fields(self, self.mux_available)

    def mux_available(self, values):
        """KCP 自带多路复用"""
        return values.get('plugin') != 'kcp'

    def extra_fields(self):
        def cipher(values):
            return values.get('cipher') or ''

        def user_count(values):
            if not supports_multi_user(cipher(values)):
                return 0
            try:
                return forms.parse_int(values.get('user_count') or 0)
            except ValueError:
                return 0

        def password_check(value, values, ctx):
            if is_2022(cipher(values)):
                return validators.ss2022_password_error(value, gen.ss2022_psk_length(cipher(values)))
            return None

        def plugin_is(*kinds):
            return lambda values: values.get('plugin') in kinds

        return [
            forms.Field('cipher', tr('加密方法'), 'select', default='2022-blake3-aes-128-gcm', choices=list(CIPHERS.items())),
            forms.Field('user_count', tr('用户数量'), 'int', default=0,
                        visible=lambda values: supports_multi_user(cipher(values)),
                        help=tr('0 表示单用户; 多用户时每个用户使用独立的密码'),
                        check=lambda v, values, ctx: validators.int_range_error(v, 0, MAX_USERS)),
            forms.Field('password', tr('密码'), placeholder=forms.RANDOM_PLACEHOLDER,
                        visible=lambda values: is_2022(cipher(values)) or user_count(values) == 0,
                        help=tr('2022 方法的密码是 base64 编码的密钥(aes-128 为 16 字节, 其它为 32 字节)'),
                        check=password_check),
            forms.Field('plugin', tr('传输层'), 'select', default='none', choices=list(PLUGIN_LABELS.items())),
            forms.Field('obfs_mode', tr('混淆模式'), 'select', default='http', choices=[(m, m) for m in OBFS_MODES],
                        visible=plugin_is('obfs')),
            forms.Field('obfs_host', tr('混淆域名'), default=DEFAULT_OBFS_HOST, required=True, visible=plugin_is('obfs')),
            forms.Field('camouflage_target', tr('伪装网站'), default=security.DEFAULT_CAMOUFLAGE_TARGET, required=True,
                        visible=plugin_is(*CAMOUFLAGE_PLUGINS), help=tr('支持 TLS 1.3 的 HTTPS 网站'),
                        check=lambda v, values, ctx: forms.target_error(v)),
            forms.Field('kcp_mode', tr('KCP 模式'), 'select', default='fast', choices=list(KCP_MODES.items()),
                        visible=plugin_is('kcp')),
            forms.Field('kcp_crypt', tr('KCP 加密'), 'select', default='aes', choices=list(KCP_CRYPTS.items()),
                        visible=plugin_is('kcp')),
            forms.Field('kcp_key', tr('KCP 密钥'), placeholder=forms.RANDOM_PLACEHOLDER, visible=plugin_is('kcp')),
        ]

    def form_values(self, opts):
        plugin, config = opts['plugin'], opts.get('plugin_config') or {}
        values = dict(super().form_values(opts), users=forms.format_map(opts.get('users') or {}))
        if plugin == 'obfs':
            values.update(obfs_mode=config['mode'], obfs_host=config['host'])
        elif plugin in CAMOUFLAGE_PLUGINS:
            values['camouflage_target'] = forms.target_text(config['dest'])
        elif plugin == 'kcp':
            values.update(kcp_mode=config['mode'], kcp_crypt=config['crypt'], kcp_key=config['key'])
        return values

    def kept_keys(self, opts):
        return {'camouflage': opts['plugin_config']} if opts['plugin'] in CAMOUFLAGE_PLUGINS else {}

    def edit_fields(self):
        """直接编辑每个用户, 不按数量生成"""
        users = forms.Field('users', tr('用户'), 'map', visible=lambda values: supports_multi_user(values.get('cipher') or ''),
                            help=tr('每行一个, 写成 名称: 密码。冒号后面留空会自动生成; 全部删掉就是单用户。'))
        fields = [users if f.key == 'user_count' else f for f in self.form_fields()]
        return [forms.replace(f, visible=lambda values: is_2022(values.get('cipher') or '') or not forms.text(values, 'users'))
                if f.key == 'password' else f for f in fields]

    def options_from_form(self, values, keys):
        cipher = values['cipher']
        count = 0
        if supports_multi_user(cipher) and 'user_count' in values:
            count = forms.parse_int(values.get('user_count') or 0)
        users = make_users(cipher, count) if count else None
        if values.get('users'):
            users = {name: secret or (gen.ss2022_psk(cipher) if is_2022(cipher) else gen.random_password())
                     for name, secret in forms.parse_map(values['users']).items()}
        if is_2022(cipher):
            password = forms.text(values, 'password') or gen.ss2022_psk(cipher)
        elif users:
            password = ""
        else:
            password = forms.text(values, 'password') or gen.random_uuid()

        plugin = values.get('plugin') or 'none'
        plugin_config = None
        if plugin == 'obfs':
            plugin_config = obfs_config(values.get('obfs_mode') or 'http', forms.text(values, 'obfs_host'))
        elif plugin in CAMOUFLAGE_PLUGINS:
            plugin_config = security.camouflage_config(plugin, forms.text(values, 'camouflage_target'), forms.kept_password(keys, plugin))
        elif plugin == 'kcp':
            plugin_config = kcp_config(values.get('kcp_mode') or 'fast', values.get('kcp_crypt') or 'aes',
                                       forms.text(values, 'kcp_key') or None)
        mux = forms.build_mux(self, values, self.mux_available(values))
        return self.make_options(cipher, self.form_port(values), password=password, users=users, plugin=plugin,
                                 plugin_config=plugin_config, mux=mux, name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        cipher = opts.get('cipher')
        if cipher not in CIPHERS:
            return [tr('加密方法无效')]
        users = opts.get('users')
        if users and not supports_multi_user(cipher):
            errors.append(tr('{cipher} 不支持多用户').format(cipher=cipher))
        if users and len(users) > MAX_USERS:
            errors.append(tr('用户数量不能超过 {MAX_USERS}').format(MAX_USERS=MAX_USERS))
        if is_2022(cipher):
            error = validators.ss2022_password_error(opts.get('password') or '', gen.ss2022_psk_length(cipher))
            if error:
                errors.append(error)
            for user, user_password in (users or {}).items():
                if validators.ss2022_password_error(user_password, gen.ss2022_psk_length(cipher)):
                    errors.append(tr('用户 {user} 的密码必须是 {v0} 字节数据的 base64 编码').format(user=user, v0=gen.ss2022_psk_length(cipher)))
        elif not users and not opts.get('password'):
            errors.append(tr('密码不能为空'))
        plugin = opts.get('plugin')
        if plugin not in PLUGIN_LABELS:
            errors.append(tr('传输协议无效'))
        elif plugin != 'none' and not opts.get('plugin_config'):
            errors.append(tr('缺少插件配置'))
        elif plugin == 'obfs' and opts['plugin_config'].get('mode') not in OBFS_MODES:
            errors.append(tr('混淆模式只能是 http 或 tls'))
        if plugin == 'kcp' and opts.get('mux'):
            errors.append(tr('KCP 自带多路复用, 不能再启用 sing-mux'))
        return errors

    def build_listener(self, opts):
        listener = {
            'name': self.name_of(opts),
            'type': 'shadowsocks',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'cipher': opts['cipher'],
            'password': opts['password'],
            'udp': True
        }
        if opts['users']:
            listener['users'] = opts['users']

        plugin, plugin_config = opts['plugin'], opts['plugin_config']
        if plugin == 'obfs':
            listener['simple-obfs'] = {'enable': True, 'mode': plugin_config['mode']}
        elif plugin in CAMOUFLAGE_PLUGINS:
            listener.update(security.camouflage_listener_fields(plugin_config))
        elif plugin == 'kcp':
            listener['kcp-tun'] = plugin_config
        listener.update(tp.mux_listener_fields(opts['mux']))
        return listener

    def build_client(self, opts, public_ip):
        cipher, port = opts['cipher'], opts['port']
        plugin, plugin_config = opts['plugin'], opts['plugin_config']
        suffix = "" if plugin == 'none' else f"-{PLUGIN_LABELS[plugin].split(' ')[0]}"

        # 每个用户一份客户端配置; 2022 多用户的客户端密码为 "服务器PSK:用户PSK"
        if opts['users']:
            accounts = []
            for user, user_password in opts['users'].items():
                client_password = f"{opts['password']}:{user_password}" if is_2022(cipher) else user_password
                accounts.append((f"{public_ip}|SS{suffix}|{user}", client_password))
        else:
            accounts = [(f"{public_ip}|SS{suffix}", opts['password'])]

        proxies, uris = [], []
        for tag, client_password in accounts:
            proxy = {
                'name': tag,
                'type': 'ss',
                'server': public_ip,
                'port': port,
                'cipher': cipher,
                'password': client_password,
                'udp': True,
            }
            proxy.update(client_plugin_fields(plugin, plugin_config))
            proxy.update(tp.mux_client_fields(opts['mux']))
            proxies.append(proxy)

            uri = share_link(cipher, client_password, public_ip, port, plugin, plugin_config, tag)
            if uri:
                uris.append(uri)

        notes = []
        if plugin == 'kcp':
            notes.append(tr('KCP 使用 UDP 协议, 可显著提升不稳定网络下的速度'))
        if plugin != 'none':
            notes.append(tr('确保客户端支持 {v0} 插件(mihomo 内核均已内置)').format(v0=proxies[0].get('plugin')))
            if not uris:
                notes.append(tr('该插件没有通用的分享链接格式, 请使用 YAML 配置'))
        return ClientArtifacts("Shadowsocks", proxies, uris, notes=notes, firewall=('tcp', 'udp'))

    def summary(self, opts):
        plugin, plugin_config = opts['plugin'], opts['plugin_config']
        result = {
            tr('加密方法'): opts['cipher'],
            tr('端口'): opts['port'],
            tr('密码'): opts['password'] if opts['password'] else tr('(多用户)'),
            tr('用户'): ", ".join(opts['users']) if opts['users'] else tr('单用户'),
            tr('传输协议'): PLUGIN_LABELS[plugin],
        }
        if plugin == 'obfs':
            result[tr('混淆')] = f"{plugin_config['mode']} ({plugin_config['host']})"
        elif plugin in CAMOUFLAGE_PLUGINS:
            result[tr('伪装目标')] = plugin_config['dest']
        elif plugin == 'kcp':
            result.update({tr('KCP模式'): plugin_config['mode'], tr('加密方式'): plugin_config['crypt']})
        result[tr('多路复用')] = tp.mux_summary(opts['mux'])
        return result
