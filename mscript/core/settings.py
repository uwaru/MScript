"""常规设置、DNS、TUN、嗅探: 表单字段、模板, 以及与配置之间的转换

每个 SettingsSection 把配置中的一个部分(顶层键或 dns/tun/sniffer 映射)转换成表单取值,
保存时只写入有改动的项和原本就存在的项, 未改动且原来不存在的项不会写入配置。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass
from typing import Callable, Optional

from . import gen
from .forms import Field, optional_int, parse_list, text

LOG_LEVELS = (('silent', tr('silent 不输出')), ('error', 'error'), ('warning', 'warning'), ('info', 'info'),
              ('debug', 'debug'))
MODES = (('rule', tr('rule 按规则分流')), ('global', tr('global 全部走 GLOBAL 组')), ('direct', tr('direct 全部直连')))
ENHANCED_MODES = (('redir-host', tr('redir-host 返回真实 IP')), ('fake-ip', tr('fake-ip 返回虚拟 IP')),
                  ('normal', tr('normal 不处理')))
STACKS = (('mixed', tr('mixed (TCP 用 system, UDP 用 gVisor)')), ('system', 'system'), ('gvisor', 'gvisor'))
FIND_PROCESS = (('off', tr('off 不查找')), ('strict', tr('strict 自动')), ('always', tr('always 总是查找')))

FAKE_IP_RANGE = "198.18.0.1/16"
FAKE_IP_FILTER = ['*.lan', '*.local', '*.localdomain', '+.msftconnecttest.com', '+.msftncsi.com',
                  'time.*.com', 'ntp.*.com', '+.stun.*.*', '+.stun.*.*.*', 'localhost.ptlogin2.qq.com']
DNS_SERVERS = {
    'cn': {
        'label': tr('国内 DNS (阿里 / 腾讯)'),
        'default-nameserver': ['223.5.5.5', '119.29.29.29'],
        'nameserver': ['https://dns.alidns.com/dns-query', 'https://doh.pub/dns-query'],
    },
    'global': {
        'label': tr('境外 DNS (Cloudflare / Google)'),
        'default-nameserver': ['1.1.1.1', '8.8.8.8'],
        'nameserver': ['https://cloudflare-dns.com/dns-query', 'https://dns.google/dns-query'],
    },
}
DNS_TEMPLATES = (
    ('redir-host', tr('redir-host: 返回真实 IP(服务器常用)')),
    ('fake-ip', tr('fake-ip: 返回虚拟 IP, 配合 TUN 使用(客户端常用)')),
)


def dns_template(mode='redir-host', region='global', listen=None):
    """DNS 配置模板

    Args:
        mode: 'redir-host' / 'fake-ip'
        region: DNS_SERVERS 的键
        listen: DNS 服务监听地址, None 时不监听
    """
    servers = DNS_SERVERS[region]
    dns = {'enable': True}
    if listen:
        dns['listen'] = listen
    dns['ipv6'] = False
    dns['enhanced-mode'] = mode
    if mode == 'fake-ip':
        dns['fake-ip-range'] = FAKE_IP_RANGE
        dns['fake-ip-filter'] = list(FAKE_IP_FILTER)
    dns['default-nameserver'] = list(servers['default-nameserver'])
    dns['nameserver'] = list(servers['nameserver'])
    dns['proxy-server-nameserver'] = list(servers['nameserver'])
    return dns


def tun_template(auto_redirect=False):
    """TUN 模板; auto_redirect 只在 Linux 上可用"""
    return {'enable': True, 'stack': 'mixed', 'auto-route': True, 'auto-redirect': auto_redirect,
            'auto-detect-interface': True, 'dns-hijack': ['any:53', 'tcp://any:53']}


def sniffer_template():
    return {'enable': True, 'force-dns-mapping': True, 'parse-pure-ip': True, 'override-destination': False,
            'sniff': {'HTTP': {'ports': [80, '8080-8880'], 'override-destination': True},
                      'TLS': {'ports': [443, 8443]}, 'QUIC': {'ports': [443, 8443]}},
            'skip-domain': ['Mijia Cloud', '+.push.apple.com']}


# ============================= 通用转换 =============================

def _plain(value):
    from .yamlio import to_plain
    return to_plain(value)


def field_value(f, raw):
    """配置中的值 → 表单取值"""
    raw = _plain(raw)
    if f.kind == 'bool':
        return bool(raw) if raw is not None else bool(f.default)
    if f.kind == 'list':
        if raw is None:
            return [str(item) for item in f.default or []]
        return [str(item) for item in raw] if isinstance(raw, list) else parse_list(raw)
    if f.kind == 'int':
        return raw if raw is not None else f.default
    if raw is None:
        return f.default if f.default is not None else ''
    return str(raw) if f.kind == 'text' else raw


def config_value(f, values):
    """表单取值 → 配置中的值; 空值返回 None(表示删除该项)"""
    if f.kind == 'bool':
        return bool(values.get(f.key))
    if f.kind == 'list':
        items = parse_list(values.get(f.key))
        return [int(item) if item.isdigit() else item for item in items] if f.key.endswith('ports') else items
    if f.kind == 'int':
        return optional_int(values, f.key) if f.optional else int(values.get(f.key))
    if f.kind == 'text':
        return text(values, f.key) or None
    return values.get(f.key)


@dataclass
class SettingsSection:
    """配置中的一个部分

    Attributes:
        key: 顶层键('dns' / 'tun' / 'sniffer'); None 表示顶层的常规设置
        fields: 表单字段; 字段的 key 就是配置中的键(嗅探的端口除外, 见 load/store)
        load: 自定义的 配置 → 表单取值; 默认按字段 key 读取
        store: 自定义的 表单取值 → 配置; 默认按字段 key 写入
    """
    key: Optional[str]
    title: str
    description: str
    fields: list
    load: Optional[Callable] = None
    store: Optional[Callable] = None

    def source(self, session):
        if self.key is None:
            return session.data
        value = session.section(self.key)
        return value if isinstance(value, dict) else {}

    def values(self, session):
        """当前配置对应的表单取值"""
        source = self.source(session)
        if not self.exists(session):
            return {f.key: field_value(f, None) for f in self.fields}
        if self.load:
            return self.load(self, source)
        return {f.key: field_value(f, source.get(f.key)) for f in self.fields}

    def exists(self, session):
        return self.key is None or isinstance(session.section(self.key), dict)

    def save(self, session, values, initial):
        """把表单取值写入草稿

        Args:
            initial: 打开表单时的取值; 未改动且配置中原来没有的项不会写入(整个部分不存在时全部写入)
        """
        if not self.exists(session):
            initial = {}
        if self.store:
            self.store(self, session, values, initial)
            return
        if self.key is None:
            for f in self.fields:
                if f.key in session.data or values.get(f.key) != initial.get(f.key):
                    value = config_value(f, values)
                    if value in (None, []):
                        session.remove_section(f.key)
                    else:
                        session.set_section(f.key, value)
            return
        target = dict(_plain(session.section(self.key)) or {})
        merge_fields(target, self.fields, values, initial)
        session.set_section(self.key, _ordered(target, self.fields))


def merge_fields(target, fields, values, initial):
    for f in fields:
        if f.key in target or values.get(f.key) != initial.get(f.key):
            value = config_value(f, values)
            if value in (None, []):
                target.pop(f.key, None)
            else:
                target[f.key] = value


def _ordered(target, fields):
    """按字段定义的顺序排列(字段以外的键排在后面, 保持原顺序)"""
    order = [f.key for f in fields]
    result = {key: target[key] for key in order if key in target}
    result.update({key: value for key, value in target.items() if key not in result})
    return result


# ============================= 常规设置 =============================

GENERAL = SettingsSection(None, tr('常规设置'), tr('运行模式、日志、IPv6、外部控制器(热重载需要)等顶层设置'), [
    Field('mode', tr('运行模式'), 'select', default='rule', choices=MODES, section=tr('常规')),
    Field('log-level', tr('日志等级'), 'select', default='info', choices=LOG_LEVELS, section=tr('常规')),
    Field('ipv6', "IPv6", 'bool', default=True, section=tr('常规'), help=tr('关闭后不解析 AAAA 记录, 不使用 IPv6 出站')),
    Field('allow-lan', tr('允许局域网连接 mixed-port 等端口'), 'bool', default=False, section=tr('常规')),
    Field('unified-delay', tr('统一延迟(测速去掉握手时间)'), 'bool', default=False, section=tr('常规')),
    Field('tcp-concurrent', tr('TCP 并发连接所有解析出的 IP'), 'bool', default=False, section=tr('常规')),
    Field('find-process-mode', tr('进程匹配'), 'select', default='off', choices=FIND_PROCESS, section=tr('常规'),
          help=tr('服务器上一般不需要')),
    Field('keep-alive-interval', tr('TCP keep-alive 间隔(秒)'), 'int', optional=True, section=tr('常规')),
    Field('external-controller', tr('外部控制器地址'), section=tr('外部控制器'), placeholder=tr('如 127.0.0.1:9090, 留空关闭'),
          help=tr('设置后修改配置可以热重载, 不必重启服务; 不要监听公网地址')),
    Field('secret', tr('控制器密钥'), section=tr('外部控制器'), placeholder=tr('留空不验证'),
          visible=lambda v: bool(text(v, 'external-controller'))),
    Field('geodata-mode', tr('GeoIP 使用 dat 格式'), 'bool', default=False, section=tr('Geo 数据'),
          help=tr('只影响 GEOIP/GEOSITE 规则; 预设规则集合不需要 Geo 数据')),
    Field('geo-auto-update', tr('自动更新 Geo 数据'), 'bool', default=False, section=tr('Geo 数据')),
    Field('geo-update-interval', tr('更新间隔(小时)'), 'int', optional=True, section=tr('Geo 数据'),
          visible=lambda v: bool(v.get('geo-auto-update'))),
])


def random_secret():
    return gen.random_password(24)


# ============================= DNS =============================

def _fake_ip(values):
    return values.get('enhanced-mode') == 'fake-ip'


DNS = SettingsSection('dns', "DNS", tr('mihomo 内置 DNS: 解析出站域名; fake-ip / redir-host 模式'), [
    Field('enable', tr('启用'), 'bool', default=True, section="DNS"),
    Field('listen', tr('监听地址'), section="DNS", placeholder=tr('如 127.0.0.1:1053, 留空不提供 DNS 服务')),
    Field('ipv6', tr('解析 IPv6 (AAAA)'), 'bool', default=False, section="DNS"),
    Field('enhanced-mode', tr('模式'), 'select', default='redir-host', choices=ENHANCED_MODES, section="DNS"),
    Field('fake-ip-range', tr('fake-ip 地址段'), default=FAKE_IP_RANGE, section="DNS", visible=_fake_ip),
    Field('fake-ip-filter', tr('不使用 fake-ip 的域名'), 'list', section="DNS", visible=_fake_ip),
    Field('respect-rules', tr('DNS 查询也按规则走出站'), 'bool', default=False, section="DNS",
          help=tr('开启时需要设置 proxy-server-nameserver')),
    Field('use-hosts', tr('使用配置中的 hosts'), 'bool', default=True, section="DNS"),
    Field('use-system-hosts', tr('使用系统 hosts'), 'bool', default=True, section="DNS"),
    Field('default-nameserver', tr('默认 DNS(纯 IP)'), 'list', section=tr('上游服务器'),
          help=tr('用于解析其它 DNS 服务器的域名')),
    Field('nameserver', tr('DNS 服务器'), 'list', section=tr('上游服务器'), help=tr('逗号分隔, 如 https://1.1.1.1/dns-query')),
    Field('fallback', tr('备用 DNS 服务器'), 'list', section=tr('上游服务器')),
    Field('proxy-server-nameserver', tr('解析代理服务器域名用的 DNS'), 'list', section=tr('上游服务器')),
    Field('direct-nameserver', tr('直连出站用的 DNS'), 'list', section=tr('上游服务器')),
])


# ============================= TUN =============================

TUN = SettingsSection('tun', "TUN", tr('虚拟网卡: 接管本机所有流量(服务器上一般不需要)'), [
    Field('enable', tr('启用'), 'bool', default=False, section="TUN"),
    Field('stack', tr('网络栈'), 'select', default='mixed', choices=STACKS, section="TUN"),
    Field('device', tr('网卡名称'), section="TUN", placeholder=tr('留空自动')),
    Field('auto-route', tr('自动设置路由'), 'bool', default=True, section="TUN"),
    Field('auto-redirect', tr('自动配置 nftables 重定向(Linux)'), 'bool', default=False, section="TUN"),
    Field('auto-detect-interface', tr('自动选择出口网卡'), 'bool', default=True, section="TUN"),
    Field('strict-route', tr('严格路由'), 'bool', default=False, section="TUN"),
    Field('dns-hijack', tr('劫持的 DNS 地址'), 'list', default=['any:53', 'tcp://any:53'], section="TUN"),
    Field('mtu', "MTU", 'int', optional=True, section="TUN"),
])


# ============================= 嗅探 =============================

SNIFF_PROTOCOLS = (('HTTP', 'http-ports'), ('TLS', 'tls-ports'), ('QUIC', 'quic-ports'))


def _sniffer_load(section, source):
    source = _plain(source) or {}
    values = {f.key: field_value(f, source.get(f.key)) for f in section.fields if not f.key.endswith('-ports')}
    sniff = source.get('sniff') or {}
    for proto, key in SNIFF_PROTOCOLS:
        ports = (sniff.get(proto) or {}).get('ports')
        values[key] = [str(port) for port in ports] if isinstance(ports, list) else []
    return values


def _sniffer_store(section, session, values, initial):
    target = dict(_plain(session.section('sniffer')) or {})
    merge_fields(target, [f for f in section.fields if not f.key.endswith('-ports')], values, initial)
    sniff = dict(target.get('sniff') or {})
    for proto, key in SNIFF_PROTOCOLS:
        f = next(item for item in section.fields if item.key == key)
        ports = config_value(f, values)
        entry = dict(sniff.get(proto) or {})
        if ports:
            entry['ports'] = ports
            sniff[proto] = entry
        else:
            sniff.pop(proto, None)
    if sniff:
        target['sniff'] = sniff
    else:
        target.pop('sniff', None)
    order = ['enable', 'force-dns-mapping', 'parse-pure-ip', 'override-destination', 'sniff', 'force-domain',
             'skip-domain', 'skip-src-address', 'skip-dst-address']
    result = {key: target[key] for key in order if key in target}
    result.update({key: value for key, value in target.items() if key not in result})
    session.set_section('sniffer', result)


SNIFFER = SettingsSection('sniffer', tr('嗅探'), tr('从 HTTP/TLS/QUIC 流量中识别域名, 让纯 IP 连接也能按域名规则分流'), [
    Field('enable', tr('启用'), 'bool', default=True, section=tr('嗅探')),
    Field('force-dns-mapping', tr('对 redir-host 结果强制嗅探'), 'bool', default=True, section=tr('嗅探')),
    Field('parse-pure-ip', tr('对纯 IP 连接嗅探'), 'bool', default=True, section=tr('嗅探')),
    Field('override-destination', tr('用嗅探到的域名替换连接目标'), 'bool', default=False, section=tr('嗅探')),
    Field('http-ports', tr('HTTP 端口'), 'list', default=['80', '8080-8880'], section=tr('端口')),
    Field('tls-ports', tr('TLS 端口'), 'list', default=['443', '8443'], section=tr('端口')),
    Field('quic-ports', tr('QUIC 端口'), 'list', default=['443', '8443'], section=tr('端口')),
    Field('force-domain', tr('强制嗅探的域名'), 'list', section=tr('域名')),
    Field('skip-domain', tr('跳过嗅探的域名'), 'list', default=['Mijia Cloud', '+.push.apple.com'], section=tr('域名')),
], load=_sniffer_load, store=_sniffer_store)

SECTIONS = {'general': GENERAL, 'dns': DNS, 'tun': TUN, 'sniffer': SNIFFER}
