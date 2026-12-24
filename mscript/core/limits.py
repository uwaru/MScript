"""配置项允许的写法, 以及什么时候必须填写: 保存表单时就指出 mihomo 不接受的内容

CHECKS 和 NEEDED 的键是配置项的位置, 依次按 "类型 完整位置"、完整位置、最后一段查找; 只用于其中一种时前面加 "入站 " 或 "线路 "。
"""

from __future__ import annotations

from mscript.i18n import tr

import re
from dataclasses import replace

from . import validators
from .forms import text
from .options import path_of

_HIDDEN = ('shadow-tls', 'restls', 'jls')
SS2022_KEYS = {'2022-blake3-aes-128-gcm': 16, '2022-blake3-aes-256-gcm': 32, '2022-blake3-chacha20-poly1305': 32}


def _pattern(pattern, message):
    """整段文字要符合正则"""
    return lambda value, values, ctx: None if re.fullmatch(pattern, str(value).strip()) else message


def _each(check):
    """列表中的每一项都要符合"""
    return lambda items, values, ctx: next((error for item in items for error in [check(item, values, ctx)] if error), None)


def _fingerprint(value, values, ctx):
    return None if re.fullmatch(r'[0-9a-fA-F]{64}', str(value).replace(':', '').strip()) else tr('要填写证书的 SHA-256 指纹, 64 位十六进制')


def _shadowsocks_password(value, values, ctx):
    """2022 系列的密码是固定长度的密钥, 多级密钥用冒号分隔"""
    length = SS2022_KEYS.get(values.get('cipher'))
    if length is None:
        return None
    return next((error for part in str(value).split(':') for error in [validators.ss2022_password_error(part, length)] if error), None)


def _inbound_password(value, values, ctx):
    if values.get('cipher') not in SS2022_KEYS and text(values, 'users'):
        return tr('这种加密方法有单独的用户时, 这里要留空')
    return _shadowsocks_password(value, values, ctx)


def _sudoku_table(value, values, ctx):
    symbols = sorted(str(value).replace(' ', '').lower())
    return None if symbols == sorted('xxppvvvv') else tr('要用 2 个 x、2 个 p 和 4 个 v 组成, 如 xpxvvpvv')


def _snell_version(value, values, ctx):
    return tr('版本 1 和 2 不能转发 UDP, 请换成更新的版本或关闭「转发 UDP」') if values.get('udp') and value in ('', 1, 2) else None


def _snell_key(value, values, ctx):
    return tr('版本 6 的密钥要有 12 到 255 个字符') if values.get('version') == 6 and not 12 <= len(str(value).encode()) <= 255 else None


def _reserved(items, values, ctx):
    return None if not items or len(items) == 3 and all(str(item).isdigit() and int(item) < 256 for item in items) else tr('要填写三个 0 到 255 的数字, 如 209,98,59')


def _port_range(value, values, ctx):
    return tr('端口和端口范围只能填一个') if values.get('port') not in (None, '') else None


def _pem(value, values, ctx):
    return None if '-----BEGIN' in str(value) else tr('要粘贴完整的内容, 从 -----BEGIN 开始')


def _plain_inbound(value, values, ctx):
    if value != 'none' or values.get('allow-insecure') or values.get('ss-option__enabled') or text(values, 'decryption') not in ('', 'none'):
        return None
    return tr('没有加密也没有伪装时, mihomo 不会启动它; 确实需要的话打开下面的「允许不加密」')


def _tcp_disguise(value, values, ctx):
    udp = values.get('mkcp-config__enable') or values.get('mekya-config__enable')
    return tr('ShadowTLS、Restls 和 JLS 不能和 mKCP、Mekya 一起用') if udp and value in _HIDDEN else None


def _padding_place(value, values, ctx):
    on = values.get('xhttp-opts__x-padding-obfs-mode') or values.get('xhttp-config__x-padding-obfs-mode')
    return tr('打开「填充混淆」后要选择填充放在哪里') if on and not value else None


def _padding_name(group, *places):
    """填充放在这些位置时需要一个名称"""
    return lambda values: bool(values.get(f"{group}__x-padding-obfs-mode")) and values.get(f"{group}__x-padding-placement") in places


def _shadow_tls_login(version):
    return lambda values: values.get('_security') == 'shadow-tls' and values.get('shadow-tls__version') == version


_range = _pattern(r'\d+(-\d+)?', tr('要填写数字或范围, 如 16 或 16-32'))
_encryption = _pattern(r'none|mlkem768x25519plus\.(native|xorpub|random)\.[\w.-]+', tr('格式不正确, 应该以 mlkem768x25519plus. 开头'))
_segment = _pattern(r'/*[A-Za-z0-9_-]+/*', tr('只能有一段, 可以用字母、数字、_ 和 -'))

