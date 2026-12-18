"""配置模块: 各模块入口、草稿状态; 应用修改(差异 → mihomo -t 校验 → 写入 → 重新加载); 备份与撤销"""

from __future__ import annotations

from datetime import datetime

from rich.syntax import Syntax
from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from ...core.errors import ConfigError, MScriptError
from ...system import apply
from ..dialogs import ConfirmDialog

# (键, 名称, 说明)
MODULES = (
    ('wizard', "分流向导", "选择规则集合和出站, 一步生成 rule-providers 和 rules"),
    ('proxies', "出站代理", "WARP、其它服务器等出站; 可从分享链接或订阅导入"),
    ('proxy-providers', "代理集合", "订阅地址或文件中的一组代理"),
    ('proxy-groups', "代理组", "手动选择、自动测速、故障转移、负载均衡"),
    ('rule-providers', "规则集合", "预设 Geo / SukkaW 规则集, 或自定义"),
    ('rules', "规则", "查看、新增、修改、排序所有规则"),
    ('sub-rules', "子规则", "独立的规则组, 用 SUB-RULE 进入"),
    ('general', "常规设置", "运行模式、日志、IPv6、外部控制器"),
    ('dns', "DNS", "fake-ip / redir-host 模板, 上游服务器"),
    ('tun', "TUN", "虚拟网卡接管流量"),
    ('sniffer', "嗅探", "从流量中识别域名"),
    ('raw', "其它模块", "用 YAML 编辑任意顶层配置(hosts、tunnels 等)"),
    ('export', "客户端配置", "用已部署的节点生成完整的客户端配置并导出"),
    ('backups', "备份与撤销", "查看历史备份, 恢复到修改之前"),
)
COUNTED = {'proxies', 'proxy-providers', 'proxy-groups', 'rule-providers', 'sub-rules'}


def diff_view(diff):
    return Syntax(diff, 'diff', theme='ansi_dark', background_color='default', word_wrap=True)


def diff_stats(diff):
    added = sum(1 for line in diff.splitlines() if line.startswith('+') and not line.startswith('+++'))
    removed = sum(1 for line in diff.splitlines() if line.startswith('-') and not line.startswith('---'))
    return added, removed


