"""配置模块: 各模块入口、草稿状态; 应用修改(差异 → mihomo -t 校验 → 写入 → 重新加载); 备份与撤销"""

from __future__ import annotations

from mscript.i18n import tr

from datetime import datetime

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, DataTable, Footer, Static

from ...core.errors import ConfigError, MScriptError
from ...system import apply
from ..cards import Card, CardGrid
from ..dialogs import ConfirmDialog
from .. import motion
from .. import changes
from ..base import MScreen
from ..changes import ChangesPanel
from ..components import HintBar, hint_bar, section_title
from ..theme import BLUE, GREEN, ORANGE, PURPLE, RED, TEAL, tone
from ..cells import clip
from ..ruletext import set_label
from ..visual import chip, diff_text, ink, lines, relative_time
from ..widgets import header

# (键, 名称, 说明)
MODULES = (
    ('wizard', tr('分流向导'), tr('选好网站和线路就行, 不用自己写规则')),
    ('overview', tr('分流图'), tr('看流量经过哪条规则、去了哪, 可以直接改')),
    ('rules', tr('规则'), tr('所有规则的列表, 从上往下第一条符合的生效')),
    ('rule-providers', tr('规则集合'), tr('别人整理好的网站名单, 如 Netflix、广告')),
    ('sub-rules', tr('子规则'), tr('把一组规则打包, 给别的规则使用')),
    ('proxies', tr('线路'), tr('WARP 或别的服务器, 可以粘贴分享链接添加')),
    ('proxy-groups', tr('代理组'), tr('几条线路放在一起, 手动选或自动挑最快的')),
    ('proxy-providers', tr('代理集合'), tr('从订阅地址或文件读取一批线路')),
    ('inbounds', tr('入站'), tr('节点、本地代理、透明代理: 流量从哪里进来')),
    ('ports', tr('本地代理和登录'), tr('给浏览器和局域网设备用的端口, 以及密码')),
    ('tunnels', tr('端口转发'), tr('把一个端口的流量转发到固定的地址')),
    ('general', tr('常规设置'), tr('运行模式、日志、IPv6 和连接方式')),
    ('controller', tr('控制器和网页面板'), tr('实时数据、热重载和网页面板')),
    ('hosts', "hosts", tr('指定域名对应的 IP')),
    ('ntp', tr('时间同步'), tr('系统时间不准时使用网络时间')),
    ('certs', tr('证书'), tr('控制器的证书和额外信任的证书')),
    ('geo', tr('Geo 数据'), tr('GEOIP 和 GEOSITE 规则使用的数据')),
    ('storage', tr('缓存和实验功能'), tr('重启后保留什么, 以及实验选项')),
    ('dns', "DNS", tr('用哪些服务器查询域名')),
    ('tun', "TUN", tr('让这台服务器自己的流量也走代理')),
    ('sniffer', tr('嗅探'), tr('从流量里认出访问的域名, 让规则更准')),
    ('raw', tr('其它模块'), tr('直接编辑 YAML, 给熟悉 mihomo 的人用')),
    ('backups', tr('备份与撤销'), tr('改坏了可以回到之前的配置')),
)
MODULE_ICONS = {
    'wizard': "✦", 'overview': "◉", 'rules': "≣", 'rule-providers': "▤", 'sub-rules': "↳", 'proxies': "⇄",
    'proxy-groups': "◎", 'proxy-providers': "≡", 'general': "◆", 'dns': "◍", 'tun': "◫", 'sniffer': "◌",
    'raw': "{}", 'backups': "↺", 'inbounds': "⇥", 'ports': "▣", 'tunnels': "⇢", 'controller': "▦", 'hosts': "≔", 'ntp': "◷", 'certs': "▧",
    'geo': "◐", 'storage': "◧",
}
# (名称, 颜色, 包含的模块)
MODULE_SECTIONS = (
    (tr('分流'), RED, ('wizard', 'overview', 'rules', 'rule-providers', 'sub-rules')),
    (tr('出站'), BLUE, ('proxies', 'proxy-groups', 'proxy-providers')),
    (tr('入站'), ORANGE, ('inbounds', 'ports', 'tunnels')),
    (tr('域名解析'), TEAL, ('dns', 'hosts', 'sniffer')),
    (tr('基础设置'), PURPLE, ('general', 'controller', 'tun', 'ntp', 'certs', 'geo', 'storage')),
    (tr('工具'), GREEN, ('backups', 'raw')),
)
# 一个表单就能编辑的模块, 见 core.settings.SECTIONS
SETTINGS = ('general', 'ports', 'controller', 'dns', 'hosts', 'ntp', 'certs', 'geo', 'storage', 'tun', 'sniffer')
MODULE_NAMES = {key: (name, description) for key, name, description in MODULES}


