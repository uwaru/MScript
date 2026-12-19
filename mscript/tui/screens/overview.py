"""分流总览: 用树形图和条形图展示流量经过规则后去往哪个出站"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Static, Tree

from ...core import routing
from ..visual import color_for
from ..widgets import header

KIND_LABELS = {'group': tr('代理组'), 'proxy': tr('代理'), 'builtin': tr('内置'), 'sub-rule': tr('子规则'), 'missing': tr('不存在')}
MAX_RULES_SHOWN = 60
BAR_WIDTH = 22


def target_label(summary):
    text = Text()
    color = "#F87171" if summary.kind == 'missing' else color_for(summary.name)
    text.append("● ", style=color)
    text.append(summary.name, style=f"bold {color}")
    text.append(f"  {summary.detail}", style='#94A3B8')
    count = len(summary.rules) - (1 if summary.final else 0)
    if count:
        text.append(tr('  ← {count} 条规则').format(count=count), style='#CBD5E1')
    if summary.final:
        text.append(tr('  ← 其余所有流量'), style='bold #FBBF24')
    return text


def distribution(summaries, final):
    """各出站规则数量的条形图"""
    text = Text()
    counts = [(s.name, len(s.rules) - (1 if s.final else 0)) for s in summaries]
    counts = [(name, count) for name, count in counts if count]
    if not counts:
        text.append(tr('还没有分流规则\n'), style='#94A3B8')
    peak = max((count for _, count in counts), default=1)
    total = sum(count for _, count in counts) or 1
    for name, count in sorted(counts, key=lambda item: -item[1]):
        color = color_for(name)
        width = max(1, round(count / peak * BAR_WIDTH))
        text.append(f"{name[:14]:<14} ", style=f"bold {color}")
        text.append("█" * width, style=color)
        text.append(f" {count} ({count * 100 // total}%)\n", style='#CBD5E1')
    text.append(tr('\n未匹配的流量 → '), style='bold')
    if final:
        text.append(final, style=f"bold {color_for(final)}")
    else:
        text.append(tr('DIRECT (没有 MATCH 规则, 默认直连)'), style='bold #34D399')
    return text


class OverviewScreen(Screen):
    SUB_TITLE = tr('分流总览')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('w', 'wizard', tr('分流向导')),
        Binding('r', 'rules', tr('编辑规则')),
        Binding('e', 'expand_all', tr('全部展开')),
        Binding('c', 'collapse_all', tr('全部收起')),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()

    def compose(self):
        yield header()
        yield Static(id='overview-summary', classes='panel')
        with Horizontal(id='overview-main'):
            yield Tree(tr('入站流量'), id='route-tree')
            with VerticalScroll(id='distribution-box'):
                yield Static(id='distribution')
        yield Static(tr('Enter 展开/收起 · w 分流向导 · r 编辑规则 · e 全部展开 · c 全部收起'), classes='hint')
        yield Footer()

    def on_mount(self):
        self.query_one('#route-tree').border_title = tr('流量去向')
        self.query_one('#distribution-box').border_title = tr('规则分布')
        self.load()
        self.query_one('#route-tree', Tree).focus()

    def on_screen_resume(self):
        self.load()

    def load(self):
        session = self.session
        summaries, final = routing.summarize(session)
        listeners = session.listener_names()
        rules = session.rules()
        summary = Text()
        summary.append(f"{len(listeners)}", style='bold #38BDF8')
        summary.append(tr(' 个入站  →  '))
        summary.append(f"{len(rules)}", style='bold #F472B6')
        summary.append(tr(' 条规则  →  '))
        summary.append(f"{len(summaries)}", style='bold #A78BFA')
        summary.append(tr(' 个出站'))
        missing = [s.name for s in summaries if s.kind == 'missing']
        if missing:
            summary.append(tr('\n⚠ 引用了不存在的出站: {v0}(应用时 mihomo 校验会失败)').format(v0=', '.join(missing)),
                           style='bold #F87171')
        self.query_one('#overview-summary', Static).update(summary)
        self.query_one('#distribution', Static).update(distribution(summaries, final))

        tree = self.query_one('#route-tree', Tree)
        tree.clear()
        tree.root.set_label(Text.assemble((tr('入站流量'), 'bold'), (tr('  {v0} 个节点: ').format(v0=len(listeners)), '#94A3B8'),
                                          (", ".join(listeners) or "—", '#CBD5E1')))
        tree.root.expand()
        for item in summaries:
            node = tree.root.add(target_label(item), expand=len(summaries) <= 4)
            rules_node = node.add(Text(tr('规则 ({v0})').format(v0=len(item.rules)), style='bold'), expand=True)
            for index, line in item.rules[:MAX_RULES_SHOWN]:
                rules_node.add_leaf(Text.assemble((f"#{index + 1:<4}", '#64748B'), line))
            if len(item.rules) > MAX_RULES_SHOWN:
                rules_node.add_leaf(Text(tr('… 共 {v0} 条, 按 r 查看全部').format(v0=len(item.rules)), style='#94A3B8'))
            if item.members:
                members = node.add(Text(tr('成员 ({v0})').format(v0=len(item.members)), style='bold'), expand=True)
                for member in item.members:
                    kind, detail, _ = routing.target_info(session, member)
                    members.add_leaf(Text.assemble(("→ ", '#64748B'), (member, f"bold {color_for(member)}"),
                                                   (f"  {detail}" if kind != 'missing' else '', '#94A3B8')))
        if not summaries:
            tree.root.add_leaf(Text(tr('没有分流规则: 所有流量直连。按 w 用分流向导添加'), style='#94A3B8'))

    def action_wizard(self):
        self.app.open_module('wizard')

    def action_rules(self):
        self.app.open_module('rules')

    def action_expand_all(self):
        self.query_one('#route-tree', Tree).root.expand_all()

    def action_collapse_all(self):
        tree = self.query_one('#route-tree', Tree)
        for node in tree.root.children:
            node.collapse()
