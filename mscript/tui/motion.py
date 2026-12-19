"""动效: 入场、依次入场、强调闪烁、晃动、数字过渡

动效等级保存在界面偏好(motion)中: full 完整 / basic 简化(保留转场和数据过渡, 去掉循环和庆祝) / none 关闭。
设置了环境变量 TEXTUAL_ANIMATIONS 时以环境变量为准。等级不够时动画直接跳到结束状态。
"""

from __future__ import annotations

import os
import time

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


def enter(widget, delay=0.0, dx=0, dy=1, duration=ENTER, level='basic'):
    """从偏移 (dx, dy) 处移动到原位(子组件跟随移动)"""
    if not allowed(widget.app, level) or not widget.is_mounted:
        return
    widget.styles.offset = (dx, dy)
    widget.styles.animate('offset', ScalarOffset.from_offset((0, 0)), duration=duration, delay=delay,
                          easing=EASE_OUT, level=level)


def fade_in(widget, delay=0.0, duration=ENTER, level='basic'):
    """淡入(只作用于组件自身的内容, 不包括子组件)"""
    if not allowed(widget.app, level) or not widget.is_mounted:
        return
    widget.styles.opacity = 0.0
    widget.styles.animate('opacity', 1.0, duration=duration, delay=delay, easing=EASE_OUT, level=level)


def rise(widget, delay=0.0, level='basic'):
    """淡入并从下方一行升到原位"""
    fade_in(widget, delay=delay, level=level)
    enter(widget, delay=delay, dx=0, dy=1, level=level)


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


class Tween:
    """把数值平滑过渡到新值: 每帧调用 on_value(当前值); 动效关闭时直接跳到新值

    Args:
        widget: 负责计时的组件
        on_value: 回调, 参数为当前值
    """

    def __init__(self, widget, on_value, value=0.0, duration=0.45, level='basic'):
        self.widget = widget
        self.on_value = on_value
        self.value = float(value)
        self.target = float(value)
        self.duration = duration
        self.level = level
        self.timer = None
        self.start_value = self.value
        self.started = 0.0

    FRAME = 1 / 30

    def to(self, target):
        target = float(target)
        if target == self.target and self.timer is None:
            self.value = target
            self.on_value(target)
            return
        self.target = target
        if not allowed(self.widget.app, self.level) or not self.widget.is_mounted:
            self.value = target
            self.on_value(target)
            return
        self.start_value = self.value
        self.started = time.monotonic()
        if self.timer is None:
            self.timer = self.widget.set_interval(self.FRAME, self._tick)

    def _tick(self):
        progress = min((time.monotonic() - self.started) / self.duration, 1.0)
        eased = 1 - (1 - progress) ** 3
        self.value = self.start_value + (self.target - self.start_value) * eased
        if progress >= 1.0:
            self.value = self.target
            self.timer.stop()
            self.timer = None
        self.on_value(self.value)