CHECKS = {
    'fingerprint': _fingerprint,
    'ss password': _shadowsocks_password, 'shadowsocks password': _inbound_password,
    'encryption': _encryption, 'httpmask.path-root': _segment,
    'custom-table': _sudoku_table, 'custom-tables': _each(_sudoku_table),
    '线路 snell version': _snell_version, 'snell psk': _snell_key,
    'reserved': _reserved,
    '入站 vmess _security': _tcp_disguise,
    'x-padding-placement': _padding_place,
    'ws-path': lambda value, values, ctx: validators.web_path_error(value, rooted=True),
    **dict.fromkeys(('入站 vless _security', '入站 trojan _security', '入站 anytls _security'), _plain_inbound),
    'explicit-nonce-ciphersuites': _each(_pattern(r'\d+', tr('请输入整数'))),
    'mekya-opts.url': _pattern(r'https?://[^/\s]+.*', tr('要填写以 http:// 或 https:// 开头的网址')),
    'realm-opts.server-url': _pattern(r'https?://[^/\s]+.*', tr('要填写以 http:// 或 https:// 开头的网址')),
    'openvpn ca': _pem, 'openvpn cert': _pem, 'openvpn key': _pem,
    'openvpn tls-auth': _pem, 'openvpn tls-crypt': _pem, 'openvpn tls-crypt-v2': _pem,
    'mieru port-range': _port_range, 'traffic-pattern': lambda value, values, ctx: validators.base64_error(value),
    'tcp-fallback-relay': _pattern(r'.+:\d+', tr('写成 地址:端口, 如 127.0.0.1:6553')),
    'zerotier network': _pattern(r'[0-9a-fA-F]{16}', tr('网络 ID 是 16 位十六进制, 如 8056c2e21c000001')),
    'quic-versions': _each(_pattern(r'v?[12]', tr('只能填写 v1 和 v2'))),
    **dict.fromkeys(('sc-max-each-post-bytes', 'sc-min-posts-interval-ms', 'max-concurrency', 'c-max-reuse-times', 'h-max-request-times',
                     'h-max-reusable-secs', 'x-padding-bytes', 'reuse-settings.max-connections'), _range),
}

_filled = lambda *keys: lambda values: any(text(values, key) if not isinstance(values.get(key), (list, int)) else values.get(key) for key in keys)
_empty = lambda *keys: lambda values: not _filled(*keys)(values)
_is = lambda key, *names: lambda values: values.get(key) in names

NEEDED = {
    **{f"{group}.x-padding-key": _padding_name(group, 'queryInHeader', 'query', 'cookie') for group in ('xhttp-opts', 'xhttp-config')},
    **{f"{group}.x-padding-header": _padding_name(group, 'queryInHeader', 'header') for group in ('xhttp-opts', 'xhttp-config')},
    'shadow-tls.users': _shadow_tls_login(3), 'shadow-tls.password': _shadow_tls_login(2),
    'shadowsocks password': _empty('users'), 'realm-opts.server-url': _filled('realm-opts__enable'), 'realm-opts.realm-id': _filled('realm-opts__enable'),
    '入站 hysteria2 realm-opts.stun-servers': _filled('realm-opts__enable'),
    'client-auth-cert': _is('client-auth-type', 'verify-if-given', 'require-and-verify'),
    'plugin-opts.host': _is('plugin', *_HIDDEN), 'plugin-opts.password': _is('plugin', 'restls', 'jls'),
    'obfs-opts.host': _is('obfs-opts__mode', *_HIDDEN), 'obfs-opts.password': _is('obfs-opts__mode', 'restls', 'jls'),
    'mieru port': _empty('port-range'), 'mieru port-range': _empty('port'),
    'hysteria2 port': _empty('ports'), 'hysteria2 ports': _empty('port'),
    'ss-option.password': _filled('ss-option__enabled'), 'easytier peers': _empty('listeners'),
    'easytier local-private-key': _filled('local-public-key'),
    'wireguard server': _empty('peers'), 'wireguard port': _empty('peers'), 'wireguard public-key': _empty('peers'), 'wireguard ip': _empty('ipv6'), 'masque ip': _empty('ipv6'),
    'openvpn username': _empty('cert', 'key'), 'openvpn cert': _filled('key'), 'openvpn key': _filled('cert'),
    'rematch target-rematch-name': _empty('target-sub-rule'),
}


def _find(table, kind, path):
    return table.get(f"{kind} {path}") or table.get(path) or table.get(path.rpartition('.')[2])


def apply(kind, fields, inbound=False):
    """给字段加上写法检查和必填条件; 证书和私钥要一起填写

    Args:
        kind: 线路或入站的类型
    """
    result, keys = [], {f.key for f in fields}
    for f in fields:
        path = ".".join(path_of(f))
        partner = {'certificate': 'private-key', 'private-key': 'certificate'}.get(path_of(f)[-1])
        partner = f.key[:-len(path_of(f)[-1])] + partner if partner else None
        needed = NEEDED.get(f"{kind} {path}") or NEEDED.get(path) or (_filled(partner) if partner in keys else None)
        side = "入站" if inbound else "线路"
        check = CHECKS.get(f"{side} {kind} {path}") or _find(CHECKS, kind, path)
        needed = NEEDED.get(f"{side} {kind} {path}") or needed
        result.append(replace(f, check=f.check or check, needed=f.needed or needed))
    return result
