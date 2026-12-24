"""规则(rules / sub-rules 中的一行): 解析、格式化、校验

规则格式:
    TYPE,PAYLOAD,TARGET[,参数...]     如 DOMAIN-SUFFIX,google.com,PROXY
    MATCH,TARGET                       兜底规则
    AND,((TYPE,PAYLOAD),(...)),TARGET  逻辑规则(AND / OR / NOT), PAYLOAD 带括号
    SUB-RULE,(TYPE,PAYLOAD),子规则名    条件满足时转到 sub-rules 中的子规则
"""

from __future__ import annotations

from mscript.i18n import tr

import ipaddress
import re
from dataclasses import dataclass, field

BUILTIN_TARGETS = ('DIRECT', 'REJECT', 'REJECT-DROP', 'PASS', 'PASS-RULE', 'COMPATIBLE')
PARAMS = ('no-resolve', 'src')
LOGIC_TYPES = ('AND', 'OR', 'NOT')

# 规则类型 → 说明(用于界面选择)
RULE_TYPES = {
    'DOMAIN': tr('域名完全匹配'),
    'DOMAIN-SUFFIX': tr('域名后缀'),
    'DOMAIN-KEYWORD': tr('域名关键字'),
    'DOMAIN-WILDCARD': tr('域名通配符(* 和 ?)'),
    'DOMAIN-REGEX': tr('域名正则'),
    'GEOSITE': tr('GeoSite 分类'),
    'IP-CIDR': tr('目标 IPv4 网段'),
    'IP-CIDR6': tr('目标 IPv6 网段'),
    'IP-SUFFIX': tr('目标 IP 后缀'),
    'IP-ASN': tr('目标 IP 的 ASN'),
    'GEOIP': tr('目标 IP 的国家/地区'),
    'SRC-GEOIP': tr('来源 IP 的国家/地区'),
    'SRC-IP-ASN': tr('来源 IP 的 ASN'),
    'SRC-IP-CIDR': tr('来源 IP 网段'),
    'SRC-IP-SUFFIX': tr('来源 IP 后缀'),
    'DST-PORT': tr('目标端口'),
    'SRC-PORT': tr('来源端口'),
    'IN-PORT': tr('入站端口'),
    'IN-TYPE': tr('入站类型'),
    'IN-USER': tr('入站用户名'),
    'IN-NAME': tr('入站名称(listener 名称)'),
    'REMATCH-NAME': tr('rematch 出站设置的标记'),
    'PROCESS-PATH': tr('进程路径'),
    'PROCESS-PATH-WILDCARD': tr('进程路径通配符(* 和 ?)'),
    'PROCESS-PATH-REGEX': tr('进程路径正则'),
    'PROCESS-NAME': tr('进程名'),
    'PROCESS-NAME-WILDCARD': tr('进程名通配符(* 和 ?)'),
    'PROCESS-NAME-REGEX': tr('进程名正则'),
    'UID': tr('Linux 用户 ID'),
    'NETWORK': tr('传输层协议(tcp / udp)'),
    'DSCP': tr('DSCP 标记'),
    'RULE-SET': tr('规则集合(rule-providers)'),
    'AND': tr('逻辑与'),
    'OR': tr('逻辑或'),
    'NOT': tr('逻辑非'),
    'SUB-RULE': tr('子规则'),
    'MATCH': tr('兜底(匹配所有)'),
}

# 可以加 no-resolve 参数的规则类型(按 IP 匹配)
IP_TYPES = ('IP-CIDR', 'IP-CIDR6', 'IP-SUFFIX', 'IP-ASN', 'GEOIP', 'RULE-SET')
# 可以加 src 参数的规则类型
SRC_TYPES = ('IP-CIDR', 'IP-CIDR6', 'IP-SUFFIX', 'IP-ASN', 'GEOIP', 'RULE-SET')
PORT_TYPES = ('DST-PORT', 'SRC-PORT', 'IN-PORT')
REGEX_ERRORS = ('missing )', 'unbalanced parenthesis', 'unterminated character set', 'nothing to repeat',
                'bad escape (end of pattern)')
PORT_PATTERN = re.compile(r'^\d+(-\d+)?$')


