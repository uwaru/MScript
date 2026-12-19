"""age 加密(age-encryption.org/v1), 只用 Python 标准库实现

支持 X25519 接收者; 输出 ASCII armor 格式(mihomo 只解密这种格式)。
包含: Bech32 编码、X25519(RFC 7748)、ChaCha20-Poly1305(RFC 8439)、HKDF-SHA256、age STREAM 分块加密。
"""

from __future__ import annotations

from mscript.i18n import tr

import base64
import hashlib
import hmac
import os
import struct

INTRO = b"age-encryption.org/v1\n"
ARMOR_BEGIN = "-----BEGIN AGE ENCRYPTED FILE-----"
ARMOR_END = "-----END AGE ENCRYPTED FILE-----"
CHUNK_SIZE = 64 * 1024
X25519_LABEL = b"age-encryption.org/v1/X25519"
RECIPIENT_HRP = "age"
IDENTITY_HRP = "age-secret-key-"


class AgeError(ValueError):
    """密钥格式错误、解密失败"""


# ============================= Bech32 =============================

BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def _polymod(values):
    generator = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    checksum = 1
    for value in values:
        top = checksum >> 25
        checksum = (checksum & 0x1FFFFFF) << 5 ^ value
        for i in range(5):
            checksum ^= generator[i] if (top >> i) & 1 else 0
    return checksum


def _hrp_expand(hrp):
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def _convert_bits(data, from_bits, to_bits, pad):
    acc = bits = 0
    result = []
    maxv = (1 << to_bits) - 1
    for value in data:
        acc = (acc << from_bits) | value
        bits += from_bits
        while bits >= to_bits:
            bits -= to_bits
            result.append((acc >> bits) & maxv)
    if pad:
        if bits:
            result.append((acc << (to_bits - bits)) & maxv)
    elif bits >= from_bits or ((acc << (to_bits - bits)) & maxv):
        raise AgeError(tr('Bech32 数据填充不正确'))
    return result


def bech32_encode(hrp, data):
    values = _convert_bits(data, 8, 5, True)
    checksum = _polymod(_hrp_expand(hrp) + values + [0] * 6) ^ 1
    values += [(checksum >> 5 * (5 - i)) & 31 for i in range(6)]
    return hrp + "1" + "".join(BECH32_CHARSET[v] for v in values)


def bech32_decode(text):
    """→ (hrp, bytes); 不限制长度(age 的密钥超过 BIP173 的 90 字符限制)"""
    if text.lower() != text and text.upper() != text:
        raise AgeError(tr('Bech32 不能大小写混用'))
    text = text.lower()
    pos = text.rfind("1")
    if pos < 1 or pos + 7 > len(text):
        raise AgeError(tr('不是有效的 Bech32 字符串'))
    hrp, data = text[:pos], text[pos + 1:]
    if any(c not in BECH32_CHARSET for c in data):
        raise AgeError(tr('Bech32 包含无效字符'))
    values = [BECH32_CHARSET.index(c) for c in data]
    if _polymod(_hrp_expand(hrp) + values) != 1:
        raise AgeError(tr('Bech32 校验和错误'))
    return hrp, bytes(_convert_bits(values[:-6], 5, 8, False))


# ============================= X25519 =============================

P = 2 ** 255 - 19
A24 = 121665


def _clamp(scalar):
    value = bytearray(scalar)
    value[0] &= 248
    value[31] &= 127
    value[31] |= 64
    return int.from_bytes(value, 'little')


def x25519(scalar, u_bytes):
    """RFC 7748 的 X25519 函数"""
    k = _clamp(scalar)
    u = int.from_bytes(u_bytes, 'little') & ((1 << 255) - 1)
    x1, x2, z2, x3, z3 = u, 1, 0, u, 1
    swap = 0
    for t in reversed(range(255)):
        bit = (k >> t) & 1
        swap ^= bit
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b = (x2 + z2) % P, (x2 - z2) % P
        aa, bb = a * a % P, b * b % P
        e = (aa - bb) % P
        c, d = (x3 + z3) % P, (x3 - z3) % P
        da, cb = d * a % P, c * b % P
        x3 = (da + cb) ** 2 % P
        z3 = x1 * (da - cb) ** 2 % P
        x2 = aa * bb % P
        z2 = e * (aa + A24 * e) % P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, 'little')


BASEPOINT = (9).to_bytes(32, 'little')


# ============================= ChaCha20-Poly1305 =============================

def _rotl(value, count):
    return ((value << count) & 0xFFFFFFFF) | (value >> (32 - count))


def _quarter(state, a, b, c, d):
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] = _rotl(state[d] ^ state[a], 16)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] = _rotl(state[b] ^ state[c], 12)
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] = _rotl(state[d] ^ state[a], 8)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] = _rotl(state[b] ^ state[c], 7)


