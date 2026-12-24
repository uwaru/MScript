"""代理组(proxy-groups): 表单字段、模板和条目构造"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import replace

from . import options
from .forms import Field, merge_changes, optional_int, parse_list, text
from .rules import BUILTIN_TARGETS

GROUP_TYPES = (
    ('select', tr('select 手动选择')),
    ('url-test', tr('url-test 自动选择延迟最低')),
    ('fallback', tr('fallback 故障转移(按顺序选第一个可用的)')),
    ('load-balance', tr('load-balance 负载均衡')),
)
STRATEGIES = (
    ('consistent-hashing', tr('consistent-hashing 同一目标走同一节点')),
    ('round-robin', tr('round-robin 轮询')),
    ('sticky-sessions', tr('sticky-sessions 同一来源和目标走同一节点')),
)
TEST_URL = "https://www.gstatic.com/generate_204"
TEST_INTERVAL = 300
TESTED_TYPES = ('url-test', 'fallback', 'load-balance')
GROUP_MEMBERS = ('DIRECT', 'REJECT', 'REJECT-DROP', 'PASS')


def make_group(name, group_type='select', proxies=(), use=(), include_all=False, url=TEST_URL,
               interval=TEST_INTERVAL, tolerance=None, lazy=None, strategy=None, filter_=None,
               exclude_filter=None, hidden=None):
    """一个代理组条目(键顺序与 mihomo 文档一致)"""
    group = {'name': name, 'type': group_type}
    if proxies:
        group['proxies'] = list(proxies)
    if use:
        group['use'] = list(use)
    if include_all:
        group['include-all'] = True
    if filter_:
        group['filter'] = filter_
    if exclude_filter:
        group['exclude-filter'] = exclude_filter
    if group_type in TESTED_TYPES:
        group['url'] = url or TEST_URL
        group['interval'] = interval or TEST_INTERVAL
        if group_type == 'url-test' and tolerance:
            group['tolerance'] = tolerance
        if group_type == 'load-balance':
            group['strategy'] = strategy or 'consistent-hashing'
        if lazy is not None:
            group['lazy'] = bool(lazy)
    if hidden:
        group['hidden'] = True
    return group


def name_error(name, taken, current=None):
    """代理组名称: 不能与代理、其它代理组或内置出站同名(GLOBAL 可以自定义)"""
    if not name:
        return tr('名称不能为空')
    if name in BUILTIN_TARGETS:
        return tr('{name} 是内置出站, 不能作为代理组名称').format(name=name)
    if name != current and name in taken:
        return tr('名称 {name} 已被代理或代理组使用').format(name=name)
    if ',' in name:
        return tr('名称中不能有逗号(规则用逗号分隔)')
    return None


def form_fields(taken, member_choices, provider_choices, current=None, dynamic=False):
    """代理组的表单字段

    Args:
        taken: 已使用的代理和代理组名称(检查重名)
        member_choices: 可加入的成员 [(值, 说明)]: 代理、其它代理组、DIRECT/REJECT 等
        provider_choices: 可引用的代理集合 [(值, 说明)]
        current: 编辑时的原名称
        dynamic: 编辑的代理组已经设置了 include-all-proxies 或 include-all-providers, 可以没有成员
    """
    tested = lambda v: v.get('type') in TESTED_TYPES

    def members_check(value, values, ctx):
        everything = any(values.get(key) for key in ('include_all', 'include-all-proxies', 'include-all-providers'))
        if not value and not values.get('use') and not everything and not (dynamic and 'include-all-proxies' not in values):
            return tr('至少选择一个成员、代理集合, 或勾选包含所有代理')
        if current and current in (value or []):
            return tr('代理组不能包含自己')
        return None

    return [
        Field('name', tr('名称'), required=True, section=tr('代理组'),
              check=lambda value, v, ctx: name_error(value, taken, current)),
        Field('type', tr('类型'), 'select', default='select', choices=GROUP_TYPES, section=tr('代理组')),
        Field('proxies', tr('成员'), 'multi', choices=member_choices, section=tr('代理组'), check=members_check,
              help=tr('空格选择/取消; 按选择的先后排序')),
        Field('use', tr('代理集合'), 'multi', choices=provider_choices, section=tr('代理组'),
              visible=lambda v: bool(provider_choices)),
        Field('include_all', tr('包含所有代理和代理集合'), 'bool', section=tr('代理组')),
        Field('filter', tr('筛选节点(正则)'), section=tr('代理组'), help=tr('只对代理集合和「包含所有」生效, 如 (?i)港|hk')),
        Field('exclude_filter', tr('排除节点(正则)'), section=tr('代理组')),
        Field('url', tr('测速地址'), default=TEST_URL, section=tr('测速'), visible=tested),
        Field('interval', tr('测速间隔(秒)'), 'int', default=TEST_INTERVAL, section=tr('测速'), visible=tested),
        Field('tolerance', tr('容差(毫秒)'), 'int', default=None, optional=True, section=tr('测速'),
              visible=lambda v: v.get('type') == 'url-test', help=tr('延迟差小于容差时不切换节点')),
        Field('strategy', tr('负载均衡策略'), 'select', default='consistent-hashing', choices=STRATEGIES,
              section=tr('测速'), visible=lambda v: v.get('type') == 'load-balance'),
        Field('lazy', tr('未使用时不测速(lazy)'), 'bool', default=True, section=tr('测速'), visible=tested),
        Field('hidden', tr('在面板中隐藏'), 'bool', section=tr('其它')),
        *more_fields(member_choices),
    ]


def more_fields(member_choices=()):
    """少用的设置; 键就是配置中的键"""
    everyone = options.Choices([name for name, _ in member_choices])
    single = options.Choices([name for name, label in member_choices if name == label])       # 代理组的说明前面有 [组]

    def declare(spec, section, **kwargs):
        return options.declare(spec, section, kwargs.pop('choices', everyone), advanced=True, scope='group', **kwargs)
    kind = lambda *names: lambda v: v.get('type') in names
    test = [replace(f, key=f"select-{f.key}") for f in declare("url interval:int lazy:on", tr('测速'), visible=kind('select'))]
    return [*declare("include-all-proxies:bool include-all-providers:bool exclude-type", tr('成员')),
            *declare("default-selected:out", tr('成员'), visible=kind('select')), *declare("empty-fallback:out", tr('成员'), choices=single), *test,
            *declare("timeout:int max-failed-times:int expected-status", tr('测速')),
            *declare("hash-key=in-user", tr('测速'), visible=lambda v: v.get('type') == 'load-balance' and v.get('strategy') != 'round-robin'),
            *declare("disable-udp:bool icon", tr('其它'))]


def values_from(group):
    group = group or {}
    return {
        **options.read(more_fields(), group),
        'name': group.get('name', ''),
        'type': group.get('type', 'select'),
        'proxies': list(group.get('proxies') or []),
        'use': list(group.get('use') or []),
        'include_all': bool(group.get('include-all')),
        'filter': group.get('filter', ''),
        'exclude_filter': group.get('exclude-filter', ''),
        'url': group.get('url', TEST_URL),
        'interval': group.get('interval', TEST_INTERVAL),
        'tolerance': group.get('tolerance'),
        'strategy': group.get('strategy', 'consistent-hashing'),
        'lazy': group.get('lazy', True),
        'hidden': bool(group.get('hidden')),
    }


def group_from(values, base=None):
    """表单取值 → 代理组; 编辑已有的代理组(base)时只改动表单中修改过的内容"""
    if base:
        shown = values_from(base)
        result = merge_changes(base, _built(shown), _built({**shown, **values}))
        return options.write(more_fields(), result, values, shown)
    return options.write(more_fields(), _built(values), values, options.read(more_fields(), {}))


def _built(values):
    return make_group(
        text(values, 'name'), values.get('type') or 'select',
        proxies=parse_list(values.get('proxies')), use=parse_list(values.get('use')),
        include_all=bool(values.get('include_all')), url=text(values, 'url'),
        interval=optional_int(values, 'interval'), tolerance=optional_int(values, 'tolerance'),
        lazy=values.get('lazy') if values.get('type') in TESTED_TYPES else None,
        strategy=values.get('strategy'), filter_=text(values, 'filter'),
        exclude_filter=text(values, 'exclude_filter'), hidden=values.get('hidden'))


def describe(group):
    """表格中显示的成员说明"""
    parts = list(group.get('proxies') or [])
    parts += [tr('[集合] {name}').format(name=name) for name in group.get('use') or []]
    if group.get('include-all') or group.get('include-all-proxies'):
        parts.append(tr('[所有代理]'))
    elif group.get('include-all-providers'):
        parts.append(tr('[所有代理集合]'))
    return ", ".join(str(p) for p in parts)


def member_choices(proxy_names, group_names, exclude=None):
    """代理组成员的可选项: 代理组、代理、内置出站"""
    choices = [(name, tr('[组] {name}').format(name=name)) for name in group_names if name != exclude]
    choices += [(name, name) for name in proxy_names]
    choices += [(name, name) for name in GROUP_MEMBERS]
    return choices
