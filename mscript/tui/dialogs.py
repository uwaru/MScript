"""弹出对话框: 确认、输入、部署确认、卸载确认、选择、导入、二维码、快捷键帮助"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, OptionList, Static, TextArea
from textual.widgets.option_list import Option

from .widgets import Toggle, key_value_table


class ConfirmDialog(ModalScreen):
    """确认对话框; 返回 True / False (y 确认, n / Esc 取消)"""

    BINDINGS = [
        Binding('escape', 'cancel', tr('取消')),
        Binding('y', 'confirm', tr('确认')),
        Binding('n', 'cancel', tr('取消'), show=False),
    ]

    def __init__(self, title, message, confirm_label=tr('确定'), danger=False):
        super().__init__()
        self.title_text = title
        self.message = message
        self.confirm_label = confirm_label
        self.danger = danger

    def compose(self):
        with Vertical(classes='dialog'):
            yield Label(self.title_text, classes='dialog-title')
            yield Static(self.message, markup=False, classes='dialog-body')
            with Horizontal(classes='buttons'):
                yield Button(self.confirm_label, variant='error' if self.danger else 'primary', id='ok')
                yield Button(tr('取消'), id='cancel')

    @on(Button.Pressed)
    def _pressed(self, event):
        self.dismiss(event.button.id == 'ok')

    def action_confirm(self):
        self.dismiss(True)

    def action_cancel(self):
        self.dismiss(False)


class InputDialog(ModalScreen):
    """输入对话框; 返回输入的文本(去掉首尾空白), 取消时返回 None

    Args:
        check: check(文本) 返回错误说明或 None
    """

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]

    def __init__(self, title, message, value='', placeholder='', check=None):
        super().__init__()
        self.title_text = title
        self.message = message
        self.value = value
        self.placeholder = placeholder
        self.check = check

    def compose(self):
        with Vertical(classes='dialog'):
            yield Label(self.title_text, classes='dialog-title')
            yield Static(self.message, markup=False, classes='dialog-body')
            yield Input(self.value, placeholder=self.placeholder, id='value')
            yield Static('', classes='form-error', id='error', markup=False)
            with Horizontal(classes='buttons'):
                yield Button(tr('确定'), variant='primary', id='ok')
                yield Button(tr('取消'), id='cancel')

    def on_mount(self):
        self.query_one('#error').display = False
        self.query_one('#value', Input).focus()

    @on(Button.Pressed, '#ok')
    @on(Input.Submitted)
    def _submit(self):
        value = self.query_one('#value', Input).value.strip()
        error = tr('不能为空') if not value else (self.check(value) if self.check else None)
        if error:
            label = self.query_one('#error', Static)
            label.update(error)
            label.display = True
            return
        self.dismiss(value)

    @on(Button.Pressed, '#cancel')
    def action_cancel(self):
        self.dismiss(None)


class DeployConfirmDialog(ModalScreen):
    """部署前确认: 展示选项摘要和注意事项; 返回 True / False"""

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]

    def __init__(self, prepared):
        super().__init__()
        self.prepared = prepared

    def compose(self):
        prepared = self.prepared
        method = "Docker" if prepared.method == 'docker' else "systemd"
        with Vertical(classes='dialog dialog-wide'):
            yield Label(tr('确认部署 {name} · {name2} ({method})').format(name=prepared.protocol.name, name2=prepared.name, method=method), classes='dialog-title')
            with VerticalScroll(classes='dialog-scroll'):
                yield Static(key_value_table(prepared.summary.items()))
                for warning in prepared.warnings:
                    yield Static(Text(f"⚠ {warning}"), classes='warning')
            with Horizontal(classes='buttons'):
                yield Button(tr('确认部署'), variant='primary', id='ok')
                yield Button(tr('取消'), id='cancel')

    @on(Button.Pressed)
    def _pressed(self, event):
        self.dismiss(event.button.id == 'ok')

    def action_cancel(self):
        self.dismiss(False)


class UninstallDialog(ModalScreen):
    """卸载确认; 返回 {'remove_image': bool, 'domains': [...]}, 取消时返回 None"""

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]
    CONFIRM_WORD = "yes"

    def __init__(self, plan):
        super().__init__()
        self.plan = plan

    def compose(self):
        plan = self.plan
        others = [d for d in plan.acme_domains if d not in plan.mscript_domains]
        with Vertical(classes='dialog dialog-wide'):
            yield Label(tr('卸载 Mihomo'), classes='dialog-title')
            with VerticalScroll(classes='dialog-scroll'):
                yield Static(tr('将删除以下内容:\n') + "\n".join(f"  • {item}" for item in plan.items), markup=False)
                if plan.has_docker:
                    yield Toggle(tr('同时删除 Mihomo Docker 镜像'), id='remove-image')
                for index, domain in enumerate(plan.mscript_domains):
                    yield Toggle(tr('从 acme.sh 移除证书 {domain}').format(domain=domain), value=True, id=f"cert-{index}")
                if others:
                    yield Static(tr('acme.sh 中的其它证书不会处理: {v0}').format(v0=', '.join(others)), markup=False, classes='hint')
                yield Static(tr('输入 {CONFIRM_WORD} 确认卸载:').format(CONFIRM_WORD=self.CONFIRM_WORD), markup=False)
                yield Input(placeholder=self.CONFIRM_WORD, id='confirm')
            with Horizontal(classes='buttons'):
                yield Button(tr('卸载'), variant='error', id='ok', disabled=True)
                yield Button(tr('取消'), id='cancel')

    @on(Input.Changed, '#confirm')
    def _typed(self, event):
        self.query_one('#ok', Button).disabled = event.value.strip().lower() != self.CONFIRM_WORD

    @on(Button.Pressed, '#ok')
    def _confirm(self):
        remove_image = self.plan.has_docker and self.query_one('#remove-image', Checkbox).value
        domains = [domain for index, domain in enumerate(self.plan.mscript_domains)
                   if self.query_one(f"#cert-{index}", Checkbox).value]
        self.dismiss({'remove_image': remove_image, 'domains': domains})

    @on(Button.Pressed, '#cancel')
    def action_cancel(self):
        self.dismiss(None)


class ChoiceDialog(ModalScreen):
    """从列表中选择一项; 返回选项的值, 取消时返回 None

    Args:
        choices: [(值, 说明), ...]
    """

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]

    def __init__(self, title, choices, message=''):
        super().__init__()
        self.title_text = title
        self.choices = list(choices)
        self.message = message

    def compose(self):
        with Vertical(classes='dialog'):
            yield Label(self.title_text, classes='dialog-title')
            if self.message:
                yield Static(self.message, markup=False, classes='dialog-body')
            yield OptionList(*[Option(label, id=str(index)) for index, (_, label) in enumerate(self.choices)],
                             id='choices')
            with Horizontal(classes='buttons'):
                yield Button(tr('取消'), id='cancel')

    def on_mount(self):
        self.query_one('#choices', OptionList).focus()

    @on(OptionList.OptionSelected)
    def _selected(self, event):
        self.dismiss(self.choices[int(event.option.id)][0])

    @on(Button.Pressed, '#cancel')
    def action_cancel(self):
        self.dismiss(None)


class ImportDialog(ModalScreen):
    """导入代理: 粘贴分享链接 / 订阅内容, 或填写订阅地址

    返回 ('text', 内容) 或 ('url', 地址), 取消时返回 None
    """

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]

    def compose(self):
        with Vertical(classes='dialog dialog-wide'):
            yield Label(tr('导入出站代理'), classes='dialog-title')
            yield Static(tr('粘贴分享链接(每行一个)、base64 编码的订阅内容或含 proxies 的 YAML:'), classes='dialog-body')
            yield TextArea('', id='paste', classes='paste')
            yield Static(tr('或者填写订阅地址(一次性导入; 需要自动更新的订阅请添加为代理集合):'), classes='dialog-body')
            yield Input(placeholder="https://...", id='url')
            with Horizontal(classes='buttons'):
                yield Button(tr('导入'), variant='primary', id='ok')
                yield Button(tr('取消'), id='cancel')

    def on_mount(self):
        self.query_one('#paste', TextArea).focus()

    @on(Button.Pressed, '#ok')
    def _ok(self):
        url = self.query_one('#url', Input).value.strip()
        text = self.query_one('#paste', TextArea).text.strip()
        if url:
            self.dismiss(('url', url))
        elif text:
            self.dismiss(('text', text))
        else:
            self.notify(tr('请粘贴内容或填写订阅地址'), severity='warning')

    @on(Button.Pressed, '#cancel')
    def action_cancel(self):
        self.dismiss(None)


class QRDialog(ModalScreen):
    """分享链接的二维码; 多个链接时用 ← → 切换, c 复制当前链接"""

    BINDINGS = [
        Binding('escape', 'close', tr('关闭')),
        Binding('c', 'copy', tr('复制链接')),
        Binding('left', 'switch(-1)', tr('上一个'), show=False),
        Binding('right', 'switch(1)', tr('下一个'), show=False),
    ]

    def __init__(self, title, uris):
        super().__init__()
        self.title_text = title
        self.uris = list(uris)
        self.index = 0

    def compose(self):
        from .widgets import qr_text
        with Vertical(classes='dialog dialog-qr'):
            yield Label(self.title_text, classes='dialog-title', markup=False)
            with VerticalScroll(classes='qr-scroll'):
                yield Static(qr_text(self.uris[0]), id='qr', classes='qr')
            yield Static(self.uris[0], id='qr-uri', markup=False, classes='uri')
            yield Static('', id='qr-hint', classes='hint')
            with Horizontal(classes='buttons'):
                yield Button(tr('复制链接'), variant='primary', id='copy')
                yield Button(tr('关闭'), id='close')

    def on_mount(self):
        self.show()

    def show(self):
        from .widgets import qr_text
        uri = self.uris[self.index]
        self.query_one('#qr', Static).update(qr_text(uri))
        self.query_one('#qr-uri', Static).update(uri)
        hint = tr('用手机客户端扫描二维码导入 · c 复制链接')
        if len(self.uris) > 1:
            hint = tr('第 {v0}/{v1} 个 · ← → 切换 · ').format(v0=self.index + 1, v1=len(self.uris)) + hint
        self.query_one('#qr-hint', Static).update(hint)

    def action_switch(self, delta):
        if len(self.uris) > 1:
            self.index = (self.index + delta) % len(self.uris)
            self.show()

    @on(Button.Pressed, '#copy')
    def action_copy(self):
        self.app.copy_to_clipboard(self.uris[self.index])
        self.notify(tr('已复制分享链接'))

    @on(Button.Pressed, '#close')
    def action_close(self):
        self.dismiss(None)


class HelpDialog(ModalScreen):
    """快捷键帮助: 当前页面可用的按键和全局按键

    Args:
        rows: [(按键, 说明), ...]
    """

    BINDINGS = [Binding('escape', 'close', tr('关闭')), Binding('question_mark', 'close', tr('关闭'), show=False)]
    GLOBAL_KEYS = (
        ("Ctrl+P", tr('命令面板: 搜索任意功能、协议、节点和配置模块')),
        ("?", tr('显示这个帮助')),
        ("Ctrl+T", tr('切换主题(配色会保存)')),
        ("F2", "Language / " + tr('切换语言')),
        ("Esc", tr('返回上一页 / 关闭对话框')),
        ("Tab", tr('在输入框、按钮之间移动')),
        ("Ctrl+Q", tr('退出')),
    )

    def __init__(self, title, rows):
        super().__init__()
        self.title_text = title
        self.rows = list(rows)

    def compose(self):
        with Vertical(classes='dialog dialog-wide'):
            yield Label(tr('快捷键 · {title_text}').format(title_text=self.title_text), classes='dialog-title', markup=False)
            with VerticalScroll(classes='dialog-scroll'):
                yield Static(self.table(tr('当前页面'), self.rows))
                yield Static(self.table(tr('任何页面'), self.GLOBAL_KEYS))
            with Horizontal(classes='buttons'):
                yield Button(tr('知道了'), variant='primary', id='close')

    @staticmethod
    def table(title, rows):
        from rich import box
        from rich.table import Table
        table = Table(title=title, title_style='bold', title_justify='left', box=box.SIMPLE_HEAD,
                      show_header=False, expand=True, pad_edge=False)
        table.add_column(style='bold #38BDF8', no_wrap=True, width=14)
        table.add_column()
        for key, description in rows:
            table.add_row(key, description)
        return table

    @on(Button.Pressed, '#close')
    def action_close(self):
        self.dismiss(None)
