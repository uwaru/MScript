"""已部署节点的编辑: 部署表单以外的设置(更多用户、更多端口、入站的其它选项)以及它们对客户端配置的影响

这些设置保存在节点的选项里, 与部署表单得到的选项放在一起:
    more_ports   除主端口外的端口, 如 '20000-30000'
    more_users   {用户名: 密码或 UUID}, 不包括第一个用户
    listener     listener 中改动过的其它设置(与 listener 结构相同的映射, None 表示删除)
"""

from __future__ import annotations

from mscript.i18n import tr

import base64
import copy
import json
from dataclasses import replace
from urllib.parse import quote

from . import forms, gen, inbounds, options, validators
from .errors import ValidationError
from .forms import Field
from .ports import find_port_conflict, port_ranges

KEYS = ('more_ports', 'more_users', 'listener')
PREFIX = 'x--'
SECTION_USERS = tr('用户')

# 两端必须一致的设置: listener 中的位置 → 客户端中的位置(None 表示同名)
_SAME = ('alpn', 'enable-pure-downlink', 'custom-table', 'custom-tables', 'obfs-min-packet-size', 'obfs-max-packet-size', 'quic-versions')
_XHTTP = ('host', 'mode', 'x-padding-bytes', 'x-padding-obfs-mode', 'x-padding-key', 'x-padding-header', 'x-padding-placement', 'x-padding-method',
          'uplink-http-method', 'session-placement', 'session-key', 'seq-placement', 'seq-key', 'uplink-data-placement', 'uplink-data-key', 'uplink-chunk-size')
_REALM = ('enable', 'server-url', 'token', 'realm-id', 'stun-servers')
_KCP_LOCAL = ('enable',)


# ============================= 服务端 =============================

def merge(base, changes):
    """把 changes 合并到 base(None 表示删除)"""
    for key, value in changes.items():
        if value is None:
            base.pop(key, None)
        elif isinstance(value, dict) and isinstance(base.get(key), dict):
            merge(base[key], value)
        elif isinstance(value, dict):
            base[key] = merge({}, value)
        else:
            base[key] = copy.deepcopy(value)
    return base


def user_options(protocol, opts, name, secret):
    """某个用户对应的选项(用来生成他的客户端配置)"""
    result = {key: value for key, value in opts.items() if key not in KEYS}
    result[protocol.secret_option] = secret
    if protocol.user_option:
        result[protocol.user_option] = name
    return result


def build_listener(protocol, opts):
    """服务端 listener, 包括部署表单以外的设置"""
    listener = protocol.build_listener(opts)
    if opts.get('more_ports'):
        listener['port'] = f"{opts['port']},{opts['more_ports']}"
    for name, secret in (opts.get('more_users') or {}).items():
        users = protocol.build_listener(user_options(protocol, opts, name, secret))['users']
        if isinstance(users, dict):
            listener['users'].update(users if protocol.user_option else {name: secret})
        else:
            listener['users'].append(dict(users[0], username=name))
    return merge(listener, opts.get('listener') or {})


# ============================= 客户端 =============================

def build_client(protocol, opts, public_ip):
    """客户端配置: 每个用户一份, 并带上两端必须一致的设置"""
    artifacts = protocol.build_client(opts, public_ip)
    for name, secret in (opts.get('more_users') or {}).items():
        other = protocol.build_client(user_options(protocol, opts, name, secret), public_ip)
        for proxy, uri in zip(other.proxies, other.uris or [None] * len(other.proxies)):
            title = f"{proxy['name']}|{name[:8] if protocol.user_option == 'uuid' else name}"
            artifacts.proxies.append(dict(proxy, name=title))
            if uri:
                artifacts.uris.append(rename_uri(uri, title))
    changes = opts.get('listener') or {}
    for proxy in artifacts.proxies:
        _mirror(proxy, changes)
        if opts.get('more_ports') and proxy['type'] == 'hysteria2':
            proxy['ports'] = f"{opts['port']},{opts['more_ports']}"
    if opts.get('more_ports') and protocol.key == 'hysteria2':
        ports = quote(f"{opts['port']},{opts['more_ports']}", safe=',-')
        artifacts.uris = [f"&mport={ports}#".join(uri.rsplit('#', 1)) for uri in artifacts.uris]
    if str(changes.get('client-auth-type') or '') in ('require-any', 'require-and-verify'):
        artifacts.notes.append(tr('服务端要求客户端证书: 在客户端节点里填写 certificate 和 private-key 才能连接'))
    return artifacts


def _mirror(proxy, changes):
    """服务端改过的、两端必须一致的设置同步到客户端"""
    def copy_to(target, source, keys):
        for key in keys:
            if source.get(key) is not None:
                proxy.setdefault(target, {})[key] = copy.deepcopy(source[key])
    for key in _SAME:
        if changes.get(key) is not None and (key != 'alpn' or 'alpn' in proxy):
            proxy[key] = copy.deepcopy(changes[key])
    if 'xhttp-opts' in proxy:
        copy_to('xhttp-opts', changes.get('xhttp-config') or {}, _XHTTP)
    kcp = changes.get('kcp-tun') or {}
    copy_to('plugin-opts', kcp, [key for key in kcp if key not in _KCP_LOCAL])
    copy_to('ss-opts', changes.get('ss-option') or {}, ('enabled', 'method', 'password'))
    copy_to('realm-opts', changes.get('realm-opts') or {}, _REALM)
    sni = (changes.get('jls-config') or changes.get('jls-upstream') or {}).get('sni')
    if sni:
        # JLS 两端的域名要一致; 用作插件时域名在插件的设置里
        target, key = next(((proxy[name], 'host') for name in ('plugin-opts', 'obfs-opts') if name in proxy),
                           (proxy, 'servername' if 'servername' in proxy else 'sni'))
        target[key] = sni
    script = (changes.get('res-tls') or {}).get('restls-script')
    place = next((key for key in ('restls-opts', 'plugin-opts', 'obfs-opts') if key in proxy), None)
    if script and place:
        proxy[place]['restls-script'] = script


