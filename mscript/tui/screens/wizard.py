"""分流向导: 选择规则集合 → 选择出站(或新建代理组) → 预览 → 写入草稿"""

from __future__ import annotations

from mscript.i18n import tr

from textual import on

from ...core import groups, routing, rules, rulesets
from ...core.errors import ValidationError
from ...core.forms import Field, text
from ..changes import ChangesPanel, rule_sentence
from ..dialogs import ConfirmDialog
from ..ruletext import describe, set_label
from ..widgets import FormView
from .editors import FormScreen

NEW_GROUP_TYPES = groups.GROUP_TYPES[:3]


def wizard_fields(session):
    existing = session.names('rule-providers')
    group_names = session.names('proxy-groups')
    proxy_names = session.names('proxies')
    listeners = session.listener_names()
    targets = [(routing.NEW_GROUP, tr('新建代理组…'))]
    targets += [(name, tr('[组] {name}').format(name=name)) for name in group_names]
    targets += [(name, tr('[代理] {name}').format(name=name)) for name in proxy_names]
    targets += [('DIRECT', tr('DIRECT 直连')), ('REJECT', tr('REJECT 拒绝')), ('REJECT-DROP', tr('REJECT-DROP 静默丢弃'))]
    new_group = lambda v: v.get('target') == routing.NEW_GROUP
    custom = lambda v: bool(text(v, 'custom_url'))
    taken = set(session.targets())

    def sources_check(value, values, ctx):
        if not value and not values.get('providers') and not text(values, 'custom_url'):
            return tr('至少选择一个预设、已有规则集合, 或填写自定义规则集合地址')
        return None

    fields = [
        Field('presets', tr('常用的网站'), 'multi', section=tr('1. 哪些网站'),
              choices=[(p.name, p.label if p.source != rulesets.SOURCE_SUKKA else f"{p.label} · SukkaW") for p in rulesets.PRESETS],
              check=sources_check,
              help=tr('别人整理好的网站名单, 会自动更新。按空格勾选, 可以选好几个。名单来自 MetaCubeX meta-rules-dat 和 SukkaW。')),
    ]
    if existing:
        fields.append(Field('providers', tr('已经添加过的名单'), 'multi', section=tr('1. 哪些网站'),
                            choices=[(name, set_label(name)) for name in existing], help=tr('配置里已经有的规则集合, 可以再用一次。')))
    fields += [
        Field('custom_url', tr('自定义规则集合地址'), section=tr('1. 哪些网站'), placeholder=tr('可选, https://...'),
              help=tr('也可以填写自己的规则文件地址')),
        Field('custom_name', tr('自定义规则集合名称'), required=True, section=tr('1. 哪些网站'), visible=custom,
              check=lambda value, v, ctx: rulesets.name_error(value, existing)),
        Field('custom_behavior', tr('类型'), 'select', default='domain', choices=rulesets.BEHAVIORS,
              section=tr('1. 哪些网站'), visible=custom),
        Field('custom_format', tr('文件格式'), 'select', default='yaml', section=tr('1. 哪些网站'), visible=custom,
              choices=lambda v: rulesets.FORMATS if v.get('custom_behavior') != 'classical' else rulesets.FORMATS[1:]),
        Field('target', tr('走哪条线路'), 'select', help=tr('这些网站的流量从哪里出去。代理组可以在几条线路之间切换; REJECT 表示直接拦掉。'),
              default=group_names[0] if group_names else routing.NEW_GROUP,
              choices=targets, section=tr('2. 走哪条线路')),
        Field('group_name', tr('新代理组名称'), required=True, section=tr('2. 走哪条线路'), visible=new_group,
              check=lambda value, v, ctx: groups.name_error(value, taken)),
        Field('group_type', tr('新代理组类型'), 'select', default='select', choices=NEW_GROUP_TYPES,
              section=tr('2. 走哪条线路'), visible=new_group),
        Field('group_members', tr('新代理组成员'), 'multi', required=True, section=tr('2. 走哪条线路'), visible=new_group,
              choices=groups.member_choices(proxy_names, group_names)),
    ]
    if listeners:
        fields.append(Field('inbounds', tr('只对这些入站生效'), 'multi', section=tr('3. 其它选项, 可以不改'),
                            choices=[(name, name) for name in listeners], help=tr('不选则对所有入站生效(IN-NAME)')))
    fields += [
        Field('no_resolve', tr('IP 规则集合不解析域名(no-resolve)'), 'bool', default=True, section=tr('3. 其它选项, 可以不改')),
        Field('position', tr('规则位置'), 'select', default='before-match', section=tr('3. 其它选项, 可以不改'),
              choices=(('before-match', tr('MATCH 之前(没有 MATCH 时放在最后)')), ('top', tr('最前面')))),
        Field('download_proxy', tr('下载规则集合使用的出站'), 'select', default='', section=tr('3. 其它选项, 可以不改'),
              choices=[('', tr('不使用代理'))] + [(name, name) for name in session.targets()]),
    ]
    if rules.match_index(session.rules()) is None:
        fields.append(Field('final', tr('未匹配的流量'), 'select', default='', section=tr('3. 其它选项, 可以不改'),
                            choices=(('', tr('不添加 MATCH 规则(默认直连)')), ('DIRECT', tr('添加 MATCH,DIRECT')),
                                     ('REJECT', tr('添加 MATCH,REJECT')))))
    return fields


