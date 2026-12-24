"""字符画布: 逐格绘制文字、色块、曲线和大号数字, 以及只把有变化的格子发给终端的组件

每一格有一个字符、一种文字颜色和一种底色; 全角字符占两格, 第二格的字符为空字符串。
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache

from rich.cells import cell_len, get_character_cell_size
from rich.segment import Segment
from rich.style import Style
from textual.geometry import Region
from textual.strip import Strip
from textual.widget import Widget

from .motion import allowed
from .palette import mix, nearest256
from .theme import palette

BOLD, ITALIC, UNDERLINE = 1, 2, 4
LOWER = " ▁▂▃▄▅▆▇█"
SPARK = LOWER[1:]
CLOSERS = "，。、；：！？）」』”’%,.;:!?)]}"

# 3×5 点阵数字, 用半高方块绘制(占 3 行)
DIGITS = {
    '0': ("###", "#.#", "#.#", "#.#", "###"), '1': (".#.", "##.", ".#.", ".#.", "###"),
    '2': ("###", "..#", "###", "#..", "###"), '3': ("###", "..#", ".##", "..#", "###"),
    '4': ("#.#", "#.#", "###", "..#", "..#"), '5': ("###", "#..", "###", "..#", "###"),
    '6': ("###", "#..", "###", "#.#", "###"), '7': ("###", "..#", "..#", ".#.", ".#."),
    '8': ("###", "#.#", "###", "#.#", "###"), '9': ("###", "#.#", "###", "..#", "###"),
    '.': (".", ".", ".", ".", "#"), ' ': ("...",) * 5, '-': ("...", "...", "###", "...", "..."),
}


def ease(progress):
    """先快后慢的进度(0 到 1)"""
    progress = max(0.0, min(1.0, progress))
    return 1 - (1 - progress) ** 3


def clip(text, width):
    """按显示宽度截断, 截断时以 … 结尾"""
    if cell_len(text) <= width:
        return text
    result, used = "", 0
    for char in text:
        size = get_character_cell_size(char)
        if used + size > width - 1:
            break
        result, used = result + char, used + size
    return result + "…" if width > 0 else ""


def fit(options, width):
    """从详细到简短的几种写法中选放得下的第一种, 都放不下时为空字符串"""
    return next((text for text in options if cell_len(text) <= width), "")


def wrap(text, width):
    """按显示宽度折行: 全角字符之间可以断开, 英文单词保持完整, 标点不出现在行首"""
    lines = []
    for block in str(text).split("\n"):
        tokens, word = [], ""
        for char in block:
            if get_character_cell_size(char) == 2 or char == " ":
                if word:
                    tokens.append(word)
                    word = ""
                tokens.append(char)
            else:
                word += char
        if word:
            tokens.append(word)
        line = ""
        for token in tokens:
            if cell_len(line) + cell_len(token) > width and not (token in CLOSERS and cell_len(line) <= width):
                if line:
                    lines.append(line.rstrip())
                while cell_len(token) > width:
                    head = max(1, next((size for size in range(len(token), 0, -1) if cell_len(token[:size]) <= width), 1))
                    lines.append(token[:head])
                    token = token[head:]
                line = "" if token == " " else token
            else:
                line += token
        lines.append(line.rstrip())
    return lines


def _average(cells):
    """几个 1/8 行色块的平均颜色"""
    (color, weight), *others = Counter(cells).most_common()
    for other, count in others:
        weight += count
        color = mix(color, other, count / weight)
    return color


def _two_zones(cells):
    """把最薄的色块并入相邻的较厚色块, 直到最多剩两块"""
    zones = []
    for color in cells:
        if zones and zones[-1][0] == color:
            zones[-1][1] += 1
        else:
            zones.append([color, 1])
    while len(zones) > 2:
        index = min(range(len(zones)), key=lambda i: zones[i][1])
        target = max((i for i in (index - 1, index + 1) if 0 <= i < len(zones)), key=lambda i: zones[i][1])
        zones[target][1] += zones[index][1]
        del zones[index]
        merged = []
        for zone in zones:
            if merged and merged[-1][0] == zone[0]:
                merged[-1][1] += zone[1]
            else:
                merged.append(zone)
        zones = merged
    return [color for color, count in zones for _ in range(count)]


class CellCanvas:
    """
    Args:
        ink / ground: 默认的文字颜色和底色(#rrggbb)
        steps: 256 色终端: 不现场混合颜色
    """

    def __init__(self, width, height, ink, ground, steps=False):
        self.width, self.height, self.steps = width, height, steps
        self.chars = [[" "] * width for _ in range(height)]
        self.inks = [[ink] * width for _ in range(height)]
        self.grounds = [[ground] * width for _ in range(height)]
        self.flags = [[0] * width for _ in range(height)]

    # ============================= 文字 =============================

    def put(self, x, y, char, ink, ground=None, flags=0):
        if 0 <= x < self.width and 0 <= y < self.height:
            self.chars[y][x], self.inks[y][x], self.flags[y][x] = char, ink, flags
            if ground is not None:
                self.grounds[y][x] = ground

    def fill(self, x, y, width, height, ground):
        for row in range(max(0, y), min(self.height, y + height)):
            for column in range(max(0, x), min(self.width, x + width)):
                self.chars[row][column], self.grounds[row][column], self.flags[row][column] = " ", ground, 0

    def text(self, x, y, text, ink, ground=None, flags=0, width=None):
        """写一段文字, 返回结束位置的列号; width 限制显示宽度"""
        if width is not None:
            text = clip(text, width)
        for char in text:
            size = get_character_cell_size(char)
            if size == 0:
                # 不占宽度的字符(如波斯文的零宽连接符)跟在前一格后面
                if 0 < x <= self.width and 0 <= y < self.height and self.chars[y][x - 1]:
                    self.chars[y][x - 1] += char
                continue
            if x + size > self.width:
                break
            self.put(x, y, char, ink, ground, flags)
            if size == 2:
                self.put(x + 1, y, "", ink, ground, flags)
            x += size
        return x

    def right(self, x, y, text, ink, ground=None, flags=0, width=None):
        """写一段右对齐到第 x 列(不含)的文字, 返回起始列号"""
        if width is not None:
            text = clip(text, width)
        start = x - cell_len(text)
        self.text(start, y, text, ink, ground, flags)
        return start

    def chip(self, x, y, label, ground, ink="#ffffff"):
        """标签: 有底色的文字, 两侧各空一格; 返回结束位置的列号"""
        return self.text(x, y, f" {label} ", ink, ground, BOLD)

    def arrows(self, y, down, up):
        """把一行里速率和用量前面的 ↓ ↑ 换成下载和上传的颜色"""
        row = self.chars[y] if 0 <= y < self.height else ()
        for x in range(len(row) - 2):
            if row[x] in ("↓", "↑") and row[x + 1] == " " and row[x + 2].isdigit():
                self.inks[y][x], self.flags[y][x] = down if row[x] == "↓" else up, BOLD

    def paragraph(self, x, y, width, text, ink, ground=None, limit=None):
        """折行显示一段文字, 返回下一行的行号; limit 限制行数"""
        lines = wrap(text, width)
        if limit is not None and len(lines) > limit:
            lines = lines[:limit]
            if lines:
                lines[-1] = clip(lines[-1] + "…", width)
        for line in lines:
            self.text(x, y, line, ink, ground)
            y += 1
        return y

    # ============================= 图形 =============================

    def spans(self, x, top, rows, spans, ground, crisp=False):
        """一列上的多个色块, 精度为 1/8 行

        Args:
            spans: [(起始行, 结束行, 颜色)], 行号相对 top, 可以是小数; 后面的覆盖前面的; 颜色可以是 行号 → 颜色 的函数
            crisp: 一格中超过两种颜色时去掉最薄的一块(否则按上下半格取平均色)
        """
        for row in range(rows):
            base = ground(row) if callable(ground) else ground
            cells, hit = [base] * 8, False
            for start, end, color in spans:
                first, last = round((start - row) * 8), round((end - row) * 8)
                if last <= 0 or first >= 8:
                    continue
                hit = True
                shade = color(row) if callable(color) else color
                for index in range(max(first, 0), min(last, 8)):
                    cells[index] = shade
            if not hit:
                continue
            if crisp:
                cells = _two_zones(cells)
            changes = [index for index in range(1, 8) if cells[index] != cells[index - 1]]
            if not changes:
                self.put(x, top + row, " ", cells[0], cells[0])
            elif len(changes) == 1:
                self.put(x, top + row, LOWER[8 - changes[0]], cells[7], cells[0])
            else:
                if self.steps:
                    upper, lower = (max(set(half), key=half.count) for half in (cells[:4], cells[4:]))
                else:
                    upper, lower = _average(cells[:4]), _average(cells[4:])
                self.put(x, top + row, "▀" if upper != lower else " ", upper, lower)

    def bar(self, x, y, width, fraction, color, track, ground=None):
        """半行高的横条, 精度为半格"""
        halves = round(max(0.0, min(1.0, fraction)) * width * 2)
        if fraction > 0 and halves == 0:
            halves = 1
        half = color if self.steps else mix(track, color, .55)
        for index in range(width):
            level = max(0, min(2, halves - index * 2))
            self.put(x + index, y, "▄", (track, half, color)[level], ground)

    def spark(self, x, y, width, values, color, ground=None, peak=None):
        """一行高的趋势图, 右端是最新的值; 数据不足时左侧留空"""
        values = [max(float(value or 0), 0.0) for value in values][-width:]
        peak = peak if peak is not None else max(values, default=0)
        start = x + width - len(values)
        for index, value in enumerate(values):
            level = 0 if peak <= 0 else max(0, min(7, round(value / peak * 7)))
            self.put(start + index, y, SPARK[level], color, ground)

    def number(self, x, y, text, color, old=None, progress=1.0):
        """3 行高的数字, 返回结束位置的列号; progress 小于 1 时变化的数位从 old 向上滚动到 text"""
        old = (text if old is None else old).rjust(len(text))
        text = text.rjust(len(old))
        step = round(ease(progress) * 7)
        for before, after in zip(old, text):
            first, last = DIGITS.get(before, DIGITS[' ']), DIGITS.get(after, DIGITS[' '])
            width = max(len(first[0]), len(last[0]))
            blank = "." * width
            first, last = ([row.ljust(width, ".") for row in glyph] for glyph in (first, last))
            rows = last + [blank]
            if before != after and progress < 1:
                rows = (first + [blank, blank] + last + [blank])[step:step + 6]
            for index in range(0, 6, 2):
                for column in range(width):
                    top, bottom = rows[index][column] == "#", rows[index + 1][column] == "#"
                    if top or bottom:
                        self.put(x + column, y + index // 2, "█" if top and bottom else "▀" if top else "▄", color)
            x += width + 1
        return x

    # ============================= 输出 =============================

    def fix_wide(self):
        """缺了另一半的全角字符换成空格"""
        for row in self.chars:
            for x, char in enumerate(row):
                if char == "":
                    if x == 0 or not row[x - 1] or cell_len(row[x - 1]) != 2:
                        row[x] = " "
                elif not char.isascii() and cell_len(char) == 2 and (x + 1 >= self.width or row[x + 1] != ""):
                    row[x] = " "

    def runs(self, y):
        """第 y 行中样式相同的连续文字: [[文字, 文字颜色, 底色, 标记], ...]"""
        result = []
        for char, ink, ground, flags in zip(self.chars[y], self.inks[y], self.grounds[y], self.flags[y]):
            if char == "":
                continue
            if char == " " and not flags & UNDERLINE:
                if result and result[-1][2] == ground and not result[-1][3] & UNDERLINE:
                    result[-1][0] += char
                    continue
                flags = 0
            if result and result[-1][1:] == [ink, ground, flags]:
                result[-1][0] += char
            else:
                result.append([char, ink, ground, flags])
        return result

    def changed(self, other, gap=6):
        """与同样大小的画布 other 不同的区域: [(x, y, 宽度)]; 间隔不超过 gap 格的变化合并成一段"""
        result = []
        for y in range(self.height):
            if (self.chars[y] == other.chars[y] and self.inks[y] == other.inks[y]
                    and self.grounds[y] == other.grounds[y] and self.flags[y] == other.flags[y]):
                continue
            columns = [x for x in range(self.width)
                       if self.chars[y][x] != other.chars[y][x] or self.grounds[y][x] != other.grounds[y][x]
                       or (self.chars[y][x] != " " and (self.inks[y][x] != other.inks[y][x]
                                                        or self.flags[y][x] != other.flags[y][x]))]
            if not columns:
                continue
            start = last = columns[0]
            for x in columns[1:]:
                if x - last > gap:
                    result.append((start, y, last - start + 1))
                    start = x
                last = x
            result.append((start, y, last - start + 1))
        return result


@lru_cache(8192)
def _style(ink, ground, flags, steps):
    if steps:
        ink, ground = nearest256(ink), nearest256(ground)
    return Style(color=ink, bgcolor=ground, bold=bool(flags & BOLD) or None, italic=bool(flags & ITALIC) or None,
                 underline=bool(flags & UNDERLINE) or None)


class CellWidget(Widget):
    """在字符画布上绘图的组件

    子类实现 draw(canvas, colors); 内容变化后调用 repaint(), 只重发有变化的格子。
    GROUND 是底色在 Palette 中的名称。
    """

    GROUND = 'card'
    ALLOW_SELECT = False
    DEFAULT_CSS = "CellWidget { width: 1fr; height: 1fr; }"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.canvas = None
        self._lines = {}

    @property
    def tones(self):
        """当前主题的 Palette"""
        return palette(self.app)

    def draw(self, canvas, colors):
        raise NotImplementedError

    def blank(self):
        colors = self.tones
        return CellCanvas(self.size.width, self.size.height, colors.text, getattr(colors, self.GROUND), colors.steps)

    def repaint(self, force=False):
        """重新绘制; force 时整块重发(大小或主题变化后)"""
        if not self.size.width or not self.size.height or not self.is_attached:
            return
        canvas = self.blank()
        self.draw(canvas, self.tones)
        self.present(canvas, force)

    def present(self, canvas, force=False):
        canvas.fix_wide()
        old, self.canvas = self.canvas, canvas
        if force or old is None or (old.width, old.height) != (canvas.width, canvas.height):
            self._lines.clear()
            self.refresh()
            return
        regions = [Region(x, y, width, 1) for x, y, width in canvas.changed(old)]
        for region in regions:
            self._lines.pop(region.y, None)
        if regions:
            self.refresh(*regions)

    def on_resize(self):
        self.repaint(force=True)

    def restyle(self):
        self.repaint(force=True)

    def render_line(self, y):
        canvas = self.canvas
        if canvas is None or y >= canvas.height:
            return Strip.blank(self.size.width, self.rich_style)
        strip = self._lines.get(y)
        if strip is None:
            strip = Strip([Segment(text, _style(ink, ground, flags, canvas.steps))
                           for text, ink, ground, flags in canvas.runs(y)], canvas.width)
            self._lines[y] = strip
        return strip

    def moving(self, level='basic'):
        """当前是否播放动效: 等级允许、所在页面在最上层、终端窗口有焦点"""
        return (allowed(self.app, level) and self.is_attached and self.app.screen is self.screen
                and self.app.app_focus)