def module_screen(app, ctx, key):
    """配置模块对应的屏幕; config.yaml 无法解析时提示错误并返回 None"""
    from .collections import (GroupsScreen, InboundsScreen, ProxiesScreen, ProxyProvidersScreen, RuleProvidersScreen, SubRulesScreen,
                              TunnelsScreen)
    from .overview import OverviewScreen
    from .rules import RulesScreen
    from .settings import RawSectionsScreen, SettingsScreen
    from .wizard import RouteWizardScreen
    screens = {
        'wizard': lambda: RouteWizardScreen(ctx),
        'overview': lambda: OverviewScreen(ctx),
        'proxies': lambda: ProxiesScreen(ctx),
        'proxy-providers': lambda: ProxyProvidersScreen(ctx),
        'proxy-groups': lambda: GroupsScreen(ctx),
        'rule-providers': lambda: RuleProvidersScreen(ctx),
        'rules': lambda: RulesScreen(ctx),
        'sub-rules': lambda: SubRulesScreen(ctx),
        'inbounds': lambda: InboundsScreen(ctx),
        'tunnels': lambda: TunnelsScreen(ctx),
        **{name: lambda name=name: SettingsScreen(ctx, name) for name in SETTINGS},
        'raw': lambda: RawSectionsScreen(ctx),
        'backups': lambda: BackupsScreen(ctx),
    }
    if ctx.scope == 'client':
        from . import clients
        screens.update({
            'overview': lambda: clients.RoutesScreen(ctx), 'proxies': lambda: clients.NodesScreen(ctx),
            'proxy-groups': lambda: clients.GroupsPage(ctx), 'general': lambda: SettingsScreen(ctx, 'client-general'),
            'backups': lambda: clients.ClientBackupsScreen(ctx)})
    try:
        return screens[key]()
    except ConfigError as e:
        app.notify(tr('读不出配置: {e}').format(e=e), severity='error')
        return None


def open_apply(app):
    """有未应用的修改时打开应用页面"""
    ctx = app.active
    try:
        session = ctx.session()
    except ConfigError as e:
        app.notify(tr('读不出配置: {e}').format(e=e), severity='error')
        return
    if not session.dirty:
        app.notify(tr('没有需要保存的修改') if ctx.scope == 'client' else tr('草稿中没有未应用的修改'), severity='warning')
        return
    if ctx.scope == 'client':
        from .clients import ClientApplyScreen
        app.push_screen(ClientApplyScreen(ctx))
        return
    app.push_screen(ApplyScreen(ctx))


def diff_stats(diff):
    added = sum(1 for line in diff.splitlines() if line.startswith('+') and not line.startswith('+++'))
    removed = sum(1 for line in diff.splitlines() if line.startswith('-') and not line.startswith('---'))
    return added, removed


APPLY_STEPS = (tr('看看改了什么'), tr('检查有没有写错'), tr('写入'), tr('生效'))


def apply_pipeline(current, failed=False, warn=None, steps=APPLY_STEPS):
    """应用修改的流程条: 已完成 ✓ / 当前步骤 / 未开始; failed 时当前步骤标为失败"""
    parts = []
    for index, step in enumerate(steps):
        if index:
            parts.append((" ━━━ ", "$ok" if index <= current and not (failed and index == current) else "$rule"))
        if index < current:
            symbol, style = ("!", "bold $on-signal on $warn") if warn == index else ("✓", "bold $surface on $ok")
            parts += [(f" {symbol} ", style), (f" {step}", "$heading")]
        elif index == current and failed:
            parts += [(" ✗ ", "bold $on-bad on $bad"), (f" {step}", "bold $bad")]
        elif index == current:
            parts += [(f" {index + 1} ", "bold $on-signal on $signal"), (f" {step}", "bold $heading")]
        else:
            parts += [(f" {index + 1} ", "$faint on $track"), (f" {step}", "$faint")]
    return ink(*parts)


