"""界面组件: 顶栏(位置、草稿提醒、时钟)、底部提示条、区块标题"""

from __future__ import annotations

from mscript.i18n import tr

from datetime import datetime

from rich.cells import cell_len
from textual import events
from textual.containers import Horizontal
from textual.widgets import Static

from .theme import fill
from .visual import ink

# ============================= 顶栏 =============================


class AppHeader(Horizontal):
    """顶栏: 当前位置、未应用的草稿和时钟; 点击草稿提示打开「应用修改」"""

    DEFAULT_CSS = """
    AppHeader {
        dock: top;
        height: 3;
        padding: 1 2 0 2;
        background: $background;
    }
    AppHeader > #crumbs { width: 1fr; }
    AppHeader > #draft-pill { width: auto; }
    AppHeader > #clock { width: auto; padding-left: 2; color: $faint; }
    """

    def compose(self):
        yield Static(id='crumbs')
        yield Static(id='draft-pill')
        yield Static(id='clock')

    def on_mount(self):
        self.update_all()
        self.set_interval(1.0, self.tick)

    def tick(self):
        self.query_one('#clock', Static).update(datetime.now().strftime("%H:%M:%S"))

    def update_all(self):
        self.update_crumbs()
        self.update_draft()
        self.tick()

    def update_crumbs(self):
        crumbs = crumb_titles(self.app, self.screen)
        parts = []
        for index, title in enumerate(crumbs):
            if index:
                parts.append((" › ", "$faint"))
            last = index == len(crumbs) - 1
            parts.append((title, "bold $heading" if last else "$muted"))
        width = self.query_one('#crumbs').size.width or 60
        while len(crumbs) > 1 and cell_len("".join(text for text, _ in parts)) > width - 2:
            crumbs = crumbs[1:]
            parts = [("… › ", "$faint")] + parts[2:]
        self.query_one('#crumbs', Static).update(ink(*parts))

    def update_draft(self):
        pill = self.query_one('#draft-pill', Static)
        count = self.app.active.draft_count()
        pill.display = bool(count)
        if count:
            text = tr(' 草稿 +{added} -{removed} 未应用 ') if self.app.scope == 'server' else tr(' 改动 +{added} -{removed} 没保存 ')
            pill.update(ink((text.format(added=count[0], removed=count[1]), "bold $on-signal on $signal")))

    def on_click(self, event: events.Click):
        if event.widget is not None and event.widget.id == 'draft-pill':
            self.app.open_screen('apply')


def crumb_titles(app, screen):
    """从所在工作区的首页到当前屏幕的标题(不含对话框)"""
    from textual.screen import ModalScreen
    titles, client = [], app.scope == 'client'
    for item in app.screen_stack:
        if isinstance(item, ModalScreen) or (client and getattr(getattr(item, 'ctx', None), 'scope', '') != 'client'):
            continue
        title = getattr(item, 'CRUMB', None) or item.sub_title or getattr(item, 'SUB_TITLE', '') or ''
        if title and (not titles or titles[-1] != title):
            titles.append(title)
        if item is screen:
            break
    return titles or [tr('首页')]


def header():
    """所有页面共用的顶栏"""
    return AppHeader()


# ============================= 提示条 =============================


class HintBar(Static):
    """底部提示条: 平时是当前页面的操作提示; 需要用户处理时(urgent)变成信号黄底

    update() 与 Static 相同; urgent(文字) 显示需要处理的提示, calm() 恢复普通样式。
    """

    DEFAULT_CSS = """
    HintBar {
        height: auto;
        padding: 0 2;
        color: $muted;
        background: $background;
    }
    HintBar.-urgent {
        background: $signal;
        color: $on-signal;
        text-style: bold;
    }
    """

    def urgent(self, message):
        self.set_class(True, '-urgent')
        self.update(ink(("▶ ", "bold"), message))

    def calm(self, message=None):
        self.set_class(False, '-urgent')
        if message is not None:
            self.update(message)


def hint_bar(**kwargs):
    kwargs.setdefault('id', 'hint')
    return HintBar(**kwargs)


# ============================= 区块标题 =============================

def section_title(title, color="$faint", meta=None):
    """区块标题: ▌标题  附加信息; color 是分类色时标出所属的功能区域"""
    color = color if color.startswith("$") else fill(color)
    return ink(("▌", color), (f" {title}", "bold $heading"), (f"  {meta}", "$muted") if meta else None)


class SectionLine(Static):
    """表单里的分组: 名称后面是一条横线"""

    DEFAULT_CSS = "SectionLine { height: 1; margin-top: 1; padding: 0 1; }"

    def __init__(self, title, **kwargs):
        super().__init__(**kwargs)
        self.title = title

    def on_resize(self):
        line = "─" * max(self.size.width - cell_len(self.title) - 1, 0)
        self.update(ink((self.title, "$faint"), (f" {line}", "$rule")))
