"""界面组件: 顶栏(位置、服务状态、草稿提醒、时钟)、底部提示条、区块标题、加载占位、指标块"""

from __future__ import annotations

from mscript.i18n import tr

from datetime import datetime

from rich.cells import cell_len
from textual import events
from textual.containers import Horizontal
from textual.message import Message
from textual.widgets import Static

from .motion import Tween, allowed
from .visual import ink

# ============================= 顶栏 =============================


class AppHeader(Horizontal):
    """顶栏: ◆ MScript › 当前位置 | mihomo 状态 · 草稿 · 时钟

    服务状态取 app.service_state(首页定时刷新); 草稿取 app.ctx 中的编辑草稿。点击草稿提示打开「应用修改」。
    """

    DEFAULT_CSS = """
    AppHeader {
        dock: top;
        height: 1;
        background: $surface;
    }
    AppHeader > #brand { width: auto; padding: 0 1; background: $signal; color: $on-signal; text-style: bold; }
    AppHeader > #crumbs { width: 1fr; padding: 0 1; }
    AppHeader > #draft-pill { width: auto; padding: 0 1; }
    AppHeader > #service-pill { width: auto; padding: 0 1; }
    AppHeader > #clock { width: auto; padding: 0 1; color: $muted; }
    """

    def compose(self):
        yield Static("◆ MScript", id='brand')
        yield Static(id='crumbs')
        yield Static(id='draft-pill')
        yield Static(id='service-pill')
        yield Static(id='clock')

    def on_mount(self):
        self.update_all()
        self.set_interval(1.0, self.tick)

    def tick(self):
        self.query_one('#clock', Static).update(datetime.now().strftime("%H:%M:%S"))
        self._ticks = getattr(self, '_ticks', 0) + 1
        if self._ticks % 3 == 0:
            self.update_status()

    def update_all(self):
        self.update_crumbs()
        self.update_status()
        self.query_one('#clock', Static).update(datetime.now().strftime("%H:%M:%S"))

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

    def update_status(self):
        state = getattr(self.app, 'service_state', None)
        pill = self.query_one('#service-pill', Static)
        if state is None:
            pill.update(ink(("○ ", "$faint"), ("mihomo", "$muted")))
        elif state == 'off':
            pill.update(ink(("○ ", "$faint"), (tr('未部署'), "$muted")))
        elif state == 'running':
            pill.update(ink(("● ", "bold $ok"), (tr('运行中'), "$ok")))
        else:
            pill.update(ink(("● ", "bold $bad"), (tr('未运行'), "bold $bad")))
        draft = self.query_one('#draft-pill', Static)
        count = draft_count(self.app)
        draft.display = bool(count)
        if count:
            added, removed = count
            draft.update(ink((" ✎ ", "bold $on-signal on $signal"),
                             (tr(' 草稿 +{added} -{removed} 未应用 ').format(added=added, removed=removed),
                              "bold $on-signal on $signal")))

    def on_click(self, event: events.Click):
        if event.widget is not None and event.widget.id == 'draft-pill':
            self.app.open_screen('apply')


def crumb_titles(app, screen):
    """从首页到当前屏幕的标题(不含对话框)"""
    from textual.screen import ModalScreen
    titles = []
    for item in app.screen_stack:
        if isinstance(item, ModalScreen):
            continue
        title = getattr(item, 'CRUMB', None) or item.sub_title or getattr(item, 'SUB_TITLE', '') or ''
        if title and (not titles or titles[-1] != title):
            titles.append(title)
        if item is screen:
            break
    return titles or [tr('首页')]