def diff_summary(diff, text=''):
    """差异摘要: +新增 -删除 行数和比例条, 以及改动的顶层配置段; text 是修改后的完整内容"""
    added, removed = diff_stats(diff)
    total = added + removed or 1
    width = 20
    plus = round(added / total * width)
    parts = [(f" +{added} ", "bold $surface on $ok"), " ", (f" -{removed} ", "bold $on-bad on $bad"), "  ",
             ("█" * plus, "$ok"), ("█" * (width - plus), "$bad")]
    sections = changed_sections(diff, text)
    if sections:
        parts += [("   " + tr('改动的部分: '), "$muted"), (", ".join(sections), "bold $heading")]
    return ink(*parts)


def changed_sections(diff, text=''):
    """差异涉及的顶层配置键(按出现顺序); text 是修改后的完整内容, 用来找出一段差异开头所在的键"""
    import re
    keys, current = [], None
    for line in text.splitlines():
        match = re.match(r'^([A-Za-z0-9_-]+):', line)
        current = match.group(1) if match else current
        keys.append(current)
    sections, current = [], None
    for line in diff.splitlines():
        if line.startswith(('+++', '---')):
            continue
        start = re.match(r'^@@ -\d+(?:,\d+)? \+(\d+)', line)
        if start:
            before = int(start.group(1)) - 2
            current = keys[before] if 0 <= before < len(keys) else None
            continue
        body = line[1:] if line[:1] in '+- ' else line
        match = re.match(r'^([A-Za-z0-9_-]+):', body)
        if match:
            current = match.group(1)
        if line[:1] in '+-' and current and current not in sections:
            sections.append(current)
    return sections[:8]


def module_card(key, color, state='', text=None, width=60):
    """名称、说明和现在的状态, 各占一行; text 是 (名称, 说明), 不给出时使用 MODULES 中的"""
    name, description = text or MODULE_NAMES[key]
    return lines(ink(chip(MODULE_ICONS[key], color), (f" {name}", "bold $heading")), ink((clip(description, width), "$muted")),
                 ink((clip(state, width), "$faint" if state in (tr('还没有'), tr('未开启')) else "$key")))


