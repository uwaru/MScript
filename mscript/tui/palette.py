"""颜色计算: 混合、对比度, 以及 256 色终端中感知最接近的颜色

颜色都用 #rrggbb 字符串表示。
"""

from __future__ import annotations

from functools import lru_cache


def rgb(color):
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def to_hex(red, green, blue):
    return "#" + "".join(f"{max(0, min(255, round(value))):02x}" for value in (red, green, blue))


@lru_cache(65536)
def mix(start, end, fraction):
    """start 与 end 之间的颜色; fraction 0 为 start, 1 为 end"""
    if fraction <= 0:
        return start
    if fraction >= 1:
        return end
    return to_hex(*(a + (b - a) * fraction for a, b in zip(rgb(start), rgb(end))))


def _linear(value):
    value /= 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


@lru_cache(4096)
def luminance(color):
    red, green, blue = (_linear(value) for value in rgb(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    """WCAG 对比度(1 到 21)"""
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@lru_cache(16384)
def oklab(color):
    red, green, blue = (_linear(value) for value in rgb(color))
    long = (0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue) ** (1 / 3)
    medium = (0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue) ** (1 / 3)
    short = (0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue) ** (1 / 3)
    return (0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short,
            1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short,
            0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short)


_LEVELS = (0, 95, 135, 175, 215, 255)
# 256 色终端中固定的颜色: 6×6×6 色块和 24 级灰(前 16 个颜色由用户的终端配色决定, 不使用)
XTERM = tuple([to_hex(r, g, b) for r in _LEVELS for g in _LEVELS for b in _LEVELS]
              + [to_hex(8 + 10 * i, 8 + 10 * i, 8 + 10 * i) for i in range(24)])


@lru_cache(65536)
def nearest256(color):
    """256 色中与 color 最接近的颜色; 色相偏差的权重高于明暗偏差, 暗蓝色会变成中性的深灰"""
    lightness, a, b = oklab(color)

    def distance(candidate):
        other, other_a, other_b = oklab(candidate)
        return (other - lightness) ** 2 + 1.6 * ((other_a - a) ** 2 + (other_b - b) ** 2)
    return min(XTERM, key=distance)
