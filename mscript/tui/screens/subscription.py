"""订阅链接: 创建、修改、管理订阅, 订阅服务器设置; 完成后显示订阅链接和二维码"""

from __future__ import annotations

from mscript.i18n import tr

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Footer, ProgressBar, RichLog, Static

from ...core import agecrypt, hints, subscription, validators
from ...core.errors import CommandError, ConfigError, MScriptError
from ...core.forms import Field, FormContext, text
from ...core.ports import find_port_conflict
from ...core.subscription import CERT_LABELS, CERT_MODES, ServerConfig, Subscription
from ...system import subscription as sub_system
from ..cards import StepList
from ..dialogs import ConfirmDialog, QRDialog
from ..reporter import LogReporter
from .. import motion
from ..base import MScreen
from ..components import Celebration, hint_bar
from ..theme import tone
from ..visual import TAG_COLORS, chip, chip_text, ink, label_width, pad
from ..widgets import header, qr_text
from .editors import FormScreen

AGE_HELP = (tr('mihomo 内核 v1.19.27 起支持 age 加密(ASCII armor 格式): 主配置用环境变量 CLASH_AGE_SECRET_KEY 或启动参数 -age-secret-key, proxy-provider 用 age-secret-key 字段。图形客户端是否支持请先自行确认'))
SELF_SIGNED_RISK = (
    tr('自签证书不是受信任的机构签发的, 选择它意味着:\n\n  • 客户端下载订阅时必须关闭证书校验(如客户端支持, 例如「跳过证书验证」「允许不安全的证书」);\n    很多客户端下载订阅时不能关闭校验, 会直接下载失败\n  • 关闭校验后, 网络中的中间人可以伪装成订阅服务器, 窃取或篡改订阅内容\n    (订阅里有全部节点的密码和密钥)\n  • 只建议在没有域名、也无法申请 IP 证书时临时使用; 可以配合 age 加密降低泄露风险\n\n确认已了解以上风险, 并会在客户端中明确关闭证书校验?'))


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
    """新建订阅; 还没有客户端配置文件时先去生成"""
    ctx = app.ctx
    if not subscription.list_exports(ctx.paths.config_dir):
        app.notify(tr('还没有客户端配置文件, 先生成一个(保存后会继续创建订阅)'))
        from .export import ClientExportScreen
        app.push_screen(ClientExportScreen(ctx, then_subscribe=True))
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
        if value == 80 and values.get('cert_mode') != 'self-signed':
            return tr('80 端口用于申请证书(HTTP-01 验证), 请换一个端口')
        conflict = find_port_conflict(value, ('tcp',), [dict(l.listener) for l in listeners])
        if conflict:
            return tr('端口 {value}/TCP 已被节点 {v0} 使用').format(value=value, v0=conflict.get('name'))
        if value in used:
            return tr('端口 {value} 已被本机其它程序占用').format(value=value)
        return None

    acme = lambda v: v.get('cert_mode') != 'self-signed'
    default_port = current_port or (subscription.DEFAULT_PORT if subscription.DEFAULT_PORT not in used else 9443)
    return [
        Field('cert_mode', tr('证书'), 'select', default=server.cert_mode if server else 'domain', choices=CERT_MODES,
              section=tr('订阅服务器(HTTPS)')),
        Field('host', tr('订阅地址(域名或 IP)'), default=(server.host if server else guess_host(ctx)), required=True,
              section=tr('订阅服务器(HTTPS)'),
              check=lambda value, v, c: subscription.host_error(value, v.get('cert_mode')),
              help=tr('域名证书填写已解析到本机的域名; IP 证书和自签证书填写服务器公网 IP')),
        Field('email', tr('邮箱(申请证书用)'), default=server.email if server else '', required=True,
              section=tr('订阅服务器(HTTPS)'), visible=acme, check=lambda value, v, c: validators.email_error(value)),
        Field('port', tr('端口'), 'int', default=default_port, section=tr('订阅服务器(HTTPS)'), check=port_check,
              help=tr('订阅服务器监听的 TCP 端口; 申请证书时还需要临时使用 80 端口')),
    ]


