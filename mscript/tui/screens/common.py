"""多个屏幕共用的操作: 返回首页、删除节点"""

from __future__ import annotations

from mscript.i18n import tr

from ...system.report import NULL_REPORTER
from ..dialogs import ConfirmDialog


def back_to_dashboard(app):
    """弹出屏幕直到首页"""
    while len(app.screen_stack) > 1:
        app.pop_screen()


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
