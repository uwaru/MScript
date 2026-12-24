"""通用组件: 由字段定义生成的表单、开关和多选列表(✓ / ✗)、终端二维码、键值表格"""

from __future__ import annotations

from mscript.i18n import tr

import segno
from rich import box
from rich.cells import cell_len
from rich.table import Table
from rich.text import Text
from rich.segment import Segment
from rich.style import Style
from textual import events, on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.strip import Strip
from textual.widgets import Checkbox, Input, Label, Select, SelectionList, Static, TextArea
from textual.widgets.option_list import OptionDoesNotExist
from textual.widgets.selection_list import Selection

from ..core import forms
from . import motion
from .components import SectionLine
from .visual import ink

# 上下两个模块合成一个字符: (上, 下) → 字符
HALF_BLOCKS = {(True, True): '█', (True, False): '▀', (False, True): '▄', (False, False): ' '}


def qr_text(data, border=2):
    """把文本编码成二维码, 用半高方块字符绘制(白底黑码, 与终端配色无关)"""
    qr = segno.make(data, error='l', micro=False)
    rows = [[bool(module) for module in row] for row in qr.matrix_iter(scale=1, border=border)]
    if len(rows) % 2:
        rows.append([False] * len(rows[0]))
    text = Text()
    for top, bottom in zip(rows[0::2], rows[1::2]):
        text.append(''.join(HALF_BLOCKS[pair] for pair in zip(top, bottom)), style='black on white')
        text.append('\n')
    return text


ON_TEXT = tr(' ✓ 开启 ')
OFF_TEXT = tr(' ✗ 关闭 ')
CHECK_ON = " ✓ "
CHECK_OFF = "   "


class Toggle(Checkbox):
    """开关: 加长的滑块, 开启显示 ✓ 开启(绿色), 关闭显示 ✗ 关闭

    Args:
        on_text / off_text: 滑块中的文字
    """

    def __init__(self, label='', value=False, on_text=ON_TEXT, off_text=OFF_TEXT, **kwargs):
        self.on_text = on_text
        self.off_text = off_text
        super().__init__(label, value, **kwargs)

    @property
    def _button(self):
        self.BUTTON_INNER = self.on_text if self.value else self.off_text
        return super()._button


class MultiSelect(SelectionList):
    """多选列表: 每项前面的选择框已选时显示 ✓(绿色), 未选时为空"""

    def _get_left_gutter_width(self):
        return len(Toggle.BUTTON_LEFT + CHECK_ON + Toggle.BUTTON_RIGHT + " ")

    def render_line(self, y):
        line = super(SelectionList, self).render_line(y)
        _, scroll_y = self.scroll_offset
        index = scroll_y + y
        try:
            selection = self.get_option_at_index(index)
        except OptionDoesNotExist:
            return line
        selected = selection.value in self._selected
        component = "selection-list--button" + ("-selected" if selected else "")
        if self.highlighted == index:
            component += "-highlighted"
        underlying = next(iter(line)).style or self.rich_style
        button_style = self.get_component_rich_style(component)
        side_style = Style.from_color(button_style.bgcolor, underlying.bgcolor)
        side_style += Style(meta={"option": index})
        button_style += Style(meta={"option": index})
        return Strip([
            Segment(Toggle.BUTTON_LEFT, style=side_style),
            Segment(CHECK_ON if selected else CHECK_OFF, style=button_style),
            Segment(Toggle.BUTTON_RIGHT, style=side_style),
            Segment(" ", style=underlying),
            *line,
        ])