def subscription_fields(config, item, config_dir, file=None):
    files = [(name, name) for name in subscription.list_exports(config_dir)]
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
        Field('file', tr('客户端配置文件'), 'select', default=file or (item.file if item else None), choices=files,
              section=tr('订阅'), help=tr('exports 目录下的文件; 重新生成同名文件后订阅自动更新')),
        Field('token', tr('访问路径(Token)'), default=item.token if item else '', section=tr('订阅'),
              placeholder=tr('留空自动生成随机路径'), check=token_check,
              help=tr('订阅链接为 https://地址:端口/<访问路径>, 知道链接的人都能下载订阅, 请勿泄露')),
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
            description = (tr('用 HTTPS 提供客户端配置的下载链接, 客户端填写链接即可导入和自动更新。')
                           if show_server else tr('订阅服务器: {base_url} ({v0})').format(base_url=config.server.base_url, v0=CERT_LABELS.get(config.server.cert_mode, '')))
        super().__init__(title, fields, {}, description=description, form_ctx=FormContext())
        self.ctx = ctx
        self.config = config
        self.item = item
        self.server_only = server_only
        self.show_server = show_server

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
            needs_cert = (old is None or (old.host, old.cert_mode) != (server.host, server.cert_mode)
                          or not sub_system.certificate_valid(old.cert, old.key))
            if not needs_cert:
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
        if target and target.age_recipient and not (self.item and self.item.age_recipient):
            confirmations.append(ConfirmDialog(
                tr('确认客户端支持 age 加密'),
                tr('启用后订阅内容会用 age 加密(ASCII armor 格式), 不支持 age 的客户端会导入失败。\n\n')
                + AGE_HELP + tr('\n\n请确认你使用的客户端支持后再继续。'), tr('已确认, 继续')))

        def proceed():
            self.app.switch_screen(SubscriptionApplyScreen(self.ctx, config, target, needs_cert, identity))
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

def result_text(config, item, identity):
    url = config.url(item)
    parts = [(tr('订阅链接\n'), "bold $heading"), (url + "\n\n", "bold $info")]
    rows = [(tr('名称'), item.name), (tr('客户端配置'), item.file), (tr('更新间隔'), tr('{interval} 小时').format(interval=item.interval)),
            (tr('证书'), CERT_LABELS.get(config.server.cert_mode, ''))]
    width = label_width([label for label, _ in rows])
    for label, value in rows:
        parts += [(pad(label, width), "$muted"), (f"{value}\n", "$heading")]
    if config.server.cert_mode == 'self-signed':
        parts.append((tr('\n⚠ 自签证书: 客户端下载订阅时需要关闭证书校验\n'), "bold $warn"))
    if item.age_recipient:
        parts += [("\n", None), (tr('\nage 加密  ').strip() + "  ", "bold $heading"), (item.age_recipient + "\n", "$foreground")]
        if identity:
            parts += [(tr('私钥(请妥善保存, 填写到客户端; 也可以在订阅管理页按 k 查看):\n'), "bold $warn"),
                      (identity + "\n", "bold $signal")]
        parts.append((tr('客户端: 环境变量 CLASH_AGE_SECRET_KEY 或 proxy-provider 的 age-secret-key\n'), "$muted"))
    port = config.server.port
    parts.append((tr('\n防火墙需要放行 TCP {port}:\n').format(port=port), "bold $heading"))
    for system, commands in hints.firewall_commands(port, ('tcp',)).items():
        parts.append((f"  {system}: {'; '.join(commands)}\n", "$muted"))
    return ink(*[part if part[1] else part[0] for part in parts])


