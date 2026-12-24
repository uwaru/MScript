"""部署向导: 选择协议 → 填写表单 → 准备 → 确认 → 部署"""

from __future__ import annotations

from mscript.i18n import tr

import asyncio
import time
import traceback
from collections import Counter
from datetime import datetime, timedelta

from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Footer, RichLog, Static

from ...core import forms, nodes, options, protocols, yamlio
from ...core.errors import CommandError, ConfigError, MScriptError
from ...core.firewall import OPEN
from ...core.ports import main_port, port_ranges
from ...core.profile import ServerProfile
from ...core.state import StateStore
from ...system import service, stats
from ...system.apply import reload_service
from ...system.host import random_free_port
from ...workflow import is_kept
from .. import advice, checks, diagnose, events, motion
from ..base import MScreen
from ..cards import Stepper
from ..dialogs import ConfirmDialog, DeployConfirmDialog, InputDialog, QRDialog
from ..formhelp import FieldPanel, OutcomePanel
from ..hostinfo import owned_ports
from ..picker import Conditions, ProtocolDetail, ProtocolTable
from ..progress import DeployReporter, FailurePanel, QRPanel, Timeline
from ..visual import code_chip, ink, protocol_highlight, protocol_tags
from ..widgets import FormView, header
from .common import back_to_dashboard, close_ports, firewall_field, open_ports, port_names, port_state

STEPS = (tr('选协议'), tr('填设置'), tr('部署'))
EDIT_STEPS = (tr('改设置'), tr('检查并生效'))


class ProtocolPickerScreen(MScreen):
    """选协议: 回答三个问题, 列表按适合的程度重新排序"""

    RAIL = 'home'
    SUB_TITLE = tr('部署节点')
    AUTO_FOCUS = '#protocols'
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        *[Binding(letter, f"toggle('{key}')", title) for key, letter, title, _ in advice.QUESTIONS],
    ]
    GUIDE = (
        ('#conditions', tr('先说说你的情况'), tr('按 d、w、c 切换, 下面的列表会把最适合的排到前面。')),
        ('#protocols', tr('所有协议'), tr('按 ↑↓ 选择。灰色的不符合你的条件, 但也可以用。「自签」表示没有域名时用自签证书。')),
        ('#protocol-detail', tr('选中的协议'), tr('适合谁、要准备什么。按 Enter 填设置, 大部分都有默认值。')),
    )
    answers = dict(advice.DEFAULTS)     # 记住上一次的选择

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield header()
        yield Stepper(STEPS, 0, id='stepper', classes='stepper')
        with Vertical(id='picker'):
            yield Conditions(self.answers, id='conditions', classes='box')
            with Horizontal(id='picker-main'):
                deployed = Counter(item.protocol.key for item in self.app.setup.nodes if item.protocol)
                yield ProtocolTable(protocols.PROTOCOLS, self.answers, deployed, id='protocols', classes='box')
                yield ProtocolDetail(id='protocol-detail', classes='box')
        yield Footer()

    def on_mount(self):
        self.show_detail()

    @property
    def table(self):
        return self.query_one('#protocols', ProtocolTable)

    @on(Conditions.Changed)
    def _conditions(self):
        type(self).answers = dict(self.query_one('#conditions', Conditions).answers)
        self.table.show(self.answers)

    @on(ProtocolTable.Highlighted)
    def show_detail(self):
        table = self.table
        best = table.chosen == table.order[0] and not advice.unmet(table.chosen, self.answers)
        self.query_one('#protocol-detail', ProtocolDetail).show(table.protocols[table.chosen], self.answers, best)

    @on(ProtocolTable.Chosen)
    def action_choose(self):
        protocol = self.table.protocols[self.table.chosen]
        self.app.push_screen(DeployFormScreen(self.ctx, protocol, values=advice.presets(protocol, self.answers)))

    def action_toggle(self, key):
        self.query_one('#conditions', Conditions).toggle(key)

    def action_answer(self, key, value):
        self.query_one('#conditions', Conditions).answer(key, value)