def module_state(key, session, setup):
    """配置模块现在的状态, 如 '3 条: WARP, hk-relay, jp-relay'"""
    data = session.data

    def names(section, template):
        found = list(session.names(section))
        if section == 'rule-providers':
            found = [set_label(name) for name in found]
        return template.format(n=len(found)) + (": " + ", ".join(found) if found else '') if found else tr('还没有')
    if key in ('proxies', 'proxy-groups', 'proxy-providers', 'rule-providers', 'sub-rules'):
        return names(key, tr('{n} 条') if key == 'proxies' else tr('{n} 个'))
    if key in ('rules', 'overview'):
        return tr('{n} 条规则').format(n=len(session.rules())) if session.rules() else tr('还没有')
    if key == 'general':
        return " · ".join((tr('模式 {mode}').format(mode=data.get('mode') or 'rule'), tr('日志 {level}').format(level=data.get('log-level') or 'info')))
    if key == 'controller':
        parts = [tr('实时数据已开启') if data.get('external-controller') else tr('实时数据未开启')]
        return " · ".join(parts + ([tr('有网页面板')] if data.get('external-ui') else []))
    if key == 'inbounds':
        found = session.names('listeners')
        return tr('{n} 个').format(n=len(found)) + ": " + ", ".join(str(name) for name in found) if found else tr('还没有')
    if key == 'ports':
        ports = [str(data[name]) for name in ('mixed-port', 'port', 'socks-port', 'redir-port', 'tproxy-port') if data.get(name)]
        if not ports:
            return tr('未开启')
        return tr('端口 {port}').format(port=", ".join(ports)) + " · " + (tr('有密码') if data.get('authentication') else tr('没有密码'))
    if key in ('tunnels', 'hosts'):
        count = len(data.get(key) or ())
        return tr('{n} 条').format(n=count) if count else tr('还没有')
    if key == 'ntp':
        ntp = data.get('ntp') or {}
        return str(ntp.get('server') or tr('已开启')) if ntp.get('enable') else tr('未开启')
    if key == 'certs':
        tls = data.get('tls') or {}
        return tr('控制器有证书') if tls.get('certificate') else tr('{n} 个').format(n=len(tls['custom-certifactes'])) if tls.get('custom-certifactes') else tr('还没有')
    if key == 'geo':
        return tr('自动更新') if data.get('geo-auto-update') else tr('不自动更新')
    if key == 'storage':
        profile = data.get('profile') or {}
        return tr('记住代理组的选择') if profile.get('store-selected', True) else tr('不记住选择')
    if key in ('dns', 'tun', 'sniffer'):
        section = data.get(key) or {}
        enabled = bool(section.get('enable')) if hasattr(section, 'get') else False
        mode = f" · {section.get('enhanced-mode')}" if enabled and key == 'dns' and section.get('enhanced-mode') else ''
        return (tr('已开启') + mode) if enabled else tr('未开启')
    if key == 'backups' and setup.backups:
        moment = setup.backups[0][1]
        return tr('{n} 份, 最近一份 {time}').format(n=len(setup.backups), time=relative_time(moment.isoformat()) if moment else "—")
    return ''


class ConfigHubScreen(MScreen):
    SECTION = 'modules'
    SUB_TITLE = tr('配置')
    GROUPS = MODULE_SECTIONS
    TEXTS = {}              # 与 MODULES 不同的名称和说明: 模块 → (名称, 说明)
    HINT = tr('改动先放在草稿里, 不会马上生效; 按 a 检查一遍再应用。方向键选择, Enter 打开')
    CLEAN, DIRTY, APPLY = tr('○ 没有未应用的修改'), tr('● 草稿中有未应用的修改'), tr('应用修改 (a)')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('a', 'apply', tr('应用修改')),
        Binding('x', 'discard', tr('放弃修改')),
        Binding('b', 'backups', tr('备份与撤销')),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.error = None
        try:
            self.session = ctx.session()
        except ConfigError as e:
            self.session = None
            self.error = str(e)

    def compose(self):
        yield header()
        if self.error:
            yield Static(ink((tr('无法读取 config.yaml: {error}').format(error=self.error), "$bad")), classes='panel')
            yield Footer()
            return
        with Horizontal(id='draft-bar'):
            yield Static(id='draft')
            yield Button(self.APPLY, variant='success', id='draft-apply')
            yield Button(tr('放弃 (x)'), variant='error', id='draft-discard')
        with VerticalScroll(id='modules'):
            for title, color, keys in self.GROUPS:
                yield Static(section_title(title, color), classes='section-title')
                yield CardGrid(*[Card(key, '', id=f"module-{key}", classes='card module-card') for key in keys],
                               card_width=36, card_height=5, classes='module-grid')
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        if not self.error:
            self.query_one('#hint', Static).update(self.HINT)
            self.refresh_view()
            self.query_one('.module-grid', CardGrid).focus_first()

    def on_resize(self):
        """卡片的宽度确定之后, 按宽度截短文字"""
        if not self.error:
            self.call_after_refresh(self.refresh_view)

    def restyle(self):
        if not self.error:
            self.refresh_view()

    def on_screen_resume(self):
        if not self.error:
            self.refresh_view()

    def state_text(self, key):
        """一个模块现在的状态"""
        return module_state(key, self.session, self.app.setup)

    def refresh_view(self):
        session = self.session
        for _, color, keys in self.GROUPS:
            for key in keys:
                card = self.query_one(f"#module-{key}", Card)
                card.update(module_card(key, color, self.state_text(key), self.TEXTS.get(key), max(card.content_size.width, 30)))
        draft = self.query_one('#draft', Static)
        bar = self.query_one('#draft-bar')
        dirty = session.dirty
        bar.set_class(dirty, '-dirty')
        self.query_one('#draft-apply').display = dirty
        self.query_one('#draft-discard').display = dirty
        if dirty:
            added, removed = diff_stats(session.diff())
            draft.update(ink(("▶ ", "bold $on-signal"), (self.DIRTY, "bold $on-signal"), "   ",
                             (f"+{added} -{removed}", "bold $on-signal"), (tr(' 行'), "$on-signal")))
        else:
            draft.update(ink((self.CLEAN, "bold $ok"), "   ", (str(session.path), "$muted")))

    @on(Card.Selected, '.module-grid Card')
    def _open(self, event):
        self.open_module(event.card.key)

    @on(Button.Pressed, '#draft-apply')
    def _apply_pressed(self):
        self.action_apply()

    @on(Button.Pressed, '#draft-discard')
    def _discard_pressed(self):
        self.action_discard()

    def open_module(self, key):
        self.app.open_module(key)

    def action_apply(self):
        if self.session is not None:
            open_apply(self.app)

    def action_discard(self):
        if self.session is None or not self.session.dirty:
            self.notify(tr('没有未应用的修改'), severity='warning')
            return

        def confirmed(ok):
            if ok:
                try:
                    self.session.reload()
                except ConfigError as e:
                    self.notify(str(e), severity='error')
                self.refresh_view()
                self.notify(tr('已放弃所有未应用的修改'))
        self.app.push_screen(ConfirmDialog(tr('放弃修改'), tr('放弃草稿中所有未应用的修改?'), tr('放弃'), danger=True), confirmed)

    def action_backups(self):
        self.app.push_screen(BackupsScreen(self.ctx))


