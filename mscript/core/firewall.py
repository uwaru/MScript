"""防火墙: 哪些端口需要放行、哪些不能放行, 以及 ufw / firewalld / iptables / nftables 状态的解析(不执行命令)

规则按从上到下的顺序排列, 第一条符合的决定放行还是拦截; 都不符合时看 blocking。
"""

from __future__ import annotations

from mscript.i18n import tr

import json
import re
import shlex
from dataclasses import dataclass, field
from typing import Optional

from . import inbounds
from .ports import listener_transports, port_ranges
from .subscription import ACME_MODES

ANY = 'any'
FIRST, LAST = 1, 65535
OPEN, LIMITED, CLOSED = 'open', 'limited', 'closed'
# firewalld 常见服务的端口, 其它服务用 firewall-cmd --info-service 查询
SERVICE_PORTS = {
    'ssh': "22/tcp", 'http': "80/tcp", 'https': "443/tcp", 'http3': "443/udp", 'cockpit': "9090/tcp", 'dhcpv6-client': "546/udp",
    'dns': "53/tcp 53/udp", 'mdns': "5353/udp", 'wireguard': "51820/udp",
}


@dataclass(frozen=True)
class PortRule:
    """防火墙里关于一段端口的规则

    Attributes:
        proto: 'tcp' / 'udp' / 'any'
        source: 只对这些来源有效, 空字符串表示所有来源
        note: 备注或服务名称
        service: firewalld 的服务或 ufw 的应用名称, 关闭时需要按名称移除
    """
    low: int
    high: int
    proto: str = ANY
    allow: bool = True
    source: str = ''
    note: str = ''
    service: str = ''

    def covers(self, port, proto):
        return self.low <= port <= self.high and self.proto in (ANY, proto)

    @property
    def everything(self):
        return self.low <= FIRST and self.high >= LAST

    @property
    def ports(self):
        return str(self.low) if self.low == self.high else f"{self.low}-{self.high}"

    @property
    def text(self):
        return self.ports if self.proto == ANY else f"{self.ports}/{self.proto.upper()}"


@dataclass
class FirewallInfo:
    """
    Attributes:
        kind: 'ufw' / 'firewalld' / 'iptables' / 'nftables', 没有找到时为空
        active: 正在起作用
        blocking: 没有规则的端口会被拦截
        place: 管理规则时需要的位置: firewalld 的区域, nftables 的 (family, table, chain)
        permanent: 修改在重启服务器后仍然有效
        error: 读取失败的原因
    """
    kind: str = ''
    active: bool = False
    blocking: bool = False
    rules: list = field(default_factory=list)
    place: object = None
    permanent: bool = True
    error: str = ''

    @property
    def filtering(self):
        """会拦截没有放行的端口"""
        return self.active and self.blocking

    def state(self, port, proto, last=None):
        """端口(或到 last 为止的一段端口)现在能不能从外面访问: 'open' / 'limited' 只对部分来源放行 / 'closed'"""
        limited = False
        if not self.active:
            return OPEN
        if last and last != port:
            # 一段端口: 有一条规则整个放行才算放行
            if any(rule.allow and not rule.source and rule.covers(port, proto) and rule.covers(last, proto) for rule in self.rules):
                return OPEN if self.state(port, proto) == self.state(last, proto) == OPEN else CLOSED
            return CLOSED if self.blocking else self.state(port, proto)
        for rule in self.rules:
            if not rule.covers(port, proto):
                continue
            if rule.source:
                limited = limited or rule.allow
                continue
            return OPEN if rule.allow else CLOSED
        return OPEN if not self.blocking else LIMITED if limited else CLOSED

    def rule_for(self, port, proto):
        """放行这个端口的规则"""
        return next((rule for rule in self.rules if rule.allow and rule.covers(port, proto)), None)


# ============================= 端口的写法 =============================

