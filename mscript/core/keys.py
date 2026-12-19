"""解析 `mihomo generate ...` 和 MScriptKeypairRust 的输出

生成命令本身在 mscript.system.mihomo 中执行, 这里只做文本解析, 方便测试。
"""

from __future__ import annotations

from mscript.i18n import tr

from .errors import KeygenError

ECH_BEGIN = "-----BEGIN ECH KEYS-----"
ECH_END = "-----END ECH KEYS-----"


def _field(output, label, prefix=True):
    """取出 'Label: value' 行的值; prefix=False 时只要求行中包含 'Label:'"""
    for line in output.strip().split('\n'):
        if (line.startswith(f"{label}:") if prefix else f"{label}:" in line):
            return line.split(":", 1)[1].strip()
    return None


def parse_reality_keypair(output):
    """`generate reality-keypair` → (PrivateKey, PublicKey)"""
    private_key, public_key = _field(output, "PrivateKey"), _field(output, "PublicKey")
    if not private_key or not public_key:
        raise KeygenError(tr('无法解析密钥对'))
    return private_key, public_key


def parse_sudoku_keypair(output):
    """`generate sudoku-keypair` → (PrivateKey, PublicKey); 服务端保存公钥, 客户端使用私钥"""
    return parse_reality_keypair(output)


def parse_ech_keypair(output):
    """`generate ech-keypair <public_name>` → (服务端 PEM 私钥, 客户端 base64 config)"""
    config = None
    for line in output.splitlines():
        if line.startswith("Config:"):
            config = line.split(":", 1)[1].strip()
    start, stop = output.find(ECH_BEGIN), output.find(ECH_END)
    if not config or start < 0 or stop < start:
        raise KeygenError(tr('无法解析 ech-keypair 输出'))
    return output[start:stop + len(ECH_END)], config


def parse_vless_x25519(output):
    """`generate vless-x25519` → (PrivateKey(服务端), Password(客户端))"""
    private_key, password = _field(output, "PrivateKey", False), _field(output, "Password", False)
    if not private_key or not password:
        raise KeygenError(tr('无法解析 X25519 密钥对'))
    return private_key, password


def parse_vless_mlkem768(output):
    """`generate vless-mlkem768` → (Seed(服务端), Client(客户端))"""
    seed, client = _field(output, "Seed", False), _field(output, "Client", False)
    if not seed or not client:
        raise KeygenError(tr('无法解析 ML-KEM-768 密钥对'))
    return seed, client
