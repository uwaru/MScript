"""运行数据: 外部控制器的连接和代理组(只读)、服务器状态、日志中的报错, 以及它们最近的历史

LiveHub 由整个界面共用: 在工作线程中定时读取, 切换页面时历史不会丢失。
对外部控制器只发送 GET 请求; 读取失败时返回 None, 不抛异常。
"""

from __future__ import annotations

from mscript.i18n import tr

import json
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from ..core.errors import CommandError, DownloadError
from ..system import net, service, stats
from . import events as event_log
from .hostinfo import HostMeter, HostReading, owned_ports, tcp_clients


def _get(ctx, path, timeout=3):
    endpoint = ctx.controller()
    if not endpoint:
        return None
    base, secret = endpoint
    headers = {'Authorization': f"Bearer {secret}"} if secret else {}
    request = ctx.http_request or net.http_request
    try:
        data = json.loads(request('GET', f"{base}{path}", None, headers, timeout))
    except (DownloadError, ValueError, TypeError, OSError):
        return None
    return data if isinstance(data, dict) else None


# ============================= 连接 =============================

@dataclass
class Connection:
    id: str
    host: str             # 目标(域名或 IP):端口
    network: str          # tcp / udp
    inbound: str          # 入站节点名称
    rule: str             # 匹配的规则
    chains: list          # 出站链路(从最终代理到规则指定的出站)
    upload: int
    download: int
    start: str
    up_rate: float = 0.0
    down_rate: float = 0.0
    source: str = ''      # 来源 IP

    @property
    def outbound(self):
        """规则指定的出站(链路的最后一项)"""
        return self.chains[-1] if self.chains else "DIRECT"

    @property
    def route(self):
        return " → ".join(reversed(self.chains)) if self.chains else "DIRECT"

    @property
    def site(self):
        """目标(不含端口)"""
        host, _, port = self.host.rpartition(':')
        return host if host and port.isdigit() else self.host


def parse_connection(item, index=0):
    meta = item.get('metadata') or {}
    host = meta.get('host') or meta.get('destinationIP') or meta.get('sniffHost') or '?'
    port = meta.get('destinationPort')
    rule = str(item.get('rule') or '')
    if item.get('rulePayload'):
        rule += f"({item['rulePayload']})"
    return Connection(
        id=str(item.get('id') or index), host=f"{host}:{port}" if port else str(host),
        network=str(meta.get('network') or '').lower(), inbound=str(meta.get('inboundName') or ''),
        rule=rule, chains=[str(c) for c in item.get('chains') or []],
        upload=int(item.get('upload') or 0), download=int(item.get('download') or 0), start=str(item.get('start') or ''),
        source=str(meta.get('sourceIP') or ''))


@dataclass
class Snapshot:
    upload_total: int
    download_total: int
    connections: list = field(default_factory=list)

    def by_inbound(self):
        """节点名称 → (连接数, 下载速率, 上传速率)"""
        return _group(self.connections, lambda c: c.inbound)

    def by_outbound(self):
        return _group(self.connections, lambda c: c.outbound)

    def by_pair(self):
        """(节点, 出站) → (连接数, 下载速率, 上传速率)"""
        return _group(self.connections, lambda c: (c.inbound, c.outbound))

    def by_site(self, inbound=None):
        """访问的目标, 按速率从高到低: [SiteUsage]"""
        sites = {}
        for conn in self.connections:
            if inbound is not None and conn.inbound != inbound:
                continue
            usage = sites.setdefault((conn.site, conn.outbound), SiteUsage(conn.site, conn.outbound))
            usage.count += 1
            usage.down += conn.down_rate
            usage.up += conn.up_rate
            usage.total += conn.download + conn.upload
            usage.inbounds.add(conn.inbound)
            usage.rule = conn.rule
        return sorted(sites.values(), key=lambda usage: (-(usage.down + usage.up), -usage.total))

    def sources(self, *inbounds):
        """正在使用的来源 IP: {来源: (连接数, 下载速率, 上传速率)}; 给出节点名称时只统计它们的连接"""
        return _group([conn for conn in self.connections
                       if conn.source and (not inbounds or conn.inbound in inbounds)], lambda c: c.source)


@dataclass
class SiteUsage:
    site: str
    outbound: str
    count: int = 0
    down: float = 0.0
    up: float = 0.0
    total: int = 0
    rule: str = ''
    inbounds: set = field(default_factory=set)


def _group(connections, key):
    result = {}
    for conn in connections:
        count, down, up = result.get(key(conn), (0, 0.0, 0.0))
        result[key(conn)] = (count + 1, down + conn.down_rate, up + conn.up_rate)
    return result


