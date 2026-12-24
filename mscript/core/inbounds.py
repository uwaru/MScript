"""入站(listeners 中的一项)的表单字段

    form_fields(类型)      一个入站的全部设置, 用于手写的入站和不是节点的入站(本地代理、透明代理、端口转发等)
    extra_fields(协议)     已部署节点的部署表单以外的设置
"""

from __future__ import annotations

from mscript.i18n import tr

import ipaddress
from dataclasses import dataclass, replace

from . import limits, options, validators
from .forms import Field
from .lines import BBR, CIPHERS, MKCP, PLACEMENTS, QUIC_WINDOWS, REALM, SECURITY_NAMES
from .ports import LAST, port_ranges

BASIC, USERS, TRANSPORT, TLS, MUX, WHERE, MORE = (
    tr('基本'), tr('用户'), tr('传输层'), tr('加密和伪装'), tr('多路复用'), tr('流量去向'), tr('其它参数'))
CONGESTION = 'bbr|cubic|new_reno'


@dataclass(frozen=True)
class InboundType:
    key: str
    name: str
    note: str
    preset: dict


# 可以直接新建的入站; 其它类型是代理协议, 通过部署节点创建
TYPES = (
    InboundType('mixed', "HTTP + SOCKS5", tr('同一个端口同时提供 HTTP 和 SOCKS5 代理'), {'port': 7890, 'listen': '127.0.0.1', 'udp': True}),
    InboundType('socks', "SOCKS5", tr('普通的 SOCKS5 代理'), {'port': 1080, 'listen': '127.0.0.1', 'udp': True}),
    InboundType('http', "HTTP", tr('普通的 HTTP 代理'), {'port': 8080, 'listen': '127.0.0.1'}),
    InboundType('tunnel', tr('端口转发'), tr('把一个端口的流量转发到固定的地址'), {'port': 8000, 'listen': '0.0.0.0', 'network': ['tcp', 'udp']}),
    InboundType('redir', "Redirect", tr('透明代理, 配合 iptables REDIRECT, 只有 TCP'), {'port': 7892, 'listen': '0.0.0.0'}),
    InboundType('tproxy', "TPROXY", tr('透明代理, 配合 iptables TPROXY'), {'port': 7893, 'listen': '0.0.0.0', 'udp': True}),
    InboundType('tun', "TUN", tr('多建一个虚拟网卡'), {'stack': 'system', 'auto-route': False, 'inet4-address': ['198.19.0.1/30']}),
    InboundType('hysteria2-realm', "Hysteria2 Realm", tr('帮没有公网端口的 Hysteria2 打洞的服务器'), {'port': 8443, 'listen': '0.0.0.0'}),
    InboundType('tuic', "TUIC v4", tr('旧版 TUIC, 用 Token 登录'), {'port': 10443, 'listen': '0.0.0.0', 'alpn': ['h3']}),
)
TYPES_BY_KEY = {item.key: item for item in TYPES}

# 本地代理: 没有设置用户时, 能连到端口的人都能使用
LOCAL_TYPES = ('mixed', 'socks', 'http', 'redir', 'tproxy')

# 加密方式 → 所在的键
LAYERS = {'tls': 'certificate', 'reality': 'reality-config', 'shadow-tls': 'shadow-tls', 'restls': 'res-tls', 'jls': 'jls-config', 'tlsmirror': 'tlsmirror-config'}
TLS_KEYS = ('certificate', 'private-key', 'ech-key', 'client-auth-type', 'client-auth-cert')


def port_error(value):
    if not port_ranges(value):
        return tr('写成 443、443,8443 或 20000-30000 这样, 端口在 1 到 {last} 之间').format(last=LAST)
    return None


def listen_error(value):
    try:
        ipaddress.ip_address(value.strip('[]'))
    except ValueError:
        return None if value == '*' else tr('要填写 IP 地址, 如 0.0.0.0、:: 或 127.0.0.1')
    return None


def loopback(listener):
    """只监听本机"""
    try:
        return ipaddress.ip_address(str(listener.get('listen') or '0.0.0.0').strip('[]')).is_loopback
    except ValueError:
        return False


def is_open_proxy(listener, config=None):
    """没有密码、又不是只给本机用的代理: 能连到端口的人都能用它上网"""
    return (listener.get('type') in LOCAL_TYPES and not listener.get('users') and not (config or {}).get('authentication')
            and not loopback(listener))