def draft_count(app):
    """草稿中未应用修改的 (新增行数, 删除行数); 没有未应用的修改时返回 None"""
    ctx = getattr(app, 'ctx', None)
    session = getattr(ctx, '_session', None) if ctx else None
    if session is None or not session.dirty:
        return None
    try:
        diff = session.diff()
    except Exception:
        return (0, 0)
    added = sum(1 for line in diff.splitlines() if line.startswith('+') and not line.startswith('+++'))
    removed = sum(1 for line in diff.splitlines() if line.startswith('-') and not line.startswith('---'))
    return added, removed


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
        padding: 0 1;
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
    kwargs.setdefault('classes', 'hint')
    return HintBar(**kwargs)


# ============================= 区块标题 =============================

def section_title(title, color="$signal", meta=None):
    """区块标题: ▌标题  附加信息"""
    return ink(("▌", color), (f" {title}", "bold $heading"), (f"  {meta}", "$muted") if meta else None)


# ============================= 加载占位 =============================


class Skeleton(Static):
    """加载占位: 几行灰色条, 一道亮光从左向右扫过"""

    DEFAULT_CSS = "Skeleton { height: auto; }"

    def __init__(self, rows=3, width=28, **kwargs):
        super().__init__(**kwargs)
        self.rows = rows
        self.bar_width = width
        self.position = 0

    def on_mount(self):
        self.draw()
        if allowed(self.app, 'full'):
            self.set_interval(0.08, self.step)

    def step(self):
        self.position = (self.position + 1) % (self.bar_width + 12)
        self.draw()

    def draw(self):
        rows = []
        for row in range(self.rows):
            width = max(6, self.bar_width - (row * 7) % 13)
            parts = []
            for column in range(width):
                distance = abs(column - (self.position - row * 2))
                style = "$rule" if distance > 2 else "$faint"
                parts.append(("▆", style))
            rows.append(ink(*parts))
        from .visual import lines
        self.update(lines(*rows))


# ============================= 指标块 =============================


class Metric(Static):
    """大号数值, 变化时平滑滚动到新值

    Args:
        fmt: 数值 → 显示文字
    """

    class Changed(Message):
        pass

    def __init__(self, value=0, fmt=lambda value: f"{value:.0f}", style="bold $heading", **kwargs):
        super().__init__(**kwargs)
        self.fmt = fmt
        self.text_style = style
        self.tween = None
        self.initial = value

    def on_mount(self):
        self.tween = Tween(self, self._show, value=self.initial)
        self._show(self.initial)

    def _show(self, value):
        self.update(ink((self.fmt(value), self.text_style)))

    def set_value(self, value):
        if self.tween is None:
            self.initial = value
            return
        self.tween.to(value)


# ============================= 庆祝 =============================


class Celebration(Static):
    """成功时在一块区域内撒落彩色碎屑, 约 1.4 秒后自动移除(只在完整动效下显示)"""

    DEFAULT_CSS = "Celebration { height: 3; }"
    COLORS = ("$signal", "$ok", "$info", "$warn", "#CF302B", "#7B3FB5")
    GLYPHS = "✦·˚*•+"
    FRAMES = 18

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        import random
        self.rng = random.Random(7)
        self.frame = 0
        self.particles = []

    def on_mount(self):
        if not allowed(self.app, 'full'):
            self.remove()
            return
        width = max(self.size.width or self.app.size.width, 20)
        self.particles = [(self.rng.randrange(width), -self.rng.randrange(4), self.rng.choice(self.GLYPHS),
                           self.rng.choice(self.COLORS)) for _ in range(width // 3)]
        self.set_interval(0.07, self.step)

    def step(self):
        self.frame += 1
        if self.frame > self.FRAMES:
            self.remove()
            return
        width = max(self.size.width, 20)
        height = 3
        grid = [[(" ", "")] * width for _ in range(height)]
        for x, y0, glyph, color in self.particles:
            y = y0 + self.frame // 2
            drift = (self.frame // 3) % 2
            if 0 <= y < height and 0 <= x + drift < width:
                grid[y][x + drift] = (glyph, f"bold {color}")
        from .visual import lines
        self.update(lines(*[ink(*row) for row in grid]))