def chacha20_block(key, counter, nonce):
    constants = (0x61707865, 0x3320646E, 0x79622D32, 0x6B206574)
    initial = list(constants) + list(struct.unpack('<8I', key)) + [counter] + list(struct.unpack('<3I', nonce))
    state = initial[:]
    for _ in range(10):
        _quarter(state, 0, 4, 8, 12)
        _quarter(state, 1, 5, 9, 13)
        _quarter(state, 2, 6, 10, 14)
        _quarter(state, 3, 7, 11, 15)
        _quarter(state, 0, 5, 10, 15)
        _quarter(state, 1, 6, 11, 12)
        _quarter(state, 2, 7, 8, 13)
        _quarter(state, 3, 4, 9, 14)
    return struct.pack('<16I', *((s + i) & 0xFFFFFFFF for s, i in zip(state, initial)))


def chacha20_xor(key, counter, nonce, data):
    out = bytearray(len(data))
    for offset in range(0, len(data), 64):
        block = chacha20_block(key, counter + offset // 64, nonce)
        chunk = data[offset:offset + 64]
        out[offset:offset + len(chunk)] = bytes(x ^ y for x, y in zip(chunk, block))
    return bytes(out)


def poly1305(key, message):
    r = int.from_bytes(key[:16], 'little') & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF
    s = int.from_bytes(key[16:], 'little')
    p = (1 << 130) - 5
    acc = 0
    for offset in range(0, len(message), 16):
        chunk = message[offset:offset + 16] + b'\x01'
        acc = (acc + int.from_bytes(chunk, 'little')) * r % p
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, 'little')


def _pad16(data):
    return b'\x00' * (-len(data) % 16)


def _aead_tag(key, nonce, aad, ciphertext):
    otk = chacha20_block(key, 0, nonce)[:32]
    mac_data = (aad + _pad16(aad) + ciphertext + _pad16(ciphertext)
                + struct.pack('<QQ', len(aad), len(ciphertext)))
    return poly1305(otk, mac_data)


def aead_encrypt(key, nonce, plaintext, aad=b''):
    ciphertext = chacha20_xor(key, 1, nonce, plaintext)
    return ciphertext + _aead_tag(key, nonce, aad, ciphertext)


def aead_decrypt(key, nonce, data, aad=b''):
    if len(data) < 16:
        raise AgeError(tr('密文太短'))
    ciphertext, tag = data[:-16], data[-16:]
    if not hmac.compare_digest(_aead_tag(key, nonce, aad, ciphertext), tag):
        raise AgeError(tr('解密失败(数据被修改或密钥不对)'))
    return chacha20_xor(key, 1, nonce, ciphertext)


def hkdf(ikm, salt, info, length=32):
    prk = hmac.new(salt or b'\x00' * 32, ikm, hashlib.sha256).digest()
    output, block, counter = b'', b'', 1
    while len(output) < length:
        block = hmac.new(prk, block + info + bytes([counter]), hashlib.sha256).digest()
        output += block
        counter += 1
    return output[:length]


# ============================= 密钥 =============================

def generate_identity():
    """→ (身份/私钥 AGE-SECRET-KEY-1..., 接收者/公钥 age1...)"""
    secret = os.urandom(32)
    return identity_from_secret(secret), bech32_encode(RECIPIENT_HRP, x25519(secret, BASEPOINT))


def identity_from_secret(secret):
    return bech32_encode(IDENTITY_HRP, secret).upper()


def parse_identity(identity):
    """AGE-SECRET-KEY-1... → 32 字节私钥"""
    hrp, data = bech32_decode(identity.strip())
    if hrp != IDENTITY_HRP or len(data) != 32:
        raise AgeError(tr('不是 age X25519 私钥(AGE-SECRET-KEY-1...)'))
    return data


def parse_recipient(recipient):
    """age1... → 32 字节公钥"""
    hrp, data = bech32_decode(recipient.strip())
    if hrp != RECIPIENT_HRP or len(data) != 32:
        raise AgeError(tr('不是 age X25519 公钥(age1...)'))
    return data


def recipient_of(identity):
    return bech32_encode(RECIPIENT_HRP, x25519(parse_identity(identity), BASEPOINT))


def recipient_error(text):
    try:
        parse_recipient(text)
    except AgeError as e:
        return str(e)
    return None


# ============================= 加密与解密 =============================

def _b64(data):
    return base64.b64encode(data).decode().rstrip('=')


def _unb64(text):
    if '=' in text or any(c.isspace() for c in text):
        raise AgeError(tr('头部 base64 不规范'))
    data = base64.b64decode(text + '=' * (-len(text) % 4))
    if _b64(data) != text:
        raise AgeError(tr('头部 base64 不规范'))
    return data