@dataclass
class Rule:
    """一条规则; MATCH 的 payload 为空字符串"""
    type: str
    payload: str
    target: str
    params: tuple = field(default_factory=tuple)

    def text(self):
        if self.type == 'MATCH':
            return f"MATCH,{self.target}"
        return ",".join([self.type, self.payload, self.target, *self.params])

    def __str__(self):
        return self.text()


def split_top(text):
    """按不在括号内的逗号分隔"""
    parts, depth, current = [], 0, []
    for char in text:
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
        if char == ',' and depth == 0:
            parts.append(''.join(current))
            current = []
        else:
            current.append(char)
    parts.append(''.join(current))
    return [part.strip() for part in parts]


def parse(line):
    """解析一行规则

    Raises:
        ValueError: 格式不正确(说明在异常信息中)
    """
    line = str(line).strip()
    if not line:
        raise ValueError(tr('规则不能为空'))
    if line.count('(') != line.count(')'):
        raise ValueError(tr('括号不配对'))
    parts = split_top(line)
    rule_type = parts[0].upper()
    if rule_type not in RULE_TYPES:
        raise ValueError(tr('不支持的规则类型 {v0}').format(v0=parts[0]))
    if rule_type == 'MATCH':
        if len(parts) != 2 or not parts[1]:
            raise ValueError(tr('MATCH 规则的格式为 MATCH,目标'))
        return Rule('MATCH', '', parts[1])
    if len(parts) < 3 or not parts[1] or not parts[2]:
        raise ValueError(tr('{rule_type} 规则的格式为 {rule_type},内容,目标').format(rule_type=rule_type))
    return Rule(rule_type, parts[1], parts[2], tuple(parts[3:]))


def parse_logic_payload(payload):
    """逻辑规则的条件列表: '((DOMAIN,a.com),(NETWORK,UDP))' → [('DOMAIN', 'a.com'), ...]

    Raises:
        ValueError
    """
    payload = payload.strip()
    if not (payload.startswith('(') and payload.endswith(')')):
        raise ValueError(tr('逻辑规则的条件需要用括号包围, 如 ((DOMAIN,a.com),(NETWORK,UDP))'))
    conditions = []
    for item in split_top(payload[1:-1]):
        if not (item.startswith('(') and item.endswith(')')):
            raise ValueError(tr('条件 {item} 需要用括号包围').format(item=item))
        parts = split_top(item[1:-1])
        cond_type = parts[0].upper()
        if cond_type not in RULE_TYPES or cond_type in ('MATCH', 'SUB-RULE'):
            raise ValueError(tr('条件中不支持的规则类型 {v0}').format(v0=parts[0]))
        if cond_type in LOGIC_TYPES:
            if len(parts) != 2:
                raise ValueError(tr('嵌套的 {cond_type} 条件格式不正确').format(cond_type=cond_type))
            parse_logic_payload(parts[1])
            conditions.append((cond_type, parts[1]))
            continue
        if len(parts) < 2 or not parts[1]:
            raise ValueError(tr('条件 {item} 缺少内容').format(item=item))
        conditions.append((cond_type, parts[1], *parts[2:]))
    if not conditions:
        raise ValueError(tr('逻辑规则至少需要一个条件'))
    return conditions


def payload_error(rule_type, payload):
    """检查规则内容的格式, 合法时返回 None"""
    if rule_type in ('IP-CIDR', 'IP-CIDR6', 'SRC-IP-CIDR'):
        try:
            network = ipaddress.ip_network(payload, strict=False)
        except ValueError:
            return tr('{payload} 不是有效的网段(如 10.0.0.0/8)').format(payload=payload)
        if rule_type == 'IP-CIDR6' and network.version != 6:
            return tr('IP-CIDR6 需要 IPv6 网段')
    elif rule_type in PORT_TYPES:
        for item in payload.replace('/', ',').split(','):
            if not PORT_PATTERN.match(item.strip()):
                return tr('{payload} 不是有效的端口或端口范围(如 443 或 8000-9000)').format(payload=payload)
    elif rule_type == 'NETWORK':
        if payload.lower() not in ('tcp', 'udp'):
            return tr('NETWORK 的内容为 tcp 或 udp')
    elif rule_type in ('IP-ASN', 'SRC-IP-ASN', 'UID', 'DSCP'):
        # UID 和 DSCP 可以写多个值和范围, 如 1000/2000-3000
        items = payload.split('/') if rule_type in ('UID', 'DSCP') else [payload]
        if not all(part.strip().isdigit() for item in items for part in item.split('-')):
            return tr('{rule_type} 的内容需要是数字').format(rule_type=rule_type)
    elif rule_type in ('DOMAIN-REGEX', 'PROCESS-NAME-REGEX', 'PROCESS-PATH-REGEX'):
        try:
            re.compile(payload)
        except re.error as e:
            # mihomo 的正则语法比 Python 多, 只报告在两边都不正确的写法
            if e.msg.startswith(REGEX_ERRORS):
                return tr('正则表达式不正确: {e}').format(e=e)
    return None