def rename_uri(uri, name):
    """修改分享链接中的节点名称"""
    if uri.startswith('vmess://') and '#' not in uri:
        data = json.loads(base64.b64decode(uri[len('vmess://'):]))
        data['ps'] = name
        return "vmess://" + base64.b64encode(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()).decode()
    return f"{uri.rpartition('#')[0]}#{quote(name, safe='')}"


# ============================= 表单 =============================

def edit_fields(protocol, choices=None):
    """编辑节点的表单: 部署表单(名称和部署方式不能改) + 更多端口 + 更多用户 + 其它设置"""
    fields = []
    for f in protocol.edit_fields():
        if f.key in ('name', 'method'):
            continue
        fields.append(f)
        if f.key == 'port' and protocol.key != 'sudoku':
            fields.append(Field('more_ports', tr('更多端口'), section=f.section, placeholder="20000-30000",
                                check=lambda value, values, ctx: _more_ports_error(protocol, value, values, ctx),
                                help=tr('除了上面的端口, 还在这些端口上监听, 如 8443 或 20000-30000。Hysteria2 会自动在它们之间切换; 每个端口都会单独监听, 不要写太多。')))
    if protocol.secret_option:
        fields.append(Field('more_users', tr('更多用户'), 'map', section=SECTION_USERS, check=lambda value, v, ctx: _users_error(protocol, value, v),
                            help=tr('给每个人一个单独的密码: 每行写 名称: 密码, 冒号后面留空会自动生成。每个用户有自己的链接, 删掉一行他就连不上了。')
                            if protocol.user_option != 'uuid' else tr('给每个人一个单独的密码: 每行写 UUID: 密码, 冒号后面留空会自动生成。')))
    fields += [_prefixed(f) for f in inbounds.extra_fields(protocol.listener_type, choices)]
    return fields


def _prefixed(f):
    """其它设置中的字段名称加上前缀, 检查时按原来的名称取值"""
    own = lambda values: {**values, **{key[len(PREFIX):]: value for key, value in values.items() if key.startswith(PREFIX)}}
    return replace(f, key=PREFIX + f.key, check=f.check and (lambda value, values, ctx: f.check(value, own(values), ctx)),
                   needed=f.needed and (lambda values: f.needed(own(values))))


def _more_ports_error(protocol, value, values, ctx):
    error = inbounds.port_error(value)
    if error:
        return error
    main = port_ranges(values.get('port'))
    if main and any(low <= main[0][0] <= high for low, high in port_ranges(value)):
        return tr('不要包含上面的主端口')
    conflict = find_port_conflict(value, protocol.port_transports(values), ctx.listeners, exclude_name=ctx.editing) if ctx else None
    return tr('端口 {port} 已被 {name} 使用').format(port=value, name=conflict.get('name')) if conflict else None


def _users_error(protocol, value, values):
    try:
        users = forms.parse_map(value)
    except ValueError as e:
        return str(e)
    if protocol.user_option == 'uuid':
        return next((f"{name}: {error}" for name in users if (error := validators.uuid_error(name))), None)
    if protocol.user_option and values.get(protocol.user_option) in users:
        return tr('{name} 已经是第一个用户').format(name=values[protocol.user_option])
    return None


def extras(fields):
    return [f for f in fields if f.key.startswith(PREFIX)]


def form_values(protocol, opts, fields):
    """节点的选项 → 编辑表单的取值"""
    return {**protocol.form_values(opts), 'more_ports': opts.get('more_ports') or '', 'more_users': forms.format_map(opts.get('more_users') or {}),
            **options.read(extras(fields), build_listener(protocol, opts))}


def edited_options(protocol, opts, fields, values, keys):
    """编辑表单的取值 → 新的选项

    Args:
        opts: 原来的选项
        fields: edit_fields 的结果(经过 options.finish 等处理)
        values: 显示中的字段的取值
        keys: protocol.kept_keys(opts) 与新生成的密钥合并
    Raises:
        ValidationError
    """
    values = dict(values, name=protocol.name_of(opts))
    result = protocol.options_from_form(values, keys)
    more_ports = forms.text(values, 'more_ports')
    if more_ports:
        result['more_ports'] = more_ports
    users = forms.parse_map(values.get('more_users'))
    if users and protocol.secret_option:
        result['more_users'] = {name: secret or (gen.random_uuid() if protocol.secret_option == 'uuid' else gen.random_password())
                                for name, secret in users.items()}
    listener = _listener_changes(protocol, opts, result, extras(fields), values)
    if listener:
        result['listener'] = listener
    errors = inbounds.errors(build_listener(protocol, result))
    if errors:
        raise ValidationError(errors)
    return result


def _listener_changes(protocol, opts, result, fields, values):
    """部署表单以外改动过的设置(见 KEYS 中的 listener)"""
    before = options.read(fields, build_listener(protocol, opts))
    base = protocol.build_listener(result)
    changes = copy.deepcopy(opts.get('listener') or {})
    for f in fields:
        path = options.path_of(f)
        if options.changed(f, values, before):
            value = options.config_value(f, values, options.get_path(changes, path))
            if value not in (None, []):
                options.set_path(changes, path, value)
            elif options.get_path(base, path) is not None:
                options.set_path(changes, path, None)
            else:
                options.drop_path(changes, path)
    # 换了伪装或传输层之后, 原来那一种的设置不再保留
    return {key: value for key, value in changes.items() if not (isinstance(value, dict) and inbounds.needs_parent((key, '')) and key not in base)}
