"""语言选择: 第一次启动时选择界面语言, 运行中按 F2 切换(切换后重新启动程序)

只导入 textual 和 mscript.i18n: 第一次启动时在导入其它界面模块之前运行。
"""

from __future__ import annotations

from textual import on
from textual.app import App
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Label, OptionList, Static
from textual.widgets.option_list import Option

from .. import i18n

TITLE = "Language · Язык · زبان · 語言 · 语言"
PICKER_CSS = """
Screen {
    align: center middle;
    background: #0B1120;
}

#language-box {
    width: 56;
    height: auto;
    border: round #38BDF8;
    background: #0F172A;
    padding: 1 2;
}

#language-title {
    width: 100%;
    content-align: center middle;
    text-style: bold;
    color: #F472B6;
    margin-bottom: 1;
}

#language-hint {
    width: 100%;
    content-align: center middle;
    color: #94A3B8;
    margin-top: 1;
}

#languages {
    height: auto;
    border: none;
    background: #0F172A;
}
"""


def language_options(current=None):
    return [Option(("● " if code == current else "  ") + i18n.label(code), id=code) for code in i18n.CODES]


class LanguageBox(Vertical):
    def __init__(self, current=None, **kwargs):
        super().__init__(id='language-box', **kwargs)
        self.current = current

    def compose(self):
        yield Label(TITLE, id='language-title')
        yield OptionList(*language_options(self.current), id='languages')
        yield Static("↑↓ Enter", id='language-hint')

    def on_mount(self):
        options = self.query_one('#languages', OptionList)
        options.highlighted = i18n.CODES.index(self.current) if self.current in i18n.CODES else 0
        options.focus()


class LanguagePickerApp(App):
    """第一次启动时选择语言; 返回选择的语言代码(按 Esc 时为默认语言)"""

    CSS = PICKER_CSS
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding('escape', 'default', show=False), Binding('ctrl+q', 'default', show=False)]

    def compose(self):
        yield LanguageBox()

    @on(OptionList.OptionSelected, '#languages')
    def _selected(self, event):
        self.exit(event.option.id)

    def action_default(self):
        self.exit(i18n.DEFAULT)


class LanguageDialog(ModalScreen):
    """运行中切换语言; 返回选择的语言代码, 取消时返回 None"""

    DEFAULT_CSS = PICKER_CSS.replace("Screen {", "LanguageDialog {").replace("background: #0B1120;", "")
    BINDINGS = [Binding('escape', 'cancel', show=False)]

    def compose(self):
        yield LanguageBox(i18n.language())

    @on(OptionList.OptionSelected, '#languages')
    def _selected(self, event):
        self.dismiss(event.option.id)

    def action_cancel(self):
        self.dismiss(None)


def pick_language():
    """运行第一次启动的语言选择界面, 返回语言代码"""
    return LanguagePickerApp().run() or i18n.DEFAULT
