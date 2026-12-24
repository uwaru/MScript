"""Sudoku: ED25519 密钥对或 UUID 共享密钥, HTTP 伪装(httpmask, 可过 CDN)"""

from __future__ import annotations

from mscript.i18n import tr

from .. import forms, gen, limits, validators
from .base import ClientArtifacts, Protocol, credential_error

HTTPMASK_LABELS = {
    'legacy': tr('legacy - 传统 HTTP 伪装 (默认, 直连)'),
    'stream': tr('stream - 分离流, 可套 CDN/反代'),
    'poll': tr('poll - 轮询, 可套 CDN/反代'),
    'auto': tr('auto - 先 stream 后 poll, 可套 CDN/反代'),
    'ws': tr('ws - WebSocket 隧道, 可套 CDN/反代'),
}
AEAD_METHODS = ('chacha20-poly1305', 'aes-128-gcm')
TABLE_TYPES = {
    'prefer_ascii': tr('prefer_ascii - 偏向 ASCII'),
    'prefer_entropy': tr('prefer_entropy - 偏向高熵'),
    'up_ascii_down_entropy': tr('up_ascii_down_entropy - 上行 ASCII / 下行高熵'),
    'up_entropy_down_ascii': tr('up_entropy_down_ascii - 上行高熵 / 下行 ASCII'),
}
KEY_TYPES = {
    'keypair': tr('ED25519 密钥对 (推荐, 服务端只保存公钥)'),
    'uuid': tr('UUID 共享密钥 (两端相同)'),
}
DEFAULT_PADDING_MIN = 1
DEFAULT_PADDING_MAX = 15


def normalize_path_root(path_root):
    """隧道路径前缀: 去掉首尾的 '/', 留空随机生成"""
    return (path_root or '').strip().strip('/') or gen.random_hex(4)


def httpmask(opts):
    """服务端/客户端共用的 httpmask 字段(每次返回新的字典)"""
    mask = {'disable': False, 'mode': opts['httpmask_mode']}
    if opts['path_root']:
        mask['path-root'] = opts['path_root']
    return mask


