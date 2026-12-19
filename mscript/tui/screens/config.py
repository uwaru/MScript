"""配置模块: 各模块入口、草稿状态; 应用修改(差异 → mihomo -t 校验 → 写入 → 重新加载); 备份与撤销"""

from __future__ import annotations

from mscript.i18n import tr

from datetime import datetime

from rich.syntax import Syntax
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
from ..base import MScreen
from ..components import HintBar, hint_bar, section_title
from ..theme import tone
from ..visual import TAG_COLORS, ink, lines, relative_time
from ..widgets import header

# (键, 名称, 说明)
MODULES = (
    ('wizard', tr('分流向导'), tr('选择规则集合和出站, 一步生成 rule-providers 和 rules')),
    ('overview', tr('分流总览'), tr('图形化查看流量的去向: 规则 → 出站 → 代理')),
    ('rules', tr('规则'), tr('查看、新增、修改、排序所有规则')),
    ('rule-providers', tr('规则集合'), tr('预设 Geo / SukkaW 规则集, 或自定义')),
    ('sub-rules', tr('子规则'), tr('独立的规则组, 用 SUB-RULE 进入')),
    ('proxies', tr('出站代理'), tr('WARP、其它服务器等出站; 可从分享链接或订阅导入')),
    ('proxy-groups', tr('代理组'), tr('手动选择、自动测速、故障转移、负载均衡')),
    ('proxy-providers', tr('代理集合'), tr('订阅地址或文件中的一组代理')),
    ('general', tr('常规设置'), tr('运行模式、日志、IPv6、外部控制器')),
    ('dns', "DNS", tr('fake-ip / redir-host 模板, 上游服务器')),
    ('tun', "TUN", tr('虚拟网卡接管流量')),
    ('sniffer', tr('嗅探'), tr('从流量中识别域名')),
    ('raw', tr('其它模块'), tr('用 YAML 编辑任意顶层配置(hosts、tunnels 等)')),
    ('subscription', tr('订阅链接'), tr('把客户端配置变成 HTTPS 订阅链接和二维码, 可选 age 加密')),
    ('export', tr('客户端配置'), tr('用已部署的节点生成完整的客户端配置并导出')),
    ('backups', tr('备份与撤销'), tr('查看历史备份, 恢复到修改之前')),
)
MODULE_ICONS = {
    'wizard': "✦", 'overview': "◉", 'rules': "≣", 'rule-providers': "▤", 'sub-rules': "↳", 'proxies': "⇄",
    'proxy-groups': "◎", 'proxy-providers': "☰", 'general': "◆", 'dns': "◍", 'tun': "◫", 'sniffer': "◌",
    'raw': "{}", 'export': "⇩", 'backups': "↺", 'subscription': "⇪",
}
MODULE_SECTIONS = (
    (tr('分流'), ('wizard', 'overview', 'rules', 'rule-providers', 'sub-rules'), "#CF302B"),
    (tr('出站'), ('proxies', 'proxy-groups', 'proxy-providers'), "#155CCA"),
    (tr('基础设置'), ('general', 'dns', 'tun', 'sniffer', 'raw'), "#7B3FB5"),
    (tr('工具'), ('subscription', 'export', 'backups'), "#007555"),
)
COUNTED = {'proxies', 'proxy-providers', 'proxy-groups', 'rule-providers', 'sub-rules'}
MODULE_NAMES = {key: (name, description) for key, name, description in MODULES}


def module_screen(app, key):
    """配置模块对应的屏幕; config.yaml 无法解析时提示错误并返回 None"""
    from .collections import (GroupsScreen, ProxiesScreen, ProxyProvidersScreen, RuleProvidersScreen,
                              SubRulesScreen)
    from .export import ClientExportScreen
    from .overview import OverviewScreen
    from .rules import RulesScreen
    from .settings import RawSectionsScreen, SettingsScreen
    from .subscription import SubscriptionScreen
    from .wizard import RouteWizardScreen
    ctx = app.ctx
    screens = {
        'wizard': lambda: RouteWizardScreen(ctx),
        'overview': lambda: OverviewScreen(ctx),
        'proxies': lambda: ProxiesScreen(ctx),
        'proxy-providers': lambda: ProxyProvidersScreen(ctx),
        'proxy-groups': lambda: GroupsScreen(ctx),
        'rule-providers': lambda: RuleProvidersScreen(ctx),
        'rules': lambda: RulesScreen(ctx),
        'sub-rules': lambda: SubRulesScreen(ctx),
        'general': lambda: SettingsScreen(ctx, 'general'),
        'dns': lambda: SettingsScreen(ctx, 'dns'),
        'tun': lambda: SettingsScreen(ctx, 'tun'),
        'sniffer': lambda: SettingsScreen(ctx, 'sniffer'),
        'raw': lambda: RawSectionsScreen(ctx),
        'export': lambda: ClientExportScreen(ctx),
        'subscription': lambda: SubscriptionScreen(ctx),
        'backups': lambda: BackupsScreen(ctx),
    }
    try:
        return screens[key]()
    except ConfigError as e:
        app.notify(tr('无法读取 config.yaml: {e}').format(e=e), severity='error')
        return None