# ============================= 公共字段 =============================

def security_field(layers):
    """入站的加密方式: 切换时删除另一种方式的设置, 并补上 enable"""
    def load(data):
        return next((kind for kind in layers if kind != 'none' and data.get(LAYERS[kind])), 'none' if 'none' in layers else layers[0])

    def apply(data, value):
        for kind, key in LAYERS.items():
            if kind != value and kind in layers:
                for name in TLS_KEYS if kind == 'tls' else (key,):
                    data.pop(name, None)
        if value in ('shadow-tls', 'restls', 'jls', 'tlsmirror'):
            entry = dict(data.get(LAYERS[value]) or {})
            if value != 'tlsmirror':
                entry['enable'] = True
            if entry:
                data[LAYERS[value]] = entry
    return Field('_security', tr('加密方式'), 'select', default=layers[0], choices=[(kind, SECURITY_NAMES[kind]) for kind in layers], section=TLS,
                 load=load, apply=apply, help=tr('客户端要用同样的方式。TLS 需要证书; 其它几种借用别的网站, 不需要证书。'))


def tls_fields(declare, layers, plain=False):
    """加密和伪装; layers 只有 TLS 时不提供切换, plain 表示这时也可以没有证书"""
    choose = len(layers) > 1
    kind = lambda name: (lambda v: v.get('_security') == name) if choose else None
    fields = [security_field(layers)] if choose else []
    if 'tls' in layers:
        fields += declare("certificate:area private-key:area" if plain else "certificate:area* private-key:area*", TLS, visible=kind('tls'))
        fields += declare("client-auth-type=request|require-any|verify-if-given|require-and-verify client-auth-cert:area ech-key:area", TLS,
                          visible=kind('tls'), advanced=True)
    if 'reality' in layers:
        fields += declare("dest* private-key* short-id:list* server-names:list*", TLS, visible=kind('reality'), prefix='reality-config.')
        fields += declare("max-time-difference:int proxy:out " + " ".join(
            f"limit-fallback-{way}.{key}:int" for way in ('upload', 'download') for key in ('after-bytes', 'bytes-per-sec', 'burst-bytes-per-sec')),
            TLS, visible=kind('reality'), advanced=True, prefix='reality-config.')
    if 'shadow-tls' in layers:
        fields += declare("version=3|2|1* users:users(name,password) password handshake.dest*", TLS, visible=kind('shadow-tls'), prefix='shadow-tls.')
        fields += declare("handshake.proxy:out handshake-for-server-name:yaml strict-mode:bool wildcard-sni", TLS, visible=kind('shadow-tls'),
                          advanced=True, prefix='shadow-tls.')
        fields += declare("dest* password*", TLS, visible=kind('restls'), prefix='res-tls.')
        fields += declare("restls-script min-record-len:int rate-limit:num proxy:out", TLS, visible=kind('restls'), advanced=True, prefix='res-tls.')
        fields += declare("dest* users:users(username,password)*", TLS, visible=kind('jls'), prefix='jls-config.')
        fields += declare("sni alpn:list proxy:out rate-limit:num", TLS, visible=kind('jls'), advanced=True, prefix='jls-config.')
    if 'tlsmirror' in layers:
        fields += declare("primary-key* dest*", TLS, visible=kind('tlsmirror'), prefix='tlsmirror-config.')
        fields += declare("proxy:out explicit-nonce-ciphersuites:numbers defer-instance-derived-write-time.base-nanoseconds:int "
                          "defer-instance-derived-write-time.uniform-random-multiplier-nanoseconds:int transport-layer-padding.enabled:bool "
                          "connection-enrolment.primary-ingress-outbound connection-enrolment.primary-egress-outbound sequence-watermarking-enabled:bool",
                          TLS, visible=kind('tlsmirror'), advanced=True, prefix='tlsmirror-config.')
    return fields


XHTTP = (
    "no-sse-header:bool x-padding-bytes x-padding-obfs-mode:bool x-padding-key x-padding-header x-padding-placement=queryInHeader|cookie|header|query "
    f"x-padding-method=repeat-x|tokenish uplink-http-method=POST|PUT|PATCH|DELETE session-placement={PLACEMENTS} session-key "
    f"seq-placement={PLACEMENTS} seq-key uplink-data-placement=body|cookie|header uplink-data-key uplink-chunk-size:num sc-stream-up-server-secs "
    "sc-max-buffered-posts:num sc-max-each-post-bytes:num")


