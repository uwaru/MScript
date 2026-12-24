"""配置条目与表单取值之间的转换

一个字段(forms.Field)对应条目中的一个位置(path); 保存时只写入改动过的项, 其它内容保持原样。
字段可以用一行声明生成, 见 declare()。
"""

from __future__ import annotations

from mscript.i18n import tr

import copy
import re
from dataclasses import dataclass, field, replace

from . import gen, yamlio
from .forms import Field, format_map, optional_int, parse_list, parse_map, text
from .labels import CHOICE_LABELS, HELP, LABELS

# 清空后写成 [] 的列表: 删除这一项时 mihomo 会使用自己的默认值
EMPTY_LISTS = ('fake-ip-filter', 'dns-hijack')


# mihomo 认识的顶层键; 其它的会被忽略, 不会报错
TOP_KEYS = frozenset("""
    port socks-port redir-port tproxy-port mixed-port ss-config vmess-config inbound-tfo inbound-mptcp authentication skip-auth-prefixes lan-allowed-ips
    lan-disallowed-ips allow-lan bind-address mode unified-delay log-level ipv6 external-controller external-controller-routing-mark
    external-controller-pipe external-controller-unix external-controller-tls external-controller-cors external-ui external-ui-url external-ui-name
    external-doh-server secret interface-name routing-mark tunnels geo-auto-update geo-update-interval geodata-mode geodata-loader geosite-matcher
    tcp-concurrent find-process-mode global-client-fingerprint global-ua etag-support keep-alive-idle keep-alive-interval disable-keep-alive
    proxy-providers rule-providers proxies proxy-groups rules sub-rules listeners hosts dns ntp tun tuic-server iptables experimental profile geox-url
    sniffer tls clash-for-android
""".split())


# ============================= 位置 =============================

def path_of(f):
    return (f.key,) if f.path is None else f.path


def get_path(data, path, default=None):
    for part in path:
        if not isinstance(data, dict) or part not in data:
            return default
        data = data[part]
    return data


def set_path(data, path, value):
    for part in path[:-1]:
        if not isinstance(data.get(part), dict):
            data[part] = {}
        data = data[part]
    data[path[-1]] = value


def drop_path(data, path):
    """删除一项, 上层因此变空时一起删除"""
    parents = [data]
    for part in path[:-1]:
        if not isinstance(parents[-1].get(part), dict):
            return
        parents.append(parents[-1][part])
    parents[-1].pop(path[-1], None)
    for index in range(len(parents) - 1, 0, -1):
        if parents[index]:
            break
        del parents[index - 1][path[index - 1]]


# ============================= 特殊格式 =============================
#   comma            {名称: 一个或逗号分隔的几个}   有逗号时写成列表
#   bars             {名称: [内容]}               几个内容用 | 分隔
#   pairs            ["用户名:密码"]
#   users(a,b)       [{a: 名称, b: 内容}]          内容留空时随机生成; 条目中的其它键保持不变
#   rows(a,b)        [{a: 名称, b: 内容}]          同上, 内容可以留空
#   secrets          {名称: 密码}                  密码留空时随机生成
#   number           纯数字时写成数字

def _users_keys(codec):
    match = re.fullmatch(r'(?:users|rows)\(([\w-]+),([\w-]+)\)', codec)
    return match.groups() if match else None


def _random_secret(key):
    return gen.random_uuid() if key == 'uuid' else gen.random_password()


def _load_map(raw, codec):
    keys = _users_keys(codec)
    if keys:
        items = {str(item.get(keys[0]) or f"user{index}"): item.get(keys[1], '') for index, item in enumerate(raw or [], 1)
                 if isinstance(item, dict)}
    elif codec == 'pairs':
        items = dict(str(item).partition(':')[::2] for item in raw or [])
    elif isinstance(raw, dict):
        joiner = ' | ' if codec == 'bars' else ', '
        items = {key: joiner.join(str(v) for v in value) if isinstance(value, list) else value for key, value in raw.items()}
    else:
        items = {}
    return format_map(items)


def _dump_map(value, codec, old=None):
    """表单文字 → 配置内容; 没有改动的项使用 old 中原来的写法"""
    items = parse_map(value)
    keys = _users_keys(codec)
    if keys:
        known = {str(item.get(keys[0])): item for item in old or [] if isinstance(item, dict)}
        extra = {key: v for key, v in next(iter(known.values()), {}).items() if key not in keys}
        return [dict(known.get(name) or {keys[0]: name, **{keys[1]: None}, **extra}, **{keys[1]: secret or ('' if codec.startswith('rows') else _random_secret(keys[1]))})
                for name, secret in items.items()] or None
    if codec == 'pairs':
        return [f"{name}:{secret or _random_secret('')}" for name, secret in items.items()] or None
    before = old if isinstance(old, dict) else {}
    shown = parse_map(_load_map(before, codec)) if before else {}
    result = {}
    for name, item in items.items():
        if shown.get(name) == item:
            result[next(key for key in before if str(key) == name)] = before[next(key for key in before if str(key) == name)]
        elif codec == 'bars':
            result[name] = parse_list(item, '|')
        elif codec == 'comma' and ',' in item:
            result[name] = parse_list(item)
        else:
            result[name] = item or (_random_secret('') if codec == 'secrets' else '')
    return result or None


