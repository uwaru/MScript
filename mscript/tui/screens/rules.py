"""规则编辑: 主规则(rules)或某个子规则(sub-rules)的列表"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import replace

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.widgets import Button, DataTable, Footer, Static

from ...core import rules
from ...core.forms import Field, keep_current
from ..dialogs import ConfirmDialog, InputDialog
from ..base import MScreen
from ..components import HintBar, hint_bar
from ..theme import tone
from ..visual import code_chip_text
from ..widgets import FormView, header
from .editors import FormScreen

POSITIONS = (('before-match', tr('插在 MATCH 之前(没有 MATCH 时放在最后)')), ('top', tr('放在最前面')),
             ('end', tr('放在最后')))


def rule_fields(session, adding, listeners, rule_sets):
    """规则表单的字段"""
    sub_rules = session.names('sub-rules')
    types = [(key, f"{key}  {label}") for key, label in rules.RULE_TYPES.items()
             if key != 'SUB-RULE' or sub_rules]
    targets = [(name, name) for name in session.names('proxy-groups')]
    targets += [(name, name) for name in session.names('proxies')]
    targets += [(name, name) for name in rules.BUILTIN_TARGETS]
    logic = lambda v: v.get('type') in rules.LOGIC_TYPES or v.get('type') == 'SUB-RULE'
    uses_payload = lambda v: v.get('type') not in ('MATCH', 'RULE-SET') and not logic(v) and not (
        v.get('type') == 'IN-NAME' and listeners)

    fields = [
        Field('type', tr('规则类型'), 'select', default='DOMAIN-SUFFIX', choices=types, section=tr('规则')),
        Field('payload', tr('内容'), required=True, section=tr('规则'), visible=uses_payload,
              help=tr('端口可以写 443、8000-9000 或用 / 分隔几个; UID 和 DSCP 也一样')),
        Field('conditions', tr('条件'), 'list', required=True, sep='\n', section=tr('规则'), visible=logic, placeholder="DOMAIN-SUFFIX,example.com",
              check=conditions_check,
              help=tr('每行一个条件, 写成 类型,内容。AND 要全部符合, OR 符合一个就行, NOT 和 SUB-RULE 只能有一个条件。按「添加条件」可以从列表里选。')),
        Field('rule_set', tr('规则集合'), 'select', choices=[(name, name) for name in rule_sets], section=tr('规则'),
              visible=lambda v: v.get('type') == 'RULE-SET'),
        Field('listener', tr('入站'), 'select', choices=[(name, name) for name in listeners], section=tr('规则'),
              visible=lambda v: v.get('type') == 'IN-NAME' and bool(listeners)),
        Field('target', tr('出站'), 'select', choices=targets, default='DIRECT', section=tr('规则'),
              visible=lambda v: v.get('type') != 'SUB-RULE'),
        Field('sub_rule', tr('子规则'), 'select', choices=[(name, name) for name in sub_rules], section=tr('规则'),
              visible=lambda v: v.get('type') == 'SUB-RULE'),
        Field('no_resolve', tr('不解析域名(no-resolve)'), 'bool', section=tr('参数'),
              visible=lambda v: v.get('type') in rules.IP_TYPES,
              help=tr('域名请求不为匹配 IP 规则而做 DNS 解析')),
        Field('src', tr('匹配来源 IP(src)'), 'bool', section=tr('参数'), visible=lambda v: v.get('type') in rules.SRC_TYPES),
    ]
    if adding:
        fields.append(Field('position', tr('位置'), 'select', default='before-match', choices=POSITIONS, section=tr('位置')))
    return fields


def conditions_check(value, values, ctx):
    """条件的格式, 以及 NOT 和 SUB-RULE 只能有一个条件"""
    try:
        rules.parse_logic_payload(wrap_conditions(value))
    except ValueError as e:
        return str(e)
    if values.get('type') in ('NOT', 'SUB-RULE') and len(value) != 1:
        return tr('{type} 只能有一个条件; 几个条件请写成一行 AND,((...),(...)) 或 OR,((...),(...))').format(type=values['type'])
    return None


def wrap_conditions(items):
    """['DOMAIN,a.com', 'NETWORK,udp'] → '((DOMAIN,a.com),(NETWORK,udp))'"""
    return "(" + ",".join(f"({item})" for item in items) + ")"


def split_conditions(rule):
    """规则中的条件, 每个写成一行"""
    payload = f"({rule.payload})" if rule.type == 'SUB-RULE' else rule.payload
    return [",".join(item) for item in rules.parse_logic_payload(payload)]


def rule_values(rule):
    values = {'type': rule.type, 'payload': rule.payload, 'target': rule.target,
              'no_resolve': 'no-resolve' in rule.params, 'src': 'src' in rule.params}
    if rule.type == 'RULE-SET':
        values['rule_set'] = rule.payload
    elif rule.type == 'IN-NAME':
        values['listener'] = rule.payload
    elif rule.type == 'SUB-RULE':
        values['sub_rule'] = rule.target
    if rule.type == 'SUB-RULE' or rule.type in rules.LOGIC_TYPES:
        values['conditions'] = split_conditions(rule)
    return values


def rule_from(values):
    rule_type = values['type']
    if rule_type == 'RULE-SET':
        payload = values.get('rule_set') or ''
    elif rule_type == 'IN-NAME' and values.get('listener'):
        payload = values['listener']
    elif rule_type in rules.LOGIC_TYPES:
        payload = wrap_conditions(values.get('conditions') or [])
    elif rule_type == 'SUB-RULE':
        payload = wrap_conditions(values.get('conditions') or [])[1:-1]
    else:
        payload = (values.get('payload') or '').strip()
    target = values.get('sub_rule') if rule_type == 'SUB-RULE' else values.get('target')
    params = []
    if values.get('no_resolve'):
        params.append('no-resolve')
    if values.get('src'):
        params.append('src')
    return rules.Rule(rule_type, '' if rule_type == 'MATCH' else payload, target or '', tuple(params))


class RuleFormScreen(FormScreen):
    """规则的表单; 逻辑规则可以从列表里选类型来添加条件"""

    def __init__(self, session, listeners, rule_sets, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.session, self.listeners, self.rule_sets = session, listeners, rule_sets

    def extra_buttons(self):
        yield Button(tr('添加条件'), id='add-condition')

    def on_mount(self):
        super().on_mount()
        self.show_condition_button()

    @on(FormView.Edited)
    def show_condition_button(self):
        kind = self.form.values.get('type')
        self.query_one('#add-condition').display = kind in rules.LOGIC_TYPES or kind == 'SUB-RULE'

    @on(Button.Pressed, '#add-condition')
    def add_condition(self):
        fields = [f for f in rule_fields(self.session, False, self.listeners, self.rule_sets) if f.key in ('type', 'payload', 'rule_set', 'listener')]
        fields[0] = replace(fields[0], choices=[item for item in fields[0].choices if item[0] not in ('MATCH', 'SUB-RULE', *rules.LOGIC_TYPES)])

        def save(values):
            rule = rule_from(dict(values, target='DIRECT'))
            line = f"{rule.type},{rule.payload}"
            error = rules.payload_error(rule.type, rule.payload)
            if error:
                return error
            self.form.set_value('conditions', [*(self.form.values.get('conditions') or []), line])
            return None
        self.app.push_screen(FormScreen(tr('添加条件'), fields, {}, save, saved_message='', save_label=tr('添加')))


class RulesScreen(MScreen):
    RAIL = 'overview'
    SUB_TITLE = tr('规则')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('a', 'add', tr('新增')),
        Binding('t', 'add_text', tr('输入规则文本')),
        Binding('e', 'edit', tr('编辑')),
        Binding('d', 'delete', tr('删除')),
        Binding('[', 'move(-1)', tr('上移')),
        Binding(']', 'move(1)', tr('下移')),
        Binding('w', 'wizard', tr('分流向导')),
    ]

    def __init__(self, ctx, sub=None):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()
        self.sub = sub

    @property
    def title_text(self):
        return tr('规则 (rules)') if self.sub is None else tr('子规则 {sub}').format(sub=self.sub)

    def compose(self):
        yield header()
        yield Static(self.title_text, classes='screen-title')
        yield Static(tr('规则从上到下依次匹配, 第一条匹配的规则决定出站; MATCH 匹配所有流量, 应放在最后'),
                     classes='hint')
        yield DataTable(id='rules', cursor_type='row', zebra_stripes=True)
        yield hint_bar(id='problems')
        yield Footer()

    def on_mount(self):
        self.prepare()
        self.load()

    def prepare(self):
        self.query_one('#rules', DataTable).add_columns("#", tr('类型'), tr('内容'), tr('出站'), tr('参数'), tr('检查'))

    def on_screen_resume(self):
        self.load()

    # ============================= 列表 =============================

    @property
    def lines(self):
        return self.session.rules(self.sub)

    def load(self, select=None):
        table = self.query_one('#rules', DataTable)
        current = self.selected_index() if select is None else select
        table.clear()
        lines = self.lines
        problems = {}
        for index, message in rules.lint(lines, self.session.rule_context()):
            problems.setdefault(index, []).append(message)
        for index, line in enumerate(lines):
            try:
                rule = rules.parse(line)
                kind = Text(rule.type, style=f"bold {tone('info')}")
                target = code_chip_text(rule.target) if rule.target else Text("")
                target.append(f" {rule.target}", style=f"bold {tone('heading')}")
                cells = [kind, Text(rule.payload, style=tone('foreground')), target,
                         Text(",".join(rule.params), style=tone('muted'))]
            except ValueError:
                cells = [Text(line, style=tone('bad')), Text(''), Text(''), Text('')]
            status = (Text("✗ " + "; ".join(problems[index]), style=tone('bad')) if index in problems
                      else Text("✓", style=tone('ok')))
            table.add_row(Text(str(index + 1), style=tone('faint')), *cells, status, key=str(index))
        if lines and current is not None:
            table.move_cursor(row=min(current, len(lines) - 1))
        summary = tr('共 {v0} 条规则').format(v0=len(lines))
        bar = self.query_one('#problems', HintBar)
        if problems:
            summary += tr(', {v0} 条有问题(应用时 mihomo 校验会失败)').format(v0=len(problems))
            bar.urgent(summary)
        elif not lines:
            bar.urgent(summary + " · " + tr('按 a 新增规则, 或按 w 用分流向导生成'))
        else:
            if rules.match_index(lines) is None and self.sub is None:
                summary += tr('; 没有 MATCH 兜底规则, 未匹配的流量直连')
            bar.calm(summary + "  ·  a " + tr('新增') + " · e " + tr('编辑') + " · [ ] " + tr('上移') + "/" + tr('下移'))

    def selected_index(self):
        table = self.query_one('#rules', DataTable)
        if table.row_count == 0:
            return None
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        return int(row_key.value)

    def save_lines(self, lines, select=None):
        self.session.set_rules(lines, self.sub)
        self.load(select=select)

    # ============================= 编辑 =============================

    def context_lists(self):
        return self.session.listener_names(), self.session.names('rule-providers')

    def check(self, line):
        return rules.line_error(line, self.session.rule_context())

    def action_add(self):
        listeners, rule_sets = self.context_lists()

        def save(values):
            line = rule_from(values).text()
            error = self.check(line)
            if error:
                return f"{line}: {error}"
            lines = self.lines
            position = values.get('position', 'before-match')
            index = len(lines) if position == 'end' else rules.insert_position(lines, position)
            lines.insert(index, line)
            self.save_lines(lines, select=index)
            return None
        self.app.push_screen(RuleFormScreen(self.session, listeners, rule_sets, tr('{title_text} · 新增规则').format(title_text=self.title_text), rule_fields(self.session, True, listeners,
                                                                                   rule_sets), {}, save))

    def action_edit(self):
        index = self.selected_index()
        if index is None:
            self.notify(tr('没有选中的规则'), severity='warning')
            return
        line = self.lines[index]
        try:
            rule = rules.parse(line)
        except ValueError:
            self.edit_text(index)
            return
        listeners, rule_sets = self.context_lists()
        if rule.type == 'IN-NAME' and rule.payload not in listeners:
            listeners = []

        def save(values):
            new_line = rule_from(values).text()
            error = self.check(new_line)
            if error:
                return f"{new_line}: {error}"
            lines = self.lines
            lines[index] = new_line
            self.save_lines(lines, select=index)
            return None
        self.app.push_screen(RuleFormScreen(self.session, listeners, rule_sets, tr('{title_text} · 编辑第 {v0} 条').format(title_text=self.title_text, v0=index + 1),
                                        keep_current(rule_fields(self.session, False, listeners, rule_sets), rule_values(rule)), rule_values(rule),
                                        save))

    @on(DataTable.RowSelected)
    def _row_selected(self):
        self.action_edit()

    def action_add_text(self):
        index = self.selected_index()
        self.edit_text(None, after=index)

    def edit_text(self, index, after=None):
        """以文本形式新增(index 为 None)或修改规则"""
        lines = self.lines
        value = lines[index] if index is not None else ''

        def done(line):
            if not line:
                return
            new_lines = self.lines
            if index is None:
                position = rules.insert_position(new_lines) if after is None else after + 1
                new_lines.insert(position, line)
                select = position
            else:
                new_lines[index] = line
                select = index
            self.save_lines(new_lines, select=select)
        title = tr('新增规则') if index is None else tr('编辑第 {v0} 条规则').format(v0=index + 1)
        message = tr('完整的规则文本, 如 DOMAIN-SUFFIX,example.com,DIRECT')
        if index is None:
            message += tr('\n新规则插在选中的规则之后(没有选中时插在 MATCH 之前)')
        self.app.push_screen(InputDialog(title, message, value=value, check=self.check), done)

    def action_delete(self):
        index = self.selected_index()
        if index is None:
            return
        line = self.lines[index]

        def confirmed(ok):
            if ok:
                lines = self.lines
                del lines[index]
                self.save_lines(lines, select=index)
        self.app.push_screen(ConfirmDialog(tr('删除规则'), tr('从草稿中删除规则 {line}?').format(line=line), tr('删除'), danger=True), confirmed)

    def action_move(self, delta):
        index = self.selected_index()
        if index is None:
            return
        lines = self.lines
        target = index + delta
        if 0 <= target < len(lines):
            lines[index], lines[target] = lines[target], lines[index]
            self.save_lines(lines, select=target)

    def action_wizard(self):
        from .wizard import RouteWizardScreen
        self.app.push_screen(RouteWizardScreen(self.ctx))
