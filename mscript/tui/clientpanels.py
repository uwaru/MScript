"""客户端工作区的组件: 配置列表、一份配置怎么到设备上、放进设备的方法"""

from __future__ import annotations

from mscript.i18n import tr

import time

from rich.cells import cell_len
from textual.binding import Binding
from textual.message import Message

from ..core import rules, subscription
from ..core.client_profiles import DEVICE_NAMES
from .cells import BOLD, clip, ease
from .panels import ActionPanel
from .ruletext import describe
from .theme import BLUE, GREEN, ORANGE, PURPLE, SLATE, TEAL, code_for, color_for
from .visual import human_bytes, relative_time

DEVICE_COLORS = {'phone': PURPLE, 'pc': BLUE, 'router': ORANGE, 'other': SLATE}
GLIDE = 0.28


def sync_state(item, dirty=False):
    """一份配置的状态: (符号, 说明, 角色色名称)"""
    if item.error:
        return "✗", tr('文件有错误'), 'bad'
    if dirty:
        return "●", tr('有改动没保存'), 'key'
    if item.outdated:
        return "▲", tr('服务器改过了, 要同步'), 'warn'
    if item.pending:
        return "○", tr('服务器有新节点'), 'info'
    if any(node for _, _, node in item.proxies):
        return "✓", tr('和服务器一致'), 'ok'
    return "·", tr('没有用到这台服务器的节点'), 'faint'


def content_text(item):
    """配置里有什么, 如 '17 条规则 · 9 个代理组 · DNS fake-ip'"""
    parts = [tr('{n} 条规则').format(n=item.rules), tr('{n} 个代理组').format(n=len(item.groups)),
             f"DNS {item.dns}" if item.dns else tr('DNS 未开启')]
    return " · ".join(parts + (["TUN"] if item.tun else []))


def rule_text(line):
    """一条规则匹配什么, 如 'YouTube'"""
    try:
        return describe(rules.parse(line))
    except ValueError:
        return line


def draw_device(canvas, colors, x, y, width, device, link='', size=0, item=None):
    """一台设备一行: 它用的链接和配置、地址、多久之前更新、是不是最新的"""
    note = tr('✓ 最新') if device.fresh else tr('▲ 还是旧的')
    note = note if width > 44 else note[0]
    start = canvas.right(x + width, y, note, colors.ok if device.fresh else colors.warn)
    start = canvas.right(start - 2, y, relative_time(device.moment), colors.muted)
    if item is not None:
        x = canvas.chip(x, y, item.name, colors.tag(DEVICE_COLORS.get(item.info.device, SLATE))) + 1
    if link:
        canvas.text(x, y, link, colors.text, width=max(min(size, start - x - 1), 0))
        x += size + 2
    if start - x > 8:
        canvas.text(x, y, device.address, colors.muted if link else colors.text, width=start - x - 1)


def node_chips(canvas, colors, x, y, width, proxies, ground=None):
    """节点的代号和名称排成一行, 放不下的写成 +N"""
    end = x + width
    for index, (name, kind, node) in enumerate(proxies):
        label = node or name
        left = len(proxies) - index
        room = end - x - 5 - (5 if left > 1 else 0)
        if room < 6:
            canvas.text(x, y, f"+{left}", colors.muted, ground)
            return
        x = canvas.chip(x, y, code_for(kind), colors.tag(color_for(kind))) + 1
        x = canvas.text(x, y, clip(label, min(room, 24)), colors.text if node else colors.muted, ground) + 2


