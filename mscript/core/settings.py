"""顶层设置(常规、本地端口、控制器、DNS、hosts、时间同步、TUN、嗅探等): 表单字段、模板, 以及与配置之间的转换

每个 SettingsSection 把配置中的一个部分(顶层键或 dns/tun/sniffer 映射)转换成表单取值,
保存时只写入改动过的项, 其它内容保持原样; 配置中还没有这一部分时写入表单中的所有项。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field
from typing import Callable, Optional

from . import gen, options, yamlio
from .forms import Field, parse_list, text
from .options import declare

LOG_LEVELS = (('silent', tr('silent 不输出')), ('error', 'error'), ('warning', 'warning'), ('info', 'info'),
              ('debug', 'debug'))
MODES = (('rule', tr('rule 按规则分流')), ('global', tr('global 全部走 GLOBAL 组')), ('direct', tr('direct 全部直连')))
ENHANCED_MODES = (('redir-host', tr('redir-host 返回真实 IP')), ('fake-ip', tr('fake-ip 返回虚拟 IP')),
                  ('normal', tr('normal 不处理')))
STACKS = (('mixed', tr('mixed (TCP 用 system, UDP 用 gVisor)')), ('system', 'system'), ('gvisor', 'gvisor'),
          ('mips', tr('mips (mihomo 自己的协议栈)')))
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


@dataclass
class SettingsSection:
    """配置中的一个部分

    Attributes:
        key: 顶层键(如 'dns'); None 表示字段分布在几个顶层键里
        fields: 表单字段; 字段的 key 就是配置中的键(嗅探的端口除外, 见 load/store)
        missing: 配置中有这一部分但没有写某一项时, mihomo 实际使用的值(与字段的默认值不同时才需要列出)
        load: 自定义的 配置 → 表单取值; 默认按字段 key 读取
        store: 自定义的 表单取值 → 配置; 默认按字段 key 写入
    """
    key: Optional[str]
    title: str
    description: str
    fields: list
    missing: dict = field(default_factory=dict)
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
            return options.read(self.fields, {})
        if self.load:
            return self.load(self, source)
        return options.read(self.fields, source, self.missing)

    def exists(self, session):
        return self.key is None or isinstance(session.section(self.key), dict)

    def save(self, session, values, initial):
        """把表单取值写入草稿

        Args:
            initial: 打开表单时的取值; 没有改动的项不会写入(整个部分不存在时全部写入)
        """
        if not self.exists(session):
            initial = None
        if self.store:
            self.store(self, session, values, initial)
            return
        if self.key is None:
            before = yamlio.to_plain(session.data)
            after = options.write(self.fields, dict(before), values, initial)
            for key in [key for key in {**before, **after} if before.get(key) != after.get(key) or (key in before) != (key in after)]:
                if key in after:
                    session.set_section(key, after[key])
                else:
                    session.remove_section(key)
            return
        target = options.write(self.fields, yamlio.to_plain(session.section(self.key)) or {}, values, initial)
        if target:
            session.set_section(self.key, _ordered(target, [options.path_of(f)[0] for f in self.fields]))
        else:
            session.remove_section(self.key)


def _ordered(target, order):
    """按 order 排列(其它的键排在后面, 保持原顺序)"""
    result = {key: target[key] for key in order if key in target}
    result.update({key: value for key, value in target.items() if key not in result})
    return result


# ============================= 常规设置 =============================

GENERAL = SettingsSection(None, tr('常规设置'), tr('运行模式、日志、IPv6 和连接方式'), [
    Field('mode', tr('运行模式'), 'select', default='rule', choices=MODES, section=tr('常规')),
    Field('log-level', tr('日志等级'), 'select', default='info', choices=LOG_LEVELS, section=tr('常规')),
    Field('ipv6', "IPv6", 'bool', default=True, section=tr('常规'), help=tr('关闭后不解析 AAAA 记录, 不使用 IPv6 出站')),
    Field('unified-delay', tr('统一延迟(测速去掉握手时间)'), 'bool', default=False, section=tr('常规')),
    Field('tcp-concurrent', tr('TCP 并发连接所有解析出的 IP'), 'bool', default=False, section=tr('常规')),
    Field('find-process-mode', tr('进程匹配'), 'select', default='strict', choices=FIND_PROCESS, section=tr('常规'),
          help=tr('服务器上一般不需要')),
    *declare("interface-name routing-mark:int", tr('连接')),
    *declare("keep-alive-idle:int keep-alive-interval:int disable-keep-alive:bool global-ua etag-support:on", tr('连接'), advanced=True),
])

_LOCAL = tr('本地端口')
PORTS = SettingsSection(None, tr('本地代理和登录'), tr('给浏览器、软件和局域网设备使用的代理端口, 以及谁能使用它们'), [
    *declare("mixed-port:int port:int socks-port:int redir-port:int tproxy-port:int", _LOCAL, scope='local'),
    *declare("allow-lan:bool bind-address authentication:pairs", tr('谁能使用')),
    *declare("skip-auth-prefixes:list lan-allowed-ips:list lan-disallowed-ips:list", tr('谁能使用'), advanced=True),
    *declare("inbound-tfo:bool inbound-mptcp:bool", tr('谁能使用'), advanced=True),
])


def _controlled(values):
    return any(text(values, key) for key in ('external-controller', 'external-controller-tls'))


CONTROLLER = SettingsSection(None, tr('控制器和网页面板'), tr('实时数据、热重载和网页面板都通过控制器连接 mihomo'), [
    Field('external-controller', tr('外部控制器地址'), section=tr('外部控制器'), placeholder=tr('如 127.0.0.1:9090, 留空关闭'),
          help=tr('设置后修改配置可以热重载, 不必重启服务; 不要监听公网地址')),
    Field('secret', tr('控制器密钥'), section=tr('外部控制器'), placeholder=tr('留空不验证'), visible=_controlled),
    *declare("external-controller-tls external-controller-unix external-controller-pipe external-controller-routing-mark:int "
             "external-doh-server", tr('外部控制器'), advanced=True),
    *declare("external-ui external-ui-name external-ui-url", tr('网页面板')),
    *declare("external-controller-cors.allow-origins:list external-controller-cors.allow-private-network:on", tr('网页面板'), advanced=True),
])

GEO = SettingsSection(None, tr('Geo 数据'), tr('GEOIP、GEOSITE 和 ASN 规则使用的数据; 预设的规则集合不需要它'), [
    *declare("geo-auto-update:bool", tr('Geo 数据')),
    *declare("geo-update-interval:int", tr('Geo 数据'), visible=lambda v: bool(v.get('geo-auto-update'))),
    *declare("geodata-mode:bool geodata-loader=memconservative|standard geosite-matcher=succinct|mph", tr('Geo 数据')),
    *declare("geox-url.geosite geox-url.mmdb geox-url.geoip geox-url.asn", tr('下载地址')),
])

NTP = SettingsSection('ntp', tr('时间同步'), tr('系统时间不准时, 让 mihomo 使用网络时间(VMess、Reality 等对时间有要求)'), [
    *declare("enable:bool server port:int interval:int dialer-proxy write-to-system:bool", tr('时间同步'), scope='ntp')])

CERTS = SettingsSection('tls', tr('证书'), tr('控制器使用 HTTPS 时的证书, 以及额外信任的证书'), [
    *declare("custom-certifactes:lines", tr('信任的证书'), scope='tls'),
    *declare("certificate private-key", tr('控制器的证书'), scope='tls'),
    *declare("client-auth-type=request|require-any|verify-if-given|require-and-verify client-auth-cert ech-key:area", tr('控制器的证书'),
             scope='tls', advanced=True)])

HOSTS = SettingsSection(None, "hosts", tr('指定域名对应的 IP, 或把一个域名指向另一个域名'), [
    Field('hosts', tr('对应关系'), 'map', section="hosts", codec='comma', placeholder="*.example.com: 192.0.2.1",
          help=tr('每行一个, 写成 域名: IP。域名可以用 * 和 +. 通配; 有几个 IP 时用逗号分隔; 也可以写另一个域名。'))])

STORAGE = SettingsSection(None, tr('缓存和实验功能'), tr('重启后保留哪些信息, 以及 mihomo 的实验选项'), [
    *declare("profile.store-selected:on profile.store-fake-ip:bool", tr('缓存')),
    *declare("experimental.quic-go-disable-gso:bool experimental.quic-go-disable-ecn:on experimental.dialer-ip4p-convert:bool", tr('实验功能'))])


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
    Field('fake-ip-filter', tr('不使用 fake-ip 的域名'), 'list', section="DNS", visible=_fake_ip, sep='\n'),
    *declare("fake-ip-filter-mode=blacklist|whitelist|rule fake-ip-range6 fake-ip-ttl:int fake-ip-disable-mapping:bool", "DNS", visible=_fake_ip,
             advanced=True, scope='dns'),
    Field('respect-rules', tr('DNS 查询也按规则走出站'), 'bool', default=False, section="DNS",
          help=tr('开启后要填写「解析代理服务器域名用的 DNS」')),
    Field('use-hosts', tr('使用配置中的 hosts'), 'bool', default=True, section="DNS"),
    Field('use-system-hosts', tr('使用系统 hosts'), 'bool', default=True, section="DNS"),
    Field('default-nameserver', tr('默认 DNS(纯 IP)'), 'list', section=tr('上游服务器'),
          help=tr('用于解析其它 DNS 服务器的域名')),
    Field('nameserver', tr('DNS 服务器'), 'list', section=tr('上游服务器'), help=tr('逗号分隔, 如 https://1.1.1.1/dns-query')),
    Field('fallback', tr('备用 DNS 服务器'), 'list', section=tr('上游服务器')),
    Field('proxy-server-nameserver', tr('解析代理服务器域名用的 DNS'), 'list', section=tr('上游服务器'),
          needed=lambda v: bool(v.get('respect-rules') or v.get('proxy-server-nameserver-policy'))),
    Field('direct-nameserver', tr('直连出站用的 DNS'), 'list', section=tr('上游服务器')),
    *declare("nameserver-policy:comma", tr('按域名指定服务器'), scope='dns'),
    *declare("proxy-server-nameserver-policy:comma direct-nameserver-follow-policy:bool", tr('按域名指定服务器'), advanced=True, scope='dns'),
    *declare("fallback-filter.geoip:on fallback-filter.geoip-code fallback-filter.geosite:list fallback-filter.ipcidr:list fallback-filter.domain:list "
             "fallback-lazy-query:bool", tr('什么时候用备用服务器'), visible=lambda v: bool(v.get('fallback')), scope='dns'),
    *declare("prefer-h3:bool cache-algorithm=lru|arc cache-max-size:int ipv6-timeout:int listen-routing-mark:int", tr('其它参数'), advanced=True, scope='dns'),
], missing={
    'enable': False, 'fake-ip-filter': ['dns.msftncsi.com', 'www.msftncsi.com', 'www.msftconnecttest.com'],
    'default-nameserver': ['114.114.114.114', '223.5.5.5', '8.8.8.8', '1.0.0.1'],
    'nameserver': ['https://doh.pub/dns-query', 'tls://223.5.5.5:853'],
})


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
    *declare("route-exclude-address:list route-address:list include-interface:list exclude-interface:list", tr('哪些流量进入 TUN'), scope='tun'),
    *declare("route-address-set:list route-exclude-address-set:list include-uid:numbers include-uid-range:list exclude-uid:numbers exclude-uid-range:list "
             "exclude-src-port:numbers exclude-src-port-range:list exclude-dst-port:numbers exclude-dst-port-range:list include-mac-address:list "
             "exclude-mac-address:list include-package:list exclude-package:list include-android-user:numbers", tr('哪些流量进入 TUN'), advanced=True,
             scope='tun'),
    *declare("dns-mode=disabled|native|hijack inet6-address:list loopback-address:list gso:bool gso-max-size:int endpoint-independent-nat:bool "
             "udp-timeout:int icmp-timeout:int disable-icmp-forwarding:bool congestion-controller=cubic|reno|bbr|bbr3 iproute2-table-index:int "
             "iproute2-rule-index:int auto-redirect-input-mark:int auto-redirect-output-mark:int auto-redirect-iproute2-fallback-rule-index:int",
             tr('其它参数'), advanced=True, scope='tun'),
], missing={'stack': '', 'dns-hijack': ['0.0.0.0:53']})


# ============================= 嗅探 =============================

# (协议, 表单中的端口字段, 没有写端口时 mihomo 使用的端口)
SNIFF_PROTOCOLS = (('HTTP', 'http-ports', ['80']), ('TLS', 'tls-ports', ['443']), ('QUIC', 'quic-ports', ['443']))

OVERRIDES = (('', tr('和上面的设置相同')), ('on', tr('替换')), ('off', tr('不替换')))


def sniff_entries(source):
    """{协议(大写): (配置中的键, 内容)}; 没有 sniff 时读取旧写法 sniffing + port-whitelist"""
    sniff = source.get('sniff')
    if sniff:
        return {str(name).upper(): (name, entry or {}) for name, entry in sniff.items()}
    ports = source.get('port-whitelist') or []
    return {str(name).upper(): (str(name).upper(), {'ports': list(ports)}) for name in source.get('sniffing') or []}


def _sniffer_load(section, source):
    source = yamlio.to_plain(source) or {}
    values = {f.key: options.value_of(f, source, section.missing) for f in section.fields if not f.key.endswith(('-ports', '-override'))}
    entries = sniff_entries(source)
    for proto, key, usual in SNIFF_PROTOCOLS:
        override = entries[proto][1].get('override-destination') if proto in entries else None
        values[f"{proto.lower()}-override"] = '' if override is None else 'on' if override else 'off'
        if proto in entries:
            values[key] = parse_list(entries[proto][1].get('ports')) or list(usual)
        else:
            values[key] = []
    return values


def _sniffer_store(section, session, values, initial):
    target = options.write([f for f in section.fields if not f.key.endswith(('-ports', '-override'))], yamlio.to_plain(session.section('sniffer')) or {}, values, initial)
    fields = {f.key: f for f in section.fields}
    if initial is None or any(options.changed(fields[key], values, initial) for _, key, _ in SNIFF_PROTOCOLS):
        entries = sniff_entries(target)
        for proto, key, _ in SNIFF_PROTOCOLS:
            if initial is not None and not options.changed(fields[key], values, initial):
                continue
            ports = options.config_value(fields[key], values)
            name, entry = entries.get(proto, (proto, {}))
            if ports:
                entries[proto] = (name, dict(entry, ports=ports))
            else:
                entries.pop(proto, None)
        target['sniff'] = dict(entries.values())
        if not target['sniff']:
            del target['sniff']
    for proto, _, _ in SNIFF_PROTOCOLS:
        f = fields[f"{proto.lower()}-override"]
        entry = sniff_entries(target).get(proto) if target.get('sniff') else None
        if entry and options.changed(f, values, initial or {}):
            content = {key: value for key, value in entry[1].items() if key != 'override-destination'}
            if values[f.key]:
                content['override-destination'] = values[f.key] == 'on'
            target['sniff'][entry[0]] = content
    order = ['enable', 'force-dns-mapping', 'parse-pure-ip', 'override-destination', 'sniff', 'force-domain',
             'skip-domain', 'skip-src-address', 'skip-dst-address']
    session.set_section('sniffer', _ordered(target, order))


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
    *declare("skip-src-address:list skip-dst-address:list", tr('不嗅探这些地址'), scope='sniffer'),
    *[Field(f"{proto.lower()}-override", tr('{proto} 用域名替换连接目标').format(proto=proto), 'select', default='', choices=OVERRIDES, advanced=True,
            section=tr('每种协议单独设置')) for proto, _, _ in SNIFF_PROTOCOLS],
], missing={'enable': False, 'override-destination': True, 'skip-domain': []}, load=_sniffer_load, store=_sniffer_store)

# ============================= 客户端的常规设置 =============================

def _port_check(value, values, ctx):
    from .validators import port_error
    return port_error(value) if value not in (None, '') else None


CLIENT_GENERAL = SettingsSection(None, tr('常规设置'), tr('本地端口、局域网共享、运行模式和面板'), [
    Field('mixed-port', tr('本地代理端口(HTTP + SOCKS5)'), 'int', default=7890, optional=True, section=tr('本地端口'), check=_port_check,
          help=tr('电脑上的浏览器和软件把代理设成 127.0.0.1 加这个端口')),
    Field('allow-lan', tr('允许局域网设备连接'), 'bool', default=False, section=tr('本地端口'),
          help=tr('开启后同一个网络里的其它设备也能用这台设备的代理')),
    Field('mode', tr('运行模式'), 'select', default='rule', choices=MODES, section=tr('常规')),
    Field('log-level', tr('日志等级'), 'select', default='info', choices=LOG_LEVELS, section=tr('常规')),
    Field('ipv6', "IPv6", 'bool', default=False, section=tr('常规'), help=tr('关闭后不解析 AAAA 记录, 不使用 IPv6 出站')),
    Field('unified-delay', tr('统一延迟(测速去掉握手时间)'), 'bool', default=False, section=tr('常规')),
    Field('tcp-concurrent', tr('TCP 并发连接所有解析出的 IP'), 'bool', default=False, section=tr('常规')),
    Field('find-process-mode', tr('进程匹配'), 'select', default='strict', choices=FIND_PROCESS, section=tr('常规'),
          help=tr('按程序名分流时需要')),
    Field('external-controller', tr('外部控制器地址'), section=tr('外部控制器'), placeholder=tr('如 127.0.0.1:9090, 留空关闭'),
          help=tr('网页面板用它连接客户端; 只监听本机时别的设备访问不到')),
    Field('secret', tr('控制器密钥'), section=tr('外部控制器'), placeholder=tr('留空不验证'),
          visible=lambda v: bool(text(v, 'external-controller'))),
], missing={'mixed-port': None, 'ipv6': True})

SECTIONS = {'general': GENERAL, 'ports': PORTS, 'controller': CONTROLLER, 'geo': GEO, 'dns': DNS, 'hosts': HOSTS, 'ntp': NTP, 'certs': CERTS,
            'storage': STORAGE, 'tun': TUN, 'sniffer': SNIFFER, 'client-general': CLIENT_GENERAL}


# ============================= DNS 服务器的参数 =============================

SERVER_PLACES = ('nameserver', 'proxy-server-nameserver', 'direct-nameserver', 'fallback', 'default-nameserver')


def server_fields(targets):
    """「添加 DNS 服务器」的表单: 地址、经过哪条线路和附加参数

    Args:
        targets: 可以选的出站名称
    """
    basic, more = tr('DNS 服务器'), tr('附加参数')
    names = {f.key: f.label for f in DNS.fields}
    encrypted = lambda v: text(v, 'address').startswith(('https://', 'tls://', 'quic://', 'h3://'))
    return [
        Field('address', tr('地址'), required=True, section=basic, placeholder="https://1.1.1.1/dns-query",
              help=tr('支持 1.1.1.1、tcp://、tls://、https://、quic://、system(系统设置的)、dhcp://网卡 和 rcode://。')),
        Field('place', tr('用在哪里'), 'select', default='nameserver', choices=[(key, names[key]) for key in SERVER_PLACES], section=basic),
        Field('detour', tr('经过哪条线路查询'), 'select', default='', section=basic,
              choices=[('', tr('直接查询')), ('RULES', tr('按规则决定'))] + [(name, name) for name in targets]),
        Field('h3', tr('强制 HTTP/3'), 'bool', section=more, visible=lambda v: text(v, 'address').startswith('https://')),
        Field('skip-cert-verify', tr('不验证证书'), 'bool', section=more, visible=encrypted),
        Field('name-cert-verify', tr('按这个域名验证证书'), section=more, visible=encrypted),
        Field('ecs', tr('告诉服务器的网段(ECS)'), section=more, placeholder="1.1.1.1/24", help=tr('让服务器按这个地址返回离它近的结果。')),
        Field('ecs-override', tr('强制使用这个网段'), 'bool', section=more, visible=lambda v: bool(text(v, 'ecs'))),
        Field('disable-ipv4', tr('丢弃 IPv4 结果'), 'bool', section=more),
        Field('disable-ipv6', tr('丢弃 IPv6 结果'), 'bool', section=more),
        Field('disable-qtype-65', tr('丢弃 HTTPS 类型的结果'), 'bool', section=more),
    ]


def server_text(values):
    """表单取值 → 一个 DNS 服务器, 如 https://8.8.8.8/dns-query#线路&h3=true"""
    params = [values['detour']] if values.get('detour') else []
    params += [f"{key}={text(values, key)}" for key in ('name-cert-verify', 'ecs') if text(values, key)]
    params += [f"{key}=true" for key in ('h3', 'skip-cert-verify', 'ecs-override', 'disable-ipv4', 'disable-ipv6', 'disable-qtype-65') if values.get(key)]
    return text(values, 'address') + ("#" + "&".join(params) if params else '')
