"""命名集合的管理屏幕: 出站代理、代理集合、代理组、规则集合、子规则

每个屏幕列出集合中的条目, 可以新增、用表单或 YAML 编辑、删除(同时清理引用)、调整顺序。
修改只写入草稿, 在「配置模块」中统一预览和应用。
"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from ruamel.yaml.comments import CommentedMap
from textual import on, work
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Static

from ...core import groups, links, outbounds, providers, rules, rulesets, yamlio
from ...core.errors import DownloadError
from ...system import net
from ..dialogs import ChoiceDialog, ConfirmDialog, ImportDialog
from ..base import MScreen
from ..components import HintBar, hint_bar
from ..theme import tone
from ..visual import code_chip_text
from ..widgets import header
from .editors import FormScreen, YamlEditScreen

SUBSCRIPTION_UA = "clash.meta"


def item_yaml(data):
    """条目的 YAML 文本(保留条目中的注释)"""
    return yamlio.dumps(data, yamlio.make_yaml(ignore_aliases=True))


class CollectionScreen(MScreen):
    """命名集合的通用管理屏幕, 子类设置 KIND / TITLE / COLUMNS 并实现 row / form / check_item"""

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

    def hint_text(self, count):
        return tr('共 {count} 项 · Enter/e 编辑 · y 以 YAML 编辑 · [ ] 调整顺序').format(count=count)

    def load(self, select=None):
        table = self.query_one('#items', DataTable)
        current = select or self.selected_name()
        table.clear()
        items = self.session.items(self.KIND)
        self.row_names = [name for name, _ in items]
        for index, (name, item) in enumerate(items):
            cells = list(self.row(name, yamlio.to_plain(item)))
            first = code_chip_text(str(cells[0]))
            first.append(f" {cells[0]}", style=f"bold {tone('heading')}")
            rest = [Text(str(cell), style=tone('foreground' if column == 0 else 'muted'))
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

    # ============================= 公共的可选项 =============================

    def download_proxy_choices(self):
        return [('', tr('不使用代理(直接下载)'))] + [(name, name) for name in self.session.targets()]


class ProxiesScreen(CollectionScreen):
    KIND = 'proxies'
    TITLE = tr('出站代理 (proxies)')
    DESCRIPTION = tr('服务器访问目标网站时可以使用的出站, 如 WARP、其它服务器; 按 i 从分享链接或订阅导入')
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
        choices = [(key, f"{label} ({key})") for key, label, _ in outbounds.TEMPLATES]

        def chosen(key):
            if key:
                self.open_yaml(None, outbounds.TEMPLATES_BY_TYPE[key][1])
        self.app.push_screen(ChoiceDialog(tr('新增出站代理: 选择模板'), choices), chosen)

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
        fields = groups.form_fields(taken, members, provider_choices, current=name)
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