# ============================= 取值 =============================

def _plain(value):
    return yamlio.to_plain(value)


def field_value(f, raw):
    """配置中的值 → 表单取值"""
    raw = _plain(raw)
    if f.kind == 'bool':
        return bool(raw) if raw is not None else bool(f.default)
    if f.kind == 'list':
        if raw is None:
            return [str(item) for item in f.default or []]
        return [str(item) for item in raw] if isinstance(raw, list) else parse_list(raw)
    if f.kind == 'multi':
        return list(f.default or []) if raw is None else list(raw) if isinstance(raw, list) else parse_list(raw)
    if f.kind == 'int':
        return raw if raw is not None else f.default
    if f.kind == 'map':
        return _load_map(raw, f.codec) if raw is not None else f.default or ''
    if f.kind == 'yaml':
        return yamlio.dump_block(raw).strip('\n') if raw not in (None, [], {}) else f.default or ''
    if raw is None:
        return f.default if f.default is not None else ''
    if f.kind == 'select':
        # mihomo 不区分这些取值的大小写
        return next((value for value, _ in f.options({}) if str(value).lower() == str(raw).lower()), raw)
    return str(raw)


def config_value(f, values, old=None):
    """表单取值 → 配置中的值; 空值返回 None(表示删除该项)"""
    if f.kind == 'bool':
        return bool(values.get(f.key))
    if f.kind == 'list':
        items = parse_list(values.get(f.key), f.sep)
        return [int(item) if item.isdigit() else item for item in items] if f.key.endswith('ports') or f.codec == 'number' else items
    if f.kind == 'multi':
        return list(values.get(f.key) or [])
    if f.kind == 'int':
        return optional_int(values, f.key) if f.optional else int(values.get(f.key))
    if f.kind == 'map':
        return _dump_map(values.get(f.key), f.codec, _plain(old))
    if f.kind == 'yaml':
        return _plain(yamlio.loads(values.get(f.key) or '')) or None
    if f.kind == 'area':
        content = str(values.get(f.key) or '').strip('\n')
        return content + "\n" if '\n' in content else content.strip() or None
    if f.kind == 'text':
        value = text(values, f.key) or None
        return int(value) if value and f.codec == 'number' and value.isdigit() else value
    return None if values.get(f.key) == '' else values.get(f.key)


def changed(f, values, initial):
    """表单中这一项改过; 隐藏的项没有取值, 视为没有改动"""
    if f.key not in values:
        return False
    if f.kind in ('map', 'yaml', 'area') or f.load:
        return values.get(f.key) != initial.get(f.key)
    try:
        return config_value(f, values) != config_value(f, initial)
    except (TypeError, ValueError):
        return True


def value_of(f, data, missing=None):
    """一个字段在条目中的取值

    Args:
        missing: 条目中没有写时 mihomo 实际使用的值(与字段的默认值不同时才需要给出)
    """
    if f.load:
        return f.load(data)
    if missing and f.key in missing:
        f = replace(f, default=missing[f.key])
    return field_value(f, get_path(data, path_of(f)))


def read(fields, data, missing=None):
    """条目 → 表单取值; 没有「默认」可选的下拉框还没有显示时, 先选好第一项"""
    values = {f.key: value_of(f, data, missing) for f in fields}
    for f in fields:
        if f.kind == 'select' and f.path is not None and not callable(f.choices) and values[f.key] == '' and not f.is_visible(values):
            values[f.key] = next((value for value, _ in f.options(values)), '')
    return values


def write(fields, data, values, initial=None):
    """把表单取值写入 data(直接修改); initial 为 None 时写入所有显示的项, 否则只写入改动过的项和刚出现的必选项"""
    chosen = [f for f in fields if f.key in values and (initial is None or changed(f, values, initial) or _appeared(f, data, values, initial))]
    for f in chosen:
        if f.apply:
            f.apply(data, values[f.key])
    for f in chosen:
        if f.load or f.apply:
            continue
        path = path_of(f)
        value = config_value(f, values, get_path(data, path))
        if initial is None and value == field_value_default(f) and not f.required:
            continue
        if value is None or value == [] and (initial is None or f.key not in EMPTY_LISTS):
            drop_path(data, path)
        else:
            set_path(data, path, value)
    return data


def _appeared(f, data, values, initial):
    """刚刚显示出来、没有「默认」可选的下拉框, 配置中还没有写"""
    return (f.kind == 'select' and f.path is not None and not f.load and get_path(data, f.path) is None
            and '' not in [value for value, _ in f.options(values)] and not f.is_visible({**initial, ALL_KEY: True}))


def field_value_default(f):
    """新条目中不需要写出的值: 开关的关、与 mihomo 默认相同的开"""
    return bool(f.default) if f.kind == 'bool' and f.path is not None else None


