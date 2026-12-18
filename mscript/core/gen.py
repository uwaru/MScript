"""随机值生成(密码、UUID、路径等)"""

from __future__ import annotations

import base64
import secrets
import uuid


def random_uuid():
    """随机 UUID(小写)"""
    return str(uuid.uuid4())


def random_password(length=24):
    """随机密码(只含 URL 安全字符, 可直接放进分享链接)"""
    return secrets.token_urlsafe(length)[:length]


def short_id(length=16):
    """Reality ShortID: 只包含 0-9 和 a-f, 长度为不超过 16 的偶数"""
    return secrets.token_hex(length // 2)


def random_hex(nbytes):
    """nbytes 个随机字节的十六进制字符串"""
    return secrets.token_hex(nbytes)


def random_path():
    """WebSocket / XHTTP 的随机路径"""
    return '/' + random_hex(6)


def random_service_name():
    """gRPC 的随机服务名"""
    return random_hex(6)


def ss2022_psk_length(cipher):
    """Shadowsocks 2022 方法需要的密钥长度(字节)"""
    return 16 if 'aes-128' in cipher else 32


def ss2022_psk(cipher):
    """Shadowsocks 2022 方法使用的 base64 密钥"""
    return base64.b64encode(secrets.token_bytes(ss2022_psk_length(cipher))).decode()