class ApplyScreen(MScreen):
    """改了什么 → 用 mihomo 检查 → 写入 → 重新加载"""

    RAIL = 'modules'
    SUB_TITLE = tr('应用修改')
    STEPS = APPLY_STEPS
    WRITE_LABEL = tr('写入并重新加载')
    BINDINGS = [Binding('escape', 'app.pop_screen', tr('返回'))]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()
        self.text = self.session.candidate_text()
        self.check = None
        self.done = False

    def pipeline(self, current, **options):
        self.query_one('#pipeline', Static).update(apply_pipeline(current, steps=self.STEPS, **options))

    def write(self):
        """写入并让它生效(在工作线程中调用), 返回 (备份文件, ReloadResult)

        Raises:
            MScriptError
        """
        backup = apply.commit(self.session)
        return backup, apply.reload_service(self.ctx.paths, self.ctx.runner, self.session.data)

    def compose(self):
        yield header()
        yield Static(apply_pipeline(1, steps=self.STEPS), id='pipeline', classes='pipeline')
        with Horizontal(classes='compare'):
            yield ChangesPanel(id='changes', classes='box')
            with VerticalScroll(id='diff-box'):
                yield Static(diff_summary(self.session.diff(), self.session.candidate_text()), id='diff-summary')
                yield Static(diff_text(self.session.diff()), id='diff')
        yield Static(ink((tr('正在用 mihomo -t 校验修改后的配置…'), "$muted")), id='check', classes='panel')
        with Horizontal(classes='buttons'):
            yield Button(self.WRITE_LABEL, variant='primary', id='apply', disabled=True)
            yield Button(tr('返回'), id='back')
        yield Footer()

    def on_mount(self):
        self.query_one('#diff-box').border_title = tr('文件差异')
        self.query_one('#check').border_title = tr('校验结果')
        self.query_one('#changes', ChangesPanel).show(changes.explain(self.session.file_text, self.text))
        self.run_check()

    @work(thread=True, exclusive=True, group='apply-check')
    def run_check(self):
        result = apply.check_text(self.text, self.ctx.paths, self.ctx.runner)
        self.app.call_from_thread(self.show_check, result)

    def show_check(self, result):
        self.check = result
        label = self.query_one('#check', Static)
        button = self.query_one('#apply', Button)
        if result.ok is True:
            label.update(lines(ink((" ✓ ", "bold $surface on $ok"), (" " + tr('✓ 校验通过').lstrip('✓ '), "bold $ok")),
                               ink((result.output, "$muted"))))
            button.disabled = False
            button.focus()
            self.pipeline(2)
        elif result.ok is None:
            label.update(lines(ink((" ! ", "bold $on-signal on $warn"), (" " + tr('! 未校验: ').lstrip('! '), "bold $warn"),
                                   (result.output, "$foreground")),
                               ink((tr('\n写入后如果 mihomo 无法启动, 可以在「备份与撤销」中恢复').strip(), "$muted"))))
            button.disabled = False
            self.pipeline(2, warn=1)
        else:
            label.update(lines(ink((" ✗ ", "bold $on-bad on $bad"), (" " + tr('✗ 校验失败, 请修改后重试:').lstrip('✗ '), "bold $bad")),
                               ink((result.output, "$foreground"))))
            button.disabled = True
            self.pipeline(1, failed=True)
            motion.shake(label)

    @on(Button.Pressed, '#back')
    def _back(self):
        self.app.pop_screen()

    @on(Button.Pressed, '#apply')
    def _apply(self):
        self.query_one('#apply', Button).disabled = True
        self.run_apply()

    @work(thread=True, exclusive=True, group='apply-write')
    def run_apply(self):
        try:
            backup, reload = self.write()
        except (MScriptError, OSError) as e:
            self.app.call_from_thread(self.finish, None, None, str(e))
            return
        self.app.call_from_thread(self.finish, backup, reload, None)

    def finish(self, backup, reload, error):
        label = self.query_one('#check', Static)
        if error:
            label.update(ink((tr('✗ 写入失败: {error}').format(error=error), "bold $bad")))
            self.pipeline(2, failed=True)
            motion.shake(label)
            return
        self.done = True
        self.app.refresh_setup()
        rows = [ink((tr('✓ 已写入 {name}').format(name=self.session.path.name), "bold $ok"))]
        if backup:
            rows.append(ink((tr('\n原配置已备份到 {backup}').format(backup=backup).strip(), "$muted")))
        rows.append(ink((reload.message, "bold $ok" if reload.ok else "bold $bad")))
        label.update(lines(*rows))
        self.pipeline(4 if reload.ok else 3, failed=not reload.ok)
        motion.flash(label, "$ok" if reload.ok else "$bad", level='full')
        self.query_one('#back', Button).label = tr('完成')
        self.notify(reload.message, severity='information' if reload.ok else 'error')