def open_apply(app):
    """有未应用的修改时打开应用页面"""
    try:
        session = app.ctx.session()
    except ConfigError as e:
        app.notify(tr('无法读取 config.yaml: {e}').format(e=e), severity='error')
        return
    if not session.dirty:
        app.notify(tr('草稿中没有未应用的修改'), severity='warning')
        return
    app.push_screen(ApplyScreen(app.ctx))


def diff_view(diff):
    return Syntax(diff, 'diff', theme='ansi_dark', background_color='default', word_wrap=True)


def diff_stats(diff):
    added = sum(1 for line in diff.splitlines() if line.startswith('+') and not line.startswith('+++'))
    removed = sum(1 for line in diff.splitlines() if line.startswith('-') and not line.startswith('---'))
    return added, removed


APPLY_STEPS = (tr('预览差异'), tr('mihomo -t 校验'), tr('写入 config.yaml'), tr('重新加载'))


def apply_pipeline(current, failed=False, warn=None):
    """应用修改的流程条: 已完成 ✓ / 当前步骤 / 未开始; failed 时当前步骤标为失败"""
    parts = []
    for index, step in enumerate(APPLY_STEPS):
        if index:
            parts.append((" ━━━ ", "$ok" if index <= current and not (failed and index == current) else "$rule"))
        if index < current:
            symbol, style = ("!", "bold $on-signal on $warn") if warn == index else ("✓", "bold $surface on $ok")
            parts += [(f" {symbol} ", style), (f" {step}", "$heading")]
        elif index == current and failed:
            parts += [(" ✗ ", "bold $chip-text on $bad"), (f" {step}", "bold $bad")]
        elif index == current:
            parts += [(f" {index + 1} ", "bold $on-signal on $signal"), (f" {step}", "bold $heading")]
        else:
            parts += [(f" {index + 1} ", "$faint on $track"), (f" {step}", "$faint")]
    return ink(*parts)


def diff_summary(diff):
    """差异摘要: +新增 -删除 行数和比例条, 以及改动的顶层配置段"""
    added, removed = diff_stats(diff)
    total = added + removed or 1
    width = 20
    plus = round(added / total * width)
    parts = [(f" +{added} ", "bold $surface on $ok"), " ", (f" -{removed} ", "bold $chip-text on $bad"), "  ",
             ("█" * plus, "$ok"), ("█" * (width - plus), "$bad")]
    sections = changed_sections(diff)
    if sections:
        parts += [("   " + tr('改动的部分: '), "$muted"), (", ".join(sections), "bold $heading")]
    return ink(*parts)


def changed_sections(diff):
    """差异涉及的顶层配置键(按出现顺序)"""
    import re
    sections, current = [], None
    for line in diff.splitlines():
        if line.startswith(('+++', '---', '@@')):
            continue
        body = line[1:] if line[:1] in '+- ' else line
        match = re.match(r'^([A-Za-z0-9_-]+):', body)
        if match:
            current = match.group(1)
        if line[:1] in '+-' and current and current not in sections:
            sections.append(current)
    return sections[:8]


def module_card(key, count, color):
    name, description = MODULE_NAMES[key]
    head = [(f" {MODULE_ICONS[key]} ", f"bold $chip-text on {color}"), (f" {name}", "bold $heading")]
    if count is not None:
        head.append((f"  {count}", "bold $signal" if count else "$faint"))
    return lines(ink(*head), ink((description, "$muted")))


