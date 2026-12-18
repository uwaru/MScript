"""部署向导: 选择协议 → 填写表单 → 准备 → 确认 → 部署"""

from __future__ import annotations

import asyncio
import traceback

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from ...core import protocols
from ...core.errors import CommandError, ConfigError, MScriptError
from ..dialogs import ConfirmDialog, DeployConfirmDialog, InputDialog
from ..reporter import LogReporter
from ..widgets import FormView
from .common import back_to_dashboard


class ProtocolPickerScreen(Screen):
    BINDINGS = [Binding('escape', 'app.pop_screen', '返回')]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield Header()
        yield Static("选择要部署的协议", classes='screen-title')
        yield OptionList(*[Option(Text.assemble((p.name, 'bold'), "\n  ", (p.description, 'dim')), id=p.key)
                           for p in protocols.PROTOCOLS], id='protocols')
        yield Footer()

    @on(OptionList.OptionSelected)
    def _selected(self, event):
        self.app.push_screen(DeployFormScreen(self.ctx, protocols.get(event.option.id)))


class DeployFormScreen(Screen):
    BINDINGS = [
        Binding('escape', 'app.pop_screen', '返回'),
        Binding('ctrl+s', 'submit', '部署'),
    ]

    def __init__(self, ctx, protocol):
        super().__init__()
        self.ctx = ctx
        self.protocol = protocol
        self.error = None
        try:
            self.form_ctx = ctx.form_context()
        except ConfigError as e:
            self.form_ctx = None
            self.error = str(e)

    def compose(self):
        yield Header()
        yield Static(f"部署 {self.protocol.name} — {self.protocol.description}", classes='screen-title',
                     markup=False)
        if self.error:
            yield Static(Text(f"无法读取 config.yaml: {self.error}", style='red'))
        else:
            yield FormView(self.protocol.form_fields(), self.form_ctx, id='form')
        with Horizontal(classes='buttons'):
            yield Button("部署", variant='primary', id='submit', disabled=bool(self.error))
            yield Button("返回", id='cancel')
        yield Footer()

    @on(Button.Pressed, '#submit')
    def _submit(self):
        self.action_submit()

    @on(Button.Pressed, '#cancel')
    def _cancel(self):
        self.app.pop_screen()

    def action_submit(self):
        if self.error:
            return
        form = self.query_one(FormView)
        errors = form.validate_all()
        if errors:
            self.notify(f"有 {len(errors)} 项需要修改", severity='error')
            return
        self.app.push_screen(DeployProgressScreen(self.ctx, self.protocol, form.visible_values()))


class DeployProgressScreen(Screen):
    """执行部署并显示进度; 失败时返回上一屏可以修改表单后重试"""

    BINDINGS = [Binding('escape', 'back', '返回')]

    def __init__(self, ctx, protocol, values):
        super().__init__()
        self.ctx = ctx
        self.protocol = protocol
        self.values = values
        self.running = True
        self.succeeded = False
        self.result = None

    def compose(self):
        yield Header()
        yield Static(f"部署 {self.protocol.name}", classes='screen-title', markup=False)
        yield Static("正在部署...", id='state', classes='panel')
        yield RichLog(id='log', wrap=True, markup=False)
        with Horizontal(classes='buttons'):
            yield Button("查看节点", variant='primary', id='view', disabled=True)
            yield Button("返回", id='back', disabled=True)
        yield Footer()

    def on_mount(self):
        self.run_deploy()

    @work(exclusive=True, group='deploy')
    async def run_deploy(self):
        reporter = LogReporter(self.app, self.query_one('#log', RichLog))
        workflow = self.ctx.workflow(reporter)
        try:
            method = self.values.get('method')
            if await asyncio.to_thread(workflow.needs_docker_install, method):
                install = await self.app.push_screen_wait(ConfirmDialog(
                    "未检测到 Docker",
                    "选择了 Docker 部署, 但本机没有 Docker 或 Docker Compose。\n"
                    "是否使用官方脚本 (https://get.docker.com) 安装 Docker?", "安装 Docker"))
                if not install:
                    self.finish(False, "已取消: 没有安装 Docker")
                    return
                await asyncio.to_thread(workflow.install_docker)

            prepared = await asyncio.to_thread(workflow.prepare, self.protocol, self.values)
            if not await self.app.push_screen_wait(DeployConfirmDialog(prepared)):
                self.finish(False, "已取消, 没有修改任何配置")
                return

            public_ip = await asyncio.to_thread(self.ctx.public_ip_lookup)
            if not public_ip:
                public_ip = await self.app.push_screen_wait(InputDialog(
                    "无法获取公网 IP", "请输入服务器的公网 IP 或域名(用于生成客户端配置):", placeholder="1.2.3.4"))
                if not public_ip:
                    self.finish(False, "已取消, 没有修改任何配置")
                    return
            reporter.info(f"服务器地址: {public_ip}")

            self.result = await asyncio.to_thread(workflow.deploy, prepared, public_ip)
            self.finish(True, f"部署完成: {self.protocol.name} · {self.result.listener['name']}")
        except MScriptError as e:
            reporter.error(str(e))
            if isinstance(e, CommandError) and e.output:
                reporter.output(e.output)
            self.finish(False, f"部署失败: {e}")
        except Exception as e:
            reporter.error(f"意外错误: {e!r}")
            reporter.output(traceback.format_exc())
            self.finish(False, "部署失败, 详见上方日志")

    def finish(self, succeeded, message):
        self.running = False
        self.succeeded = succeeded
        self.query_one('#state', Static).update(Text(message, style='bold green' if succeeded else 'bold red'))
        self.query_one('#view', Button).disabled = not succeeded
        back = self.query_one('#back', Button)
        back.disabled = False
        back.label = "返回首页" if succeeded else "返回修改"

    @on(Button.Pressed, '#view')
    def _view(self):
        from .node import NodeDetailScreen
        name = self.result.listener['name']
        back_to_dashboard(self.app)
        self.app.push_screen(NodeDetailScreen(self.ctx, name))

    @on(Button.Pressed, '#back')
    def action_back(self):
        if self.running:
            self.notify("部署进行中, 请等待完成", severity='warning')
        elif self.succeeded:
            back_to_dashboard(self.app)
        else:
            self.app.pop_screen()
