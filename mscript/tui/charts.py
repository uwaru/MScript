"""字符图表: 点阵面积图(上下对称的双向流量图)、迷你趋势图、堆叠占比条、横向条

点阵图用盲文字符, 每个字符 2 列 × 4 行点; 返回 Content, 颜色可以用 $变量。
"""

from __future__ import annotations

from textual.content import Content

from .visual import EIGHTHS, ink, lines

# 盲文点位: (列, 行) → 位
_DOT_BITS = {(0, 0): 0x01, (0, 1): 0x02, (0, 2): 0x04, (0, 3): 0x40,
             (1, 0): 0x08, (1, 1): 0x10, (1, 2): 0x20, (1, 3): 0x80}
SPARK = "▁▂▃▄▅▆▇█"


def _levels(values, count, scale, dots):
    """取最后 count 个值(不足时左侧补 0), 换算成 0..dots 的点数"""
    values = list(values)[-count:]
    values = [0.0] * (count - len(values)) + [max(float(v or 0), 0.0) for v in values]
    if scale <= 0:
        return [0] * count
    return [min(dots, max(1, round(v / scale * dots))) if v > 0 else 0 for v in values]


def braille_rows(values, width, height, scale, upward=True):
    """面积图的字符行(从上到下): upward 时从底部向上填充, 否则从顶部向下填充"""
    dots = height * 4
    levels = _levels(values, width * 2, scale, dots)
    rows = []
    for row in range(height):
        chars = []
        for column in range(width):
            code = 0
            for side in (0, 1):
                level = levels[column * 2 + side]
                if upward:
                    count = max(0, min(4, level - (height - 1 - row) * 4))
                    ys = range(4 - count, 4)
                else:
                    count = max(0, min(4, level - row * 4))
                    ys = range(0, count)
                for y in ys:
                    code |= _DOT_BITS[(side, y)]
            chars.append(chr(0x2800 + code) if code else " ")
        rows.append("".join(chars))
    return rows


def area(values, width, height, color="$info", scale=None):
    """单向面积图(Content, height 行)"""
    scale = scale if scale is not None else max(list(values) or [0])
    return lines(*[ink((row, color)) for row in braille_rows(values, width, height, scale)])


def mirror(top, bottom, width, height_top=3, height_bottom=2, top_color="$info", bottom_color="$warn",
           axis_color="$rule", scale=None):
    """上下对称的面积图: top 向上画, bottom 向下画, 中间一条基线; 两组数据用同一个刻度

    Returns:
        Content: height_top + 1 + height_bottom 行
    """
    peak = scale if scale is not None else max(list(top) + list(bottom) + [0])
    rows = [ink((row, top_color)) for row in braille_rows(top, width, height_top, peak, upward=True)]
    rows.append(ink(("─" * width, axis_color)))
    rows += [ink((row, bottom_color)) for row in braille_rows(bottom, width, height_bottom, peak, upward=False)]
    return lines(*rows)


def sparkline(values, width, color="$info", scale=None):
    """一行的迷你趋势图(▁▂▃▄▅▆▇█)"""
    values = list(values)[-width:]
    values = [0.0] * (width - len(values)) + [max(float(v or 0), 0.0) for v in values]
    peak = scale if scale is not None else max(values + [0])
    if peak <= 0:
        return ink(("▁" * width, "$track"))
    chars = []
    for value in values:
        index = min(len(SPARK) - 1, int(value / peak * (len(SPARK) - 1) + 0.5))
        chars.append(SPARK[index])
    return ink(("".join(chars), color))


def allocate(values, width, minimum=1):
    """按比例把 width 格分给各项(最大余数法); 非零的项至少 minimum 格"""
    total = sum(v for v in values if v > 0)
    if total <= 0 or width <= 0:
        return [0] * len(values)
    exact = [(v / total * width) if v > 0 else 0 for v in values]
    cells = [int(x) for x in exact]
    for index, value in enumerate(values):
        if value > 0 and cells[index] < minimum:
            cells[index] = minimum
    while sum(cells) > width:
        index = max(range(len(cells)), key=lambda i: (cells[i] - exact[i], cells[i]))
        if cells[index] <= (minimum if values[index] > 0 else 0):
            break
        cells[index] -= 1
    remainders = sorted(range(len(values)), key=lambda i: exact[i] - int(exact[i]), reverse=True)
    for index in remainders:
        if sum(cells) >= width:
            break
        if values[index] > 0:
            cells[index] += 1
    return cells


def stacked(parts, width, empty="$track"):
    """堆叠占比条: parts 为 [(数值, 颜色)], 一行 Content"""
    cells = allocate([value for value, _ in parts], width)
    pieces = [("█" * count, color) for (value, color), count in zip(parts, cells) if count]
    used = sum(cells)
    if used < width:
        pieces.append(("█" * (width - used), empty))
    return ink(*pieces)


def hbar(value, peak, width, color="$info", track=True):
    """横向条, 精度 1/8 格"""
    fraction = 0.0 if peak <= 0 else min(max(value / peak, 0.0), 1.0)
    total = round(fraction * width * 8)
    if value > 0 and total == 0:
        total = 1
    full, partial = divmod(total, 8)
    pieces = [("█" * full, color)] if full else []
    rest = width - full
    if partial and rest:
        pieces.append((EIGHTHS[partial], f"{color} on $track" if track else color))
        rest -= 1
    if rest:
        pieces.append((" " * rest, "on $track" if track else ""))
    return ink(*pieces)


def legend(items):
    """图例: [(颜色, 文字)] → ■ 文字  ■ 文字"""
    parts = []
    for index, (color, label) in enumerate(items):
        if index:
            parts.append("  ")
        parts += [("■ ", color), (label, "$muted")]
    return ink(*parts)


def blank(width, height):
    return Content("\n".join(" " * width for _ in range(height)))
