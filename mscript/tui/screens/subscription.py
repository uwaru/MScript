"""订阅链接: 创建、修改、管理订阅, 订阅服务器设置; 完成后显示订阅链接和二维码"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import DataTable, Footer, RichLog, Static

from ...core import agecrypt, client_profiles, subscription, validators
from ...core.errors import CommandError, ConfigError, MScriptError
from ...core.firewall import OPEN, FirewallInfo
from ...core.forms import Field, FormContext, text
from ...core.ports import find_port_conflict
from ...core.subscription import CERT_LABELS, CERT_MODES, ServerConfig, Subscription
from ...system import subscription as sub_system
from ..dialogs import ConfirmDialog, QRDialog
from .. import diagnose, motion
from ..base import MScreen
from ..clientpanels import LinkPanel
from ..components import hint_bar
from ..progress import DeployReporter, FailurePanel, QRPanel, Timeline
from ..theme import ORANGE, tone
from ..visual import chip, chip_text, ink, label_width, pad, relative_time
from ..widgets import FormView, header
from .common import firewall_field, open_ports
from .editors import FormScreen

AGE_HELP = (tr('mihomo 内核 v1.19.27 起支持 age 加密(ASCII armor 格式): 主配置用环境变量 CLASH_AGE_SECRET_KEY 或启动参数 -age-secret-key, proxy-provider 用 age-secret-key 字段。图形客户端是否支持请先自行确认'))
SELF_SIGNED_RISK = (
    tr('自签证书不是受信任的机构签发的, 选择它意味着:\n\n  • 客户端下载订阅时必须关闭证书校验(如客户端支持, 例如「跳过证书验证」「允许不安全的证书」);\n    很多客户端下载订阅时不能关闭校验, 会直接下载失败\n  • 关闭校验后, 网络中的中间人可以伪装成订阅服务器, 窃取或篡改订阅内容\n    (订阅里有全部节点的密码和密钥)\n  • 只建议在没有域名、也无法申请 IP 证书时临时使用; 可以配合 age 加密降低泄露风险\n\n确认已了解以上风险, 并会在客户端中明确关闭证书校验?'))

HTTP_RISK = (
    tr('订阅内容会原样传输, 里面有全部节点的密码和密钥:\n\n  • 同一个网络里的人能看到这些密码, 用你的节点上网\n  • 也能冒充这台服务器, 给你的设备换上别的配置\n\n只在你信任的局域网里使用, 比如自己家里的网络。不要在公共 Wi-Fi、公司网络或互联网上使用。\n设备离开这个网络之后更新不了订阅, 已经有的节点不受影响。\n\n想更安全, 可以同时打开 age 加密(客户端要支持)。'))


def http_dialog(host):
    """选择不加密时的确认; 地址不是局域网地址时先说明内容会经过互联网"""
    message = '' if subscription.is_lan(host) else \
        tr('▲ {host} 不是局域网地址: 订阅内容会明文经过互联网, 路上的人都能看到。请换成证书, 或填写这台服务器的局域网地址。').format(host=host) + "\n\n"
    return ConfirmDialog(tr('HTTP 没有加密'), message + HTTP_RISK, tr('只在信任的局域网里用, 继续'), danger=True)


def config_file(ctx):
    return subscription.config_path(ctx.paths.config_dir)


def load_config(ctx):
    return subscription.load(config_file(ctx))


def guess_host(ctx):
    """已部署节点记录的服务器地址, 没有时返回空字符串"""
    try:
        for item in ctx.listeners():
            if item.state and item.state.get('public_ip'):
                return str(item.state['public_ip'])
    except ConfigError:
        pass
    return ''


def open_new_subscription(app, file_name=None):
    """新建订阅; 还没有客户端配置时先去新建一份"""
    ctx = app.clients
    if not subscription.list_exports(ctx.paths.config_dir):
        app.action_section('profiles')
        app.notify(tr('订阅链接提供的是一份客户端配置, 先建一份; 建的时候可以顺便建好链接'))
        return
    try:
        app.push_screen(SubscriptionFormScreen(ctx, file=file_name))
    except ConfigError as e:
        app.notify(str(e), severity='error')


# ============================= 表单 =============================

def server_fields(ctx, server):
    listeners = ctx.listeners() if ctx.paths.config_file.exists() else []
    current_port = server.port if server else None
    used = set(ctx.local_ports()) - ({current_port} if current_port else set())

    def port_check(value, values, form_ctx):
        error = validators.port_error(value)
        if error:
            return error
        if value == 80 and values.get('cert_mode') in subscription.ACME_MODES:
            return tr('80 端口用于申请证书(HTTP-01 验证), 请换一个端口')
        conflict = find_port_conflict(value, ('tcp',), [dict(l.listener) for l in listeners])
        if conflict:
            return tr('端口 {value}/TCP 已被节点 {v0} 使用').format(value=value, v0=conflict.get('name'))
        if value in used:
            return tr('端口 {value} 已被本机其它程序占用').format(value=value)
        return None

    acme = lambda v: v.get('cert_mode') in subscription.ACME_MODES
    default_port = current_port or (subscription.DEFAULT_PORT if subscription.DEFAULT_PORT not in used else 9443)
    return [
        Field('cert_mode', tr('加密方式'), 'select', default=server.cert_mode if server else 'domain', choices=CERT_MODES,
              section=tr('订阅服务器')),
        Field('host', tr('订阅地址(域名或 IP)'), default=(server.host if server else guess_host(ctx)), required=True,
              section=tr('订阅服务器'),
              check=lambda value, v, c: subscription.host_error(value, v.get('cert_mode')),
              help=tr('设备用这个地址来取配置。域名证书填指向这台服务器的域名, IP 证书和自签证书填公网 IP; 不加密时填这台服务器的局域网地址, 如 192.168.1.10。')),
        Field('email', tr('邮箱(申请证书用)'), default=server.email if server else '', required=True,
              section=tr('订阅服务器'), visible=acme, check=lambda value, v, c: validators.email_error(value)),
        Field('port', tr('端口'), 'int', default=default_port, section=tr('订阅服务器'), check=port_check,
              help=tr('订阅服务器监听的 TCP 端口; 申请证书时还需要临时使用 80 端口')),
        *firewall_field(ctx, tr('订阅服务器')),
    ]


def subscription_fields(config, item, config_dir, file=None):
    files = [(name, client_profiles.stem(name)) for name in subscription.list_exports(config_dir)]
    existing = [s.name for s in config.subscriptions]
    current = item.name if item else None
    other_tokens = {s.token for s in config.subscriptions if s is not item}

    def token_check(value, values, form_ctx):
        if value in other_tokens:
            return tr('这个访问路径已被其它订阅使用')
        return subscription.token_error(value)
    encrypted = lambda v: bool(v.get('age'))
    age_modes = [('generate', tr('生成新的密钥对(MScript 加密, 你在客户端填写私钥)')),
                 ('own', tr('使用我自己的 age 公钥(age1...)'))]
    if item and item.age_recipient:
        age_modes.insert(0, ('keep', tr('保持现有密钥 ({v0}…)').format(v0=item.age_recipient[:16])))
    return [
        Field('name', tr('订阅名称'), default=current or tr('我的订阅'), required=True, section=tr('订阅'),
              check=lambda value, v, c: subscription.name_error(value, existing, current),
              help=tr('客户端中显示的配置名称')),
        Field('file', tr('提供哪份配置'), 'select', default=file or (item.file if item else None), choices=files,
              section=tr('订阅'), help=tr('「配置列表」里的一份。以后改了它, 用这个链接的设备会自动更新。')),
        Field('token', tr('访问路径(Token)'), default=item.token if item else '', section=tr('订阅'),
              placeholder=tr('留空自动生成随机路径'), check=token_check,
              help=tr('订阅链接的最后一段。知道链接的人都能下载这份配置, 不要发给别人。')),
        Field('interval', tr('更新间隔(小时)'), 'int', default=item.interval if item else subscription.DEFAULT_INTERVAL,
              section=tr('订阅'), check=lambda value, v, c: validators.int_range_error(value, 1, 720)),
        Field('age', tr('使用 age 加密订阅内容'), 'bool', default=bool(item and item.age_recipient), section=tr('加密'),
              help=AGE_HELP),
        Field('age_mode', tr('密钥'), 'select', default='keep' if item and item.age_recipient else 'generate',
              choices=age_modes, section=tr('加密'), visible=encrypted),
        Field('age_recipient', tr('age 公钥'), required=True, section=tr('加密'),
              visible=lambda v: encrypted(v) and v.get('age_mode') == 'own',
              check=lambda value, v, c: agecrypt.recipient_error(value)),
    ]


class SubscriptionFormScreen(FormScreen):
    """新建 / 修改订阅; server_only=True 时只修改订阅服务器设置"""

    RAIL = 'subscription'
    SAVE_LABEL = tr('下一步')

    def __init__(self, ctx, name=None, file=None, server_only=False):
        config = load_config(ctx)
        item = config.get(name) if name else None
        show_server = server_only or config.server is None
        fields = server_fields(ctx, config.server) if show_server else []
        if not server_only:
            fields += subscription_fields(config, item, ctx.paths.config_dir, file)
        if server_only:
            title = tr('订阅服务器设置')
            description = tr('修改证书、地址或端口后会重新申请/生成证书并重启订阅服务器, 所有订阅链接随之变化')
        elif item:
            title = tr('修改订阅 · {name}').format(name=item.name)
            description = tr('修改后立即生效(订阅服务器会自动读取新的设置)')
        else:
            title = tr('新建订阅链接')
            description = (tr('用一个链接提供客户端配置, 设备填写链接就能导入, 以后自动更新。')
                           if show_server else tr('订阅服务器: {base_url} ({v0})').format(base_url=config.server.base_url, v0=CERT_LABELS.get(config.server.cert_mode, '')))
        super().__init__(title, fields, {}, description=description, form_ctx=FormContext())
        self.ctx = ctx
        self.config = config
        self.item = item
        self.server_only = server_only
        self.show_server = show_server

    @on(FormView.Edited)
    def _edited(self, event):
        """选了不加密时, 地址从公网地址换成局域网地址; 改回证书时换回来。自己填的地址不动"""
        if event.key != 'cert_mode':
            return
        public, local, host = guess_host(self.ctx), self.ctx.lan_address(), text(self.form.values, 'host')
        plain = self.form.values['cert_mode'] == 'none'
        if public and local and host == (public if plain else local):
            self.form.set_value('host', local if plain else public)

    def action_save(self):
        values = self.collect()
        if values is None:
            return
        config = subscription.copy_config(self.config)
        new_server = needs_cert = False
        old = config.server
        if self.show_server:
            server = ServerConfig(text(values, 'host'), int(values['port']), values['cert_mode'],
                                  email=text(values, 'email'))
            needs_cert = server.encrypted and (old is None or (old.host, old.cert_mode) != (server.host, server.cert_mode)
                                               or not sub_system.certificate_valid(old.cert, old.key))
            if server.encrypted and not needs_cert:
                server.cert, server.key = old.cert, old.key
            new_server = old is None or old.cert_mode != server.cert_mode
            config.server = server

        identity = None
        if not self.server_only:
            item = Subscription(text(values, 'name'), text(values, 'token') or subscription.random_token(),
                                values['file'], interval=int(values['interval']))
            if values.get('age'):
                mode = values.get('age_mode')
                if mode == 'keep' and self.item:
                    item.age_recipient, item.age_identity = self.item.age_recipient, self.item.age_identity
                elif mode == 'own':
                    item.age_recipient = text(values, 'age_recipient')
                else:
                    identity, item.age_recipient = agecrypt.generate_identity()
                    item.age_identity = identity
            config.put(item, old_name=self.item.name if self.item else None)
            target = item
        else:
            target = None

        confirmations = []
        if self.show_server and config.server.cert_mode == 'self-signed' and new_server:
            confirmations.append(ConfirmDialog(tr('自签证书的风险'), SELF_SIGNED_RISK, tr('我了解风险, 继续'), danger=True))
        if self.show_server and not config.server.encrypted and (new_server or old.host != config.server.host):
            confirmations.append(http_dialog(config.server.host))
        if target and target.age_recipient and not (self.item and self.item.age_recipient):
            confirmations.append(ConfirmDialog(
                tr('确认客户端支持 age 加密'),
                tr('启用后订阅内容会用 age 加密(ASCII armor 格式), 不支持 age 的客户端会导入失败。\n\n')
                + AGE_HELP + tr('\n\n请确认你使用的客户端支持后再继续。'), tr('已确认, 继续')))

        ports = []
        if self.show_server and values.get('open_firewall'):
            ports = [(config.server.port, config.server.port, 'tcp')] + ([(80, 80, 'tcp')] if needs_cert and config.server.cert_mode in subscription.ACME_MODES else [])

        def proceed():
            self.app.switch_screen(SubscriptionApplyScreen(self.ctx, config, target, needs_cert, identity, ports))
        self.confirm_all(confirmations, proceed)

    def confirm_all(self, dialogs, then):
        if not dialogs:
            then()
            return

        def answered(ok):
            if ok:
                self.confirm_all(dialogs[1:], then)
            else:
                self.notify(tr('已取消, 没有修改任何设置'), severity='warning')
        self.app.push_screen(dialogs[0], answered)


# ============================= 应用与结果 =============================

def plain_warning(server):
    """没有加密时一直显示的提醒"""
    if subscription.is_lan(server.host):
        return tr('▲ 没有加密: 只在信任的局域网里使用, 配置里有全部节点的密码')
    return tr('▲ 没有加密, 而且 {host} 不是局域网地址: 路上的人能看到全部节点的密码。请在服务器设置里换成证书或局域网地址').format(host=server.host)


def result_text(config, item, identity, info):
    """订阅链接、设置和需要留意的事项; info 是防火墙的状态(FirewallInfo)"""
    url = config.url(item)
    parts = [(tr('订阅链接\n'), "bold $heading"), (url + "\n\n", "bold $info")]
    rows = [(tr('名称'), item.name), (tr('提供哪份配置'), client_profiles.stem(item.file)), (tr('更新间隔'), tr('{interval} 小时').format(interval=item.interval)),
            (tr('加密方式'), CERT_LABELS.get(config.server.cert_mode, ''))]
    width = label_width([label for label, _ in rows])
    for label, value in rows:
        parts += [(pad(label, width), "$muted"), (f"{value}\n", "$heading")]
    if config.server.cert_mode == 'self-signed':
        parts.append((tr('\n▲ 自签证书: 客户端下载订阅时需要关闭证书校验\n'), "bold $warn"))
    if not config.server.encrypted:
        parts.append(("\n" + plain_warning(config.server) + "\n", "bold $warn"))
    if item.age_recipient:
        parts += [("\n", None), (tr('\nage 加密  ').strip() + "  ", "bold $heading"), (item.age_recipient + "\n", "$foreground")]
        if identity:
            parts += [(tr('私钥(请妥善保存, 填写到客户端; 也可以在订阅管理页按 k 查看):\n'), "bold $warn"),
                      (identity + "\n", "bold $focus")]
        parts.append((tr('客户端: 环境变量 CLASH_AGE_SECRET_KEY 或 proxy-provider 的 age-secret-key\n'), "$muted"))
    if info.state(config.server.port, 'tcp') != OPEN:
        parts.append(("\n" + tr('✗ {port} 被防火墙拦住了, 设备拿不到配置。回服务端按 4 放行').format(port=f"{config.server.port}/TCP"), "bold $bad"))
    return ink(*[part if part[1] else part[0] for part in parts])


class SubscriptionApplyScreen(MScreen):
    """放行端口 → 准备证书 → 保存订阅配置 → 启动订阅服务器 → 显示订阅链接和二维码"""

    RAIL = 'subscription'
    SUB_TITLE = tr('订阅链接')
    BINDINGS = [
        Binding('escape', 'back', tr('返回')),
        Binding('enter', 'manage', show=False),
        Binding('c', 'copy_url', tr('复制')),
        Binding('k', 'copy_identity', tr('复制 age 私钥'), show=False),
        Binding('l', 'log', tr('日志')),
        Binding('r', 'retry', show=False),
        Binding('e', 'back', show=False),
    ]

    def __init__(self, ctx, config, item, needs_cert, identity=None, ports=()):
        """ports: 要在防火墙放行的端口 [(端口, 协议)]"""
        super().__init__()
        self.sub_title = tr('订阅 · {name}').format(name=item.name) if item else tr('订阅服务器设置')
        self.ports, self.opened = list(ports), []
        self.ctx = ctx
        self.config = config
        self.item = item
        self.needs_cert = needs_cert
        self.identity = identity
        self.running = True
        self.succeeded = False
        self.diagnosis = None

    @property
    def busy(self):
        return self.running

    def compose(self):
        yield header()
        with Horizontal(id='progress-main'):
            with Vertical(id='sub-progress'):
                yield Timeline(tr('正在设置订阅链接…'), [tr('保存订阅配置'), tr('启动订阅服务器')], id='timeline', classes='box')
                with VerticalScroll(id='sub-info-box'):
                    yield Static(id='sub-info')
            yield QRPanel(id='qr', classes='box')
            yield FailurePanel(id='failure', classes='box')
            yield RichLog(id='log', wrap=True, markup=False)
        yield Footer()

    def on_mount(self):
        self.query_one('#log').border_title = tr('详细日志')
        for selector in ('#log', '#failure', '#sub-info-box'):
            self.query_one(selector).display = False
        self.run_apply()

    @work(thread=True, exclusive=True, group='subscription-apply')
    def run_apply(self):
        timeline = self.query_one('#timeline', Timeline)
        reporter = DeployReporter(self.app, self.query_one('#log', RichLog), timeline)
        try:
            self.opened = open_ports(self.ctx, reporter, self.ports, "subscription")
            sub_system.apply(self.config, self.ctx.paths, self.ctx.runner, reporter, certificate=self.needs_cert)
        except MScriptError as e:
            reporter.error(str(e))
            if isinstance(e, CommandError) and e.output:
                reporter.output(e.output)
            blocked = self.needs_cert and self.ctx.firewall.info.state(80, 'tcp') != OPEN and (80, 'tcp') not in self.opened
            diagnosis = diagnose.failed(e, timeline.stage, {'domain': self.config.server.host}, None, self.ctx.probe, blocked)
            self.app.call_from_thread(self.finish, False, diagnosis)
            return
        self.app.call_from_thread(self.finish, True, None)

    def finish(self, ok, diagnosis):
        self.running = False
        self.succeeded = ok
        timeline = self.query_one('#timeline', Timeline)
        self.app.refresh_setup()
        if not ok:
            diagnosis.actions = [('r', tr('再试一次'), '', 'retry'), ('e', tr('返回'), tr('改一下设置再来'), 'back'),
                                 ('c', tr('复制诊断信息'), tr('发给别人帮忙看'), 'copy_url'), ('l', tr('看完整日志'), '', 'log')]
            self.diagnosis = diagnosis
            timeline.finish(False, tr('没有设置成功'))
            self.query_one('#qr').display = False
            panel = self.query_one('#failure', FailurePanel)
            panel.display = True
            panel.show(diagnosis)
            motion.shake(panel)
            return
        if self.item is None:
            steps = [tr('地址变了的话, 客户端要重新添加订阅链接')] + ([] if self.config.server.encrypted else [plain_warning(self.config.server)])
            timeline.finish(True, tr('订阅服务器已更新'), steps, [('enter', tr('订阅管理'), 'manage', True)])
            self.query_one('#qr', QRPanel).explain(self.config.server.base_url)
            return
        port = self.config.server.port
        steps = [tr('在客户端里添加订阅: 扫右边的码, 或按 c 复制链接'),
                 tr('云服务器的安全组要放行 {port}/TCP').format(port=port) if self.config.server.encrypted else
                 tr('设备要和这台服务器在同一个局域网里, 离开之后更新不了订阅'),
                 tr('以后改了「{name}」, 设备会自动更新, 每 {n} 小时一次').format(name=client_profiles.stem(self.item.file), n=self.item.interval)]
        keys = [('c', tr('复制链接'), 'copy_url', True)] + ([('k', tr('复制 age 私钥'), 'copy_identity', False)] if self.item.age_identity else [])
        timeline.finish(True, tr('订阅链接已就绪'), steps, keys + [('enter', tr('订阅管理'), 'manage', False)])
        self.query_one('#qr', QRPanel).show(self.config.url(self.item))
        info = FirewallInfo() if (port, 'tcp') in self.opened else self.ctx.firewall.info
        self.query_one('#sub-info', Static).update(result_text(self.config, self.item, self.identity, info))
        self.query_one('#sub-info-box').border_title = self.item.name
        self.query_one('#sub-info-box').display = True

    def action_copy_url(self):
        if self.succeeded and self.item:
            self.app.copy_to_clipboard(self.config.url(self.item))
            self.notify(tr('已复制订阅链接'))
        elif self.diagnosis:
            self.app.copy_to_clipboard("\n".join([self.diagnosis.title, self.diagnosis.text, self.diagnosis.raw]))
            self.notify(tr('已复制诊断信息'))

    def action_log(self):
        log = self.query_one('#log')
        log.display = not log.display
        self.query_one('#qr').display = not log.display and self.diagnosis is None
        self.query_one('#failure').display = not log.display and self.diagnosis is not None

    def action_retry(self):
        if not self.running and not self.succeeded:
            self.app.switch_screen(SubscriptionApplyScreen(self.ctx, self.config, self.item, self.needs_cert, self.identity, self.ports))

    def action_copy_identity(self):
        if self.succeeded and self.item and self.item.age_identity:
            self.app.copy_to_clipboard(self.item.age_identity)
            self.notify(tr('已复制 age 私钥, 请妥善保存'))

    def action_manage(self):
        """回到订阅列表, 选中刚才的订阅"""
        if not self.succeeded:
            return
        name = self.item.name if self.item else None
        opened = next((screen for screen in self.app.screen_stack if isinstance(screen, SubscriptionScreen)), None)
        if opened is None:
            self.app.switch_screen(SubscriptionScreen(self.ctx, name))
            return
        opened.select = name
        self.app.pop_screen()

    def action_back(self):
        if self.running:
            self.notify(tr('正在设置, 请等待完成'), severity='warning')
            return
        self.app.pop_screen()


# ============================= 管理 =============================

def server_text(config, running, expiry):
    server = config.server
    if server is None:
        return ink((tr('还没有订阅服务器。'), "bold $heading"),
                   (tr('按 a 创建第一个订阅链接: 选择证书方式、设置访问路径, 完成后得到订阅链接和二维码'), "$muted"))
    if running:
        state = (tr('● 运行中'), "bold $ok")
    elif running is None:
        state = (tr('… 检查中'), "bold $muted")
    else:
        state = (tr('○ 未运行'), "bold $bad")
    cert = chip(CERT_LABELS.get(server.cert_mode, server.cert_mode), *(() if server.encrypted else (ORANGE,)))
    parts = [state, (f"   {server.base_url}   ", "bold $heading"), cert]
    if expiry:
        parts.append((tr('   证书到期 {expiry:%Y-%m-%d %H:%M} UTC').format(expiry=expiry), "$muted"))
    if server.cert_mode == 'self-signed':
        parts.append((tr('\n▲ 自签证书: 客户端需要关闭证书校验'), "$warn"))
    if not server.encrypted:
        parts.append(("\n" + plain_warning(server), "$warn" if subscription.is_lan(server.host) else "bold $bad"))
    return ink(*parts)


class SubscriptionScreen(MScreen):
    SECTION = 'subscription'
    SUB_TITLE = tr('订阅链接')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('a', 'add', tr('新建订阅')),
        Binding('e', 'edit', tr('修改')),
        Binding('d', 'delete', tr('删除')),
        Binding('v', 'qr', tr('二维码')),
        Binding('c', 'copy_url', tr('复制链接')),
        Binding('k', 'show_identity', tr('age 私钥'), show=False),
        Binding('s', 'server', tr('服务器设置')),
        Binding('p', 'profile', tr('编辑这份配置')),
        Binding('t', 'restart', tr('重启服务'), show=False),
        Binding('x', 'stop', tr('停止服务'), show=False),
    ]

    def __init__(self, ctx, select=None):
        """select: 打开时选中的订阅名称"""
        super().__init__()
        self.ctx = ctx
        self.config = None
        self.error = None
        self.select = select
        self.names = []             # 列表中各行的订阅名称

    def compose(self):
        yield header()
        yield Static(id='sub-server', classes='panel')
        with Horizontal(classes='compare'):
            yield DataTable(id='subs', cursor_type='row', zebra_stripes=True)
            with Vertical(id='sub-side'):
                yield QRPanel(id='sub-qr', classes='box')
                yield LinkPanel(self.app.clients, id='sub-link', classes='box')
        yield hint_bar()
        yield Footer()

    def on_mount(self):
        self.query_one('#sub-server').border_title = tr('订阅服务器')
        self.query_one('#subs', DataTable).add_columns(tr('名称'), tr('提供哪份配置'), tr('最近更新'), tr('更新间隔'))
        self.load()

    def on_screen_resume(self):
        self.load()

    def load(self):
        table = self.query_one('#subs', DataTable)
        if self.select is None and table.cursor_row < len(self.names):
            self.select = self.names[table.cursor_row]
        table.clear()
        try:
            self.config = load_config(self.ctx)
        except ConfigError as e:
            self.config = None
            self.query_one('#sub-server', Static).update(ink((str(e), "$bad")))
            return
        files = set(subscription.list_exports(self.ctx.paths.config_dir))
        for index, item in enumerate(self.config.subscriptions):
            file_cell = (Text(client_profiles.stem(item.file), style=tone('foreground')) if item.file in files else
                         Text(tr('{file} (文件不存在)').format(file=item.file), style=tone('bad')))
            name = Text(item.name, style=f"bold {tone('heading')}")
            table.add_row(Text.assemble(name, " ", chip_text("age")) if item.age_recipient else name, file_cell, self.last_fetch(item),
                          Text(tr('{interval} 小时').format(interval=item.interval), style=tone('foreground')), key=str(index))
        self.names = [item.name for item in self.config.subscriptions]
        if self.select in self.names:
            table.move_cursor(row=self.names.index(self.select))
        self.select = None
        count = len(self.config.subscriptions)
        self.query_one('#hint', Static).update(
            tr('在客户端里「添加订阅」, 扫右边的码或粘贴链接, 以后设备会自动更新 · t 重启 / x 停止订阅服务器') if count else
            tr('订阅是一个链接: 客户端导入一次, 以后你改了配置它会自动更新。按 a 新建第一个'))
        self.show_qr()
        self.query_one('#sub-server', Static).update(server_text(self.config, None, None))
        self.check_server()

    def last_fetch(self, item):
        """最近一次有设备用这个链接更新"""
        devices = self.app.clients.fetches.get(subscription.mask_path("/" + item.token), {})
        if not devices:
            return Text(tr('还没有设备用过'), style=tone('faint'))
        return Text(f"{relative_time(max(devices.values()))} · {tr('{n} 台设备').format(n=len(devices))}", style=tone('info'))

    @work(thread=True, exclusive=True, group='subscription-status')
    def check_server(self):
        config = self.config
        if config is None or config.server is None:
            return
        running = sub_system.is_running(self.ctx.runner)
        expiry = sub_system.certificate_expiry(config.server.cert)
        self.app.call_from_thread(self.query_one('#sub-server', Static).update, server_text(config, running, expiry))

    def selected(self):
        table = self.query_one('#subs', DataTable)
        if self.config is None or table.row_count == 0:
            self.notify(tr('还没有订阅'), severity='warning')
            return None
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        return self.config.subscriptions[int(row_key.value)]

    @on(DataTable.RowHighlighted, '#subs')
    def show_qr(self):
        """右侧直接显示选中订阅的二维码、地址和设备"""
        table, panel, detail = self.query_one('#subs', DataTable), self.query_one('#sub-qr', QRPanel), self.query_one('#sub-link', LinkPanel)
        if self.config is None or not table.row_count or self.config.server is None:
            panel.explain(tr('建好订阅之后, 这里会显示它的二维码'))
            detail.show(None, '')
            return
        item = self.config.subscriptions[min(table.cursor_row, len(self.config.subscriptions) - 1)]
        panel.explain('')
        panel.show(self.config.url(item), animate=False)
        detail.show(item, self.config.url(item))

    @on(DataTable.RowSelected, '#subs')
    def _row_selected(self):
        self.action_qr()

    def action_add(self):
        open_new_subscription(self.app)

    def action_edit(self):
        item = self.selected()
        if item:
            self.app.push_screen(SubscriptionFormScreen(self.ctx, name=item.name))

    def action_server(self):
        if self.config is None or self.config.server is None:
            self.action_add()
            return
        self.app.push_screen(SubscriptionFormScreen(self.ctx, server_only=True))

    def action_profile(self):
        """去编辑这个链接提供的配置"""
        item = self.selected()
        if item is None:
            return
        if item.file not in [entry.file for entry in self.app.clients.items]:
            self.notify(tr('{file} (文件不存在)').format(file=item.file), severity='warning')
            return
        self.app.clients.file = item.file
        self.app.action_section('nodes')

    def action_qr(self):
        item = self.selected()
        if item:
            self.app.push_screen(QRDialog(tr('订阅 · {name}').format(name=item.name), [self.config.url(item)]))

    def action_copy_url(self):
        item = self.selected()
        if item:
            self.app.copy_to_clipboard(self.config.url(item))
            self.notify(tr('已复制订阅 {name} 的链接').format(name=item.name))

    def action_show_identity(self):
        item = self.selected()
        if not item:
            return
        if not item.age_recipient:
            self.notify(tr('这个订阅没有使用 age 加密'), severity='warning')
            return
        if not item.age_identity:
            self.notify(tr('这个订阅使用你自己提供的公钥, 私钥不在服务器上'), severity='warning')
            return

        def copy(ok):
            if ok:
                self.app.copy_to_clipboard(item.age_identity)
                self.notify(tr('已复制 age 私钥'))
        self.app.push_screen(ConfirmDialog(tr('age 私钥 · {name}').format(name=item.name),
                                           tr('{age_identity}\n\n公钥: {age_recipient}\n\n{AGE_HELP}').format(age_identity=item.age_identity, age_recipient=item.age_recipient, AGE_HELP=AGE_HELP),
                                           tr('复制私钥')), copy)

    def action_delete(self):
        item = self.selected()
        if not item:
            return

        def confirmed(ok):
            if not ok:
                return
            self.config.remove(item.name)
            subscription.save(self.config, config_file(self.ctx))
            self.notify(tr('已删除订阅 {name}, 链接立即失效').format(name=item.name))
            self.load()
        self.app.push_screen(ConfirmDialog(tr('删除订阅'), tr('删除订阅 {name}? 已经导入这个链接的客户端将无法再更新。').format(name=item.name),
                                           tr('删除'), danger=True), confirmed)

    def action_restart(self):
        if self.config is None or self.config.server is None:
            return

        def run():
            ok = sub_system.restart(self.ctx.runner)
            self.app.call_from_thread(self.notify, tr('订阅服务器已重启') if ok else tr('重启失败, 请查看 journalctl -u mscript-sub'),
                                      severity='information' if ok else 'error')
            self.app.call_from_thread(self.check_server)
        self.run_worker(run, thread=True, exclusive=True, group='subscription-restart')

    def action_stop(self):
        if self.config is None or self.config.server is None:
            return

        def confirmed(ok):
            if ok:
                sub_system.stop(self.ctx.runner)
                self.notify(tr('订阅服务器已停止, 按 t 可以重新启动'))
                self.check_server()
        self.app.push_screen(ConfirmDialog(tr('停止订阅服务器'), tr('停止后所有订阅链接都无法访问, 确认停止?'), tr('停止'),
                                           danger=True), confirmed)
