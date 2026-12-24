"""首页的面板: 健康状况、选中的节点、正在访问、最近动静和服务器"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len
from textual import events

from . import motion
from .cells import BOLD, CellWidget, ease, fit
from .health import CERT_WARN_DAYS, days_left, suggestion, worst
from .theme import TAGS, code_for, color_for, slot_of
from .visual import human_bytes, human_duration, human_rate, relative_time

SYMBOLS = {'ok': "✓", 'info': "○", 'off': "·", 'warn': "▲", 'bad': "✗"}


def level_color(colors, state):
    return {'ok': colors.ok, 'info': colors.info, 'warn': colors.warn, 'bad': colors.bad}.get(state, colors.faint)


class ActionPanel(CellWidget):
    """带有可点击区域的面板: 绘制时用 zone() 登记, 点击时执行所在页面的 action"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.zones = []

    def zone(self, x, y, width, action, hint=''):
        self.zones.append((x, y, width, action, hint))

    def _zone_at(self, event):
        return next((zone for zone in self.zones if zone[1] == event.y and zone[0] <= event.x < zone[0] + zone[2]), None)

    def on_click(self, event: events.Click):
        zone = self._zone_at(event)
        if zone:
            self.screen.call_later(self.screen.run_action, zone[3])

    def on_mouse_move(self, event: events.MouseMove):
        zone = self._zone_at(event)
        text = zone[4] or None if zone else None
        if self.tooltip != text:
            self.tooltip = text

    def key(self, canvas, colors, x, y, key, label, action, ground=None, main=False):
        """按键和说明, 登记为可点击区域, 返回结束位置的列号"""
        start = x
        x = canvas.text(x, y, f" {key} ", colors.on_signal if main else colors.key, colors.signal if main else colors.rule,
                        BOLD)
        x = canvas.text(x, y, f" {label}" + (" " if main else ""), colors.on_signal if main else colors.text,
                        colors.signal if main else ground, BOLD if main else 0)
        self.zone(start, y, x - start, action)
        return x

    def heading(self, canvas, colors, title, notes=(), action=None):
        """面板标题和右侧的说明; notes 从详细到简短, 显示放得下的第一种"""
        end = canvas.text(1, 0, title, colors.heading, flags=BOLD)
        note = fit(notes, canvas.width - end - 3)
        start = canvas.right(canvas.width - 1, 0, note, colors.faint)
        if note and action:
            self.zone(start, 0, cell_len(note), action)


