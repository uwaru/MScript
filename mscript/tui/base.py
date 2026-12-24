"""屏幕和对话框的基类: 侧栏、换页幕布、入场动效、运行数据更新、切换主题后重绘"""

from __future__ import annotations

from textual.screen import ModalScreen, Screen
from textual.widgets import Footer

from . import motion
from .cells import CellWidget
from .components import AppHeader, HintBar
from .curtain import CurtainSlice, open_curtain
from .nav import WIDTH, NavRail


class MScreen(Screen):
    """MScript 的页面

    左侧是所有页面共用的侧栏。换页时旧画面从左往右揭开(返回时从右往左), 新页面的内容同时依次滑入。
    切换主题后调用 restyle()(默认调用 load(), 用于重绘 DataTable 等使用 Rich 样式的内容);
    运行数据更新后调用 live_update()。

    SECTION 表示页面是侧栏中某一项的首页, RAIL 表示它是某一项的下级页面; 都没有标明时沿用上一层页面的。
    GUIDE 是按 ? 时标在各个区域上的讲解: (选择器, 标题, 说明)。
    """

    DEFAULT_CSS = "MScreen { layers: default curtain; overflow: hidden hidden; }"
    SECTION = RAIL = None
    CRUMB = None
    GUIDE = ()
    _entered = False
    curtain = ()

    async def mount_composed_widgets(self, widgets):
        self.curtain = self.app.take_curtain()
        await super().mount_composed_widgets([NavRail(), *widgets, *self.curtain])

    def on_resize(self):
        """顶栏和底栏占侧栏右侧的整行"""
        for bar in self.query('AppHeader, Footer'):
            bar.styles.width = max(self.size.width - WIDTH, 1)

    def body_widgets(self):
        """参与入场动效的组件: 侧栏、顶栏、提示条、底栏之外的直接子组件"""
        return [child for child in self.children
                if child.display and not isinstance(child, (NavRail, CurtainSlice, AppHeader, HintBar, Footer))]

    def on_screen_resume(self):
        self.app.enter_scope()
        curtain, self.curtain = self.curtain, ()
        if curtain:
            open_curtain(self, curtain)
        widgets = self.body_widgets()
        if not self._entered:
            self._entered = True
            motion.stagger(widgets, dx=4, dy=0)
        elif not curtain:
            motion.stagger(widgets[:6], step=0.02, dx=-3, dy=0)
        self.live_update()

    def guide_notes(self):
        """正在显示的区域和它们的讲解: [(位置, 标题, 说明)]"""
        notes = []
        for selector, title, text in self.GUIDE:
            for widget in self.query(selector):
                if widget.display and widget.region.width and widget.region.height > 2:
                    notes.append((widget.region, title, text))
        return notes

    def live_update(self):
        """运行数据或草稿变化后更新侧栏和顶栏; 显示运行数据的页面在这里更新自己的内容"""
        for rail in self.query(NavRail):
            rail.repaint()
        for header in self.query(AppHeader):
            header.update_all()

    def restyle(self):
        for widget in self.query(CellWidget):
            widget.restyle()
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