class DeployFormScreen(MScreen):
    """填设置: 左侧是表单, 右侧讲解当前这一项, 并说明部署后会得到什么

    Args:
        item: 编辑已部署的节点(DeployedListener); 密码和密钥保持不变, 除非改了对应的设置
    """

    RAIL = 'home'
    SUB_TITLE = tr('部署节点')
    BINDINGS = [
        Binding('ctrl+s', 'submit', tr('开始部署')),
        Binding('escape', 'app.pop_screen', tr('返回')),
    ]
    GUIDE = (
        ('#form-box', tr('设置'), tr('按 Tab 换到下一项, 用 ←→ 切换选项。带 * 的必须填, 其它的都有默认值。')),
        ('#field-panel', tr('这一项是什么'), tr('跟着焦点变化: 是什么、怎么选、检查结果。例子可以点一下直接填入。')),
        ('#outcome', tr('部署后会得到'), tr('客户端要连的地址、要放行的端口, 以及会不会影响现有的节点。')),
    )
    CHECKED = ('port', 'domain', 'reality_target', 'camouflage_target')
    DELAY = 0.6             # 停止输入多久后开始检查(秒)
    first = 'port'          # 打开时焦点所在的一项

    def __init__(self, ctx, protocol, values=None, item=None):
        super().__init__()
        self.ctx = ctx
        self.protocol = protocol
        self.item = item
        if item is not None:
            self.fields, self.values = self.edit_form()
        else:
            used = set(ctx.local_ports())
            self.fields = protocol.form_fields()
            self.values = {'name': advice.free_name(protocol.listener_name, [node.name for node in self.known_nodes()]),
                           **advice.default_port(protocol, used), **(values or {})}
        self.error = None
        self.sub_title = protocol.name
        self.findings = {}          # 字段 → 检查结果
        self.pending = {}           # 字段 → 等待检查的定时器
        self.public_ip = next((str(item.state['public_ip']) for item in self.known_nodes()
                               if item.state and item.state.get('public_ip')), None)
        try:
            self.form_ctx = ctx.form_context()
            self.form_ctx.editing = item.name if item else ''
        except ConfigError as e:
            self.form_ctx = None
            self.error = str(e)

    def edit_form(self):
        """编辑节点的字段和取值"""
        opts = self.item.state['options']
        try:
            session = self.ctx.session()
            choices = options.Choices(session.targets(), session.names('sub-rules'))
        except ConfigError:
            choices = options.Choices()
        fields = options.finish(nodes.edit_fields(self.protocol, choices), opts.get('listener'))
        values = nodes.form_values(self.protocol, opts, fields)
        return forms.keep_current(fields, values), values

    def known_nodes(self):
        try:
            return self.ctx.listeners()
        except ConfigError:
            return []

    def compose(self):
        yield header()
        yield Stepper(EDIT_STEPS if self.item else STEPS, 0 if self.item else 1, id='stepper', classes='stepper')
        with Horizontal(id='form-main'):
            with Vertical(id='form-box', classes='box'):
                highlight = protocol_highlight(self.protocol)
                yield Static(ink(code_chip(self.protocol.key), (f" {self.item.name if self.item else self.protocol.name}", "bold $heading"), "  ", highlight, " " if highlight else None,
                                 protocol_tags(self.protocol)), id='form-title')
                if self.error:
                    yield Static(ink((tr('无法读取 config.yaml: {error}').format(error=self.error), "$bad")))
                else:
                    yield FormView(self.form_fields(), self.form_ctx, values=self.values, aside=True, id='form')
            with Vertical(id='form-side'):
                yield FieldPanel(self.protocol, id='field-panel', classes='box')
                yield OutcomePanel(tr('保存后') if self.item else tr('部署后会得到'), id='outcome', classes='box')
        with Horizontal(classes='buttons'):
            yield Static(id='form-progress', classes='hint button-hint')
            yield Button(tr('保存并生效') if self.item else tr('开始部署'), variant='primary', id='submit', disabled=bool(self.error))
            yield Button(tr('返回'), id='cancel')
        yield Footer()

    def form_fields(self):
        """协议的表单; 防火墙会拦截时在端口后面多一项「顺便放行端口」"""
        fields = list(self.fields)
        place = next((index for index, item in enumerate(fields) if item.key == 'port'), None)
        if place is not None:
            fields[place + 1:place + 1] = firewall_field(self.ctx, fields[place].section)
        return fields

    def on_mount(self):
        if self.error:
            return
        self.find_public_ip()
        self.call_after_refresh(self.start_form)

    def start_form(self):
        form = self.form
        form.parts[next(key for key in (self.first, 'port', form.fields[0].key) if key in form.parts)][0].focus()
        for key in self.CHECKED:
            self.schedule(key, 0.05)
        self.show_side()

    @property
    def form(self):
        return self.query_one('#form', FormView)

    @work(thread=True, exclusive=True, group='public-ip', exit_on_error=False)
    def find_public_ip(self):
        found = self.public_ip or self.ctx.public_ip_lookup()
        if found:
            self.app.call_from_thread(self.set_public_ip, found)

    def set_public_ip(self, public_ip):
        changed, self.public_ip = public_ip != self.public_ip, public_ip
        if changed and self.is_attached:
            self.schedule('domain', 0.05)
            self.show_side()

    # ============================= 检查 =============================

    def schedule(self, key, delay=None):
        """停止修改一会儿之后检查这一项"""
        if key in self.pending:
            self.pending.pop(key).stop()
        self.findings.pop(key, None)
        form = self.form
        if key not in form.by_key or not form.by_key[key].is_visible(form.values):
            return
        form.set_note(key, None)
        self.pending[key] = self.set_timer(self.DELAY if delay is None else delay, lambda: self.check(key))

    def check(self, key):
        form = self.form
        value = form.values.get(key)
        if value in (None, '') or forms.validate_field(form.by_key[key], form.values, self.form_ctx):
            return
        if key == 'port':
            name = self.item.name if self.item else form.values.get('name')
            same = next((item for item in self.form_ctx.listeners if item.get('name') == name), None)
            self.show_finding(key, checks.check_port(value, set(self.ctx.local_ports()), self.ctx.proc,
                                                     replacing=bool(same) and main_port(same) == value))
        elif self.ctx.probe is not None:
            self.show_finding(key, checks.BUSY)
            self.check_network(key, str(value).strip())

    @work(thread=True, group='form-check', exit_on_error=False)
    def check_network(self, key, value):
        finding = checks.check_domain(value, self.public_ip, self.ctx.probe) if key == 'domain' else \
            checks.check_website(value, self.ctx.probe)
        self.app.call_from_thread(self.finish_check, key, value, finding)

    def finish_check(self, key, value, finding):
        if self.is_attached and str(self.form.values.get(key)).strip() == value:
            self.show_finding(key, finding)

    def show_finding(self, key, finding):
        self.findings[key] = finding
        self.form.set_note(key, finding.text if finding else None, {'busy': 'faint'}.get(finding.level, finding.level) if finding else '')
        self.show_side()

    # ============================= 右侧的说明 =============================

    @on(FormView.Focused)
    def _field_changed(self, event):
        if type(event) is FormView.Edited and event.key in self.CHECKED + ('security_mode', 'name'):
            for key in (event.key,) if event.key in self.CHECKED else self.CHECKED:
                self.schedule(key)
        self.show_side()

    def show_side(self):
        form = self.form
        field = form.by_key.get(form.current)
        self.query_one('#field-panel', FieldPanel).show(field, dict(form.values), self.findings.get(form.current))
        self.query_one('#outcome', OutcomePanel).show(*self.outcome(form.values))
        self.show_progress()

    def outcome(self, values):
        """部署后会得到什么: ([(名称, 内容)], [(级别, 需要留意的影响)])"""
        port = values.get('port') or "?"
        transports = "+".join(name.upper() for name in self.protocol.port_transports(values))
        tls = values.get('security_mode', self.protocol.security_modes[0] if self.protocol.security_modes else '') == 'tls'
        acme = tls and values.get('cert_type') == 'acme'
        ports = f"{port}/{transports}" + (tr(', 申请证书时还要 80/TCP') if acme else '')
        info = self.ctx.firewall.info
        wall = tr('会自动放行 {ports}') if values.get('open_firewall') else tr('要自己放行 {ports}') if info.filtering else \
            tr('没有开启, 不用管; 云服务商的安全组要放行 {ports}')
        rows = [(tr('地址'), f"{self.public_ip or tr('这台服务器的 IP')}:{port}"), (tr('防火墙'), wall.format(ports=ports)),
                (tr('证书'), (tr('正式证书, 会自动续期') if acme else tr('自签证书, 有效期一年')) if tls else tr('不需要')),
                (tr('看起来像'), advice.appearance(self.protocol, values)),
                (tr('拿到的东西'), tr('客户端用的 YAML') if self.protocol.key in advice.NO_LINK else tr('分享链接、二维码、YAML'))]
        notes = []
        if self.item is not None:
            notes.append(('info', tr('密码和密钥保持不变, 除非你改了它们')))
            notes.append(('warn', tr('改了端口、密码或加密方式之后, 正在用它的设备要更新配置; 用订阅链接的会自动更新')))
        elif any(item.name == values.get('name') for item in self.known_nodes()):
            notes.append(('warn', tr('会替换现有的节点 {name}, 正在用它的设备要重新导入').format(name=values['name'])))
        snapshot = self.app.hub.snapshot
        count = len(snapshot.connections) if snapshot else 0
        if self.app.hub.running:
            notes.append(('info', tr('mihomo 会重启, 现在的 {n} 个连接会断开几秒').format(n=count) if count
                          else tr('mihomo 会重启几秒')))
        if values.get('method') and self.form_ctx.deployment and values['method'] != self.form_ctx.deployment:
            notes.append(('warn', tr('会从 {old} 换成 {new}, 原来的部署会被移除').format(old=self.form_ctx.deployment, new=values['method'])))
        return rows, notes

    def show_progress(self):
        done, total = self.form.progress()
        trouble = next((f"{self.form.by_key[key].label} {finding.text}" for key, finding in self.findings.items()
                        if finding.level == 'bad' and self.form.by_key[key].is_visible(self.form.values)), None)
        if done < total:
            parts = [("○ ", "bold $warn"), (tr('还有 {n} 项必须填').format(n=total - done), "bold $heading")]
        elif trouble:
            parts = [("▲ ", "bold $warn"), (trouble, "bold $heading")]
        else:
            parts = [("✓ ", "bold $ok"), (tr('可以保存了') if self.item else tr('可以部署了'), "bold $heading")]
        self.query_one('#form-progress', Static).update(ink(*parts, ("    " + tr('Tab 下一项 · ←→ 切换选项'), "$muted")))

    def action_example(self, index):
        """填入说明里的例子"""
        panel = self.query_one('#field-panel', FieldPanel)
        if panel.field and index < len(panel.examples):
            self.form.set_value(panel.field.key, panel.examples[index])

    # ============================= 提交 =============================

    @on(Button.Pressed, '#submit')
    def _submit(self):
        self.action_submit()

    @on(Button.Pressed, '#cancel')
    def _cancel(self):
        self.app.pop_screen()

    def action_submit(self):
        if self.error:
            return
        errors = self.form.validate_all()
        if errors:
            self.notify(tr('有 {v0} 项需要修改').format(v0=len(errors)), severity='error')
            return
        self.app.push_screen(DeployProgressScreen(self.ctx, self.protocol, self.form.visible_values(), self.item, self.fields))


