"""本机信息: root 权限、CPU 架构、已占用端口、公网 IP、依赖命令"""

from __future__ import annotations

from mscript.i18n import tr

import ipaddress
import os
import platform
import random
import socket
import struct
from pathlib import Path

from ..core.errors import DownloadError, UnsupportedArchError
from ..core.subscription import is_lan
from . import net
from .runner import DEFAULT_RUNNER

# acme.sh 需要 curl 和 socat(standalone 模式); 自签证书和 acme.sh 需要 openssl
REQUIRED_COMMANDS = ("curl", "openssl", "socat")

# uname -m → (mihomo 发布包中的架构名, 是否区分 x86-64 指令集等级)
ARCH_MAP = {
    "x86_64": ("amd64", True),
    "aarch64": ("arm64", False),
    "armv7l": ("armv7", False),
    "armv6l": ("armv6", False),
}

RANDOM_PORT_RANGE = (20000, 60000)

NET_CLASS = Path("/sys/class/net")
SIOCGIFADDR = 0x8915        # 查询网卡 IPv4 地址的 ioctl
VIRTUAL_BRIDGES = ('docker', 'br-', 'veth', 'virbr', 'cni', 'flannel', 'lxcbr', 'lxdbr', 'podman')

PUBLIC_IP_SERVICES = (
    "https://ifconfig.me/ip",
    "https://icanhazip.com",
    "https://api.ipify.org",
)


def interfaces(root=NET_CLASS):
    """本机的网卡: [(名称, IPv4 地址, 是否为物理网卡)], 不含没有地址的、回环和 TUN"""
    import fcntl
    result = []
    for _, name in socket.if_nameindex():
        if name == 'lo' or (root / name / "tun_flags").exists():
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                reply = fcntl.ioctl(sock.fileno(), SIOCGIFADDR, struct.pack('256s', name.encode()[:15]))
            except OSError:
                continue
        result.append((name, socket.inet_ntoa(reply[20:24]), (root / name / "device").exists()))
    return result


def lan_address(cards=None):
    """这台机器在局域网里的 IPv4 地址, 没有时返回 None; 优先用物理网卡, 不用容器和虚拟机内部的网桥

    Args:
        cards: interfaces() 的结果, 不给出时读取本机
    """
    usable = [(not physical, index, address) for index, (name, address, physical) in enumerate(interfaces() if cards is None else cards)
              if is_lan(address) and not name.startswith(VIRTUAL_BRIDGES)]
    return min(usable)[2] if usable else None


def is_root():
    """当前进程是否为 root"""
    return os.geteuid() == 0


def missing_commands(commands=REQUIRED_COMMANDS, runner=DEFAULT_RUNNER):
    """缺少的依赖命令"""
    return [cmd for cmd in commands if not runner.which(cmd)]


def detect_architecture(machine=None, cpuinfo=None):
    """检测 CPU 架构和 x86-64 指令集等级

    Args:
        machine: uname -m 的输出, 默认读取本机
        cpuinfo: /proc/cpuinfo 的内容, 默认读取本机
    Returns:
        tuple: (发布包架构名, 指令集等级 'v1'/'v2'/'v3')
    Raises:
        UnsupportedArchError
    """
    machine = machine or platform.machine()
    if machine not in ARCH_MAP:
        raise UnsupportedArchError(tr('不支持的架构: {machine}').format(machine=machine))
    bin_arch, has_levels = ARCH_MAP[machine]

    level = "v1"
    if has_levels:
        if cpuinfo is None:
            try:
                cpuinfo = Path("/proc/cpuinfo").read_text(encoding='utf-8', errors='replace')
            except OSError:
                cpuinfo = ""
        flags_line = next((line for line in cpuinfo.splitlines() if "flags" in line), "")
        if "avx2" in flags_line:
            level = "v3"
        elif "avx" in flags_line:
            level = "v2"
    return bin_arch, level


def used_ports(proc_net=Path("/proc/net")):
    """读取 /proc/net 下已占用的本地端口(TCP/UDP, 含 IPv6)"""
    used = set()
    for name in ("tcp", "tcp6", "udp", "udp6"):
        try:
            with open(Path(proc_net) / name, "r", encoding='utf-8', errors='replace') as f:
                next(f, None)  # 跳过表头
                for line in f:
                    fields = line.split()
                    # 第 2 列为本地地址, 格式 IP:端口(十六进制)
                    if len(fields) > 1 and ":" in fields[1]:
                        try:
                            used.add(int(fields[1].rsplit(":", 1)[1], 16))
                        except ValueError:
                            continue
        except OSError:
            continue
    return used


def random_free_port(used=(), rng=random):
    """在 20000-60000 中选一个不在 used 里的端口"""
    used = set(used)
    low, high = RANDOM_PORT_RANGE
    if len(used.intersection(range(low, high + 1))) > high - low:
        raise ValueError(tr('没有可用的随机端口'))
    while True:
        port = rng.randint(low, high)
        if port not in used:
            return port


def get_public_ip(timeout=5, services=PUBLIC_IP_SERVICES, fetch=None):
    """获取公网 IP, 全部失败时返回 None

    Args:
        fetch: 获取文本的函数 fetch(url, timeout), 默认使用 net.http_get_text
    """
    fetch = fetch or net.http_get_text
    for url in services:
        try:
            text = fetch(url, timeout=timeout).strip()
            ipaddress.ip_address(text)
            return text
        except (DownloadError, ValueError):
            continue
    return None