class ProfileList(ActionPanel, can_focus=True):
    """所有客户端配置: 给什么设备用、有哪些节点、是否跟得上服务器、订阅链接被谁用过; 选中的就是正在编辑的"""

    BINDINGS = [
        Binding('up', 'move(-1)', show=False),
        Binding('down', 'move(1)', show=False),
        Binding('home', 'move(-99)', show=False),
        Binding('end', 'move(99)', show=False),
        Binding('enter', 'open', tr('编辑')),
    ]

    class Picked(Message):
        pass

    class Opened(Message):
        pass

    def __init__(self, clients, **kwargs):
        super().__init__(**kwargs)
        self.clients = clients
        self.first = 0
        self.previous, self.glided = None, -10.0

    def on_mount(self):
        self.smooth = self.set_interval(1 / 20, self._step, pause=True)

    def _step(self):
        if time.monotonic() - self.glided >= GLIDE:
            self.smooth.pause()
        self.repaint()

    @property
    def index(self):
        return next((index for index, item in enumerate(self.clients.items) if item.file == self.clients.file), 0)

    def pick(self, index):
        items = self.clients.items
        index = max(0, min(index, len(items) - 1))
        if items and index != self.index:
            self.previous, self.glided = self.index, time.monotonic()
            self.clients.file = items[index].file
            self.repaint()
            if self.moving():
                self.smooth.resume()
            self.post_message(self.Picked())

    def action_move(self, delta):
        self.pick(self.index + delta)

    def action_open(self):
        if self.clients.items:
            self.post_message(self.Opened())

    def on_click(self, event):
        self.focus()
        zone = self._zone_at(event)
        if zone:
            index = int(zone[3])
            self.action_open() if index == self.index else self.pick(index)

    def _watch_has_focus(self):
        self.repaint()

    # ============================= 绘制 =============================

    def draw(self, canvas, colors):
        self.zones = []
        items, width = self.clients.items, canvas.width
        self.heading(canvas, colors, tr('客户端配置'), (tr('一份配置可以给好几台设备用'),))
        if not items:
            return
        rows = canvas.height - 2
        block = 4 if len(items) * 5 <= rows + 1 else 3
        step = block + 1
        shown = max(1, min(len(items), (rows + 1) // step))
        current = self.index
        self.first = max(0, min(self.first, len(items) - shown, current))
        self.first = max(self.first, current - shown + 1)
        progress = ease((time.monotonic() - self.glided) / GLIDE) if self.moving() else 1.0
        old = self.previous if self.previous is not None else current
        bar = 2 + round((old + (current - old) * progress - self.first) * step)
        lit = range(bar, bar + block)
        for row in lit:
            canvas.fill(0, row, width, 1, colors.raised)
            canvas.put(0, row, "▌", colors.signal if self.has_focus else colors.rule, colors.raised)
        unsaved = set(self.clients.unsaved())
        for number in range(self.first, self.first + shown):
            row = 2 + (number - self.first) * step
            grounds = [colors.raised if row + line in lit else colors.card for line in range(block)]
            self._draw_item(canvas, colors, row, items[number], items[number].name in unsaved, grounds, block)
            for line in range(block):
                self.zone(0, row + line, width, str(number))
        if shown < len(items):
            canvas.right(width - 1, 0, f"{self.first + 1}–{self.first + shown} / {len(items)}", colors.muted)
        else:
            self._draw_devices(canvas, colors, 2 + shown * step)

    def _draw_devices(self, canvas, colors, row):
        """所有设备最近一次来更新的时间, 靠下放置"""
        devices, room = self.clients.recent_devices(), canvas.height - row
        if not devices or room < 5:
            return
        rows = devices[:min(room - 3, 12)]
        row = canvas.height - len(rows) - 2
        canvas.text(1, row, tr('最近来更新的设备'), colors.heading, flags=BOLD)
        if len(devices) > len(rows):
            canvas.right(canvas.width - 1, row, tr('共 {n} 台').format(n=len(devices)), colors.faint)
        size = min(max(cell_len(link.name) for _, link, _ in rows), 20)
        for number, (item, link, device) in enumerate(rows, start=row + 2):
            draw_device(canvas, colors, 1, number, canvas.width - 3, device, link.name, size, item)

    def _draw_item(self, canvas, colors, row, item, dirty, grounds, block):
        end = canvas.width - 2
        symbol, text, tint = sync_state(item, dirty)
        x = canvas.chip(2, row, DEVICE_NAMES.get(item.info.device, item.info.device), colors.tag(DEVICE_COLORS.get(item.info.device, SLATE))) + 1
        # 放不下说明时只留符号, 名称优先
        state = f"{symbol} {text}" if x + min(cell_len(item.name), 16) + cell_len(text) + 4 <= end else symbol
        start = canvas.right(end, row, state, getattr(colors, tint), grounds[0])
        canvas.text(x, row, item.name, colors.heading, grounds[0], BOLD, width=max(start - x - 2, 6))
        if item.error:
            canvas.text(2, row + 1, item.error, colors.muted, grounds[1], width=end - 3)
            return
        if item.proxies:
            node_chips(canvas, colors, 2, row + 1, end - 2, item.proxies, grounds[1])
        else:
            canvas.text(2, row + 1, tr('里面还没有节点'), colors.muted, grounds[1])
        if block > 3:
            when = tr('{time}改过').format(time=relative_time(item.modified)) if item.modified else ''
            start = canvas.right(end, row + 2, when, colors.faint, grounds[2])
            canvas.text(2, row + 2, content_text(item), colors.muted, grounds[2], width=start - 4)
        self._draw_links(canvas, colors, row + block - 1, item, grounds[-1])

    def _draw_links(self, canvas, colors, row, item, ground):
        if not item.subscriptions:
            canvas.text(2, row, tr('还没有订阅链接, 按 l 建一个'), colors.faint, ground)
            return
        x = canvas.text(2, row, "⇪ ", colors.ok, ground, BOLD)
        x = canvas.text(x, row, ", ".join(entry.name for entry in item.subscriptions), colors.text, ground, width=canvas.width // 2)
        devices = self.clients.devices(item)
        if not devices:
            canvas.text(x + 2, row, tr('还没有设备用过'), colors.faint, ground)
            return
        x = canvas.text(x + 2, row, tr('{n} 台设备').format(n=len(devices)), colors.info, ground)
        stale = sum(not device.fresh for device in devices)
        if stale:
            canvas.text(x + 2, row, tr('{n} 台还没拿到最新的').format(n=stale), colors.warn, ground)


class DeliveryPanel(ActionPanel):
    """选中的配置怎么到设备上: 服务器的节点 → 配置文件 → 订阅链接 → 设备, 每一步都写明现在的情况"""

    ACTIONS = (
        ("↵", tr('编辑'), 'edit'), ("v", tr('二维码'), 'qr'), ("c", tr('复制链接'), 'copy_url'),
        ("l", tr('订阅链接'), 'links'), ("g", tr('同步节点'), 'sync'), ("f", tr('自动同步'), 'follow'),
        ("r", tr('改名'), 'rename'), ("p", tr('复制一份'), 'duplicate'), ("d", tr('删除'), 'delete'),
    )

    def __init__(self, clients, **kwargs):
        super().__init__(**kwargs)
        self.clients = clients
        self.config = None          # 订阅服务器的设置
        self.running = None
        self.clock = 0

    def on_mount(self):
        self.set_interval(1 / 8, self._tick)

    def _tick(self):
        if self.clients.current is not None and self.moving('full'):
            self.clock += 1
            self.repaint()

    def show(self, config, running):
        """
        Args:
            config: subscription.SubscriptionConfig, 读不出来时为 None
            running: 订阅服务器是否在运行, 不知道时为 None
        """
        self.config, self.running = config, running
        self.repaint()

    # ============================= 每一步的情况 =============================

    def _stages(self, item):
        """[(名称, 颜色, 这一步是否正常, [各行的绘制函数])]"""
        devices = self.clients.devices(item)
        linked = [proxy for proxy in item.proxies if proxy[2]]
        good = {'ok': True, 'warn': False, 'bad': False}
        symbol, text, tint = sync_state(item, item.name in self.clients.unsaved())
        follow = tr('服务器有变化时自动更新') if item.info.follow else tr('不会自动更新, 按 f 打开')

        def nodes(canvas, colors, x, y, width):
            if linked:
                node_chips(canvas, colors, x, y, width, linked)
            else:
                canvas.text(x, y, tr('没有用到'), colors.muted)

        def state(canvas, colors, x, y, width):
            x = canvas.text(x, y, f"{symbol} {text}", getattr(colors, tint))
            if linked:
                canvas.text(x + 2, y, follow, colors.muted if item.info.follow else colors.faint, width=max(width - cell_len(text) - 5, 4))

        def plain(value, tone='text'):
            return lambda canvas, colors, x, y, width: canvas.text(x, y, value, getattr(colors, tone), width=width)
        file_rows = [plain(content_text(item)), plain(" · ".join(part for part in (
            tr('{n} 个规则集合').format(n=item.providers) if item.providers else '', human_bytes(item.size),
            tr('{time}改过').format(time=relative_time(item.modified)) if item.modified else '') if part), 'muted')]
        link = item.subscriptions[0] if item.subscriptions else None
        server = self.config.server if self.config else None
        if link and server:
            url = self.config.url(link)
            more = tr(' 等 {n} 个').format(n=len(item.subscriptions)) if len(item.subscriptions) > 1 else ''
            link_rows = [plain(url[:len(url) - len(link.token) + 4] + "…" + more, 'info'),
                         plain(tr('▲ 订阅服务器没有在运行, 到「订阅」里按 t 启动'), 'warn') if self.running is False else
                         plain(tr('▲ 没有加密, 只在信任的局域网里用'), 'warn') if not server.encrypted else
                         plain(tr('设备每 {n} 小时自动更新一次').format(n=link.interval), 'muted')]
        else:
            link_rows = [plain(tr('还没有。按 l 建一个, 以后改了配置设备会自动更新'), 'muted')]
        device_rows = []
        for device in devices[:4]:
            device_rows.append(lambda canvas, colors, x, y, width, device=device: draw_device(canvas, colors, x, y, width, device))
        if not device_rows:
            device_rows = [plain(tr('还没有设备更新过。扫码或粘贴链接到客户端') if link else tr('可以先用 7 预览里的方法手动放进设备'), 'muted')]
        stages = [
            (tr('服务器的节点'), BLUE, bool(linked) and good.get(tint, True), [nodes, state]),
            (f"{item.file}", PURPLE, not item.error, file_rows if not item.error else [plain(item.error, 'bad')]),
            (tr('订阅链接'), GREEN, bool(link and server) and self.running is not False, link_rows),
            (tr('设备'), TEAL, True, device_rows),
        ]
        return stages if linked else stages[1:]

    # ============================= 绘制 =============================

    def draw(self, canvas, colors):
        self.zones = []
        item, width, height = self.clients.current, canvas.width, canvas.height
        if item is None:
            return
        self.heading(canvas, colors, tr('「{name}」怎么到设备上').format(name=item.name))
        bottom = height - 2 - self._action_rows(width)
        stages, row = self._stages(item), 2
        spare = bottom - row - sum(len(lines) + 1 for *_, lines in stages)
        gap = 1 if spare >= len(stages) - 1 else 0
        for index, (title, color, fine, lines) in enumerate(stages):
            if row >= bottom:
                break
            tag = colors.tag(color)
            canvas.put(1, row, "●", colors.bright(tag), flags=BOLD)
            canvas.text(4, row, title, colors.heading, flags=BOLD, width=width - 6)
            size = len(lines) + gap
            for line in range(size):
                y = row + 1 + line
                if y >= bottom:
                    break
                if index < len(stages) - 1:
                    follows = fine and stages[index + 1][2]
                    tint = colors.ok if follows else colors.rule
                    if follows and self.moving('full') and (self.clock - (y - 2)) % 14 in (0, 1):
                        tint = colors.heading
                    canvas.put(1, y, "│" if follows else "╎", tint, flags=BOLD)
                if line < len(lines):
                    lines[line](canvas, colors, 4, y, width - 6)
            row += size + 1
        if bottom - row >= 5:
            self._draw_routes(canvas, colors, item, row + 1, bottom)
        self._draw_actions(canvas, colors, height)

    def _draw_routes(self, canvas, colors, item, row, bottom):
        """什么网站走哪里"""
        width = canvas.width
        canvas.text(1, row, tr('什么网站走哪里'), colors.heading, flags=BOLD)
        row += 2
        size = min(max([cell_len(name) for name, _ in item.routes] + [4]), 18)
        spare = max(bottom - row - len(item.routes), 0)
        for index, (name, lines) in enumerate(item.routes):
            left = len(item.routes) - index
            if row >= bottom - 1 and left > 1:
                canvas.text(1, row, tr('还有 {n} 个去向, 按 3 看全部').format(n=left), colors.faint)
                return
            x = max(canvas.chip(1, row, code_for(name), colors.tag(color_for(name))), 5) + 1
            canvas.text(x, row, name, colors.text, width=size)
            names = ", ".join(rule_text(line) for line in lines)
            after = canvas.paragraph(x + size + 2, row, width - x - size - 3, names, colors.muted, limit=min(1 + spare, 3))
            spare -= after - row - 1
            row = after

    def _action_rows(self, width):
        return -(-len(self.ACTIONS) // self._columns(width))

    def _columns(self, width):
        size = max(cell_len(label) for _, label, _ in self.ACTIONS) + 6
        return max(1, min(3, (width - 2) // size))

    def _draw_actions(self, canvas, colors, height):
        columns, rows = self._columns(canvas.width), self._action_rows(canvas.width)
        size = (canvas.width - 2) // columns
        for index, (key, label, action) in enumerate(self.ACTIONS):
            self.key(canvas, colors, 1 + index % columns * size, height - rows + index // columns, key, label, action)


class LinkPanel(ActionPanel):
    """选中的订阅链接: 完整地址、提供哪份配置、哪些设备用过它"""

    def __init__(self, clients, **kwargs):
        super().__init__(**kwargs)
        self.clients = clients
        self.link, self.url = None, ''

    def show(self, link, url):
        """link: subscription.Subscription, 还没有订阅时为 None"""
        self.link, self.url = link, url
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        link, width = self.link, canvas.width
        if link is None:
            return
        self.heading(canvas, colors, link.name, (tr('每 {n} 小时更新一次').format(n=link.interval),))
        row = canvas.paragraph(1, 1, width - 2, self.url, colors.info, limit=3)
        if self.url.startswith("http://"):
            canvas.text(1, row, tr('▲ 没有加密, 只在信任的局域网里用'), colors.warn, width=width - 2)
            row += 1
        if link.age_recipient:
            canvas.text(1, row, tr('内容用 age 加密, 按 k 看私钥'), colors.muted, width=width - 2)
            row += 1
        row += 1
        canvas.text(1, row, tr('用过它的设备'), colors.heading, flags=BOLD)
        row += 1
        item = next((item for item in self.clients.items if item.file == link.file), None)
        devices = self.clients.devices(item, link) if item else []
        if not devices:
            canvas.paragraph(1, row, width - 2, tr('还没有。在客户端里「添加订阅」, 扫上面的码或粘贴链接。'), colors.muted, limit=2)
            return
        rows = devices[:max(canvas.height - row, 1)]
        for number, device in enumerate(rows, start=row):
            draw_device(canvas, colors, 1, number, width - 2, device)


class InstallPanel(ActionPanel):
    """把配置放进设备的几种方法"""

    def __init__(self, clients, **kwargs):
        super().__init__(**kwargs)
        self.clients = clients
        self.url = ''

    def show(self, url):
        """url: 这份配置的订阅链接, 没有时为空"""
        self.url = url
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        item, width = self.clients.current, canvas.width
        if item is None:
            return
        self.heading(canvas, colors, tr('怎么放进设备'))
        path = subscription.exports_dir(self.clients.config_dir) / item.file
        first = (tr('订阅链接'), tr('推荐'), tr('在客户端里「添加订阅」, 粘贴链接。以后改了配置会自动更新。') if self.url else
                 tr('还没有链接。按 l 建一个, 以后改了配置设备会自动更新。'))
        methods = (first, (tr('复制粘贴'), '', tr('按 c 复制全部内容, 在客户端里新建一份本地配置, 粘贴进去。')),
                   (tr('下载文件'), '', tr('在你的电脑上执行下面的命令, 再用客户端打开下载的文件:')))
        row = 2
        for index, (title, tag, text) in enumerate(methods):
            x = canvas.text(canvas.chip(1, row, str(index + 1), colors.tag((GREEN, BLUE, PURPLE)[index])) + 1, row, title, colors.heading, flags=BOLD)
            if tag:
                canvas.chip(x + 1, row, tag, colors.signal, colors.on_signal)
            row = canvas.paragraph(5, row + 1, width - 7, text, colors.muted) + 1
        row = canvas.paragraph(5, row - 1, width - 7, f"scp root@{self.clients.address()}:{path} .", colors.info) + 1
        canvas.paragraph(1, row, width - 2, tr('适用于 Clash Verge Rev、Mihomo Party、FlClash 等使用 mihomo 内核的客户端。'), colors.faint)
        x, y = 1, canvas.height - 1
        for key, label, action in ((("l", tr('订阅链接'), 'links'), ("c", tr('复制全部'), 'copy'), ("e", tr('改 YAML'), 'edit_yaml'))):
            x = self.key(canvas, colors, x, y, key, label, action) + 3