class HealthPanel(ActionPanel):
    """健康状况: 正常时是各项检查的结果和一条建议; 有问题时说明发生了什么、影响、原因和处理办法"""

    GROUND = 'base'
    DEFAULT_CSS = "HealthPanel { height: 5; }"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.checks = []
        self.title = self.summary = ''
        self.problem = None
        self.progress = 1.0

    def show(self, checks, title, summary):
        """title / summary: 没有问题时的标题和一句话"""
        before = self.problem.title if self.problem else None
        self.checks, self.title, self.summary, self.problem = checks, title, summary, worst(checks)
        if self.problem and self.problem.title != before and self.moving():
            self.progress = 0.0
            self._slide()
        else:
            self.repaint()

    def _slide(self):
        self.progress = min(self.progress + .2, 1.0)
        self.repaint()
        if self.progress < 1:
            self.set_timer(1 / 20, self._slide)

    def draw(self, canvas, colors):
        width, height = canvas.width, canvas.height
        self.zones = []
        problem = self.problem
        ground = colors.card
        if problem:
            ground = colors.mix(colors.card, level_color(colors, problem.state), .16 * ease(self.progress))
        for x in range(width):
            canvas.put(x, 0, "▄", ground, colors.base)
            canvas.put(x, height - 1, "▀", ground, colors.base)
        canvas.fill(0, 1, width, height - 2, ground)
        if problem:
            self._draw_problem(canvas, colors, ground, problem)
        else:
            self._draw_calm(canvas, colors, ground)

    def _button(self, canvas, colors, y, right):
        label = tr('部署节点')
        start = right - cell_len(label) - 5
        self.key(canvas, colors, start, y, "n", label, 'deploy', main=True)
        return start

    def _draw_calm(self, canvas, colors, ground):
        width = canvas.width
        stop = self._button(canvas, colors, 1, width - 2)
        ready = bool(self.checks)
        canvas.text(2, 1, "●", colors.ok if ready else colors.faint, ground, BOLD)
        x = canvas.text(4, 1, self.title if ready else tr('正在读取…'), colors.heading, ground, BOLD)
        canvas.text(x + 2, 1, self.summary, colors.muted, ground, width=stop - x - 4)
        x = 2
        for check in self.checks:
            if check.state != 'ok':
                continue
            if x + cell_len(check.brief) + 2 > width - 2:
                break
            start = x
            x = canvas.text(x, 2, "✓ ", colors.ok, ground, BOLD)
            x = canvas.text(x, 2, check.brief, colors.muted, ground)
            self.zone(start, 2, x - start, 'checkup', check.title)
            x += 3
        advice = suggestion(self.checks)
        if advice:
            x = canvas.text(2, 3, tr('建议') + "  ", colors.info, ground)
            room = width - 4 - sum(cell_len(f" {key}  {label}") + 3 for key, label, _ in advice.actions)
            x = canvas.text(x, 3, advice.title, colors.text, ground, width=room - x) + 3
            for key, label, action in advice.actions:
                x = self.key(canvas, colors, x, 3, key, label, action, ground) + 3
        else:
            x = 2
            for key, label, action in (("f", tr('做一次体检'), 'checkup'), (tr('空格'), tr('说出想做的事'), 'app.goals'),
                                       ("?", tr('讲解这个页面'), 'app.help')):
                x = self.key(canvas, colors, x, 3, key, label, action, ground) + 3

    def _draw_problem(self, canvas, colors, ground, problem):
        width = canvas.width
        tint = level_color(colors, problem.state)
        for y in range(1, 4):
            canvas.put(0, y, "▌", tint, ground)
        others = [check for check in self.checks if check is not problem and check.state in ('bad', 'warn')]
        note = tr('还有 {n} 件事要处理, 按 f 看全部').format(n=len(others)) if others else tr('其它项目都正常')
        start = canvas.right(width - 2, 1, note, colors.warn if others else colors.muted, ground)
        self.zone(start, 1, cell_len(note), 'checkup')
        canvas.text(2, 1, "▲", tint, ground, BOLD)
        x = canvas.text(4, 1, problem.title, colors.heading, ground, BOLD, width=start - 6)
        canvas.text(x + 2, 1, problem.impact, colors.text, ground, width=start - x - 4)
        canvas.text(4, 2, problem.detail, colors.text, ground, width=width - 6)
        x = 4
        for key, label, action in problem.actions:
            x = self.key(canvas, colors, x, 3, key, label, action, ground) + 3


