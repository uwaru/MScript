"""协议注册表

PROTOCOLS 的顺序即界面中协议列表的顺序。
"""

from __future__ import annotations

from .anytls import AnyTLS
from .base import ClientArtifacts, Protocol
from .hysteria2 import Hysteria2
from .mieru import Mieru
from .shadowquic import ShadowQuic
from .shadowsocks import ShadowSocks
from .snell import Snell
from .sudoku import Sudoku
from .trojan import Trojan
from .trusttunnel import TrustTunnel
from .tuic import Tuic
from .vless import Vless
from .vless_encryption import VlessEncryption
from .vmess import Vmess

PROTOCOLS = (
    AnyTLS(),
    Vless(),
    Mieru(),
    Tuic(),
    Hysteria2(),
    Trojan(),
    VlessEncryption(),
    ShadowSocks(),
    Vmess(),
    Snell(),
    Sudoku(),
    ShadowQuic(),
    TrustTunnel(),
)

_BY_KEY = {protocol.key: protocol for protocol in PROTOCOLS}


def get(key):
    """按协议 ID 查找, 不存在时抛 KeyError"""
    return _BY_KEY[key]


def detect(listener):
    """判断 config.yaml 中的 listener 是由哪个协议生成的, 无法判断时返回 None

    先按各协议的默认 listener 名称匹配, 再按 listener 类型(及 VLESS 是否带 decryption)判断。
    """
    name = listener.get('name')
    for protocol in PROTOCOLS:
        if protocol.listener_name == name:
            return protocol
    for protocol in PROTOCOLS:
        if protocol.matches(listener):
            return protocol
    return None


__all__ = ['PROTOCOLS', 'Protocol', 'ClientArtifacts', 'get', 'detect']
