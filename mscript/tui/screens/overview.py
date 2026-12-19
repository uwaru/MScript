"""分流总览: 用树形图和条形图展示流量经过规则后去往哪个出站"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Footer, Static, Tree

from ...core import routing
from ..base import MScreen
from ..charts import hbar, stacked
from ..components import hint_bar
from ..theme import tone
from ..visual import chip_text, code_chip, code_chip_text, color_for, ink, ink_for, lines, pad
from ..widgets import header

KIND_LABELS = {'group': tr('代理组'), 'proxy': tr('代理'), 'builtin': tr('内置'), 'sub-rule': tr('子规则'), 'missing': tr('不存在')}
MAX_RULES_SHOWN = 60
BAR_WIDTH = 18


def target_label(summary):
    """树节点: 代号色块 出站名  说明  ← N 条规则(Rich Text)"""
    missing = summary.kind == 'missing'
    text = chip_text("!!", tone('bad')) if missing else code_chip_text(summary.name)
    text.append(f" {summary.name}", style=f"bold {tone('bad') if missing else tone('heading')}")
    text.append(f"  {summary.detail}", style=tone('muted'))
    count = len(summary.rules) - (1 if summary.final else 0)
    if count:
        text.append(tr('  ← {count} 条规则').format(count=count), style=tone('foreground'))
    if summary.final:
        text.append(" ")
        text.append(tr('  ← 其余所有流量'), style=f"bold {tone('on-signal')} on {tone('signal')}")
    return text


def distribution(summaries, final, width=BAR_WIDTH):
    """各出站规则数量: 一条堆叠占比条 + 每个出站的横向条"""
    counts = [(s.name, len(s.rules) - (1 if s.final else 0)) for s in summaries]
    counts = sorted([(name, count) for name, count in counts if count], key=lambda item: -item[1])
    rows = []
    if not counts:
        rows.append(ink((tr('还没有分流规则'), "$muted")))
    else:
        total = sum(count for _, count in counts)
        rows.append(ink((tr('规则占比'), "bold $heading"), (f"  {total}", "$muted")))
        rows.append(stacked([(count, color_for(name)) for name, count in counts], width + 20))
        rows.append(ink(""))
        peak = counts[0][1]
        for name, count in counts:
            rows.append(ink(code_chip(name), " ", (pad(name[:11], 12), "bold $heading"),
                            hbar(count, peak, width, color_for(name)),
                            (f" {count} ({count * 100 // total}%)", "$muted")))
    rows.append(ink(""))
    rows.append(ink((tr('未匹配的流量 → '), "bold $heading"),
                    (final, f"bold {ink_for(final)}") if final else
                    (tr('DIRECT (没有 MATCH 规则, 默认直连)'), "bold $ok")))
    return lines(*rows)


class OverviewScreen(MScreen):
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
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#route-tree').border_title = tr('流量去向')
        self.query_one('#distribution-box').border_title = tr('规则分布')
        self.query_one('#hint', Static).update(tr('Enter 展开/收起 · w 分流向导 · r 编辑规则 · e 全部展开 · c 全部收起'))
        self.load()
        self.query_one('#route-tree', Tree).focus()

    def on_screen_resume(self):
        self.load()

    def load(self):
        session = self.session
        summaries, final = routing.summarize(session)
        listeners = session.listener_names()
        rules = session.rules()
        summary = ink((f" {len(listeners)} ", "bold $on-signal on $signal"), (tr(' 个入站  →  '), "$heading"),
                      (f" {len(rules)} ", "bold $on-signal on $signal"), (tr(' 条规则  →  '), "$heading"),
                      (f" {len(summaries)} ", "bold $on-signal on $signal"), (tr(' 个出站'), "$heading"))
        missing = [s.name for s in summaries if s.kind == 'missing']
        if missing:
            summary = lines(summary, ink((" ! ", "bold $chip-text on $bad"), (
                tr('\n⚠ 引用了不存在的出站: {v0}(应用时 mihomo 校验会失败)').format(v0=', '.join(missing)).strip(),
                "bold $bad")))
        self.query_one('#overview-summary', Static).update(summary)
        self.query_one('#distribution', Static).update(distribution(summaries, final))

        tree = self.query_one('#route-tree', Tree)
        tree.clear()
        tree.root.set_label(Text.assemble((tr('入站流量'), f"bold {tone('heading')}"),
                                          (tr('  {v0} 个节点: ').format(v0=len(listeners)), tone('muted')),
                                          (", ".join(listeners) or "—", tone('foreground'))))
        tree.root.expand()
        for item in summaries:
            node = tree.root.add(target_label(item), expand=len(summaries) <= 4)
            rules_node = node.add(Text(tr('规则 ({v0})').format(v0=len(item.rules)), style=f"bold {tone('heading')}"),
                                  expand=True)
            for index, line in item.rules[:MAX_RULES_SHOWN]:
                rules_node.add_leaf(Text.assemble((f"#{index + 1:<4}", tone('faint')), (line, tone('foreground'))))
            if len(item.rules) > MAX_RULES_SHOWN:
                rules_node.add_leaf(Text(tr('… 共 {v0} 条, 按 r 查看全部').format(v0=len(item.rules)), style=tone('muted')))
            if item.members:
                members = node.add(Text(tr('成员 ({v0})').format(v0=len(item.members)), style=f"bold {tone('heading')}"),
                                   expand=True)
                for member in item.members:
                    kind, detail, _ = routing.target_info(session, member)
                    label = Text("→ ", style=tone('faint'))
                    label.append_text(code_chip_text(member))
                    label.append(f" {member}", style=f"bold {tone('heading')}")
                    label.append(f"  {detail}" if kind != 'missing' else '', style=tone('muted'))
                    members.add_leaf(label)
        if not summaries:
            tree.root.add_leaf(Text(tr('没有分流规则: 所有流量直连。按 w 用分流向导添加'), style=tone('muted')))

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
