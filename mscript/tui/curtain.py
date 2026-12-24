"""换页动效: 旧页面的画面切成几条盖在新页面上, 依次揭开; 进入下一层从左往右, 返回从右往左"""

from __future__ import annotations

from rich.cells import get_character_cell_size
from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip
from textual.widget import Widget

from .cells import ease
from .palette import nearest256
from .theme import palette

SLICES = 7
DURATION = 0.26         # 全部揭开的时长(秒)


class CurtainSlice(Widget):
    """旧画面的一条

    Args:
        strips: 整个旧画面
        start / end: 这一条的起止列
        forward: 揭开的方向, 决定亮边在左侧还是右侧
    """

    DEFAULT_CSS = "CurtainSlice { layer: curtain; position: absolute; height: 100%; }"

    def __init__(self, strips, start, end, forward):
        super().__init__()
        self.strips, self.start, self.end, self.forward = strips, start, end, forward
        self.edge = False
        self.styles.offset = (start, 0)
        self.styles.width = end - start

    def show_edge(self):
        """下一条就轮到自己揭开: 画出亮边"""
        self.edge = True
        self.refresh()

    def render_line(self, y):
        if y >= len(self.strips):
            return Strip.blank(self.size.width)
        strip = self.strips[y].crop(self.start, self.end)
        if not self.edge:
            return strip
        colors = palette(self.app)
        color = nearest256(colors.signal) if colors.steps else colors.signal
        width = self.end - self.start
        ground = next((segment.style.bgcolor for segment in strip if segment.style and segment.style.bgcolor), None)
        line = Strip([Segment("▏" if self.forward else "▕", Style(color=color, bgcolor=ground))])
        return Strip.join([line, strip.crop(1, width)] if self.forward else [strip.crop(0, width - 1), line])


def _seams(strips, width):
    """每一列左边缘切断的全角字符数量"""
    seams = [0] * (width + 1)
    for strip in strips:
        x = 0
        for segment in strip:
            for char in segment.text:
                size = get_character_cell_size(char)
                if size == 2 and x + 1 < width:
                    seams[x + 1] += 1
                x += size
    return seams


def slices(strips, left, width, forward=True):
    """把 left 列右侧的画面切成几条, 按揭开的顺序返回; 先揭开的更宽, 切口选在切断全角字符最少的位置"""
    seams = _seams(strips, width)
    fronts = [left, width]
    for index in range(1, SLICES):
        ideal = round((width - left) * ease(index / SLICES))
        column = left + ideal if forward else width - ideal
        near = range(max(left + 1, column - 4), min(width, column + 5))
        if near:
            fronts.append(min(near, key=lambda x: (seams[x], abs(x - column))))
    fronts = sorted(set(fronts))
    result = [CurtainSlice(strips, start, end, forward) for start, end in zip(fronts, fronts[1:])]
    return result if forward else result[::-1]


def open_curtain(screen, curtain):
    """依次移除 curtain 中的各条"""
    step = DURATION / max(len(curtain), 1)

    def reveal(index):
        if index < len(curtain):
            if curtain[index].is_attached:
                curtain[index].remove()
            if index + 1 < len(curtain):
                curtain[index + 1].show_edge()
                screen.set_timer(step, lambda: reveal(index + 1))
    if curtain:
        curtain[0].show_edge()
        screen.set_timer(step, lambda: reveal(0))