class NodeEditScreen(DeployFormScreen):
    """编辑已部署的节点"""

    SUB_TITLE = tr('编辑节点')
    BINDINGS = [Binding('ctrl+s', 'submit', tr('保存并生效'))]
    GUIDE = (
        ('#form-box', tr('这个节点的设置'), tr('和部署时一样的表单, 已经填好了现在的设置。改哪一项就只改哪一项, 密码和密钥不会变。')),
        ('#field-panel', tr('这一项是什么'), tr('跟着焦点变化: 是什么、怎么选、检查结果。例子可以点一下直接填入。')),
        ('#outcome', tr('保存后'), tr('会先检查有没有写错, 再写入并重启 mihomo; 没有成功可以撤销。')),
    )

    def __init__(self, ctx, item, focus='port'):
        super().__init__(ctx, item.protocol, item=item)
        self.sub_title = item.name
        self.first = focus


class DeployProgressScreen(MScreen):
    """执行部署: 左侧是步骤, 右侧成功时是二维码, 失败时说明原因和处理办法; 写入配置之后的失败可以撤销"""

    RAIL = 'home'
    SUB_TITLE = tr('部署节点')
    BINDINGS = [
        Binding('escape', 'back', tr('返回')),
        Binding('l', 'log', tr('日志')),
        Binding('enter', 'main', show=False),
        Binding('c', 'copy', tr('复制')),
        Binding('v', 'qr', tr('二维码'), show=False),
        Binding('y', 'copy_yaml', tr('复制 YAML'), show=False),
        Binding('b', 'subscription', tr('放进客户端配置'), show=False),
        Binding('r', 'retry', tr('再试一次'), show=False),
        Binding('e', 'back', show=False),
        Binding('s', 'retry_self_signed', show=False),
        Binding('z', 'undo', tr('撤销这次部署'), show=False),
    ]

    def __init__(self, ctx, protocol, values, item=None, fields=None):
        """
        Args:
            item: 编辑的节点(DeployedListener), 新部署时为 None; fields 是编辑表单的字段
        """
        super().__init__()
        self.ctx = ctx
        self.protocol = protocol
        self.values = dict(values, method=ctx.deployment() or 'systemd') if item else values
        self.item, self.fields = item, fields
        self.previous = item.state['options'] if item else None
        self.running = True
        self.succeeded = False
        self.opened = []            # 这次部署放行的端口, 撤销时一起关闭
        self.result = self.diagnosis = self.public_ip = None
        self.before = None          # 部署前的 (config.yaml 内容, 状态文件内容)
        self.began = datetime.now().astimezone()
        self.sub_title = protocol.name

    @property
    def busy(self):
        return self.running

    @property
    def stages(self):
        return EDIT_STEPS if self.item else STEPS

    @property
    def node_name(self):
        return self.item.name if self.item else self.values.get('name') or self.protocol.listener_name

    def expected_steps(self):
        """预计会执行的步骤"""
        tls = forms.security_mode(self.protocol, self.values) == 'tls'
        requests = self.protocol.key_requests(self.values)
        if self.item:
            kept = self.protocol.kept_keys(self.previous)
            requests = [request for request in requests if not is_kept(request, kept)]
            before = forms.security_values(self.previous.get('security'))
            tls = tls and any(before.get(key) != self.values.get(key) for key in ('security_mode', 'domain', 'cert_type') if key in self.values)
        steps = [tr('检查运行环境')]
        if self.values.get('method') != 'docker' and not self.ctx.paths.mihomo_bin.exists():
            steps.append(tr('安装 mihomo'))
        if requests:
            steps.append(tr('生成密钥'))
        if any(port_state(self.ctx.firewall.info, port) != OPEN for port in self.needed_ports()):
            steps.append(tr('放行防火墙端口'))
        if tls:
            steps.append(tr('申请 SSL 证书') if self.values.get('cert_type') == 'acme' else tr('生成自签证书'))
        return steps + ([tr('检查有没有写错')] if self.item else []) + [tr('写入配置'), tr('启动服务'), tr('确认端口在监听')]

    def needed_ports(self):
        """要在防火墙放行的端口: 节点的端口, 申请证书时还有 80; 表单里没有选择放行时为空"""
        if not self.values.get('open_firewall'):
            return []
        spans = port_ranges(self.values.get('port')) + port_ranges(self.values.get('more_ports'))
        ports = [(low, high, proto) for low, high in spans for proto in self.protocol.port_transports(self.values)]
        acme = forms.security_mode(self.protocol, self.values) == 'tls' and self.values.get('cert_type') == 'acme'
        return ports + ([(80, 80, 'tcp')] if acme else [])

    def compose(self):
        yield header()
        yield Stepper(self.stages, len(self.stages) - 1, id='stepper', classes='stepper')
        with Horizontal(id='progress-main'):
            yield Timeline((tr('正在更新 {name}') if self.item else tr('正在部署 {name}')).format(name=self.node_name), self.expected_steps(), id='timeline', classes='box')
            yield QRPanel(id='qr', classes='box')
            yield FailurePanel(id='failure', classes='box')
            yield RichLog(id='log', wrap=True, markup=False)
        yield Footer()

    def on_mount(self):
        self.query_one('#log').border_title = tr('详细日志')
        self.query_one('#log').display = self.query_one('#failure').display = False
        self.run_deploy()

    @property
    def timeline(self):
        return self.query_one('#timeline', Timeline)

    # ============================= 部署 =============================

    @work(exclusive=True, group='deploy')
    async def run_deploy(self):
        reporter = DeployReporter(self.app, self.query_one('#log', RichLog), self.timeline)
        workflow = self.ctx.workflow(reporter)
        try:
            method = self.values.get('method') or 'systemd'
            if await asyncio.to_thread(workflow.needs_docker_install, method):
                install = await self.app.push_screen_wait(ConfirmDialog(
                    tr('未检测到 Docker'),
                    tr('选择了 Docker 部署, 但本机没有 Docker 或 Docker Compose。\n是否使用官方脚本 (https://get.docker.com) 安装 Docker?'), tr('安装 Docker')))
                if not install:
                    self.cancelled(tr('已取消: 没有安装 Docker'))
                    return
                await asyncio.to_thread(workflow.install_docker)
            values = {key: value for key, value in self.values.items() if key != 'open_firewall'}
            prepared = await asyncio.to_thread(workflow.prepare, self.protocol, values, self.previous, self.fields)
            if prepared.warnings and not await self.app.push_screen_wait(DeployConfirmDialog(prepared)):
                self.cancelled(tr('已取消, 没有修改任何配置'))
                return
            self.public_ip = (self.item and self.item.state.get('public_ip')) or await asyncio.to_thread(self.ctx.public_ip_lookup) or await self.app.push_screen_wait(InputDialog(
                tr('无法获取公网 IP'), tr('请输入服务器的公网 IP 或域名(用于生成客户端配置):'), placeholder="1.2.3.4"))
            if not self.public_ip:
                self.cancelled(tr('已取消, 没有修改任何配置'))
                return
            reporter.info(tr('服务器地址: {public_ip}').format(public_ip=self.public_ip))
            self.opened = await asyncio.to_thread(open_ports, self.ctx, reporter, self.needed_ports(), self.node_name)
            self.before, self.began = self.remember(), datetime.now().astimezone() - timedelta(seconds=1)
            self.result = await asyncio.to_thread(workflow.deploy, prepared, self.public_ip)
            self.timeline.start(tr('确认端口在监听'))
            port = main_port(self.result.listener)
            running, listening = await asyncio.to_thread(self.verify, prepared.method, port)
            if listening is False:
                written = await asyncio.to_thread(self.new_logs, prepared.method)
                self.fail(diagnose.not_listening(self.node_name, port, written, self.free_port(), self.ctx.proc, running))
            else:
                self.succeed()
        except MScriptError as e:
            reporter.error(str(e))
            if isinstance(e, CommandError) and e.output:
                reporter.output(e.output)
            stage = self.timeline.stage
            blocked = self.ctx.firewall.info.state(80, 'tcp') != OPEN and (80, 80, 'tcp') not in self.opened
            self.fail(await asyncio.to_thread(diagnose.failed, e, stage, self.values, self.public_ip, self.ctx.probe, blocked))
        except Exception as e:
            reporter.error(tr('意外错误: {e!r}').format(e=e))
            reporter.output(traceback.format_exc())
            self.fail(diagnose.failed(e, self.timeline.stage, self.values, self.public_ip, None))

    def new_logs(self, method):
        """这次部署开始之后 mihomo 写的日志"""
        return diagnose.since(self.app.hub.read_logs(method) or [], self.began)

    def verify(self, method, port):
        """启动之后确认节点真的在监听: (服务是否在运行, 是否在监听); 无法判断时后一项为 None

        mihomo 第一次启动可能要先下载数据, 所以服务在运行时多等一会儿; 日志里已经报告监听失败时不再等。
        """
        started, settle = time.monotonic(), self.ctx.settle_seconds
        while True:
            running = service.is_running(method, self.ctx.runner)
            pid = stats.find_process("mihomo", self.ctx.proc) if running else None
            ports = owned_ports(pid, self.ctx.proc) if pid else None
            if ports is not None and port in ports:
                return True, True
            waited = time.monotonic() - started
            if waited >= settle * (15 if running else 3):
                return running, False if not running or ports is not None else None
            if waited >= settle * 2:
                if any(event.query == self.node_name for event in events.digest(self.new_logs(method))):
                    return running, False
                self.app.call_from_thread(self.timeline.say, tr('mihomo 还在准备, 第一次启动要下载数据, 可能要等一会儿'))
            time.sleep(0.5)

    def free_port(self):
        used = set(self.ctx.local_ports()) | {self.values.get('port')}
        return next((port for port in (8443, 2053, 2083, 2087, 2096) if port not in used), None) or random_free_port(used)

    # ============================= 结束 =============================

    def succeed(self):
        self.running, self.succeeded = False, True
        self.app.refresh_setup()
        self.query_one('#stepper', Stepper).set_current(len(self.stages))
        artifacts, listener = self.result.artifacts, self.result.listener
        ports = "/".join(name.upper() for name in artifacts.firewall)
        steps = [tr('手机客户端扫右边的码, 或按 c 复制链接到电脑上') if artifacts.uris else tr('这个协议没有通用链接: 按 y 复制 YAML, 粘贴到客户端配置里'),
                 tr('云服务器的安全组要放行 {port}/{ports}').format(port=listener.get('port'), ports=ports),
                 tr('回首页看它有没有流量, 连不上就按 f 做个体检')]
        following = [item.name for item in self.app.clients.items if item.info.follow]
        if following:
            steps.insert(1, tr('{names} 会自动加上这个节点, 用订阅链接的设备不用再操作').format(names=", ".join(following)))
        copy = [('c', tr('复制链接'), 'copy', True)] if artifacts.uris else [('y', tr('复制 YAML'), 'copy_yaml', True)]
        self.timeline.finish(True, (tr('{name} 已更新') if self.item else tr('{name} 已上线')).format(name=self.node_name), steps,
                             copy + [('b', tr('放进客户端配置'), 'subscription', False), ('enter', tr('回首页'), 'main', False)])
        panel = self.query_one('#qr', QRPanel)
        if artifacts.uris:
            panel.show(artifacts.uris[0])
        else:
            panel.explain(tr('这个协议没有通用的分享链接, 所以没有二维码。按 y 复制 YAML, 放进 mihomo 系客户端的配置里就能用。'))

    def cancelled(self, message):
        self.fail(diagnose.Diagnosis(message, tr('可以回去改设置, 或者直接离开。'), actions=[diagnose.EDIT, diagnose.RETRY]))

    def fail(self, diagnosis):
        self.running, self.diagnosis = False, diagnosis
        if self.written():
            diagnosis.actions.append(('z', tr('撤销这次部署'), tr('恢复到部署前的配置'), 'undo'))
        diagnosis.actions += [('c', tr('复制诊断信息'), tr('发给别人帮忙看'), 'copy'), ('l', tr('看完整日志'), '', 'log')]
        self.query_one('#stepper', Stepper).set_current(len(self.stages) - 1, failed=True)
        self.timeline.finish(False, (tr('{name} 没有更新成功') if self.item else tr('{name} 没有部署成功')).format(name=self.node_name))
        self.query_one('#qr').display = False
        panel = self.query_one('#failure', FailurePanel)
        panel.display = True
        panel.show(diagnosis)
        panel.focus()
        motion.shake(panel)

    # ============================= 撤销 =============================

    def remember(self):
        """部署前的配置和状态文件, 撤销时使用"""
        return tuple(path.read_bytes() if path.exists() else None for path in self.files())

    def files(self):
        return self.ctx.paths.config_file, StateStore(self.ctx.paths.config_dir).path

    def written(self):
        """这次部署已经改动了配置"""
        return self.before is not None and self.remember() != self.before

    def action_undo(self):
        if self.running or self.succeeded or not self.written():
            return
        self.running = True
        self.undo()

    @work(thread=True, exclusive=True, group='deploy')
    def undo(self):
        """写回部署前的内容(当前的 config.yaml 会先备份), 关闭这次放行的端口, 再让服务重新读取"""
        try:
            self.opened = close_ports(self.ctx, self.opened)
            ServerProfile.load(self.ctx.paths.config_dir).backup()
            for path, content in zip(self.files(), self.before):
                if content is None:
                    path.unlink(missing_ok=True)
                else:
                    yamlio.write_text_atomic(path, content.decode('utf-8'), mode=0o600)
            restored = ServerProfile.load(self.ctx.paths.config_dir)
            result = reload_service(self.ctx.paths, self.ctx.runner, restored.data, self.ctx.http_request)
        except (MScriptError, OSError) as e:
            self.app.call_from_thread(self.undone, False, tr('没有恢复成功: {e}').format(e=e))
            return
        message = tr('已恢复到部署前的配置') + f". {result.message}"
        if self.opened:
            message += "\n" + tr('{ports} 还开着, 不需要的话到「防火墙」里关闭').format(ports=port_names(self.opened))
        self.app.call_from_thread(self.undone, True, message, result.ok)

    def undone(self, restored, message, reloaded=True):
        self.running = False
        self.app.refresh_setup()
        self.notify(message, severity='information' if restored and reloaded else 'error' if not restored else 'warning')
        if restored:
            self.app.pop_screen()

    # ============================= 操作 =============================

    def retry(self, **changes):
        """改掉几项设置后重新部署; 表单里的内容同步修改"""
        if self.running or self.succeeded:
            return
        form = next((screen for screen in self.app.screen_stack if isinstance(screen, DeployFormScreen)), None)
        for key, value in changes.items():
            if form is not None and key in form.form.by_key:
                form.form.set_value(key, value)
        self.app.switch_screen(DeployProgressScreen(self.ctx, self.protocol, {**self.values, **changes}, self.item, self.fields))

    def action_retry(self):
        self.retry()

    def action_retry_port(self, port):
        self.retry(port=port)

    def action_retry_self_signed(self):
        if self.diagnosis and any(action == 'retry_self_signed' for *_, action in self.diagnosis.actions):
            self.retry(cert_type='self-signed')

    def action_main(self):
        """Enter: 成功后回首页, 失败时执行推荐的做法"""
        if self.succeeded:
            self.app.home.flow.newest = self.node_name
            back_to_dashboard(self.app)
        elif self.diagnosis:
            self.call_later(self.run_action, self.diagnosis.actions[0][3])

    def action_back(self):
        if self.running:
            self.notify(tr('部署进行中, 请等待完成'), severity='warning')
        elif self.succeeded:
            self.action_main()
        else:
            self.app.pop_screen()

    def action_log(self):
        """展开或收起完整日志"""
        log = self.query_one('#log')
        log.display = not log.display
        self.query_one('#qr').display = not log.display and self.diagnosis is None
        self.query_one('#failure').display = not log.display and self.diagnosis is not None

    def action_copy(self):
        if self.succeeded and self.result.artifacts.uris:
            self.app.copy_to_clipboard("\n".join(self.result.artifacts.uris))
            self.notify(tr('到客户端里选「从剪贴板导入」就能用'), title=tr('已复制 {name} 的链接').format(name=self.node_name))
        elif self.succeeded:
            self.action_copy_yaml()
        elif self.diagnosis:
            log = "\n".join(line.text for line in self.query_one('#log', RichLog).lines)
            self.app.copy_to_clipboard("\n".join([
                f"MScript · {self.protocol.name} · {self.node_name} · {self.values.get('port')}", self.diagnosis.title, self.diagnosis.text,
                self.diagnosis.raw, "", log]))
            self.notify(tr('已复制诊断信息, 发送前请看一眼里面有没有不想公开的内容'))

    def action_copy_yaml(self):
        if self.succeeded:
            self.app.copy_to_clipboard(yamlio.dump_block(self.result.artifacts.proxies))
            self.notify(tr('粘贴到 mihomo 配置文件的 proxies 下面'), title=tr('已复制 {name} 的 YAML').format(name=self.node_name))

    def action_qr(self):
        if self.succeeded and self.result.artifacts.uris:
            self.app.push_screen(QRDialog(f"{self.protocol.name} · {self.node_name}", self.result.artifacts.uris))

    def action_subscription(self):
        """去客户端工作区: 跟随服务器的配置已经有这个节点了, 还没有配置时可以新建"""
        if self.succeeded:
            self.app.clients.refresh()
            self.app.action_section('profiles')