def transport_fields(declare, xhttp=False):
    fields = declare("ws-path grpc-service-name", TRANSPORT)
    if xhttp:
        fields += declare("path host mode=auto|stream-one|stream-up|packet-up", TRANSPORT, advanced=True, prefix='xhttp-config.')
        fields += declare(XHTTP, TRANSPORT, advanced=True, prefix='xhttp-config.')
    return fields


def mux_fields(declare):
    return declare("padding:bool brutal.enabled:bool brutal.up:num brutal.down:num", MUX, advanced=True, prefix='mux-option.')


ALL_LAYERS = ('tls', 'reality', 'shadow-tls', 'restls', 'jls')
PLAIN_LAYERS = ('none', 'tls', 'reality')
KCP = ("key crypt=aes|aes-128|aes-192|salsa20|blowfish|twofish|cast5|3des|tea|xtea|xor|sm4|none mode=fast|fast2|fast3|normal|manual conn:int "
       "autoexpire:int scavengettl:int mtu:int ratelimit:int sndwnd:int rcvwnd:int datashard:int parityshard:int dscp:int nocomp:bool acknodelay:bool "
       "nodelay:int interval:int resend:int nc:int sockbuf:int smuxver:int smuxbuf:int framesize:int streambuf:int keepalive:int")
TUN = ("device stack=system|gvisor|mixed|mips inet4-address:list inet6-address:list auto-route:bool auto-detect-interface:bool dns-hijack:list mtu:int")
TUN_MORE = (
    "dns-mode gso:bool gso-max-size:int iproute2-table-index:int iproute2-rule-index:int auto-redirect:bool auto-redirect-input-mark:int "
    "auto-redirect-output-mark:int auto-redirect-iproute2-fallback-rule-index:int loopback-address:list strict-route:bool route-address:list "
    "route-address-set:list route-exclude-address:list route-exclude-address-set:list include-interface:list exclude-interface:list include-uid:numbers "
    "include-uid-range:list exclude-uid:numbers exclude-uid-range:list exclude-src-port:numbers exclude-src-port-range:list exclude-dst-port:numbers "
    "exclude-dst-port-range:list include-mac-address:list exclude-mac-address:list endpoint-independent-nat:bool udp-timeout:int icmp-timeout:int "
    "disable-icmp-forwarding:bool congestion-controller=cubic|reno|bbr|bbr3")


def _insecure(declare):
    """没有加密也没有伪装时, mihomo 要求明确允许"""
    return declare("allow-insecure:bool", TLS, visible=lambda v: v.get('_security') == 'none')