class ConfigHubScreen(Screen):
    BINDINGS = [
        Binding('escape', 'app.pop_screen', '返回'),
        Binding('a', 'apply', '应用修改'),
        Binding('x', 'discard', '放弃修改'),
        Binding('b', 'backups', '备份与撤销'),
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
        yield Header()
        yield Static("配置模块", classes='screen-title')
        if self.error:
            yield Static(Text(f"无法读取 config.yaml: {self.error}", style='red'), classes='panel')
            yield Footer()
            return
        yield Static(id='draft', classes='panel')
        yield OptionList(id='modules')
        yield Static("修改先保存在草稿中; 按 a 预览差异、用 mihomo -t 校验后写入 config.yaml 并重新加载",
                     classes='hint')
        yield Footer()

    def on_mount(self):
        if not self.error:
            self.refresh_view()

    def on_screen_resume(self):
        if not self.error:
            self.refresh_view()

    def refresh_view(self):
        session = self.session
        option_list = self.query_one('#modules', OptionList)
        highlighted = option_list.highlighted
        option_list.clear_options()
        for key, name, description in MODULES:
            extra = ''
            if key in COUNTED:
                extra = f" · {len(session.names(key))} 项"
            elif key == 'rules':
                extra = f" · {len(session.rules())} 条"
            option_list.add_option(Option(Text.assemble((name, 'bold'), extra, "\n  ", (description, 'dim')),
                                          id=key))
        option_list.highlighted = highlighted if highlighted is not None else 0
        draft = self.query_one('#draft', Static)
        if session.dirty:
            added, removed = diff_stats(session.diff())
            draft.update(Text.assemble(("● 有未应用的修改", 'yellow'), f"  +{added} -{removed} 行  ",
                                       ("a 应用 / x 放弃", 'dim')))
        else:
            draft.update(Text.assemble(("○ 没有未应用的修改", 'green'), f"   {self.ctx.paths.config_file}"))

    @on(OptionList.OptionSelected, '#modules')
    def _open(self, event):
        self.open_module(event.option.id)

    def open_module(self, key):
        from .collections import (GroupsScreen, ProxiesScreen, ProxyProvidersScreen, RuleProvidersScreen,
                                  SubRulesScreen)
        from .export import ClientExportScreen
        from .rules import RulesScreen
        from .settings import RawSectionsScreen, SettingsScreen
        from .wizard import RouteWizardScreen
        screens = {
            'wizard': lambda: RouteWizardScreen(self.ctx),
            'proxies': lambda: ProxiesScreen(self.ctx),
            'proxy-providers': lambda: ProxyProvidersScreen(self.ctx),
            'proxy-groups': lambda: GroupsScreen(self.ctx),
            'rule-providers': lambda: RuleProvidersScreen(self.ctx),
            'rules': lambda: RulesScreen(self.ctx),
            'sub-rules': lambda: SubRulesScreen(self.ctx),
            'general': lambda: SettingsScreen(self.ctx, 'general'),
            'dns': lambda: SettingsScreen(self.ctx, 'dns'),
            'tun': lambda: SettingsScreen(self.ctx, 'tun'),
            'sniffer': lambda: SettingsScreen(self.ctx, 'sniffer'),
            'raw': lambda: RawSectionsScreen(self.ctx),
            'export': lambda: ClientExportScreen(self.ctx),
            'backups': lambda: BackupsScreen(self.ctx),
        }
        self.app.push_screen(screens[key]())

    def action_apply(self):
        if self.session is None:
            return
        if not self.session.dirty:
            self.notify("没有未应用的修改", severity='warning')
            return
        self.app.push_screen(ApplyScreen(self.ctx))

    def action_discard(self):
        if self.session is None or not self.session.dirty:
            self.notify("没有未应用的修改", severity='warning')
            return

        def confirmed(ok):
            if ok:
                try:
                    self.session.reload()
                except ConfigError as e:
                    self.notify(str(e), severity='error')
                self.refresh_view()
                self.notify("已放弃所有未应用的修改")
        self.app.push_screen(ConfirmDialog("放弃修改", "放弃草稿中所有未应用的修改?", "放弃", danger=True), confirmed)

    def action_backups(self):
        self.app.push_screen(BackupsScreen(self.ctx))


class ApplyScreen(Screen):
    """预览差异 → mihomo -t 校验 → 写入 → 重新加载"""

    BINDINGS = [Binding('escape', 'app.pop_screen', '返回')]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()
        self.text = self.session.candidate_text()
        self.check = None
        self.done = False

    def compose(self):
        yield Header()
        yield Static("应用修改", classes='screen-title')
        with VerticalScroll(id='diff-box'):
            yield Static(diff_view(self.session.diff()), id='diff')
        yield Static(Text("正在用 mihomo -t 校验修改后的配置…"), id='check', classes='panel')
        with Horizontal(classes='buttons'):
            yield Button("写入并重新加载", variant='primary', id='apply', disabled=True)
            yield Button("返回", id='back')
        yield Footer()

    def on_mount(self):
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
            label.update(Text.assemble(("✓ 校验通过", 'green'), "\n", result.output))
            button.disabled = False
        elif result.ok is None:
            label.update(Text.assemble(("! 未校验: ", 'yellow'), result.output,
                                       "\n写入后如果 mihomo 无法启动, 可以在「备份与撤销」中恢复"))
            button.disabled = False
        else:
            label.update(Text.assemble(("✗ 校验失败, 请修改后重试:", 'red'), "\n", result.output))
            button.disabled = True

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
        if error:
            label.update(Text(f"✗ 写入失败: {error}", style='red'))
            return
        self.done = True
        lines = [("✓ 已写入 config.yaml", 'green')]
        if backup:
            lines.append(f"\n原配置已备份到 {backup}")
        lines.append(("\n" + reload.message, 'green' if reload.ok else 'red'))
        label.update(Text.assemble(*lines))
        self.query_one('#back', Button).label = "完成"
        self.notify(reload.message, severity='information' if reload.ok else 'error')


class BackupsScreen(Screen):
    """历史备份: 查看与当前配置的差异, 恢复"""

    BINDINGS = [Binding('escape', 'app.pop_screen', '返回')]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()

    def compose(self):
        yield Header()
        yield Static("备份与撤销", classes='screen-title')
        yield Static("每次写入 config.yaml(部署节点、应用修改、恢复备份)前都会备份; 选择一个备份查看差异并恢复",
                     classes='hint')
        yield DataTable(id='backups', cursor_type='row', zebra_stripes=True)
        yield Footer()

    def on_mount(self):
        self.query_one('#backups', DataTable).add_columns("备份时间", "文件", "大小")
        self.load()

    def load(self):
        table = self.query_one('#backups', DataTable)
        table.clear()
        self.backups = self.session.profile.list_backups()
        for index, path in enumerate(self.backups):
            stamp = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            table.add_row(stamp, path.name, f"{path.stat().st_size} 字节", key=str(index))
        if not self.backups:
            self.notify("还没有备份", severity='warning')

    @on(DataTable.RowSelected)
    def _selected(self, event):
        self.app.push_screen(BackupPreviewScreen(self.ctx, self.backups[int(event.row_key.value)]))


class BackupPreviewScreen(Screen):
    BINDINGS = [Binding('escape', 'app.pop_screen', '返回')]

    def __init__(self, ctx, backup):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()
        self.backup = backup

    def compose(self):
        diff = apply.backup_diff(self.session, self.backup)
        yield Header()
        yield Static(f"恢复到 {self.backup.name}", classes='screen-title')
        yield Static("下面是 当前配置 → 备份 的差异(恢复后配置会变成备份的内容)", classes='hint')
        with VerticalScroll(id='diff-box'):
            yield Static(diff_view(diff) if diff else Text("与当前配置相同"), id='diff')
        yield Static('', id='result', classes='panel')
        with Horizontal(classes='buttons'):
            yield Button("恢复此备份", variant='error', id='restore', disabled=not diff)
            yield Button("返回", id='back')
        yield Footer()

    def on_mount(self):
        self.query_one('#result').display = False

    @on(Button.Pressed, '#back')
    def _back(self):
        self.app.pop_screen()

    @on(Button.Pressed, '#restore')
    def _restore(self):
        message = "用这个备份替换当前的 config.yaml 并重新加载服务?\n当前配置会先备份, 恢复操作也可以再撤销。"
        if self.session.dirty:
            message += "\n草稿中未应用的修改会被丢弃。"

        def confirmed(ok):
            if ok:
                self.query_one('#restore', Button).disabled = True
                self.run_restore()
        self.app.push_screen(ConfirmDialog("恢复备份", message, "恢复", danger=True), confirmed)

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
            result.update(Text(f"✗ 恢复失败: {error}", style='red'))
            return
        result.update(Text.assemble(("✓ 已恢复备份\n", 'green'), (reload.message, 'green' if reload.ok else 'red')))
        self.notify("已恢复备份")