def edit(fields, base, values, initial=None):
    """编辑条目, 返回新的内容; base 为 None 时是新条目"""
    if initial is None and base is not None:
        initial = read(fields, base)
    return write(fields, copy.deepcopy(base) if base else {}, values, initial)


# ============================= 声明 =============================

@dataclass
class Choices:
    """声明中需要的可选项: 出站(代理和代理组)、子规则、规则集合、代理集合的名称"""
    targets: list = field(default_factory=list)
    sub_rules: list = field(default_factory=list)
    rule_sets: list = field(default_factory=list)


_TOKEN = re.compile(r'(?P<path>[\w.-]+?)(?::(?P<kind>[a-z]+)(?P<arg>\([\w,-]*\))?)?(?:=(?P<choices>[^\s*]*))?(?P<required>\*)?$')
_KINDS = {'on': 'bool', 'lines': 'list', 'numbers': 'list', 'num': 'text', 'comma': 'map', 'bars': 'map', 'pairs': 'map', 'users': 'map', 'rows': 'map',
          'secrets': 'map', 'out': 'select', 'sub': 'select', 'tri': 'select'}
ALL_KEY = '_all'


def label_of(path, scope=''):
    """配置项的名称: 先按 scope 和完整位置查找, 再按最后一段"""
    return LABELS.get(".".join((scope, *path))) or LABELS.get(".".join(path)) or LABELS.get(".".join(path[-2:])) or LABELS.get(path[-1]) or path[-1]


def declare(spec, section, choices=None, visible=None, advanced=False, prefix='', scope=''):
    """一行声明 → 字段列表

    声明用空白分隔, 每一项的格式是  位置[:类型][=选项|选项][*]
        位置    如 ws-opts.path; prefix 加在前面
        类型    int、bool、on(默认开启)、tri(不修改 / 开启 / 关闭)、list(逗号分隔)、lines(每行一项)、numbers(数字列表)、num(数字或文字)、area、yaml、
                map、comma、bars、pairs、secrets、users(键,键)、rows(键,键)(见「特殊格式」)、out(选出站)、sub(选子规则); 不写时是文字
        *       必填
    scope 用来区分不同条目里同名的配置项, 只影响名称和说明。
    """
    choices, result = choices or Choices(), []
    for token in spec.split():
        match = _TOKEN.match(token)
        path = tuple((prefix + match['path']).split('.'))
        kind, required = match['kind'] or ('select' if match['choices'] is not None else 'text'), bool(match['required'])
        options, codec = (), ''
        if kind == 'out':
            options = [('', tr('不指定'))] + [(name, name) for name in [*choices.targets, 'DIRECT']]
        elif kind == 'tri':
            options = [('', tr('不修改')), (True, tr('开启')), (False, tr('关闭'))]
        elif kind == 'sub':
            options = [('', tr('不指定'))] + [(name, name) for name in choices.sub_rules]
        elif match['choices'] is not None:
            values = match['choices'].split('|')
            values = [int(value) for value in values] if all(value.isdigit() for value in values) else values
            labels = CHOICE_LABELS.get(path[-1], {})
            options = [(value, labels.get(value, str(value))) for value in values]
            if not required:
                options.insert(0, ('', tr('默认')))
        if kind in ('users', 'rows'):
            codec = kind + match['arg']
        elif kind in ('comma', 'bars', 'pairs', 'secrets'):
            codec = kind
        elif kind in ('num', 'numbers'):
            codec = 'number'
        result.append(Field(
            "__".join(path), label_of(path, scope), _KINDS.get(kind, kind), default=True if kind == 'on' else None, choices=options, section=section,
            visible=visible, required=required and kind != 'select', optional=kind == 'int' and not required, sep='\n' if kind == 'lines' else ',',
            path=path, codec=codec, advanced=advanced, help=HELP.get(".".join(path)) or HELP.get(".".join(path[-2:])) or HELP.get(path[-1]) or ''))
    return result


def finish(fields, data=None):
    """收起少用的设置: 有 advanced 字段时加一个「显示全部设置」开关, 配置中已经写了的项始终显示"""
    if not any(f.advanced for f in fields):
        return list(fields)
    result = []
    for f in fields:
        if f.advanced:
            present = get_path(data or {}, path_of(f)) is not None
            f = replace(f, visible=_shown(f.visible, present))
        result.append(f)
    toggle = Field(ALL_KEY, tr('显示全部设置'), 'bool', section=tr('更多'), load=lambda data: False, apply=lambda data, value: None,
                   help=tr('少用的设置平时收起来; 打开后全部列出, 已经写在配置里的总会显示。'))
    # 开关放在第一个小节后面
    first = next((i for i, f in enumerate(result) if f.section != result[0].section), len(result))
    return result[:first] + [toggle] + result[first:]


def _shown(visible, present):
    return lambda values: bool(present or values.get(ALL_KEY)) and (visible is None or bool(visible(values)))
