"""服务管理: 运行状态、重启、实时日志、卸载"""

from __future__ import annotations

from mscript.i18n import tr

import re

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Footer, Input, RichLog, Static
from textual.worker import get_current_worker

from ...core.errors import CommandError
from ...system import service, uninstall
from ..dialogs import ConfirmDialog, UninstallDialog
from ..reporter import LogReporter
from .. import motion
from ..base import MScreen
from ..theme import tone
from ..visual import ink
from ..widgets import header
from .common import back_to_dashboard
from .dashboard import status_text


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


CONNECTION = re.compile(r'--> (\S+?)(?::\d+)? match \S+ using (\S+?)(?:\[|"|$)')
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
            host, outbound = match.group(1), match.group(2)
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


class ServiceScreen(MScreen):
    SUB_TITLE = tr('服务管理')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('r', 'refresh', tr('刷新')),
        Binding('t', 'restart', tr('重启服务')),
        Binding('l', 'logs', tr('实时日志')),
        Binding('u', 'uninstall', tr('卸载')),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield header()
        yield Static(tr('服务管理'), classes='screen-title')
        yield Static(ink((tr('正在读取服务状态…'), "$muted")), id='info', classes='panel')
        with VerticalScroll(id='output-box'):
            yield Static(id='output', markup=False)
        with Horizontal(classes='buttons'):
            yield Button(tr('刷新'), id='refresh')
            yield Button(tr('重启服务'), variant='primary', id='restart')
            yield Button(tr('实时日志'), id='logs')
            yield Button(tr('卸载'), variant='error', id='uninstall')
        yield Footer()

    def on_mount(self):
        self.query_one('#info').border_title = tr('运行状态')
        self.query_one('#output-box').border_title = tr('服务详情')
        self.action_refresh()

    @on(Button.Pressed)
    def _pressed(self, event):
        getattr(self, f"action_{event.button.id}")()

    @work(thread=True, exclusive=True, group='service-status')
    def action_refresh(self):
        method, running, version = self.ctx.service_info()
        result = service.status(method, self.ctx.runner) if method else None
        output = result.output if result else tr('未检测到 mihomo 部署')
        self.app.call_from_thread(self._show, status_text(method, running, version, self.ctx.paths.config_file),
                                  output)

    def _show(self, info, output):
        self.query_one('#info', Static).update(info)
        self.query_one('#output', Static).update(Text(output, style=tone('foreground')))
        motion.flash(self.query_one('#info'), "$info", strength=0.18)

    def restyle(self):
        self.action_refresh()

    def action_restart(self):
        method = self.ctx.deployment()
        if not method:
            self.notify(tr('未检测到 mihomo 部署'), severity='warning')
            return

        def run():
            ok = service.restart(method, self.ctx.runner)
            self.app.call_from_thread(done, ok)

        def done(ok):
            if ok:
                self.notify(tr('服务重启成功'))
            else:
                self.notify(tr('服务重启失败, 请查看日志'), severity='error')
            self.action_refresh()

        def confirmed(ok):
            if ok:
                self.run_worker(run, thread=True, exclusive=True, group='service-restart')

        self.app.push_screen(ConfirmDialog(tr('重启服务'), tr('确认重启 Mihomo 服务?'), tr('重启')), confirmed)

    def action_logs(self):
        self.app.push_screen(LogScreen(self.ctx))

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

    def compose(self):
        yield header()
        yield Static(tr('卸载 Mihomo'), classes='screen-title')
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
    """实时日志(journalctl -f / docker logs -f): 按等级着色, 筛选, 暂停, 只看警告和错误"""

    SUB_TITLE = tr('实时日志')
    BINDINGS = [
        Binding('escape', 'back', tr('返回')),
        Binding('slash', 'search', tr('筛选')),
        Binding('p', 'pause', tr('暂停/继续')),
        Binding('w', 'warnings', tr('只看警告')),
        Binding('c', 'clear', tr('清屏')),
    ]
    MAX_LINES = 5000

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.stream = None
        self.lines = []
        self.paused = False
        self.pending = 0
        self.only_warnings = False
        self.query_text = ''
        self.stats = LogStats()

    def compose(self):
        yield header()
        with Horizontal(id='log-bar'):
            yield Static(id='log-status')
            yield Input(placeholder=tr('/ 筛选: 输入关键字, 如域名、IP、出站名'), id='log-filter')
        with Horizontal(id='log-main'):
            yield RichLog(id='log', wrap=True, markup=False, max_lines=self.MAX_LINES)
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
        log.write(Text(" ".join(service.log_command(method)), style=tone('faint')))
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
        """侧栏: 按等级的活动柱图、热门目标、热门出站"""
        import time
        from ..charts import sparkline
        from ..visual import code_chip, lines as content_lines
        now = time.time()
        stats = self.stats
        rows = [ink((tr('活动'), "bold $heading")),
                ink(("info ", "$muted"), sparkline(stats.series(now, ('info', 'debug')), BUCKETS, "$info")),
                ink(("warn ", "$muted"), sparkline(stats.series(now, ('warning',)), BUCKETS, "$warn")),
                ink(("err  ", "$muted"), sparkline(stats.series(now, ('error', 'fatal')), BUCKETS, "$bad")),
                ink("")]
        rows.append(ink((tr('热门目标'), "bold $heading")))
        top_hosts = stats.top(stats.hosts)
        peak = top_hosts[0][1] if top_hosts else 1
        for host, count in top_hosts:
            rows.append(ink((f"{host[:22]:<22} ", "$foreground"), ("▮" * max(1, round(count / peak * 6)), "$info"),
                            (f" {count}", "$muted")))
        if not top_hosts:
            rows.append(ink((tr('还没有连接日志'), "$faint")))
        rows += [ink(""), ink((tr('热门出站'), "bold $heading"))]
        for outbound, count in stats.top(stats.outbounds, 5):
            rows.append(ink(code_chip(outbound), (f" {outbound[:16]:<16}", "$heading"), (f" {count}", "$muted")))
        self.query_one('#log-side', Static).update(content_lines(*rows))

    def add_line(self, line):
        import time
        self.stats.add(line, time.time())
        self.lines.append(line)
        if len(self.lines) > self.MAX_LINES:
            del self.lines[:len(self.lines) - self.MAX_LINES]
        if self.paused:
            self.pending += 1
            self.update_status()
            return
        if self.visible(line):
            self.query_one('#log', RichLog).write(log_line(line, self.query_text))
        self.update_status()

    def visible(self, line):
        if self.only_warnings and log_level(line) not in ('warning', 'error', 'fatal'):
            return False
        return not self.query_text or self.query_text.lower() in line.lower()

    def redraw(self):
        log = self.query_one('#log', RichLog)
        log.clear()
        for line in self.lines:
            if self.visible(line):
                log.write(log_line(line, self.query_text))
        self.update_status()

    def update_status(self):
        parts = []
        if self.paused:
            parts.append((tr(' ⏸ 已暂停 '), "bold $on-signal on $signal"))
            if self.pending:
                parts.append((tr('  {pending} 条新日志').format(pending=self.pending), "bold $warn"))
        else:
            parts.append((tr(' ● 实时 '), "bold $surface on $ok"))
        if self.only_warnings:
            parts.append((tr('  只看警告和错误'), "bold $bad"))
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
        self.query_one('#log', RichLog).clear()
        self.update_status()

    def action_back(self):
        self.stop()
        self.app.pop_screen()
