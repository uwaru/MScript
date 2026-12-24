"""动效: 入场、依次入场、强调闪烁、晃动

动效等级保存在界面偏好(motion)中: full 完整 / basic 简化(保留换页和数字过渡, 去掉循环的动画) / none 关闭。
设置了环境变量 TEXTUAL_ANIMATIONS 时以环境变量为准。等级不够时动画直接跳到结束状态。
"""

from __future__ import annotations

import os

from textual.color import Color
from textual.css.scalar import ScalarOffset

LEVELS = ('full', 'basic', 'none')
ENTER = 0.24        # 入场时长(秒)
STAGGER = 0.04      # 依次入场的间隔
FLASH = 0.6
EASE_OUT = "out_cubic"


def env_level():
    """环境变量 TEXTUAL_ANIMATIONS 指定的等级, 没有设置时返回 None"""
    value = os.environ.get("TEXTUAL_ANIMATIONS", "").strip().lower()
    return value if value in LEVELS else None


def allowed(app, level='basic'):
    """当前等级是否播放 level 级别的动效"""
    current = getattr(app, 'animation_level', 'full')
    return not (current == 'none' or (current == 'basic' and level == 'full'))


def enter(widget, delay=0.0, dx=0, dy=1, duration=ENTER, level='basic', rest=(0, 0)):
    """从偏移 (dx, dy) 处移动到原位(子组件跟随移动)

    Args:
        rest: 原位的偏移; 用偏移定位的组件要传入自己的位置
    """
    if not allowed(widget.app, level) or not widget.is_mounted:
        return
    widget.styles.offset = (rest[0] + dx, rest[1] + dy)
    widget.styles.animate('offset', ScalarOffset.from_offset(rest), duration=duration, delay=delay,
                          easing=EASE_OUT, level=level)


def stagger(widgets, start=0.0, step=STAGGER, dx=0, dy=1, level='basic'):
    """依次入场"""
    for index, widget in enumerate(widgets):
        enter(widget, delay=start + index * step, dx=dx, dy=dy, level=level)


def flash(widget, color="$signal", strength=0.35, duration=FLASH, level='basic'):
    """背景短暂着色后恢复: 复制成功、数值变化等反馈"""
    if not allowed(widget.app, level) or not widget.is_mounted:
        return
    value = widget.app.theme_variables.get(color[1:], "#FFDA39") if color.startswith("$") else color
    base = Color.parse(value)
    widget.styles.background_tint = base.with_alpha(strength)
    widget.styles.animate('background_tint', base.with_alpha(0.0), duration=duration, easing="in_out_cubic",
                          level=level)


def shake(widget, level='basic'):
    """左右晃动两次: 表单校验失败等"""
    if not allowed(widget.app, level) or not widget.is_mounted:
        return
    steps = (2, -2, 1, -1, 0)

    def move(index=0):
        if index >= len(steps) or not widget.is_mounted:
            return
        widget.styles.offset = (steps[index], 0)
        widget.set_timer(0.05, lambda: move(index + 1))
    move()