def _specific(kind, declare):
    """每种类型自己的字段"""
    login = "users:users(username,password)"
    on = lambda name, key='enable': lambda v: bool(v.get(f"{name}__{key}"))
    if kind in ('mixed', 'socks', 'http'):
        return declare(login, USERS) + (declare("udp:on", BASIC) if kind != 'http' else []) + tls_fields(declare, PLAIN_LAYERS)
    if kind == 'tproxy':
        return declare("udp:on", BASIC)
    if kind == 'tunnel':
        return _networks(BASIC) + declare("target*", BASIC)
    if kind == 'tun':
        return declare(TUN, BASIC, scope='tun') + declare(TUN_MORE, MORE, advanced=True, scope='tun')
    if kind == 'hysteria2-realm':
        return (declare("token* max-realms:int max-realms-per-ip:int", BASIC) + tls_fields(declare, ('tls',), plain=True)
                + declare("alpn:list trusted-proxy-header realm-name-pattern", MORE, advanced=True))
    if kind == 'shadowsocks':
        return (declare(f"cipher={CIPHERS}* password udp:on", BASIC) + declare("users:secrets", USERS)
                + tls_fields(declare, ('none', 'shadow-tls', 'restls', 'jls'))
                + declare("simple-obfs.enable:bool", TRANSPORT, advanced=True) + declare("simple-obfs.mode=http|tls*", TRANSPORT, visible=on('simple-obfs'), advanced=True)
                + declare("kcp-tun.enable:bool", TRANSPORT, advanced=True) + declare(KCP, TRANSPORT, visible=on('kcp-tun'), advanced=True, prefix='kcp-tun.') + mux_fields(declare))
    if kind == 'snell':
        return (declare("psk* version=4|5|6 udp:on", BASIC) + declare("mode=default|unshaped|unsafe-raw", BASIC, visible=lambda v: v.get('version') == 6)
                + tls_fields(declare, ('none', 'shadow-tls', 'restls', 'jls'))
                + declare("obfs-opts.mode=http|tls", TRANSPORT) + declare("obfs-opts.host*", TRANSPORT, visible=on('obfs-opts', 'mode')))
    if kind == 'vmess':
        return (declare("users:users(username,uuid)*", USERS) + transport_fields(declare)
                + tls_fields(declare, ('none', *ALL_LAYERS, 'tlsmirror'))
                + declare("mkcp-config.enable:bool", TRANSPORT, advanced=True)
                + declare(MKCP, TRANSPORT, advanced=True, visible=lambda v: bool(v.get('mkcp-config__enable')), prefix='mkcp-config.')
                + declare("mekya-config.enable:bool", TRANSPORT, advanced=True)
                + declare("url h2-pool-size:int max-write-delay:int max-request-size:int polling-interval-initial:int max-write-size:int "
                          "max-write-duration-ms:int max-simultaneous-write-connection:int packet-writing-buffer:int " + " ".join(
                              f"kcp.{item}" for item in MKCP.split()), TRANSPORT, advanced=True, visible=lambda v: bool(v.get('mekya-config__enable')),
                          prefix='mekya-config.')
                + mux_fields(declare))
    if kind == 'vless':
        return (declare("users:users(username,uuid)*", USERS) + declare("decryption", TLS) + transport_fields(declare, xhttp=True)
                + tls_fields(declare, ('none', *ALL_LAYERS)) + _insecure(declare) + mux_fields(declare))
    if kind == 'trojan':
        return (declare(f"{login}*", USERS) + transport_fields(declare) + tls_fields(declare, ('none', *ALL_LAYERS))
                + _insecure(declare) + declare("ss-option.enabled:bool", MORE, advanced=True)
                + declare("ss-option.method=aes-128-gcm|aes-256-gcm|chacha20-ietf-poly1305 ss-option.password*", MORE, visible=on('ss-option', 'enabled'), advanced=True)
                + mux_fields(declare))
    if kind == 'anytls':
        return (declare("users:secrets*", USERS) + tls_fields(declare, ('none', 'tls', 'shadow-tls', 'restls', 'jls'))
                + _insecure(declare) + declare("padding-scheme:area", MORE))
    if kind == 'mieru':
        return (declare("transport=TCP|UDP*", BASIC) + declare("users:secrets*", USERS)
                + declare("traffic-pattern user-hint-is-mandatory:bool tcp-idle-timeout:int", MORE, advanced=True))
    if kind == 'sudoku':
        return (declare("key* aead-method=chacha20-poly1305|aes-128-gcm|none "
                        "table-type=prefer_ascii|prefer_entropy|up_ascii_down_entropy|up_entropy_down_ascii padding-min:int padding-max:int", BASIC)
                + declare("httpmask.disable:bool httpmask.mode=legacy|stream|poll|auto|ws httpmask.path-root fallback", TRANSPORT)
                + declare("handshake-timeout:int enable-pure-downlink:bool custom-table custom-tables:list", MORE, advanced=True) + mux_fields(declare))
    if kind == 'hysteria2':
        return (declare("up:num down:num ignore-client-bandwidth:bool", BASIC) + declare("users:secrets*", USERS)
                + declare("obfs=salamander|gecko", TRANSPORT)
                + declare("obfs-password*", TRANSPORT, visible=lambda v: bool(v.get('obfs'))) + declare("masquerade", TRANSPORT) + tls_fields(declare, ('tls',))
                + declare("obfs-min-packet-size:int obfs-max-packet-size:int", TRANSPORT, visible=lambda v: v.get('obfs') == 'gecko')
                + declare(f"alpn:list bbr-profile={BBR} cwnd:int udp-mtu:int max-idle-time:int {QUIC_WINDOWS}", MORE, advanced=True)
                + declare("realm-opts.enable:bool", tr('Realm 打洞'), advanced=True)
                + declare(REALM.partition(' ')[2] + " proxy:out", tr('Realm 打洞'), visible=on('realm-opts'), advanced=True, prefix='realm-opts.') + mux_fields(declare))
    if kind == 'tuic':
        return (declare("users:secrets token:lines", USERS) + tls_fields(declare, ('tls',))
                + declare(f"congestion-controller={CONGESTION} alpn:list", MORE)
                + declare(f"bbr-profile={BBR} cwnd:int max-idle-time:int authentication-timeout:int max-udp-relay-packet-size:int", MORE, advanced=True)
                + mux_fields(declare))
    if kind == 'shadowquic':
        return (declare(f"{login}*", USERS) + declare("jls-upstream.addr*", TLS) + declare("jls-upstream.sni jls-upstream.proxy:out jls-upstream.rate-limit:num",
                                                                                      TLS, advanced=True)
                + declare(f"congestion-controller={CONGESTION} zero-rtt:bool", MORE)
                + declare(f"alpn:list quic-versions:list bbr-profile={BBR} cwnd:int up:num down:num ignore-client-bandwidth:bool max-idle-time:int "
                          "max-datagram-frame-size:int recv-window-conn:int recv-window:int disable-mtu-discovery:bool", MORE, advanced=True)
                + mux_fields(declare))
    if kind == 'trusttunnel':
        return (_networks(BASIC) + declare(f"{login}*", USERS) + tls_fields(declare, ('tls',))
                + declare(f"congestion-controller={CONGESTION} bbr-profile={BBR} cwnd:int", MORE, advanced=True))
    return []