class Segmented(Static, can_focus=True):
    """并排显示的单选项: ←→ 切换, 点击选择, 一行放不下时换行; 取值和 set_options() 的用法与 Select 相同"""

    DEFAULT_CSS = "Segmented { width: 1fr; height: auto; }"
    BINDINGS = [Binding('left', 'step(-1)', show=False), Binding('right', 'step(1)', show=False)]

    class Changed(Message):
        def __init__(self, control, value):
            super().__init__()
            self.segmented, self.value = control, value

        @property
        def control(self):
            return self.segmented

    def __init__(self, options, value=None, **kwargs):
        """
        Args:
            options: [(名称, 取值)]
        """
        super().__init__(**kwargs)
        self.options = list(options)
        self._value = value

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, value):
        if value != self._value:
            self._value = value
            self.show()
            self.post_message(self.Changed(self, value))

    def set_options(self, options):
        self.options = list(options)
        self.show()

    def on_mount(self):
        self.show()

    def on_resize(self):
        self.show()

    def places(self):
        """每个选项的位置: [(取值, 名称, 行, 起始列)]"""
        result, x, y = [], 0, 0
        for label, value in self.options:
            size = cell_len(label) + 2
            if x and self.size.width and x + size > self.size.width:
                x, y = 0, y + 1
            result.append((value, label, y, x))
            x += size
        return result

    def show(self):
        parts, row = [], 0
        for value, label, y, _ in self.places():
            if value == self._value:
                style = "bold $on-signal on $signal" if self.has_focus else "bold $on-choice on $choice"
            else:
                style = "$muted on $rule" if self.has_focus else "$muted on $panel"
            parts += ["\n"] * (y - row) + [(f" {label} ", style)]
            row = y
        self.update(ink(*parts))

    def _watch_has_focus(self):
        self.show()

    def action_step(self, delta):
        values = [value for _, value in self.options]
        if values:
            index = values.index(self._value) if self._value in values else 0
            self.value = values[max(0, min(index + delta, len(values) - 1))]

    def on_click(self, event):
        for value, label, y, x in self.places():
            if event.y == y and x <= event.x < x + cell_len(label) + 2:
                self.value = value
                return


def key_value_table(rows):
    """两列表格: [(名称, 值), ...]"""
    table = Table(box=box.SIMPLE, show_header=False, pad_edge=False, expand=False)
    table.add_column(style='bold', no_wrap=True)
    table.add_column(overflow='fold')
    for key, value in rows:
        table.add_row(str(key), Text(str(value)))
    return table


