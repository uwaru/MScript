"""客户端工作区的页面: 配置文件、新建、节点、分流、代理组、设置、预览, 以及保存和备份

编辑页面与服务端共用, 修改的是正在编辑的那份客户端配置。保存之后订阅链接马上提供新的内容,
设备在下一次更新订阅时拿到。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import replace
from types import SimpleNamespace

from rich.cells import cell_len
from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Static

from ...core import client_config, client_profiles, groups, outbounds, subscription, validators, yamlio
from ...core.client_profiles import DEVICE_NAMES, DEVICES
from ...core.errors import ConfigError, DownloadError
from ...core.forms import Field, text
from ...core.settings import random_secret
from ...system import net
from ...system.apply import ReloadResult
from ..base import MScreen
from ..cards import Card, CardGrid
from ..cells import clip
from ..changes import ChangesPanel
from ..client import plan_text
from ..clientpanels import DEVICE_COLORS, DeliveryPanel, InstallPanel, ProfileList
from ..components import HintBar, hint_bar
from ..dialogs import ChoiceDialog, ConfirmDialog, ImportDialog, InputDialog, QRDialog
from ..routemap import RouteMap, RulePanel
from ..theme import BLUE, GREEN, ORANGE, PURPLE, RED, TEAL, tone
from ..visual import chip, code_chip_text, ink, lines, pad, yaml_text
from ..widgets import FormView, header
from .collections import SUBSCRIPTION_UA, GroupsScreen, ProxiesScreen
from .config import APPLY_STEPS, ApplyScreen, BackupPreviewScreen, BackupsScreen, ConfigHubScreen, module_state, open_apply
from .dashboard import out_views
from .editors import FormScreen, YamlEditScreen
from .overview import OverviewScreen

# 没有运行数据: 客户端运行在别的设备上
NO_DATA = SimpleNamespace(snapshot=None, proxies={}, state='off')
DEVICE_TEXTS = {
    'phone': (tr('装上客户端, 扫一下码就能用'), tr('Android 和 iPhone 上的 mihomo 客户端')),
    'pc': (tr('可以按程序分流, 也可以接管整台电脑'), tr('Windows、macOS、Linux')),
    'router': (tr('家里所有设备都不用单独设置'), tr('会打开 TUN 和局域网共享')),
}


def make_link(app, file, replace_screen=False):
    """给一份配置建订阅链接: 订阅服务器已经设置好时直接建, 否则先去设置服务器"""
    from .subscription import SubscriptionApplyScreen, SubscriptionFormScreen
    ctx = app.clients
    try:
        config = subscription.load(subscription.config_path(ctx.config_dir))
        if config.server is None:
            screen = SubscriptionFormScreen(ctx, file=file)
        else:
            name = client_profiles.links.unique_name(client_profiles.stem(file), {item.name for item in config.subscriptions})
            item = subscription.Subscription(name, subscription.random_token(), file)
            config.put(item)
            screen = SubscriptionApplyScreen(ctx, config, item, needs_cert=False)
    except ConfigError as error:
        app.notify(str(error), severity='error')
        return
    app.switch_screen(screen) if replace_screen else app.push_screen(screen)


# ============================= 配置文件 =============================

def device_card(key, name):
    first, second = DEVICE_TEXTS[key]
    return lines(ink(chip(name, DEVICE_COLORS[key])), ink((first, "$foreground")), ink((second, "$muted")))


def first_steps():
    """第一次使用时的说明: 建好配置之后怎么用"""
    steps = ((PURPLE, tr('建一份配置'), tr('选给什么设备用, 节点从服务器带过来')),
             (GREEN, tr('扫码放进设备'), tr('在客户端里「添加订阅」, 扫一下就好')),
             (TEAL, tr('以后不用管'), tr('在这里改了配置, 或服务器换了节点, 设备会自己更新')))
    size = max(cell_len(title) for _, title, _ in steps) + 3
    rows = [ink(chip(str(number), color), (f" {pad(title, size)}", "bold $foreground"), (text, "$muted"))
            for number, (color, title, text) in enumerate(steps, start=1)]
    return lines(ink((tr('用起来是这样的'), "bold $heading")), ink(''), *rows)


class ProfilesScreen(MScreen):
    """所有客户端配置, 以及选中的配置怎么到设备上; 选中的就是其它页面正在编辑的"""

    SECTION = 'profiles'
    SUB_TITLE = tr('客户端')
    AUTO_FOCUS = None
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('回服务端')),
        Binding('n', 'new', tr('新建')),
        Binding('i', 'import', tr('导入')),
        Binding('s', 'save', tr('保存')),
        Binding('v', 'qr', tr('二维码'), show=False),
        Binding('c', 'copy_url', tr('复制链接'), show=False),
        Binding('l', 'links', tr('订阅链接'), show=False),
        Binding('g', 'sync', tr('同步节点'), show=False),
        Binding('f', 'follow', tr('自动同步开关'), show=False),
        Binding('r', 'rename', tr('改名'), show=False),
        Binding('p', 'duplicate', tr('复制一份'), show=False),
        Binding('d', 'delete', tr('删除'), show=False),
        Binding('u', 'backups', tr('备份与撤销'), show=False),
        Binding('x', 'discard', tr('放弃没保存的改动'), show=False),
        Binding('e', 'edit', show=False),
    ]
    GUIDE = (
        ('NavRail', tr('两个工作区'), tr('上面可以在服务端和客户端之间切换, 也可以按 0。这里管的是设备用的配置。')),
        ('#profiles', tr('客户端配置'), tr('每份配置是一套节点加分流规则。按 ↑↓ 选一份, 左边 2 到 7 编辑的就是它。')),
        ('#delivery', tr('怎么到设备上'), tr('从上往下: 服务器的节点进到配置里, 订阅链接提供这份配置, 设备定时来取。线断开的地方就是要处理的地方。')),
    )

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield header()
        with Horizontal(id='profiles-main'):
            yield ProfileList(self.ctx, id='profiles', classes='box')
            yield DeliveryPanel(self.ctx, id='delivery', classes='box')
        with VerticalScroll(id='profiles-empty'):
            yield Static(id='profiles-intro')
            cards = [Card(key, device_card(key, name), classes='card') for key, name, _ in DEVICES if key in DEVICE_TEXTS]
            cards.append(Card('import', lines(ink(chip(tr('导入'), GREEN)), ink((tr('已经有一份配置'), "$foreground")),
                                              ink((tr('粘贴 YAML、分享链接, 或填订阅地址'), "$muted"))), classes='card'))
            yield CardGrid(*cards, card_width=60, card_height=5, id='profiles-start')
            yield Static(first_steps(), id='profiles-steps')
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.show()
        self.call_after_refresh(self.focus_main)

    def on_screen_resume(self):
        super().on_screen_resume()
        self.app.refresh_setup()

    def live_update(self):
        super().live_update()
        if self.is_mounted:
            self.show()

    def focus_main(self):
        if self.ctx.items:
            self.query_one('#profiles', ProfileList).focus()
        else:
            self.query_one('#profiles-start', CardGrid).focus_first()

    # ============================= 内容 =============================

    @property
    def item(self):
        return self.ctx.current

    def show(self):
        items, hint = self.ctx.items, self.query_one('#hint', HintBar)
        main, empty = self.query_one('#profiles-main'), self.query_one('#profiles-empty')
        changed = main.display != bool(items)
        main.display, empty.display = bool(items), not items
        if not items:
            nodes = self.app.setup.nodes
            self.query_one('#profiles-intro', Static).update(lines(
                ink((tr('还没有客户端配置'), "bold $heading")), ink(''),
                ink((tr('一份配置 = 节点 + 分流规则。选给什么设备用, 其它的都有默认值; 建好之后扫码或粘贴链接就能放进设备。'), "$foreground"))))
            hint.calm(tr('方向键选择, Enter 开始')) if nodes else hint.urgent(tr('服务器上还没有节点, 先按 0 回服务端部署一个'))
        else:
            self.query_one('#profiles', ProfileList).repaint()
            self.show_delivery()
            hint.calm(tr('↑↓ 选择配置, Enter 编辑 · 改动按 s 保存后设备才会拿到'))
        if changed:
            self.call_after_refresh(self.focus_main)

    def show_delivery(self):
        self.query_one('#delivery', DeliveryPanel).show(self.ctx.config, self.app.setup.sub_running)

    @on(ProfileList.Picked)
    def _picked(self):
        self.app.enter_scope()
        self.show_delivery()
        MScreen.live_update(self)

    @on(ProfileList.Opened)
    def action_edit(self):
        if self.item is not None:
            self.app.action_section('nodes')

    @on(Card.Selected, '#profiles-start Card')
    def _start(self, event):
        if event.card.key == 'import':
            self.action_import()
        else:
            self.open_form(event.card.key)

    def need_item(self):
        """选中的配置; 没有时提示并返回 None"""
        if self.item is None:
            self.notify(tr('还没有客户端配置, 按 n 新建一份'), severity='warning')
        return self.item

    # ============================= 新建和导入 =============================

    def open_form(self, device='phone'):
        try:
            sources = client_profiles.source_nodes(self.ctx.config_dir)
        except ConfigError as error:
            self.notify(str(error), severity='error')
            return
        if not any(source.proxies for source in sources):
            self.notify(tr('服务器上还没有节点, 先按 0 回服务端部署一个'), severity='warning')
            return
        self.app.push_screen(NewProfileScreen(self.ctx, sources, device))

    def action_new(self):
        self.open_form()

    def action_import(self):
        def chosen(result):
            if not result:
                return
            kind, value = result
            self.fetch(value) if kind == 'url' else self.name_import(value)
        self.app.push_screen(ImportDialog(
            tr('导入客户端配置'), tr('粘贴完整的 mihomo / Clash 配置(YAML), 或者分享链接(每行一个, 会套用常用分流):'),
            tr('或者填写订阅地址(只导入一次, 不会自动更新):')), chosen)

    @work(thread=True, exclusive=True, group='import-profile')
    def fetch(self, url):
        try:
            content = net.http_get_text(url, timeout=20, headers={'User-Agent': SUBSCRIPTION_UA})
        except DownloadError as error:
            self.app.call_from_thread(self.notify, tr('获取订阅失败: {e}').format(e=error), severity='error')
            return
        self.app.call_from_thread(self.name_import, content)

    def name_import(self, content):
        def named(name):
            if not name:
                return
            try:
                self.ctx.file = client_profiles.create_from_text(self.ctx.config_dir, name, content)
            except (ConfigError, ValueError) as error:
                self.notify(str(error), severity='error', title=tr('没有导入成功'))
                return
            self.reload(tr('已导入 {name}').format(name=name))
        self.app.push_screen(self.name_dialog(tr('给这份配置起个名字'), free_name(self.ctx, tr('导入的配置'))), named)

    def name_dialog(self, title, value, current=None):
        return InputDialog(title, tr('名称也是文件名, 可以用中文、字母、数字和 . _ -'), value=value,
                           check=lambda name: client_profiles.name_error(name, self.ctx.config_dir, current))

    def reload(self, message=None):
        """列表里的文件变了之后更新显示"""
        self.ctx.refresh()
        self.app.color_outbounds()
        self.show()
        MScreen.live_update(self)
        if message:
            self.notify(message)

    # ============================= 对选中的配置的操作 =============================

    def action_links(self):
        item = self.need_item()
        if item is not None:
            self.app.action_section('subscription') if item.subscriptions else make_link(self.app, item.file)

    def url(self):
        """选中的配置的订阅链接; 没有时提示怎么建, 返回空字符串"""
        item = self.need_item()
        url = self.ctx.url(item) if item else ''
        if item and not url:
            self.notify(tr('这份配置还没有订阅链接, 按 l 建一个'), severity='warning')
        return url

    def action_qr(self):
        url = self.url()
        if url:
            self.app.push_screen(QRDialog(tr('订阅 · {name}').format(name=self.item.name), [url]))

    def action_copy_url(self):
        url = self.url()
        if url:
            self.app.copy_to_clipboard(url)
            self.notify(tr('在客户端里「添加订阅」, 粘贴进去'), title=tr('已复制 {name} 的订阅链接').format(name=self.item.name))

    def action_save(self):
        open_apply(self.app)

    def action_backups(self):
        if self.need_item() is not None:
            self.app.open_module('backups')

    def action_sync(self):
        if self.need_item() is not None:
            sync_nodes(self)

    def action_follow(self):
        item = self.need_item()
        if item is None:
            return
        try:
            session = self.ctx.session()
        except ConfigError as error:
            self.notify(str(error), severity='error')
            return
        follow = session.info.follow = not session.info.follow
        session.save_info()
        self.reload(tr('服务器加了、改了或删了节点, {name} 会自动跟着更新').format(name=item.name) if follow
                    else tr('{name} 不再自动更新, 需要时按 g 同步').format(name=item.name))
        self.app.refresh_setup()

    def busy_draft(self):
        """选中的配置有没保存的改动时提示, 返回 True"""
        if self.ctx.draft_count():
            self.notify(tr('先按 s 保存, 或按 x 放弃没保存的改动'), severity='warning')
            return True
        return False

    def action_discard(self):
        if not self.ctx.draft_count():
            self.notify(tr('没有需要保存的修改'), severity='warning')
            return

        def confirmed(ok):
            if ok:
                self.ctx.discard()
                self.reload(tr('已放弃没保存的改动'))
        self.app.push_screen(ConfirmDialog(tr('放弃修改'), tr('放弃 {name} 里没保存的改动?').format(name=self.item.name), tr('放弃'),
                                           danger=True), confirmed)

    def action_rename(self):
        item = self.need_item()
        if item is None or self.busy_draft():
            return

        def named(name):
            if not name or name == item.name:
                return
            try:
                self.ctx.file = client_profiles.rename(self.ctx.config_dir, item.file, name)
            except (ConfigError, OSError) as error:
                self.notify(str(error), severity='error')
                return
            self.reload(tr('已改名为 {name}, 订阅链接不变').format(name=name))
        self.app.push_screen(self.name_dialog(tr('给 {name} 改名').format(name=item.name), item.name, item.name), named)

    def action_duplicate(self):
        item = self.need_item()
        if item is None or self.busy_draft():
            return

        def named(name):
            if not name:
                return
            try:
                self.ctx.file = client_profiles.duplicate(self.ctx.config_dir, item.file, name)
            except (ConfigError, OSError) as error:
                self.notify(str(error), severity='error')
                return
            self.reload(tr('已复制, 现在编辑的是 {name}').format(name=name))
        self.app.push_screen(self.name_dialog(tr('复制 {name}').format(name=item.name), free_name(self.ctx, item.name)), named)

    def action_delete(self):
        item = self.need_item()
        if item is None:
            return
        message = tr('删除客户端配置 {name}? 删除前会先备份。').format(name=item.name)
        if item.subscriptions:
            message += "\n" + tr('它的 {n} 个订阅链接会一起失效: {names}').format(
                n=len(item.subscriptions), names=", ".join(entry.name for entry in item.subscriptions))

        def confirmed(ok):
            if not ok:
                return
            try:
                self.ctx.discard()
                client_profiles.delete(self.ctx.config_dir, item.file)
            except (ConfigError, OSError) as error:
                self.notify(str(error), severity='error')
                return
            self.reload(tr('已删除 {name}').format(name=item.name))
            self.app.refresh_setup()
        self.app.push_screen(ConfirmDialog(tr('删除客户端配置'), message, tr('删除'), danger=True), confirmed)


def free_name(ctx, name):
    """没有被用过的配置名称"""
    taken, index = set(client_profiles.names(ctx.config_dir)), 2
    if name not in taken:
        return name
    while f"{name}-{index}" in taken:
        index += 1
    return f"{name}-{index}"


def sync_nodes(screen):
    """让正在编辑的配置跟上服务器的节点: 列出要改的内容, 确认后放进草稿; 草稿原来没有改动时直接保存"""
    ctx, app = screen.ctx, screen.app
    try:
        session = ctx.session()
        sources = client_profiles.source_nodes(ctx.config_dir)
    except ConfigError as error:
        screen.notify(str(error), severity='error')
        return
    if not session.info.links:
        session.info.links = client_profiles.infer_links([yamlio.to_plain(proxy) for _, proxy in session.items('proxies')], sources)
    plan = client_profiles.plan_sync(session, sources)

    def done(message):
        ctx.refresh()
        app.color_outbounds()
        reload = getattr(screen, 'load', None) or screen.show
        reload()
        MScreen.live_update(screen)
        screen.notify(message)

    def confirmed(ok):
        if not ok:
            return
        clean = not session.dirty
        client_profiles.apply_sync(session, plan)
        if not clean:
            done(ctx.saved_hint())
            return
        try:
            session.commit()
        except ConfigError as error:
            screen.notify(str(error), severity='error')
            return
        done(tr('已保存, 设备下次更新订阅时就会拿到'))

    def restored(node):
        if node:
            session.info.excluded.remove(node)
            sync_nodes(screen)
    if plan:
        message = plan_text(plan) + "\n\n" + tr('只改从服务器带过来的部分, 分流规则和你自己加的节点不会动。')
        app.push_screen(ConfirmDialog(tr('同步节点'), message, tr('同步')), confirmed)
        return
    names = [source.name for source in sources if source.name in session.info.excluded and source.proxies]
    if names:
        app.push_screen(ChoiceDialog(tr('要把哪个节点加回来?'), [(name, name) for name in names],
                                     tr('其它节点都和服务器一致。这些是之前从这份配置里删掉的')), restored)
        return
    screen.notify(tr('已经和服务器一致'))


# ============================= 新建 =============================

def profile_fields(ctx, sources, device):
    """新建客户端配置的表单"""
    nodes = [(source.name, f"{source.name} ({source.label})") for source in sources if source.proxies]
    basic, chosen, route, access, more = tr('给谁用'), tr('节点'), tr('分流'), tr('怎么放进设备'), tr('进阶, 可以不改')

    def port_check(value, values, form_ctx):
        return validators.port_error(value)
    return [
        Field('name', tr('名称'), default=free_name(ctx, DEVICE_NAMES[device].split(" ")[0]), required=True, section=basic,
              check=lambda value, values, form_ctx: client_profiles.name_error(value, ctx.config_dir),
              help=tr('比如 手机、客厅电视。也是文件名, 可以用中文、字母、数字和 . _ -')),
        Field('device', tr('给什么设备用'), 'select', default=device, choices=[(key, name) for key, name, _ in DEVICES], section=basic,
              help=tr('只影响默认选项: 选路由器时会打开 TUN 和局域网共享。')),
        Field('nodes', tr('用哪些节点'), 'multi', default=[name for name, _ in nodes], choices=nodes, required=True, section=chosen,
              help=tr('都是这台服务器上的节点。以后还可以在「节点管理」里导入别处的。')),
        Field('follow', tr('自动跟上服务器'), 'bool', default=True, section=chosen,
              help=tr('服务器上加了、改了或删了节点, 这份配置会自动更新。你自己改过的地方会保留。')),
        Field('template', tr('分流方式'), 'select', default='standard', choices=client_config.TEMPLATES, section=route,
              help=tr('决定哪些网站走节点、哪些直接访问。建好之后可以随时改。')),
        Field('link', tr('顺便建订阅链接'), 'bool', default=True, section=access,
              help=tr('有了链接, 设备会自动更新。没有的话, 每次改了配置都要重新导入。')),
        Field('dns_mode', tr('DNS 模式'), 'select', default='fake-ip', section=more,
              choices=(('fake-ip', tr('fake-ip (推荐)')), ('redir-host', 'redir-host'))),
        Field('tun', tr('接管所有流量(TUN)'), 'bool', default=False, section=more,
              help=tr('不用逐个软件设置代理。需要客户端有管理员权限; 手机客户端自己会处理, 不用开。')),
        Field('allow_lan', tr('允许局域网设备连接'), 'bool', default=False, section=more,
              help=tr('开启后同一个网络里的其它设备也能用这台设备的代理')),
        Field('mixed_port', tr('本地代理端口(HTTP + SOCKS5)'), 'int', default=7890, section=more, check=port_check),
        Field('sniffer', tr('启用嗅探'), 'bool', default=True, section=more, help=tr('从流量里认出访问的域名, 让规则更准')),
        Field('ipv6', "IPv6", 'bool', default=False, section=more),
        Field('controller', tr('外部控制器地址'), default='127.0.0.1:9090', section=more, placeholder=tr('留空不启用'),
              help=tr('网页面板用它连接客户端; 只监听本机时别的设备访问不到')),
        Field('secret', tr('控制器密钥'), default=random_secret(), section=more, visible=lambda values: bool(text(values, 'controller'))),
    ]


def options_from(values):
    return client_config.ClientOptions(
        template=values['template'], dns_mode=values['dns_mode'], tun=bool(values['tun']), sniffer=bool(values['sniffer']),
        ipv6=bool(values['ipv6']), mixed_port=int(values['mixed_port'] or 7890), allow_lan=bool(values['allow_lan']),
        controller=text(values, 'controller'), secret=text(values, 'secret'))


class NewProfileScreen(FormScreen):
    """新建客户端配置; 右侧列出建好后里面会有什么"""

    RAIL = 'profiles'
    SAVE_LABEL = tr('创建')

    def __init__(self, ctx, sources, device='phone'):
        defaults = {key: options for key, _, options in DEVICES}[device]
        super().__init__(tr('新建客户端配置'), profile_fields(ctx, sources, device), dict(defaults), saved_message='',
                         description=tr('选好给什么设备用就可以创建, 其它的都有默认值'))
        self.ctx = ctx
        self.sources = sources
        self.device = device

    def side_panels(self):
        yield ChangesPanel(tr('建好之后'), tr('先选至少一个节点'), id='plan', classes='box')

    def on_mount(self):
        super().on_mount()
        self.show_plan()

    @on(FormView.Edited)
    def _edited(self, event):
        if event.key == 'device' and self.form.values['device'] != self.device:
            # 名称还是默认的时候跟着设备换
            old, self.device = self.device, self.form.values['device']
            options = {key: options for key, _, options in DEVICES}
            for key in ('tun', 'allow_lan'):
                self.form.set_value(key, options[self.device].get(key, False))
            if text(self.form.values, 'name').startswith(DEVICE_NAMES[old].split(" ")[0]):
                self.form.set_value('name', free_name(self.ctx, DEVICE_NAMES[self.device].split(" ")[0]))
        self.show_plan()

    def show_plan(self):
        """按现在的选项算出配置里会有什么"""
        values = self.form.values
        for panel in self.query('#plan'):
            picked = [source for source in self.sources if source.name in (values.get('nodes') or ())]
            proxies = client_config.collect_proxies([source.proxies for source in picked])
            if not proxies:
                panel.show([])
                return
            groups, used, rules = client_config.build_groups_and_rules(values.get('template') or 'standard', [proxy['name'] for proxy in proxies])
            items = [('+', tr('{n} 个节点: {names}').format(n=len(picked), names=", ".join(source.name for source in picked))),
                     ('+', tr('{n} 个代理组: {names}').format(n=len(groups), names=", ".join(group['name'] for group in groups))),
                     ('+', tr('{n} 条规则').format(n=len(rules)))]
            if values.get('link'):
                items.append(('+', tr('一个订阅链接和二维码')))
            if values.get('tun'):
                items.append(('!', tr('TUN 需要客户端以管理员权限运行')))
            panel.show(items)

    def action_save(self):
        values = self.collect()
        if values is None:
            return
        try:
            file = client_profiles.create(self.ctx.config_dir, text(values, 'name'), values['nodes'], options_from({**self.form.values, **values}),
                                          values['device'], bool(values['follow']), self.sources)
        except (ConfigError, ValueError, OSError) as error:
            self.show_errors(str(error))
            return
        self.ctx.file = file
        self.ctx.refresh()
        self.app.color_outbounds()
        self.app.refresh_setup()
        if values['link']:
            make_link(self.app, file, replace_screen=True)
            return
        self.app.pop_screen()
        self.app.notify(tr('可以在「预览」里看内容和放进设备的方法'), title=tr('已创建 {name}').format(name=client_profiles.stem(file)))


# ============================= 节点 =============================

class NodesScreen(ProxiesScreen):
    """配置里的节点: 哪些来自这台服务器、哪些是自己加的"""

    SECTION, RAIL = 'nodes', None
    TITLE = tr('节点管理')
    DESCRIPTION = tr('来自这台服务器的节点会跟着服务器更新; 按 i 可以导入别处的节点, 按 g 和服务器同步')
    COLUMNS = (tr('名称'), tr('类型'), tr('地址'), tr('来自哪里'))
    BINDINGS = [
        Binding('g', 'sync', tr('同步')),
        Binding('s', 'apply', tr('保存')),
    ]

    def chip(self, name, item):
        return code_chip_text(str(item.get('type') or ''))

    def row(self, name, item):
        node = self.session.node_of(name)
        source = Text("● ", style=tone('ok')).append(tr('这台服务器的 {name}').format(name=node), style=tone('foreground')) if node else \
            Text(tr('自己加的'), style=tone('muted'))
        return name, item.get('type', ''), outbounds.describe(item), source

    def hint_text(self, count):
        return tr('共 {count} 个节点 · Enter 编辑 · i 导入 · g 和服务器同步 · 改完按 s 保存').format(count=count)

    def action_sync(self):
        sync_nodes(self)

    def action_apply(self):
        open_apply(self.app)


# ============================= 分流 =============================

class RoutesScreen(OverviewScreen):
    """设备 → 规则 → 去向的图, 编辑方法与服务端相同"""

    SECTION, RAIL = 'routes', None
    BINDINGS = [Binding('s', 'apply', tr('保存'))]
    GUIDE = (
        ('#route', tr('流量怎么走'), tr('设备访问一个网站时, 从上往下比对规则, 第一条符合的决定它去哪。按 ↑↓ 选规则, 它的线会亮起来。')),
        ('#rule', tr('选中的规则'), tr('用一句话说明它管什么、去哪。改动按 s 保存后, 设备下次更新订阅时拿到。')),
    )
    hub = NO_DATA

    def compose(self):
        yield header()
        with Vertical(id='route-main'):
            yield RouteMap(client=True, id='route', classes='box')
            yield RulePanel(client=True, id='rule', classes='box')
        yield Footer()

    def live_update(self):
        MScreen.live_update(self)

    def draw_map(self, views, summaries, final, select):
        item = self.ctx.current
        name, device = (item.name, item.info.device) if item else (self.session.name, 'other')
        for view in views:
            view.rates = {name: 1.0}
        outs = out_views(replace(self.app.setup, targets=summaries, final=final), NO_DATA)
        members = {summary.name: summary for summary in summaries if summary.kind == 'group'}
        for out in outs:
            if out.name in members:
                # 去向是代理组: 写出可以选的成员
                out.via, out.count = ", ".join(str(self.session.node_of(member) or member) for member in members[out.name].members), None
            elif out.name == 'DIRECT':
                out.via = tr('直接访问, 不经过节点')
        self.query_one('#route', RouteMap).show([(name, DEVICE_NAMES.get(device, ''), 0)], views, outs, False, select,
                                                {name: (DEVICE_NAMES.get(device, device)[:1], DEVICE_COLORS.get(device, BLUE))})


# ============================= 代理组 =============================

class GroupsPage(GroupsScreen):
    SECTION, RAIL = 'groups', None
    TITLE = tr('代理组')
    DESCRIPTION = tr('把节点组合起来: 在客户端里手动选, 或自动用最快的; 规则的去向可以是代理组')
    COLUMNS = (tr('名称'), tr('类型'), tr('成员'), tr('新节点'))
    BINDINGS = [Binding('s', 'apply', tr('保存'))]

    def row(self, name, item):
        # 来自服务器的节点写服务器上的名称, 比分享链接里的名称短
        members = [str(self.session.node_of(member) or member) for member in item.get('proxies') or []]
        members = members + [tr('[集合] {name}').format(name=provider) for provider in item.get('use') or []]
        return name, item.get('type', ''), clip(", ".join(members) or groups.describe(item), 76), self.live_text(name)

    def live_text(self, name):
        """服务器有新节点时会不会加进这个组"""
        return Text(tr('自动加进来'), style=tone('ok')) if name in self.follows else Text("—", style=tone('faint'))

    def load(self, select=None):
        self.follows = set(self.session.follow_groups()) if self.session.info.follow else set()
        super().load(select)

    def fetch_states(self):
        """客户端运行在别的设备上, 没有运行中的状态"""

    def action_apply(self):
        open_apply(self.app)


# ============================= 设置 =============================

CLIENT_GROUPS = (
    (tr('客户端设置'), ORANGE, ('general', 'dns', 'tun', 'sniffer')),
    (tr('更多设置'), TEAL, ('ports', 'controller', 'hosts', 'inbounds', 'tunnels', 'ntp', 'certs', 'geo', 'storage')),
    (tr('规则和名单'), RED, ('wizard', 'rules', 'rule-providers', 'sub-rules')),
    (tr('更多'), PURPLE, ('proxy-providers', 'raw', 'backups')),
)


class SettingsHub(ConfigHubScreen):
    """客户端配置里除节点、分流图、代理组之外的模块"""

    SECTION = 'settings'
    SUB_TITLE = tr('设置')
    GROUPS = CLIENT_GROUPS
    HINT = tr('改动先放在草稿里; 按 s 检查一遍再保存, 设备下次更新订阅时拿到')
    CLEAN, DIRTY, APPLY = tr('○ 没有要保存的改动'), tr('● 有改动还没保存'), tr('保存 (s)')
    TEXTS = {
        'general': (tr('常规设置'), tr('本地端口、局域网共享、运行模式和面板')),
        'dns': ("DNS", tr('用哪些服务器查询域名')),
        'tun': ("TUN", tr('接管设备的所有流量, 不用逐个软件设置')),
        'backups': (tr('备份与撤销'), tr('改坏了可以回到之前的样子')),
        'proxy-providers': (tr('代理集合'), tr('从别的订阅地址读取一批节点')),
    }
    BINDINGS = [Binding('s', 'apply', tr('保存')), Binding('a', 'apply', show=False)]

    def state_text(self, key):
        if key == 'general':
            port = self.session.section('mixed-port')
            shared = tr('局域网可用') if self.session.section('allow-lan') else tr('只给本机用')
            return f"{tr('端口 {port}').format(port=port)} · {shared}" if port else shared
        if key == 'backups':
            count = len(self.session.profile.list_backups())
            return tr('{n} 份').format(n=count) if count else tr('还没有')
        return module_state(key, self.session, self.app.setup)


# ============================= 预览 =============================

class PreviewScreen(MScreen):
    """配置的完整内容, 以及放进设备的方法"""

    SECTION = 'preview'
    SUB_TITLE = tr('预览')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('c', 'copy', tr('复制全部')),
        Binding('e', 'edit_yaml', tr('改 YAML')),
        Binding('l', 'links', tr('订阅链接')),
        Binding('s', 'apply', tr('保存')),
    ]
    GUIDE = (
        ('#preview-box', tr('完整的内容'), tr('设备拿到的就是这些, 包括还没保存的改动。里面有节点的密码, 不要发到公开的地方。')),
        ('#install', tr('怎么放进设备'), tr('订阅链接最省事; 没有链接时可以复制粘贴, 或下载文件。')),
    )

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = ctx.session()

    def compose(self):
        yield header()
        with Horizontal(classes='compare'):
            with VerticalScroll(id='preview-box', classes='box'):
                yield Static(id='preview')
            yield InstallPanel(self.ctx, id='install', classes='box')
        yield Footer()

    def on_mount(self):
        self.load()
        self.query_one('#preview-box').focus()

    def load(self):
        self.query_one('#preview', Static).update(yaml_text(self.session.candidate_text()))
        self.query_one('#install', InstallPanel).show(self.ctx.url(self.ctx.current))

    def action_copy(self):
        self.app.copy_to_clipboard(self.session.candidate_text())
        self.notify(tr('在客户端里新建一份本地配置, 粘贴进去'), title=tr('已复制全部内容'))

    def action_links(self):
        item = self.ctx.current
        if item is not None:
            self.app.action_section('subscription') if item.subscriptions else make_link(self.app, item.file)

    def action_apply(self):
        open_apply(self.app)

    def action_edit_yaml(self):
        def save(data):
            if not isinstance(data, dict):
                return tr('内容需要是一个映射(键: 值)')
            for key, kind in (('proxies', list), ('proxy-groups', list), ('rules', list), ('rule-providers', dict), ('dns', dict)):
                if data.get(key) is not None and not isinstance(data[key], kind):
                    return tr('{key} 的格式不对').format(key=key)
            self.session.restore_snapshot(data)
            self.load()
            return None
        self.app.push_screen(YamlEditScreen(tr('编辑 {key}').format(key=self.session.path.name), self.session.candidate_text(), save))


# ============================= 保存和备份 =============================

def delivered(ctx):
    """保存之后设备什么时候拿到"""
    item = ctx.current
    if item is None or not item.subscriptions:
        return ReloadResult('none', True, tr('这份配置还没有订阅链接, 要手动放进设备: 到「预览」看方法, 或按 l 建一个链接'))
    names = ", ".join(entry.name for entry in item.subscriptions)
    return ReloadResult('none', True, tr('订阅链接 {names} 已经是新的内容。设备会自动更新(最多 {n} 小时), 想马上生效就在客户端里点一下更新').format(
        names=names, n=max(entry.interval for entry in item.subscriptions)))


class ClientApplyScreen(ApplyScreen):
    """改了什么 → 用 mihomo 检查 → 保存 → 设备更新"""

    RAIL = None
    SUB_TITLE = tr('保存')
    STEPS = (*APPLY_STEPS[:2], tr('保存'), tr('设备更新'))
    WRITE_LABEL = tr('保存')

    def write(self):
        return self.session.commit(), delivered(self.ctx)

    def finish(self, backup, reload, error):
        super().finish(backup, reload, error)
        self.ctx.refresh()


class ClientBackupPreview(BackupPreviewScreen):
    RAIL = 'modules'
    QUESTION = tr('用这个备份替换这份客户端配置?\n现在的内容会先备份, 恢复操作也可以再撤销。')

    def reload(self):
        return delivered(self.ctx)


class ClientBackupsScreen(BackupsScreen):
    INTRO = tr('每次保存或自动同步之前都会备份。选一个时间点, 右边会告诉你恢复后会变成什么样')

    def preview(self, backup):
        return ClientBackupPreview(self.ctx, backup)