def _networks(section):
    return [Field('network', tr('协议'), 'multi', default=['tcp', 'udp'], choices=[('tcp', "TCP"), ('udp', "UDP")], required=True, section=section,
                  path=('network',))]


KINDS = ('mixed', 'socks', 'http', 'redir', 'tproxy', 'tunnel', 'tun', 'hysteria2-realm', 'shadowsocks', 'snell', 'vmess', 'vless', 'trojan', 'anytls',
         'mieru', 'sudoku', 'hysteria2', 'tuic', 'shadowquic', 'trusttunnel')


def _declare(choices):
    choices = choices or options.Choices()
    return lambda spec, section, **kwargs: options.declare(spec, section, choices, **kwargs)


def form_fields(kind, choices=None, data=None, taken=(), current=None):
    """一个入站的全部字段

    Args:
        choices: options.Choices, 可以选的出站和子规则
        data: 正在编辑的内容
        taken: 已使用的名称; current 是编辑时的原名称
    """
    declare = _declare(choices)

    def name_check(value, values, ctx):
        return tr('名称 {name} 已存在').format(name=value) if value != current and value in taken else None
    fields = [Field('name', tr('名称'), required=True, section=BASIC, path=('name',), check=name_check,
                    help=tr('规则里可以用 IN-NAME 按这个名称判断流量从哪里进来。'))]
    if kind != 'tun':
        fields += [Field('port', tr('端口'), required=True, section=BASIC, path=('port',), codec='number', check=lambda value, v, ctx: port_error(value),
                         help=tr('一个端口, 或 443,8443-8450 这样的几段; 每个端口都会单独监听, 不要写太多。')),
                   Field('listen', tr('监听地址'), section=BASIC, path=('listen',), placeholder="0.0.0.0", check=lambda value, v, ctx: listen_error(value),
                         help=options.HELP['listen'])]
    fields += _specific(kind, declare) + declare("proxy:out rule:sub", WHERE) + declare("routing-mark:int", MORE, advanced=True)
    return options.finish(limits.apply(kind, fields, inbound=True), data)


def new_inbound(kind, name):
    """新入站的初始内容"""
    return {'name': name, 'type': kind, **{key: list(value) if isinstance(value, list) else value for key, value in TYPES_BY_KEY[kind].preset.items()}}


def errors(listener, listeners=(), current=None):
    """检查一个入站, 返回错误说明列表

    Args:
        listeners: 其它入站, 检查端口冲突; current 是编辑时的原名称
    """
    from .ports import find_port_conflict, listener_transports
    if not isinstance(listener, dict):
        return [tr('入站需要是一个映射(键: 值)')]
    found = []
    if not listener.get('name'):
        found.append(tr('缺少名称(name)'))
    if listener.get('type') not in KINDS:
        found.append(tr('不支持的类型 {proxy_type}(可用: {v0})').format(proxy_type=listener.get('type'), v0=', '.join(KINDS)))
    elif listener.get('type') != 'tun':
        error = port_error(listener.get('port'))
        conflict = None if error else find_port_conflict(listener['port'], listener_transports(listener), listeners, exclude_name=current)
        if error:
            found.append(error)
        elif conflict:
            found.append(tr('端口 {port} 已被 {name} 使用').format(port=listener['port'], name=conflict.get('name')))
    return found + crash_errors(listener)