def parse_ports(text):
    """"443"、"443/tcp"、"8000:9000/udp"、"80,443/tcp" → [(起始, 结束, 协议)]; 无法识别时为空"""
    ports, _, proto = text.strip().lower().partition('/')
    if proto not in ('', 'tcp', 'udp'):
        return []
    result = []
    for part in ports.split(','):
        match = re.fullmatch(r'(\d+)(?:[:-](\d+))?', part.strip())
        if not match:
            return []
        low, high = int(match.group(1)), int(match.group(2) or match.group(1))
        if not FIRST <= low <= high <= LAST:
            return []
        result.append((low, high, proto or ANY))
    return result


def _unique(rules):
    return list(dict.fromkeys(rules))


# ============================= ufw =============================

_UFW_ROW = re.compile(r'^(?P<to>.+?)\s{2,}(?P<action>ALLOW|DENY|REJECT|LIMIT)(?: (?P<way>IN|OUT|FWD))?\s+(?P<source>.+?)(?:\s+# ?(?P<note>.*))?$')


def parse_ufw(text):
    """ufw status verbose 的输出 → FirewallInfo"""
    info = FirewallInfo('ufw', active=bool(re.search(r'^Status:\s*active', text, re.M)))
    default = re.search(r'^Default:\s*(\w+) \(incoming\)', text, re.M)
    info.blocking = default is None or default.group(1) != 'allow'
    rules = []
    for line in text.splitlines():
        match = _UFW_ROW.match(line.strip())
        if not match or match.group('way') in ('OUT', 'FWD'):
            continue
        target, note = match.group('to').replace('(v6)', '').strip(), (match.group('note') or '').strip()
        named = re.search(r'\(([^()]*)\)\s*\)?$', target)
        service = named.group(1).strip() if named else ''
        if named:
            note, target = note or service, target[:named.start()].strip()
        target = re.sub(r'\s+on \S+$', '', target)
        source = match.group('source').replace('(v6)', '').strip()
        source = '' if source.split(' on ')[0].strip() == 'Anywhere' else source
        spans = [(FIRST, LAST, ANY)] if target == 'Anywhere' else parse_ports(target.split(' ')[-1])
        rules += [PortRule(low, high, proto, match.group('action') in ('ALLOW', 'LIMIT'), source, note, service) for low, high, proto in spans]
    info.rules = _unique(rules)
    return info


def parse_ufw_added(text):
    """ufw show added 的输出(没有开启时也能看到已添加的规则) → [PortRule]"""
    rules = []
    for line in text.splitlines():
        match = re.match(r"^ufw (allow|deny|reject|limit)(?: in)? ([\d:,]+(?:/\w+)?|OpenSSH)(?: comment '(.*)')?$", line.strip())
        if match:
            ports = "22/tcp" if match.group(2) == 'OpenSSH' else match.group(2)
            rules += [PortRule(low, high, proto, match.group(1) in ('allow', 'limit'), '', match.group(3) or '')
                      for low, high, proto in parse_ports(ports)]
    return _unique(rules)


# ============================= firewalld =============================

def parse_firewalld(text, services=None):
    """firewall-cmd --list-all 的输出 → FirewallInfo

    Args:
        services: 服务名称 → 端口的写法, 补充 SERVICE_PORTS
    """
    known = {**SERVICE_PORTS, **(services or {})}
    values, rich = {}, []
    for line in text.splitlines()[1:]:
        if line.startswith('\t') or line.strip().startswith('rule '):
            rich.append(line.strip())
            continue
        key, _, value = line.strip().partition(':')
        values[key] = value.strip()
    info = FirewallInfo('firewalld', active=True, blocking=values.get('target') != 'ACCEPT')
    rules = []
    for spec in values.get('ports', '').split():
        rules += [PortRule(low, high, proto) for low, high, proto in parse_ports(spec)]
    for name in values.get('services', '').split():
        for spec in known.get(name, '').split():
            rules += [PortRule(low, high, proto, note=name, service=name) for low, high, proto in parse_ports(spec)]
    for line in rich:
        source = re.search(r'source address="([^"]+)"', line)
        port = re.search(r'port port="([^"]+)" protocol="(\w+)"', line)
        name = re.search(r'service name="([^"]+)"', line)
        specs = [f"{port.group(1)}/{port.group(2)}"] if port else known.get(name.group(1), '').split() if name else []
        allow = line.endswith('accept')
        for spec in specs:
            rules += [PortRule(low, high, proto, allow, source.group(1) if source else '', "rich rule") for low, high, proto in parse_ports(spec)]
    # 明确拒绝的规则先于放行的规则生效
    info.rules = _unique(sorted(rules, key=lambda rule: rule.allow))
    return info