def request_from(values):
    custom = None
    if text(values, 'custom_url'):
        custom = {'name': text(values, 'custom_name'), 'url': text(values, 'custom_url'),
                  'behavior': values.get('custom_behavior'), 'format': values.get('custom_format')}
    new_group = None
    if values.get('target') == routing.NEW_GROUP:
        new_group = groups.make_group(text(values, 'group_name'), values.get('group_type') or 'select',
                                      proxies=values.get('group_members') or [])
    return routing.RouteRequest(
        presets=list(values.get('presets') or []), providers=list(values.get('providers') or []), custom=custom,
        target=values.get('target'), new_group=new_group, inbounds=list(values.get('inbounds') or []),
        no_resolve=bool(values.get('no_resolve')), position=values.get('position') or 'before-match',
        final=values.get('final') or None, download_proxy=values.get('download_proxy') or None)


def _parsed(lines):
    """能解析的规则"""
    for line in lines:
        try:
            yield rules.parse(line)
        except ValueError:
            continue


class RouteWizardScreen(FormScreen):
    RAIL = 'overview'
    SAVE_LABEL = tr('预览并生成')

    def __init__(self, ctx, values=None):
        """values: 预先填好的选项, 如 {'presets': [...], 'target': 'REJECT'}; 没有指定线路时沿用同类网站现在走的线路"""
        session = ctx.session()
        values = dict(values or {})
        if values.get('presets') and 'target' not in values:
            current = [rule.target for rule in _parsed(session.rules()) if rule.type == 'RULE-SET' and rule.payload in values['presets']]
            if current and current[0] in session.targets():
                values['target'] = current[0]
        super().__init__(tr('分流向导'), wizard_fields(session), values,
                         description=tr('选好网站和线路, 规则会自动写好; 先放在草稿里, 应用之后才生效'))
        self.ctx = ctx
        self.session = session

    def side_panels(self):
        yield ChangesPanel(tr('会做这些事'), tr('先在左边选好网站'), id='plan', classes='box')

    def on_mount(self):
        self.show_plan()

    @on(FormView.Edited)
    def show_plan(self):
        """按当前的选择列出会新增的内容"""
        for panel in self.query('#plan'):
            try:
                plan = routing.plan_route(self.session, request_from(self.form.values))
            except (ValidationError, KeyError, TypeError):
                panel.show([])
                return
            items = [('+', f"{tr('代理组')} {plan.group['name']}")] if plan.group else []
            items += [('+', f"{tr('规则')} {rule_sentence(line)}") for line in plan.rules + ([plan.final_rule] if plan.final_rule else [])]
            items += [('+', f"{tr('规则集合')} {set_label(name)}") for name in plan.providers]
            items += [('=', tr('{text} 已经有了').format(text=rule_sentence(line))) for line in plan.duplicates]
            items += [('!', text) for text in self.shadowed(plan)]
            panel.show(items)

    def shadowed(self, plan):
        """新规则排在后面时, 前面已经有匹配同样内容的规则就不会生效"""
        if plan.position == 'top':
            return []
        existing, result = {}, []
        for rule in _parsed(self.session.rules()):
            existing.setdefault((rule.type, rule.payload), rule.target)
        for line in plan.rules:
            rule = rules.parse(line)
            target = existing.get((rule.type, rule.payload))
            if target is not None:
                result.append(tr('{name} 前面已经有一条走 {target}, 新的不会生效; 把「规则位置」改成最前面就行').format(
                    name=describe(rule), target=target))
        return result

    def action_save(self):
        values = self.collect()
        if values is None:
            return
        try:
            plan = routing.plan_route(self.session, request_from(values))
        except ValidationError as e:
            self.show_errors(e.errors)
            return
        if not plan.rules and not plan.providers and not plan.group and not plan.final_rule:
            self.show_errors(tr('所选规则已全部存在, 没有需要新增的内容'))
            return

        def confirmed(ok):
            if not ok:
                return
            routing.apply_plan(self.session, plan)
            self.app.pop_screen()
            self.app.notify(self.app.active.saved_hint(), title=tr('已生成 {n} 条规则').format(n=len(plan.rules)))
        message = "\n".join(f"• {line}" for line in plan.summary())
        self.app.push_screen(ConfirmDialog(tr('确认分流方案'), message, tr('写入草稿')), confirmed)
