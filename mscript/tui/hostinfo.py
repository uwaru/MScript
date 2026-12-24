"""服务器的补充信息: CPU 占用、磁盘、网卡流量、系统名称, 以及 mihomo 进程的 CPU 占用和各端口的在线来源

只读取 /proc 等文件; 读取失败的项为 None。占用率和速率由两次读数之差计算, 第一次读数时为 None。
"""

from __future__ import annotations

import ipaddress
import os
import platform
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PROC = Path("/proc")
OS_RELEASE = Path("/etc/os-release")
ESTABLISHED, LISTEN = "01", "0A"    # /proc/net/tcp 中的状态: 已建立的连接、监听中


@dataclass
class HostReading:
    """
    Attributes:
        cpu: 全部核心的平均占用率(0 到 1)
        process_cpu: mihomo 进程占用, 1.0 表示占满一个核心
        nic_down / nic_up: 默认网卡的收发速率(字节/秒)
        nic_received / nic_sent: 开机以来默认网卡的收发总量(字节)
    """
    cpu: Optional[float] = None
    process_cpu: Optional[float] = None
    disk_total: Optional[int] = None
    disk_free: Optional[int] = None
    nic: Optional[str] = None
    nic_down: Optional[float] = None
    nic_up: Optional[float] = None
    nic_received: Optional[int] = None
    nic_sent: Optional[int] = None


def _read(path):
    try:
        return Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return None


def cpu_times(proc=PROC):
    """(忙碌, 总计) 的累计时间片"""
    text = _read(Path(proc) / "stat")
    fields = text.splitlines()[0].split()[1:] if text else []
    try:
        values = [int(field) for field in fields]
    except ValueError:
        return None
    if len(values) < 4:
        return None
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    total = sum(values[:8])
    return total - idle, total