# ============================= iptables =============================

def _option(words, *names):
    for name in names:
        if name in words[:-1]:
            return words[words.index(name) + 1]
    return ''


def parse_iptables(text):
    """iptables -S INPUT 的输出 → FirewallInfo; 跳转到其它链的规则不展开"""
    info = FirewallInfo('iptables', active=True, permanent=False)
    for line in text.splitlines():
        try:
            words = shlex.split(line)
        except ValueError:
            continue
        if words[:2] == ['-P', 'INPUT']:
            info.blocking = words[2:3] == ['DROP']
        if words[:2] != ['-A', 'INPUT']:
            continue
        target, state = _option(words, '-j'), _option(words, '--state', '--ctstate')
        if target not in ('ACCEPT', 'DROP', 'REJECT') or _option(words, '-i') == 'lo' or (state and 'NEW' not in state.split(',')):
            continue
        proto = _option(words, '-p') or ANY
        if proto not in (ANY, 'all', 'tcp', 'udp'):
            continue
        proto = ANY if proto == 'all' else proto
        ports, source = _option(words, '--dport', '--dports'), _option(words, '-s')
        if not ports and proto == ANY and not source:
            # 后面的规则都不会用到
            info.blocking = target != 'ACCEPT'
            break
        spans = parse_ports(ports.replace(':', '-')) if ports else [(FIRST, LAST, ANY)]
        info.rules += [PortRule(low, high, proto, target == 'ACCEPT', source, _option(words, '--comment')) for low, high, _ in spans]
    return info


# ============================= nftables =============================

def _nft_ports(value):
    """nft 规则里的端口: 数字、范围、集合 → [(起始, 结束)]"""
    if isinstance(value, int):
        return [(value, value)]
    if isinstance(value, dict) and isinstance(value.get('range'), list):
        low, high = value['range']
        return [(low, high)] if isinstance(low, int) and isinstance(high, int) else []
    if isinstance(value, dict) and isinstance(value.get('set'), list):
        return [span for item in value['set'] for span in _nft_ports(item)]
    return []


def _nft_rule(entry):
    """一条 nft 规则 → ([PortRule], 是否对所有连接生效); 用到其它条件的规则返回空"""
    verdict, spans, proto, source, wide = None, None, ANY, '', True
    for part in entry.get('expr') or []:
        if 'accept' in part or 'drop' in part or 'reject' in part:
            verdict = 'accept' in part
        elif 'match' in part:
            wide = False
            left, right = part['match'].get('left') or {}, part['match'].get('right')
            payload = left.get('payload') or {}
            if payload.get('field') == 'dport' and part['match'].get('op') in ('==', 'in'):
                proto, spans = payload.get('protocol') or ANY, _nft_ports(right)
            elif payload.get('field') == 'saddr':
                source = right if isinstance(right, str) else "…"
            elif (left.get('meta') or {}).get('key') == 'l4proto' and right in ('tcp', 'udp'):
                proto = right
            else:
                return [], False, None
        elif not {'counter', 'log', 'limit'} & set(part):
            return [], False, None
    if verdict is None or (not wide and spans is None):
        return [], False, None
    proto = proto if proto in ('tcp', 'udp') else ANY
    return [PortRule(low, high, proto, verdict, source, str(entry.get('comment') or '')) for low, high in spans or []], wide, verdict


