"""完整的客户端配置: 已部署节点 + 代理组 + 规则集合 + DNS / TUN / 嗅探

生成的配置可以直接导入 mihomo 客户端(Clash Verge Rev、Mihomo Party、FlClash 等)。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass

from . import rulesets, settings
from .groups import make_group
from .links import unique_name

PROXY = tr('节点选择')
AUTO = tr('自动选择')
FINAL = tr('漏网之鱼')

TEMPLATES = (
    ('standard', tr('常用分流: 广告拦截、AI、流媒体、Telegram 单独分组, 国内直连')),
    ('minimal', tr('精简分流: 国内直连, 其余走代理')),
    ('global', tr('全局代理: 所有流量走代理')),
)

# 常用分流的分组: (组名, 成员类型, 规则集合)
#   成员类型 proxy: 节点选择 + 所有节点; direct-first: DIRECT + 节点选择; reject: REJECT + DIRECT
STANDARD_GROUPS = (
    (tr('广告拦截'), 'reject', ('geosite-category-ads-all',)),
    (tr('AI 服务'), 'proxy', ('geosite-category-ai-!cn',)),
    (tr('流媒体'), 'proxy', ('geosite-youtube', 'geosite-netflix', 'geosite-disney', 'geosite-hbo',
                       'geosite-primevideo', 'geosite-tiktok', 'geoip-netflix')),
    ("Telegram", 'proxy', ('geosite-telegram', 'geoip-telegram')),
    (tr('国外网站'), 'proxy', ('geosite-geolocation-!cn',)),
    (tr('国内网站'), 'direct-first', ('geosite-cn', 'geoip-cn')),
)
MINIMAL_RULES = (('geosite-cn', 'DIRECT'), ('geoip-cn', 'DIRECT'))
PRIVATE_SETS = ('geosite-private', 'geoip-private')


@dataclass
class ClientOptions:
    """
    Attributes:
        template: TEMPLATES 的键
        dns_mode: 'fake-ip' / 'redir-host'
        tun: 启用 TUN(需要客户端以管理员权限或服务模式运行)
        controller: 外部控制器地址, 空字符串表示不启用
    """
    template: str = 'standard'
    dns_mode: str = 'fake-ip'
    tun: bool = False
    sniffer: bool = True
    mixed_port: int = 7890
    allow_lan: bool = False
    ipv6: bool = False
    controller: str = '127.0.0.1:9090'
    secret: str = ''


def collect_proxies(proxy_lists):
    """合并多个节点的 proxies, 名称重复时加序号"""
    result, taken = [], set()
    for proxies in proxy_lists:
        for proxy in proxies:
            proxy = dict(proxy)
            proxy['name'] = unique_name(str(proxy.get('name') or proxy.get('type')), taken)
            taken.add(proxy['name'])
            result.append(proxy)
    return result


def _set_rule(name, target):
    preset = rulesets.preset(name)
    line = f"RULE-SET,{name},{target}"
    # 私有地址和特定服务的 IP 规则不需要解析域名; 中国大陆 IP 规则需要解析后判断
    if preset.ip and name != 'geoip-cn':
        line += ",no-resolve"
    return line


def build_groups_and_rules(template, names):
    """→ (代理组列表, 用到的规则集合名称, 规则列表)"""
    nodes = list(names)
    groups = [make_group(PROXY, 'select', proxies=[AUTO, *nodes, 'DIRECT']),
              make_group(AUTO, 'url-test', proxies=nodes, tolerance=50, lazy=True)]
    if template == 'global':
        return groups, [], [f"MATCH,{PROXY}"]

    used = list(PRIVATE_SETS)
    rules = [_set_rule(name, 'DIRECT') for name in PRIVATE_SETS]
    if template == 'minimal':
        for name, target in MINIMAL_RULES:
            used.append(name)
            rules.append(_set_rule(name, target))
        rules.append(f"MATCH,{PROXY}")
        return groups, used, rules

    for group_name, kind, sets in STANDARD_GROUPS:
        if kind == 'reject':
            members = ['REJECT', 'DIRECT']
        elif kind == 'direct-first':
            members = ['DIRECT', PROXY]
        else:
            members = [PROXY, AUTO, *nodes, 'DIRECT']
        groups.append(make_group(group_name, 'select', proxies=members))
        for name in sets:
            used.append(name)
            rules.append(_set_rule(name, group_name))
    groups.append(make_group(FINAL, 'select', proxies=[PROXY, 'DIRECT']))
    rules.append(f"MATCH,{FINAL}")
    return groups, used, rules


def build(proxies, options=None):
    """生成客户端配置(普通 dict, 键顺序即写出的顺序)

    Args:
        proxies: 节点列表(名称不能重复, 见 collect_proxies)
    Raises:
        ValueError: 没有节点
    """
    options = options or ClientOptions()
    if not proxies:
        raise ValueError(tr('至少需要一个节点'))
    names = [proxy['name'] for proxy in proxies]
    groups, used, rules = build_groups_and_rules(options.template, names)

    config = {
        'mixed-port': options.mixed_port,
        'allow-lan': options.allow_lan,
        'mode': 'rule',
        'log-level': 'info',
        'ipv6': options.ipv6,
        'unified-delay': True,
        'tcp-concurrent': True,
        'find-process-mode': 'strict',
    }
    if options.controller:
        config['external-controller'] = options.controller
        if options.secret:
            config['secret'] = options.secret
    config['profile'] = {'store-selected': True, 'store-fake-ip': options.dns_mode == 'fake-ip'}
    config['dns'] = settings.dns_template(options.dns_mode, 'cn', listen='0.0.0.0:1053')
    config['dns']['ipv6'] = options.ipv6
    if options.tun:
        config['tun'] = settings.tun_template()
    if options.sniffer:
        config['sniffer'] = settings.sniffer_template()
    config['proxies'] = [dict(proxy) for proxy in proxies]
    config['proxy-groups'] = groups
    if used:
        config['rule-providers'] = {name: rulesets.preset(name).provider() for name in dict.fromkeys(used)}
    config['rules'] = rules
    return config