@dataclass
class RuleContext:
    """校验规则需要的配置信息

    Attributes:
        targets: 可用的出站(代理和代理组名称)
        rule_sets: rule-providers 中的名称
        sub_rules: sub-rules 中的名称
    """
    targets: set = field(default_factory=set)
    rule_sets: set = field(default_factory=set)
    sub_rules: set = field(default_factory=set)


def check(rule, ctx):
    """校验规则的内容和引用, 返回错误说明列表"""
    errors = []
    if rule.type == 'SUB-RULE':
        if rule.target not in ctx.sub_rules:
            errors.append(tr('子规则 {target} 不存在').format(target=rule.target))
    elif rule.target not in ctx.targets and rule.target not in BUILTIN_TARGETS:
        errors.append(tr('出站 {target} 不存在(需要是代理、代理组或 {v0})').format(target=rule.target, v0='/'.join(BUILTIN_TARGETS)))

    if rule.type in LOGIC_TYPES or rule.type == 'SUB-RULE':
        # SUB-RULE 的内容是单个条件, 如 (NETWORK,tcp) 或 (AND,((...),(...)))
        payload = f"({rule.payload})" if rule.type == 'SUB-RULE' else rule.payload
        try:
            conditions = parse_logic_payload(payload)
        except ValueError as e:
            return errors + [str(e)]
        if rule.type == 'NOT' and len(conditions) != 1:
            errors.append(tr('NOT 只能有一个条件'))
        if rule.type == 'SUB-RULE' and len(conditions) != 1:
            errors.append(tr('SUB-RULE 只能有一个条件(多个条件请用 AND/OR 组合)'))
        errors += _conditions_errors(conditions, ctx)
    elif rule.type == 'RULE-SET':
        if rule.payload not in ctx.rule_sets:
            errors.append(tr('规则集合 {payload} 不存在').format(payload=rule.payload))
    elif rule.type != 'MATCH':
        error = payload_error(rule.type, rule.payload)
        if error:
            errors.append(error)

    for param in rule.params:
        if param not in PARAMS:
            errors.append(tr('不支持的参数 {param}(可用: {v0})').format(param=param, v0=', '.join(PARAMS)))
        elif param == 'no-resolve' and rule.type not in IP_TYPES:
            errors.append(tr('{type} 不能使用 no-resolve').format(type=rule.type))
        elif param == 'src' and rule.type not in SRC_TYPES:
            errors.append(tr('{type} 不能使用 src').format(type=rule.type))
    return errors


def _conditions_errors(conditions, ctx):
    errors = []
    for cond in conditions:
        cond_type, payload = cond[0], cond[1]
        if cond_type in LOGIC_TYPES:
            errors += _conditions_errors(parse_logic_payload(payload), ctx)
        elif cond_type == 'RULE-SET':
            if payload not in ctx.rule_sets:
                errors.append(tr('规则集合 {payload} 不存在').format(payload=payload))
        else:
            error = payload_error(cond_type, payload)
            if error:
                errors.append(error)
    return errors


def line_error(line, ctx):
    """一行规则的错误说明(多处错误用分号连接), 合法时返回 None"""
    try:
        rule = parse(line)
    except ValueError as e:
        return str(e)
    errors = check(rule, ctx)
    return "; ".join(errors) if errors else None


