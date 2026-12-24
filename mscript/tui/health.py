"""体检: 根据配置和运行数据判断每一项是否正常, 不正常时说明影响、常见原因和处理办法

evaluate() 只做判断, 不读取文件也不执行命令; 数据由 read_setup() 和 live.LiveHub 提供。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..core import routing, subscription
from ..core.describe import cert_domain, listener_ports
from ..core.errors import ConfigError
from ..core.firewall import FirewallState
from ..core.ports import main_port
from ..system import firewall
from ..system import subscription as sub_system
from .visual import human_bytes, human_duration

CERT_WARN_DAYS = 14
DISK_WARN = 0.08                    # 剩余空间低于这个比例时提醒
DISK_WARN_BYTES = 1024 ** 3
MEMORY_WARN = 0.92

ORDER = {'bad': 0, 'warn': 1, 'info': 2, 'off': 3, 'ok': 4}


@dataclass
class Check:
    """
    Attributes:
        state: 'ok' 正常 / 'info' 建议 / 'warn' 需要留意 / 'bad' 有问题 / 'off' 还不知道或不适用
        label / value: 清单中的名称和简短结果
        brief: 正常时在首页显示的几个字
        title: 一句话说明发生了什么(不正常时作为横幅标题)
        impact: 对使用者有什么影响
        detail: 常见原因或解释
        actions: 处理办法 [(按键, 说明, 动作)], 动作是首页的 action 名称
    """
    key: str
    state: str
    label: str
    value: str
    title: str = ''
    impact: str = ''
    detail: str = ''
    actions: tuple = ()
    brief: str = ''


@dataclass
class Setup:
    """配置和文件中的信息, 不需要每次读数都更新

    Attributes:
        loaded: 已经读取过; 为 False 时其它内容都还是空的
        certs: 节点名称 → (域名, 到期时间)
        missing: 规则引用了但不存在的出站
        final: 未匹配流量的出站, None 表示直连
        profiles: 客户端配置的概况(client_profiles.ProfileSummary)
        requests: 最近更新过订阅的设备, 见 system.subscription.recent_requests
        firewall: 防火墙的状态和需要放行的端口
    """
    loaded: bool = False
    nodes: list = field(default_factory=list)
    error: Optional[str] = None
    certs: dict = field(default_factory=dict)
    rules: int = 0
    targets: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    final: Optional[str] = None
    subscriptions: int = 0
    sub_server: bool = False
    sub_running: Optional[bool] = None
    sub_expiry: Optional[datetime] = None
    sub_url: str = ''
    sub_plain: bool = False         # 订阅链接没有加密(HTTP)
    sub_lan: bool = False           # 订阅地址是局域网地址
    backups: list = field(default_factory=list)
    config_changed: Optional[datetime] = None
    profiles: list = field(default_factory=list)
    requests: dict = field(default_factory=dict)
    firewall: FirewallState = field(default_factory=FirewallState)


def _modified(path):
    try:
        return datetime.fromtimestamp(Path(path).stat().st_mtime).astimezone()
    except OSError:
        return None


def read_setup(ctx, session):
    """读取节点、证书、规则、订阅和备份(在工作线程中调用)"""
    setup = Setup(loaded=True, config_changed=_modified(ctx.paths.config_file))
    try:
        setup.nodes = ctx.listeners()
    except ConfigError as error:
        setup.error = str(error)
        return setup
    for item in setup.nodes:
        domain = cert_domain(item.listener)
        if domain:
            path = ctx.paths.config_dir / str(item.listener['certificate'])
            setup.certs[item.name] = (domain, sub_system.certificate_expiry(path))
    if session is not None:
        setup.rules = len(session.rules())
        summaries, setup.final = routing.summarize(session)
        setup.targets = summaries
        setup.missing = [item.name for item in summaries if item.kind == 'missing']
        setup.backups = [(path, _modified(path)) for path in session.profile.list_backups()]
    setup.firewall = firewall.read(ctx.paths, setup.nodes, ctx.runner)
    try:
        config = subscription.load(subscription.config_path(ctx.paths.config_dir))
    except ConfigError:
        config = None
    if config is not None:
        setup.subscriptions = len(config.subscriptions)
        if config.server is not None:
            setup.sub_server = True
            setup.sub_running = sub_system.is_running(ctx.runner)
            setup.sub_expiry = sub_system.certificate_expiry(config.server.cert)
            setup.sub_url = config.server.base_url
            setup.sub_plain, setup.sub_lan = not config.server.encrypted, subscription.is_lan(config.server.host)
            setup.requests = sub_system.recent_requests(ctx.runner)
    return setup


def days_left(expiry, now=None):
    now = now or datetime.now(timezone.utc)
    return (expiry - now).days if expiry else None


def port_state(item, running, ports):
    """节点的端口: True 在监听 / False 没有监听 / None 不知道"""
    if not running or ports is None:
        return None
    port = main_port(item.listener)
    return None if port is None else port in ports


def _service(setup, hub):
    reading = hub.reading
    if reading is None:
        return Check('service', 'off', tr('服务'), tr('读取中'))
    if not reading.method:
        if setup.nodes:
            return Check('service', 'warn', tr('服务'), tr('未部署'), tr('配置里有节点, 但没有找到 mihomo 服务'),
                         tr('节点现在用不了'), tr('可能是手动删过服务。重新部署任意一个节点就会自动装好'),
                         (('n', tr('部署节点'), 'deploy'),))
        return Check('service', 'off', tr('服务'), tr('未部署'))
    if not reading.running:
        cause = next((event for event in hub.events() if event.level == 'bad'), None)
        return Check('service', 'bad', tr('服务'), tr('已停止'), tr('mihomo 没有在运行'), tr('所有节点现在都连不上'),
                     tr('最近的报错: {title}').format(title=cause.title) if cause
                     else tr('可能是配置写错、端口被占用, 或者被手动停止了'),
                     (('t', tr('重启服务'), 'restart'), ('l', tr('看日志'), 'logs')))
    uptime = human_duration(reading.process.uptime) if reading.process else tr('运行中')
    return Check('service', 'ok', tr('服务'), uptime, tr('mihomo 正在运行'), brief=tr('运行了 {time}').format(time=uptime))


def _ports(setup, hub):
    reading = hub.reading
    states = {item.name: port_state(item, hub.running, reading.ports if reading else None) for item in setup.nodes}
    silent = [item for item in setup.nodes if states[item.name] is False]
    if not setup.nodes or not hub.running or all(state is None for state in states.values()):
        return Check('ports', 'off', tr('端口'), "—")
    total = len(setup.nodes)
    if not silent:
        return Check('ports', 'ok', tr('端口'), f"{total}/{total}", tr('{n} 个节点都在监听').format(n=total),
                     brief=tr('{n} 个端口在监听').format(n=total))
    first = silent[0]
    cause = next((event for event in hub.events() if event.query == first.name), None)
    title = tr('{name} 没有在监听 {port} 端口').format(name=first.name, port=first.listener.get('port'))
    if len(silent) > 1:
        title = tr('{n} 个节点没有在监听端口: {names}').format(n=len(silent), names=", ".join(item.name for item in silent[:3]))
    return Check('ports', 'bad', tr('端口'), f"{total - len(silent)}/{total}", title, tr('别人现在连不上这个节点'),
                 (tr('{reason}。{advice}').format(reason=cause.title, advice=cause.advice) if cause.advice else cause.title) if cause
                 else tr('最常见的原因: 端口被别的程序占用, 或者证书文件读不到'),
                 (('f', tr('查原因'), 'checkup'), ('t', tr('重启服务'), 'restart'), ('l', tr('看日志'), 'logs')))


def _firewall(setup, hub):
    """用到的端口有没有被防火墙拦住, 管理端口有没有暴露在外"""
    state = setup.firewall
    if not state.loaded:
        return None
    if state.exposed:
        item = state.exposed[0]
        return Check('firewall', 'bad', tr('防火墙'), tr('端口暴露'), tr('{port} 是内部端口, 现在外面能访问到').format(port=item.port),
                     tr('别人能看到你的连接, 甚至改掉配置') if item.purpose == 'controller' else tr('别人能拿它上网或攻击其它网站'),
                     tr('在「防火墙」里选中它, 按 Enter 让外面访问不到'), (('4', tr('去处理'), 'firewall'),))
    if not state.info.filtering:
        return Check('firewall', 'off', tr('防火墙'), tr('没有开启'), tr('这台服务器没有拦截端口'))
    blocked = [item.need for item in state.blocked]
    if blocked:
        nodes = [need.name for need in blocked if need.purpose == 'node']
        title = tr('防火墙拦住了 {ports}').format(ports=", ".join(need.text for need in blocked[:3]))
        impact = tr('设备连不上 {names}').format(names=", ".join(dict.fromkeys(nodes))) if nodes else \
            tr('设备更新不了订阅') if any(need.purpose == 'subscription' for need in blocked) else tr('证书到期后续不上')
        return Check('firewall', 'bad' if nodes else 'warn', tr('防火墙'), tr('{n} 个没放行').format(n=len(blocked)), title, impact,
                     tr('在「防火墙」里按 a 可以一次全部放行'), (('4', tr('去放行'), 'firewall'),))
    return Check('firewall', 'ok', tr('防火墙'), tr('都放行了'), tr('用到的 {n} 个端口都放行了').format(n=len(state.ports)), brief=tr('防火墙已放行'))


def _profiles(setup):
    """客户端配置里的节点跟不上服务器, 用它的设备可能连不上"""
    old = [item for item in setup.profiles if item.outdated]
    if not old:
        return None
    return Check('profiles', 'warn', tr('客户端'), tr('{n} 份过时').format(n=len(old)),
                 tr('客户端配置 {names} 里的节点过时了').format(names=", ".join(item.name for item in old[:3])),
                 tr('用它的设备可能连不上'), tr('服务器上的节点改过或删掉了, 同步一下就好'), (('0', tr('去同步'), 'profiles'),))


def _config(setup):
    if setup.error:
        return Check('config', 'bad', tr('配置'), tr('有错误'), tr('config.yaml 读不出来'), tr('改不了配置, 服务重启后也会启动失败'),
                     setup.error, (('u', tr('恢复备份'), 'backups'),))
    if setup.missing:
        return Check('config', 'bad', tr('配置'), tr('有错误'),
                     tr('有规则指向不存在的去向: {names}').format(names=", ".join(setup.missing[:3])),
                     tr('下次应用修改时会校验失败'), tr('可能是删掉或改名了代理组, 规则还留着旧名字'),
                     (('3', tr('去分流里改'), 'overview'),))
    return Check('config', 'ok', tr('配置'), tr('{n} 条规则').format(n=setup.rules), tr('配置能正常读取'), brief=tr('配置正常'))


def _certificates(setup):
    known = [(days_left(expiry), name, domain) for name, (domain, expiry) in setup.certs.items() if expiry]
    unreadable = [name for name, (_, expiry) in setup.certs.items() if expiry is None]
    if not setup.certs:
        return Check('certs', 'off', tr('证书'), tr('不需要'), tr('现在的节点都不用证书'))
    if unreadable:
        return Check('certs', 'bad', tr('证书'), tr('读不到'), tr('{name} 的证书文件读不到').format(name=unreadable[0]),
                     tr('这个节点会启动失败'), tr('证书文件可能被移动或删除了, 重新部署这个节点会重新申请'),
                     (('↵', tr('看这个节点'), 'detail'),))
    days, name, domain = min(known)
    value = tr('{n} 天').format(n=max(days, 0))
    if days < 0:
        return Check('certs', 'bad', tr('证书'), tr('已过期'), tr('{domain} 的证书已经过期').format(domain=domain),
                     tr('{name} 现在连不上').format(name=name), tr('自动续期没有生效。常见原因: 80 端口被占用, 或域名不再指向本机'),
                     (('↵', tr('看续期命令'), 'detail'),))
    if days <= CERT_WARN_DAYS:
        return Check('certs', 'warn', tr('证书'), value, tr('{domain} 的证书还有 {n} 天到期').format(domain=domain, n=days),
                     tr('到期后 {name} 会连不上').format(name=name), tr('正常情况会自动续期, 到这个时候还没续上, 建议手动续一次'),
                     (('↵', tr('看续期命令'), 'detail'),))
    return Check('certs', 'ok', tr('证书'), value, tr('最早到期的是 {domain}, 还有 {n} 天').format(domain=domain, n=days),
                 brief=tr('证书还有 {n} 天').format(n=days))


def _live(setup, hub):
    if not hub.running:
        return Check('live', 'off', tr('实时数据'), "—")
    if hub.state == 'ok':
        return Check('live', 'ok', tr('实时数据'), tr('已开启'), tr('能看到每个节点和去向的实时流量'), brief=tr('实时数据'))
    if hub.state == 'down':
        return Check('live', 'warn', tr('实时数据'), tr('连不上'), tr('开启了实时数据, 但 mihomo 没有回应'),
                     tr('看不到流量去向和连接'), tr('外部控制器的地址或密钥可能改过; 重启服务后会用新的配置'),
                     (('t', tr('重启服务'), 'restart'),))
    return Check('live', 'info', tr('实时数据'), tr('未开启'), tr('开启实时数据, 就能看到每个节点的流量去了哪、谁在用'),
                 detail=tr('会打开 mihomo 的外部控制器, 只监听本机, 外面访问不到'),
                 actions=(('e', tr('一键开启'), 'enable_live'),))


def _outbounds(setup, hub):
    """规则正在使用的代理组, 当前选择的成员测速失败"""
    failed = []
    for target in setup.targets:
        state = hub.proxies.get(target.name)
        if state and state.now:
            member = hub.proxies.get(state.now)
            if member is not None and member.delay == 0:
                failed.append((target.name, state.now))
    if not hub.proxies:
        return None
    if failed:
        group, member = failed[0]
        return Check('outbounds', 'warn', tr('去向'), tr('{n} 个异常').format(n=len(failed)),
                     tr('{group} 现在用的 {member} 测速失败').format(group=group, member=member),
                     tr('走这条线的网站可能打不开'), tr('那台服务器可能停了或线路断了, 可以换一个成员'),
                     (('3', tr('去分流里看'), 'overview'),))
    used = [target for target in setup.targets if target.name in hub.proxies]
    return Check('outbounds', 'ok', tr('去向'), tr('{n} 个可用').format(n=len(used)), tr('规则用到的去向都能连通'),
                 brief=tr('线路通畅'))


def _errors(hub):
    problems = hub.problems()
    if not hub.running:
        return None
    if not problems:
        return Check('errors', 'ok', tr('报错'), tr('没有'), tr('最近 10 分钟没有报错'), brief=tr('没有报错'))
    total = sum(event.count for event in problems)
    first = problems[0]
    return Check('errors', 'warn', tr('报错'), tr('{n} 条').format(n=total), first.title, '', first.advice,
                 (('l', tr('看日志'), 'logs'),))


def _resources(hub):
    reading = hub.reading
    if reading is None or reading.system is None:
        return Check('resources', 'off', tr('资源'), "—")
    host, system = reading.host, reading.system
    if host.disk_total and (host.disk_free < DISK_WARN_BYTES or host.disk_free / host.disk_total < DISK_WARN):
        return Check('resources', 'warn', tr('资源'), tr('磁盘快满'),
                     tr('磁盘只剩 {free}').format(free=human_bytes(host.disk_free)), tr('写满后配置和日志都存不下来'),
                     tr('常见的大头是系统日志: journalctl --vacuum-size=200M 可以清理'))
    if system.mem_fraction > MEMORY_WARN:
        return Check('resources', 'warn', tr('资源'), tr('内存紧张'),
                     tr('内存已经用了 {n}%').format(n=round(system.mem_fraction * 100)), tr('mihomo 可能被系统强制结束'),
                     tr('看看有没有别的程序占用太多内存'))
    if system.load1 > system.cpus * 1.5:
        return Check('resources', 'warn', tr('资源'), tr('负载偏高'),
                     tr('服务器很忙, 负载 {load:.1f}(共 {cpus} 核)').format(load=system.load1, cpus=system.cpus),
                     tr('网速可能会变慢'), tr('可以在「服务」里看是不是 mihomo 占用的'))
    return Check('resources', 'ok', tr('资源'), tr('充足'), tr('CPU、内存和磁盘都够用'), brief=tr('资源充足'))


def _draft(draft):
    if not draft:
        return None
    added, removed = draft
    return Check('draft', 'warn', tr('草稿'), f"+{added} -{removed}", tr('有修改还没有应用'), tr('mihomo 现在用的还是旧配置'),
                 tr('草稿共改了 +{added} -{removed} 行').format(added=added, removed=removed),
                 (('a', tr('预览并应用'), 'apply'),))


def _subscriptions(setup):
    if not setup.subscriptions:
        if not setup.nodes:
            return None
        return Check('subscription', 'info', tr('订阅'), tr('没有'), tr('建一个订阅链接, 以后改了配置, 客户端会自动更新'),
                     detail=tr('不用再一台一台设备重新导入'), actions=(('b', tr('去创建'), 'subscription'),))
    value = tr('{n} 个').format(n=setup.subscriptions)
    if setup.sub_running is False:
        return Check('subscription', 'warn', tr('订阅'), tr('已停止'), tr('订阅服务器没有在运行'),
                     tr('客户端更新不了订阅, 已经导入的节点不受影响'), tr('在「订阅」里按 t 可以重启它'),
                     (('b', tr('去看看'), 'subscription'),))
    days = days_left(setup.sub_expiry)
    if days is not None and days < 1:
        return Check('subscription', 'warn', tr('订阅'), tr('证书过期'), tr('订阅链接的证书已经过期'), tr('客户端更新订阅会失败'),
                     tr('在「订阅」的服务器设置里重新保存一次会重新申请'), (('b', tr('去看看'), 'subscription'),))
    if setup.sub_plain and not setup.sub_lan:
        return Check('subscription', 'warn', tr('订阅'), tr('没有加密'), tr('订阅链接没有加密, 用的又不是局域网地址'), tr('路上的人能看到全部节点的密码'),
                     tr('在「订阅」里按 s, 换成证书或这台服务器的局域网地址'), (('b', tr('去看看'), 'subscription'),))
    usable = tr('{n} 个订阅链接可以使用').format(n=setup.subscriptions) + (tr(' (没有加密, 只在信任的局域网里用)') if setup.sub_plain else '')
    return Check('subscription', 'ok', tr('订阅'), value, usable,
                 brief=tr('{n} 个订阅').format(n=setup.subscriptions))


def evaluate(setup, hub, draft=None):
    """所有检查项, 固定顺序(不适用的不包含); 数据还没有读完时为空"""
    if not setup.loaded or hub.reading is None:
        return []
    checks = [_service(setup, hub), _ports(setup, hub), _firewall(setup, hub), _config(setup), _certificates(setup), _outbounds(setup, hub),
              _errors(hub), _resources(hub), _live(setup, hub), _subscriptions(setup), _profiles(setup), _draft(draft)]
    return [check for check in checks if check is not None]


def worst(checks):
    """最需要处理的一项; 都正常时返回 None"""
    urgent = [check for check in checks if check.state in ('bad', 'warn')]
    return min(urgent, key=lambda check: ORDER[check.state]) if urgent else None


def suggestion(checks):
    """第一条建议, 没有时返回 None"""
    return next((check for check in checks if check.state == 'info'), None)


def report(checks, setup, hub):
    """诊断信息的文本: 每一项的结果、节点和最近的报错(不含密码和密钥), 便于发给别人帮忙看"""
    symbols = {'ok': "[ok]", 'info': "[--]", 'off': "[--]", 'warn': "[!!]", 'bad': "[XX]"}
    rows = [f"MScript {datetime.now():%Y-%m-%d %H:%M}"]
    for check in checks:
        rows.append(f"{symbols[check.state]} {check.label}: {check.value}" + (f" - {check.title}" if check.title else ''))
    for item in setup.nodes:
        rows.append(f"     {item.name}  {item.label}  {listener_ports(item.listener)}")
    for event in hub.problems()[:8]:
        rows.append(f"     {event.moment:%H:%M:%S} x{event.count} {event.title}")
    return "\n".join(rows)
