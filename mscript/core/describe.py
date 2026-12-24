"""把 config.yaml 中的 listener 描述成简短的文字(节点列表、详情页使用)"""

from __future__ import annotations

from mscript.i18n import tr

from pathlib import PurePosixPath

from .ports import listener_transports

# (listener 字段, 显示名称, 取伪装目标的路径)
CAMOUFLAGE_FIELDS = (
    ('shadow-tls', 'ShadowTLS', ('handshake', 'dest')),
    ('jls-config', 'JLS', ('dest',)),
    ('res-tls', 'Restls', ('dest',)),
    ('jls-upstream', 'JLS', ('addr',)),
)


def listener_ports(listener):
    """端口和监听的传输层协议, 如 '443/TCP+UDP'"""
    if listener.get('type') == 'tun':
        return str(listener.get('device') or tr('虚拟网卡'))
    transports = '+'.join(t.upper() for t in listener_transports(listener))
    return f"{listener.get('port')}/{transports}"


def cert_domain(listener):
    """listener 引用的证书对应的域名(certs/<域名>.crt), 没有证书时返回 None"""
    certificate = listener.get('certificate')
    if not certificate:
        return None
    name = PurePosixPath(str(certificate)).name
    return name[:-len('.crt')] if name.endswith('.crt') else name


def _walk(value, path):
    for part in path:
        value = value.get(part) if isinstance(value, dict) else None
    return value


def listener_security(listener):
    """安全层 / 伪装的简述, 如 'Reality · www.microsoft.com'"""
    reality = listener.get('reality-config')
    if isinstance(reality, dict):
        names = reality.get('server-names') or ['?']
        return f"Reality · {names[0]}"
    domain = cert_domain(listener)
    if domain:
        return f"TLS · {domain}" + (" · ECH" if listener.get('ech-key') else "")
    for key, label, path in CAMOUFLAGE_FIELDS:
        target = _walk(listener.get(key), path)
        if target:
            return f"{label} · {target}"
    if listener.get('decryption'):
        return "VLESS Encryption"
    obfs = listener.get('simple-obfs')
    if isinstance(obfs, dict):
        return f"simple-obfs · {obfs.get('mode')}"
    if listener.get('kcp-tun'):
        return "KCP"
    obfs_opts = listener.get('obfs-opts')
    if isinstance(obfs_opts, dict):
        return f"obfs · {obfs_opts.get('mode')}"
    if listener.get('obfs'):
        return tr('QUIC 混淆 · {v0}').format(v0=listener.get('obfs'))
    return "—"
