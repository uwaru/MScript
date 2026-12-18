"""服务管理: 运行状态、重启、实时日志、卸载"""

from __future__ import annotations

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, RichLog, Static
from textual.worker import get_current_worker

from ...core.errors import CommandError
from ...system import service, uninstall
from ..dialogs import ConfirmDialog, UninstallDialog
from ..reporter import LogReporter
from .common import back_to_dashboard
from .dashboard import status_text


class ServiceScreen(Screen):
    BINDINGS = [
        Binding('escape', 'app.pop_screen', '返回'),
        Binding('r', 'refresh', '刷新'),
        Binding('t', 'restart', '重启服务'),
        Binding('l', 'logs', '实时日志'),
        Binding('u', 'uninstall', '卸载'),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield Header()
        yield Static("服务管理", classes='screen-title')
        yield Static(id='info', classes='panel')
        with VerticalScroll(id='output-box'):
            yield Static(id='output', markup=False)
        with Horizontal(classes='buttons'):
            yield Button("刷新", id='refresh')
            yield Button("重启服务", variant='primary', id='restart')
            yield Button("实时日志", id='logs')
            yield Button("卸载", variant='error', id='uninstall')
        yield Footer()

    def on_mount(self):
        self.action_refresh()

    @on(Button.Pressed)
    def _pressed(self, event):
        getattr(self, f"action_{event.button.id}")()

    @work(thread=True, exclusive=True, group='service-status')
    def action_refresh(self):
        method, running, version = self.ctx.service_info()
        result = service.status(method, self.ctx.runner) if method else None
        output = result.output if result else "未检测到 mihomo 部署"
        self.app.call_from_thread(self._show, status_text(method, running, version, self.ctx.paths.config_file),
                                  output)

    def _show(self, info, output):
        self.query_one('#info', Static).update(info)
        self.query_one('#output', Static).update(Text(output))

    def action_restart(self):
        method = self.ctx.deployment()
        if not method:
            self.notify("未检测到 mihomo 部署", severity='warning')
            return

        def run():
            ok = service.restart(method, self.ctx.runner)
            self.app.call_from_thread(done, ok)

        def done(ok):
            if ok:
                self.notify("服务重启成功")
            else:
                self.notify("服务重启失败, 请查看日志", severity='error')
            self.action_refresh()

        def confirmed(ok):
            if ok:
                self.run_worker(run, thread=True, exclusive=True, group='service-restart')

        self.app.push_screen(ConfirmDialog("重启服务", "确认重启 Mihomo 服务?", "重启"), confirmed)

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


class UninstallScreen(Screen):
    BINDINGS = [Binding('escape', 'back', '返回')]

    def __init__(self, ctx, plan, choice):
        super().__init__()
        self.ctx = ctx
        self.plan = plan
        self.choice = choice
        self.running = True

    def compose(self):
        yield Header()
        yield Static("卸载 Mihomo", classes='screen-title')
        yield Static("正在卸载...", id='state', classes='panel')
        yield RichLog(id='log', wrap=True, markup=False)
        with Horizontal(classes='buttons'):
            yield Button("返回首页", id='back', disabled=True)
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
            reporter.error(f"卸载失败: {e}")
            ok = False
        if ok:
            reporter.info(f"acme.sh 本身没有删除; 需要时可执行: {self.ctx.paths.acme_sh} --uninstall")
        self.app.call_from_thread(self.finish, ok)

    def finish(self, ok):
        self.running = False
        message, style = ("卸载完成", 'bold green') if ok else ("卸载未完成, 详见日志", 'bold red')
        self.query_one('#state', Static).update(Text(message, style=style))
        self.query_one('#back', Button).disabled = False

    @on(Button.Pressed, '#back')
    def action_back(self):
        if self.running:
            self.notify("卸载进行中, 请等待完成", severity='warning')
        else:
            back_to_dashboard(self.app)


class LogScreen(Screen):
    """实时日志(journalctl -f / docker logs -f)"""

    BINDINGS = [
        Binding('escape', 'back', '返回'),
        Binding('c', 'clear', '清屏'),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.stream = None

    def compose(self):
        yield Header()
        yield Static("实时日志", classes='screen-title')
        yield RichLog(id='log', wrap=True, markup=False, max_lines=5000)
        yield Footer()

    def on_mount(self):
        method = self.ctx.deployment()
        log = self.query_one('#log', RichLog)
        if not method:
            log.write(Text("未检测到 mihomo 部署", style='yellow'))
            return
        log.write(Text(" ".join(service.log_command(method)), style='dim'))
        self.follow(method)

    @work(thread=True, exclusive=True, group='logs')
    def follow(self, method):
        log = self.query_one('#log', RichLog)
        try:
            self.stream = service.open_logs(method, self.ctx.runner)
        except CommandError as e:
            self.app.call_from_thread(log.write, Text(str(e), style='red'))
            return
        worker = get_current_worker()
        for line in self.stream:
            if worker.is_cancelled:
                break
            self.app.call_from_thread(log.write, Text(line))

    def stop(self):
        if self.stream:
            self.stream.stop()
        self.workers.cancel_group(self, 'logs')

    def on_unmount(self):
        self.stop()

    def action_clear(self):
        self.query_one('#log', RichLog).clear()

    def action_back(self):
        self.stop()
        self.app.pop_screen()
