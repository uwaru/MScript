"""首页: 服务状态和已部署的节点"""

from __future__ import annotations

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Header, Static

from ...core.describe import listener_ports, listener_security
from ...core.errors import ConfigError
from .common import delete_node

METHOD_NAMES = {'systemd': 'systemd', 'docker': 'Docker'}


def status_text(method, running, version, config_file):
    text = Text()
    text.append("部署方式 ", style='bold')
    text.append(METHOD_NAMES.get(method, "未部署"))
    text.append("   状态 ", style='bold')
    if not method:
        text.append("—")
    elif running:
        text.append("● 运行中", style='green')
    else:
        text.append("○ 未运行", style='red')
    text.append("   mihomo ", style='bold')
    text.append(version or "未安装")
    text.append("\n配置文件 ", style='bold')
    text.append(str(config_file))
    return text


class DashboardScreen(Screen):
    BINDINGS = [
        Binding('n', 'deploy', '部署节点'),
        Binding('d', 'delete', '删除节点'),
        Binding('m', 'modules', '配置模块'),
        Binding('s', 'service', '服务管理'),
        Binding('l', 'logs', '日志'),
        Binding('r', 'refresh', '刷新'),
        Binding('q', 'app.quit', '退出'),
    ]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def compose(self):
        yield Header()
        yield Static(id='status', classes='panel')
        yield DataTable(id='nodes', cursor_type='row', zebra_stripes=True)
        yield Static(id='hint', classes='hint')
        yield Footer()

    def on_mount(self):
        self.query_one('#nodes', DataTable).add_columns("名称", "协议", "端口", "安全层 / 伪装", "客户端配置")
        self.action_refresh()

    def on_screen_resume(self):
        self.action_refresh()

    # ============================= 数据 =============================

    def action_refresh(self):
        self.load_nodes()
        self.load_status()

    def load_nodes(self):
        table = self.query_one('#nodes', DataTable)
        hint = self.query_one('#hint', Static)
        table.clear()
        try:
            items = self.ctx.listeners()
        except ConfigError as e:
            hint.update(Text(f"无法读取 config.yaml: {e}", style='red'))
            return
        for item in items:
            table.add_row(item.name, item.label, listener_ports(item.listener), listener_security(item.listener),
                          "已保存" if item.client else "—", key=item.name)
        if items:
            hint.update("↑↓ 选择节点, Enter 查看详情(客户端配置、分享链接、二维码) · "
                        "m 配置分流、出站、DNS 等模块")
        else:
            hint.update("尚未部署任何节点, 按 n 部署 · m 配置分流、出站、DNS 等模块")

    @work(thread=True, exclusive=True, group='dashboard-status')
    def load_status(self):
        method, running, version = self.ctx.service_info()
        text = status_text(method, running, version, self.ctx.paths.config_file)
        self.app.call_from_thread(self.query_one('#status', Static).update, text)

    def selected_name(self):
        table = self.query_one('#nodes', DataTable)
        if table.row_count == 0:
            return None
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        return row_key.value

    # ============================= 操作 =============================

    @on(DataTable.RowSelected)
    def _open(self, event):
        from .node import NodeDetailScreen
        self.app.push_screen(NodeDetailScreen(self.ctx, event.row_key.value))

    def action_deploy(self):
        from .deploy import ProtocolPickerScreen
        self.app.push_screen(ProtocolPickerScreen(self.ctx))

    def action_delete(self):
        name = self.selected_name()
        if not name:
            self.notify("没有可删除的节点", severity='warning')
            return
        delete_node(self, self.ctx, name, on_done=self.action_refresh)

    def action_modules(self):
        from .config import ConfigHubScreen
        self.app.push_screen(ConfigHubScreen(self.ctx))

    def action_service(self):
        from .service import ServiceScreen
        self.app.push_screen(ServiceScreen(self.ctx))

    def action_logs(self):
        from .service import LogScreen
        self.app.push_screen(LogScreen(self.ctx))
