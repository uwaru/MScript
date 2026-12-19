"""屏幕和对话框的基类: 入场动效、切换主题后重绘"""

from __future__ import annotations

from textual.screen import ModalScreen, Screen
from textual.widgets import Footer

from . import motion
from .components import AppHeader, HintBar


class MScreen(Screen):
    """MScript 的页面

    第一次显示时内容区从右侧滑入并依次出现; 从下一层返回时从左侧滑入。
    切换主题后调用 restyle()(默认调用 load(), 用于重绘 DataTable 等使用 Rich 样式的内容)。
    """

    CRUMB = None
    _entered = False

    def body_widgets(self):
        """参与入场动效的组件: 顶栏、提示条、底栏之外的直接子组件"""
        return [child for child in self.children
                if child.display and not isinstance(child, (AppHeader, HintBar, Footer))]

    def on_screen_resume(self):
        widgets = self.body_widgets()
        if not self._entered:
            self._entered = True
            motion.stagger(widgets, dx=4, dy=0)
        else:
            motion.stagger(widgets[:6], step=0.02, dx=-3, dy=0)
        for header in self.query(AppHeader):
            header.update_all()

    def restyle(self):
        load = getattr(self, 'load', None)
        if callable(load):
            try:
                load()
            except TypeError:
                pass


class MDialog(ModalScreen):
    """MScript 的对话框: 打开时对话框从上方一行落下"""

    def on_mount(self):
        for box in self.query('.dialog').results():
            motion.enter(box, dx=0, dy=-1, duration=0.18)
            break

    def restyle(self):
        pass
