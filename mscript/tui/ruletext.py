"""用日常语言描述一条规则: 它匹配的是哪些流量"""

from __future__ import annotations

from mscript.i18n import tr

from functools import lru_cache

from ..core import rules, rulesets

# 规则类型 → 说法; {p} 是规则的内容
PHRASES = {
    'DOMAIN': "{p}", 'DOMAIN-WILDCARD': "{p}", 'DOMAIN-REGEX': "{p}",
    'DOMAIN-SUFFIX': tr('{p} 和它的子域名'), 'DOMAIN-KEYWORD': tr('网址里带 {p} 的'),
    'IP-CIDR': tr('IP 在 {p} 里的'), 'IP-CIDR6': tr('IP 在 {p} 里的'), 'IP-SUFFIX': tr('IP 在 {p} 里的'),
    'IP-ASN': tr('AS{p} 的 IP'), 'SRC-IP-CIDR': tr('来自 {p} 的设备'), 'DST-PORT': tr('访问 {p} 端口的'),
    'SRC-PORT': tr('从 {p} 端口发出的'), 'IN-NAME': tr('从 {p} 进来的'), 'IN-PORT': tr('从 {p} 端口进来的'),
    'IN-USER': tr('用户 {p} 的'), 'PROCESS-NAME': tr('{p} 程序的'),
    'PROCESS-NAME-WILDCARD': tr('{p} 程序的'),
}


def set_label(name):
    """规则集合的说明: 预设的用它的名称, 其它的去掉 geosite- / geoip- 前缀"""
    preset = rulesets.PRESETS_BY_NAME.get(name)
    if preset is not None:
        return preset.label
    return name.partition('-')[2] if name.startswith(('geosite-', 'geoip-')) else name


def describe(rule):
    """规则匹配的流量, 如 'OpenAI / ChatGPT'、'example.com 和它的子域名'"""
    kind, payload = rule.type, rule.payload
    if kind == 'MATCH':
        return tr('其余所有流量')
    if kind == 'RULE-SET':
        return set_label(payload)
    if kind in ('GEOSITE', 'GEOIP'):
        return set_label(f"{kind.lower()}-{payload.lower()}")
    if kind == 'NETWORK':
        return tr('所有 {p} 流量').format(p=payload.upper())
    if kind in rules.LOGIC_TYPES:
        try:
            parts = [describe(rules.Rule(name, value, '')) for name, value, *_ in rules.parse_logic_payload(payload)]
        except (ValueError, TypeError):
            return payload
        if kind == 'NOT':
            return tr('除了 {p}').format(p=parts[0]) if parts else payload
        return (tr(', 并且 ') if kind == 'AND' else tr(', 或者 ')).join(parts)
    return PHRASES[kind].format(p=payload) if kind in PHRASES else f"{kind} {payload}".strip()


def rule_key(rule):
    """规则的类型和内容, 与 live_key() 的结果比较"""
    return rule.type.replace('-', '').lower(), rule.payload.lower()


def live_key(text):
    """外部控制器给出的规则文字, 如 RuleSet(geosite-openai) → ('ruleset', 'geosite-openai')"""
    kind, _, payload = text.partition('(')
    return kind.lower(), payload.removesuffix(')').lower()


_LIVE_TYPES = {name.replace('-', '').lower(): name for name in rules.RULE_TYPES}


@lru_cache(2048)
def describe_live(text):
    """外部控制器和日志中的规则文字, 如 'RuleSet(geosite-openai)' → 'OpenAI / ChatGPT'"""
    kind, _, payload = text.partition('(')
    name = _LIVE_TYPES.get(kind.lower())
    return describe(rules.Rule(name, payload.removesuffix(')'), '')) if name else text
