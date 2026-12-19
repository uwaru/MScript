"""部署向导: 选择协议 → 填写表单 → 准备 → 确认 → 部署"""

from __future__ import annotations

from mscript.i18n import tr

import asyncio
import traceback

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Input, ProgressBar, RichLog, Static

from ...core import protocols
from ...core.errors import CommandError, ConfigError, MScriptError
from ..cards import Card, CardGrid, StepList, Stepper
from ..dialogs import ConfirmDialog, DeployConfirmDialog, InputDialog, QRDialog
from ..reporter import LogReporter
from ..visual import color_for, protocol_highlight, protocol_tags
from ..widgets import FormView, header
from .common import back_to_dashboard

STEPS = (tr('选择协议'), tr('填写配置'), tr('确认'), tr('部署'))


def protocol_card(protocol):
    text = Text()
    text.append("● ", style=color_for(protocol.name))
    text.append(protocol.name, style='bold')
    highlight = protocol_highlight(protocol)
    if highlight:
        text.append("  ")
        text.append_text(highlight)
    text.append("\n")
    text.append_text(protocol_tags(protocol))
    description = protocol.description.split(' - ', 1)[-1]
    text.append(f"\n{description}", style='#94A3B8')
    return text


class ProtocolPickerScreen(Screen):
    SUB_TITLE = tr('部署节点')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('slash', 'search', tr('搜索'), show=False),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield header()
        yield Stepper(STEPS, 0, id='stepper', classes='stepper')
        yield Input(placeholder=tr('输入关键字筛选协议, 如 udp、reality、cdn、vless …  ↓ 进入卡片, Enter 选择第一个'),
                    id='search')
        with VerticalScroll(id='protocol-scroll'):
            yield CardGrid(*[Card(p.key, protocol_card(p), id=f"protocol-{p.key}", classes='card protocol-card',
                                  search_text=f"{p.key} {p.name} {p.description} {protocol_tags(p).plain}")
                             for p in protocols.PROTOCOLS], id='protocols', card_width=38, card_height=6)
        yield Static(id='hint', classes='hint')
        yield Footer()

    def on_mount(self):
        self.query_one('#hint', Static).update(tr('方向键选择 · Enter 或点击确认 · / 搜索'))
        self.query_one('#protocols', CardGrid).focus_first()

    @property
    def grid(self):
        return self.query_one('#protocols', CardGrid)

    def action_search(self):
        self.query_one('#search', Input).focus()

    @on(Input.Changed, '#search')
    def _filter(self, event):
        count = self.grid.filter(event.value)
        self.query_one('#hint', Static).update(tr('找到 {count} 个协议').format(count=count) if event.value.strip() else
                                                tr('方向键选择 · Enter 或点击确认 · / 搜索'))

    @on(Input.Submitted, '#search')
    def _submit_search(self):
        cards = self.grid.cards()
        if cards:
            self.choose(cards[0].key)

    def on_key(self, event):
        if event.key == 'down' and self.focused is self.query_one('#search', Input):
            if self.grid.focus_first():
                event.stop()

    @on(Card.Selected, '#protocols Card')
    def _selected(self, event):
        self.choose(event.card.key)

    def choose(self, key):
        self.app.push_screen(DeployFormScreen(self.ctx, protocols.get(key)))


class DeployFormScreen(Screen):
    SUB_TITLE = tr('部署节点')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('ctrl+s', 'submit', tr('部署')),
    ]

    def __init__(self, ctx, protocol, values=None):
        super().__init__()
        self.ctx = ctx
        self.protocol = protocol
        self.values = values
        self.error = None
        try:
            self.form_ctx = ctx.form_context()
        except ConfigError as e:
            self.form_ctx = None
            self.error = str(e)

    def compose(self):
        yield header()
        yield Stepper(STEPS, 1, id='stepper', classes='stepper')
        title = Text()
        title.append(f"● {self.protocol.name}", style=f"bold {color_for(self.protocol.name)}")
        title.append(f"  {self.protocol.description.split(' - ', 1)[-1]}\n", style='#94A3B8')
        highlight = protocol_highlight(self.protocol)
        if highlight:
            title.append_text(highlight)
            title.append(" ")
        title.append_text(protocol_tags(self.protocol))
        yield Static(title, classes='protocol-title')
        if self.error:
            yield Static(Text(tr('无法读取 config.yaml: {error}').format(error=self.error), style='red'))
        else:
            yield FormView(self.protocol.form_fields(), self.form_ctx, values=self.values, id='form')
        with Horizontal(classes='buttons'):
            yield Static(tr('Ctrl+S 部署 · Tab 切换输入项 · 带默认值的项可以不改'), classes='hint button-hint')
            yield Button(tr('部署'), variant='primary', id='submit', disabled=bool(self.error))
            yield Button(tr('返回'), id='cancel')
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
            self.notify(tr('有 {v0} 项需要修改').format(v0=len(errors)), severity='error')
            return
        self.app.push_screen(DeployProgressScreen(self.ctx, self.protocol, form.visible_values()))


