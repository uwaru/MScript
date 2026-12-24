"""服务管理: 运行状态、重启、实时日志、卸载"""

from __future__ import annotations

from mscript.i18n import tr

import re

from rich.cells import cell_len
from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Footer, Input, RichLog, Static
from textual.worker import get_current_worker

from ...core.describe import listener_ports
from ...core.errors import CommandError
from ...system import service, uninstall
from ..base import MScreen
from ..cells import BOLD
from ..dialogs import UninstallDialog
from ..events import LINE, digest, parse_moment
from ..panels import ActionPanel, EventsPanel
from ..reporter import LogReporter
from ..ruletext import describe_live
from ..theme import tone
from ..usage import HistoryChart
from ..visual import code_chip_text, human_bytes, human_duration, ink, pad
from ..widgets import header
from .common import back_to_dashboard, restart_service

METHOD_NAMES = {'systemd': 'systemd', 'docker': 'Docker'}

LEVEL_PATTERN = re.compile(r'level=(\w+)|\b(DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL)\b', re.IGNORECASE)
# 等级 → 语义色
LEVEL_TONES = {'debug': ('faint', False), 'info': ('info', False), 'warning': ('warn', True), 'error': ('bad', True),
               'fatal': ('bad', True)}
# mihomo 的连接日志: [TCP] 来源 --> 目标 match 规则 using 出站; (正则, 语义色, 加粗)
HIGHLIGHTS = (
    (re.compile(r'\[(TCP|UDP)\]'), 'info', True),
    (re.compile(r'-->'), 'faint', False),
    (re.compile(r'(?<=--> )[^\s]+'), 'heading', True),
    (re.compile(r'(?<=match )[^\s]+'), 'muted', False),
    (re.compile(r'(?<=using )[^\s]+'), 'ok', True),
    (re.compile(r'time="[^"]*"'), 'faint', False),
)


def level_style(level):
    name, bold = LEVEL_TONES.get(level, ('foreground', False))
    return f"{'bold ' if bold else ''}{tone(name)}"


# mihomo 的连接日志: [TCP] 来源(节点) --> 目标 match 规则 using 出站[成员]
CONNECTION = re.compile(r'\[(?P<network>TCP|UDP)\] (?P<source>\S+?)(?::\d+)?(?:\((?P<inbound>[^)]*)\))? --> (?P<host>\S+?)(?::\d+)? '
                        r'match (?P<rule>.+?) using (?P<out>[^\["]+?)(?:\[(?P<member>[^\]]*)\])?(?="|$)')
BUCKET = 5          # 活动统计每格的秒数
BUCKETS = 24


