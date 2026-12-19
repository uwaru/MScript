"""部署向导: 选择协议 → 填写表单 → 准备 → 确认 → 部署"""

from __future__ import annotations

from mscript.i18n import tr

import asyncio
import time
import traceback

from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Footer, Input, ProgressBar, RichLog, Static

from ...core import protocols
from ...core.errors import CommandError, ConfigError, MScriptError
from ..cards import Card, CardGrid, StepList, Stepper
from ..dialogs import ConfirmDialog, DeployConfirmDialog, InputDialog, QRDialog
from ..reporter import LogReporter
from .. import motion
from ..base import MScreen
from ..components import Celebration, HintBar, hint_bar
from ..dialogs import ChoiceDialog
from ..visual import code_chip, ink, lines, protocol_highlight, protocol_tags
from ..widgets import FormView, header
from .common import back_to_dashboard

STEPS = (tr('选择协议'), tr('填写配置'), tr('确认'), tr('部署'))


def protocol_card(protocol):
    description = protocol.description.split(' - ', 1)[-1]
    highlight = protocol_highlight(protocol)
    return lines(ink(code_chip(protocol.key), " ", (protocol.name, "bold $heading"),
                     "  " if highlight else None, highlight),
                 protocol_tags(protocol),
                 ink((description, "$muted")))