def crash_errors(listener):
    """mihomo -t 检查不出来、但会让 mihomo 在启动时崩溃的内容"""
    path = listener.get('ws-path') if isinstance(listener, dict) else None
    error = validators.web_path_error(path, rooted=True) if path else None
    return [f"ws-path {path}: {error}"] if error else []


# ============================= 已部署节点的其它设置 =============================

# 由部署表单决定的配置项, 不在「其它设置」中重复出现
_FORM = {'name', 'port', 'users', 'certificate', 'private-key', 'ech-key', 'ws-path', 'grpc-service-name', 'xhttp-config.path', 'mux-option.padding',
         'mux-option.brutal.enabled', 'mux-option.brutal.up', 'mux-option.brutal.down', 'reality-config.dest', 'reality-config.private-key',
         'reality-config.short-id', 'reality-config.server-names', 'shadow-tls.version', 'shadow-tls.users', 'shadow-tls.password',
         'shadow-tls.handshake.dest', 'res-tls.dest', 'res-tls.password', 'jls-config.dest', 'jls-config.users', 'decryption', 'padding-scheme',
         'up', 'down', 'ignore-client-bandwidth', 'masquerade', 'bbr-profile', 'obfs', 'obfs-password', 'transport', 'traffic-pattern',
         'user-hint-is-mandatory', 'jls-upstream.addr', 'cipher', 'password', 'simple-obfs.enable', 'simple-obfs.mode', 'kcp-tun.enable', 'kcp-tun.key',
         'kcp-tun.crypt', 'kcp-tun.mode', 'psk', 'version', 'mode', 'obfs-opts.mode', 'obfs-opts.host', 'key', 'aead-method', 'padding-min', 'padding-max',
         'table-type', 'httpmask.disable', 'httpmask.mode', 'httpmask.path-root', 'network', 'token', 'allow-insecure'}
_CONGESTION = ('tuic', 'shadowquic')        # 部署表单里可以选拥塞控制的协议
# 需要同时改动客户端很多地方的设置, 只在手写的入站中提供
_HAND_ONLY = ('mkcp-config', 'mekya-config', 'tlsmirror-config')
# 只有使用了某种传输层或伪装时才有意义的设置: 所在的键 → 判断条件(部署表单的取值)
_PARENTS = {
    'reality-config': lambda v: v.get('security_mode') == 'reality',
    'shadow-tls': lambda v: 'shadow-tls' in _camouflage(v), 'res-tls': lambda v: 'restls' in _camouflage(v), 'jls-config': lambda v: 'jls' in _camouflage(v),
    'xhttp-config': lambda v: v.get('transport') == 'xhttp', 'kcp-tun': lambda v: v.get('plugin') == 'kcp',
    'client-auth-type': lambda v: v.get('security_mode', 'tls') == 'tls', 'client-auth-cert': lambda v: v.get('security_mode', 'tls') == 'tls',
}


def _camouflage(values):
    return (values.get('camouflage_kind') if values.get('security_mode') == 'camouflage' else None, values.get('plugin'), values.get('obfs'))


def extra_fields(kind, choices=None):
    """部署表单以外的设置, 显示条件按部署表单的取值判断"""
    declare = _declare(choices)
    fields = [Field('listen', tr('监听地址'), section=MORE, path=('listen',), check=lambda value, v, ctx: listen_error(value), help=options.HELP['listen'])]
    fields += declare("proxy:out rule:sub", WHERE)
    for f in _specific(kind, declare):
        if f.path is None:
            continue
        place = ".".join(f.path)
        if place in _FORM or f.path[0] in _HAND_ONLY or place == 'congestion-controller' and kind in _CONGESTION:
            continue
        # 这里的字段都收在「其它设置」里, 显示条件换成部署表单的取值
        fields.append(replace(f, visible=_PARENTS.get(f.path[0]), advanced=True, required=False))
    return limits.apply(kind, fields + declare("routing-mark:int", MORE, advanced=True), inbound=True)


def needs_parent(path):
    """这一项写在某种伪装或传输层的设置里面, 不能单独存在"""
    return path[0] in _PARENTS and len(path) > 1
