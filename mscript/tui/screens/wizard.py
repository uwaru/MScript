"""分流向导: 选择规则集合 → 选择出站(或新建代理组) → 预览 → 写入草稿"""

from __future__ import annotations

from ...core import groups, routing, rules, rulesets
from ...core.errors import ValidationError
from ...core.forms import Field, text
from ..dialogs import ConfirmDialog
from .editors import FormScreen

NEW_GROUP_TYPES = groups.GROUP_TYPES[:3]


def wizard_fields(session):
    existing = session.names('rule-providers')
    group_names = session.names('proxy-groups')
    proxy_names = session.names('proxies')
    listeners = session.listener_names()
    targets = [(routing.NEW_GROUP, "新建代理组…")]
    targets += [(name, f"[组] {name}") for name in group_names]
    targets += [(name, f"[代理] {name}") for name in proxy_names]
    targets += [('DIRECT', "DIRECT 直连"), ('REJECT', "REJECT 拒绝"), ('REJECT-DROP', "REJECT-DROP 静默丢弃")]
    new_group = lambda v: v.get('target') == routing.NEW_GROUP
    custom = lambda v: bool(text(v, 'custom_url'))
    taken = set(session.targets())

    def sources_check(value, values, ctx):
        if not value and not values.get('providers') and not text(values, 'custom_url'):
            return "至少选择一个预设、已有规则集合, 或填写自定义规则集合地址"
        return None

    fields = [
        Field('presets', "预设规则集合", 'multi', section="① 匹配哪些流量",
              choices=[(p.name, p.title) for p in rulesets.PRESETS], check=sources_check,
              help="空格选择; Geo 来自 MetaCubeX meta-rules-dat, SukkaW 来自 ruleset.skk.moe"),
    ]
    if existing:
        fields.append(Field('providers', "已有规则集合", 'multi', section="① 匹配哪些流量",
                            choices=[(name, name) for name in existing]))
    fields += [
        Field('custom_url', "自定义规则集合地址", section="① 匹配哪些流量", placeholder="可选, https://...",
              help="也可以填写自己的规则文件地址"),
        Field('custom_name', "自定义规则集合名称", required=True, section="① 匹配哪些流量", visible=custom,
              check=lambda value, v, ctx: rulesets.name_error(value, existing)),
        Field('custom_behavior', "类型", 'select', default='domain', choices=rulesets.BEHAVIORS,
              section="① 匹配哪些流量", visible=custom),
        Field('custom_format', "文件格式", 'select', default='yaml', section="① 匹配哪些流量", visible=custom,
              choices=lambda v: rulesets.FORMATS if v.get('custom_behavior') != 'classical' else rulesets.FORMATS[1:]),
        Field('target', "出站", 'select', default=group_names[0] if group_names else routing.NEW_GROUP,
              choices=targets, section="② 走哪个出站"),
        Field('group_name', "新代理组名称", required=True, section="② 走哪个出站", visible=new_group,
              check=lambda value, v, ctx: groups.name_error(value, taken)),
        Field('group_type', "新代理组类型", 'select', default='select', choices=NEW_GROUP_TYPES,
              section="② 走哪个出站", visible=new_group),
        Field('group_members', "新代理组成员", 'multi', required=True, section="② 走哪个出站", visible=new_group,
              choices=groups.member_choices(proxy_names, group_names)),
    ]
    if listeners:
        fields.append(Field('inbounds', "只对这些入站生效", 'multi', section="③ 选项",
                            choices=[(name, name) for name in listeners], help="不选则对所有入站生效(IN-NAME)"))
    fields += [
        Field('no_resolve', "IP 规则集合不解析域名(no-resolve)", 'bool', default=True, section="③ 选项"),
        Field('position', "规则位置", 'select', default='before-match', section="③ 选项",
              choices=(('before-match', 'MATCH 之前(没有 MATCH 时放在最后)'), ('top', '最前面'))),
        Field('download_proxy', "下载规则集合使用的出站", 'select', default='', section="③ 选项",
              choices=[('', '不使用代理')] + [(name, name) for name in session.targets()]),
    ]
    if rules.match_index(session.rules()) is None:
        fields.append(Field('final', "未匹配的流量", 'select', default='', section="③ 选项",
                            choices=(('', '不添加 MATCH 规则(默认直连)'), ('DIRECT', '添加 MATCH,DIRECT'),
                                     ('REJECT', '添加 MATCH,REJECT'))))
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


class RouteWizardScreen(FormScreen):
    SAVE_LABEL = "预览并生成"

    def __init__(self, ctx):
        session = ctx.session()
        super().__init__("分流向导", wizard_fields(session), {},
                         description="选择规则集合和出站, 自动生成 rule-providers 和 rules(规则只写入草稿)")
        self.ctx = ctx
        self.session = session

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
            self.show_errors("所选规则已全部存在, 没有需要新增的内容")
            return

        def confirmed(ok):
            if not ok:
                return
            routing.apply_plan(self.session, plan)
            self.app.pop_screen()
            self.app.notify(f"已生成 {len(plan.rules)} 条规则到草稿, 在「配置模块」中按 a 应用修改")
        message = "\n".join(f"• {line}" for line in plan.summary())
        self.app.push_screen(ConfirmDialog("确认分流方案", message, "写入草稿"), confirmed)
