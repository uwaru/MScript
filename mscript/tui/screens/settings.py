"""顶层设置(常规、本地端口、控制器、DNS 等)的表单, 以及其它顶层模块的 YAML 编辑"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from ruamel.yaml.comments import CommentedMap
from textual import on
from textual.binding import Binding
from textual.widgets import Button, DataTable, Footer, Static

from ...core import forms, options, settings, yamlio
from ..dialogs import ChoiceDialog, ConfirmDialog, InputDialog
from ..base import MScreen
from ..theme import tone
from ..widgets import header
from .editors import FormScreen, YamlEditScreen

# 有专门编辑界面的顶层键(在「其它模块」中只能查看或用 YAML 编辑)
DEDICATED = {
    'proxies': tr('出站代理'), 'proxy-providers': tr('代理集合'), 'proxy-groups': tr('代理组'), 'rule-providers': tr('规则集合'),
    'rules': tr('规则'), 'sub-rules': tr('子规则'), 'dns': "DNS", 'tun': "TUN", 'sniffer': tr('嗅探'), 'tunnels': tr('端口转发'), 'hosts': "hosts",
    'ntp': tr('时间同步'), 'tls': tr('证书'), 'geox-url': tr('Geo 数据'), 'profile': tr('缓存和实验功能'), 'experimental': tr('缓存和实验功能'),
    'authentication': tr('本地代理和登录'), 'external-controller': tr('控制器和网页面板'), 'external-controller-cors': tr('控制器和网页面板'),
}
# 不能在 MScript 中编辑的顶层键
READ_ONLY = {'listeners': tr('在「入站」里编辑; 部署的节点在节点详情里编辑, 客户端配置要跟着变')}


class SettingsScreen(FormScreen):
    """一个设置部分的表单; DNS 可以套用模板, DNS/TUN/嗅探 可以整体移除"""

    RAIL = 'modules'

    def __init__(self, ctx, key):
        section = settings.SECTIONS[key]
        session = ctx.session()
        initial = section.values(session)
        description = section.description
        if section.key and not section.exists(session):
            description += tr('\n(配置中还没有这一部分, 下面是默认值, 保存后写入)')
        fields = forms.keep_current(options.finish(section.fields, yamlio.to_plain(section.source(session))), initial)
        super().__init__(section.title, fields, initial, self.save_values, description)
        self.initial_values = initial
        self.ctx = ctx
        self.session = session
        self.section = section

    def extra_buttons(self):
        buttons = []
        if self.section.key == 'dns':
            buttons.append(Button(tr('添加服务器'), id='add-server'))
            buttons.append(Button(tr('套用模板'), id='template'))
        if self.section.key and self.section.exists(self.session):
            buttons.append(Button(tr('移除这一部分'), variant='error', id='remove'))
        return buttons

    def save_values(self, values):
        self.section.save(self.session, values, self.initial_values)
        if self.section is settings.CONTROLLER:
            exposed = [value for value in (forms.text(values, 'external-controller'), forms.text(values, 'external-controller-tls'))
                       if value and not value.startswith(('127.', 'localhost:', '[::1]'))]
            if exposed:
                self.notify(tr('{address} 不是只监听本机。它能改配置、看所有连接, 不要让外面访问到').format(address=exposed[0]),
                            title=tr('控制器会被别人看到'), severity='warning', timeout=12)
        return None

    @on(Button.Pressed, '#add-server')
    def _add_server(self):
        """填写一个 DNS 服务器和它的附加参数, 加到选中的列表里"""
        def save(values):
            key, server = values['place'], settings.server_text(values)
            current = forms.parse_list(self.form.values.get(key))
            if server not in current:
                self.form.set_value(key, [*current, server])
            return None
        self.app.push_screen(FormScreen(tr('添加 DNS 服务器'), settings.server_fields(self.session.targets()), {}, save, saved_message='',
                                        save_label=tr('添加')))

    @on(Button.Pressed, '#template')
    def _template(self):
        choices = [(f"{mode}|{region}", f"{label} · {settings.DNS_SERVERS[region]['label']}")
                   for mode, label in settings.DNS_TEMPLATES for region in ('global', 'cn')]

        def chosen(value):
            if not value:
                return
            mode, region = value.split('|')
            template = settings.dns_template(mode, region)
            for key, item in template.items():
                if key in self.form.by_key:
                    self.form.set_value(key, item)
            for f in self.section.fields:
                if f.kind == 'list' and f.key not in template:
                    self.form.set_value(f.key, [])
            self.notify(tr('已按模板填写表单, 检查后保存'))
        self.app.push_screen(ChoiceDialog(tr('套用 DNS 模板'), choices,
                                          tr('服务器上一般用 redir-host + 境外 DNS; 国内服务器可选国内 DNS')), chosen)

    @on(Button.Pressed, '#remove')
    def _remove(self):
        def confirmed(ok):
            if ok:
                self.session.remove_section(self.section.key)
                self.app.pop_screen()
                self.app.notify(tr('已从草稿中移除 {key}').format(key=self.section.key))
        self.app.push_screen(ConfirmDialog(tr('移除'), tr('从配置中移除整个 {key} 部分?').format(key=self.section.key), tr('移除'), danger=True),
                             confirmed)


def describe_value(value):
    value = yamlio.to_plain(value)
    if isinstance(value, dict):
        return tr('映射, {v0} 项').format(v0=len(value))
    if isinstance(value, list):
        return tr('列表, {v0} 项').format(v0=len(value))
    return str(value)


class RawSectionsScreen(MScreen):
    RAIL = 'modules'
    SUB_TITLE = tr('其它模块')
    tr('配置中所有顶层键: 查看、用 YAML 编辑、新增、删除(如 hosts、tunnels、ntp、experimental)')

    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('a', 'add', tr('新增')),
        Binding('e', 'edit', tr('编辑')),
        Binding('d', 'delete', tr('删除')),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()

    def compose(self):
        yield header()
        yield Static(tr('其它模块 (顶层配置)'), classes='screen-title')
        yield Static(tr('用 YAML 编辑任意顶层配置; 有专门界面的模块也可以在这里直接编辑。mihomo 会忽略不认识的键, 写完请核对键名'), classes='hint')
        yield DataTable(id='keys', cursor_type='row', zebra_stripes=True)
        yield Footer()

    def on_mount(self):
        self.query_one('#keys', DataTable).add_columns(tr('键'), tr('内容'), tr('说明'))
        self.load()

    def on_screen_resume(self):
        self.load()

    def load(self):
        table = self.query_one('#keys', DataTable)
        table.clear()
        self.keys = self.session.top_keys()
        for index, key in enumerate(self.keys):
            note = READ_ONLY.get(key) or (tr('也可以在「{v0}」中编辑').format(v0=DEDICATED[key]) if key in DEDICATED else '')
            table.add_row(Text(str(key), style=f"bold {tone('heading')}"),
                          Text(describe_value(self.session.data[key]), style=tone('foreground')),
                          Text(note, style=tone('muted')), key=str(index))

    def selected_key(self):
        table = self.query_one('#keys', DataTable)
        if table.row_count == 0:
            return None
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        return self.keys[int(row_key.value)]

    @on(DataTable.RowSelected)
    def _row_selected(self):
        self.action_edit()

    def action_edit(self):
        key = self.selected_key()
        if key is None:
            return
        if key in READ_ONLY:
            self.notify(READ_ONLY[key], severity='warning')
            return
        data = CommentedMap()
        data[key] = self.session.data[key]
        self.open_editor(key, yamlio.dumps(data, yamlio.make_yaml(ignore_aliases=True)))

    def open_editor(self, key, text):
        def save(data):
            if not isinstance(data, dict) or list(data) != [key]:
                return tr('内容需要是只有一个键 {key} 的映射').format(key=key)
            self.session.set_section(key, data[key])
            return None
        self.app.push_screen(YamlEditScreen(tr('编辑 {key}').format(key=key), text, save))

    def action_add(self):
        def named(key):
            if not key:
                return
            if key not in options.TOP_KEYS:
                self.notify(tr('mihomo 没有 {key} 这个设置, 写了也不会生效。检查一下拼写').format(key=key), severity='warning', timeout=10)
            if key in self.session.data:
                self.notify(tr('{key} 已存在, 直接编辑即可').format(key=key), severity='warning')
                return
            self.open_editor(key, f"{key}:\n")
        self.app.push_screen(InputDialog(tr('新增顶层配置'), tr('键名, 如 iptables:'),
                                         check=lambda k: tr('键名不能包含空白和冒号') if any(c in k for c in ' :\t')
                                         else (tr('入站在「入站」里新增') if k in READ_ONLY else None)), named)

    def action_delete(self):
        key = self.selected_key()
        if key is None:
            return
        if key in READ_ONLY:
            self.notify(READ_ONLY[key], severity='warning')
            return

        def confirmed(ok):
            if ok:
                self.session.remove_section(key)
                self.load()
        self.app.push_screen(ConfirmDialog(tr('删除'), tr('从草稿中删除整个 {key}?').format(key=key), tr('删除'), danger=True), confirmed)
