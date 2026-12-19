"""安全层: TLS(可选 ECH) / Reality / TLS 伪装(ShadowTLS v3、JLS、Restls) / 无 TLS

安全层选项用一个字典表示(下文称 sec), 由本模块的构造函数生成, 结构如下:
    TLS:      {'mode': 'tls', 'domain', 'email', 'use_self_signed', 'ech': None 或 {'public_name', 'key', 'config'}}
    Reality:  {'mode': 'reality', 'fake_domain', 'dest', 'private_key', 'public_key', 'short_id'}
    TLS 伪装: {'mode': 'camouflage', 'camouflage': {'type', 'host', 'dest', 'password'[, 'username']}}
    无 TLS:   {'mode': 'none'}
"""

from __future__ import annotations

from mscript.i18n import tr

from . import gen

SECURITY_LABELS = {
    'tls': tr('TLS 模式 (需要域名和证书)'),
    'reality': tr('Reality 模式 (无需证书,更隐蔽)'),
    'camouflage': tr('TLS 伪装模式 (ShadowTLS v3 / JLS / Restls, 无需证书)'),
    'none': tr('无 TLS (仅协议自身加密, 适合放在 CDN/反代之后)'),
}
CAMOUFLAGE_NAMES = {'shadow-tls': 'ShadowTLS v3', 'jls': 'JLS', 'restls': 'Restls'}
CAMOUFLAGE_LABELS = {
    'shadow-tls': tr('ShadowTLS v3 - 借用真实网站的 TLS 握手 (推荐)'),
    'jls': tr('JLS - 未通过认证的连接透明转发给真实网站'),
    'restls': tr('Restls - 伪装成真实网站的 TLS 1.3 流量'),
}

DEFAULT_REALITY_TARGET = "www.microsoft.com"
DEFAULT_CAMOUFLAGE_TARGET = "www.microsoft.com"
DEFAULT_ECH_PUBLIC_NAME = "cloudflare-ech.com"
DEFAULT_SHORT_ID_LENGTH = 16


# ============================= 构造 =============================

def split_target(target, default_port=443):
    """'host[:port]' → (host, 'host:port'), 端口缺省为 443"""
    host, _, port = target.partition(':')
    return host, f"{host}:{port or default_port}"


def tls(domain, use_self_signed, email=None, ech=None):
    """TLS 模式; 自签证书时不需要邮箱"""
    return {'mode': 'tls', 'domain': domain, 'email': None if use_self_signed else email,
            'use_self_signed': use_self_signed, 'ech': ech}


def ech(public_name, key, config):
    """ECH 配置: key 为服务端 PEM 私钥, config 为客户端 base64 配置(见 core.keys.parse_ech_keypair)"""
    return {'public_name': public_name, 'key': key, 'config': config}


def reality(target, private_key, public_key, short_id):
    """Reality 模式; target 为伪装域名, 可带端口"""
    fake_domain, dest = split_target(target or DEFAULT_REALITY_TARGET)
    return {'mode': 'reality', 'fake_domain': fake_domain, 'dest': dest,
            'private_key': private_key, 'public_key': public_key, 'short_id': short_id}


def camouflage_config(kind, target=DEFAULT_CAMOUFLAGE_TARGET, password=None):
    """TLS 伪装配置(VLESS/Trojan 等作为安全层使用, Shadowsocks/Snell 作为插件使用)

    Args:
        kind: 'shadow-tls' / 'jls' / 'restls'
        password: 留空随机生成
    """
    host, dest = split_target(target or DEFAULT_CAMOUFLAGE_TARGET)
    camo = {'type': kind, 'host': host, 'dest': dest, 'password': password or gen.random_password()}
    if kind == 'jls':
        camo['username'] = 'user1'
    return camo


def camouflage(kind, target=DEFAULT_CAMOUFLAGE_TARGET, password=None):
    """TLS 伪装模式"""
    return {'mode': 'camouflage', 'camouflage': camouflage_config(kind, target, password)}


def none():
    """无 TLS"""
    return {'mode': 'none'}


# ============================= 服务端字段 =============================

def cert_config(domain):
    """listener 引用证书的配置项(相对 mihomo 工作目录的路径)"""
    return {
        'certificate': f'./certs/{domain}.crt',
        'private-key': f'./certs/{domain}.key',
    }


def camouflage_listener_fields(camo):
    """服务端 TLS 伪装字段"""
    if camo['type'] == 'shadow-tls':
        return {'shadow-tls': {
            'enable': True,
            'version': 3,
            'users': [{'name': 'user1', 'password': camo['password']}],
            'handshake': {'dest': camo['dest']},
        }}
    if camo['type'] == 'jls':
        return {'jls-config': {
            'enable': True,
            'users': [{'username': camo['username'], 'password': camo['password']}],
            'dest': camo['dest'],
        }}
    return {'res-tls': {'enable': True, 'dest': camo['dest'], 'password': camo['password']}}