def parse_nft(text):
    """nft -j list ruleset 的输出 → 会拦截外来连接的 FirewallInfo, 没有时返回 None; 不含 iptables 建立的表"""
    try:
        items = json.loads(text).get('nftables') or []
    except (ValueError, AttributeError):
        return None
    for item in items:
        chain = item.get('chain') or {}
        if chain.get('hook') != 'input' or chain.get('type') != 'filter' or chain.get('name') == 'INPUT':
            continue
        place = (chain.get('family'), chain.get('table'), chain.get('name'))
        info = FirewallInfo('nftables', active=True, blocking=chain.get('policy') == 'drop', place=place, permanent=False)
        for other in items:
            entry = other.get('rule') or {}
            if (entry.get('family'), entry.get('table'), entry.get('chain')) != place:
                continue
            rules, wide, verdict = _nft_rule(entry)
            if wide and verdict is not None:
                info.blocking = not verdict
                break
            info.rules += rules
        if info.blocking:
            return info
    return None


# ============================= 需要放行的端口 =============================

@dataclass(frozen=True)
class Need:
    """需要从外面访问的端口

    Attributes:
        purpose: 'node' 节点 / 'subscription' 订阅服务器 / 'ssh' / 'acme' 申请和续期证书
        name: 节点名称
        label: 协议名称
        high: 一段端口的最后一个, 只有一个端口时为 0
    """
    port: int
    proto: str
    purpose: str
    name: str = ''
    label: str = ''
    high: int = 0

    @property
    def last(self):
        return self.high or self.port

    @property
    def span(self):
        return f"{self.port}-{self.high}" if self.high else str(self.port)

    @property
    def text(self):
        return f"{self.span}/{self.proto.upper()}"


def node_needs(item):
    """一个节点(deployments.DeployedListener)需要放行的端口; 只监听本机的和没有密码的代理不需要"""
    listener = item.listener
    if inbounds.loopback(listener) or inbounds.is_open_proxy(listener):
        return []
    return [Need(low, proto, 'node', str(item.name), item.label, high if high != low else 0)
            for low, high in port_ranges(listener.get('port')) for proto in listener_transports(listener)]


def uses_acme(nodes, server=None):
    """有没有自动续期的正式证书; 续期时需要从外面访问 80 端口"""
    if server is not None and server.cert_mode in ACME_MODES:
        return True
    layers = [((item.state or {}).get('options') or {}).get('security') or {} for item in nodes]
    return any(layer.get('mode') == 'tls' and not layer.get('use_self_signed') for layer in layers)


def needs(nodes, server=None, ssh_ports=()):
    """所有需要放行的端口

    Args:
        nodes: 节点(deployments.DeployedListener)
        server: 订阅服务器的设置(subscription.ServerConfig)
    """
    result = [need for item in nodes for need in node_needs(item)]
    if server is not None:
        result.append(Need(server.port, 'tcp', 'subscription'))
    if uses_acme(nodes, server):
        result.append(Need(80, 'tcp', 'acme'))
    result += [Need(port, 'tcp', 'ssh') for port in ssh_ports]
    return result


# ============================= 不能放行的端口 =============================

@dataclass(frozen=True)
class Internal:
    """只给本机使用、不能对外放行的端口

    Attributes:
        purpose: 'controller' 管理接口 / 'proxy' 本地代理 / 'dns'
        public: 正在监听所有网卡, 防火墙放行后外面就能访问
        high: 一段端口的最后一个, 只有一个端口时为 0
    """
    port: int
    purpose: str
    public: bool = False
    high: int = 0

    @property
    def last(self):
        return self.high or self.port


def _address(value):
    """"127.0.0.1:9090"、":9090"、"[::]:9090" → (端口, 是否监听所有网卡); 没有端口时返回 None"""
    host, _, port = str(value or '').strip().rpartition(':')
    if not port.isdigit():
        return None
    return int(port), host.strip('[]') in ('', '0.0.0.0', '::', '*')