class ConfigHubScreen(MScreen):
    SUB_TITLE = tr('配置模块')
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
            yield Button(tr('应用修改 (a)'), variant='success', id='draft-apply')
            yield Button(tr('放弃 (x)'), variant='error', id='draft-discard')
        with VerticalScroll(id='modules'):
            for title, keys, color in MODULE_SECTIONS:
                yield Static(section_title(title, color), classes='section-title')
                yield CardGrid(*[Card(key, '', id=f"module-{key}", classes='card module-card') for key in keys],
                               card_width=36, card_height=5, classes='module-grid')
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        if not self.error:
            self.query_one('#hint', Static).update(tr('修改先保存在草稿中; 按 a 预览差异、用 mihomo -t 校验后写入 config.yaml 并重新加载 · 方向键选择模块, Enter 打开'))
            self.refresh_view()
            self.query_one('.module-grid', CardGrid).focus_first()

    def restyle(self):
        if not self.error:
            self.refresh_view()

    def on_screen_resume(self):
        if not self.error:
            self.refresh_view()

    def count_of(self, key):
        if key in COUNTED:
            return len(self.session.names(key))
        if key == 'rules':
            return len(self.session.rules())
        return None

    def refresh_view(self):
        session = self.session
        for _, keys, color in MODULE_SECTIONS:
            for key in keys:
                self.query_one(f"#module-{key}", Card).update(module_card(key, self.count_of(key), color))
        draft = self.query_one('#draft', Static)
        bar = self.query_one('#draft-bar')
        dirty = session.dirty
        bar.set_class(dirty, '-dirty')
        self.query_one('#draft-apply').display = dirty
        self.query_one('#draft-discard').display = dirty
        if dirty:
            added, removed = diff_stats(session.diff())
            draft.update(ink(("▶ ", "bold $on-signal"), (tr('● 草稿中有未应用的修改'), "bold $on-signal"), "   ",
                             (f" +{added} ", f"bold $chip-text on {TAG_COLORS['added']}"), " ",
                             (f" -{removed} ", f"bold $chip-text on {TAG_COLORS['removed']}"), (tr(' 行'), "$on-signal")))
        else:
            draft.update(ink((tr('○ 没有未应用的修改'), "bold $ok"), "   ",
                             (str(self.ctx.paths.config_file), "$muted")))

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
    SUB_TITLE = tr('应用修改')
    tr('预览差异 → mihomo -t 校验 → 写入 → 重新加载')

    BINDINGS = [Binding('escape', 'app.pop_screen', tr('返回'))]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()
        self.text = self.session.candidate_text()
        self.check = None
        self.done = False

    def compose(self):
        yield header()
        yield Static(tr('应用修改'), classes='screen-title')
        yield Static(apply_pipeline(1), id='pipeline', classes='pipeline')
        yield Static(diff_summary(self.session.diff()), id='diff-summary', classes='hint')
        with VerticalScroll(id='diff-box'):
            yield Static(diff_view(self.session.diff()), id='diff')
        yield Static(ink((tr('正在用 mihomo -t 校验修改后的配置…'), "$muted")), id='check', classes='panel')
        with Horizontal(classes='buttons'):
            yield Button(tr('写入并重新加载'), variant='primary', id='apply', disabled=True)
            yield Button(tr('返回'), id='back')
        yield Footer()

    def on_mount(self):
        self.query_one('#diff-box').border_title = tr('差异')
        self.query_one('#check').border_title = tr('校验结果')
        self.run_check()

    @work(thread=True, exclusive=True, group='apply-check')
    def run_check(self):
        result = apply.check_text(self.text, self.ctx.paths, self.ctx.runner)
        self.app.call_from_thread(self.show_check, result)

    def show_check(self, result):
        self.check = result
        label = self.query_one('#check', Static)
        button = self.query_one('#apply', Button)
        pipeline = self.query_one('#pipeline', Static)
        if result.ok is True:
            label.update(lines(ink((" ✓ ", "bold $surface on $ok"), (" " + tr('✓ 校验通过').lstrip('✓ '), "bold $ok")),
                               ink((result.output, "$muted"))))
            button.disabled = False
            pipeline.update(apply_pipeline(2))
        elif result.ok is None:
            label.update(lines(ink((" ! ", "bold $on-signal on $warn"), (" " + tr('! 未校验: ').lstrip('! '), "bold $warn"),
                                   (result.output, "$foreground")),
                               ink((tr('\n写入后如果 mihomo 无法启动, 可以在「备份与撤销」中恢复').strip(), "$muted"))))
            button.disabled = False
            pipeline.update(apply_pipeline(2, warn=1))
        else:
            label.update(lines(ink((" ✗ ", "bold $chip-text on $bad"), (" " + tr('✗ 校验失败, 请修改后重试:').lstrip('✗ '), "bold $bad")),
                               ink((result.output, "$foreground"))))
            button.disabled = True
            pipeline.update(apply_pipeline(1, failed=True))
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
            backup = apply.commit(self.session)
        except MScriptError as e:
            self.app.call_from_thread(self.finish, None, None, str(e))
            return
        reload = apply.reload_service(self.ctx.paths, self.ctx.runner, self.session.data)
        self.app.call_from_thread(self.finish, backup, reload, None)

    def finish(self, backup, reload, error):
        label = self.query_one('#check', Static)
        pipeline = self.query_one('#pipeline', Static)
        if error:
            label.update(ink((tr('✗ 写入失败: {error}').format(error=error), "bold $bad")))
            pipeline.update(apply_pipeline(2, failed=True))
            motion.shake(label)
            return
        self.done = True
        rows = [ink((tr('✓ 已写入 config.yaml'), "bold $ok"))]
        if backup:
            rows.append(ink((tr('\n原配置已备份到 {backup}').format(backup=backup).strip(), "$muted")))
        rows.append(ink((reload.message, "bold $ok" if reload.ok else "bold $bad")))
        label.update(lines(*rows))
        pipeline.update(apply_pipeline(4) if reload.ok else apply_pipeline(3, failed=True))
        motion.flash(label, "$ok" if reload.ok else "$bad", level='full')
        self.query_one('#back', Button).label = tr('完成')
        self.notify(reload.message, severity='information' if reload.ok else 'error')