def listener_fields(sec):
    """服务端 listener 的安全层字段"""
    mode = sec['mode']
    if mode == 'tls':
        fields = cert_config(sec['domain'])
        if sec.get('ech'):
            fields['ech-key'] = sec['ech']['key']
        return fields
    if mode == 'reality':
        return {'reality-config': {
            'dest': sec['dest'],
            'private-key': sec['private_key'],
            'short-id': [sec['short_id']],
            'server-names': [sec['fake_domain']],
        }}
    if mode == 'camouflage':
        return camouflage_listener_fields(sec['camouflage'])
    return {}


# ============================= 客户端字段 =============================

def camouflage_client_opts(camo):
    """客户端 *-opts 伪装字段(VLESS/Trojan/VMess/AnyTLS 等 TLS 类协议)"""
    if camo['type'] == 'shadow-tls':
        return {'shadow-tls-opts': {'version': 3, 'password': camo['password']}}
    if camo['type'] == 'jls':
        return {'jls-opts': {'username': camo['username'], 'password': camo['password']}}
    return {'restls-opts': {'password': camo['password'], 'version-hint': 'tls13'}}


def client_fields(sec, sni_key='sni', tls_flag=True, fingerprint=True, cdn=None):
    """客户端安全层字段

    Args:
        sni_key: VLESS/VMess 用 'servername', 其它协议用 'sni'
        tls_flag: 是否输出 tls: true (Trojan、QUIC 类等固定走 TLS 的协议不需要)
        fingerprint: 是否输出 client-fingerprint
        cdn: 经过的 CDN 域名; TLS 由 CDN 终结, SNI 为 CDN 域名, 证书是 CDN 的(校验证书, 不使用 ECH)
    """
    mode = sec['mode']
    if mode == 'none':
        return {}

    fields = {'tls': True} if tls_flag else {}
    if mode == 'tls' and cdn:
        fields[sni_key] = cdn
        fields['skip-cert-verify'] = False
    elif mode == 'tls':
        fields[sni_key] = sec['domain']
        fields['skip-cert-verify'] = sec['use_self_signed']
        if sec.get('ech'):
            fields['ech-opts'] = {'enable': True, 'config': sec['ech']['config']}
    elif mode == 'reality':
        fields[sni_key] = sec['fake_domain']
        fields['reality-opts'] = {'public-key': sec['public_key'], 'short-id': sec['short_id']}
    else:
        fields[sni_key] = sec['camouflage']['host']
        fields.update(camouflage_client_opts(sec['camouflage']))
    if fingerprint:
        fields['client-fingerprint'] = 'chrome'
    return fields


def client_server(sec, public_ip, cdn=None):
    """客户端连接地址: 经过 CDN 时为 CDN 域名, 否则为服务器公网 IP

    TLS 模式的证书域名通过 SNI(sni / servername)传递, 不依赖域名解析;
    自签证书使用的域名不一定解析到本机, 用域名作为地址会连接失败。
    """
    return cdn or public_ip


# ============================= 展示 =============================

def mode_name(sec):
    """安全模式名称, 用于节点名, 如 TLS / Reality / ShadowTLS v3"""
    if sec['mode'] == 'camouflage':
        return CAMOUFLAGE_NAMES[sec['camouflage']['type']]
    return {'tls': 'TLS', 'reality': 'Reality', 'none': 'None'}[sec['mode']]


def host(sec, public_ip):
    """节点名中显示的域名: TLS 用证书域名, Reality/伪装用伪装域名, 无 TLS 用服务器 IP"""
    if sec['mode'] == 'tls':
        return sec['domain']
    if sec['mode'] == 'reality':
        return sec['fake_domain']
    if sec['mode'] == 'camouflage':
        return sec['camouflage']['host']
    return public_ip


def summary(sec):
    """安全层摘要, 用于确认配置和查看详情"""
    mode = sec['mode']
    if mode == 'tls':
        result = {tr('模式'): "TLS", tr('域名'): sec['domain'],
                  tr('证书'): tr('自签证书') if sec['use_self_signed'] else tr('acme.sh 正式证书')}
        if sec['email']:
            result[tr('邮箱')] = sec['email']
        result["ECH"] = tr('已启用 (外层 SNI {v0})').format(v0=sec['ech']['public_name']) if sec.get('ech') else tr('未启用')
        return result
    if mode == 'reality':
        return {tr('模式'): "Reality", tr('伪装目标'): sec['dest'], "PrivateKey": sec['private_key'],
                "PublicKey": sec['public_key'], "ShortID": sec['short_id']}
    if mode == 'camouflage':
        camo = sec['camouflage']
        return {tr('模式'): tr('TLS 伪装 ({v0})').format(v0=CAMOUFLAGE_NAMES[camo['type']]), tr('伪装目标'): camo['dest'],
                tr('伪装密码'): camo['password']}
    return {tr('模式'): tr('无 TLS')}


def ech_note(sec):
    """启用 ECH 时的提示(分享链接不包含 ECH)"""
    if sec and sec.get('ech'):
        return tr('ECH 配置(ech-opts)只包含在 YAML/Compact 格式中, 分享链接不包含')
    return None


def self_signed_warning(sec):
    """自签证书提醒"""
    if sec and sec['mode'] == 'tls' and sec['use_self_signed']:
        return tr("使用自签证书需要客户端开启跳过证书验证 'skip-cert-verify: true', 或允许使用不安全的证书(AllowInsecure)")
    return None
