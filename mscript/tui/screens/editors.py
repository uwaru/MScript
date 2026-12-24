"""通用编辑屏幕: 由字段定义生成的表单、YAML 文本编辑"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Footer, Static, TextArea

from ...core import yamlio
from ...core.errors import ConfigError
from ...core.forms import FormContext
from .. import motion
from ..base import MScreen
from ..formhelp import FieldPanel
from ..visual import ink
from ..widgets import header, FormView


SPLIT = 120             # 达到这个宽度时在右侧显示当前这一项的说明


def error_text(errors):
    if isinstance(errors, str):
        errors = [errors]
    return "\n".join(f"• {error}" for error in errors)


class FormScreen(MScreen):
    """表单编辑屏幕

    Args:
        on_save: on_save(表单中显示的字段的取值) 返回 None 表示保存成功(关闭屏幕),
                 或返回错误说明(字符串或列表)
        saved_message: 保存后的提示; 不给出时说明怎么让草稿生效, 空字符串不提示
        description: 表单上方的说明
    """

    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('ctrl+s', 'save', tr('保存')),
    ]
    SAVE_LABEL = tr('保存到草稿')

    def __init__(self, title, fields, values=None, on_save=None, description='', form_ctx=None, saved_message=None,
                 save_label=None):
        super().__init__()
        self.title_text = title
        self.sub_title = title.split(' · ')[0]
        self.fields = fields
        self.initial = values
        self.on_save = on_save
        self.description = description
        self.form_ctx = form_ctx or FormContext()
        self.saved_message = saved_message
        if save_label:
            self.SAVE_LABEL = save_label

    def compose(self):
        yield header()
        yield Static(self.title_text, classes='screen-title')
        if self.description:
            yield Static(self.description, classes='hint', markup=False)
        wide = self.app.size.width >= SPLIT
        with Horizontal(classes='form-split'):
            yield FormView(self.fields, self.form_ctx, values=self.initial, aside=wide, id='form')
            if wide:
                with Vertical(classes='form-aside'):
                    yield FieldPanel(None, id='field-panel', classes='box')
                    yield from self.side_panels()
        yield Static('', id='form-errors', classes='form-error', markup=False)
        with Horizontal(classes='buttons'):
            yield Static('', id='form-progress', classes='hint button-hint')
            yield from self.extra_buttons()
            yield Button(self.SAVE_LABEL, variant='primary', id='save')
            yield Button(tr('取消'), id='cancel')
        yield Footer()

    def extra_buttons(self):
        return ()

    def side_panels(self):
        """说明下方的其它内容"""
        return ()

    @on(FormView.Focused)
    def show_help(self):
        """右侧讲解焦点所在的一项"""
        form = self.form
        for panel in self.query('#field-panel'):
            panel.show(form.by_key.get(form.current), dict(form.values))

    def on_mount(self):
        self.query_one('#form-errors').display = False
        self.call_after_refresh(self.show_progress)

    def on_input_changed(self):
        self.call_after_refresh(self.show_progress)

    def on_select_changed(self):
        self.call_after_refresh(self.show_progress)

    def on_checkbox_changed(self):
        self.call_after_refresh(self.show_progress)

    def on_selection_list_selected_changed(self):
        self.call_after_refresh(self.show_progress)

    def show_progress(self):
        """按钮左侧: 必填项完成度 ▮▮▮▯ 和保存快捷键"""
        try:
            done, total = self.form.progress()
        except Exception:
            return
        parts = []
        if total:
            parts += [(tr('必填 {done}/{total} ').format(done=done, total=total),
                       "bold $ok" if done == total else "bold $heading"),
                      ("▮" * done, "$ok"), ("▮" * (total - done), "$track"), "   "]
        parts.append(("Ctrl+S " + self.SAVE_LABEL, "$muted"))
        self.query_one('#form-progress', Static).update(ink(*parts))

    @property
    def form(self):
        return self.query_one('#form', FormView)

    @on(Button.Pressed, '#save')
    def _save_pressed(self):
        self.action_save()

    @on(Button.Pressed, '#cancel')
    def _cancel_pressed(self):
        self.app.pop_screen()

    def show_errors(self, errors):
        label = self.query_one('#form-errors', Static)
        label.update(error_text(errors) if errors else '')
        label.display = bool(errors)
        if errors:
            motion.shake(label)

    def collect(self):
        """校验表单, 通过时返回显示中的字段的取值, 否则返回 None"""
        errors = self.form.validate_all()
        if errors:
            self.show_errors(tr('表单中有错误, 请按提示修改'))
            return None
        self.show_errors(None)
        return self.form.visible_values()

    def action_save(self):
        values = self.collect()
        if values is None:
            return
        errors = self.on_save(values) if self.on_save else None
        if errors:
            self.show_errors(errors)
            return
        self.app.pop_screen()
        message = self.app.active.saved_hint() if self.saved_message is None else self.saved_message
        if message:
            self.app.notify(message)


class YamlEditScreen(MScreen):
    """YAML 文本编辑屏幕

    Args:
        on_save: on_save(解析出的数据, ruamel 结构, 保留注释) 返回 None 表示保存成功, 或返回错误说明
    """

    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('ctrl+s', 'save', tr('保存')),
    ]

    def __init__(self, title, text, on_save, description=''):
        super().__init__()
        self.title_text = title
        self.sub_title = title.split(' · ')[0]
        self.text = text
        self.on_save = on_save
        self.description = description

    def compose(self):
        yield header()
        yield Static(self.title_text, classes='screen-title')
        yield Static(self.description or tr('直接编辑 YAML, Ctrl+S 保存到草稿; 以 # 开头的行是注释'), classes='hint',
                     markup=False)
        yield TextArea(self.text, id='editor', show_line_numbers=True, tab_behavior='indent')
        yield Static('', id='yaml-errors', classes='form-error', markup=False)
        with Horizontal(classes='buttons'):
            yield Button(tr('保存到草稿'), variant='primary', id='save')
            yield Button(tr('取消'), id='cancel')
        yield Footer()

    def on_mount(self):
        self.query_one('#yaml-errors').display = False
        self.query_one('#editor', TextArea).focus()

    @on(Button.Pressed, '#save')
    def _save_pressed(self):
        self.action_save()

    @on(Button.Pressed, '#cancel')
    def _cancel_pressed(self):
        self.app.pop_screen()

    def show_errors(self, errors):
        label = self.query_one('#yaml-errors', Static)
        label.update(Text(error_text(errors)) if errors else '')
        label.display = bool(errors)
        if errors:
            motion.shake(label)

    def action_save(self):
        text = self.query_one('#editor', TextArea).text
        try:
            data = yamlio.loads(text)
        except ConfigError as e:
            self.show_errors(tr('YAML 格式错误: {e}').format(e=e))
            return
        errors = self.on_save(data)
        if errors:
            self.show_errors(errors)
            return
        self.app.pop_screen()
        self.app.notify(self.app.active.saved_hint())
