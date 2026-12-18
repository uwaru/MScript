"""出站代理(proxies): 新建模板和校验"""

from __future__ import annotations

from .rules import BUILTIN_TARGETS

PROXY_TYPES = ('direct', 'dns', 'http', 'socks5', 'ss', 'ssr', 'snell', 'vmess', 'vless', 'trojan', 'anytls',
               'mieru', 'sudoku', 'hysteria', 'hysteria2', 'tuic', 'wireguard', 'ssh', 'shadowquic',
               'trusttunnel')
SERVERLESS_TYPES = ('direct', 'dns')

# 新建代理时的 YAML 模板: (类型, 说明, 模板)
TEMPLATES = (
    ('wireguard', "WireGuard / Cloudflare WARP", """\
name: WARP
type: wireguard
server: engage.cloudflareclient.com
port: 2408
ip: 172.16.0.2/32                 # wgcf 配置中的 IPv4 Address
# ipv6: 在这里填写 IPv6 地址/128     # wgcf 配置中的 IPv6 Address
private-key: 在这里填写私钥(如 wgcf 生成的 PrivateKey)
public-key: bmXOC+F1FxEMF9dyiK2H5/1SUtzH0JuVo51h2wPfgyo=
# reserved: [0, 0, 0]               # WARP 的 reserved 值
mtu: 1280
udp: true
"""),
    ('socks5', "SOCKS5", """\
name: socks5-out
type: socks5
server: 127.0.0.1
port: 1080
# username: user
# password: pass
udp: true
"""),
    ('http', "HTTP / HTTPS 代理", """\
name: http-out
type: http
server: 127.0.0.1
port: 8080
# username: user
# password: pass
# tls: true
"""),
    ('ss', "Shadowsocks", """\
name: ss-out
type: ss
server: 203.0.113.1
port: 8388
cipher: 2022-blake3-aes-128-gcm
password: 在这里填写密码
udp: true
"""),
    ('vless', "VLESS + Reality", """\
name: vless-out
type: vless
server: 203.0.113.1
port: 443
uuid: 在这里填写 UUID
network: tcp
flow: xtls-rprx-vision
tls: true
servername: www.apple.com
reality-opts:
  public-key: 在这里填写公钥
  short-id: ""
client-fingerprint: chrome
udp: true
"""),
    ('trojan', "Trojan", """\
name: trojan-out
type: trojan
server: proxy.example.com
port: 443
password: 在这里填写密码
sni: proxy.example.com
udp: true
"""),
    ('hysteria2', "Hysteria2", """\
name: hy2-out
type: hysteria2
server: proxy.example.com
port: 443
password: 在这里填写密码
sni: proxy.example.com
udp: true
"""),
    ('tuic', "TUIC v5", """\
name: tuic-out
type: tuic
server: proxy.example.com
port: 443
uuid: 在这里填写 UUID
password: 在这里填写密码
sni: proxy.example.com
alpn: [h3]
congestion-controller: bbr
udp: true
"""),
    ('direct', "直连(可指定出口网卡或 IP)", """\
name: direct-out
type: direct
# interface-name: eth1
# routing-mark: 6666
udp: true
"""),
)
TEMPLATES_BY_TYPE = {key: (label, text) for key, label, text in TEMPLATES}


def proxy_errors(proxy, taken=()):
    """检查一个 proxy 条目, 返回错误说明列表

    Args:
        taken: 已被其它代理或代理组使用的名称
    """
    if not isinstance(proxy, dict):
        return ["代理需要是一个映射(键: 值)"]
    errors = []
    name = proxy.get('name')
    if not isinstance(name, str) or not name.strip():
        errors.append("缺少名称(name)")
    else:
        if name in BUILTIN_TARGETS or name == 'GLOBAL':
            errors.append(f"{name} 是内置出站, 不能作为代理名称")
        if name in taken:
            errors.append(f"名称 {name} 已被其它代理或代理组使用")
        if ',' in name:
            errors.append("名称中不能有逗号(规则用逗号分隔)")
    proxy_type = proxy.get('type')
    if proxy_type not in PROXY_TYPES:
        errors.append(f"不支持的类型 {proxy_type}(可用: {', '.join(PROXY_TYPES)})")
    elif proxy_type not in SERVERLESS_TYPES:
        if not proxy.get('server'):
            errors.append("缺少服务器地址(server)")
        port = proxy.get('port')
        if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
            if not proxy.get('ports'):
                errors.append("端口(port)需要是 1-65535 的整数")
    for key, value in proxy.items():
        if isinstance(value, str) and value.startswith("在这里填写"):
            errors.append(f"{key} 还没有填写")
    return errors


def describe(proxy):
    """表格中显示的地址"""
    if proxy.get('server'):
        return f"{proxy.get('server')}:{proxy.get('port', proxy.get('ports', ''))}"
    return ''