class SubscriptionApplyScreen(MScreen):
    """准备证书 → 保存订阅配置 → 启动订阅服务器 → 显示订阅链接和二维码"""

    SUB_TITLE = tr('订阅链接')
    BINDINGS = [
        Binding('escape', 'back', tr('返回')),
        Binding('c', 'copy_url', tr('复制链接')),
        Binding('k', 'copy_identity', tr('复制 age 私钥')),
    ]

    def __init__(self, ctx, config, item, needs_cert, identity=None):
        super().__init__()
        self.ctx = ctx
        self.config = config
        self.item = item
        self.needs_cert = needs_cert
        self.identity = identity
        self.running = True
        self.succeeded = False

    def compose(self):
        yield header()
        yield Static(ink((tr('正在设置订阅链接…'), "bold $heading")), id='state', classes='panel')
        with Horizontal(id='progress-main'):
            with Vertical(id='steps-box'):
                yield StepList(id='steps')
                yield ProgressBar(id='download', show_eta=False)
            yield RichLog(id='log', wrap=True, markup=False)
        with Horizontal(id='sub-result'):
            with VerticalScroll(id='sub-qr-box'):
                yield Static(id='sub-qr', classes='qr')
            with VerticalScroll(id='sub-info-box'):
                yield Static(id='sub-info')
        with Horizontal(classes='buttons'):
            yield Button(tr('复制链接 (c)'), variant='primary', id='copy-url', disabled=True)
            yield Button(tr('复制 age 私钥 (k)'), id='copy-identity', disabled=True)
            yield Button(tr('订阅管理'), id='manage', disabled=True)
        yield Footer()

    def on_mount(self):
        self.query_one('#steps-box').border_title = tr('步骤')
        self.query_one('#log').border_title = tr('详细日志')
        self.query_one('#download').display = False
        self.query_one('#sub-result').display = False
        self.run_apply()

    @work(thread=True, exclusive=True, group='subscription-apply')
    def run_apply(self):
        reporter = LogReporter(self.app, self.query_one('#log', RichLog), steps=self.query_one('#steps', StepList),
                               bar=self.query_one('#download', ProgressBar))
        try:
            sub_system.apply(self.config, self.ctx.paths, self.ctx.runner, reporter, certificate=self.needs_cert)
        except MScriptError as e:
            reporter.error(str(e))
            if isinstance(e, CommandError) and e.output:
                reporter.output(e.output)
            self.app.call_from_thread(self.finish, False, str(e))
            return
        self.app.call_from_thread(self.finish, True, None)

    def finish(self, ok, error):
        self.running = False
        self.succeeded = ok
        self.query_one('#steps', StepList).finish(ok)
        self.query_one('#manage', Button).disabled = False
        state = self.query_one('#state', Static)
        if not ok:
            state.update(ink((tr('✗ 设置失败: '), "bold $bad"), (error or '', "$bad"),
                             (tr('\n按 Esc 返回修改'), "$muted")))
            state.set_class(True, '-failed')
            motion.shake(state)
            return
        state.set_class(True, '-success')
        if self.item is None:
            state.update(ink((tr('✓ 订阅服务器已更新: '), "bold $ok"), (self.config.server.base_url, "$heading")))
            return
        state.update(ink((tr('✓ 订阅链接已就绪'), "bold $ok"),
                         (tr('  在客户端中添加订阅(URL)即可导入, 也可以用手机扫码'), "$muted")))
        motion.flash(state, "$ok", level='full')
        self.mount(Celebration(), after=state)
        self.query_one('#progress-main').display = False
        self.query_one('#sub-result').display = True
        url = self.config.url(self.item)
        self.query_one('#sub-qr', Static).update(qr_text(url))
        self.query_one('#sub-info', Static).update(result_text(self.config, self.item, self.identity))
        self.query_one('#sub-qr-box').border_title = tr('扫码导入')
        self.query_one('#sub-info-box').border_title = self.item.name
        self.query_one('#copy-url', Button).disabled = False
        self.query_one('#copy-identity', Button).disabled = not self.item.age_identity

    @on(Button.Pressed, '#copy-url')
    def action_copy_url(self):
        if self.succeeded and self.item:
            self.app.copy_to_clipboard(self.config.url(self.item))
            self.notify(tr('已复制订阅链接'))

    @on(Button.Pressed, '#copy-identity')
    def action_copy_identity(self):
        if self.succeeded and self.item and self.item.age_identity:
            self.app.copy_to_clipboard(self.item.age_identity)
            self.notify(tr('已复制 age 私钥, 请妥善保存'))

    @on(Button.Pressed, '#manage')
    def _manage(self):
        self.app.switch_screen(SubscriptionScreen(self.ctx))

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
    cert = chip(CERT_LABELS.get(server.cert_mode, server.cert_mode),
                TAG_COLORS['cert'] if server.cert_mode == 'self-signed' else TAG_COLORS['reality'])
    parts = [state, (f"   {server.base_url}   ", "bold $heading"), cert]
    if expiry:
        parts.append((tr('   证书到期 {expiry:%Y-%m-%d %H:%M} UTC').format(expiry=expiry), "$muted"))
    if server.cert_mode == 'self-signed':
        parts.append((tr('\n⚠ 自签证书: 客户端需要关闭证书校验'), "$warn"))
    return ink(*parts)


