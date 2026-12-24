"""弹出对话框: 确认、输入、部署确认、卸载确认、选择、导入、二维码、快捷键帮助、界面设置"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Checkbox, Input, Label, OptionList, Select, Static, TextArea
from textual.widgets.option_list import Option

from .base import MDialog
from .nav import GLOBAL_KEYS
from .theme import tone
from .visual import blend, ink, lines
from .widgets import Toggle, key_value_table


def dialog_title(text, danger=False):
    """对话框标题栏: 危险操作为红底, 其它为信号黄色条"""
    if danger:
        return Static(ink((" ! ", "bold $on-bad on $bad"), (f" {text}", "bold $bad")), classes='dialog-title')
    return Static(ink(("▌", "$signal"), (f" {text}", "bold $heading")), classes='dialog-title')


class ConfirmDialog(MDialog):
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
        with Vertical(classes='dialog' + (' -danger' if self.danger else '')):
            yield dialog_title(self.title_text, self.danger)
            with VerticalScroll(classes='dialog-scroll'):
                yield Static(self.message, markup=False, classes='dialog-body')
            with Horizontal(classes='buttons'):
                yield Button(self.confirm_label, variant='error' if self.danger else 'primary', id='ok')
                yield Button(tr('取消'), id='cancel')

    def on_mount(self):
        self.query_one('#cancel' if self.danger else '#ok', Button).focus()

    @on(Button.Pressed)
    def _pressed(self, event):
        self.dismiss(event.button.id == 'ok')

    def action_confirm(self):
        self.dismiss(True)

    def action_cancel(self):
        self.dismiss(False)


class InputDialog(MDialog):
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
            yield dialog_title(self.title_text)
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
            from . import motion
            motion.shake(self.query_one('.dialog'))
            return
        self.dismiss(value)

    @on(Input.Changed, '#value')
    def _changed(self):
        self.query_one('#error').display = False

    @on(Button.Pressed, '#cancel')
    def action_cancel(self):
        self.dismiss(None)


class DeployConfirmDialog(MDialog):
    """部署前确认: 展示选项摘要和注意事项; 返回 True / False"""

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]

    def __init__(self, prepared):
        super().__init__()
        self.prepared = prepared

    def compose(self):
        from .visual import code_chip
        prepared = self.prepared
        method = "Docker" if prepared.method == 'docker' else "systemd"
        with Vertical(classes='dialog dialog-wide'):
            yield Static(ink(code_chip(prepared.protocol.name), " ",
                             (tr('确认部署 {name} · {name2} ({method})').format(
                                 name=prepared.protocol.name, name2=prepared.name, method=method), "bold $heading")),
                         classes='dialog-title')
            with VerticalScroll(classes='dialog-scroll'):
                yield Static(key_value_table(prepared.summary.items()))
                for warning in prepared.warnings:
                    yield Static(ink(("▲ ", "bold $warn"), (warning, "$warn")), classes='warning')
            with Horizontal(classes='buttons'):
                yield Button(tr('确认部署'), variant='primary', id='ok')
                yield Button(tr('取消'), id='cancel')

    @on(Button.Pressed)
    def _pressed(self, event):
        self.dismiss(event.button.id == 'ok')

    def action_cancel(self):
        self.dismiss(False)


class UninstallDialog(MDialog):
    """卸载确认; 返回 {'remove_image': bool, 'domains': [...]}, 取消时返回 None"""

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]
    CONFIRM_WORD = "yes"

    def __init__(self, plan):
        super().__init__()
        self.plan = plan

    def compose(self):
        plan = self.plan
        others = [d for d in plan.acme_domains if d not in plan.mscript_domains]
        with Vertical(classes='dialog dialog-wide -danger'):
            yield dialog_title(tr('卸载 Mihomo'), danger=True)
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


class ChoiceDialog(MDialog):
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
            yield dialog_title(self.title_text)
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


class ImportDialog(MDialog):
    """导入代理或整份配置: 粘贴分享链接 / 订阅内容, 或填写订阅地址

    返回 ('text', 内容) 或 ('url', 地址), 取消时返回 None
    """

    BINDINGS = [Binding('escape', 'cancel', tr('取消'))]

    def __init__(self, title=tr('导入出站代理'), message=tr('粘贴分享链接(每行一个)、base64 编码的订阅内容或含 proxies 的 YAML:'),
                 url_message=tr('或者填写订阅地址(一次性导入; 需要自动更新的订阅请添加为代理集合):')):
        super().__init__()
        self.title_text, self.message, self.url_message = title, message, url_message

    def compose(self):
        with Vertical(classes='dialog dialog-wide'):
            yield dialog_title(self.title_text)
            yield Static(self.message, classes='dialog-body', markup=False)
            yield TextArea('', id='paste', classes='paste')
            yield Static(self.url_message, classes='dialog-body', markup=False)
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


class QRDialog(MDialog):
    """分享链接的二维码; 多个链接时用 ← → 切换, c 复制当前链接"""

    BINDINGS = [
        Binding('escape', 'close', tr('返回')),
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
            yield dialog_title(self.title_text)
            with VerticalScroll(classes='qr-scroll'):
                yield Static(qr_text(self.uris[0]), id='qr', classes='qr')
            yield Static(self.uris[0], id='qr-uri', markup=False, classes='uri')
            yield Static('', id='qr-hint', classes='hint')
            with Horizontal(classes='buttons'):
                yield Button(tr('复制链接'), variant='primary', id='copy')
                yield Button(tr('返回'), id='close')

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
            from . import motion
            motion.flash(self.query_one('#qr-uri'))

    @on(Button.Pressed, '#copy')
    def action_copy(self):
        self.app.copy_to_clipboard(self.uris[self.index])
        from . import motion
        motion.flash(self.query_one('#qr-uri'), "$ok")
        self.notify(tr('已复制分享链接'))

    @on(Button.Pressed, '#close')
    def action_close(self):
        self.dismiss(None)


class HelpDialog(MDialog):
    """快捷键帮助: 当前页面可用的按键和全局按键

    Args:
        rows: [(按键, 说明), ...]
    """

    BINDINGS = [Binding('escape', 'close', tr('返回')), Binding('question_mark', 'close', tr('返回'), show=False)]
    def __init__(self, title, rows):
        super().__init__()
        self.title_text = title
        self.rows = list(rows)

    def compose(self):
        with Vertical(classes='dialog dialog-wide'):
            yield dialog_title(tr('快捷键 · {title_text}').format(title_text=self.title_text))
            with VerticalScroll(classes='dialog-scroll'):
                yield Static(self.table(tr('当前页面'), self.rows), id='help-page')
                yield Static(self.table(tr('任何页面'), GLOBAL_KEYS), id='help-global')
            with Horizontal(classes='buttons'):
                yield Button(tr('知道了'), variant='primary', id='close')

    def restyle(self):
        self.query_one('#help-page', Static).update(self.table(tr('当前页面'), self.rows))
        self.query_one('#help-global', Static).update(self.table(tr('任何页面'), GLOBAL_KEYS))

    @staticmethod
    def table(title, rows):
        from rich import box
        from rich.table import Table
        table = Table(title=title, title_style=f"bold {tone('heading')}", title_justify='left', box=box.SIMPLE_HEAD,
                      show_header=False, expand=True, pad_edge=False, border_style=tone('rule'))
        table.add_column(no_wrap=True, width=14)
        table.add_column(style=tone('foreground'), ratio=1)
        for key, description in rows:
            table.add_row(Text.assemble((f" {key} ", f"bold {tone('chip-text')} on {tone('rule')}")), description)
        return table

    @on(Button.Pressed, '#close')
    def action_close(self):
        self.dismiss(None)


class UISettingsDialog(MDialog):
    """界面设置: 主题、色彩、动效、启动动画、语言; 修改立即生效并保存"""

    BINDINGS = [Binding('escape', 'close', tr('返回'))]
    COLOR_CHOICES = (('auto', tr('自动识别(启动时询问终端)')), ('truecolor', tr('真彩: 1600 万色')),
                     ('256', tr('256 色: 专门调过的配色')))
    MOTION_CHOICES = (('full', tr('完整: 换页、数字过渡、移动的光点')),
                      ('basic', tr('简化: 只保留换页和数字过渡')),
                      ('none', tr('关闭: 没有动画')))
    STRIP = ("#101D32", "#1866E0", "#30A890", "#FFDA39", "#E76624", "#C13B9F")

    def compose(self):
        from .. import i18n
        from .theme import THEMES
        from .visual import load_preference
        ours = [theme.name for theme in THEMES]
        names = {'mscript': tr('MScript 深色(默认)'), 'mscript-day': tr('MScript 日间'),
                 'mscript-contrast': tr('MScript 高对比')}
        others = sorted(name for name in self.app.available_themes if name not in ours)
        theme_choices = [(names[name], name) for name in ours] + [(name, name) for name in others]
        path = self.app.ctx.paths.ui_file
        color = load_preference(path, 'color', str)
        with Vertical(classes='dialog dialog-wide'):
            yield dialog_title(tr('界面设置'))
            for label, widget in (
                    (tr('主题'), Select(theme_choices, allow_blank=False, compact=True, id='set-theme',
                                        value=self.app.theme if self.app.theme in self.app.available_themes else 'mscript')),
                    (tr('色彩'), Select([(text, key) for key, text in self.COLOR_CHOICES], allow_blank=False, compact=True,
                                        id='set-color', value=color if color in ('truecolor', '256') else 'auto')),
                    ('', Static(id='color-strip')),
                    (tr('动效'), Select([(text, key) for key, text in self.MOTION_CHOICES], allow_blank=False, compact=True,
                                        id='set-motion', value=self.app.animation_level)),
                    (tr('启动动画'), Toggle('', value=load_preference(path, 'splash', bool) is not False, compact=True,
                                            id='set-splash')),
                    (tr('语言'), Select([(i18n.label(code), code) for code in i18n.CODES], allow_blank=False, compact=True,
                                        id='set-language', value=i18n.language()))):
                with Horizontal(classes='form-line'):
                    yield Label(label, classes='form-label')
                    yield widget
            yield Static(tr('修改后马上生效并保存; 切换语言会重新打开界面'), classes='hint')
            with Horizontal(classes='buttons'):
                yield Button(tr('完成'), variant='primary', id='close')

    def on_mount(self):
        super().on_mount()
        self.show_strip()

    def show_strip(self):
        """按当前色彩设置画出的渐变和说明, 用来判断终端显示得对不对"""
        width, stops = 40, self.STRIP
        parts = []
        for index in range(width):
            place = index / (width - 1) * (len(stops) - 1)
            step = min(int(place), len(stops) - 2)
            parts.append((" ", f"on {blend(stops[step], stops[step + 1], place - step)}"))
        note = tr('现在用真彩: 这一条应该平滑过渡; 颜色不对就选 256 色') if self.app.color_depth == 'truecolor' else \
            tr('现在用 256 色: 这一条是一格一格的')
        self.query_one('#color-strip', Static).update(lines(ink(*parts), ink((note, "$muted"))))

    @on(Select.Changed, '#set-theme')
    def _theme(self, event):
        if event.value and event.value != self.app.theme:
            self.app.theme = event.value

    @on(Select.Changed, '#set-color')
    def _color(self, event):
        from .visual import load_preference
        if event.value and event.value != (load_preference(self.app.ctx.paths.ui_file, 'color', str) or 'auto'):
            self.app.set_color(event.value)
            self.show_strip()

    @on(Select.Changed, '#set-motion')
    def _motion(self, event):
        if event.value:
            self.app.set_motion(event.value)

    @on(Select.Changed, '#set-language')
    def _language(self, event):
        from .. import i18n
        if event.value and event.value != i18n.language():
            self.dismiss(None)
            self.app.call_later(self.app.change_language, event.value)

    @on(Checkbox.Changed, '#set-splash')
    def _splash(self, event):
        from ..i18n import save_preference
        save_preference(self.app.ctx.paths.ui_file, 'splash', bool(event.value))

    @on(Button.Pressed, '#close')
    def action_close(self):
        self.dismiss(None)