class BackupsScreen(MScreen):
    SUB_TITLE = tr('备份与撤销')
    tr('历史备份: 查看与当前配置的差异, 恢复')

    BINDINGS = [Binding('escape', 'app.pop_screen', tr('返回'))]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()

    def compose(self):
        yield header()
        yield Static(tr('备份与撤销'), classes='screen-title')
        yield Static(tr('每次写入 config.yaml(部署节点、应用修改、恢复备份)前都会备份; 选择一个备份查看差异并恢复'),
                     classes='hint')
        yield DataTable(id='backups', cursor_type='row', zebra_stripes=True)
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#backups', DataTable).add_columns("", tr('备份时间'), tr('多久之前'), tr('文件'), tr('大小'))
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
            marker = Text("●" if index == 0 else "│", style=tone('signal') if index == 0 else tone('rule'))
            size = Text(f"{sizes[index]:>8} ", style=tone('foreground'))
            size.append("▮" * max(1, round(sizes[index] / peak * 8)), style=tone('info'))
            table.add_row(marker, Text(stamp, style=f"bold {tone('heading')}"),
                          Text(relative_time(moment), style=tone('muted')), Text(path.name, style=tone('muted')),
                          size, key=str(index))
        hint = self.query_one('#hint', HintBar)
        if not self.backups:
            hint.urgent(tr('还没有备份: 部署节点、应用修改或恢复备份时会自动备份'))
        else:
            hint.calm(tr('共 {v0} 个备份 · 最近一次 {v1} · Enter 查看差异并恢复').format(
                v0=len(self.backups), v1=relative_time(datetime.fromtimestamp(self.backups[0].stat().st_mtime))))

    @on(DataTable.RowSelected)
    def _selected(self, event):
        self.app.push_screen(BackupPreviewScreen(self.ctx, self.backups[int(event.row_key.value)]))


class BackupPreviewScreen(MScreen):
    SUB_TITLE = tr('备份与撤销')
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
        yield Static(diff_summary(diff) if diff else '', classes='hint')
        with VerticalScroll(id='diff-box'):
            yield Static(diff_view(diff) if diff else ink((tr('与当前配置相同'), "$muted")), id='diff')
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
        message = tr('用这个备份替换当前的 config.yaml 并重新加载服务?\n当前配置会先备份, 恢复操作也可以再撤销。')
        if self.session.dirty:
            message += tr('\n草稿中未应用的修改会被丢弃。')

        def confirmed(ok):
            if ok:
                self.query_one('#restore', Button).disabled = True
                self.run_restore()
        self.app.push_screen(ConfirmDialog(tr('恢复备份'), message, tr('恢复'), danger=True), confirmed)

    @work(thread=True, exclusive=True, group='restore-backup')
    def run_restore(self):
        try:
            apply.restore_backup(self.session, self.backup)
        except (OSError, MScriptError) as e:
            self.app.call_from_thread(self.finish, None, str(e))
            return
        reload = apply.reload_service(self.ctx.paths, self.ctx.runner, self.session.data)
        self.app.call_from_thread(self.finish, reload, None)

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
        self.notify(tr('已恢复备份'))