class LiveTracker:
    """定期读取 /connections, 用两次读数之差计算每个连接的速率"""

    def __init__(self):
        self.previous = {}
        self.previous_time = None

    def fetch(self, ctx):
        data = _get(ctx, "/connections")
        if data is None:
            self.previous, self.previous_time = {}, None
            return None
        now = time.monotonic()
        connections = [parse_connection(item, index) for index, item in enumerate(data.get('connections') or [])
                       if isinstance(item, dict)]
        elapsed = (now - self.previous_time) if self.previous_time else 0
        current = {}
        for conn in connections:
            last = self.previous.get(conn.id)
            if last and elapsed > 0:
                conn.up_rate = max(conn.upload - last[0], 0) / elapsed
                conn.down_rate = max(conn.download - last[1], 0) / elapsed
            current[conn.id] = (conn.upload, conn.download)
        self.previous, self.previous_time = current, now
        return Snapshot(int(data.get('uploadTotal') or 0), int(data.get('downloadTotal') or 0), connections)


# ============================= 代理组 =============================

@dataclass
class ProxyState:
    """
    Attributes:
        now: 代理组当前选择的成员, 单个代理为 None
        delay: 最近一次测速的延迟(毫秒); 0 表示测速失败, None 表示没有测过
    """
    name: str
    type: str = ''
    now: Optional[str] = None
    members: list = field(default_factory=list)
    delay: Optional[int] = None


def proxy_states(ctx):
    """名称 → ProxyState; 无法读取时返回 None"""
    data = _get(ctx, "/proxies")
    if data is None:
        return None
    result = {}
    for name, item in (data.get('proxies') or {}).items():
        if not isinstance(item, dict):
            continue
        history = item.get('history') or []
        last = history[-1] if history and isinstance(history[-1], dict) else {}
        result[name] = ProxyState(name, str(item.get('type') or ''), item.get('now') or None,
                                  [str(member) for member in item.get('all') or []], last.get('delay'))
    return result


def final_member(states, name):
    """沿着代理组的当前选择找到最终使用的代理名称"""
    seen = set()
    while name in states and states[name].now and name not in seen:
        seen.add(name)
        name = states[name].now
    return name


def group_states(ctx):
    """代理组 → (当前选择, 当前选择最近一次延迟毫秒或 None); 无法读取时返回 None"""
    states = proxy_states(ctx)
    if states is None:
        return None
    return {name: (state.now, (states[state.now].delay or None) if state.now in states else None)
            for name, state in states.items() if state.now}


# ============================= 采集中心 =============================

INTERVAL = 2.0          # 读取间隔(秒)
HISTORY = 300           # 保留的读数个数
GROUPS_EVERY = 5        # 每几次读数更新一次代理组
LOGS_EVERY = 10         # 每几次读数更新一次日志
LOG_LINES = 400


@dataclass
class Sample:
    """一次读数中用于画图的数值(字节/秒)"""
    moment: datetime
    down: float = 0.0
    up: float = 0.0
    outs: dict = field(default_factory=dict)        # 出站 → 下载速率
    nodes: dict = field(default_factory=dict)       # 节点 → 下载 + 上传速率
    cpu: Optional[float] = None
    memory: Optional[float] = None


@dataclass
class Reading:
    """一次读取的原始结果; proxies 和 logs 不是每次都读, 没有读时为 None"""
    moment: datetime
    clock: float
    method: Optional[str] = None
    running: bool = False
    system: Optional[stats.SystemStats] = None
    process: Optional[stats.ProcessStats] = None
    host: HostReading = field(default_factory=HostReading)
    endpoint: bool = False
    snapshot: Optional[Snapshot] = None
    ports: Optional[set] = None
    proxies: Optional[dict] = None
    logs: Optional[list] = None
    clients: Optional[dict] = None


def recent_log_command(method, count=LOG_LINES):
    """读取最近日志的命令"""
    if method == 'docker':
        return ["docker", "logs", "--tail", str(count), "mihomo"]
    return ["journalctl", "-u", "mihomo", "-n", str(count), "--no-pager", "-o", "cat"]