class SitesPanel(ActionPanel):
    """正在访问的目标: 按速率排序, 选中节点的目标排在前面显示为亮色"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.sites, self.chosen, self.state = [], set(), 'off'

    def show(self, sites, chosen, state):
        """
        Args:
            chosen: 选中的入站名称
        """
        self.sites, self.chosen, self.state = sites, chosen, state
        self.repaint()

    def draw(self, canvas, colors):
        width, rows = canvas.width, canvas.height - 1
        self.zones = []
        count = len(self.sites)
        self.heading(canvas, colors, tr('正在访问'), (tr('共 {n} 个, 按 2 看全部').format(n=count), tr('共 {n} 个').format(n=count))
                     if count else (), "app.section('connections')")
        if self.state != 'ok':
            canvas.paragraph(1, 2, width - 2, tr('开启实时数据后, 这里会列出每个节点正在访问的网站、走哪条线、占多少带宽。'),
                             colors.muted, limit=max(rows - 1, 1))
            return
        if not self.sites:
            canvas.text(1, 2, tr('现在没有人在用'), colors.muted)
            return
        shown = sorted(self.sites, key=lambda usage: self.chosen.isdisjoint(usage.inbounds))[:rows]
        peak = max([usage.down + usage.up for usage in shown] + [1])
        wide = width >= 46
        via = min(max(cell_len(usage.outbound) for usage in shown), 14 if width >= 62 else 8) + 1 if wide else 0
        rates = max(cell_len(human_rate(usage.down + usage.up)) for usage in shown)
        for index, usage in enumerate(shown):
            row = 1 + index
            mine = not self.chosen.isdisjoint(usage.inbounds)
            slot, rate = slot_of(usage.outbound), usage.down + usage.up
            # 行的底色长度表示占用的带宽
            fill = max(1, round((width - 2) * rate / peak))
            tint = colors.shade(slot, .34 if mine else .16) if not colors.steps else colors.raised
            canvas.fill(1, row, fill, 1, tint)
            canvas.put(1, row, "▌", colors.out(slot) if mine else colors.shade(slot, .55))
            canvas.right(width - 1, row, human_rate(rate), colors.heading if mine else colors.muted)
            start = width - 1 - rates
            if wide:
                start -= via + 2
                canvas.text(start, row, usage.outbound, colors.text if mine else colors.faint, width=via)
            canvas.text(3, row, usage.site, colors.heading if mine else colors.muted, width=start - 5)
            self.zone(0, row, width, "app.section('connections')",
                      tr('经过 {out}, {n} 个连接, 已用 {total}').format(out=usage.outbound, n=usage.count,
                                                              total=human_bytes(usage.total)))


class EventsPanel(ActionPanel):
    """最近动静: 日志中的报错(翻译成日常语言)、换线、新设备、部署和配置修改; 新的在前"""

    def __init__(self, title=tr('最近动静'), note=tr('按 6 看日志'), empty=tr('还没有记录'), **kwargs):
        super().__init__(**kwargs)
        self.title, self.note, self.empty = title, note, empty
        self.items = []

    def show(self, items):
        fresh = bool(self.items) and items and items[0].title != self.items[0].title
        self.items = items
        self.repaint()
        if fresh:
            motion.flash(self, "$signal", strength=0.12)

    def draw(self, canvas, colors):
        width, height = canvas.width, canvas.height
        self.zones = []
        self.heading(canvas, colors, self.title, (self.note,), "app.section('logs')")
        if not self.items:
            canvas.paragraph(1, 2, width - 2, self.empty, colors.muted)
            return
        row = 1
        for index, item in enumerate(self.items):
            if row >= height:
                break
            tint = level_color(colors, item.level) if item.level != 'info' else colors.muted
            canvas.text(1, row, moment_text(item.moment), colors.faint)
            canvas.put(8, row, {'bad': "✗", 'warn': "▲", 'ok': "●"}.get(item.level, "·"), tint, flags=BOLD)
            count = f"×{item.count}" if item.count > 1 else ''
            end = canvas.right(width - 1, row, count, colors.muted)
            canvas.text(10, row, item.title, colors.heading if item.level in ('bad', 'warn') else colors.text,
                        width=end - 11)
            if item.query:
                self.zone(0, row, width, f"event_log({index})", tr('点一下看日志原文'))
            row += 1
            if item.advice and row < height:
                row = canvas.paragraph(10, row, width - 11, item.advice, colors.faint, limit=min(2, height - row))


def moment_text(moment):
    """今天的显示时刻, 更早的显示日期"""
    from datetime import datetime
    now = datetime.now(moment.tzinfo)
    return moment.strftime("%H:%M") if moment.date() == now.date() else moment.strftime("%m-%d")


class ServerPanel(ActionPanel):
    """服务器: CPU、内存、磁盘、网卡的占用和趋势, mihomo 的版本和占用, 配置与备份"""

    def __init__(self, hub, **kwargs):
        super().__init__(**kwargs)
        self.hub, self.setup, self.version, self.system_name = hub, None, None, ''

    def show(self, setup, version, system_name):
        self.setup, self.version, self.system_name = setup, version, system_name
        self.repaint()

    def _rows(self, colors):
        """[(名称, 趋势或占用, 数值, 补充的几种写法)]; 趋势为列表, 占用为 0 到 1 的数"""
        reading, samples = self.hub.reading, self.hub.samples
        system, host = reading.system, reading.host
        rows = []
        if system:
            rows.append(("CPU", [sample.cpu or 0 for sample in samples], f"{(host.cpu or 0) * 100:.0f}%",
                         (tr('{n} 核, 负载 {load:.2f}').format(n=system.cpus, load=system.load1),
                          tr('负载 {load:.2f}').format(load=system.load1))))
            used = human_bytes(system.mem_used)
            rows.append((tr('内存'), system.mem_fraction, f"{system.mem_fraction * 100:.0f}%",
                         (f"{used} / {human_bytes(system.mem_total)}", used)))
        if host.disk_total:
            used = 1 - host.disk_free / host.disk_total
            rows.append((tr('磁盘'), used, f"{used * 100:.0f}%",
                         (tr('还剩 {free}').format(free=human_bytes(host.disk_free)),)))
        if host.nic:
            rows.append((tr('网卡'), None, f"↓ {human_rate(host.nic_down or 0)}  ↑ {human_rate(host.nic_up or 0)}", (host.nic,)))
        return rows

    def draw(self, canvas, colors):
        width, height = canvas.width, canvas.height
        self.zones = []
        reading = self.hub.reading
        host = reading.system.hostname if reading and reading.system else ''
        self.heading(canvas, colors, tr('服务器'), (f"{host} · {self.system_name}", host) if host else (self.system_name,))
        if reading is None:
            return
        labels = ("CPU", tr('内存'), tr('磁盘'), tr('网卡'), tr('开机'), "mihomo", tr('配置'))
        indent = 1 + max(cell_len(label) for label in labels) + 2
        row = 2 if height > 9 else 1
        for label, trend, value, notes in self._rows(colors):
            if row >= height:
                return
            canvas.text(1, row, label, colors.faint)
            x = indent
            if trend is not None:
                size = 14
                tint = colors.level(trend if isinstance(trend, float) else (trend[-1] if trend else 0))
                if isinstance(trend, float):
                    canvas.bar(x, row, size, trend, tint, colors.track)
                else:
                    canvas.spark(x, row, size, trend, tint, peak=max([*trend[-size:], .2]))
                x += size + 1
                canvas.right(x + 4, row, value, colors.heading)
                x += 6
            else:
                x = canvas.text(x, row, value, colors.heading) + 2
            canvas.right(width - 1, row, fit(notes, width - x - 1), colors.faint)
            canvas.arrows(row, colors.down, colors.up)
            row += 1
        for label, value, notes in self._details(reading):
            if row >= height:
                return
            canvas.text(1, row, label, colors.faint)
            x = canvas.text(indent, row, value, colors.text, width=width - indent - 1)
            canvas.right(width - 1, row, fit(notes, width - x - 3), colors.faint)
            row += 1

    def _details(self, reading):
        """[(名称, 内容, 补充的几种写法)]"""
        rows, setup, process = [], self.setup, reading.process
        method = {'systemd': "systemd", 'docker': "Docker"}.get(reading.method, '')
        usage = ()
        if process:
            usage = (human_bytes(process.rss),)
            if reading.host.process_cpu is not None:
                usage = (f"{usage[0]} · CPU {reading.host.process_cpu * 100:.0f}%", *usage)
        rows.append(("mihomo", f"{self.version} {method}".strip() if self.version else tr('未安装'), usage))
        if setup is not None and setup.config_changed:
            backups = tr('{n} 份备份').format(n=len(setup.backups)) if setup.backups else tr('没有备份')
            rows.append((tr('配置'), tr('{time}改过').format(time=relative_time(setup.config_changed.isoformat())), (backups,)))
        if reading.system:
            rows.append((tr('开机'), human_duration(reading.system.uptime), ()))
        return rows


# ============================= 选中的节点 =============================

def shorten(text, width):
    """过长的地址、密钥等省略中间的部分"""
    if cell_len(text) <= width:
        return text
    head = width // 2
    return f"{text[:head]}…{text[len(text) - (width - head - 1):]}"


class NodePanel(ActionPanel):
    """选中的节点: 状态、常用操作、现在的速率和正在用它的设备; 参数在节点详情页面"""

    ROWS = 11

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.item = self.node = self.cert = None
        self.sources = []

    def show(self, item, node, sources, cert):
        """
        Args:
            item: 选中的节点, 选中的是其它入站时为 None
            node: flow.NodeView, 实时数值
            sources: [(来源 IP, 连接数, 速率)]
            cert: (域名, 到期时间), 不使用证书时为 None
        """
        self.item, self.node, self.sources, self.cert = item, node, sources, cert
        self.repaint()

    def _actions(self):
        """两列排列的操作: [(按键, 名称, 动作, 能否使用, 说明)]"""
        client = self.item.client
        shareable = bool(client and client.uris)
        no_link = tr('这个协议没有通用链接, 用 YAML') if client else tr('没有保存客户端配置')
        return (
            ("c", tr('复制链接'), 'copy_uri', shareable, tr('粘贴到客户端就能导入') if shareable else no_link),
            ("v", tr('二维码'), 'show_qr', shareable, tr('手机客户端扫一扫') if shareable else no_link),
            ("y", tr('复制 YAML'), 'copy_yaml', bool(client),
             tr('给 mihomo / Clash 配置用') if client else tr('没有保存客户端配置')),
            ("d", tr('删除节点'), 'delete', True, tr('删除前会再问一次')),
            ("↵", tr('全部参数和讲解'), 'detail', True, tr('密码、证书、防火墙和服务端配置')),
        )

    def draw(self, canvas, colors):
        self.zones = []
        if self.node is None:
            return
        if self.item is None:
            self._draw_other(canvas, colors)
            return
        width, item, node = canvas.width, self.item, self.node
        symbol, tint = {'ok': ("●", colors.ok), 'bad': ("▲", colors.bad)}.get(node.state, ("○", colors.faint))
        fill = colors.tag(color_for(item.label))
        x = canvas.chip(1, 0, code_for(item.label), fill) + 1
        x = canvas.text(x, 0, item.name, colors.heading, flags=BOLD, width=width - x - cell_len(node.state_text) - 5)
        canvas.text(x + 2, 0, f"{symbol} {node.state_text}", tint)
        x = 1
        for text, tag in ((item.label, fill), (node.port, colors.tag(TAGS['transport'])),
                          (node.security.partition(" · ")[0], colors.tag(TAGS['security']))):
            if text and x + cell_len(text) + 2 < width:
                x = canvas.chip(x, 1, text, tag) + 1
        for index, (key, label, action, enabled, hint) in enumerate(self._actions()):
            x, y = 1 + (index % 2) * ((width - 1) // 2), 3 + index // 2
            canvas.text(x, y, f" {key} ", colors.key if enabled else colors.faint, colors.rule if enabled else colors.raised, BOLD)
            canvas.text(x + 4, y, label, colors.text if enabled else colors.faint)
            self.zone(x, y, cell_len(label) + 4, action, hint)
        self._draw_now(canvas, colors, 7)

    def _draw_other(self, canvas, colors):
        """不是节点的入站: 说明它们是什么、在哪里设置"""
        canvas.text(1, 0, self.node.label, colors.heading, flags=BOLD, width=canvas.width - 2)
        row = canvas.paragraph(1, 2, canvas.width - 2, tr('这些连接不是从节点进来的, 而是服务器上的 TUN、本地代理等。它们在「配置」里设置。'),
                               colors.muted, limit=4)
        self._draw_now(canvas, colors, row + 1)

    def _draw_now(self, canvas, colors, row):
        width = canvas.width
        for label, value, note, tint in self._now(colors)[:canvas.height - row]:
            canvas.text(1, row, label, colors.faint)
            indent = 1 + max(cell_len(text) for text in (tr('现在'), tr('设备'), tr('证书'))) + 2
            if value.startswith("↓") and indent + cell_len(value) + cell_len(note) + 3 > width:
                note = ''
            start = canvas.right(width - 1, row, note, colors.muted)
            canvas.text(indent, row, shorten(value, max(start - indent - 2, 9)), tint)
            canvas.arrows(row, colors.down, colors.up)
            row += 1

    def _now(self, colors):
        """速率、设备, 以及快到期或读不到的证书: [(名称, 内容, 右侧的补充, 颜色)]"""
        node, rows = self.node, []
        if self.cert:
            left = days_left(self.cert[1])
            if left is None or left <= CERT_WARN_DAYS:
                text = tr('读不到') if left is None else tr('已过期') if left < 0 else tr('还有 {n} 天到期').format(n=left)
                rows.append((tr('证书'), text, '', colors.bad if left is None or left < 0 else colors.warn))
        if not node.count:
            idle = tr('没有人在用') if node.count is not None else tr('UDP 节点, 开启实时数据后才看得到')
            return [*rows, (tr('现在'), idle, '', colors.muted)]
        total = tr('{n} 个连接').format(n=node.count)
        moving = node.down or node.up
        rows.append((tr('现在'), f"↓ {human_rate(node.down)}  ↑ {human_rate(node.up)}" if moving else total,
                     total if moving else '', colors.heading))
        room = 3 if len(rows) == 1 else 2
        shown = self.sources[:room if len(self.sources) <= room else room - 1]
        for index, (address, count, rate) in enumerate(shown):
            note = human_rate(rate) if rate else tr('{n} 个连接').format(n=count)
            rows.append((tr('设备') if index == 0 else '', address, note, colors.text))
        if len(self.sources) > len(shown):
            rows.append(('', tr('还有 {n} 台').format(n=len(self.sources) - len(shown)), '', colors.muted))
        return rows
