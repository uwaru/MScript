"""线路(proxies 中的出站代理): 每种类型的表单字段

form_fields(类型) 覆盖 mihomo 支持的全部选项; 少用的选项收在「显示全部设置」里。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass

from . import limits, options
from .forms import Field

BASIC, LOGIN, TRANSPORT, TLS, MUX, DIAL, MORE = (
    tr('基本'), tr('登录'), tr('传输层'), tr('加密和伪装'), tr('多路复用'), tr('怎么连出去'), tr('其它参数'))

CIPHERS = ('2022-blake3-aes-128-gcm|2022-blake3-aes-256-gcm|2022-blake3-chacha20-poly1305|aes-128-gcm|aes-192-gcm|aes-256-gcm|'
           'chacha20-ietf-poly1305|xchacha20-ietf-poly1305|aes-128-ccm|aes-192-ccm|aes-256-ccm|aes-128-gcm-siv|aes-256-gcm-siv|'
           'chacha8-ietf-poly1305|xchacha8-ietf-poly1305|aes-128-ctr|aes-192-ctr|aes-256-ctr|aes-128-cfb|aes-192-cfb|aes-256-cfb|'
           'rc4-md5|chacha20-ietf|chacha20|xchacha20|none')
FINGERPRINTS = 'chrome|firefox|safari|ios|android|edge|360|qq|random|randomized'
OPENVPN_CIPHERS = 'AES-128-GCM|AES-192-GCM|AES-256-GCM|AES-128-CBC|AES-192-CBC|AES-256-CBC|CHACHA20-POLY1305'
SSR_CIPHERS = 'aes-256-cfb|aes-128-cfb|aes-192-cfb|aes-128-ctr|aes-192-ctr|aes-256-ctr|chacha20-ietf|xchacha20|rc4-md5|none'
SSR_OBFS = 'plain|http_simple|http_post|random_head|tls1.2_ticket_auth|tls1.2_ticket_fastauth'
SSR_PROTOCOLS = 'origin|auth_sha1_v4|auth_aes128_md5|auth_aes128_sha1|auth_chain_a|auth_chain_b'
BBR = 'standard|conservative|aggressive'
CONGESTION = 'bbr|cubic|new_reno'
PLACEMENTS = 'path|query|cookie|header'


@dataclass(frozen=True)
class LineType:
    """一种线路: 类型、名称和一句话说明"""
    key: str
    name: str
    note: str


TYPES = (
    LineType('wireguard', "WireGuard / WARP", tr('Cloudflare WARP 或自己的 WireGuard 服务器')),
    LineType('vless', "VLESS", tr('可以用 TLS、Reality 和各种传输层')),
    LineType('hysteria2', "Hysteria2", tr('走 UDP, 适合丢包的线路')),
    LineType('ss', "Shadowsocks", tr('简单通用')),
    LineType('trojan', "Trojan", tr('看起来像普通的 HTTPS')),
    LineType('anytls', "AnyTLS", tr('TLS, 减少握手特征')),
    LineType('tuic', "TUIC", tr('走 QUIC, 延迟低')),
    LineType('vmess', "VMess", tr('老牌协议, 传输层最多')),
    LineType('socks5', "SOCKS5", tr('普通的 SOCKS5 代理')),
    LineType('http', "HTTP / HTTPS", tr('普通的 HTTP 代理')),
    LineType('direct', tr('直连'), tr('不经过代理, 可以指定网卡或 IP 版本')),
    LineType('snell', "Snell", tr('Surge 使用的协议')),
    LineType('mieru', "Mieru", tr('简单轻量, 不需要域名')),
    LineType('sudoku', "Sudoku", tr('把数据伪装成数独或可读文字')),
    LineType('shadowquic', "ShadowQUIC", tr('QUIC + JLS 伪装')),
    LineType('trusttunnel', "TrustTunnel", tr('看起来像普通的 HTTP/2 或 HTTP/3')),
    LineType('masque', "MASQUE", tr('HTTP/3 上的 VPN, WARP 也支持')),
    LineType('openvpn', "OpenVPN", tr('连接 OpenVPN 服务器')),
    LineType('tailscale', "Tailscale", tr('加入 Tailscale 网络')),
    LineType('zerotier', "ZeroTier", tr('加入 ZeroTier 网络')),
    LineType('easytier', "EasyTier", tr('加入 EasyTier 网络')),
    LineType('ssh', "SSH", tr('通过 SSH 服务器转发')),
    LineType('hysteria', "Hysteria", tr('Hysteria 第一版')),
    LineType('ssr', "ShadowsocksR", tr('旧协议, 只为兼容')),
    LineType('gost-relay', "GOST relay", tr('连接 GOST 的 relay 服务')),
    LineType('rematch', tr('重新匹配'), tr('打上标记或换一组规则, 再判断一次')),
    LineType('dns', "DNS", tr('把流量当作 DNS 查询处理')),
    LineType('reject', tr('拦截'), tr('自定义名称的拦截')),
)
TYPES_BY_KEY = {item.key: item for item in TYPES}

CAMOUFLAGE = {'reality': 'reality-opts', 'shadow-tls': 'shadow-tls-opts', 'restls': 'restls-opts', 'jls': 'jls-opts', 'tlsmirror': 'tlsmirror-opts'}
SECURITY_NAMES = {'none': tr('不加密'), 'tls': "TLS", 'reality': "Reality", 'shadow-tls': "ShadowTLS", 'restls': "Restls", 'jls': "JLS",
                  'tlsmirror': "TLSMirror"}


def security_field(modes, implied=False):
    """加密方式: 由 tls 和各种 *-opts 决定, 切换时删除另一种方式的设置"""
    def load(data):
        found = next((kind for kind, key in CAMOUFLAGE.items() if kind in modes and data.get(key)), None)
        return found or ('tls' if implied or data.get('tls') else 'none')

    def apply(data, value):
        for kind, key in CAMOUFLAGE.items():
            if kind != value:
                data.pop(key, None)
        if implied:
            return
        if value == 'none':
            data.pop('tls', None)
        else:
            data['tls'] = True
    return Field('_security', tr('加密方式'), 'select', default=modes[0], choices=[(mode, SECURITY_NAMES[mode]) for mode in modes], section=TLS,
                 load=load, apply=apply, help=tr('要和服务器一致。TLS 需要服务器有证书; Reality 和其它几种借用别的网站, 不需要证书。'))


def tls_fields(declare, sni='sni', security=(), fingerprint=True, alpn=True, ech=True, when=None):
    """TLS 相关的字段

    Args:
        sni: 域名所在的键, sni 或 servername
        security: 可选的加密方式; 为空时不提供切换, 用 when 决定是否显示
    """
    fields = [security_field(security, security[0] != 'none')] if security else []
    on = (lambda v: v.get('_security') != 'none') if security else when
    kind = lambda *names: lambda v: v.get('_security') in names
    fields += declare(f"{sni} skip-cert-verify:bool", TLS, visible=on)
    if fingerprint:
        fields += declare(f"client-fingerprint={FINGERPRINTS}", TLS, visible=on)
    if 'reality' in security:
        fields += declare("reality-opts.public-key* reality-opts.short-id reality-opts.support-x25519mlkem768:bool", TLS, visible=kind('reality'))
    if 'shadow-tls' in security:
        fields += declare("shadow-tls-opts.password* shadow-tls-opts.version=1|2|3", TLS, visible=kind('shadow-tls'))
        fields += declare("restls-opts.password* restls-opts.version-hint=tls13|tls12* restls-opts.restls-script", TLS, visible=kind('restls'))
        fields += declare("jls-opts.username* jls-opts.password*", TLS, visible=kind('jls'))
    if 'tlsmirror' in security:
        fields += declare("primary-key* explicit-nonce-ciphersuites:numbers defer-instance-derived-write-time.base-nanoseconds:int "
                          "defer-instance-derived-write-time.uniform-random-multiplier-nanoseconds:int transport-layer-padding.enabled:bool "
                          "connection-enrolment.primary-ingress-outbound connection-enrolment.primary-egress-outbound "
                          "sequence-watermarking-enabled:bool embedded-traffic-generator.steps:yaml", TLS, visible=kind('tlsmirror'), prefix='tlsmirror-opts.')
    if alpn:
        fields += declare("alpn:list", TLS, visible=on)
    if ech:
        fields += declare("ech-opts.enable:bool ech-opts.config ech-opts.query-server-name", TLS, visible=on, advanced=True)
    return fields + declare("name-cert-verify fingerprint certificate:area private-key:area", TLS, visible=on, advanced=True)


XHTTP = "path host mode=auto|stream-one|stream-up|packet-up headers:map"
XHTTP_MORE = (
    "no-grpc-header:bool x-padding-bytes x-padding-obfs-mode:bool x-padding-key x-padding-header x-padding-placement=queryInHeader|cookie|header|query "
    f"x-padding-method=repeat-x|tokenish uplink-http-method=POST|PUT|PATCH|DELETE session-placement={PLACEMENTS} session-key "
    "session-table=uuid|ALPHABET|Alphabet|BASE36|Base62|HEX|alphabet|base36|hex|number session-length "
    f"seq-placement={PLACEMENTS} seq-key uplink-data-placement=body|cookie|header uplink-data-key uplink-chunk-size:num "
    "sc-max-each-post-bytes:num sc-min-posts-interval-ms:num max-receive-buffer-per-stream:int "
    "reuse-settings.max-concurrency reuse-settings.max-connections reuse-settings.c-max-reuse-times reuse-settings.h-max-request-times "
    "reuse-settings.h-max-reusable-secs reuse-settings.h-keep-alive-period:int download-settings:yaml")
MKCP_HEADERS = 'none|srtp|utp|wechat-video|dtls|wireguard'
MKCP = f"mtu:int tti:int uplink-capacity:int downlink-capacity:int congestion:bool write-buffer:int read-buffer:int seed header={MKCP_HEADERS}"


def transport_fields(declare, networks):
    """传输方式和每种方式的设置"""
    on = lambda name: lambda v: v.get('network') == name
    fields = declare("network=" + "|".join(networks), TRANSPORT)
    if 'ws' in networks:
        fields += declare("ws-opts.path ws-opts.headers:map", TRANSPORT, visible=on('ws'))
        fields += declare("ws-opts.max-early-data:int ws-opts.early-data-header-name ws-opts.v2ray-http-upgrade:bool "
                          "ws-opts.v2ray-http-upgrade-fast-open:bool", TRANSPORT, visible=on('ws'), advanced=True)
    if 'grpc' in networks:
        fields += declare("grpc-opts.grpc-service-name", TRANSPORT, visible=on('grpc'))
        fields += declare("grpc-opts.grpc-user-agent grpc-opts.ping-interval:int grpc-opts.max-connections:int grpc-opts.min-streams:int "
                          "grpc-opts.max-streams:int", TRANSPORT, visible=on('grpc'), advanced=True)
    if 'http' in networks:
        fields += declare("http-opts.method http-opts.path:list http-opts.headers:bars", TRANSPORT, visible=on('http'))
        fields += declare("h2-opts.host:list h2-opts.path", TRANSPORT, visible=on('h2'))
    if 'xhttp' in networks:
        fields += declare(XHTTP, TRANSPORT, visible=on('xhttp'), prefix='xhttp-opts.')
        fields += declare(XHTTP_MORE, TRANSPORT, visible=on('xhttp'), advanced=True, prefix='xhttp-opts.')
    if 'mkcp' in networks:
        fields += declare(MKCP, TRANSPORT, visible=on('mkcp'), prefix='mkcp-opts.')
        fields += declare("url* h2-pool-size:int max-write-delay:int max-request-size:int polling-interval-initial:int max-write-size:int "
                          "max-write-duration-ms:int max-simultaneous-write-connection:int packet-writing-buffer:int", TRANSPORT,
                          visible=on('mekya'), prefix='mekya-opts.')
        fields += declare(MKCP, TRANSPORT, visible=on('mekya'), advanced=True, prefix='mekya-opts.kcp.')
    return fields


def mux_fields(declare):
    """sing-mux, 只用于走 TCP 的协议"""
    on = lambda v: bool(v.get('smux__enabled'))
    brutal = lambda v: on(v) and bool(v.get('smux__brutal-opts__enabled'))
    return (declare("smux.enabled:bool", MUX) + declare("smux.protocol=smux|yamux|h2mux smux.padding:bool", MUX, visible=on)
            + declare("smux.brutal-opts.enabled:bool", MUX, visible=on) + declare("smux.brutal-opts.up:num smux.brutal-opts.down:num", MUX, visible=brutal)
            + declare("smux.max-connections:int smux.min-streams:int smux.max-streams:int smux.statistic:bool smux.only-tcp:bool", MUX,
                      visible=on, advanced=True))


def dial_fields(declare):
    """所有线路都有的拨号设置"""
    return (declare("dialer-proxy:out", DIAL)
            + declare("ip-version=dual|ipv4|ipv6|ipv4-prefer|ipv6-prefer interface-name routing-mark:int tfo:bool mptcp:bool", DIAL, advanced=True))


def plugin_fields(declare):
    """Shadowsocks 的插件"""
    on = lambda *names: lambda v: v.get('plugin') in names
    web, hidden = on('v2ray-plugin', 'gost-plugin'), on('shadow-tls', 'restls', 'jls')
    obfs = Field('plugin-opts__mode', tr('混淆模式'), 'select', section=TRANSPORT, path=('plugin-opts', 'mode'), choices=lambda v: [
        (mode, mode) for mode in {'obfs': ('http', 'tls'), 'v2ray-plugin': ('websocket',), 'gost-plugin': ('websocket',),
                                  'kcptun': ('', 'fast', 'fast2', 'fast3', 'normal', 'manual')}.get(v.get('plugin'), ('',))],
        visible=on('obfs', 'v2ray-plugin', 'gost-plugin', 'kcptun'))
    kcp = ("conn:int autoexpire:int scavengettl:int mtu:int ratelimit:int sndwnd:int rcvwnd:int datashard:int parityshard:int dscp:int nocomp:bool "
           "acknodelay:bool nodelay:int interval:int resend:int nc:int sockbuf:int smuxver:int smuxbuf:int framesize:int streambuf:int keepalive:int")
    return (declare("plugin=obfs|v2ray-plugin|gost-plugin|shadow-tls|restls|jls|kcptun", TRANSPORT) + [obfs]
            + declare("host", TRANSPORT, visible=on('obfs', 'v2ray-plugin', 'gost-plugin', 'shadow-tls', 'restls', 'jls'), prefix='plugin-opts.')
            + declare("path tls:bool headers:map", TRANSPORT, visible=web, prefix='plugin-opts.')
            + declare("mux:on v2ray-http-upgrade:bool v2ray-http-upgrade-fast-open:bool ech-opts.enable:bool ech-opts.config ech-opts.query-server-name",
                      TRANSPORT, visible=web, advanced=True, prefix='plugin-opts.')
            + declare("username*", TRANSPORT, visible=on('jls'), prefix='plugin-opts.') + declare("password", TRANSPORT, visible=hidden, prefix='plugin-opts.')
            + declare("version=1|2|3", TRANSPORT, visible=on('shadow-tls'), prefix='plugin-opts.')
            + declare("alpn:list", TRANSPORT, visible=on('shadow-tls', 'jls'), advanced=True, prefix='plugin-opts.')
            + declare("version-hint=tls13|tls12*", TRANSPORT, visible=on('restls'), prefix='plugin-opts.')
            + declare("restls-script force-tls12:bool", TRANSPORT, visible=on('restls'), advanced=True, prefix='plugin-opts.')
            + declare("key crypt=aes|aes-128|aes-192|salsa20|blowfish|twofish|cast5|3des|tea|xtea|xor|sm4|none", TRANSPORT, visible=on('kcptun'),
                      prefix='plugin-opts.')
            + declare(kcp, TRANSPORT, visible=on('kcptun'), advanced=True, prefix='plugin-opts.')
            + declare("skip-cert-verify:bool name-cert-verify fingerprint certificate:area private-key:area", TRANSPORT,
                      visible=on('v2ray-plugin', 'gost-plugin', 'shadow-tls', 'restls'), advanced=True, prefix='plugin-opts.'))


QUIC_WINDOWS = ("initial-stream-receive-window:int max-stream-receive-window:int initial-connection-receive-window:int max-connection-receive-window:int")
REALM = ("enable:bool server-url* token realm-id* stun-servers:lines sni skip-cert-verify:bool name-cert-verify fingerprint certificate:area private-key:area alpn:list")
STACK = "ip-stack.mode=auto|gvisor|mips ip-stack.congestion-controller=cubic|reno|bbr|bbr3"
AMNEZIA = "amnezia-wg-option:yaml"
SERVER = "server* port:int*"


def _specific(kind, declare):
    """每种类型自己的字段"""
    if kind == 'ss':
        return (declare(f"{SERVER} cipher={CIPHERS}* password* udp:bool", BASIC) + plugin_fields(declare)
                + declare("udp-over-tcp:bool udp-over-tcp-version=1|2", MORE, advanced=True)
                + declare(f"client-fingerprint={FINGERPRINTS}", MORE, advanced=True) + mux_fields(declare))
    if kind == 'ssr':
        return (declare(f"{SERVER} cipher={SSR_CIPHERS}* password* obfs={SSR_OBFS}* protocol={SSR_PROTOCOLS}* obfs-param protocol-param udp:bool", BASIC))
    if kind in ('socks5', 'http'):
        extra = declare("udp:bool", BASIC) if kind == 'socks5' else declare("headers:map", MORE, advanced=True)
        on = lambda v: bool(v.get('tls'))
        # socks5 没有 sni 选项
        tls = declare("sni", TLS, visible=on) if kind == 'http' else []
        return (declare(SERVER, BASIC) + declare("username password", LOGIN) + extra + declare("tls:bool", TLS) + tls
                + declare("skip-cert-verify:bool", TLS, visible=on)
                + declare("name-cert-verify fingerprint certificate:area private-key:area", TLS, visible=on, advanced=True) + mux_fields(declare))
    if kind == 'gost-relay':
        on = lambda v: bool(v.get('tls'))
        return (declare(f"{SERVER} username password udp:bool forward:bool mux:bool", BASIC)
                + declare("ws:bool", TRANSPORT) + declare("ws-opts.path ws-opts.headers:map", TRANSPORT, visible=lambda v: bool(v.get('ws')))
                + declare("tls:bool", TLS) + tls_fields(declare, alpn=False, ech=False, when=on))
    if kind == 'vmess':
        return (declare(f"{SERVER} uuid* alterId:int cipher=auto|aes-128-gcm|chacha20-poly1305|none|zero* udp:bool", BASIC)
                + transport_fields(declare, ('tcp', 'ws', 'grpc', 'http', 'h2', 'mkcp', 'mekya'))
                + tls_fields(declare, 'servername', ('none', 'tls', 'reality', 'shadow-tls', 'restls', 'jls', 'tlsmirror'))
                + declare("packet-encoding=xudp|packetaddr packet-addr:bool xudp:bool global-padding:bool authenticated-length:bool", MORE, advanced=True)
                + mux_fields(declare))
    if kind == 'vless':
        return (declare(f"{SERVER} uuid* flow=xtls-rprx-vision udp:bool", BASIC)
                + transport_fields(declare, ('tcp', 'ws', 'grpc', 'http', 'h2', 'xhttp'))
                + tls_fields(declare, 'servername', ('none', 'tls', 'reality', 'shadow-tls', 'restls', 'jls'))
                + declare("encryption", TLS) + declare("packet-encoding=xudp|packetaddr packet-addr:bool xudp:bool ws-headers:map", MORE, advanced=True)
                + mux_fields(declare))
    if kind == 'trojan':
        return (declare(f"{SERVER} password* udp:bool", BASIC) + transport_fields(declare, ('tcp', 'ws', 'grpc'))
                + tls_fields(declare, 'sni', ('tls', 'reality', 'shadow-tls', 'restls', 'jls'))
                + declare("ss-opts.enabled:bool", MORE, advanced=True)
                + declare("ss-opts.method=aes-128-gcm|aes-256-gcm|chacha20-ietf-poly1305 ss-opts.password*", MORE,
                          visible=lambda v: bool(v.get('ss-opts__enabled')), advanced=True) + mux_fields(declare))
    if kind == 'anytls':
        return (declare(f"{SERVER} password* udp:bool", BASIC) + tls_fields(declare, 'sni', ('tls', 'shadow-tls', 'restls', 'jls'))
                + declare("idle-session-check-interval:int idle-session-timeout:int min-idle-session:int disable-reuse:bool client-metadata", MORE,
                          advanced=True))
    if kind == 'snell':
        on = lambda *names: lambda v: v.get('obfs-opts__mode') in names
        hidden = on('shadow-tls', 'restls', 'jls')
        more = lambda spec, when, advanced=False: declare(spec, TRANSPORT, visible=when, advanced=advanced, prefix='obfs-opts.')
        return (declare(f"{SERVER} psk* version=1|2|3|4|5|6 udp:bool", BASIC)
                + declare("userkey mode=default|unshaped|unsafe-raw", BASIC, visible=lambda v: v.get('version') == 6)
                + declare("obfs-opts.mode=http|tls|shadow-tls|restls|jls", TRANSPORT)
                + more("host", on('http', 'tls', 'shadow-tls', 'restls', 'jls')) + more("username*", on('jls')) + more("password", hidden)
                + more("version=1|2|3", on('shadow-tls')) + more("alpn:list", on('shadow-tls', 'jls'), True)
                + more("version-hint=tls13|tls12*", on('restls')) + more("restls-script force-tls12:bool", on('restls'), True)
                + more("skip-cert-verify:bool name-cert-verify fingerprint", on('shadow-tls', 'restls'), True)
                + more("certificate:area private-key:area", on('shadow-tls'), True)
                + declare(f"reuse:bool client-fingerprint={FINGERPRINTS}", MORE, advanced=True))
    if kind == 'mieru':
        return (declare("server* port:int port-range transport=TCP|UDP* username* password* udp:bool", BASIC)
                + declare("multiplexing=MULTIPLEXING_OFF|MULTIPLEXING_LOW|MULTIPLEXING_MIDDLE|MULTIPLEXING_HIGH "
                          "handshake-mode=HANDSHAKE_STANDARD|HANDSHAKE_NO_WAIT traffic-pattern", MORE))
    if kind == 'sudoku':
        return (declare(f"{SERVER} key* aead-method=chacha20-poly1305|aes-128-gcm|none "
                        "table-type=prefer_ascii|prefer_entropy|up_ascii_down_entropy|up_entropy_down_ascii padding-min:int padding-max:int", BASIC)
                + declare("httpmask.disable:bool httpmask.mode=legacy|stream|poll|auto|ws httpmask.tls:bool httpmask.host httpmask.path-root "
                          "httpmask.multiplex=off|auto|on", TRANSPORT)
                + declare("enable-pure-downlink:bool custom-table custom-tables:list", MORE, advanced=True))
    if kind == 'hysteria2':
        realm = lambda v: bool(v.get('realm-opts__enable'))
        return (declare("server* port:int ports password* up:num down:num", BASIC)
                + declare("obfs=salamander|gecko", TRANSPORT) + declare("obfs-password*", TRANSPORT, visible=lambda v: bool(v.get('obfs')))
                + declare("obfs-min-packet-size:int obfs-max-packet-size:int", TRANSPORT, visible=lambda v: v.get('obfs') == 'gecko')
                + tls_fields(declare, fingerprint=False)
                + declare(f"hop-interval bbr-profile={BBR} cwnd:int udp-mtu:int handshake-timeout:int {QUIC_WINDOWS}", MORE, advanced=True)
                + declare("realm-opts.enable:bool", tr('Realm 打洞'), advanced=True)
                + declare(REALM.partition(' ')[2], tr('Realm 打洞'), visible=realm, prefix='realm-opts.'))
    if kind == 'hysteria':
        return (declare("server* port:int* ports auth-str auth up:num* down:num* protocol=udp|wechat-video|faketcp obfs", BASIC)
                + tls_fields(declare, fingerprint=False)
                + declare("hop-interval:int recv-window-conn:int recv-window:int disable-mtu-discovery:bool fast-open:bool obfs-protocol up-speed:int "
                          "down-speed:int", MORE, advanced=True))
    if kind == 'tuic':
        return (declare(f"{SERVER} uuid password token", BASIC) + tls_fields(declare, fingerprint=False)
                + declare(f"congestion-controller={CONGESTION} udp-relay-mode=native|quic reduce-rtt:bool", MORE)
                + declare(f"bbr-profile={BBR} cwnd:int ip heartbeat-interval:int request-timeout:int disable-sni:bool max-udp-relay-packet-size:int "
                          "fast-open:bool max-open-streams:int recv-window-conn:int recv-window:int disable-mtu-discovery:bool "
                          "max-datagram-frame-size:int udp-over-stream:bool udp-over-stream-version=1|2", MORE, advanced=True, scope='tuic'))
    if kind == 'shadowquic':
        return (declare(f"{SERVER} username password", BASIC) + declare("sni alpn:list", TLS)
                + declare(f"congestion-controller={CONGESTION} zero-rtt:bool udp-over-stream:bool", MORE)
                + declare(f"up:num down:num bbr-profile={BBR} cwnd:int quic-versions:list keep-alive-interval:int recv-window-conn:int recv-window:int "
                          "disable-mtu-discovery:bool max-datagram-frame-size:int max-open-streams:int", MORE, advanced=True))
    if kind == 'trusttunnel':
        return (declare(f"{SERVER} username password udp:bool quic:bool", BASIC) + tls_fields(declare)
                + declare(f"health-check:bool congestion-controller={CONGESTION} bbr-profile={BBR} cwnd:int max-connections:int min-streams:int "
                          "max-streams:int", MORE, advanced=True))
    if kind == 'wireguard':
        return (declare("server port:int public-key ip ipv6 private-key* reserved:numbers udp:bool", BASIC)
                + declare("pre-shared-key allowed-ips:list mtu:int persistent-keepalive:int remote-dns-resolve:bool", MORE)
                + declare("dns:list", MORE, visible=lambda v: bool(v.get('remote-dns-resolve')))
                + declare(f"workers:int refresh-server-ip-interval:int {STACK} peers:yaml {AMNEZIA}", MORE, advanced=True))
    if kind == 'masque':
        return (declare(f"{SERVER} private-key* public-key* ip ipv6 network=h2|h3-l4proxy udp:bool", BASIC)
                + declare("sni skip-cert-verify:bool name-cert-verify", TLS, advanced=True)
                + declare("mtu:int remote-dns-resolve:bool", MORE) + declare("dns:list", MORE, visible=lambda v: bool(v.get('remote-dns-resolve')))
                + declare(f"uri handshake-timeout:int congestion-controller={CONGESTION} bbr-profile={BBR} cwnd:int {STACK}", MORE, advanced=True))
    if kind == 'openvpn':
        return (declare(f"{SERVER} proto=udp|tcp username password udp:bool", BASIC)
                + declare("ca:area* cert:area key:area tls-auth:area", TLS) + declare("key-direction=0|1 tls-crypt:area tls-crypt-v2:area", TLS, advanced=True)
                + declare(f"cipher={OPENVPN_CIPHERS} auth=SHA1|SHA256|SHA384|SHA512|MD5 data-ciphers:list data-ciphers-fallback={OPENVPN_CIPHERS} mtu:int "
                          "remote-dns-resolve:bool", MORE, scope='openvpn')
                + declare("dns:list", MORE, visible=lambda v: bool(v.get('remote-dns-resolve')))
                + declare(f"dev=tun comp-lzo peer-info:map ping:int ping-restart:int tran-window:int handshake-timeout:int {STACK}", MORE, advanced=True))
    if kind == 'ssh':
        return declare(f"{SERVER} username* password private-key:area private-key-passphrase", BASIC) + declare(
            "host-key:lines host-key-algorithms:list", MORE, advanced=True)
    if kind == 'tailscale':
        return (declare("auth-key hostname udp:bool accept-routes:bool exit-node", BASIC)
                + declare("control-url state-dir ephemeral:bool exit-node-allow-lan-access:bool", MORE, advanced=True))
    if kind == 'zerotier':
        return (declare("network* udp:bool remote-dns-resolve:bool", BASIC, scope='zerotier')
                + declare("dns:list", BASIC, visible=lambda v: bool(v.get('remote-dns-resolve')))
                + declare(f"state-dir identity-secret planet mtu:int physical-mtu:int low-bandwidth:bool encrypted-hello:bool primary-port:int "
                          f"secondary-port:int tcp-fallback-mode=auto|force|disable tcp-fallback-relay orbit:yaml remote-trace-target remote-trace-level:int {STACK}", MORE,
                          advanced=True))
    if kind == 'easytier':
        return (declare("network-name* network-secret peers:lines udp:bool dhcp:bool ipv4", BASIC, scope='easytier')
                + declare("hostname listeners:lines no-listener:bool mapped-listeners:lines exit-nodes:list proxy-networks:list instance-name state-dir "
                          "accept-dns:bool enable-exit-node:bool enable-encryption:on encryption-algorithm private-mode:bool latency-first:bool "
                          "disable-p2p:bool enable-kcp-proxy:bool disable-kcp-input:bool enable-quic-proxy:bool disable-quic-input:bool mtu:int "
                          "tld-dns-zone secure-mode:bool local-private-key local-public-key", MORE, advanced=True))
    if kind == 'rematch':
        return declare("target-rematch-name target-sub-rule:sub", BASIC)
    return []


def form_fields(kind, choices=None, data=None, taken=(), current=None):
    """一种线路的表单字段

    Args:
        choices: options.Choices, 可以选的出站和子规则
        data: 正在编辑的条目
        taken: 已使用的名称; current 是编辑时的原名称
    """
    from .outbounds import name_error
    choices = choices or options.Choices()
    limited = options.Choices([name for name in choices.targets if name != current], choices.sub_rules)

    def declare(spec, section, **kwargs):
        return options.declare(spec, section, limited, **kwargs)
    name = Field('name', tr('名称'), required=True, section=BASIC, path=('name',), check=lambda value, v, ctx: name_error(value, taken, current),
                 help=tr('代理组和分流规则用这个名称来选它, 起一个好认的。'))
    fields = [name] + _specific(kind, declare) + (dial_fields(declare) if kind not in ('reject', 'rematch', 'dns') else [])
    return options.finish(limits.apply(kind, fields), data)


def new_line(kind, name):
    """新线路的初始内容"""
    presets = {
        'wireguard': {'server': 'engage.cloudflareclient.com', 'port': 2408, 'ip': '172.16.0.2/32', 'udp': True, 'mtu': 1280,
                      'public-key': 'bmXOC+F1FxEMF9dyiK2H5/1SUtzH0JuVo51h2wPfgyo='},
        'vless': {'port': 443, 'udp': True, 'tls': True, 'client-fingerprint': 'chrome'},
        'vmess': {'port': 443, 'udp': True, 'cipher': 'auto', 'alterId': 0},
        'ss': {'port': 8388, 'cipher': '2022-blake3-aes-128-gcm', 'udp': True}, 'trojan': {'port': 443, 'udp': True},
        'ssr': {'cipher': 'aes-256-cfb', 'obfs': 'plain', 'protocol': 'origin', 'udp': True},
        'anytls': {'port': 443, 'udp': True, 'client-fingerprint': 'chrome'}, 'hysteria2': {'port': 443},
        'tuic': {'port': 443, 'alpn': ['h3'], 'congestion-controller': 'bbr'}, 'socks5': {'server': '127.0.0.1', 'port': 1080, 'udp': True},
        'http': {'server': '127.0.0.1', 'port': 8080}, 'direct': {'udp': True}, 'snell': {'version': 4, 'udp': True},
        'mieru': {'transport': 'TCP', 'udp': True}, 'sudoku': {'port': 443}, 'shadowquic': {'port': 443}, 'trusttunnel': {'port': 443, 'udp': True},
        'masque': {'port': 443, 'udp': True}, 'openvpn': {'port': 1194, 'proto': 'udp', 'udp': True}, 'tailscale': {'udp': True},
        'zerotier': {'udp': True}, 'easytier': {'udp': True, 'dhcp': True}, 'ssh': {'port': 22}, 'hysteria': {'port': 443, 'up': 100, 'down': 100},
    }
    return {'name': name, 'type': kind, **presets.get(kind, {})}