class LiveHub:
    """定时读取运行数据并保留最近的历史

    read() 在工作线程中调用, 只读取不修改界面用到的数据; accept() 在界面线程中把结果并入。
    状态 state: 'off' 没有开启外部控制器 / 'down' 开启了但连不上 / 'ok'。
    """

    def __init__(self, ctx):
        self.ctx = ctx
        self.tracker = LiveTracker()
        self.host_meter = HostMeter(ctx.proc, self._disk_path())
        self.traffic = stats.TrafficMeter(history=HISTORY)
        self.samples = deque(maxlen=HISTORY)
        self.reading = None
        self.state = 'off'
        self.count = 0
        self.pid = None
        self.proxies = {}
        self.log_events = []
        self.live_events = deque(maxlen=60)
        self.known_sources = None
        self.peak = (0.0, None)
        self.nodes_changed = None

    def _disk_path(self):
        path = self.ctx.paths.config_dir
        while not path.exists() and path != path.parent:
            path = path.parent
        return path

    # ============================= 读取(工作线程) =============================

    def read(self):
        ctx, turn = self.ctx, self.count
        self.count += 1
        reading = Reading(datetime.now().astimezone(), time.monotonic())
        reading.method = ctx.deployment()
        reading.running = service.is_running(reading.method, ctx.runner) if reading.method else False
        reading.system = stats.system_stats(ctx.proc)
        if reading.running:
            if not self.pid or not stats.process_stats(self.pid, ctx.proc):
                self.pid = stats.find_process("mihomo", ctx.proc)
            reading.process = stats.process_stats(self.pid, ctx.proc) if self.pid else None
        reading.host = self.host_meter.read(self.pid if reading.process else None, reading.clock)
        reading.endpoint = ctx.controller() is not None
        if reading.endpoint and reading.running:
            reading.snapshot = self.tracker.fetch(ctx)
            if turn % GROUPS_EVERY == 0:
                reading.proxies = proxy_states(ctx)
        # 优先使用 mihomo 进程自己监听的端口: 被别的程序占用的端口不算在监听
        reading.ports = owned_ports(self.pid, ctx.proc) if reading.process else None
        if reading.ports is None:
            try:
                reading.ports = set(ctx.local_ports())
            except Exception:
                reading.ports = None
        if reading.snapshot is None and reading.ports:
            reading.clients = tcp_clients(reading.ports, ctx.proc)
        if reading.method and turn % LOGS_EVERY == 0:
            reading.logs = self.read_logs(reading.method)
        return reading

    def read_logs(self, method):
        try:
            result = self.ctx.runner.run(recent_log_command(method), timeout=10, merge_stderr=True)
        except CommandError:
            return None
        return result.stdout.splitlines()

    # ============================= 并入(界面线程) =============================

    def forget_ports(self):
        """节点有变化: 在这之前读到的监听端口不能说明新节点有没有在监听, 等下一次读取"""
        self.nodes_changed = datetime.now().astimezone()
        if self.reading is not None:
            self.reading.ports = None

    def accept(self, reading):
        previous, self.reading = self.reading, reading
        if self.nodes_changed is not None and reading.moment < self.nodes_changed:
            reading.ports = None
        snapshot = reading.snapshot
        self.state = 'ok' if snapshot else ('down' if reading.endpoint else 'off')
        if snapshot:
            totals = stats.TrafficTotals(snapshot.upload_total, snapshot.download_total, len(snapshot.connections))
            up, down = self.traffic.update(totals, reading.clock)
        else:
            self.traffic.update(None, reading.clock)
            down, up = reading.host.nic_down or 0.0, reading.host.nic_up or 0.0
        sample = Sample(reading.moment, down, up, cpu=reading.host.cpu,
                        memory=reading.system.mem_fraction if reading.system else None)
        if snapshot:
            sample.outs = {name: rate for name, (_, rate, _) in snapshot.by_outbound().items()}
            sample.nodes = {name: rate + sent for name, (_, rate, sent) in snapshot.by_inbound().items()}
        self.samples.append(sample)
        if down > self.peak[0]:
            self.peak = (down, reading.moment)
        if reading.proxies is not None:
            self._note_switches(reading)
            self.proxies = reading.proxies
        if reading.logs is not None:
            self.log_events = event_log.digest(reading.logs)
        self._note_sources(reading)
        self._note_service(previous, reading)

    def _note(self, moment, level, title, advice='', query=''):
        self.live_events.appendleft(event_log.Event(moment, level, title, advice, query=query))

    def _note_switches(self, reading):
        """代理组换了成员"""
        for name, state in reading.proxies.items():
            last = self.proxies.get(name)
            if last and last.now and state.now and last.now != state.now and name != 'GLOBAL':
                member = reading.proxies.get(state.now)
                delay = f" ({member.delay} ms)" if member and member.delay else ""
                self._note(reading.moment, 'info', tr('{group} 换到了 {member}').format(group=name, member=state.now) + delay,
                           query=name)

    def _note_sources(self, reading):
        """节点上出现了之前没有见过的来源"""
        if reading.snapshot is None:
            return
        current = {(conn.inbound, conn.source) for conn in reading.snapshot.connections if conn.source}
        if self.known_sources is None:
            self.known_sources = current
            return
        for inbound, source in sorted(current - self.known_sources):
            self._note(reading.moment, 'ok', tr('{name} 有新设备连上: {source}').format(name=inbound or tr('其它入站'), source=source),
                       query=source)
        self.known_sources |= current

    def _note_service(self, previous, reading):
        if previous is None or previous.method != reading.method:
            return
        if previous.running and not reading.running:
            self._note(reading.moment, 'bad', tr('mihomo 停止运行了'), tr('在「服务」里重启, 或看日志找原因'))
        elif reading.running and not previous.running:
            self._note(reading.moment, 'ok', tr('mihomo 开始运行'))

    # ============================= 取用 =============================

    @property
    def snapshot(self):
        return self.reading.snapshot if self.reading else None

    @property
    def running(self):
        return bool(self.reading and self.reading.running)

    def events(self):
        """日志和运行中观察到的动静, 新的在前"""
        return sorted([*self.log_events, *self.live_events], key=lambda event: event.moment, reverse=True)

    def problems(self, window=event_log.WINDOW):
        """最近一段时间内的警告和错误"""
        return event_log.recent(self.events(), window=window)

    def average(self, minutes=1):
        """最近几分钟的平均下载速率"""
        limit = datetime.now().astimezone() - timedelta(minutes=minutes)
        rates = [sample.down for sample in self.samples if sample.moment >= limit]
        return sum(rates) / len(rates) if rates else 0.0