def _payload_nonce(counter, last):
    return counter.to_bytes(11, 'big') + (b'\x01' if last else b'\x00')


def encrypt(plaintext, recipients, armor=True):
    """用一个或多个 X25519 公钥加密, 默认返回 ASCII armor 文本(str), armor=False 时返回 bytes"""
    if not recipients:
        raise AgeError(tr('至少需要一个公钥'))
    file_key = os.urandom(16)
    header = INTRO
    for recipient in recipients:
        public = parse_recipient(recipient)
        ephemeral = os.urandom(32)
        share = x25519(ephemeral, BASEPOINT)
        shared = x25519(ephemeral, public)
        if shared == b'\x00' * 32:
            raise AgeError(tr('无效的公钥'))
        wrap_key = hkdf(shared, share + public, X25519_LABEL)
        body = aead_encrypt(wrap_key, b'\x00' * 12, file_key)
        header += f"-> X25519 {_b64(share)}\n{_b64(body)}\n".encode()
    header += b"---"
    mac = hmac.new(hkdf(file_key, b'', b"header"), header, hashlib.sha256).digest()
    header += f" {_b64(mac)}\n".encode()

    nonce = os.urandom(16)
    payload_key = hkdf(file_key, nonce, b"payload")
    chunks = [plaintext[i:i + CHUNK_SIZE] for i in range(0, len(plaintext), CHUNK_SIZE)] or [b'']
    payload = nonce + b''.join(aead_encrypt(payload_key, _payload_nonce(i, i == len(chunks) - 1), chunk)
                               for i, chunk in enumerate(chunks))
    data = header + payload
    return armor_encode(data) if armor else data


def armor_encode(data):
    encoded = base64.b64encode(data).decode()
    lines = [encoded[i:i + 64] for i in range(0, len(encoded), 64)]
    return "\n".join([ARMOR_BEGIN, *lines, ARMOR_END]) + "\n"


def armor_decode(text):
    lines = text.strip().split("\n")
    if lines[0] != ARMOR_BEGIN or lines[-1] != ARMOR_END:
        raise AgeError(tr('不是 age armor 格式'))
    body = lines[1:-1]
    if any(len(line) != 64 for line in body[:-1]) or (body and not 0 < len(body[-1]) <= 64):
        raise AgeError(tr('armor 行长度不正确'))
    return base64.b64decode("".join(body), validate=True)


def decrypt(data, identity):
    """解密 age 文件(binary 或 ASCII armor), 返回明文 bytes"""
    if isinstance(data, str):
        data = data.encode()
    if data.lstrip().startswith(ARMOR_BEGIN.encode()):
        data = armor_decode(data.decode())
    secret = parse_identity(identity)
    our_public = x25519(secret, BASEPOINT)
    end = data.find(b"\n---")
    if not data.startswith(INTRO) or end < 0:
        raise AgeError(tr('不是 age 文件'))
    line_end = data.index(b"\n", end + 1)
    header_lines = data[len(INTRO):end + 1].decode().split("\n")[:-1]
    mac_line = data[end + 1:line_end].decode()
    payload = data[line_end + 1:]

    file_key = None
    index = 0
    while index < len(header_lines):
        args = header_lines[index].split(" ")
        body = header_lines[index + 1] if index + 1 < len(header_lines) else ''
        index += 2
        if args[:2] != ["->", "X25519"] or len(args) != 3 or file_key is not None:
            continue
        share = _unb64(args[2])
        if len(share) != 32:
            raise AgeError(tr('X25519 share 长度错误'))
        shared = x25519(secret, share)
        if shared == b'\x00' * 32:
            raise AgeError(tr('无效的 X25519 share'))
        wrap_key = hkdf(shared, share + our_public, X25519_LABEL)
        try:
            file_key = aead_decrypt(wrap_key, b'\x00' * 12, _unb64(body))
        except AgeError:
            continue
    if file_key is None:
        raise AgeError(tr('没有与这个私钥匹配的接收者'))
    mac = hmac.new(hkdf(file_key, b'', b"header"), data[:end + 4], hashlib.sha256).digest()
    if not hmac.compare_digest(_unb64(mac_line[4:]), mac):
        raise AgeError(tr('头部校验失败'))

    nonce, stream = payload[:16], payload[16:]
    payload_key = hkdf(file_key, nonce, b"payload")
    size = CHUNK_SIZE + 16
    chunks = [stream[i:i + size] for i in range(0, len(stream), size)]
    if not chunks:
        raise AgeError(tr('缺少数据'))
    return b''.join(aead_decrypt(payload_key, _payload_nonce(i, i == len(chunks) - 1), chunk)
                    for i, chunk in enumerate(chunks))