class SubscriptionScreen(MScreen):
    SUB_TITLE = tr('订阅链接')
    BINDINGS = [
        Binding('escape', 'app.pop_screen', tr('返回')),
        Binding('a', 'add', tr('新建订阅')),
        Binding('e', 'edit', tr('修改')),
        Binding('d', 'delete', tr('删除')),
        Binding('v', 'qr', tr('二维码')),
        Binding('c', 'copy_url', tr('复制链接')),
        Binding('k', 'show_identity', tr('age 私钥')),
        Binding('s', 'server', tr('服务器设置')),
        Binding('g', 'generate', tr('生成客户端配置')),
        Binding('t', 'restart', tr('重启服务'), show=False),
        Binding('x', 'stop', tr('停止服务'), show=False),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.config = None
        self.error = None

    def compose(self):
        yield header()
        yield Static(id='sub-server', classes='panel')
        yield DataTable(id='subs', cursor_type='row', zebra_stripes=True)
        yield hint_bar()
        with Horizontal(classes='buttons'):
            yield Button(tr('✚ 新建订阅'), variant='primary', id='btn-add')
            yield Button(tr('二维码'), id='btn-qr')
            yield Button(tr('复制链接'), id='btn-copy_url')
            yield Button(tr('服务器设置'), id='btn-server')
            yield Button(tr('生成客户端配置'), id='btn-generate')
        yield Footer()

    def on_mount(self):
        self.query_one('#sub-server').border_title = tr('订阅服务器')
        self.query_one('#subs', DataTable).add_columns(tr('名称'), tr('客户端配置'), tr('加密'), tr('更新间隔'), tr('订阅链接'))
        self.load()

    def on_screen_resume(self):
        self.load()

    @on(Button.Pressed, '.buttons Button')
    def _button(self, event):
        getattr(self, f"action_{event.button.id.removeprefix('btn-')}")()

    def load(self):
        table = self.query_one('#subs', DataTable)
        table.clear()
        try:
            self.config = load_config(self.ctx)
        except ConfigError as e:
            self.config = None
            self.query_one('#sub-server', Static).update(ink((str(e), "$bad")))
            return
        files = set(subscription.list_exports(self.ctx.paths.config_dir))
        for index, item in enumerate(self.config.subscriptions):
            url = self.config.url(item)
            masked = url.rsplit('/', 1)[0] + "/" + item.token[:4] + "…"
            file_cell = (Text(item.file, style=tone('foreground')) if item.file in files else
                         Text(tr('{file} (文件不存在)').format(file=item.file), style=tone('bad')))
            table.add_row(Text(item.name, style=f"bold {tone('heading')}"), file_cell,
                          chip_text("age", TAG_COLORS['feature']) if item.age_recipient else Text("—", style=tone('faint')),
                          Text(tr('{interval} 小时').format(interval=item.interval), style=tone('foreground')),
                          Text(masked, style=tone('info')), key=str(index))
        count = len(self.config.subscriptions)
        self.query_one('#hint', Static).update(
            tr('共 {count} 个订阅 · a 新建 · e 修改 · v 二维码 · c 复制链接 · k 查看 age 私钥 · s 服务器设置 · t 重启 / x 停止订阅服务器').format(count=count) if count else tr('还没有订阅, 按 a 新建'))
        self.query_one('#sub-server', Static).update(server_text(self.config, None, None))
        self.check_server()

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

    def action_generate(self):
        from .export import ClientExportScreen
        self.app.push_screen(ClientExportScreen(self.ctx))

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
