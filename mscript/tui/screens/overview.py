"""分流: 节点 → 规则 → 去向的图, 选中一条规则时用一句话说明; 可以直接编辑和调整顺序"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import replace

from textual import on
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import Footer

from ...core import routing, rules
from ..base import MScreen
from ..routemap import RouteMap, RulePanel, RuleView
from ..ruletext import describe, live_key, rule_key
from ..widgets import header
from .dashboard import out_views
from .rules import RulesScreen


class OverviewScreen(RulesScreen):
    """编辑规则的操作与规则列表页面相同, 修改保存在草稿中"""

    SECTION, RAIL = 'overview', None
    SUB_TITLE = tr('分流')
    AUTO_FOCUS = '#route'
    BINDINGS = [
        Binding('w', 'wizard', tr('分流向导')),
        Binding('z', 'undo', tr('撤销')),
        Binding('s', 'apply', tr('应用修改')),
        Binding('g', 'groups', tr('代理组')),
        Binding('p', 'proxies', tr('线路')),
        Binding('r', 'list', tr('列表'), show=False),
    ]
    GUIDE = (
        ('#route', tr('流量怎么走'), tr('一个连接进来后, 从上往下比对规则, 第一条符合的决定它去哪。按 ↑↓ 选规则, 它的线会亮起来。')),
        ('#rule', tr('选中的规则'), tr('用一句话说明它管什么、去哪、现在谁在用。改动先存在草稿里, 按 s 才会生效。')),
    )

    def __init__(self, ctx):
        super().__init__(ctx)
        self.history = []           # 撤销用: 每次修改前的规则
        self.chosen = False         # 已经选中过规则

    def compose(self):
        yield header()
        with Vertical(id='route-main'):
            yield RouteMap(id='route', classes='box')
            yield RulePanel(id='rule', classes='box')
        yield Footer()

    def prepare(self):
        """内容都在图中, 没有表格需要准备"""

    def live_update(self):
        MScreen.live_update(self)
        if self.is_mounted:
            self.load()

    # ============================= 内容 =============================

    @property
    def hub(self):
        """运行数据"""
        return self.app.hub

    def draw_map(self, views, summaries, final, select):
        """把规则和去向画到图中"""
        usage = self.hub.snapshot.by_inbound() if self.hub.snapshot else {}
        nodes = [(item.name, item.label, sum(usage.get(item.name, (0, 0.0, 0.0))[1:])) for item in self.app.setup.nodes]
        outs = out_views(replace(self.app.setup, targets=summaries, final=final), self.hub)
        self.query_one('#route', RouteMap).show(nodes, views, outs, self.hub.state == 'ok', select)

    def load(self, select=None):
        session, snapshot = self.session, self.hub.snapshot
        summaries, final = routing.summarize(session)
        problems = {}
        for index, message in rules.lint(self.lines, session.rule_context()):
            problems.setdefault(index, message)
        views, found = [], {}
        for index, line in enumerate(self.lines):
            try:
                rule = rules.parse(line)
            except ValueError as error:
                views.append(RuleView(index, line, line, '', problem=str(error)))
                continue
            views.append(RuleView(index, describe(rule), line, rule.target, problem=problems.get(index, '')))
            found.setdefault(rule_key(rule), views[-1])
        for conn in snapshot.connections if snapshot else ():
            view = found.get(live_key(conn.rule))
            if view is None:
                continue
            view.count += 1
            view.rates[conn.inbound] = view.rates.get(conn.inbound, 0.0) + conn.down_rate + conn.up_rate
            if conn.site not in view.sites:
                view.sites.append(conn.site)
        if select is None and not self.chosen and any(view.rates for view in views):
            # 第一次有数据时选中最忙的规则
            select = max(views, key=lambda view: sum(view.rates.values())).index
        self.chosen = self.chosen or select is not None
        self.draw_map(views, summaries, final, select)
        self.show_rule()

    @on(RouteMap.Picked)
    def _picked(self):
        self.chosen = True
        self.show_rule()

    def show_rule(self):
        route = self.query_one('#route', RouteMap)
        out = next((out for out in route.outs if route.rule and out.name == route.rule.out and out.via != tr('不存在')), None)
        self.query_one('#rule', RulePanel).show(route.rule, out, route.live)

    def selected_index(self):
        rule = self.query_one('#route', RouteMap).rule
        return rule.index if rule else None

    def save_lines(self, lines, select=None):
        self.history.append((self.lines, self.selected_index()))
        super().save_lines(lines, select)
        self.app.update_checks()

    # ============================= 操作 =============================

    @on(RouteMap.Opened)
    def _opened(self):
        self.action_edit()

    def action_undo(self):
        if not self.history:
            self.notify(tr('没有可以撤销的修改'))
            return
        lines, index = self.history.pop()
        self.session.set_rules(lines, self.sub)
        self.load(select=index)
        self.app.update_checks()

    def action_apply(self):
        self.app.open_screen('apply')

    def action_groups(self):
        self.app.open_module('proxy-groups')

    def action_proxies(self):
        self.app.open_module('proxies')

    def action_list(self):
        self.app.open_module('rules')