class LogStats:
    """日志统计: 最近 2 分钟每 5 秒的条数(按等级)、热门目标和出站"""

    def __init__(self):
        self.buckets = {}
        self.hosts = {}
        self.outbounds = {}

    def add(self, line, now):
        index = int(now // BUCKET)
        level = log_level(line) or 'info'
        counts = self.buckets.setdefault(index, {})
        counts[level] = counts.get(level, 0) + 1
        for old in [key for key in self.buckets if key < index - BUCKETS]:
            del self.buckets[old]
        match = CONNECTION.search(line)
        if match:
            host, outbound = match.group('host'), match.group('out')
            self.hosts[host] = self.hosts.get(host, 0) + 1
            self.outbounds[outbound] = self.outbounds.get(outbound, 0) + 1

    def series(self, now, levels):
        index = int(now // BUCKET)
        return [sum(self.buckets.get(i, {}).get(level, 0) for level in levels)
                for i in range(index - BUCKETS + 1, index + 1)]

    @staticmethod
    def top(counts, n=6):
        return sorted(counts.items(), key=lambda item: -item[1])[:n]


def log_level(line):
    match = LEVEL_PATTERN.search(line)
    if not match:
        return None
    level = (match.group(1) or match.group(2)).lower()
    return 'warning' if level.startswith('warn') else level


def log_line(line, query=''):
    """一行日志着色: 等级、连接方向、规则和出站; query 高亮筛选关键字"""
    text = Text(line, style=tone('foreground'))
    level = log_level(line)
    if level in ('warning', 'error', 'fatal'):
        text.stylize(level_style(level).replace('bold ', ''))
    for match in LEVEL_PATTERN.finditer(line):
        text.stylize(level_style(log_level(match.group(0)) or ''), match.start(), match.end())
    for pattern, name, bold in HIGHLIGHTS:
        for match in pattern.finditer(line):
            text.stylize(f"{'bold ' if bold else ''}{tone(name)}", match.start(), match.end())
    if query:
        text.highlight_words([query], style=f"bold {tone('on-signal')} on {tone('signal')}", case_sensitive=False)
    return text


def plain_line(line, query=''):
    """一行日志翻译成容易看懂的说法: 时刻、谁访问了什么、走了哪条线, 或者出了什么问题"""
    match = LINE.search(line)
    if not match:
        return log_line(line, query)
    moment, level, message = parse_moment(match.group('time')), log_level(line), match.group('message').replace('\\"', '"')
    text = Text(f"{moment:%H:%M:%S} " if moment else "", style=tone('faint'))
    symbol, name = {'warning': ("▲", 'warn'), 'error': ("✗", 'bad'), 'fatal': ("✗", 'bad')}.get(level, (" ", 'faint'))
    text.append(f"{symbol} ", style=f"bold {tone(name)}")
    found = CONNECTION.search(message)
    if found:
        out, member = found.group('out'), found.group('member')
        text.append(f"{found.group('source')} ", style=tone('muted'))
        text.append(tr('访问 '), style=tone('faint'))
        text.append(found.group('host'), style=f"bold {tone('info')}")
        text.append("  →  ", style=tone('faint'))
        text.append_text(code_chip_text(out))
        text.append(f" {out}" + (f" → {member}" if member else ""), style=tone('foreground'))
        text.append(f"   {describe_live(found.group('rule'))}", style=tone('faint'))
    elif level in ('warning', 'error', 'fatal'):
        event = next(iter(digest([line])), None)
        text.append(event.title if event else message, style=tone('heading'))
    else:
        text.append(message, style=tone('foreground'))
    if query:
        text.highlight_words([query], style=f"bold {tone('on-signal')} on {tone('signal')}", case_sensitive=False)
    return text


class ServicePanel(ActionPanel):
    """mihomo 的状态: 版本、运行时长、占用、端口、配置文件, 以及可以执行的操作"""

    def __init__(self, hub, paths, **kwargs):
        super().__init__(**kwargs)
        self.hub, self.paths, self.version, self.ports = hub, paths, None, []

    def show(self, version, ports):
        """ports: [(节点名称, 端口文字)]"""
        self.version, self.ports = version, ports
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        reading, width = self.hub.reading, canvas.width
        if reading is None:
            canvas.text(1, 0, tr('正在读取…'), colors.muted)
            return
        method, process = reading.method, reading.process
        x = canvas.text(1, 0, "mihomo", colors.heading, flags=BOLD) + 2
        state, tint = (tr('未部署'), colors.faint) if not method else (tr('运行中'), colors.ok) if reading.running else (tr('已停止'), colors.bad)
        canvas.text(x, 0, f"● {state}", tint, flags=BOLD)
        endpoint = self.hub.ctx.controller()
        usage = (f"{human_bytes(process.rss)}" + (f" · CPU {reading.host.process_cpu * 100:.0f}%" if reading.host.process_cpu is not None else ''))\
            if process else "—"
        rows = [(tr('已经运行'), human_duration(process.uptime) if process else "—", tr('崩溃后会自动重启, 开机会自动启动') if method == 'systemd' else ''),
                (tr('版本'), self.version or tr('未安装'), ''),
                (tr('运行方式'), METHOD_NAMES.get(method, "—"), tr('直接装在系统里') if method == 'systemd' else tr('在容器里运行') if method else ''),
                (tr('占用'), usage, ''),
                (tr('监听端口'), ", ".join(port for _, port in self.ports) or "—", ''),
                (tr('实时数据'), endpoint[0].partition('//')[2] if endpoint else tr('未开启'),
                 tr('只有本机能访问') if endpoint and '127.0.0.1' in endpoint[0] else ''),
                (tr('配置文件'), str(self.paths.config_file), '')]
        size = max(cell_len(label) for label, _, _ in rows) + 2
        for index, (label, value, note) in enumerate(rows):
            canvas.text(1, 2 + index, label, colors.faint)
            x = canvas.text(1 + size, 2 + index, value, colors.text, width=width - size - 2)
            canvas.text(x + 3, 2 + index, note, colors.faint, width=max(width - x - 4, 0))
        self._draw_actions(canvas, colors, 3 + len(rows))

    def _draw_actions(self, canvas, colors, row):
        snapshot = self.hub.snapshot
        count = len(snapshot.connections) if snapshot else 0
        canvas.text(1, row, tr('可以做的事'), colors.heading, flags=BOLD)
        actions = (("t", tr('重启服务'), tr('现在的 {n} 个连接会断开约 2 秒').format(n=count) if count else tr('大约 2 秒'), 'restart'),
                   ("l", tr('看日志'), tr('出了问题先看这里, 报错已经翻译成日常语言'), 'logs'),
                   ("o", tr('原始状态'), tr('系统给出的服务状态, 找人帮忙时有用'), 'output'),
                   ("u", tr('卸载'), tr('删除 mihomo 和配置, 会先让你确认删哪些'), 'uninstall'))
        size = max(cell_len(label) for _, label, _, _ in actions)
        for index, (key, label, note, action) in enumerate(actions):
            y = row + 2 + index * 2
            if y >= canvas.height:
                return
            self.key(canvas, colors, 1, y, key, label, action)
            canvas.text(8 + size, y, note, colors.muted, width=max(canvas.width - size - 9, 0))


class ServiceScreen(MScreen):
    SECTION = 'service'
    SUB_TITLE = tr('服务')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('t', 'restart', tr('重启服务')),
        Binding('l', 'logs', tr('日志')),
        Binding('o', 'output', tr('原始状态')),
        Binding('u', 'uninstall', tr('卸载')),
        Binding('r', 'refresh', tr('刷新'), show=False),
    ]
    GUIDE = (
        ('#service', tr('mihomo 的状态'), tr('它是真正干活的程序。这里能看到它跑了多久、占用多少、在听哪些端口。')),
        ('#history', tr('占用的变化'), tr('CPU、内存和流量最近几分钟的曲线, 用来判断服务器撑不撑得住。')),
    )

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield header()
        with Horizontal(id='service-main'):
            yield ServicePanel(self.app.hub, self.ctx.paths, id='service', classes='box')
            yield HistoryChart(self.app.hub, id='history', classes='box')
            with VerticalScroll(id='output-box'):
                yield Static(id='output', markup=False)
        yield Footer()

    def on_mount(self):
        self.query_one('#output-box').border_title = tr('系统给出的状态')
        self.query_one('#output-box').display = False
        self.live_update()
        self.action_refresh()

    def live_update(self):
        super().live_update()
        if self.is_mounted:
            app = self.app
            self.query_one('#service', ServicePanel).show(
                app.version, [(item.name, listener_ports(item.listener)) for item in app.setup.nodes])
            self.query_one('#history', HistoryChart).show()

    @work(thread=True, exclusive=True, group='service-status')
    def action_refresh(self):
        method = self.ctx.deployment()
        result = service.status(method, self.ctx.runner) if method else None
        output = result.output if result else tr('未检测到 mihomo 部署')
        self.app.call_from_thread(self._show, output)

    def _show(self, output):
        self.query_one('#output', Static).update(Text(output or tr('没有输出'), style=tone('foreground')))
        self.app.refresh_setup()

    def restyle(self):
        super().restyle()
        self.action_refresh()

    def action_output(self):
        """在右侧显示或收起系统给出的原始状态"""
        box = self.query_one('#output-box')
        box.display = not box.display
        self.query_one('#history').display = not box.display

    def action_restart(self):
        restart_service(self, self.ctx, on_done=self.action_refresh)

    def action_logs(self):
        self.app.action_section('logs')

    def action_uninstall(self):
        def load_plan():
            plan = uninstall.plan(self.ctx.paths, self.ctx.runner)
            self.app.call_from_thread(self.app.push_screen, UninstallDialog(plan),
                                      lambda choice: self._start_uninstall(plan, choice))

        self.run_worker(load_plan, thread=True, exclusive=True, group='uninstall-plan')

    def _start_uninstall(self, plan, choice):
        if choice is not None:
            self.app.push_screen(UninstallScreen(self.ctx, plan, choice))


class UninstallScreen(MScreen):
    SUB_TITLE = tr('卸载')
    BINDINGS = [Binding('escape', 'back', tr('返回'))]

    def __init__(self, ctx, plan, choice):
        super().__init__()
        self.ctx = ctx
        self.plan = plan
        self.choice = choice
        self.running = True

    @property
    def busy(self):
        return self.running

    def compose(self):
        yield header()
        yield Static(tr('正在卸载...'), id='state', classes='panel')
        yield RichLog(id='log', wrap=True, markup=False)
        with Horizontal(classes='buttons'):
            yield Button(tr('返回首页'), id='back', disabled=True)
        yield Footer()

    def on_mount(self):
        self.run_uninstall(LogReporter(self.app, self.query_one('#log', RichLog)))

    @work(thread=True, exclusive=True, group='uninstall')
    def run_uninstall(self, reporter):
        try:
            uninstall.execute(self.plan, self.ctx.paths, self.ctx.runner, reporter,
                              remove_image=self.choice['remove_image'],
                              remove_cert_domains=self.choice['domains'])
            ok = True
        except Exception as e:
            reporter.error(tr('卸载失败: {e}').format(e=e))
            ok = False
        if ok:
            reporter.info(tr('acme.sh 本身没有删除; 需要时可执行: {acme_sh} --uninstall').format(acme_sh=self.ctx.paths.acme_sh))
        self.app.call_from_thread(self.finish, ok)

    def finish(self, ok):
        self.running = False
        message, style = (tr('卸载完成'), "bold $ok") if ok else (tr('卸载未完成, 详见日志'), "bold $bad")
        self.query_one('#state', Static).update(ink((message, style)))
        self.query_one('#back', Button).disabled = False

    @on(Button.Pressed, '#back')
    def action_back(self):
        if self.running:
            self.notify(tr('卸载进行中, 请等待完成'), severity='warning')
        else:
            back_to_dashboard(self.app)


class LogScreen(MScreen):
    """实时日志(journalctl -f / docker logs -f): 默认翻译成容易看懂的说法, 可以切换成原文; 右侧汇总报错"""

    SECTION = 'logs'
    SUB_TITLE = tr('日志')
    BINDINGS = [
        Binding('escape', 'back', tr('返回')),
        Binding('slash', 'search', tr('筛选')),
        Binding('p', 'pause', tr('暂停/继续')),
        Binding('w', 'warnings', tr('只看报错')),
        Binding('o', 'original', tr('原文/翻译')),
        Binding('c', 'clear', tr('清屏')),
    ]
    GUIDE = (
        ('#log', tr('正在发生的事'), tr('谁访问了什么、走了哪条线, 新的在最下面。按 o 切换成原文, 按 w 只看报错, 按 / 找关键字。')),
        ('#log-events', tr('报错汇总'), tr('同样的错误合并成一条, 下面一行是可以怎么处理。点一下只看这类。')),
        ('#log-side', tr('最近 2 分钟'), tr('忙不忙、访问最多的是哪些网站。')),
    )
    MAX_LINES = 5000

    def __init__(self, ctx, warnings=False, query=''):
        """
        Args:
            warnings: 只看警告和错误
            query: 筛选关键字
        """
        super().__init__()
        self.ctx = ctx
        self.stream = None
        self.lines = []
        self.paused = False
        self.pending = 0
        self.only_warnings = warnings
        self.query_text = query
        self.original = False       # 显示原文
        self.stats = LogStats()
        self.stale = True           # 报错汇总需要更新

    def compose(self):
        yield header()
        with Horizontal(id='log-bar'):
            yield Static(id='log-status')
            yield Input(self.query_text, placeholder=tr('/ 筛选: 输入关键字, 如域名、IP、出站名'), id='log-filter')
        with Horizontal(id='log-main'):
            yield RichLog(id='log', wrap=True, markup=False, max_lines=self.MAX_LINES)
            with Vertical(id='log-aside'):
                yield EventsPanel(tr('报错汇总'), '', tr('没有报错。出现问题时, 这里会说明原因和处理办法。'), id='log-events', classes='box')
                yield Static(id='log-side', classes='panel')
        yield Footer()

    def on_mount(self):
        self.update_status()
        self.query_one('#log-side').border_title = tr('最近 2 分钟')
        self.update_side()
        self.set_interval(1.0, self.update_side)
        method = self.ctx.deployment()
        log = self.query_one('#log', RichLog)
        log.focus()
        if not method:
            log.write(Text(tr('未检测到 mihomo 部署'), style=tone('warn')))
            return
        self.follow(method)

    @work(thread=True, exclusive=True, group='logs')
    def follow(self, method):
        log = self.query_one('#log', RichLog)
        try:
            self.stream = service.open_logs(method, self.ctx.runner)
        except CommandError as e:
            self.app.call_from_thread(log.write, Text(str(e), style=tone('bad')))
            return
        worker = get_current_worker()
        for line in self.stream:
            if worker.is_cancelled:
                break
            self.app.call_from_thread(self.add_line, line)

    # ============================= 显示 =============================

    def on_resize(self):
        self.set_class((self.size.width or self.app.size.width) < 110, '-narrow')

    def update_side(self):
        """侧栏: 报错汇总、按等级的活动柱图、热门网站"""
        import time
        if self.stale:
            self.stale = False
            self.query_one('#log-events', EventsPanel).show(digest(self.lines))
        from ..visual import sparkline
        from ..visual import lines as content_lines
        now = time.time()
        stats = self.stats
        size = max(cell_len(text) for text in (tr('普通'), tr('警告'), tr('错误'))) + 1
        rows = [ink((pad(label, size), "$muted"), sparkline(stats.series(now, levels), BUCKETS, color))
                for label, levels, color in ((tr('普通'), ('info', 'debug'), "$info"), (tr('警告'), ('warning',), "$warn"),
                                             (tr('错误'), ('error', 'fatal'), "$bad"))]
        rows += [ink(""), ink((tr('访问最多的网站'), "bold $heading"))]
        top_hosts = stats.top(stats.hosts)
        peak = top_hosts[0][1] if top_hosts else 1
        for host, count in top_hosts:
            rows.append(ink((f"{host[:26]:<26} ", "$foreground"), ("▮" * max(1, round(count / peak * 6)), "$info"),
                            (f" {count}", "$muted")))
        if not top_hosts:
            rows.append(ink((tr('还没有连接日志'), "$faint")))
        self.query_one('#log-side', Static).update(content_lines(*rows))

    def add_line(self, line):
        import time
        self.stats.add(line, time.time())
        self.lines.append(line)
        self.stale = self.stale or log_level(line) in ('warning', 'error', 'fatal')
        if len(self.lines) > self.MAX_LINES:
            del self.lines[:len(self.lines) - self.MAX_LINES]
        if self.paused:
            self.pending += 1
            self.update_status()
            return
        if self.visible(line):
            log = self.query_one('#log', RichLog)
            log.write(self.render_log(line), width=self.line_width(log))
        self.update_status()

    @staticmethod
    def line_width(log):
        """每行可以使用的宽度; 布局还没有完成时按默认宽度"""
        return log.scrollable_content_region.width or None

    def render_log(self, line):
        return (log_line if self.original else plain_line)(line, self.query_text)

    def visible(self, line):
        if self.only_warnings and log_level(line) not in ('warning', 'error', 'fatal'):
            return False
        return not self.query_text or self.query_text.lower() in line.lower()

    def redraw(self):
        log = self.query_one('#log', RichLog)
        log.clear()
        for line in self.lines:
            if self.visible(line):
                log.write(self.render_log(line), width=self.line_width(log))
        self.update_status()

    def update_status(self):
        parts = []
        if self.paused:
            parts.append((tr(' 已暂停 '), "bold $on-signal on $signal"))
            if self.pending:
                parts.append((tr('  {pending} 条新日志').format(pending=self.pending), "bold $warn"))
        else:
            parts.append((tr(' ● 实时 '), "bold $surface on $ok"))
        if self.only_warnings:
            parts.append((tr('  只看警告和错误'), "bold $warn"))
        if self.query_text:
            parts.append((tr('  筛选: {query_text}').format(query_text=self.query_text), "bold $info"))
        parts.append((tr('  共 {v0} 条').format(v0=len(self.lines)), "$muted"))
        self.query_one('#log-status', Static).update(ink(*parts))

    # ============================= 操作 =============================

    def action_search(self):
        self.query_one('#log-filter', Input).focus()

    @on(Input.Changed, '#log-filter')
    def _filter(self, event):
        self.query_text = event.value.strip()
        self.redraw()

    @on(Input.Submitted, '#log-filter')
    def _filter_done(self):
        self.query_one('#log', RichLog).focus()

    def action_pause(self):
        self.paused = not self.paused
        if not self.paused:
            self.pending = 0
            self.redraw()
        self.update_status()

    def action_warnings(self):
        self.only_warnings = not self.only_warnings
        self.redraw()

    def action_original(self):
        self.original = not self.original
        self.redraw()
        self.notify(tr('显示日志原文') if self.original else tr('显示翻译后的日志'))

    def action_event_log(self, index):
        """只看「报错汇总」中的这一类"""
        items = self.query_one('#log-events', EventsPanel).items
        if index < len(items):
            self.query_one('#log-filter', Input).value = items[index].query

    def stop(self):
        if self.stream:
            self.stream.stop()
        self.workers.cancel_group(self, 'logs')

    def on_unmount(self):
        self.stop()

    def restyle(self):
        self.redraw()

    def action_clear(self):
        self.lines = []
        self.pending = 0
        self.stale = True
        self.query_one('#log', RichLog).clear()
        self.update_status()

    def action_back(self):
        self.stop()
        self.app.pop_screen()
