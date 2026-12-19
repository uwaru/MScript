"""出站代理(proxies): 新建模板和校验"""

from __future__ import annotations

from mscript.i18n import tr

from .rules import BUILTIN_TARGETS

PROXY_TYPES = ('direct', 'dns', 'http', 'socks5', 'ss', 'ssr', 'snell', 'vmess', 'vless', 'trojan', 'anytls',
               'mieru', 'sudoku', 'hysteria', 'hysteria2', 'tuic', 'wireguard', 'ssh', 'shadowquic',
               'trusttunnel')
SERVERLESS_TYPES = ('direct', 'dns')

# 新建代理时的 YAML 模板: (类型, 说明, 模板)
TEMPLATES = (
    ('wireguard', "WireGuard / Cloudflare WARP", tr('name: WARP\ntype: wireguard\nserver: engage.cloudflareclient.com\nport: 2408\nip: 172.16.0.2/32                 # wgcf 配置中的 IPv4 Address\n# ipv6: 在这里填写 IPv6 地址/128     # wgcf 配置中的 IPv6 Address\nprivate-key: <在这里填写私钥(如 wgcf 生成的 PrivateKey)>\npublic-key: bmXOC+F1FxEMF9dyiK2H5/1SUtzH0JuVo51h2wPfgyo=\n# reserved: [0, 0, 0]               # WARP 的 reserved 值\nmtu: 1280\nudp: true\n')),
    ('socks5', "SOCKS5", """\
name: socks5-out
type: socks5
server: 127.0.0.1
port: 1080
# username: user
# password: pass
udp: true
"""),
    ('http', tr('HTTP / HTTPS 代理'), """\
name: http-out
type: http
server: 127.0.0.1
port: 8080
# username: user
# password: pass
# tls: true
"""),
    ('ss', "Shadowsocks", tr('name: ss-out\ntype: ss\nserver: 203.0.113.1\nport: 8388\ncipher: 2022-blake3-aes-128-gcm\npassword: <在这里填写密码>\nudp: true\n')),
    ('vless', "VLESS + Reality", tr('name: vless-out\ntype: vless\nserver: 203.0.113.1\nport: 443\nuuid: <在这里填写 UUID>\nnetwork: tcp\nflow: xtls-rprx-vision\ntls: true\nservername: www.apple.com\nreality-opts:\n  public-key: <在这里填写公钥>\n  short-id: ""\nclient-fingerprint: chrome\nudp: true\n')),
    ('trojan', "Trojan", tr('name: trojan-out\ntype: trojan\nserver: proxy.example.com\nport: 443\npassword: <在这里填写密码>\nsni: proxy.example.com\nudp: true\n')),
    ('hysteria2', "Hysteria2", tr('name: hy2-out\ntype: hysteria2\nserver: proxy.example.com\nport: 443\npassword: <在这里填写密码>\nsni: proxy.example.com\nudp: true\n')),
    ('tuic', "TUIC v5", tr('name: tuic-out\ntype: tuic\nserver: proxy.example.com\nport: 443\nuuid: <在这里填写 UUID>\npassword: <在这里填写密码>\nsni: proxy.example.com\nalpn: [h3]\ncongestion-controller: bbr\nudp: true\n')),
    ('direct', tr('直连(可指定出口网卡或 IP)'), """\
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
        return [tr('代理需要是一个映射(键: 值)')]
    errors = []
    name = proxy.get('name')
    if not isinstance(name, str) or not name.strip():
        errors.append(tr('缺少名称(name)'))
    else:
        if name in BUILTIN_TARGETS or name == 'GLOBAL':
            errors.append(tr('{name} 是内置出站, 不能作为代理名称').format(name=name))
        if name in taken:
            errors.append(tr('名称 {name} 已被其它代理或代理组使用').format(name=name))
        if ',' in name:
            errors.append(tr('名称中不能有逗号(规则用逗号分隔)'))
    proxy_type = proxy.get('type')
    if proxy_type not in PROXY_TYPES:
        errors.append(tr('不支持的类型 {proxy_type}(可用: {v0})').format(proxy_type=proxy_type, v0=', '.join(PROXY_TYPES)))
    elif proxy_type not in SERVERLESS_TYPES:
        if not proxy.get('server'):
            errors.append(tr('缺少服务器地址(server)'))
        port = proxy.get('port')
        if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
            if not proxy.get('ports'):
                errors.append(tr('端口(port)需要是 1-65535 的整数'))
    for key, value in proxy.items():
        if isinstance(value, str) and value.startswith('<') and value.endswith('>'):
            errors.append(tr('{key} 还没有填写').format(key=key))
    return errors


def describe(proxy):
    """表格中显示的地址"""
    if proxy.get('server'):
        return f"{proxy.get('server')}:{proxy.get('port', proxy.get('ports', ''))}"
    return ''