def internal_ports(config):
    """mihomo 配置中不能对外放行的端口; 设置了用户名密码的本地代理不算"""
    config, result = config or {}, []
    for key in ('external-controller', 'external-controller-tls'):
        found = _address(config.get(key))
        if found:
            result.append(Internal(found[0], 'controller', found[1]))
    if not config.get('authentication'):
        shared = bool(config.get('allow-lan')) and str(config.get('bind-address') or '*') in ('*', '0.0.0.0', '::')
        for key in ('mixed-port', 'port', 'socks-port', 'redir-port', 'tproxy-port'):
            port = config.get(key)
            if isinstance(port, int) and port > 0:
                result.append(Internal(int(port), 'proxy', shared))
    for listener in config.get('listeners') or []:
        if isinstance(listener, dict) and listener.get('type') in inbounds.LOCAL_TYPES and not listener.get('users') and not config.get('authentication'):
            result += [Internal(low, 'proxy', not inbounds.loopback(listener), high if high != low else 0) for low, high in port_ranges(listener.get('port'))]
    dns = config.get('dns')
    found = _address(dns.get('listen')) if isinstance(dns, dict) and dns.get('enable') else None
    if found:
        result.append(Internal(found[0], 'dns', found[1]))
    return result


INTERNAL_REASONS = {
    'controller': tr('{port} 是 mihomo 的管理端口, 能改配置、看所有连接。它只给本机使用, 不能对外放行'),
    'proxy': tr('{port} 是没有密码的本地代理端口, 放行后谁都能用这台服务器上网'),
    'dns': tr('{port} 是 mihomo 的 DNS 端口, 放行后会被别人拿去攻击其它网站'),
}


def refusal(low, high, internal):
    """不能放行这段端口的原因, 可以放行时返回 None"""
    for item in internal:
        if low <= item.last and item.port <= high:
            return INTERNAL_REASONS[item.purpose].format(port=f"{item.port}-{item.high}" if item.high else item.port)
    return None


# ============================= 综合状态 =============================

@dataclass
class PortState:
    """一个需要放行的端口现在的状态; state 见 FirewallInfo.state()"""
    need: Need
    state: str = OPEN
    rule: Optional[PortRule] = None


@dataclass
class FirewallState:
    """
    Attributes:
        ports: 需要放行的端口 [PortState]
        others: 放行了但没有用到的规则
        internal: 不能放行的端口
        exposed: 其中外面能访问到的
    """
    loaded: bool = False
    info: FirewallInfo = field(default_factory=FirewallInfo)
    ports: list = field(default_factory=list)
    others: list = field(default_factory=list)
    internal: list = field(default_factory=list)
    exposed: list = field(default_factory=list)

    @property
    def blocked(self):
        """没有放行、会影响使用的端口"""
        return [item for item in self.ports if item.state != OPEN]

    def status(self):
        """一句话状态和颜色(角色色名称)"""
        if not self.loaded:
            return tr('读取中'), 'faint'
        if self.exposed:
            return tr('管理端口暴露在外') if self.exposed[0].purpose == 'controller' else tr('内部端口暴露在外'), 'bad'
        if not self.info.filtering:
            return tr('没有开启'), 'faint'
        if self.blocked:
            return tr('{n} 个端口没放行').format(n=len(self.blocked)), 'bad'
        return tr('{n} 个端口已放行').format(n=len(self.ports)), 'ok'


def judge(info, wanted, internal):
    """把防火墙的规则和需要的端口对起来, 返回 FirewallState"""
    ports = [PortState(need, info.state(need.port, need.proto, need.last), info.rule_for(need.port, need.proto)) for need in wanted]
    used = {id(item.rule) for item in ports if item.rule}
    others = [rule for rule in info.rules if rule.allow and id(rule) not in used and not any(
        rule.covers(need.port, need.proto) for need in wanted)] if info.active else []
    exposed = [item for item in internal if item.public and any(
        info.state(port, proto) == OPEN for port in {item.port, item.last} for proto in (('tcp', 'udp') if item.purpose == 'dns' else ('tcp',)))]
    return FirewallState(True, info, ports, others, internal, exposed)