def lint(lines, ctx):
    """检查整个规则列表, 返回 [(序号, 说明)]: 格式错误、引用错误、MATCH 之后的规则、重复的规则"""
    problems = []
    seen = {}
    match_index = None
    for index, line in enumerate(lines):
        error = line_error(line, ctx)
        if error:
            problems.append((index, error))
        if match_index is not None:
            problems.append((index, tr('在第 {v0} 条 MATCH 之后, 不会生效').format(v0=match_index + 1)))
        normalized = str(line).strip()
        if normalized in seen:
            problems.append((index, tr('与第 {v0} 条重复').format(v0=seen[normalized] + 1)))
        else:
            seen[normalized] = index
        if match_index is None and normalized.upper().startswith('MATCH,'):
            match_index = index
    return problems


def match_index(lines):
    """第一条 MATCH 规则的位置, 没有时返回 None"""
    for index, line in enumerate(lines):
        if str(line).strip().upper().startswith('MATCH,'):
            return index
    return None


def insert_position(lines, position='before-match'):
    """新规则的插入位置: 'top' 最前面; 'before-match' MATCH 之前(没有 MATCH 时追加到末尾)"""
    if position == 'top':
        return 0
    index = match_index(lines)
    return len(lines) if index is None else index


def rename_target(line, old, new):
    """把规则中的出站 old 改成 new; 规则无法解析时原样返回"""
    try:
        rule = parse(line)
    except ValueError:
        return line
    if rule.type != 'SUB-RULE' and rule.target == old:
        rule.target = new
        return rule.text()
    return line


def rename_rule_set(line, old, new):
    """把规则(含逻辑规则的条件)中引用的规则集合 old 改成 new"""
    try:
        rule = parse(line)
    except ValueError:
        return line
    if rule.type == 'RULE-SET':
        if rule.payload != old:
            return line
        rule.payload = new
        return rule.text()
    if rule.type in LOGIC_TYPES or rule.type == 'SUB-RULE':
        pattern = re.compile(r'(\(\s*RULE-SET\s*,\s*)' + re.escape(old) + r'(\s*[,)])')
        payload = pattern.sub(lambda m: m.group(1) + new + m.group(2), rule.payload)
        if payload != rule.payload:
            rule.payload = payload
            return rule.text()
    return line


def rename_inbound(line, old, new):
    """把规则(含逻辑规则的条件)中引用的入站名称 old 改成 new; new 为 None 时从一组名称中去掉它, 只有它一个时不变"""
    try:
        rule = parse(line)
    except ValueError:
        return line

    def swap(names):
        parts = [new if name.strip() == old else name for name in names.split('/')]
        return "/".join(part for part in parts if part is not None) or names

    if rule.type == 'IN-NAME':
        payload = swap(rule.payload)
    elif rule.type in LOGIC_TYPES or rule.type == 'SUB-RULE':
        payload = re.sub(r'(\(\s*IN-NAME\s*,)([^,)]*)', lambda m: m.group(1) + swap(m.group(2)), rule.payload)
    else:
        return line
    if payload == rule.payload:
        return line
    rule.payload = payload
    return rule.text()


def references_inbound(line, name):
    """只对这个入站生效的规则"""
    try:
        rule = parse(line)
    except ValueError:
        return False
    return rule.type == 'IN-NAME' and rule.payload == name


def rename_sub_rule(line, old, new):
    try:
        rule = parse(line)
    except ValueError:
        return line
    if rule.type == 'SUB-RULE' and rule.target == old:
        rule.target = new
        return rule.text()
    return line


def references_target(line, name):
    try:
        rule = parse(line)
    except ValueError:
        return False
    return rule.type != 'SUB-RULE' and rule.target == name


def references_rule_set(line, name):
    try:
        rule = parse(line)
    except ValueError:
        return False
    if rule.type == 'RULE-SET':
        return rule.payload == name
    if rule.type in LOGIC_TYPES or rule.type == 'SUB-RULE':
        return rename_rule_set(line, name, name + '\0') != line
    return False


def references_sub_rule(line, name):
    try:
        rule = parse(line)
    except ValueError:
        return False
    return rule.type == 'SUB-RULE' and rule.target == name


def condition(rule_type, payload):
    """逻辑规则中的一个条件"""
    return f"({rule_type},{payload})"


def combine(conditions, logic='AND'):
    """多个条件组合成逻辑规则的 payload; 只有一个条件时直接返回该条件"""
    if len(conditions) == 1 and logic != 'NOT':
        return conditions[0]
    return f"({logic},({','.join(conditions)}))"
