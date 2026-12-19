"""分流向导: 选择规则集合 → 选择出站(或新建代理组) → 生成 rule-providers 和 rules

    plan = plan_route(session, RouteRequest(...))   # 计算要新增的内容, 不修改草稿
    apply_plan(session, plan)                       # 写入草稿
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field
from typing import Optional

from . import rules as rule_lib
from . import rulesets
from .errors import ValidationError

NEW_GROUP = '__new_group__'


@dataclass
class RouteRequest:
    """
    Attributes:
        presets: 预设规则集合的名称(rulesets.PRESETS)
        providers: 已有的 rule-providers 名称
        custom: 新的自定义规则集合 {'name', 'url', 'behavior', 'format'}
        target: 出站名称; NEW_GROUP 表示新建代理组 new_group
        inbounds: 只对这些入站(listener 名称)生效, 为空时对所有入站生效
        no_resolve: 按 IP 匹配的规则集合加 no-resolve(域名请求不解析 IP)
        position: 'before-match' 插在 MATCH 之前 / 'top' 插在最前面
        final: 没有 MATCH 规则时追加 MATCH,final; None 不追加
        download_proxy: 下载规则集合使用的出站
    """
    presets: list = field(default_factory=list)
    providers: list = field(default_factory=list)
    custom: Optional[dict] = None
    target: str = 'DIRECT'
    new_group: Optional[dict] = None
    inbounds: list = field(default_factory=list)
    no_resolve: bool = True
    position: str = 'before-match'
    final: Optional[str] = None
    download_proxy: Optional[str] = None


@dataclass
class RoutePlan:
    providers: dict = field(default_factory=dict)    # 新增的 rule-providers
    reused: list = field(default_factory=list)       # 已存在而直接引用的 rule-providers
    group: Optional[dict] = None                     # 新建的代理组
    rules: list = field(default_factory=list)        # 新增的规则
    duplicates: list = field(default_factory=list)   # 已存在而跳过的规则
    position: str = 'before-match'
    final_rule: Optional[str] = None

    def summary(self):
        lines = []
        if self.group:
            lines.append(tr('新建代理组 {v0} ({v1}): {v2}').format(v0=self.group['name'], v1=self.group['type'], v2=', '.join(self.group.get('proxies') or [])))
        lines += [tr('新增规则集合 {name}: {v0}').format(name=name, v0=entry.get('url') or entry.get('path') or '')
                  for name, entry in self.providers.items()]
        lines += [tr('使用已有规则集合 {name}').format(name=name) for name in self.reused]
        where = tr('最前面') if self.position == 'top' else tr('MATCH 之前')
        lines += [tr('新增规则({where}) {line}').format(where=where, line=line) for line in self.rules]
        lines += [tr('已存在, 跳过 {line}').format(line=line) for line in self.duplicates]
        if self.final_rule:
            lines.append(tr('新增兜底规则 {final_rule}').format(final_rule=self.final_rule))
        return lines


def inbound_condition(inbounds):
    conditions = [rule_lib.condition('IN-NAME', name) for name in inbounds]
    return rule_lib.combine(conditions, 'OR')


def rule_line(provider, target, ip, inbounds=(), no_resolve=True):
    """引用规则集合的一条规则"""
    if inbounds:
        payload = f"({rule_lib.condition('RULE-SET', provider)},{inbound_condition(inbounds)})"
        return f"AND,{payload},{target}"
    line = f"RULE-SET,{provider},{target}"
    if ip and no_resolve:
        line += ",no-resolve"
    return line


def plan_route(session, request):
    """计算分流向导要新增的内容

    Raises:
        ValidationError: 请求不完整或引用不存在的内容
    """
    errors = []
    plan = RoutePlan(position=request.position)
    existing = dict(session.items('rule-providers'))
    selected = []   # [(名称, 是否按 IP 匹配)]

    for name in request.presets:
        try:
            preset = rulesets.preset(name)
        except KeyError:
            errors.append(tr('没有预设规则集合 {name}').format(name=name))
            continue
        if name in existing:
            plan.reused.append(name)
        else:
            plan.providers[name] = preset.provider(request.download_proxy)
        selected.append((name, preset.ip))
    for name in request.providers:
        if name not in existing:
            errors.append(tr('规则集合 {name} 不存在').format(name=name))
            continue
        plan.reused.append(name)
        selected.append((name, (existing[name] or {}).get('behavior') == 'ipcidr'))
    if request.custom:
        custom = request.custom
        name = (custom.get('name') or '').strip()
        error = rulesets.name_error(name, set(existing) | set(plan.providers))
        if error:
            errors.append(tr('自定义规则集合: {error}').format(error=error))
        else:
            behavior = custom.get('behavior') or 'domain'
            plan.providers[name] = rulesets.provider_entry(
                'http', behavior, custom.get('format') or 'yaml', name, url=(custom.get('url') or '').strip(),
                proxy=request.download_proxy)
            selected.append((name, behavior == 'ipcidr'))
    if not selected:
        errors.append(tr('至少选择一个规则集合'))

    targets = set(session.targets())
    if request.target == NEW_GROUP:
        group = request.new_group or {}
        if not group.get('name'):
            errors.append(tr('新建代理组需要名称'))
        elif group['name'] in targets or group['name'] in rule_lib.BUILTIN_TARGETS:
            errors.append(tr('名称 {v0} 已被使用').format(v0=group['name']))
        plan.group = group
        target = group.get('name')
    else:
        target = request.target
        if target not in targets and target not in rule_lib.BUILTIN_TARGETS:
            errors.append(tr('出站 {target} 不存在').format(target=target))

    listeners = set(session.listener_names())
    for name in request.inbounds:
        if name not in listeners:
            errors.append(tr('入站 {name} 不存在').format(name=name))
    if errors:
        raise ValidationError(errors)

    current = set(session.rules())
    for name, ip in selected:
        line = rule_line(name, target, ip, request.inbounds, request.no_resolve)
        if line in current or line in plan.rules:
            plan.duplicates.append(line)
        else:
            plan.rules.append(line)
    if request.final and rule_lib.match_index(session.rules()) is None:
        plan.final_rule = f"MATCH,{request.final}"
    return plan


def apply_plan(session, plan):
    """把分流计划写入草稿"""
    if plan.group:
        session.put('proxy-groups', plan.group['name'], plan.group)
    for name, entry in plan.providers.items():
        session.put('rule-providers', name, entry)
    lines = session.rules()
    if plan.final_rule:
        lines.append(plan.final_rule)
    index = rule_lib.insert_position(lines, plan.position)
    lines[index:index] = plan.rules
    session.set_rules(lines)


# ============================= 分流总览 =============================

@dataclass
class TargetSummary:
    """一个出站收到的规则

    Attributes:
        kind: 'group' 代理组 / 'proxy' 代理 / 'builtin' DIRECT 等 / 'sub-rule' 子规则 / 'missing' 不存在
        detail: 代理组类型、代理类型等说明
        members: 代理组的成员(含 "集合 名称" 表示的代理集合)
        rules: [(序号, 规则文本)]
        final: 是 MATCH 规则的出站
    """
    name: str
    kind: str
    detail: str = ''
    members: list = field(default_factory=list)
    rules: list = field(default_factory=list)
    final: bool = False


def describe_rule(rule):
    """规则的简短说明(不含出站), 如 'RULE-SET geosite-openai'"""
    if rule.type == 'MATCH':
        return tr('其余所有流量(MATCH)')
    text = f"{rule.type} {rule.payload}"
    if rule.params:
        text += f" ({', '.join(rule.params)})"
    return text


def target_info(session, name):
    """出站的类型和说明: (kind, detail, members)"""
    group = session.get_plain('proxy-groups', name)
    if group is not None:
        members = list(group.get('proxies') or [])
        members += [tr('集合 {provider}').format(provider=provider) for provider in group.get('use') or []]
        if group.get('include-all') or group.get('include-all-proxies'):
            members.append(tr('所有代理'))
        return 'group', tr('代理组 · {v0}').format(v0=group.get('type', '')), members
    proxy = session.get_plain('proxies', name)
    if proxy is not None:
        address = f" {proxy.get('server')}:{proxy.get('port')}" if proxy.get('server') else ''
        return 'proxy', tr('代理 · {v0}{address}').format(v0=proxy.get('type', ''), address=address), []
    if name in rule_lib.BUILTIN_TARGETS:
        return 'builtin', {'DIRECT': tr('直连'), 'REJECT': tr('拒绝'), 'REJECT-DROP': tr('静默丢弃')}.get(name, tr('内置')), []
    return 'missing', tr('不存在'), []


def summarize(session):
    """主规则按出站分组(按第一次出现的顺序); MATCH 之后的规则不会生效, 不计入

    Returns:
        tuple: ([TargetSummary], 未匹配流量的出站: MATCH 的出站, 没有 MATCH 时为 None 表示直连)
    """
    targets = {}
    final = None
    for index, line in enumerate(session.rules()):
        try:
            rule = rule_lib.parse(line)
        except ValueError:
            continue
        if rule.type == 'SUB-RULE':
            name, kind, detail, members = rule.target, 'sub-rule', tr('子规则'), []
        else:
            name = rule.target
            kind, detail, members = target_info(session, name)
        summary = targets.get(name)
        if summary is None:
            summary = targets[name] = TargetSummary(name, kind, detail, members)
        summary.rules.append((index, line))
        if rule.type == 'MATCH':
            summary.final = True
            final = name
            break
    return list(targets.values()), final
