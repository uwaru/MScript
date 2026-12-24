"""侧栏: 服务端和客户端两个工作区各有自己的页面, 每一项下面是它现在的状态; 底部是服务器资源和全局按键"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len

from .. import __version__
from .cells import BOLD, CellWidget
from .health import worst
from .theme import AREAS, BLUE, PURPLE
from .visual import human_duration, human_rate

# (按键, 页面, 名称); 按键切换到当前工作区的页面
SERVER_SECTIONS = (
    ('1', 'home', tr('总览')),
    ('2', 'connections', tr('连接')),
    ('3', 'overview', tr('分流')),
    ('4', 'firewall', tr('防火墙')),
    ('5', 'modules', tr('配置')),
    ('6', 'logs', tr('日志')),
    ('7', 'service', tr('服务')),
)
CLIENT_SECTIONS = (
    ('1', 'profiles', tr('配置列表')),
    ('2', 'nodes', tr('节点管理')),
    ('3', 'routes', tr('分流')),
    ('4', 'groups', tr('代理组')),
    ('5', 'settings', tr('设置')),
    ('6', 'subscription', tr('订阅')),
    ('7', 'preview', tr('预览')),
)
SECTIONS = {'server': SERVER_SECTIONS, 'client': CLIENT_SECTIONS}
# 侧栏顶部可以切换的工作区: (工作区, 名称, 颜色)
SCOPES = (('server', tr('服务端'), BLUE), ('client', tr('客户端'), PURPLE))
SCOPE_KEY = '0'
# 两个工作区共用的编辑页面在客户端工作区中属于哪一项
CLIENT_RAILS = {'overview': 'routes', 'modules': 'settings'}
# (按键, 说明, 应用的 action)
SHORTCUTS = (
    (tr('空格'), tr('我想…'), 'goals'),
    ('^P', tr('搜索'), 'command_palette'),
    ('?', tr('讲解'), 'help'),
    ('F3', tr('外观'), 'ui_settings'),
)
# 任何页面都可以用的按键: (按键, 说明)
GLOBAL_KEYS = (
    ("1–7", tr('切换页面')),
    (SCOPE_KEY, tr('切换服务端和客户端')),
    (tr('空格'), tr('说出想做的事')),
    ("Ctrl+P", tr('搜索所有功能')),
    ("F3", tr('颜色、动画、语言')),
    ("Ctrl+L", tr('画面乱了就重绘')),
    ("Esc", tr('返回上一页')),
    ("Ctrl+Q", tr('退出')),
)
WIDTH = 24


def section_of(app):
    """当前页面属于哪个导航项: 从最上层往下找第一个标明 SECTION(导航项的首页)或 RAIL(下级页面)的页面"""
    for screen in reversed(app.screen_stack):
        section = getattr(screen, 'SECTION', None) or getattr(screen, 'RAIL', None)
        if section:
            client = getattr(getattr(screen, 'ctx', None), 'scope', '') == 'client'
            return CLIENT_RAILS.get(section, section) if client else section
    return 'home'


def scope_of(section):
    """导航项属于哪个工作区"""
    return 'client' if any(name == section for _, name, _ in CLIENT_SECTIONS) else 'server'


def current_scope(app):
    return scope_of(section_of(app))


class NavRail(CellWidget):
    GROUND = 'rail'
    DEFAULT_CSS = f"NavRail {{ dock: left; width: {WIDTH}; height: 100%; background: $rail; }}"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.rows = {}              # 行号 → ('section', 页面) / ('action', 动作)
        self.tabs = []              # 工作区: (起始列, 宽度, 工作区)

    # ============================= 状态 =============================

    def _client_status(self, key):
        """客户端工作区的状态, 说的是正在编辑的那份配置"""
        clients, item = self.app.clients, self.app.clients.current
        if item is None:
            return tr('还没有'), 'faint'
        if key == 'profiles':
            return f"✎ {item.name}", 'key'
        if item.error:
            return tr('文件有错误'), 'bad'
        if key == 'nodes':
            if item.outdated:
                return tr('服务器改过了'), 'warn'
            return (tr('服务器有新节点'), 'info') if item.pending else (tr('{n} 个节点').format(n=len(item.proxies)), 'muted')
        if key == 'routes':
            return tr('{n} 条规则').format(n=item.rules), 'muted'
        if key == 'groups':
            return tr('{n} 个组').format(n=len(item.groups)), 'muted'
        if key == 'settings':
            return (f"DNS {item.dns}" if item.dns else tr('DNS 未开启')) + (" · TUN" if item.tun else ""), 'muted'
        draft = clients.draft_count()
        return (tr('+{added} -{removed} 没保存').format(added=draft[0], removed=draft[1]), 'focus') if draft else (tr('没有改动'), 'faint')

    def _status(self, key):
        """导航项的状态: (文字, 角色色名称)"""
        if scope_of(key) == 'client' and key != 'subscription':
            return self._client_status(key)
        app = self.app
        hub, setup, checks = app.hub, app.setup, app.checks
        reading = hub.reading
        if key == 'home':
            problem = worst(checks)
            if problem is None:
                return (tr('一切正常'), 'ok') if checks else (tr('读取中'), 'faint')
            count = sum(check.state in ('bad', 'warn') for check in checks)
            return tr('{n} 件事要处理').format(n=count), problem.state
        if key == 'connections':
            if hub.state == 'ok':
                return f"↓ {human_rate(hub.samples[-1].down)}", 'muted'
            return tr('未开启实时数据'), 'faint'
        if key == 'overview':
            return tr('{n} 条规则').format(n=setup.rules), 'muted'
        if key == 'firewall':
            return setup.firewall.status()
        if key == 'subscription':
            if setup.sub_running is False and setup.sub_server:
                return tr('服务器已停止'), 'warn'
            return (tr('{n} 个链接').format(n=setup.subscriptions), 'muted') if setup.subscriptions else (tr('还没有'), 'faint')
        if key == 'modules':
            if app.draft:
                return tr('+{added} -{removed} 未应用').format(added=app.draft[0], removed=app.draft[1]), 'focus'
            return tr('没有改动'), 'faint'
        if key == 'logs':
            total = sum(event.count for event in hub.problems())
            return (tr('{n} 条报错').format(n=total), 'warn') if total else (tr('没有报错'), 'faint')
        if reading is None:
            return tr('读取中'), 'faint'
        if not reading.method:
            return tr('未部署'), 'faint'
        if not reading.running:
            return tr('已停止'), 'bad'
        return human_duration(reading.process.uptime) if reading.process else tr('运行中'), 'muted'

    def _badge(self, key):
        hub, setup = self.app.hub, self.app.setup
        if key == 'connections' and hub.snapshot:
            return str(len(hub.snapshot.connections))
        if key == 'home' and setup.nodes:
            return tr('{n} 节点').format(n=len(setup.nodes))
        if key == 'profiles' and setup.profiles:
            return tr('{n} 份').format(n=len(setup.profiles))
        return ''

    # ============================= 绘制 =============================

    def draw(self, canvas, colors):
        width, height = canvas.width, canvas.height
        self.rows = {}
        canvas.chip(1, 1, "◆ MScript", colors.signal, colors.on_signal)
        canvas.right(width - 2, 1, f"v{__version__}", colors.faint)
        active = section_of(self.app)
        scope = scope_of(active)
        self._draw_tabs(canvas, colors, scope)
        y, step = 5, 3 if height >= 38 else 2
        for key, section, label in SECTIONS[scope]:
            on = section == active
            ground = colors.raised if on else colors.rail
            if on:
                canvas.fill(0, y, width, 2, ground)
                canvas.put(0, y, "▌", colors.signal, ground)
                canvas.put(0, y + 1, "▌", colors.signal, ground)
            canvas.chip(1, y, key, colors.tag(AREAS[section]))
            canvas.text(5, y, label, colors.heading if on else colors.text, ground, BOLD if on else 0)
            canvas.right(width - 2, y, self._badge(section), colors.muted, ground)
            status, tint = self._status(section)
            canvas.text(5, y + 1, status, getattr(colors, tint), ground, width=width - 7)
            self.rows[y] = self.rows[y + 1] = ('section', section)
            y += step
        if scope == 'server' and not getattr(self.screen, 'shows_server', False):
            self._draw_resources(canvas, colors, y)
        base = height - len(SHORTCUTS) - 1
        if base > y:
            indent = max(8, 2 + max(cell_len(key) for key, _, _ in SHORTCUTS) + 1)
            for index, (key, label, action) in enumerate(SHORTCUTS):
                canvas.text(2, base + index, key, colors.key, flags=BOLD)
                canvas.text(indent, base + index, label, colors.faint, width=canvas.width - indent - 1)
                self.rows[base + index] = ('action', action)

    def _draw_tabs(self, canvas, colors, active):
        """服务端 / 客户端"""
        self.tabs, x = [], 1
        for scope, label, color in SCOPES:
            on = scope == active
            start = x
            x = canvas.text(x, 3, f" {label} ", "#ffffff" if on else colors.muted, colors.tag(color) if on else colors.raised,
                            BOLD if on else 0)
            self.tabs.append((start, x - start, scope))
        canvas.right(canvas.width - 2, 3, SCOPE_KEY, colors.key, flags=BOLD)

    def _draw_resources(self, canvas, colors, y):
        reading = self.app.hub.reading
        top = canvas.height - len(SHORTCUTS) - 6
        if reading is None or reading.system is None or top <= y:
            return
        host = reading.host
        disk = 1 - host.disk_free / host.disk_total if host.disk_total else None
        canvas.text(2, top, reading.system.hostname, colors.muted, width=canvas.width - 4)
        width = max(cell_len(label) for label in ("CPU", tr('内存'), tr('磁盘'))) + 1
        for index, (label, value) in enumerate((("CPU", host.cpu), (tr('内存'), reading.system.mem_fraction),
                                                (tr('磁盘'), disk))):
            row = top + 1 + index
            canvas.text(2, row, label, colors.faint)
            if value is None:
                canvas.text(2 + width, row, "—", colors.faint)
                continue
            canvas.bar(2 + width, row, canvas.width - width - 9, value, colors.level(value), colors.track)
            canvas.right(canvas.width - 2, row, f"{value * 100:.0f}%", colors.muted)

    # ============================= 点击 =============================

    def _tab_at(self, event):
        return next((scope for x, width, scope in self.tabs if event.y == 3 and x <= event.x < x + width), None)

    def on_click(self, event):
        scope = self._tab_at(event)
        if scope:
            self.app.action_scope(scope)
            return
        kind, value = self.rows.get(event.y, (None, None))
        if kind == 'section':
            self.app.action_section(value)
        elif kind == 'action':
            self.app.call_later(self.app.run_action, value)

    def on_mouse_move(self, event):
        kind, value = self.rows.get(event.y, (None, None))
        scope = self._tab_at(event)
        text = tr('点击切换到这个页面') if kind == 'section' else {
            'server': tr('管理这台服务器: 节点、分流、防火墙'), 'client': tr('管理给设备用的配置和订阅链接')}.get(scope)
        if self.tooltip != text:
            self.tooltip = text