def process_time(pid, proc=PROC):
    """进程累计使用的 CPU 秒数"""
    text = _read(Path(proc) / str(pid) / "stat") if pid else None
    if not text:
        return None
    try:
        fields = text.rsplit(')', 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf('SC_CLK_TCK')
    except (IndexError, ValueError, OSError):
        return None


def interface_bytes(proc=PROC):
    """{网卡: (接收字节, 发送字节)}, 不含回环"""
    result = {}
    for line in (_read(Path(proc) / "net" / "dev") or "").splitlines()[2:]:
        name, _, values = line.partition(':')
        fields = values.split()
        if name.strip() != 'lo' and len(fields) >= 9 and fields[0].isdigit() and fields[8].isdigit():
            result[name.strip()] = (int(fields[0]), int(fields[8]))
    return result


def default_interface(proc=PROC):
    """默认路由使用的网卡; 没有默认路由时返回 None"""
    for line in (_read(Path(proc) / "net" / "route") or "").splitlines()[1:]:
        fields = line.split()
        if len(fields) > 1 and fields[1] == "00000000":
            return fields[0]
    return None


def os_name(path=OS_RELEASE):
    """系统名称, 如 'Ubuntu 22.04.5 LTS'"""
    for line in (_read(path) or "").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.partition('=')[2].strip().strip('"')
    return platform.system()


def _address(text):
    """/proc/net/tcp 中的十六进制地址 → 文本地址"""
    raw = bytes.fromhex(text)
    data = b"".join(raw[index:index + 4][::-1] for index in range(0, len(raw), 4))
    address = ipaddress.ip_address(data)
    mapped = getattr(address, 'ipv4_mapped', None)
    return str(mapped or address)


def tcp_clients(ports, proc=PROC):
    """连接到本机这些端口的来源: {端口: {来源 IP: 连接数}}"""
    ports, result = set(ports), {}
    for name in ("tcp", "tcp6"):
        for line in (_read(Path(proc) / "net" / name) or "").splitlines()[1:]:
            fields = line.split()
            if len(fields) < 4 or fields[3] != ESTABLISHED:
                continue
            try:
                port = int(fields[1].rpartition(':')[2], 16)
                if port not in ports:
                    continue
                source = _address(fields[2].rpartition(':')[0])
            except ValueError:
                continue
            clients = result.setdefault(port, {})
            clients[source] = clients.get(source, 0) + 1
    return result


class HostMeter:
    """把累计值换算成占用率和速率"""

    def __init__(self, proc=PROC, disk_path="/"):
        self.proc = proc
        self.disk_path = disk_path
        self.last_cpu = self.last_process = self.last_nic = None

    def read(self, pid=None, now=None):
        now = time.monotonic() if now is None else now
        reading = HostReading()
        cpu = cpu_times(self.proc)
        if cpu and self.last_cpu and cpu[1] > self.last_cpu[1]:
            reading.cpu = min(max((cpu[0] - self.last_cpu[0]) / (cpu[1] - self.last_cpu[1]), 0.0), 1.0)
        self.last_cpu = cpu
        used = process_time(pid, self.proc)
        if used is not None and self.last_process and self.last_process[0] == pid and now > self.last_process[2]:
            reading.process_cpu = max(used - self.last_process[1], 0.0) / (now - self.last_process[2])
        self.last_process = (pid, used, now) if used is not None else None
        try:
            usage = shutil.disk_usage(self.disk_path)
            reading.disk_total, reading.disk_free = usage.total, usage.free
        except OSError:
            pass
        self._read_interface(reading, now)
        return reading

    def _read_interface(self, reading, now):
        counters = interface_bytes(self.proc)
        name = default_interface(self.proc)
        if name not in counters:
            name = max(counters, key=lambda key: sum(counters[key]), default=None)
        if name is None:
            self.last_nic = None
            return
        received, sent = counters[name]
        reading.nic, reading.nic_received, reading.nic_sent = name, received, sent
        last = self.last_nic
        if last and last[0] == name and now > last[3] and received >= last[1] and sent >= last[2]:
            reading.nic_down = (received - last[1]) / (now - last[3])
            reading.nic_up = (sent - last[2]) / (now - last[3])
        self.last_nic = (name, received, sent, now)


# ============================= 端口属于哪个进程 =============================

def _socket_ports(proc):
    """套接字编号 → 本地端口, 只包含监听中的 TCP 和没有连接到固定对端的 UDP"""
    result = {}
    for name in ("tcp", "tcp6", "udp", "udp6"):
        for line in (_read(Path(proc) / "net" / name) or "").splitlines()[1:]:
            fields = line.split()
            if len(fields) < 10 or (name.startswith("tcp") and fields[3] != LISTEN):
                continue
            try:
                result[fields[9]] = int(fields[1].rpartition(':')[2], 16)
            except ValueError:
                continue
    return result


def _sockets(pid, proc):
    """进程打开的套接字编号, 没有权限或进程不存在时返回 None"""
    folder, result = Path(proc) / str(pid) / "fd", set()
    try:
        entries = list(folder.iterdir())
    except OSError:
        return None
    for entry in entries:
        try:
            target = os.readlink(entry)
        except OSError:
            continue
        if target.startswith("socket:["):
            result.add(target[8:-1])
    return result


def owned_ports(pid, proc=PROC):
    """进程自己正在监听的端口; 无法读取时返回 None"""
    sockets = _sockets(pid, proc) if pid else None
    if not sockets:
        return None
    ports = _socket_ports(proc)
    return {ports[number] for number in sockets if number in ports}


def public_ports(proc=PROC):
    """外面能访问到的监听端口(不含只监听回环地址的): [(端口, 'tcp' / 'udp')], 按端口排列"""
    found = set()
    for name in ("tcp", "tcp6", "udp", "udp6"):
        for line in (_read(Path(proc) / "net" / name) or "").splitlines()[1:]:
            fields = line.split()
            if len(fields) < 4 or (name.startswith("tcp") and fields[3] != LISTEN):
                continue
            host, _, port = fields[1].rpartition(':')
            _, _, peer = fields[2].rpartition(':')
            try:
                # 有固定对端的 UDP 是这台服务器主动发起的连接
                if ipaddress.ip_address(_address(host)).is_loopback or (name.startswith("udp") and int(peer, 16)):
                    continue
                found.add((int(port, 16), name[:3]))
            except ValueError:
                continue
    return sorted(found)


def port_owner(port, proc=PROC):
    """正在监听这个端口的进程: (PID, 名称), 找不到时返回 None"""
    wanted = {number for number, value in _socket_ports(proc).items() if value == port}
    if not wanted:
        return None
    try:
        pids = sorted(int(entry.name) for entry in Path(proc).iterdir() if entry.name.isdigit())
    except OSError:
        return None
    for pid in pids:
        if wanted & (_sockets(pid, proc) or set()):
            return pid, (_read(Path(proc) / str(pid) / "comm") or "").strip() or str(pid)
    return None