class BackupsScreen(MScreen):
    """历史备份: 选中一个就能看到恢复后会改什么"""

    RAIL = 'modules'
    SUB_TITLE = tr('备份与撤销')
    INTRO = tr('每次部署节点、应用修改之前都会自动备份。选一个时间点, 右边会告诉你恢复后会变成什么样')
    BINDINGS = [Binding('escape', 'app.pop_screen', tr('返回'))]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()

    def compose(self):
        yield header()
        yield Static(self.INTRO, classes='hint')
        with Horizontal(classes='compare'):
            yield DataTable(id='backups', cursor_type='row', zebra_stripes=True)
            yield ChangesPanel(tr('恢复后会怎样'), tr('和现在的配置一样'), id='changes', classes='box')
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#backups', DataTable).add_columns("", tr('备份时间'), tr('多久之前'), tr('大小'))
        self.load()

    def load(self):
        table = self.query_one('#backups', DataTable)
        table.clear()
        self.backups = self.session.profile.list_backups()
        sizes = [path.stat().st_size for path in self.backups]
        peak = max(sizes or [1])
        for index, path in enumerate(self.backups):
            moment = datetime.fromtimestamp(path.stat().st_mtime)
            stamp = moment.strftime("%Y-%m-%d %H:%M:%S")
            marker = Text("●" if index == 0 else "│", style=tone('focus') if index == 0 else tone('rule'))
            size = Text(f"{sizes[index]:>8} ", style=tone('foreground'))
            size.append("▮" * max(1, round(sizes[index] / peak * 8)), style=tone('muted'))
            table.add_row(marker, Text(stamp, style=f"bold {tone('heading')}"),
                          Text(relative_time(moment), style=tone('muted')), size, key=str(index))
        hint = self.query_one('#hint', HintBar)
        if not self.backups:
            hint.urgent(tr('还没有备份: 部署节点、应用修改或恢复备份时会自动备份'))
        else:
            hint.calm(tr('共 {v0} 个备份 · 最近一次 {v1} · Enter 查看差异并恢复').format(
                v0=len(self.backups), v1=relative_time(datetime.fromtimestamp(self.backups[0].stat().st_mtime))))

    @on(DataTable.RowHighlighted, '#backups')
    def _highlighted(self, event):
        index = event.cursor_row
        if index < len(self.backups):
            text = self.backups[index].read_bytes().decode('utf-8')
            self.query_one('#changes', ChangesPanel).show(changes.explain(self.session.file_text, text))

    def preview(self, backup):
        return BackupPreviewScreen(self.ctx, backup)

    @on(DataTable.RowSelected)
    def _selected(self, event):
        self.app.push_screen(self.preview(self.backups[int(event.row_key.value)]))