class DeployProgressScreen(Screen):
    """执行部署并显示进度; 失败时返回上一屏可以修改表单后重试"""

    SUB_TITLE = tr('部署节点')
    BINDINGS = [Binding('escape', 'back', tr('返回'))]

    def __init__(self, ctx, protocol, values):
        super().__init__()
        self.ctx = ctx
        self.protocol = protocol
        self.values = values
        self.running = True
        self.succeeded = False
        self.result = None

    def compose(self):
        yield header()
        yield Stepper(STEPS, 2, id='stepper', classes='stepper')
        yield Static(Text.assemble((tr('正在准备部署 '), 'bold'), (self.protocol.name, 'bold #38BDF8'), " …"),
                     id='state', classes='panel')
        with Horizontal(id='progress-main'):
            with Vertical(id='steps-box'):
                yield StepList(id='steps')
                yield ProgressBar(id='download', show_eta=False)
            yield RichLog(id='log', wrap=True, markup=False)
        with Horizontal(classes='buttons'):
            yield Button(tr('查看节点'), variant='primary', id='view', disabled=True)
            yield Button(tr('显示二维码'), id='qr', disabled=True)
            yield Button(tr('返回'), id='back', disabled=True)
        yield Footer()

    def on_mount(self):
        self.query_one('#steps-box').border_title = tr('步骤')
        self.query_one('#log').border_title = tr('详细日志')
        self.query_one('#download').display = False
        self.run_deploy()

    @work(exclusive=True, group='deploy')
    async def run_deploy(self):
        reporter = LogReporter(self.app, self.query_one('#log', RichLog), steps=self.query_one('#steps', StepList),
                               bar=self.query_one('#download', ProgressBar))
        workflow = self.ctx.workflow(reporter)
        try:
            method = self.values.get('method')
            if await asyncio.to_thread(workflow.needs_docker_install, method):
                install = await self.app.push_screen_wait(ConfirmDialog(
                    tr('未检测到 Docker'),
                    tr('选择了 Docker 部署, 但本机没有 Docker 或 Docker Compose。\n是否使用官方脚本 (https://get.docker.com) 安装 Docker?'), tr('安装 Docker')))
                if not install:
                    self.finish(False, tr('已取消: 没有安装 Docker'))
                    return
                await asyncio.to_thread(workflow.install_docker)

            prepared = await asyncio.to_thread(workflow.prepare, self.protocol, self.values)
            if not await self.app.push_screen_wait(DeployConfirmDialog(prepared)):
                self.finish(False, tr('已取消, 没有修改任何配置'))
                return
            self.query_one('#stepper', Stepper).set_current(3)

            public_ip = await asyncio.to_thread(self.ctx.public_ip_lookup)
            if not public_ip:
                public_ip = await self.app.push_screen_wait(InputDialog(
                    tr('无法获取公网 IP'), tr('请输入服务器的公网 IP 或域名(用于生成客户端配置):'), placeholder="1.2.3.4"))
                if not public_ip:
                    self.finish(False, tr('已取消, 没有修改任何配置'))
                    return
            reporter.info(tr('服务器地址: {public_ip}').format(public_ip=public_ip))

            self.result = await asyncio.to_thread(workflow.deploy, prepared, public_ip)
            self.finish(True, tr('部署完成: {name} · {v0}').format(name=self.protocol.name, v0=self.result.listener['name']))
        except MScriptError as e:
            reporter.error(str(e))
            if isinstance(e, CommandError) and e.output:
                reporter.output(e.output)
            self.finish(False, tr('部署失败: {e}').format(e=e))
        except Exception as e:
            reporter.error(tr('意外错误: {e!r}').format(e=e))
            reporter.output(traceback.format_exc())
            self.finish(False, tr('部署失败, 详见上方日志'))

    def finish(self, succeeded, message):
        self.running = False
        self.succeeded = succeeded
        self.query_one('#steps', StepList).finish(succeeded)
        stepper = self.query_one('#stepper', Stepper)
        if succeeded:
            stepper.set_current(len(STEPS))
            state = Text.assemble(("✓ ", 'bold #34D399'), (message, 'bold #34D399'),
                                  (tr('\n点「查看节点」复制客户端配置, 或点「显示二维码」用手机扫码导入'), '#94A3B8'))
        else:
            stepper.set_current(stepper.current, failed=True)
            state = Text.assemble(("✗ ", 'bold #F87171'), (message, 'bold #F87171'))
        self.query_one('#state', Static).update(state)
        self.query_one('#view', Button).disabled = not succeeded
        self.query_one('#qr', Button).disabled = not (succeeded and self.result and self.result.artifacts.uris)
        back = self.query_one('#back', Button)
        back.disabled = False
        back.label = tr('返回首页') if succeeded else tr('返回修改')
        if succeeded:
            self.query_one('#view', Button).focus()
            self.prompt_subscription()

    def prompt_subscription(self):
        """部署成功后询问是否生成完整的客户端配置并创建订阅链接"""
        def answered(ok):
            if ok:
                from .export import ClientExportScreen
                self.app.push_screen(ClientExportScreen(self.ctx, then_subscribe=True))
        self.app.push_screen(ConfirmDialog(
            tr('生成客户端配置和订阅链接?'),
            tr('节点已经部署好。是否现在用所有节点生成完整的客户端配置(分流规则、DNS 等), 并创建订阅链接?\n客户端填写订阅链接即可一键导入, 以后重新生成配置时自动更新。\n\n也可以稍后在首页按 b 或在「配置模块 → 订阅链接」中创建。'), tr('生成并创建订阅')), answered)

    @on(Button.Pressed, '#qr')
    def _qr(self):
        artifacts = self.result.artifacts
        self.app.push_screen(QRDialog(f"{self.protocol.name} · {self.result.listener['name']}", artifacts.uris))

    @on(Button.Pressed, '#view')
    def _view(self):
        from .node import NodeDetailScreen
        name = self.result.listener['name']
        back_to_dashboard(self.app)
        self.app.push_screen(NodeDetailScreen(self.ctx, name))

    @on(Button.Pressed, '#back')
    def action_back(self):
        if self.running:
            self.notify(tr('部署进行中, 请等待完成'), severity='warning')
        elif self.succeeded:
            back_to_dashboard(self.app)
        else:
            self.app.pop_screen()