class FormView(VerticalScroll):
    """按 core.forms.Field 列表生成的表单

    字段取值保存在 self.values 中; 每次修改后按字段定义重新计算显示的字段和可选项, 并校验被修改的字段。
    没有显示的字段只占一个空行容器, 第一次显示时才生成输入组件。

    Args:
        values: 初始取值(覆盖字段的默认值), 如编辑已有条目时的当前值
        aside: 说明显示在表单外(随焦点变化), 字段下方不再重复
    """

    can_focus = False

    class Focused(Message):
        """焦点移到了另一个字段"""

        def __init__(self, key):
            super().__init__()
            self.key = key

    class Edited(Focused):
        """字段的取值变了"""

    def __init__(self, fields, ctx, values=None, aside=False, **kwargs):
        super().__init__(**kwargs)
        self.aside = aside
        self.current = None         # 焦点所在的字段
        self.fields = list(fields)
        self.by_key = {f.key: f for f in self.fields}
        self.ctx = ctx
        self.values = forms.initial_values(self.fields, ctx)
        for key, value in (values or {}).items():
            f = self.by_key.get(key)
            if f is None:
                continue
            if f.kind == 'list':
                value = forms.parse_list(value, f.sep)
            elif f.kind == 'multi':
                options = [v for v, _ in f.options(self.values)]
                value = [v for v in (value or []) if v in options]
            elif f.kind in forms.TEXT_KINDS:
                value = '' if value is None else str(value)
            elif f.kind == 'bool':
                value = bool(value)
            elif f.kind == 'select' and value not in [v for v, _ in f.options(self.values)]:
                continue
            self.values[key] = value
        self.select_options = {}
        self.sections = {}
        self.rows = {}             # 字段 → 整行
        self.parts = {}            # 已经生成的字段 → (输入组件, 错误说明, 检查结果)

    # ============================= 生成 =============================

    def compose(self):
        section = None
        visible = {f.key for f in forms.visible_fields(self.fields, self.values)}
        for f in self.fields:
            if f.section != section:
                section = f.section
                section_id = f"section-{len(self.sections)}"
                self.sections[section_id] = []
                yield SectionLine(section, classes='form-section', id=section_id)
            self.sections[section_id].append(f.key)
            row = Vertical(*self._build(f) if f.key in visible else (), classes='form-row', id=f"row-{f.key}")
            row.display = f.key in visible
            self.rows[f.key] = row
            yield row

    def _build(self, f):
        """一行里的组件: 名称、输入组件、检查结果, 下面是说明和错误"""
        label = ink(f.label, (" *", "bold $focus")) if f.required else ink(f.label)
        field = self._make_input(f)
        note, error = Static('', classes='form-note', id=f"note-{f.key}"), Static('', classes='form-error', id=f"error-{f.key}", markup=False)
        note.display = error.display = False
        self.parts[f.key] = (field, error, note)
        parts = [Horizontal(Label(label, classes='form-label'), field, note, classes='form-line')]
        if f.help and not self.aside:
            parts.append(Static(f.help, classes='form-help', markup=False))
        return [*parts, error]

    def _make_input(self, f):
        widget_id = f"field-{f.key}"
        value = self.values.get(f.key)
        if f.kind == 'bool':
            return Toggle('', value=bool(value), compact=True, id=widget_id)
        if f.kind == 'select':
            options = f.options(self.values)
            self.select_options[f.key] = [v for v, _ in options]
            if not options:
                return Select([], prompt=tr('(没有可选项)'), allow_blank=True, compact=True, id=widget_id)
            if self._short(f, options):
                return Segmented(self._short(f, options), value, id=widget_id)
            return Select([(label, v) for v, label in options], value=value, allow_blank=False, compact=True,
                          id=widget_id)
        if f.multiline:
            content = "\n".join(value or []) if f.kind == 'list' else value or ''
            area = TextArea(content, compact=True, tab_behavior='focus', show_line_numbers=False, id=widget_id,
                            placeholder=f.placeholder or (tr('名称: 内容') if f.kind == 'map' else ''))
            area.styles.height = min(max(content.count("\n") + 2, 3), 10)
            return area
        if f.kind == 'int':
            return Input('' if value is None else str(value), placeholder=f.placeholder, type='integer',
                         compact=True, id=widget_id)
        if f.kind == 'list':
            return Input(f"{f.sep} ".join(value or []), placeholder=f.placeholder, compact=True, id=widget_id)
        if f.kind == 'multi':
            # 已选择的项按当前顺序排在前面, SelectionList 按选择的先后记录顺序
            options = f.options(self.values)
            labels = dict(options)
            chosen = [v for v in value or [] if v in labels]
            ordered = [(v, labels[v]) for v in chosen] + [(v, label) for v, label in options if v not in chosen]
            return MultiSelect(*[Selection(label, v, v in chosen) for v, label in ordered], compact=True,
                                 id=widget_id)
        return Input(value or '', placeholder=f.placeholder, compact=True, id=widget_id)

    @staticmethod
    def _short(f, options):
        """选项都有短名称时返回 [(短名称, 取值)], 用并排的方式显示"""
        from .formhelp import SHORT
        names = SHORT.get(f.key)
        return [(names[value], value) for value, _ in options] if names and all(value in names for value, _ in options) else None

    def on_mount(self):
        self._refresh()

    def on_descendant_focus(self, event: events.DescendantFocus):
        f = self._field_of(event.widget)
        if f and f.key != self.current:
            self.current = f.key
            self.post_message(self.Focused(f.key))

    def set_note(self, key, text, level='faint'):
        """输入框右侧的检查结果; text 为空时隐藏"""
        if key not in self.parts:
            return
        note = self.parts[key][2]
        symbol = {'ok': "✓ ", 'warn': "▲ ", 'bad': "✗ "}.get(level, "")
        note.update(ink((symbol, f"bold ${level}"), (text, f"${level}" if level != 'ok' else "$muted")) if text else '')
        note.display = bool(text)

    # ============================= 取值变化 =============================

    def _field_of(self, widget):
        widget_id = widget.id or ''
        return self.by_key.get(widget_id[len("field-"):]) if widget_id.startswith("field-") else None

    @on(Input.Changed)
    def _input_changed(self, event):
        f = self._field_of(event.control)
        if not f:
            return
        value = event.value
        if f.kind == 'int' and value.strip():
            try:
                value = forms.parse_int(value)
            except ValueError:
                pass
        elif f.kind == 'list':
            value = forms.parse_list(value, f.sep)
        self._set(f, value)

    @on(TextArea.Changed)
    def _area_changed(self, event):
        f = self._field_of(event.control)
        if f:
            self._set(f, forms.parse_list(event.control.text, f.sep) if f.kind == 'list' else event.control.text)

    @on(SelectionList.SelectedChanged)
    def _selection_changed(self, event):
        f = self._field_of(event.selection_list)
        if f:
            self._set(f, list(event.selection_list.selected))

    @on(Select.Changed)
    def _select_changed(self, event):
        f = self._field_of(event.control)
        if f and event.value in self.select_options.get(f.key, []):
            self._set(f, event.value)

    @on(Segmented.Changed)
    def _segmented_changed(self, event):
        f = self._field_of(event.control)
        if f:
            self._set(f, event.value)

    @on(Checkbox.Changed)
    def _checkbox_changed(self, event):
        f = self._field_of(event.control)
        if f:
            self._set(f, bool(event.value))

    def _set(self, f, value):
        if self.values.get(f.key) == value and type(self.values.get(f.key)) is type(value):
            return
        self.values[f.key] = value
        self._refresh()
        self._revalidate(f.key)
        self.post_message(self.Edited(f.key))

    def _refresh(self):
        """按当前取值更新可选项和显示的字段"""
        for _ in range(len(self.fields)):
            changed = False
            for f in self.fields:
                if f.kind != 'select' or not callable(f.choices):
                    continue
                options = f.options(self.values)
                keys = [v for v, _ in options]
                if keys == self.select_options.get(f.key):
                    continue
                self.select_options[f.key] = keys
                select = self.parts[f.key][0] if f.key in self.parts else None
                current = self.values.get(f.key)
                new_value = current if current in keys else (keys[0] if keys else None)
                self.values[f.key] = new_value
                if select is not None:
                    select.set_options((isinstance(select, Segmented) and self._short(f, options)) or [(label, v) for v, label in options])
                    if new_value is not None:
                        select.value = new_value
                changed = changed or new_value != current
            if not changed:
                break

        visible = {f.key for f in forms.visible_fields(self.fields, self.values)}
        for f in self.fields:
            row = self.rows[f.key]
            if f.key in visible and f.key not in self.parts:
                row.mount(*self._build(f))
            if row.display != (f.key in visible):
                row.display = f.key in visible
            if f.key not in visible:
                self._show_error(f.key, None)
        for section_id, keys in self.sections.items():
            self.query_one(f"#{section_id}").display = any(key in visible for key in keys)

    def _revalidate(self, changed_key):
        """校验被修改的字段, 以及当前显示错误的字段(依赖关系变化后错误可能已消失)"""
        visible = {f.key for f in forms.visible_fields(self.fields, self.values)}
        for f in self.fields:
            if f.key not in visible:
                continue
            showing = self.parts[f.key][1].display
            if f.key == changed_key or showing:
                self._show_error(f.key, forms.validate_field(f, self.values, self.ctx))

    def _show_error(self, key, message):
        if key not in self.parts:
            return
        row, error = self.rows[key], self.parts[key][1]
        if not message and not error.display:
            return
        error.update(ink(("✗ ", "bold $bad"), (message, "$bad")) if message else '')
        error.display = bool(message)
        row.set_class(bool(message), '-invalid')

    # ============================= 对外 =============================

    def validate_all(self):
        """校验所有显示中的字段并显示错误, 返回 {字段: 错误}; 有错误时聚焦到第一个"""
        errors = forms.validate(self.fields, self.values, self.ctx)
        for f in self.fields:
            self._show_error(f.key, errors.get(f.key))
        if errors:
            first = next(f.key for f in self.fields if f.key in errors)
            self.parts[first][0].focus(scroll_visible=False)
            row = self.rows[first]
            self.scroll_to_widget(row)
            motion.shake(row)
            for key in errors:
                motion.flash(self.rows[key], "$bad", strength=0.25)
        return errors

    def progress(self):
        """显示中的必填项: (已正确填写的数量, 总数)"""
        visible = forms.visible_fields(self.fields, self.values)
        required = [f for f in visible if getattr(f, 'required', False)]
        done = 0
        for f in required:
            value = self.values.get(f.key)
            if value in (None, '', []) or forms.validate_field(f, self.values, self.ctx):
                continue
            done += 1
        return done, len(required)

    def visible_values(self):
        return forms.visible_values(self.fields, self.values)

    def set_value(self, key, value):
        """以编程方式修改字段(同步更新输入组件)"""
        f = self.by_key[key]
        if key not in self.parts:
            self._set(f, forms.parse_list(value, f.sep) if f.kind == 'list' else value)
            return
        widget = self.parts[key][0]
        if f.kind == 'select':
            widget.value = value
        elif f.kind == 'bool':
            widget.value = bool(value)
        elif f.kind == 'list':
            value = forms.parse_list(value, f.sep)
            if f.multiline:
                widget.text = "\n".join(value)
            else:
                widget.value = f"{f.sep} ".join(value)
        elif f.multiline:
            value = value or ''
            widget.text = value
        elif f.kind == 'multi':
            widget.deselect_all()
            for item in value or []:
                widget.select(item)
            value = list(widget.selected)
        else:
            widget.value = '' if value is None else str(value)
        self._set(f, value)


def header():
    """所有页面共用的顶栏"""
    from .components import header as app_header
    return app_header()