class Sudoku(Protocol):
    key = 'sudoku'
    name = 'Sudoku'
    description = tr('Sudoku 协议 - ED25519 密钥, 带 HTTP 伪装(可过 CDN)')
    listener_name = 'sudoku-in-1'
    listener_type = 'sudoku'
    form_options = {'aead_method': 'aead_method', 'padding_min': 'padding_min', 'padding_max': 'padding_max', 'table_type': 'table_type',
                    'httpmask_mode': 'httpmask_mode', 'path_root': 'path_root'}

    def make_options(self, port, server_key=None, client_key=None, aead_method='chacha20-poly1305',
                     padding_min=DEFAULT_PADDING_MIN, padding_max=None, table_type='prefer_ascii',
                     httpmask_mode='legacy', path_root=None, name=None):
        """
        Args:
            server_key / client_key: 密钥对时服务端为公钥、客户端为私钥(见 core.keys.parse_sudoku_keypair);
                                     都留空时生成 UUID 共享密钥
            padding_max: 留空时为 max(15, padding_min)
            path_root: 非 legacy 模式的隧道路径前缀, 留空随机生成
        """
        if not server_key and not client_key:
            server_key = client_key = gen.random_uuid()
        padding_min = int(padding_min)
        opts = {
            'port': port,
            'server_key': server_key,
            'client_key': client_key or server_key,
            'aead_method': aead_method,
            'padding_min': padding_min,
            'padding_max': int(padding_max) if padding_max is not None else max(DEFAULT_PADDING_MAX, padding_min),
            'table_type': table_type,
            'httpmask_mode': httpmask_mode,
            'path_root': None if httpmask_mode == 'legacy' else normalize_path_root(path_root),
        }
        if name:
            opts['name'] = name
        return self.check(opts)

    def extra_fields(self):
        def padding_max_check(value, values, ctx):
            try:
                minimum = forms.parse_int(values.get('padding_min'))
            except ValueError:
                minimum = 0
            return validators.int_range_error(value, minimum, 100)

        return [
            forms.Field('key_type', tr('密钥类型'), 'select', default='keypair', choices=list(KEY_TYPES.items())),
            forms.Field('aead_method', tr('AEAD 加密方式'), 'select', default='chacha20-poly1305',
                        choices=[(m, m) for m in AEAD_METHODS]),
            forms.Field('padding_min', tr('最小填充比例'), 'int', default=DEFAULT_PADDING_MIN,
                        check=lambda v, values, ctx: validators.int_range_error(v, 0, 100)),
            forms.Field('padding_max', tr('最大填充比例'), 'int', default=DEFAULT_PADDING_MAX, check=padding_max_check,
                        help=tr('不能小于最小填充比例, 最大 100')),
            forms.Field('table_type', tr('编码表类型'), 'select', default='prefer_ascii', choices=list(TABLE_TYPES.items()),
                        help=tr('需与客户端一致')),
            forms.Field('httpmask_mode', tr('HTTP 伪装 (httpmask)'), 'select', default='legacy',
                        choices=list(HTTPMASK_LABELS.items())),
            forms.Field('path_root', tr('隧道路径前缀'), placeholder=forms.RANDOM_PLACEHOLDER,
                        check=limits.CHECKS['httpmask.path-root'],
                        visible=lambda values: values.get('httpmask_mode', 'legacy') != 'legacy'),
        ]

    def extra_key_requests(self, values):
        return [('sudoku',)] if values.get('key_type', 'keypair') == 'keypair' else []

    def form_values(self, opts):
        return dict(super().form_values(opts), key_type='uuid' if opts['server_key'] == opts['client_key'] else 'keypair')

    def kept_keys(self, opts):
        if opts['server_key'] == opts['client_key']:
            return {'shared': opts['server_key']}
        return {'sudoku': (opts['client_key'], opts['server_key'])}

    def options_from_form(self, values, keys):
        """密钥对生成失败(keys['sudoku'] 为 None)或选择 UUID 时使用 UUID 共享密钥"""
        server_key = client_key = None
        if values.get('key_type', 'keypair') == 'uuid':
            server_key = client_key = keys.get('shared')
        elif keys.get('sudoku'):
            client_key, server_key = keys['sudoku']
        return self.make_options(self.form_port(values), server_key=server_key, client_key=client_key,
                                 aead_method=values.get('aead_method') or 'chacha20-poly1305',
                                 padding_min=forms.parse_int(values['padding_min']),
                                 padding_max=forms.parse_int(values['padding_max']),
                                 table_type=values.get('table_type') or 'prefer_ascii',
                                 httpmask_mode=values.get('httpmask_mode') or 'legacy',
                                 path_root=forms.text(values, 'path_root') or None, name=self.form_name(values))

    def _validate(self, opts):
        errors = []
        for key, label in (('server_key', tr('服务端 key')), ('client_key', tr('客户端 key'))):
            error = credential_error(opts.get(key), label)
            if error:
                errors.append(error)
        if opts.get('aead_method') not in AEAD_METHODS:
            errors.append(tr('AEAD 加密方式无效'))
        error = validators.int_range_error(opts.get('padding_min'), 0, 100)
        if error:
            errors.append(tr('最小填充比例: {error}').format(error=error))
        else:
            error = validators.int_range_error(opts.get('padding_max'), int(opts['padding_min']), 100)
            if error:
                errors.append(tr('最大填充比例: {error}').format(error=error))
        if opts.get('table_type') not in TABLE_TYPES:
            errors.append(tr('编码表类型无效'))
        if opts.get('httpmask_mode') not in HTTPMASK_LABELS:
            errors.append(tr('HTTP 伪装模式无效'))
        return errors

    def build_listener(self, opts):
        return {
            'name': self.name_of(opts),
            'type': 'sudoku',
            'port': opts['port'],
            'listen': '0.0.0.0',
            'key': opts['server_key'],
            'aead-method': opts['aead_method'],
            'padding-min': opts['padding_min'],
            'padding-max': opts['padding_max'],
            'table-type': opts['table_type'],
            'handshake-timeout': 5,
            'enable-pure-downlink': False,
            'httpmask': httpmask(opts),
        }

    def build_client(self, opts, public_ip):
        proxy = {
            'name': f"Sudoku|{public_ip}",
            'type': 'sudoku',
            'server': public_ip,
            'port': opts['port'],
            'key': opts['client_key'],
            'aead-method': opts['aead_method'],
            'padding-min': opts['padding_min'],
            'padding-max': opts['padding_max'],
            'table-type': opts['table_type'],
            'httpmask': httpmask(opts),
            'enable-pure-downlink': False,
        }
        notes = []
        if opts['httpmask_mode'] != 'legacy':
            notes.append(tr('如果通过 CDN/反代访问: 客户端 server 改为 CDN 域名, 并在 httpmask 中设置 tls: true 和 host: <CDN 域名>; 服务端端口需要是 CDN 支持回源的端口'))
        return ClientArtifacts("Sudoku", [proxy], notes=notes, firewall=('tcp',))

    def summary(self, opts):
        return {
            tr('端口'): opts['port'],
            tr('服务端 key'): opts['server_key'],
            tr('客户端 key'): opts['client_key'],
            "AEAD": opts['aead_method'],
            tr('填充比例'): f"{opts['padding_min']}-{opts['padding_max']}",
            tr('编码表'): opts['table_type'],
            tr('HTTP 伪装'): opts['httpmask_mode'] + (tr(' (路径前缀 /{v0}/)').format(v0=opts['path_root']) if opts['path_root'] else ""),
        }
