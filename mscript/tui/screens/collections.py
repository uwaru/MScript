"""命名集合的管理屏幕: 出站代理、代理集合、代理组、规则集合、子规则

每个屏幕列出集合中的条目, 可以新增、用表单或 YAML 编辑、删除(同时清理引用)、调整顺序。
修改只写入草稿, 在「配置模块」中统一预览和应用。
"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len
from rich.text import Text
from ruamel.yaml.comments import CommentedMap
from textual import on, work
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Static

from ...core import forms, groups, inbounds, lines, links, options, outbounds, providers, rules, rulesets, session as sessions, tunnels, yamlio
from ...core.describe import listener_ports, listener_security
from ...core.errors import ConfigError, DownloadError
from ...system import net
from ..dialogs import ChoiceDialog, ConfirmDialog, ImportDialog
from ..base import MScreen
from ..components import HintBar, hint_bar
from ..theme import tone
from ..visual import code_chip_text, pad
from ..widgets import header
from .editors import FormScreen, YamlEditScreen

SUBSCRIPTION_UA = "clash.meta"


def item_yaml(data):
    """条目的 YAML 文本(保留条目中的注释)"""
    return yamlio.dumps(data, yamlio.make_yaml(ignore_aliases=True))


class CollectionScreen(MScreen):
    """命名集合的通用管理屏幕, 子类设置 KIND / TITLE / COLUMNS 并实现 row / form / check_item"""

    RAIL = 'modules'
    KIND = ''
    TITLE = ''
    DESCRIPTION = ''
    COLUMNS = ()
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('a', 'add', tr('新增')),
        Binding('e', 'edit', tr('编辑')),
        Binding('y', 'edit_yaml', tr('YAML 编辑')),
        Binding('d', 'delete', tr('删除')),
        Binding('[', 'move(-1)', tr('上移')),
        Binding(']', 'move(1)', tr('下移')),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()
        self.sub_title = self.TITLE.split(' (')[0]

    def compose(self):
        yield header()
        yield Static(self.TITLE, classes='screen-title')
        if self.DESCRIPTION:
            yield Static(self.DESCRIPTION, classes='hint', markup=False)
        yield DataTable(id='items', cursor_type='row', zebra_stripes=True)
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#items', DataTable).add_columns(*self.COLUMNS)
        self.load()

    def on_screen_resume(self):
        self.load()

    # ============================= 列表 =============================

    def row(self, name, item):
        raise NotImplementedError

    def chip(self, name, item):
        """名称前面的代号标签"""
        return code_chip_text(name)

    def hint_text(self, count):
        return tr('共 {count} 项 · Enter/e 编辑 · y 以 YAML 编辑 · [ ] 调整顺序').format(count=count)

    def items(self):
        """[(名称, 条目)]"""
        return self.session.items(self.KIND)

    def load(self, select=None):
        table = self.query_one('#items', DataTable)
        current = select or self.selected_name()
        table.clear()
        items = self.items()
        self.row_names = [name for name, _ in items]
        for index, (name, item) in enumerate(items):
            item = yamlio.to_plain(item)
            cells = list(self.row(name, item))
            first = self.chip(str(name), item)
            first.append(f" {cells[0]}", style=f"bold {tone('heading')}")
            rest = [cell if isinstance(cell, Text) else Text(str(cell), style=tone('foreground' if column == 0 else 'muted'))
                    for column, cell in enumerate(cells[1:])]
            table.add_row(first, *rest, key=str(index))
        names = self.row_names
        if current in names:
            table.move_cursor(row=names.index(current))
        hint = self.query_one('#hint', HintBar)
        if items:
            hint.calm(self.hint_text(len(items)))
        else:
            hint.urgent(tr('这里还是空的 · 按 a 新增第一项'))

    def selected_name(self):
        table = self.query_one('#items', DataTable)
        if table.row_count == 0:
            return None
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        return self.row_names[int(row_key.value)]

    def require_selected(self):
        name = self.selected_name()
        if name is None:
            self.notify(tr('没有选中的条目'), severity='warning')
        return name

    # ============================= 编辑 =============================

    def form(self, name):
        """→ (字段, 初始值), 不支持表单编辑时返回 None"""
        return None

    def build(self, values, base):
        """表单取值 → (名称, 条目)"""
        raise NotImplementedError

    def to_yaml(self, name, item):
        """条目 → 编辑用的 YAML 数据"""
        data = CommentedMap()
        data[name] = item
        return data

    def from_yaml(self, data):
        """编辑后的 YAML 数据 → (名称, 条目); 格式不对时抛 ValueError"""
        if not isinstance(data, dict) or len(data) != 1:
            raise ValueError(tr('需要是只有一个键的映射: 名称: 内容'))
        name, item = next(iter(data.items()))
        return str(name), item

    def check_item(self, name, item, old_name):
        """校验条目, 返回错误说明列表"""
        return []

    def save_item(self, name, item, old_name):
        errors = self.check_item(name, item, old_name)
        if errors:
            return errors
        self.session.put(self.KIND, name, item, old_name=old_name)
        self.load(select=name)
        return None

    @on(DataTable.RowSelected)
    def _row_selected(self, event):
        self.action_edit()

    def action_add(self):
        self.open_editor(None)

    def action_edit(self):
        name = self.require_selected()
        if name is not None:
            self.open_editor(name)

    def open_editor(self, name):
        spec = self.form(name)
        if spec is None:
            self.open_yaml(name)
            return
        fields, values = spec
        base = self.session.get_plain(self.KIND, name) if name is not None else None
        fields = options.finish(fields, base)
        if base is not None:
            fields = forms.keep_current(fields, values)

        def save(form_values):
            new_name, item = self.build(form_values, base)
            return self.save_item(new_name, item, name)
        title = f"{self.TITLE} · {tr('新增') if name is None else name}"
        self.app.push_screen(FormScreen(title, fields, values, save))

    def action_edit_yaml(self):
        name = self.require_selected()
        if name is not None:
            self.open_yaml(name)

    def new_yaml(self):
        """新增条目时 YAML 编辑器中的初始内容"""
        return ''

    def open_yaml(self, name, text=None):
        if text is None:
            text = (item_yaml(self.to_yaml(name, self.session.get(self.KIND, name)))
                    if name is not None else self.new_yaml())

        def save(data):
            try:
                new_name, item = self.from_yaml(data)
            except ValueError as e:
                return str(e)
            return self.save_item(new_name, item, name)
        title = f"{self.TITLE} · {tr('新增') if name is None else name} (YAML)"
        self.app.push_screen(YamlEditScreen(title, text, save))

    def action_delete(self):
        name = self.require_selected()
        if name is None:
            return
        notes = self.session.references(self.KIND, name)
        message = tr('从草稿中删除 {name}?').format(name=name)
        if notes:
            message += tr('\n\n同时会做以下修改:\n') + "\n".join(f"  • {note}" for note in notes)

        def confirmed(ok):
            if ok:
                self.session.remove(self.KIND, name)
                self.load()
                self.notify(tr('已删除 {name}').format(name=name))
        self.app.push_screen(ConfirmDialog(tr('删除'), message, tr('删除'), danger=True), confirmed)

    def action_move(self, delta):
        name = self.require_selected()
        if name is not None and self.session.move(self.KIND, name, delta):
            self.load(select=name)

    def open_form(self, title, fields, base, save):
        """编辑一个条目: 只改动表单中修改过的内容; save(新的内容) 返回错误说明"""
        initial = options.read(fields, base)
        fields = forms.keep_current(fields, initial)
        self.app.push_screen(FormScreen(title, fields, initial, lambda values: save(options.edit(fields, base, values, initial))))

    # ============================= 公共的可选项 =============================

    def option_choices(self):
        return options.Choices(self.session.targets(), self.session.names('sub-rules'), self.session.names('rule-providers'))

    def download_proxy_choices(self):
        return [('', tr('不使用代理(直接下载)'))] + [(name, name) for name in self.session.targets()]


class ProxiesScreen(CollectionScreen):
    KIND = 'proxies'
    TITLE = tr('线路 (proxies)')
    DESCRIPTION = tr('服务器访问目标网站时可以走的线路, 如 WARP、别的服务器; 按 i 从分享链接或订阅导入')
    COLUMNS = (tr('名称'), tr('类型'), tr('地址'))
    BINDINGS = CollectionScreen.BINDINGS + [Binding('i', 'import', tr('导入'))]

    def row(self, name, item):
        return name, item.get('type', ''), outbounds.describe(item)

    def to_yaml(self, name, item):
        return item

    def from_yaml(self, data):
        if not isinstance(data, dict):
            raise ValueError(tr('代理需要是一个映射(键: 值)'))
        return str(data.get('name') or ''), data

    def check_item(self, name, item, old_name):
        taken = set(self.session.targets()) - {old_name}
        return outbounds.proxy_errors(item, taken)

    def action_add(self):
        size = max(cell_len(item.name) for item in lines.TYPES) + 2

        def chosen(kind):
            if kind:
                self.edit_line(None, lines.new_line(kind, links.unique_name('WARP' if kind == 'wireguard' else kind, set(self.session.targets()))))
        self.app.push_screen(ChoiceDialog(tr('新增线路: 选择类型'), [(item.key, pad(item.name, size) + item.note) for item in lines.TYPES],
                                          tr('有分享链接的话, 取消后按 i 直接导入更快')), chosen)

    def open_editor(self, name):
        line = self.session.get_plain(self.KIND, name)
        if line.get('type') in lines.TYPES_BY_KEY:
            self.edit_line(name, line)
        else:
            self.open_yaml(name)

    def edit_line(self, name, line):
        """用表单编辑一条线路; name 为 None 时是新增"""
        kind = lines.TYPES_BY_KEY[line['type']]
        fields = lines.form_fields(kind.key, self.option_choices(), line, set(self.session.targets()), name)
        self.open_form(f"{self.TITLE} · {tr('新增 {kind}').format(kind=kind.name) if name is None else name}", fields, line,
                       lambda item: self.save_item(str(item.get('name') or ''), item, name))

    def action_import(self):
        def chosen(result):
            if not result:
                return
            kind, value = result
            if kind == 'url':
                self.fetch_subscription(value)
            else:
                self.import_text(value)
        self.app.push_screen(ImportDialog(), chosen)

    @work(thread=True, exclusive=True, group='import-proxies')
    def fetch_subscription(self, url):
        try:
            text = net.http_get_text(url, timeout=20, headers={'User-Agent': SUBSCRIPTION_UA})
        except DownloadError as e:
            self.app.call_from_thread(self.notify, tr('获取订阅失败: {e}').format(e=e), severity='error')
            return
        self.app.call_from_thread(self.import_text, text)

    def import_text(self, text):
        result = links.import_text(text)
        taken = set(self.session.targets())
        added, errors = [], list(result.errors)
        for proxy in result.proxies:
            name = links.unique_name(str(proxy.get('name') or proxy.get('type') or 'proxy'), taken)
            proxy = dict(proxy, name=name)
            problems = outbounds.proxy_errors(proxy, taken)
            if problems:
                errors.append(f"{name}: {'; '.join(problems)}")
                continue
            taken.add(name)
            added.append(proxy)
        message = tr('识别到 {v0} 个代理').format(v0=len(added))
        if added:
            message += ":\n" + "\n".join(f"  • {p['name']} ({p['type']} {outbounds.describe(p)})" for p in added[:30])
            if len(added) > 30:
                message += tr('\n  … 共 {v0} 个').format(v0=len(added))
        if errors:
            message += tr('\n\n{v0} 项无法导入:\n').format(v0=len(errors)) + "\n".join(f"  • {e}" for e in errors[:10])

        def confirmed(ok):
            if ok:
                for proxy in added:
                    self.session.put(self.KIND, proxy['name'], proxy)
                self.load()
                self.notify(tr('已导入 {v0} 个代理到草稿').format(v0=len(added)))
        if added:
            self.app.push_screen(ConfirmDialog(tr('导入出站代理'), message, tr('导入')), confirmed)
        else:
            self.app.push_screen(ConfirmDialog(tr('导入出站代理'), message, tr('确定')))


class ProxyProvidersScreen(CollectionScreen):
    KIND = 'proxy-providers'
    TITLE = tr('代理集合 (proxy-providers)')
    DESCRIPTION = tr('从订阅地址或文件自动加载一组代理, 在代理组中通过「代理集合」引用')
    COLUMNS = (tr('名称'), tr('来源'), tr('地址 / 路径'))

    def row(self, name, item):
        return name, item.get('type', ''), providers.describe(item)

    def form(self, name):
        entry = self.session.get_plain(self.KIND, name) if name is not None else None
        fields = providers.form_fields(self.session.names(self.KIND), self.download_proxy_choices(), current=name)
        return fields, providers.values_from(name or '', entry) if entry is not None else {}

    def build(self, values, base):
        return values['name'].strip(), providers.entry_from(values, base)

    def check_item(self, name, item, old_name):
        errors = []
        error = providers.name_error(name, self.session.names(self.KIND), old_name)
        if error:
            errors.append(error)
        if not isinstance(item, dict) or item.get('type') not in ('http', 'file', 'inline'):
            errors.append(tr('type 需要是 http、file 或 inline'))
        elif item.get('type') == 'http' and not item.get('url'):
            errors.append(tr('http 类型需要 url'))
        return errors


class GroupsScreen(CollectionScreen):
    KIND = 'proxy-groups'
    TITLE = tr('代理组 (proxy-groups)')
    DESCRIPTION = tr('把代理组合起来手动选择、自动测速或故障转移; 规则的出站可以是代理组')
    COLUMNS = (tr('名称'), tr('类型'), tr('成员'), tr('运行中选择'))

    def row(self, name, item):
        return name, item.get('type', ''), groups.describe(item), self.live_text(name)

    def live_text(self, name):
        """mihomo 中这个组当前选择的成员和延迟(外部控制器只读数据)"""
        states = getattr(self, 'states', None)
        if states is None:
            return "—"
        if name not in states:
            return tr('未生效(应用修改后可见)')
        current, delay = states[name]
        return f"→ {current}" + (f" · {delay} ms" if delay else "")

    def on_mount(self):
        self.states = None
        self.fetch_states()

    @work(thread=True, exclusive=True, group='group-states')
    def fetch_states(self):
        from ..live import group_states
        states = group_states(self.ctx)
        if states is not None:
            self.app.call_from_thread(self._show_states, states)

    def _show_states(self, states):
        self.states = states
        self.load()

    def form(self, name):
        group = self.session.get_plain(self.KIND, name) if name is not None else None
        taken = set(self.session.targets())
        members = groups.member_choices(self.session.names('proxies'), self.session.names(self.KIND), exclude=name)
        provider_choices = [(n, n) for n in self.session.names('proxy-providers')]
        fields = groups.form_fields(taken, members, provider_choices, current=name, dynamic=sessions.includes_all(group or {}))
        return fields, groups.values_from(group) if group else {}

    def build(self, values, base):
        return values['name'].strip(), groups.group_from(values, base)

    def to_yaml(self, name, item):
        return item

    def from_yaml(self, data):
        if not isinstance(data, dict):
            raise ValueError(tr('代理组需要是一个映射(键: 值)'))
        return str(data.get('name') or ''), data

    def check_item(self, name, item, old_name):
        errors = []
        error = groups.name_error(name, set(self.session.targets()), old_name)
        if error:
            errors.append(error)
        if item.get('type') not in [key for key, _ in groups.GROUP_TYPES] + ['relay']:
            errors.append(tr('不支持的类型 {v0}').format(v0=item.get('type')))
        known = set(self.session.targets()) | set(rules.BUILTIN_TARGETS) | {name}
        for member in item.get('proxies') or []:
            if member not in known and member != old_name:
                errors.append(tr('成员 {member} 不存在').format(member=member))
            if member in (name, old_name):
                errors.append(tr('代理组不能包含自己'))
        for provider in item.get('use') or []:
            if provider not in self.session.names('proxy-providers'):
                errors.append(tr('代理集合 {provider} 不存在').format(provider=provider))
        return errors


class RuleProvidersScreen(CollectionScreen):
    KIND = 'rule-providers'
    TITLE = tr('规则集合 (rule-providers)')
    DESCRIPTION = tr('按 p 从预设(Geo / SukkaW)添加, 按 a 自定义; 在规则中用 RULE-SET 引用, 也可以用分流向导一步完成')
    COLUMNS = (tr('名称'), tr('类型'), tr('格式'), tr('来源'))
    BINDINGS = CollectionScreen.BINDINGS + [Binding('p', 'add_preset', tr('添加预设'))]

    def row(self, name, item):
        return name, item.get('behavior', ''), item.get('format', item.get('type', '')), rulesets.describe(item)

    def form(self, name):
        entry = self.session.get_plain(self.KIND, name) if name is not None else None
        fields = rulesets.form_fields(self.session.names(self.KIND), self.download_proxy_choices(), current=name)
        return fields, rulesets.values_from(name, entry) if entry is not None else {}

    def build(self, values, base):
        return values['name'].strip(), rulesets.entry_from(values, base)

    def check_item(self, name, item, old_name):
        errors = []
        error = rulesets.name_error(name, self.session.names(self.KIND), old_name)
        if error:
            errors.append(error)
        if not isinstance(item, dict) or item.get('behavior') not in ('domain', 'ipcidr', 'classical'):
            errors.append(tr('behavior 需要是 domain、ipcidr 或 classical'))
        elif item.get('format') == 'mrs' and item.get('behavior') == 'classical':
            errors.append(tr('mrs 格式不支持 classical'))
        return errors

    def action_add_preset(self):
        existing = set(self.session.names(self.KIND))
        choices = [(p.name, p.title) for p in rulesets.PRESETS if p.name not in existing]
        if not choices:
            self.notify(tr('所有预设都已添加'), severity='warning')
            return

        def chosen(name):
            if name:
                self.session.put(self.KIND, name, rulesets.preset(name).provider())
                self.load(select=name)
                self.notify(tr('已添加 {name}; 在规则中用 RULE-SET,{name},出站 引用').format(name=name))
        self.app.push_screen(ChoiceDialog(tr('添加预设规则集合'), choices), chosen)


class SubRulesScreen(CollectionScreen):
    KIND = 'sub-rules'
    TITLE = tr('子规则 (sub-rules)')
    DESCRIPTION = tr('一组独立的规则, 在主规则中用 SUB-RULE,(条件),子规则名 进入; Enter 编辑其中的规则')
    COLUMNS = (tr('名称'), tr('规则数'), tr('引用'))

    def row(self, name, item):
        used = sum(rules.references_sub_rule(line, name) for _, lines in self.session.rule_lists() for line in lines)
        return name, len(item or []), tr('{used} 条 SUB-RULE').format(used=used) if used else tr('未引用')

    def action_add(self):
        from ..dialogs import InputDialog

        def named(name):
            if name:
                self.session.put(self.KIND, name, [])
                self.load(select=name)
                self.open_rules(name)
        self.app.push_screen(InputDialog(tr('新增子规则'), tr('子规则名称:'), check=lambda n: rulesets.name_error(
            n, self.session.names(self.KIND))), named)

    def action_edit(self):
        name = self.require_selected()
        if name is not None:
            self.open_rules(name)

    def open_rules(self, name):
        from .rules import RulesScreen
        self.app.push_screen(RulesScreen(self.ctx, sub=name))

    def check_item(self, name, item, old_name):
        errors = []
        error = rulesets.name_error(name, self.session.names(self.KIND), old_name)
        if error:
            errors.append(error)
        if not isinstance(item, list):
            return errors + [tr('子规则的内容需要是规则列表')]
        ctx = self.session.rule_context()
        for index, line in enumerate(item, start=1):
            error = rules.line_error(line, ctx)
            if error:
                errors.append(tr('第 {index} 条 {line}: {error}').format(index=index, line=line, error=error))
        return errors


class InboundsScreen(CollectionScreen):
    """所有入站: 已部署的节点(在节点的编辑页面修改)、手写的入站, 以及本地代理、透明代理和端口转发等"""

    KIND = 'listeners'
    TITLE = tr('入站 (listeners)')
    DESCRIPTION = tr('流量从哪里进来: 部署的节点, 以及本地代理、透明代理、端口转发等。按 a 新增')
    COLUMNS = (tr('名称'), tr('类型'), tr('监听'), tr('加密和伪装'), tr('来自哪里'))

    def deployed(self):
        """部署的节点: 名称 → DeployedListener"""
        if self.ctx.scope == 'client':
            return {}
        try:
            return {item.name: item for item in self.ctx.listeners() if item.state and item.protocol}
        except ConfigError:
            return {}

    def load(self, select=None):
        self.nodes = self.deployed()
        super().load(select)

    def row(self, name, item):
        kind = inbounds.TYPES_BY_KEY[item['type']].name if item.get('type') in inbounds.TYPES_BY_KEY else str(item.get('type') or '')
        where = Text("● ", style=tone('ok')).append(tr('部署的节点'), style=tone('foreground')) if name in self.nodes else Text(tr('自己加的'), style=tone('muted'))
        address = f"{item.get('listen') or '0.0.0.0'} · {listener_ports(item)}" if item.get('type') != 'tun' else listener_ports(item)
        return name, kind, address, listener_security(item), where

    def action_add(self):
        size = max(cell_len(item.name) for item in inbounds.TYPES) + 2

        def chosen(kind):
            if kind:
                self.edit_inbound(None, inbounds.new_inbound(kind, links.unique_name(f"{kind}-in", set(self.session.names(self.KIND)))))
        self.app.push_screen(ChoiceDialog(tr('新增入站: 选择类型'), [(item.key, pad(item.name, size) + item.note) for item in inbounds.TYPES],
                                          tr('代理节点在总览按 n 部署, 会自动准备证书和客户端配置')), chosen)

    def open_editor(self, name):
        if name in self.nodes:
            from .deploy import NodeEditScreen
            self.app.push_screen(NodeEditScreen(self.ctx, self.nodes[name]))
            return
        entry = self.session.get_plain(self.KIND, name)
        if entry is None:
            return
        if entry.get('type') in inbounds.KINDS:
            self.edit_inbound(name, entry)
        else:
            self.open_yaml(name)

    def edit_inbound(self, name, entry):
        """用表单编辑一个入站; name 为 None 时是新增"""
        fields = inbounds.form_fields(entry['type'], self.option_choices(), entry, set(self.session.names(self.KIND)), name)
        self.open_form(f"{self.TITLE} · {tr('新增') if name is None else name}", fields, entry,
                       lambda item: self.save_item(str(item.get('name') or ''), item, name))

    def save_item(self, name, item, old_name):
        errors = super().save_item(name, item, old_name)
        if not errors and inbounds.is_open_proxy(yamlio.to_plain(item), self.session.data):
            self.notify(tr('它没有密码, 又不是只监听本机: 能连到这个端口的人都能用它上网。加一个用户, 或把监听地址改成 127.0.0.1'),
                        title=tr('{name} 任何人都能使用').format(name=name), severity='warning', timeout=12)
        return errors

    def check_item(self, name, item, old_name):
        errors = inbounds.errors(yamlio.to_plain(item), [yamlio.to_plain(entry) for _, entry in self.session.items(self.KIND)], old_name)
        if name != old_name and name in self.session.names(self.KIND):
            errors.append(tr('名称 {name} 已存在').format(name=name))
        return errors

    def to_yaml(self, name, item):
        return item

    def from_yaml(self, data):
        if not isinstance(data, dict):
            raise ValueError(tr('入站需要是一个映射(键: 值)'))
        return str(data.get('name') or ''), data

    def managed(self, name):
        """部署的节点不在这里修改 YAML 或删除: 客户端配置要跟着变"""
        if name in self.nodes:
            self.notify(tr('这是部署的节点: 按 Enter 编辑, 在节点详情里按 d 删除'), severity='warning')
            return True
        return False

    def action_edit_yaml(self):
        name = self.require_selected()
        if name is not None and not self.managed(name):
            self.open_yaml(name)

    def action_delete(self):
        name = self.require_selected()
        if name is not None and not self.managed(name):
            super().action_delete()


class TunnelsScreen(CollectionScreen):
    """端口转发: 列表中的条目没有名称, 用监听地址区分"""

    KIND = 'tunnels'
    TITLE = tr('端口转发 (tunnels)')
    DESCRIPTION = tr('把这台服务器上一个端口的流量转发到固定的地址, 可以经过某条线路')
    COLUMNS = (tr('监听地址'), tr('协议'), tr('转发到'), tr('经过哪条线路'))

    def chip(self, name, item):
        return Text("⇢", style=tone('focus'))

    @property
    def entries(self):
        value = self.session.section('tunnels')
        return list(value) if isinstance(value, list) else []

    def items(self):
        return [(f"{index}", entry) for index, entry in enumerate(self.entries)]

    def row(self, name, item):
        view = tunnels.parse(item)
        return view['address'], "/".join(view['network']).upper(), view['target'], view['proxy'] or tr('按规则决定')

    def open_editor(self, name):
        original = self.entries[int(name)] if name is not None else None
        fields = tunnels.form_fields(self.session.targets())
        values = tunnels.parse(original) if original is not None else {}

        def save(form_values):
            values = {key: form_values[key] if key == 'network' else str(form_values[key] or '').strip() for key in ('network', 'address', 'target', 'proxy')}
            if any(tunnels.parse(entry)['address'] == values['address'] and set(tunnels.parse(entry)['network']) & set(values['network'])
                   for index, entry in enumerate(self.entries) if str(index) != name):
                return tr('{address} 已经有一条转发了').format(address=values['address'])
            entry = tunnels.dump(values, original)
            if entry is not original:
                self.session.set_entry('tunnels', None if name is None else int(name), entry)
                self.load(select=name or str(len(self.entries) - 1))
            return None
        self.app.push_screen(FormScreen(f"{self.TITLE} · {tr('新增') if name is None else values['address']}", forms.keep_current(fields, values), values, save))

    def to_yaml(self, name, item):
        return yamlio.to_yaml_data({'tunnels': [yamlio.to_plain(self.entries[int(name)])]})

    def open_yaml(self, name, text=None):
        def save(data):
            entry = (data or {}).get('tunnels') if isinstance(data, dict) else None
            if not isinstance(entry, list) or len(entry) != 1:
                return tr('需要是只有一项的 tunnels 列表')
            self.session.set_entry('tunnels', int(name), yamlio.to_plain(entry[0]))
            self.load(select=name)
            return None
        self.app.push_screen(YamlEditScreen(f"{self.TITLE} (YAML)", item_yaml(self.to_yaml(name, None)), save))

    def action_delete(self):
        name = self.require_selected()
        if name is not None:
            self.session.set_entry('tunnels', int(name), None)
            self.load()

    def action_move(self, delta):
        name = self.require_selected()
        if name is None or not 0 <= int(name) + delta < len(self.entries):
            return
        self.session.move_entry('tunnels', int(name), delta)
        self.load(select=str(int(name) + delta))
