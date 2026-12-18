"""运行状态采集: 系统负载/内存/开机时间、mihomo 进程(内存、运行时长)、外部控制器的流量统计

/proc 的读取都可以指定根目录(测试时换成临时目录); 读取失败时返回 None, 不抛异常。
"""

from __future__ import annotations

import json
import os
import socket
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import DownloadError
from . import net

PROC = Path("/proc")


@dataclass
class SystemStats:
    hostname: str
    load1: float
    cpus: int
    mem_total: int        # 字节
    mem_available: int    # 字节
    uptime: float         # 秒

    @property
    def mem_used(self):
        return self.mem_total - self.mem_available

    @property
    def mem_fraction(self):
        return self.mem_used / self.mem_total if self.mem_total else 0.0

    @property
    def load_fraction(self):
        return min(self.load1 / self.cpus, 1.0) if self.cpus else 0.0


@dataclass
class ProcessStats:
    pid: int
    rss: int              # 字节
    uptime: float         # 秒


def _read(path):
    try:
        return Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return None


def system_stats(proc=PROC):
    """系统负载、内存和开机时长; 无法读取 /proc 时返回 None"""
    loadavg, meminfo, uptime = _read(proc / "loadavg"), _read(proc / "meminfo"), _read(proc / "uptime")
    if not (loadavg and meminfo and uptime):
        return None
    memory = {}
    for line in meminfo.splitlines():
        key, _, value = line.partition(':')
        parts = value.split()
        if parts and parts[0].isdigit():
            memory[key.strip()] = int(parts[0]) * 1024
    try:
        load1 = float(loadavg.split()[0])
        seconds = float(uptime.split()[0])
    except (IndexError, ValueError):
        return None
    total = memory.get('MemTotal', 0)
    available = memory.get('MemAvailable', memory.get('MemFree', 0))
    return SystemStats(socket.gethostname(), load1, os.cpu_count() or 1, total, available, seconds)


def find_process(name="mihomo", proc=PROC):
    """进程名为 name 的第一个进程的 PID(systemd 和 Docker 部署都能找到), 没有返回 None"""
    try:
        entries = sorted((int(entry.name) for entry in proc.iterdir() if entry.name.isdigit()))
    except OSError:
        return None
    for pid in entries:
        if (_read(proc / str(pid) / "comm") or '').strip() == name:
            return pid
    return None


def process_stats(pid, proc=PROC, clock_ticks=None):
    """进程的常驻内存和运行时长; 进程不存在时返回 None"""
    status, stat, uptime = (_read(proc / str(pid) / "status"), _read(proc / str(pid) / "stat"),
                            _read(proc / "uptime"))
    if not (status and stat and uptime):
        return None
    rss = 0
    for line in status.splitlines():
        if line.startswith('VmRSS:'):
            parts = line.split()
            rss = int(parts[1]) * 1024 if len(parts) > 1 and parts[1].isdigit() else 0
    try:
        # 进程名可能包含空格, 从最后一个 ')' 之后开始数字段; starttime 是第 22 个字段
        fields = stat.rsplit(')', 1)[1].split()
        start_ticks = int(fields[19])
        ticks = clock_ticks or os.sysconf('SC_CLK_TCK')
        running = float(uptime.split()[0]) - start_ticks / ticks
    except (IndexError, ValueError, OSError):
        return None
    return ProcessStats(pid, rss, max(running, 0.0))


def mihomo_stats(proc=PROC):
    pid = find_process("mihomo", proc)
    return process_stats(pid, proc) if pid else None


# ============================= 外部控制器 =============================

@dataclass
class TrafficTotals:
    upload: int           # 累计上传字节
    download: int         # 累计下载字节
    connections: int      # 当前连接数


def traffic_totals(endpoint, request=None, timeout=3):
    """通过外部控制器 GET /connections 读取累计流量和连接数; 失败时返回 None

    Args:
        endpoint: (http://host:port, secret), 见 system.apply.controller_endpoint
    """
    request = request or net.http_request
    base, secret = endpoint
    headers = {'Authorization': f"Bearer {secret}"} if secret else {}
    try:
        data = json.loads(request('GET', f"{base}/connections", None, headers, timeout))
    except (DownloadError, ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    return TrafficTotals(int(data.get('uploadTotal') or 0), int(data.get('downloadTotal') or 0),
                         len(data.get('connections') or []))


class TrafficMeter:
    """把两次累计流量之差换算成速率(字节/秒), 并保留最近的速率序列(画趋势图用)"""

    def __init__(self, history=60):
        self.history = history
        self.last = None
        self.last_time = None
        self.up_rates = []
        self.down_rates = []
        self.connections = 0

    def update(self, totals, now):
        """记录一次读数, 返回 (上传速率, 下载速率); 第一次读数或计数器重置时返回 (0, 0)"""
        up = down = 0.0
        if totals is None:
            self.last = None
            return up, down
        if self.last is not None and now > self.last_time:
            elapsed = now - self.last_time
            if totals.upload >= self.last.upload and totals.download >= self.last.download:
                up = (totals.upload - self.last.upload) / elapsed
                down = (totals.download - self.last.download) / elapsed
        self.last, self.last_time = totals, now
        self.connections = totals.connections
        self.up_rates = (self.up_rates + [up])[-self.history:]
        self.down_rates = (self.down_rates + [down])[-self.history:]
        return up, down
