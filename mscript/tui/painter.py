"""向终端输出画面: 记住终端上每一格的内容, 只发送有变化的格子

换页和移动动效会让 textual 连续重发整个画面, 其中大部分格子没有变化。通过 SSH 使用时,
少发数据动效才能保持流畅。样式也只发送与前一格不同的部分。
"""

from __future__ import annotations

from functools import lru_cache

from rich.cells import get_character_cell_size
from rich.color import ColorSystem
from textual._compositor import ChopsUpdate, CompositorUpdate, LayoutUpdate

# 样式属性 → SGR 参数; 后面几种在空格上也看得见
ATTRIBUTES = (('bold', "1"), ('dim', "2"), ('italic', "3"), ('blink', "5"), ('conceal', "8"),
              ('underline', "4"), ('reverse', "7"), ('strike', "9"), ('underline2', "21"), ('overline', "53"))
VISIBLE = {"4", "7", "9", "21", "53"}
RESET = ("", "", "")
UNKNOWN = (None, None)


@lru_cache(8192)
def _codes(style, system):
    """样式 → (文字用的, 空格用的), 每项为 (属性, 文字颜色, 底色) 的 SGR 参数; 空格的 None 表示不影响显示"""
    if style is None:
        return RESET, (None, None, "")
    attributes = ";".join(code for name, code in ATTRIBUTES if getattr(style, name))
    ink, ground = (";".join(color.downgrade(system).get_ansi_codes(foreground)) if color is not None and not color.is_default else ""
                   for color, foreground in ((style.color, True), (style.bgcolor, False)))
    full = (attributes, ink, ground)
    return full, full if VISIBLE.intersection(attributes.split(";")) else (None, None, ground)


@lru_cache(65536)
def _change(state, wanted):
    """从终端当前的样式 state 换到 wanted 要发送的控制序列, 以及换好之后的样式"""
    attributes, ink, ground = state
    codes = []
    if wanted[0] is None:
        same = not VISIBLE.intersection(attributes.split(";"))
        target = attributes if same else ""
    else:
        target = wanted[0]
        same = target == attributes
    if not same:
        codes += ["0", target] if target else ["0"]
        ink = ground = ""
    if wanted[1] is not None and wanted[1] != ink:
        ink = wanted[1]
        codes.append(ink or "39")
    if wanted[2] != ground:
        ground = wanted[2]
        codes.append(ground or "49")
    return f"\x1b[{';'.join(codes)}m" if codes else "", (target, ink, ground)


def _cells(strip, system):
    """一段画面 → 每一格的 (字符, 样式); 全角字符的第二格为空字符串, 不占宽度的字符跟在前一格后面"""
    cells = []
    for text, style, control in strip:
        if control or not text:
            continue
        full, blank = _codes(style, system)
        if text.isascii():
            cells += [(char, blank if char == " " else full) for char in text]
            continue
        for char in text:
            size = get_character_cell_size(char)
            if size == 0:
                if cells:
                    cells[-1] = (cells[-1][0] + char, cells[-1][1])
                continue
            cells.append((char, blank if char == " " else full))
            if size == 2:
                cells.append(("", full))
    return cells


def _pieces(update):
    """textual 的一次更新 → [(行, 列, 内容)]

    局部更新使用涉及的整块内容, 不按需要更新的列裁剪: 裁剪会切断边缘的全角字符。
    """
    if isinstance(update, LayoutUpdate):
        for y, strips in enumerate(update.strips, update.region.y):
            x = update.region.x
            for strip in strips:
                yield y, x, strip
                x += strip.cell_length
        return
    seen = set()
    for y, start, end in update.spans:
        for stop, (x, strip) in zip(update.chop_ends[y], update.chops[y].items()):
            if strip is not None and x < end and stop > start and (y, x) not in seen:
                seen.add((y, x))
                yield y, x, strip


class Painter:
    """
    rows 是终端上每一格的内容; 终端大小变化、恢复运行或手动重绘后内容未知, 下一次全部发送。
    """

    def __init__(self):
        self.rows = []
        self.size = None

    def reset(self):
        self.size = None

    def wrap(self, update, size):
        """把 textual 的更新换成只发送变化部分的更新; 其它内容原样返回"""
        return Changes(self, update, size) if isinstance(update, (LayoutUpdate, ChopsUpdate)) else update

    def paint(self, update, size, system):
        """需要发送的控制序列和文字, 同时更新记录"""
        if self.size != size:
            self.size = size
            self.rows = [[UNKNOWN] * size[0] for _ in range(size[1])]
        output, state = [], RESET
        for y, x, strip in _pieces(update):
            if not 0 <= y < len(self.rows):
                continue
            row = self.rows[y]
            cells = _cells(strip, system)[:max(len(row) - x, 0)]
            old = row[x:x + len(cells)]
            if old == cells:
                continue
            row[x:x + len(cells)] = cells
            index, end, place = 0, len(cells), None
            while index < end:
                if cells[index] == old[index] or not cells[index][0]:
                    # 全角字符的第二格随第一格一起处理
                    if not (index + 1 < end and not cells[index + 1][0] and cells[index][0] and cells[index + 1] != old[index + 1]):
                        index += 1
                        continue
                char, style = cells[index]
                if place != index:
                    output.append(f"\x1b[{y + 1};{x + index + 1}H" if place is None else f"\x1b[{index - place}C")
                codes, state = _change(state, style)
                output.append(codes + char)
                index += 2 if index + 1 < end and not cells[index + 1][0] else 1
                place = index
        if state != RESET:
            output.append("\x1b[0m")
        return "".join(output)


class Changes(CompositorUpdate):
    """只包含有变化的格子的一次更新; 内容在真正写入终端时才计算"""

    def __init__(self, painter, update, size):
        self.painter, self.update, self.size = painter, update, size

    def __rich_console__(self, console, options):
        yield from self.update.__rich_console__(console, options)

    def render_segments(self, console):
        return self.painter.paint(self.update, self.size, console._color_system or ColorSystem.TRUECOLOR)
