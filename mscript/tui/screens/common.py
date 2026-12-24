"""多个屏幕共用的操作: 返回首页、重启服务、删除节点"""

from __future__ import annotations

from mscript.i18n import tr

from ...core.errors import MScriptError
from ...core.firewall import OPEN
from ...core.forms import Field
from ...system import firewall, service
from ...system.report import NULL_REPORTER
from ..dialogs import ConfirmDialog


def back_to_dashboard(app):
    """弹出屏幕直到首页"""
    while len(app.screen_stack) > 1:
        app.pop_screen()


def firewall_field(ctx, section):
    """防火墙会拦截没有放行的端口时, 表单里多一项「顺便放行端口」: [Field], 不需要时为空"""
    if not ctx.firewall.info.filtering:
        return []
    return [Field('open_firewall', tr('顺便放行端口'), 'bool', default=True, section=section,
                  help=tr('这台服务器的防火墙({kind})正在拦截没有放行的端口。不放行的话, 设备连不上。').format(kind=ctx.firewall.info.kind))]


def open_ports(ctx, reporter, ports, note):
    """作为部署的一步放行端口, 返回新放行的; 没有成功时只提醒, 不影响后面的步骤

    Args:
        ports: [(起始, 结束, 'tcp' / 'udp')]
    """
    if not ports:
        return []
    info = firewall.detect(ctx.runner)
    closed = [port for port in ports if port_state(info, port) != OPEN]
    if not closed:
        return []
    names = port_names(closed)
    reporter.step(tr('放行防火墙端口'))
    try:
        info = firewall.allow(ctx.paths, [(low, high, proto, note) for low, high, proto in closed], ctx.runner, info)
        reporter.success(tr('已放行 {ports}').format(ports=names))
    except MScriptError as error:
        reporter.warn(tr('{ports} 没有放行成功, 之后到「防火墙」里处理: {error}').format(ports=names, error=error))
        info = firewall.detect(ctx.runner)
    return [port for port in closed if port_state(info, port) == OPEN]


def port_state(info, port):
    """(起始, 结束, 协议) 现在能不能从外面访问"""
    low, high, proto = port
    return info.state(low, proto, high)


def close_ports(ctx, ports):
    """撤销 open_ports 放行的端口, 返回没有关上的"""
    failed = []
    for low, high, proto in ports:
        info = firewall.detect(ctx.runner)
        rule = next((rule for rule in info.rules if rule.allow and (rule.low, rule.high) == (low, high) and rule.covers(low, proto)), None)
        try:
            if rule is not None:
                firewall.close(rule, ctx.runner, info, keep=firewall.ssh_ports())
        except MScriptError:
            failed.append((low, high, proto))
    return failed


def port_names(ports):
    """[(起始, 结束, 协议)] → '443/TCP, 20000-30000/UDP'"""
    return ", ".join(f"{low if low == high else f'{low}-{high}'}/{proto.upper()}" for low, high, proto in ports)


def restart_service(screen, ctx, on_done=None):
    """确认后重启 mihomo; on_done 在重启结束后在界面线程中调用"""
    method = ctx.deployment()
    if not method:
        screen.notify(tr('未检测到 mihomo 部署'), severity='warning')
        return

    def run():
        ok = service.restart(method, ctx.runner)
        screen.app.call_from_thread(finished, ok)

    def finished(ok):
        if ok:
            screen.notify(tr('服务重启成功'))
        else:
            screen.notify(tr('服务重启失败, 请查看日志'), severity='error')
        if on_done:
            on_done()

    def confirmed(ok):
        if ok:
            screen.run_worker(run, thread=True, exclusive=True, group='service-restart')

    snapshot = screen.app.hub.snapshot
    count = len(snapshot.connections) if snapshot else 0
    message = tr('现在的 {n} 个连接会断开, 大约 2 秒后恢复。').format(n=count) if count else tr('大约需要 2 秒。')
    screen.app.push_screen(ConfirmDialog(tr('重启 mihomo?'), message, tr('重启')), confirmed)


def delete_node(screen, ctx, name, on_done=None):
    """确认后删除节点(config.yaml 和状态文件), 已部署时重启服务使配置生效

    Args:
        on_done: 删除完成后在界面线程中调用
    """
    def run():
        removed, restarted = ctx.workflow(NULL_REPORTER).remove_node(name)
        screen.app.call_from_thread(finished, removed, restarted)

    def finished(removed, restarted):
        if not removed:
            screen.notify(tr('没有找到节点 {name}').format(name=name), severity='warning')
        elif restarted is False:
            screen.notify(tr('已删除 {name}, 但服务重启失败, 请手动重启 mihomo').format(name=name), severity='warning')
        else:
            screen.notify(tr('已删除 {name}').format(name=name) + (tr(', 服务已重启') if restarted else ""))
        if on_done:
            on_done()

    def confirmed(ok):
        if ok:
            screen.run_worker(run, thread=True, exclusive=True, group='delete-node')

    screen.app.push_screen(ConfirmDialog(
        tr('删除节点'), tr('确认从 config.yaml 中删除节点 {name}?\n证书文件不会删除(可能仍被其它节点使用)。').format(name=name),
        tr('删除'), danger=True), confirmed)
