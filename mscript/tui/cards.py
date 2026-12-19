"""卡片网格、步骤条、步骤清单"""

from __future__ import annotations

from mscript.i18n import tr

from textual.binding import Binding
from textual.containers import Container
from textual.message import Message
from textual.widgets import Static

from .visual import SPINNER, ink, lines


class Card(Static, can_focus=True):
    """可以聚焦和点击的卡片; Enter 或点击时发送 Card.Selected

    Args:
        key: 卡片的值
        search_text: 筛选时匹配的文本
    """

    BINDINGS = [Binding('enter', 'choose', tr('选择'), show=False)]

    class Selected(Message):
        def __init__(self, card):
            super().__init__()
            self.card = card

        @property
        def control(self):
            return self.card

    def __init__(self, key, content, search_text='', **kwargs):
        super().__init__(content, **kwargs)
        self.key = key
        self.search_text = search_text.lower()

    def action_choose(self):
        self.post_message(self.Selected(self))

    def on_click(self):
        self.focus()
        self.post_message(self.Selected(self))


class CardGrid(Container):
    """按宽度自动分列的卡片网格; 方向键在卡片之间移动

    Args:
        card_width: 每张卡片的最小宽度(决定列数)
        card_height: 每张卡片的高度
    """

    DEFAULT_CSS = """
    CardGrid {
        layout: grid;
        grid-gutter: 0 1;
        height: auto;
    }
    """
    BINDINGS = [
        Binding('left', 'move(-1, 0)', show=False),
        Binding('right', 'move(1, 0)', show=False),
        Binding('up', 'move(0, -1)', show=False),
        Binding('down', 'move(0, 1)', show=False),
    ]

    def __init__(self, *cards, card_width=34, card_height=5, **kwargs):
        super().__init__(*cards, **kwargs)
        self.card_width = card_width
        self.card_height = card_height
        self.columns = 1

    def on_mount(self):
        self.styles.grid_rows = str(self.card_height)
        self.update_columns()

    def on_resize(self):
        self.update_columns()

    def update_columns(self):
        width = self.size.width or self.app.size.width
        columns = max(1, (width + 1) // (self.card_width + 1))
        self.columns = columns
        self.styles.grid_size_columns = columns

    def cards(self):
        """当前显示的卡片"""
        return [card for card in self.query(Card) if card.display]

    def focus_first(self):
        cards = self.cards()
        if cards:
            cards[0].focus()
            return True
        return False

    def action_move(self, dx, dy):
        cards = self.cards()
        if not cards:
            return
        focused = self.app.focused
        index = cards.index(focused) if focused in cards else -1
        if index < 0:
            cards[0].focus()
            return
        target = index + dx + dy * self.columns
        if 0 <= target < len(cards):
            cards[target].focus()
            cards[target].scroll_visible()
        elif dy < 0 and target < 0:
            self.screen.focus_previous()
        elif dy > 0 and target >= len(cards):
            self.screen.focus_next()

    def filter_keys(self, keys):
        """只显示 key 在 keys 中的卡片(keys 为 None 时全部显示), 返回显示的数量"""
        count = 0
        for card in self.query(Card):
            card.display = keys is None or card.key in keys
            card.set_class(keys is not None and card.display, '-recommended')
            count += card.display
        return count

    def filter(self, query):
        """只显示 search_text 包含所有关键字的卡片, 返回显示的数量"""
        words = query.lower().split()
        count = 0
        for card in self.query(Card):
            card.display = all(word in card.search_text for word in words)
            count += card.display
        return count


class Stepper(Static):
    """步骤条: ✓ 选择协议 ━━ ● 填写配置 ━━ ○ 确认 ━━ ○ 完成"""

    def __init__(self, steps, current=0, **kwargs):
        super().__init__(**kwargs)
        self.steps = list(steps)
        self.current = current

    def on_mount(self):
        self.update(self.render_steps())

    def set_current(self, index, failed=False):
        self.current = index
        self.update(self.render_steps(failed))

    def render_steps(self, failed=False):
        parts = []
        for index, step in enumerate(self.steps):
            if index:
                parts.append((" ━━━ ", "$ok" if index <= self.current else "$rule"))
            if index < self.current:
                parts += [("✓", "bold $ok"), (f" {step}", "$ok")]
            elif index == self.current:
                if failed:
                    parts += [(" ✗ ", "bold $chip-text on $bad"), (f" {step}", "bold $bad")]
                else:
                    parts += [(f" {index + 1} ", "bold $on-signal on $signal"), (f" {step}", "bold $heading")]
            else:
                parts += [(f"{index + 1}", "$faint"), (f" {step}", "$faint")]
        return ink(*parts)


class StepList(Static):
    """部署过程中的步骤清单: 已完成 ✓, 进行中显示转圈动画, 失败 ✗"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.items = []          # [(说明, 状态)], 状态: 'done' / 'running' / 'failed' / 'warn'
        self.frame = 0

    def on_mount(self):
        self.timer = self.set_interval(0.1, self.tick)
        self.refresh_items()

    def tick(self):
        if not self.items or any(state == 'running' for _, state in self.items):
            self.frame = (self.frame + 1) % len(SPINNER)
            self.refresh_items()

    def start(self, message):
        self.items = [(text, 'done' if state == 'running' else state) for text, state in self.items]
        self.items.append((message, 'running'))
        self.refresh_items()

    def finish(self, ok):
        state = 'done' if ok else 'failed'
        self.items = [(text, state if current == 'running' else current) for text, current in self.items]
        self.refresh_items()

    def refresh_items(self):
        rows = []
        count = len(self.items)
        for index, (message, state) in enumerate(self.items):
            last = index == count - 1
            if state == 'done':
                rows.append(ink((" ✓ ", "bold $ok"), (message, "$foreground")))
            elif state == 'failed':
                rows.append(ink((" ✗ ", "bold $chip-text on $bad"), (f" {message}", "bold $bad")))
            else:
                rows.append(ink((f" {SPINNER[self.frame]} ", "bold $on-signal on $signal"), (f" {message}", "bold $heading")))
            if not last:
                rows.append(ink((" │", "$ok" if state == 'done' else "$rule")))
        if not self.items:
            rows.append(ink((f" {SPINNER[self.frame]} ", "$faint"), (tr('准备中…'), "$faint")))
        self.update(lines(*rows))
