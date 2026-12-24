"""代理集合(proxy-providers): 表单字段和条目构造"""

from __future__ import annotations

from mscript.i18n import tr

from . import options, validators
from .forms import Field, merge_changes, optional_int, text
from .groups import TEST_URL
from .rulesets import NAME_PATTERN

DEFAULT_INTERVAL = 3600
HEALTH_INTERVAL = 300


def default_path(name):
    return f"./proxy_providers/{name}.yaml"


def name_error(name, existing=(), current=None):
    if not name:
        return tr('名称不能为空')
    if name == current:
        return None
    if not NAME_PATTERN.match(name):
        return tr('名称只能包含字母、数字、中文和 . _ - !')
    if name in existing:
        return tr('名称 {name} 已存在').format(name=name)
    return None


def more_fields(proxy_choices=()):
    """少用的设置和对节点的批量修改; 键就是配置中的位置"""
    def declare(spec, section, **kwargs):
        return options.declare(spec, section, options.Choices([name for name, _ in proxy_choices if name]), scope='provider', **kwargs)
    http = lambda v: v.get('type') == 'http'
    change = tr('批量修改节点')
    return [
        *declare("payload:yaml", tr('代理集合'), visible=lambda v: v.get('type') == 'inline'),
        *declare("exclude-type dialer-proxy:out", tr('代理集合'), advanced=True),
        *declare("header:bars size-limit:int age-secret-key", tr('代理集合'), visible=http, advanced=True),
        *declare("lazy:on timeout:int expected-status", tr('健康检查'), visible=lambda v: bool(v.get('health_check')), advanced=True, prefix='health-check.'),
        *declare("additional-prefix additional-suffix proxy-name:rows(pattern,target)", change, prefix='override.', advanced=True),
        *declare("udp:tri skip-cert-verify:tri name-cert-verify dialer-proxy:out ip-version=dual|ipv4|ipv6|ipv4-prefer|ipv6-prefer interface-name "
                 "routing-mark:int tfo:tri mptcp:tri udp-over-tcp:tri up down override-expr:lines", change, prefix='override.', advanced=True),
    ]


def form_fields(existing_names, proxy_choices, current=None):
    """proxy-provider 的表单字段

    Args:
        proxy_choices: 下载时可以使用的出站 [(值, 说明)], 第一项为不使用代理
    """
    http = lambda v: v.get('type') == 'http'
    health = lambda v: bool(v.get('health_check'))
    return [
        Field('name', tr('名称'), required=True, section=tr('代理集合'),
              check=lambda value, v, ctx: name_error(value, existing_names, current)),
        Field('type', tr('来源'), 'select', default='http', section=tr('代理集合'),
              choices=(('http', tr('http 订阅地址')), ('file', tr('file 本地文件')), ('inline', tr('inline 直接写在配置中')))),
        Field('url', tr('订阅地址'), required=True, section=tr('代理集合'), visible=http,
              check=lambda value, v, ctx: validators.http_url_error(value)),
        Field('path', tr('保存路径'), section=tr('代理集合'), visible=lambda v: v.get('type') != 'inline', placeholder=tr('留空自动生成 ./proxy_providers/<名称>.yaml'),
              help=tr('相对 mihomo 工作目录; file 类型需要自己放置该文件')),
        Field('interval', tr('更新间隔(秒)'), 'int', default=DEFAULT_INTERVAL, optional=True, section=tr('代理集合'),
              visible=http),
        Field('proxy', tr('下载使用的出站'), 'select', default='', choices=proxy_choices, section=tr('代理集合'),
              visible=http),
        Field('filter', tr('筛选节点(正则)'), section=tr('代理集合')),
        Field('exclude_filter', tr('排除节点(正则)'), section=tr('代理集合')),
        Field('health_check', tr('健康检查'), 'bool', default=True, section=tr('健康检查')),
        Field('health_url', tr('检查地址'), default=TEST_URL, section=tr('健康检查'), visible=health),
        Field('health_interval', tr('检查间隔(秒)'), 'int', default=HEALTH_INTERVAL, section=tr('健康检查'), visible=health),
        *more_fields(proxy_choices),
    ]


def values_from(name, entry):
    entry = entry or {}
    health = entry.get('health-check') or {}
    return {
        **options.read(more_fields(), entry),
        'name': name,
        'type': entry.get('type', 'http'),
        'url': entry.get('url', ''),
        'path': entry.get('path', ''),
        'interval': entry.get('interval'),
        'proxy': entry.get('proxy', ''),
        'filter': entry.get('filter', ''),
        'exclude_filter': entry.get('exclude-filter', ''),
        'health_check': bool(health.get('enable')),
        'health_url': health.get('url', TEST_URL),
        'health_interval': health.get('interval', HEALTH_INTERVAL),
    }


def entry_from(values, base=None):
    """表单取值 → 条目; 编辑已有的条目(base)时只改动表单中修改过的内容"""
    if base:
        shown = values_from(values.get('name'), base)
        result = merge_changes(base, _built(shown), _built({**shown, **values}))
        return options.write(more_fields(), result, values, shown)
    return options.write(more_fields(), _built(values), values, options.read(more_fields(), {}))


def _built(values):
    name = text(values, 'name')
    provider_type = values.get('type') or 'http'
    entry = {'type': provider_type}
    if provider_type == 'http':
        entry['url'] = text(values, 'url')
    if provider_type != 'inline':
        entry['path'] = text(values, 'path') or default_path(name)
    if provider_type == 'http':
        interval = optional_int(values, 'interval')
        if interval:
            entry['interval'] = interval
        if values.get('proxy'):
            entry['proxy'] = values['proxy']
    if text(values, 'filter'):
        entry['filter'] = text(values, 'filter')
    if text(values, 'exclude_filter'):
        entry['exclude-filter'] = text(values, 'exclude_filter')
    if values.get('health_check'):
        entry['health-check'] = {
            'enable': True,
            'url': text(values, 'health_url') or TEST_URL,
            'interval': optional_int(values, 'health_interval') or HEALTH_INTERVAL,
        }
    return entry


def describe(entry):
    entry = entry or {}
    return entry.get('url') if entry.get('type') == 'http' else entry.get('path', '')