class ProtocolPickerScreen(MScreen):
    SUB_TITLE = tr('部署节点')
    BINDINGS = [
        Binding('escape', 'clear_or_back', tr('返回')),
        Binding('slash', 'search', tr('搜索'), show=False),
        Binding('h', 'advise', tr('帮我选')),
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
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#hint', Static).update(tr('方向键选择 · Enter 或点击确认 · / 搜索') + " · " + tr('h 帮我选: 回答 3 个问题推荐协议'))
        self.query_one('#protocols', CardGrid).focus_first()
        motion.stagger(list(self.query('#protocols Card'))[:12], step=0.03, dx=0, dy=1)
        self.advised = None

    def action_clear_or_back(self):
        if getattr(self, 'advised', None) is not None or self.query_one('#search', Input).value:
            self.advised = None
            self.query_one('#search', Input).value = ''
            self.grid.filter_keys(None)
            self.query_one('#hint', HintBar).calm(tr('方向键选择 · Enter 或点击确认 · / 搜索') + " · " + tr('h 帮我选: 回答 3 个问题推荐协议'))
            self.grid.focus_first()
            return
        self.app.pop_screen()

    def action_advise(self):
        """三个问题: 有没有域名、网络是否稳定、是否经过 CDN → 推荐协议"""
        questions = (
            ('domain', tr('有已经解析到这台服务器的域名吗?'),
             [('yes', tr('有域名(可以申请正式证书)')), ('no', tr('没有域名'))]),
            ('network', tr('客户端所在的网络怎么样?'),
             [('stable', tr('比较稳定')), ('lossy', tr('经常丢包、晚高峰很慢'))]),
            ('cdn', tr('需要经过 CDN(如 Cloudflare)转发吗?'),
             [('no', tr('不需要, 直连服务器')), ('yes', tr('需要经过 CDN'))]),
        )
        answers = {}

        def ask(index):
            if index >= len(questions):
                self.apply_advice(answers)
                return
            key, title, choices = questions[index]

            def answered(value):
                if value is None:
                    return
                answers[key] = value
                ask(index + 1)
            self.app.push_screen(ChoiceDialog(tr('帮我选 · {i}/3').format(i=index + 1), choices, title), answered)
        ask(0)

    def apply_advice(self, answers):
        keys = recommend(answers)
        self.advised = keys
        count = self.grid.filter_keys(set(keys))
        names = ", ".join(protocols.get(key).name for key in keys[:4])
        self.query_one('#hint', HintBar).urgent(tr('推荐 {n} 个协议: {names} · Esc 显示全部').format(n=count, names=names))
        self.grid.focus_first()
        motion.stagger(self.grid.cards(), step=0.05, dx=0, dy=1)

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


def recommend(answers):
    """按回答筛选协议, 返回协议键(推荐程度从高到低)"""
    from ..visual import protocol_tag_list
    result = []
    for protocol in protocols.PROTOCOLS:
        modes = tuple(protocol.security_modes)
        tags = {label for label, _ in protocol_tag_list(protocol)}
        udp = 'UDP' in tags
        if answers.get('cdn') == 'yes' and "CDN" not in tags:
            continue
        if answers.get('domain') == 'no' and modes == ('tls',) and answers.get('network') != 'lossy':
            continue
        score = 0
        if answers.get('network') == 'lossy' and udp:
            score += 3
        if answers.get('domain') == 'no' and 'reality' in modes:
            score += 2
        if answers.get('domain') == 'yes' and 'tls' in modes:
            score += 1
        if protocol.key in ('vless', 'hysteria2', 'shadowsocks', 'anytls'):
            score += 1
        if answers.get('network') == 'lossy' and not udp:
            score -= 1
        result.append((score, protocol.key))
    result.sort(key=lambda item: -item[0])
    return [key for score, key in result if score >= 0][:6] or [key for _, key in result[:4]]


class DeployFormScreen(MScreen):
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
        self.sub_title = protocol.name
        try:
            self.form_ctx = ctx.form_context()
        except ConfigError as e:
            self.form_ctx = None
            self.error = str(e)

    def compose(self):
        yield header()
        yield Stepper(STEPS, 1, id='stepper', classes='stepper')
        highlight = protocol_highlight(self.protocol)
        title = lines(ink(code_chip(self.protocol.key), " ", (self.protocol.name, "bold $heading"),
                          (f"  {self.protocol.description.split(' - ', 1)[-1]}", "$muted")),
                      ink(highlight, " " if highlight else None, protocol_tags(self.protocol)))
        yield Static(title, classes='protocol-title')
        if self.error:
            yield Static(ink((tr('无法读取 config.yaml: {error}').format(error=self.error), "$bad")))
        else:
            yield FormView(self.protocol.form_fields(), self.form_ctx, values=self.values, id='form')
        with Horizontal(classes='buttons'):
            yield Static(tr('Ctrl+S 部署 · Tab 切换输入项 · 带默认值的项可以不改'), classes='hint button-hint',
                         id='form-progress')
            yield Button(tr('部署'), variant='primary', id='submit', disabled=bool(self.error))
            yield Button(tr('返回'), id='cancel')
        yield Footer()

    def on_mount(self):
        self.update_progress()

    def on_input_changed(self):
        self.update_progress()

    def on_select_changed(self):
        self.update_progress()

    def on_checkbox_changed(self):
        self.update_progress()

    def update_progress(self):
        if self.error:
            return
        self.call_after_refresh(self._show_progress)

    def _show_progress(self):
        form = self.query_one(FormView)
        done, total = form.progress()
        label = self.query_one('#form-progress', Static)
        if total == 0:
            return
        parts = [(tr('必填 {done}/{total} ').format(done=done, total=total), "bold $heading" if done < total else "bold $ok"),
                 ("▮" * done, "$ok"), ("▮" * (total - done), "$track")]
        parts.append(("  " + tr('Ctrl+S 部署 · Tab 切换输入项 · 带默认值的项可以不改'), "$muted"))
        label.update(ink(*parts))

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
            self._show_progress()
            return
        self.app.push_screen(DeployProgressScreen(self.ctx, self.protocol, form.visible_values()))


class DeployProgressScreen(MScreen):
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
        self.sub_title = protocol.name

    def compose(self):
        yield header()
        yield Stepper(STEPS, 2, id='stepper', classes='stepper')
        yield Static(ink((tr('正在准备部署 '), "bold $heading"), code_chip(self.protocol.key), " ",
                         (self.protocol.name, "bold $heading"), " …"), id='state', classes='panel')
        with Horizontal(id='progress-main'):
            with Vertical(id='steps-box'):
                yield StepList(id='steps')
                yield ProgressBar(id='download', show_eta=False)
            yield RichLog(id='log', wrap=True, markup=False)
        with Horizontal(classes='buttons'):
            yield Static(id='elapsed', classes='hint button-hint')
            yield Button(tr('查看节点'), variant='primary', id='view', disabled=True)
            yield Button(tr('显示二维码'), id='qr', disabled=True)
            yield Button(tr('返回'), id='back', disabled=True)
        yield Footer()

    def on_mount(self):
        self.query_one('#steps-box').border_title = tr('步骤')
        self.query_one('#log').border_title = tr('详细日志')
        self.query_one('#download').display = False
        self.started = time.monotonic()
        self.clock = self.set_interval(0.5, self.tick)
        self.run_deploy()

    def tick(self):
        seconds = int(time.monotonic() - self.started)
        self.query_one('#elapsed', Static).update(ink((tr('已用时 '), "$muted"), (f"{seconds // 60}:{seconds % 60:02d}", "bold $heading")))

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
        self.clock.pause()
        self.tick()
        self.succeeded = succeeded
        self.query_one('#steps', StepList).finish(succeeded)
        stepper = self.query_one('#stepper', Stepper)
        panel = self.query_one('#state', Static)
        if succeeded:
            self.app.set_service_state(self.values.get('method') or 'systemd', True)
            stepper.set_current(len(STEPS))
            state = lines(ink((" ✓ ", "bold $surface on $ok"), (f" {message}", "bold $ok")),
                          ink((tr('点「查看节点」复制客户端配置, 或点「显示二维码」用手机扫码导入'), "$muted")))
            motion.flash(panel, "$ok", strength=0.3, level='full')
            self.mount(Celebration(), after=panel)
        else:
            stepper.set_current(stepper.current, failed=True)
            state = ink((" ✗ ", "bold $chip-text on $bad"), (f" {message}", "bold $bad"))
            motion.shake(panel)
        panel.set_class(succeeded, '-success')
        panel.set_class(not succeeded, '-failed')
        panel.update(state)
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