class BackupPreviewScreen(MScreen):
    RAIL = 'modules'
    SUB_TITLE = tr('备份与撤销')
    QUESTION = tr('用这个备份替换当前的 config.yaml 并重新加载服务?\n当前配置会先备份, 恢复操作也可以再撤销。')
    BINDINGS = [Binding('escape', 'app.pop_screen', tr('返回'))]

    def __init__(self, ctx, backup):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()
        self.backup = backup

    def compose(self):
        diff = apply.backup_diff(self.session, self.backup)
        yield header()
        yield Static(tr('恢复到 {name}').format(name=self.backup.name), classes='screen-title')
        yield Static(tr('下面是 当前配置 → 备份 的差异(恢复后配置会变成备份的内容)'), classes='hint')
        yield Static(diff_summary(diff, self.backup.read_bytes().decode('utf-8')) if diff else '', classes='hint')
        with VerticalScroll(id='diff-box'):
            yield Static(diff_text(diff) if diff else ink((tr('与当前配置相同'), "$muted")), id='diff')
        yield Static('', id='result', classes='panel')
        with Horizontal(classes='buttons'):
            yield Button(tr('恢复此备份'), variant='error', id='restore', disabled=not diff)
            yield Button(tr('返回'), id='back')
        yield Footer()

    def on_mount(self):
        self.query_one('#result').display = False

    @on(Button.Pressed, '#back')
    def _back(self):
        self.app.pop_screen()

    @on(Button.Pressed, '#restore')
    def _restore(self):
        message = self.QUESTION
        if self.session.dirty:
            message += tr('\n草稿中未应用的修改会被丢弃。')

        def confirmed(ok):
            if ok:
                self.query_one('#restore', Button).disabled = True
                self.run_restore()
        self.app.push_screen(ConfirmDialog(tr('恢复备份'), message, tr('恢复'), danger=True), confirmed)

    def reload(self):
        """恢复之后让它生效(在工作线程中调用), 返回 ReloadResult"""
        return apply.reload_service(self.ctx.paths, self.ctx.runner, self.session.data)

    @work(thread=True, exclusive=True, group='restore-backup')
    def run_restore(self):
        try:
            apply.restore_backup(self.session, self.backup)
        except (OSError, MScriptError) as e:
            self.app.call_from_thread(self.finish, None, str(e))
            return
        self.app.call_from_thread(self.finish, self.reload(), None)

    def finish(self, reload, error):
        result = self.query_one('#result', Static)
        result.display = True
        if error:
            result.update(ink((tr('✗ 恢复失败: {error}').format(error=error), "bold $bad")))
            motion.shake(result)
            return
        result.update(lines(ink((tr('✓ 已恢复备份\n').strip(), "bold $ok")),
                            ink((reload.message, "$ok" if reload.ok else "bold $bad"))))
        motion.flash(result, "$ok", level='full')
        self.app.refresh_setup()
        self.notify(tr('已恢复备份'))
