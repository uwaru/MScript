"""讲解: 把当前页面压暗, 在每个区域上直接写明它是什么、怎么用, 并列出常用按键"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len
from textual.binding import Binding
from textual.geometry import Region
from textual.screen import ModalScreen
from textual.widgets import Static

from . import motion
from .cells import wrap
from .nav import GLOBAL_KEYS
from .visual import ink, lines, pad


def free_place(screen, width, height, taken):
    """在屏幕上找一个放得下的位置: 挡住 taken 中各个区域的部分最少(四周留一行空白), 同样时离中心最近"""
    areas = [area.grow((1, 2, 1, 2)) for area in taken]

    def cost(place):
        x, y = place
        hidden = sum(max(min(x + width, area.right) - max(x, area.x), 0) * max(min(y + height, area.bottom) - max(y, area.y), 0)
                     for area in areas)
        # 一行大约是两列的高度
        return hidden, abs(x * 2 + width - screen.width) + 2 * abs(y * 2 + height - screen.height)
    places = [(x, y) for y in range(1, screen.height - height) for x in range(2, screen.width - width - 1)]
    return min(places, key=cost, default=(0, 0))


class GuideScreen(ModalScreen):
    """
    Args:
        notes: [(区域在屏幕上的位置 Region, 标题, 说明)]
        keys: 当前页面的按键 [(按键, 说明)]
    """

    DEFAULT_CSS = """
    GuideScreen { background: $background 72%; }
    GuideScreen > .note {
        position: absolute;
        width: auto;
        height: auto;
        background: $panel;
        border-left: outer $signal;
        padding: 0 1;
    }
    GuideScreen > #guide-keys {
        position: absolute;
        width: auto;
        height: auto;
        background: $panel;
        padding: 1;
    }
    """
    BINDINGS = [
        Binding('escape', 'close', show=False),
        Binding('question_mark', 'close', show=False),
        Binding('enter', 'close', show=False),
        Binding('space', 'close', show=False),
    ]

    def __init__(self, notes, keys=()):
        super().__init__()
        self.notes, self.keys = list(notes), list(keys)
        self.places = []        # 每条讲解在屏幕上的位置

    def compose(self):
        taken = []
        for index, (region, title, text) in enumerate(self.notes, start=1):
            rows = wrap(text, max(min(region.width - 5, 60), 16))
            title = f"{index}  {title}"
            note = Static(lines(ink((title, "bold $heading")), *[ink((row, "$foreground")) for row in rows]), classes='note')
            taken.append(Region(region.x + 1, region.y + min(1, max(region.height - 4, 0)),
                                max(map(cell_len, [title, *rows])) + 3, len(rows) + 1))
            self.places.append(tuple(taken[-1].offset))
            note.styles.offset = self.places[-1]
            yield note
        table = self.key_table()
        rows = table.plain.split("\n")
        box = Static(table, id='guide-keys')
        box.styles.offset = free_place(self.app.size, max(map(cell_len, rows)) + 2, len(rows) + 2, taken)
        yield box

    def key_table(self):
        """两列: 这个页面的按键、任何页面都可以用的按键"""
        columns = ((tr('这个页面'), self.keys), (tr('任何页面'), GLOBAL_KEYS))
        closing = tr('按任意键关闭')
        blocks = []
        for title, keys in columns:
            size = max([cell_len(key) for key, _ in keys] + [4]) + 2
            width = max([cell_len(text) for _, text in keys] + [cell_len(title), cell_len(closing) - size])
            rows = [ink((pad(title, size + width), "bold $heading"))]
            rows += [ink((pad(key, size), "bold $focus"), (pad(text, width), "$foreground")) for key, text in keys]
            blocks.append((rows, size + width))
        (left, first), (right, second) = blocks
        height = max(len(left), len(right) + 2)
        left += [ink((" " * first, ""))] * (height - len(left))
        right += [ink("")] * (height - 1 - len(right)) + [ink((closing, "$muted"))]
        return lines(*[ink(*cells) for cells in zip(left, [ink("  ")] * height, right)])

    def on_mount(self):
        for index, (note, place) in enumerate(zip(self.query('.note'), self.places)):
            motion.enter(note, delay=index * 0.05, dx=2, dy=0, rest=place)

    def on_key(self, event):
        event.stop()
        self.dismiss(None)

    def on_click(self):
        self.dismiss(None)

    def action_close(self):
        self.dismiss(None)

    def restyle(self):
        pass
