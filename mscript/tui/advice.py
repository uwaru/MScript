"""选协议时的建议: 每个协议适合谁、要准备什么; 按使用者的情况排序, 并预先选好表单里的选项"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass


@dataclass(frozen=True)
class Advice:
    """
    Attributes:
        line: 协议名称下方的一句话
        why / needs: 适合的理由; 要准备的东西
        seen: 路上的人(运营商、审查设备)看到的样子
        free: 不用域名和证书; 为 False 时没有域名只能用自签证书
        loss / cdn / hide: 丢包时仍然快 / 可以经过 CDN / 被探测时像一个普通网站
        title: 推荐的搭配, 默认为协议名称
    """
    line: str
    summary: str
    why: tuple
    needs: tuple
    seen: str
    free: bool = True
    loss: bool = False
    cdn: bool = False
    hide: bool = False
    title: str = ''


CERT = tr('证书: 有域名就自动申请, 没有就用自签的')
UDP = tr('云服务器的安全组要放行 UDP 端口')
FREE = tr('不用域名, 也不用证书')
NEW_CLIENT = tr('客户端要比较新')
WEB, QUIC, NOISE = tr('普通的 HTTPS 网页流量'), tr('普通的 QUIC / HTTP/3 流量'), tr('看不出是什么的加密数据')

# 协议 → 建议; 顺序就是默认的推荐顺序
ADVICE = {
    'vless': Advice(
        tr('最省事的首选'), tr('别人探测你的服务器时, 看到的是一个真实的大网站。不用买域名, 也不用申请证书。'),
        (FREE, tr('流量看起来像在访问普通网站'), tr('mihomo、sing-box、Xray 的客户端都支持')),
        (tr('一个空闲的端口, 推荐 443'),), tr('在访问一个大网站'), cdn=True, hide=True, title="Vless + Reality"),
    'hysteria2': Advice(
        tr('网络差时速度最好'), tr('走 UDP, 丢包时也能跑满带宽。晚高峰卡顿、跨洋线路差的时候, 换它最明显。'),
        (tr('丢包多的网络下更稳、更快'), tr('建立连接快'), tr('手机和电脑的主流客户端都支持')), (CERT, UDP), QUIC,
        free=False, loss=True),
    'shadowsocks': Advice(
        tr('几乎所有客户端都支持'), tr('老牌协议, 设置最简单。2022 版的加密更安全, 也可以再套一层伪装。'),
        (tr('旧手机、路由器、各种小众客户端都能用'), tr('可以开多个用户, 每人一个密码')),
        (FREE, tr('单独使用时没有伪装, 网络管得严的地方建议加上 ShadowTLS')), NOISE, hide=True, title="Shadowsocks 2022"),
    'anytls': Advice(
        tr('打乱数据长度, 特征少'), tr('把每次发送的数据填充成不规则的长度, 靠长度识别代理的办法就不管用了。'),
        (tr('数据长度的特征被打乱'), tr('会复用连接, 打开网页更快')), (CERT, NEW_CLIENT), WEB, hide=True),
    'trojan': Advice(
        tr('老牌协议, 资料多'), tr('把代理流量装成普通的 HTTPS 网页, 网上的教程和客户端都很多。'),
        (tr('支持它的客户端很多'), tr('没有域名时可以用 Reality')), (tr('用 TLS 时要有证书, 用 Reality 时不用'),), WEB,
        cdn=True, hide=True),
    'tuic': Advice(
        tr('走 UDP, 延迟低'), tr('走 UDP 的协议, 建立连接快, 同时打开很多网页时不容易互相拖慢。'),
        (tr('丢包时比走 TCP 的稳'), tr('建立连接快')), (CERT, UDP), QUIC, free=False, loss=True),
    'shadowquic': Advice(
        tr('走 UDP, 又不用证书'), tr('走 UDP, 没通过认证的访问会被转给一个真实的网站, 不用自己准备证书。'),
        (tr('丢包多的网络下更稳'), tr('被探测时看到的是真实网站')), (UDP, tr('伪装用的网站要支持 HTTP/3'), NEW_CLIENT),
        tr('在用 HTTP/3 访问一个大网站'), loss=True, hide=True),
    'vmess': Advice(
        tr('兼容很老的客户端'), tr('出现得早, 老客户端大多支持。第一次部署的话, 更建议选 Vless。'),
        (tr('很老的客户端也能用'),), (tr('手机和服务器的时间要准, 相差太多会连不上'),), WEB, cdn=True, hide=True),
    'vless-encryption': Advice(
        tr('加密能抵抗量子计算机'), tr('在 Vless 上加了一层能抵抗量子计算机的加密, 经过 CDN 时 CDN 也看不到内容。'),
        (FREE, tr('CDN 和中转服务器都看不到内容')), (tr('客户端要用很新的 mihomo 或 Xray'),), NOISE, cdn=True),
    'trusttunnel': Advice(
        tr('HTTP/2 和 HTTP/3 都能走'), tr('看起来就是普通的网页流量。网络差时用 HTTP/3, UDP 被限制时用 HTTP/2。'),
        (tr('走 HTTP/3 时抗丢包'),), (CERT, NEW_CLIENT), tr('普通的网页流量'), free=False, loss=True),
    'snell': Advice(
        tr('Surge 用户常用'), tr('Surge 自家的协议, 结构简单。主要给用 Surge 的人。'),
        (tr('Surge 原生支持'), FREE), (tr('客户端要选一样的版本'), tr('除了 Surge 和 mihomo, 支持的客户端不多')), NOISE, hide=True),
    'mieru': Advice(
        tr('简单轻量'), tr('TCP 和 UDP 都能用, 设置很少。'), (FREE,), (tr('支持的客户端不多, 建议用 mihomo 系的'),), NOISE),
    'sudoku': Advice(
        tr('把数据包装成网页请求'), tr('先把数据重新编码, 再包装成网页请求, 也能经过 CDN。'),
        (FREE, tr('可以经过 CDN')), (tr('支持的客户端很少'),), tr('普通的 HTTP 网页请求'), cdn=True, hide=True),
}

# 三个问题: (名称, 按键, 标题, ((取值, 说明), ...)); 第一个取值是默认值
QUESTIONS = (
    ('domain', 'd', tr('域名'), (('yes', tr('有')), ('no', tr('没有')))),
    ('network', 'w', tr('网络'), (('stable', tr('稳定')), ('lossy', tr('常丢包')))),
    ('cdn', 'c', "CDN", (('no', tr('不用')), ('yes', tr('要用')))),
)
DEFAULTS = {key: options[0][0] for key, _, _, options in QUESTIONS}


NO_LINK = ('mieru', 'vless-encryption', 'snell', 'sudoku', 'shadowquic', 'trusttunnel')      # 没有通用分享链接的协议


def unmet(key, answers):
    """这个协议没有满足的条件: 'network' / 'cdn'"""
    advice, missing = ADVICE[key], []
    if answers['network'] == 'lossy' and not advice.loss:
        missing.append('network')
    if answers['cdn'] == 'yes' and not advice.cdn:
        missing.append('cdn')
    return missing


def order(answers):
    """协议键, 最适合的在前"""
    def rank(key):
        needs_cert = answers['domain'] == 'no' and answers['network'] != 'lossy' and not ADVICE[key].free
        return len(unmet(key, answers)), needs_cert, list(ADVICE).index(key)
    return sorted(ADVICE, key=rank)


def reasons(key, answers):
    """为什么适合: 先说满足了哪些条件, 再说协议自己的特点"""
    advice, result = ADVICE[key], []
    if answers['cdn'] == 'yes' and advice.cdn:
        result.append(tr('可以藏在 CDN 后面, 服务器 IP 不会暴露'))
    return tuple(dict.fromkeys(result + list(advice.why)))


def warnings(key, answers):
    """不合适的地方"""
    missing = unmet(key, answers)
    result = []
    if 'network' in missing:
        result.append(tr('走的是 TCP, 丢包多时会变慢'))
    if 'cdn' in missing:
        result.append(tr('不能经过 CDN'))
    elif answers['cdn'] == 'yes' and answers['domain'] == 'no':
        result.append(tr('经过 CDN 需要一个域名'))
    if answers['domain'] == 'no' and not ADVICE[key].free:
        result.append(tr('没有域名只能用自签证书, 客户端要允许不安全的证书'))
    return result


def presets(protocol, answers):
    """按使用者的情况预先选好的表单选项"""
    advice, modes, values = ADVICE[protocol.key], protocol.security_modes, {}
    if answers['cdn'] == 'yes' and advice.cdn:
        if 'tls' in modes:
            values['security_mode'] = 'tls'
        if protocol.transports:
            values.update(transport='ws', cdn=True)
    elif 'reality' in modes and (protocol.key == 'vless' or answers['domain'] == 'no'):
        values['security_mode'] = 'reality'
    elif 'camouflage' in modes and answers['domain'] == 'no':
        values['security_mode'] = 'camouflage'
    if answers['domain'] == 'no' and modes == ('tls',):
        values['cert_type'] = 'self-signed'
    return values


def free_name(base, names):
    """没有用过的节点名称: vless-in-1 → vless-in-2, hy2-in → hy2-in-2"""
    if base not in names:
        return base
    stem, _, number = base.rpartition('-')
    stem, number = (stem, int(number)) if stem and number.isdigit() else (base, 1)
    while True:
        number += 1
        if f"{stem}-{number}" not in names:
            return f"{stem}-{number}"


def default_port(protocol, used):
    """看起来像网页流量的协议优先用网站常用的端口, 其它协议用随机端口"""
    if ADVICE[protocol.key].seen in (NOISE,):
        return {}
    port = next((port for port in (443, 8443, 2053, 2083, 2087) if port not in used), None)
    return {'port': port} if port else {}


def appearance(protocol, values):
    """按表单的取值, 路上的人看到的样子"""
    mode = values.get('security_mode') or (protocol.security_modes[0] if protocol.security_modes else '')
    if mode in ('reality', 'camouflage'):
        site = str(values.get('reality_target' if mode == 'reality' else 'camouflage_target') or '').partition(':')[0]
        return tr('在访问 {site}').format(site=site) if site else tr('在访问一个大网站')
    if mode == 'tls' and protocol.port_transports(values) == ('tcp',):
        return WEB
    return ADVICE[protocol.key].seen


PRESET_TEXT = {('security_mode', 'reality'): "Reality", ('security_mode', 'tls'): "TLS", ('security_mode', 'camouflage'): tr('TLS 伪装'),
               ('cert_type', 'self-signed'): tr('自签证书'), ('transport', 'ws'): "WebSocket", ('cdn', True): tr('经过 CDN')}


def preset_text(values):
    return ", ".join(PRESET_TEXT[item] for item in values.items() if item in PRESET_TEXT)
