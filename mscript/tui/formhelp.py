"""填表时右侧的说明: 当前这一项是什么、可以怎么选, 以及部署后会得到什么"""

from __future__ import annotations

from mscript.i18n import tr

from rich.cells import cell_len

from .cells import BOLD
from .panels import ActionPanel, level_color

# 并排显示的选项使用的短名称: 字段 → {取值: 名称}
SHORT = {
    'method': {'systemd': "systemd", 'docker': "Docker"},
    'security_mode': {'reality': "Reality", 'tls': "TLS", 'camouflage': tr('TLS 伪装'), 'none': tr('不加密')},
    'cert_type': {'acme': tr('正式证书'), 'self-signed': tr('自签证书')},
    'cert_mode': {'domain': tr('域名证书'), 'ip': tr('IP 证书'), 'self-signed': tr('自签证书'), 'none': tr('不加密')},
    'camouflage_kind': {'shadow-tls': "ShadowTLS", 'jls': "JLS", 'restls': "Restls"},
    'transport': {'tcp': "TCP", 'ws': "WS", 'grpc': "gRPC", 'xhttp': "XHTTP"},
    'bbr_profile': {'conservative': tr('保守'), 'standard': tr('标准'), 'aggressive': tr('激进')},
    'congestion_controller': {'bbr': "bbr", 'cubic': "cubic", 'new_reno': "new_reno"},
    'masquerade_kind': {'none': tr('不伪装'), 'proxy': tr('别的网站'), 'file': tr('本地网页')},
    'mieru_transport': {'TCP': "TCP", 'UDP': "UDP"},
    'rtt_mode': {'0rtt': "0-RTT", '1rtt': "1-RTT"},
    'obfs_mode': {'http': "HTTP", 'tls': "TLS"},
    'plugin': {'none': tr('不加'), 'obfs': "obfs", 'shadow-tls': "ShadowTLS", 'jls': "JLS", 'restls': "Restls", 'kcp': "KCP"},
    'obfs': {'none': tr('不加'), 'http': "HTTP", 'tls': "TLS", 'shadow-tls': "ShadowTLS", 'jls': "JLS", 'restls': "Restls"},
    'version': {4: "v4", 5: "v5", 6: "v6"},
    'key_type': {'keypair': tr('密钥对'), 'uuid': "UUID"},
    'enable_h3': {True: "HTTP/3", False: "HTTP/2"},
    'device': {'phone': tr('手机 / 平板'), 'pc': tr('电脑'), 'router': tr('路由器'), 'other': tr('其它')},
    'template': {'standard': tr('常用分流'), 'minimal': tr('精简分流'), 'global': tr('全局代理')},
    'dns_mode': {'fake-ip': "fake-ip", 'redir-host': "redir-host"},
}

AUTO = tr('留空会自动生成。')
# 字段 → 说明; 或 (说明, {取值: 说明}) / (说明, ((可以填的内容, 说明), ...))
HELP = {
    'method': (tr('mihomo 用哪种方式运行。没有特别的需要就用 systemd。'),
               {'systemd': tr('直接装在系统里, 占用少'), 'docker': tr('放在容器里运行, 服务器上要有 Docker')}),
    'name': tr('给你自己看的名字, 不用改。和已有的同协议节点同名时, 会替换掉那个节点。'),
    'port': (tr('客户端连接服务器时敲的门牌号。443 是网站最常用的端口, 最不显眼, 空着就用它。'),
             ((443, tr('推荐')), (8443, tr('443 被占用时用')))),
    'security_mode': (tr('决定别人能不能看出这是代理。'),
                      {'reality': tr('借用一个大网站的样子, 不用域名和证书'), 'tls': tr('用自己的域名和证书, 可以经过 CDN'),
                       'camouflage': tr('套一层 ShadowTLS 之类的伪装, 不用证书'), 'none': tr('不加密外层, 一般配合 CDN 使用')}),
    'domain': tr('已经解析到这台服务器的域名。没有域名时可以填服务器的 IP, 并在下面选自签证书。'),
    'cert_type': (tr('用什么证书来证明「这就是那个域名」。'),
                  {'acme': tr('自动申请和续期; 要有域名, 还要放行 80 端口'), 'self-signed': tr('马上能用, 但客户端要允许不安全的证书')}),
    'email': tr('申请证书时要登记一个邮箱, 填常用的就行。'),
    'ech': tr('把真正的域名也加密起来, 别人只能看到外层的域名。客户端要支持才能用, 不确定就关着。'),
    'ech_public_name': tr('别人能看到的那个域名, 默认就好。'),
    'reality_target': (tr('别人探测你的服务器时, 会看到这个网站的内容。挑一个国外的大网站, 要支持 TLS 1.3, 而且不会跳转到别的域名。'),
                       (("www.microsoft.com", ''), ("www.apple.com", ''), ("dl.google.com", ''))),
    'camouflage_kind': (tr('用哪种办法借用别的网站的样子。客户端要支持同一种。'), {'shadow-tls': tr('支持的客户端最多')}),
    'camouflage_target': (tr('连接时借用哪个网站的样子。要支持 TLS 1.3, 这台服务器也要能访问它。'),
                          (("www.microsoft.com", ''), ("www.apple.com", ''))),
    'target': tr('没通过认证的访问会被转给这个网站, 它要支持 HTTP/3。'),
    'transport': (tr('数据用什么方式送出去。不经过 CDN 就用 TCP。'),
                  {'tcp': tr('直连, 最快'), 'ws': tr('可以经过 CDN, 支持的客户端最多'), 'grpc': tr('可以经过 CDN, 多个请求共用一条连接'),
                   'xhttp': tr('可以经过 CDN, 比较新, 客户端要支持')}),
    'path': tr('网址里的路径, 两端一样就行。') + AUTO,
    'service_name': tr('gRPC 的服务名, 两端一样就行。') + AUTO,
    'cdn': tr('开启后客户端连的是 CDN 的域名, 服务器 IP 不会暴露; 速度取决于 CDN。'),
    'cdn_domain': tr('已经在 CDN(如 Cloudflare)上打开代理, 并且指向这台服务器的域名。'),
    'mux': tr('把多个连接合并成一条, 打开网页时更快; 下载大文件时可能反而变慢。'),
    'brutal': tr('不管丢不丢包, 都按固定的速度发送。要先在服务器上装好 tcp-brutal 内核模块, 否则客户端连不上。'),
    'brutal_up': tr('服务器的上传带宽, 按套餐填。填得比实际大反而会变慢。'),
    'brutal_down': tr('服务器的下载带宽, 按套餐填。'),
    'uuid': tr('相当于密码, 知道它的人就能用这个节点。') + AUTO,
    'password': tr('知道它的人就能用这个节点。') + AUTO,
    'psk': tr('相当于密码, 知道它的人就能用这个节点。') + AUTO,
    'username': tr('和密码配对使用, 默认就好。'),
    'up_mbps': tr('服务器的上传带宽, 决定客户端下载能有多快。按套餐填, 填得太大反而会丢包变慢。'),
    'down_mbps': tr('服务器的下载带宽, 决定客户端上传能有多快。按套餐填。'),
    'ignore_client_bandwidth': tr('开启后不听客户端报的带宽, 由服务器自己判断能跑多快。'),
    'bbr_profile': (tr('网络拥挤时抢带宽的程度。'), {'conservative': tr('让着别的连接'), 'standard': tr('推荐'),
                                                  'aggressive': tr('抢得更凶, 可能影响服务器上的其它服务')}),
    'congestion_controller': (tr('网络拥挤时怎样调整速度。'), {'bbr': tr('推荐, 适合大多数线路'), 'cubic': tr('系统传统的算法'),
                                                          'new_reno': tr('更保守')}),
    'obfs_password': tr('打乱流量时用的密码。') + AUTO,
    'masquerade_kind': (tr('别人用浏览器打开这个端口时看到什么。'),
                        {'none': tr('显示 404'), 'proxy': tr('显示另一个网站的内容'), 'file': tr('显示服务器上的网页文件')}),
    'cipher': tr('2022 开头的更安全, 要用较新的客户端; 很旧的客户端选 aes-128-gcm。'),
    'user_count': tr('填 0 只有一个密码; 填几就生成几个密码, 可以分给不同的人。'),
    'plugin': (tr('要不要再套一层伪装。'), {'none': tr('直接传输'), 'obfs': tr('把流量装成 HTTP 或 TLS, 比较老'),
                                          'shadow-tls': tr('推荐, 借用真实网站的样子'), 'kcp': tr('走 UDP 加速, 比较费流量')}),
    'version': tr('要和客户端里选的版本一样。'),
    'mieru_transport': (tr('走 TCP 还是 UDP。'), {'TCP': tr('推荐'), 'UDP': tr('TCP 被限制时再用')}),
    'enable_h3': (tr('优先用哪种方式传输。'), {True: tr('走 UDP, 丢包时更快'), False: tr('走 TCP, UDP 被限制时用')}),
}
# 含义不同的同名字段: (协议, 字段) → 说明
SPECIAL = {
    ('hysteria2', 'obfs'): tr('把 QUIC 流量打乱。只在网络专门限制 QUIC 时才需要, 开启后不能再用 HTTP/3 伪装。'),
    ('snell', 'obfs'): (tr('要不要再套一层伪装。'), {'none': tr('直接传输'), 'shadow-tls': tr('借用真实网站的样子')}),
}


DNS, TUN, SNIFF, GROUP, TEST, PROVIDER, RULE_SET, RULE = ("DNS", "TUN", tr('嗅探'), tr('代理组'), tr('测速'), tr('代理集合'),
                                                          tr('规则集合'), tr('规则'))
# 配置模块的表单: (分组, 字段) 或 字段 → 说明; 字段自己已经有说明时不使用
SETTINGS = {
    'cert_mode': (tr('设备来取配置时, 怎样不让别人看到内容。配置里有全部节点的密码。'),
                  {'domain': tr('推荐; 要有指向这台服务器的域名, 会自动申请和续期'), 'ip': tr('没有域名时用; 要有公网 IP, 几天自动续期一次'),
                   'self-signed': tr('马上能用, 但客户端要关闭证书校验, 有风险'),
                   'none': tr('只能在信任的局域网里用; 用 HTTP 传输, 同一个网络里的人都能看到内容')}),
    'mode': tr('rule 按规则分流, 一般用这个; global 全部走同一条线路; direct 全部直接访问。'),
    'log-level': tr('日志写得多详细。平时用 info; 只想看问题用 warning。选 silent 就看不到报错了。'),
    'allow-lan': tr('允许别的机器使用这台服务器的本地代理端口。只提供节点的话不需要, 开了要注意安全。'),
    'unified-delay': tr('测速时去掉握手的时间, 数字更适合互相比较, 不影响实际速度。'),
    'tcp-concurrent': tr('一个域名有好几个 IP 时同时去连, 用最快连上的那个。'),
    'keep-alive-interval': tr('隔多久发一次保持连接的信号, 留空用默认值。'),
    'geo-auto-update': tr('定期下载新的 IP 和域名归属数据, GEOIP 和 GEOSITE 规则会用到。'),
    (DNS, 'enable'): tr('让 mihomo 自己查询域名。只提供节点的话不一定要开; 想指定用哪些 DNS 服务器时再开。'),
    (DNS, 'listen'): tr('要不要给别的机器提供 DNS 服务, 一般留空。'),
    (DNS, 'ipv6'): tr('查询域名时要不要 IPv6 地址。服务器没有 IPv6 就关着。'),
    'enhanced-mode': tr('redir-host 返回真实的 IP, 服务器用这个; fake-ip 先返回假的 IP, 主要给客户端用。'),
    'fake-ip-range': tr('假 IP 使用的地址段, 默认就好。'),
    'fake-ip-filter': tr('这些域名返回真实的 IP, 比如局域网设备和校对时间的服务。'),
    'use-hosts': tr('查询之前先看配置里 hosts 写的对应关系。'),
    'use-system-hosts': tr('查询之前先看系统的 /etc/hosts 文件。'),
    'fallback': tr('觉得查到的结果不可信时改用这些服务器, 一般留空。'),
    'proxy-server-nameserver': tr('只用来查询线路服务器自己的域名。'),
    'direct-nameserver': tr('直接访问的网站用它们来查询。'),
    (TUN, 'enable'): tr('开启后, 这台服务器上所有程序的流量都会经过 mihomo。只提供节点的话不用开; 远程服务器开启前, 先确认断线了还有别的办法登录。'),
    'stack': tr('处理流量的方式, mixed 适合大多数情况。'),
    'device': tr('虚拟网卡的名字, 留空自动取一个。'),
    'auto-route': tr('自动把系统的流量导进来。关掉的话要自己设置路由。'),
    'auto-redirect': tr('用 nftables 转发 TCP 流量, 速度更快。'),
    'auto-detect-interface': tr('有好几张网卡时, 自动选能上网的那张。'),
    'strict-route': tr('不让流量绕过 TUN, 可能影响服务器上的其它网络服务。'),
    'dns-hijack': tr('发到这些地址的 DNS 查询都交给 mihomo 处理。'),
    'mtu': tr('一个数据包最大多少字节, 留空用默认值。'),
    (SNIFF, 'enable'): tr('有些连接只带着 IP。开启后会从流量里认出域名, 按域名写的规则才能生效。'),
    'force-dns-mapping': tr('对 redir-host 查到的 IP, 也再认一次域名。'),
    'parse-pure-ip': tr('只有 IP 的连接也尝试认出域名, 建议开启。'),
    'override-destination': tr('用认出的域名重新连接, 而不是原来的 IP。'),
    'http-ports': tr('在这些端口上按 HTTP 的格式去认。'),
    'tls-ports': tr('在这些端口上按 HTTPS 的格式去认。'),
    'quic-ports': tr('在这些端口上按 HTTP/3 的格式去认。'),
    'force-domain': tr('访问这些域名时总是重新认一次。'),
    'skip-domain': tr('认出这些域名时忽略结果, 避免有些应用出错。'),
    (GROUP, 'type'): tr('select 自己手动选; url-test 自动用最快的; fallback 前面的不能用了就换下一条; load-balance 把流量分到几条线路上。'),
    'include_all': tr('不用一个个勾选, 以后新增的线路也会自动加进来。'),
    'exclude_filter': tr('名称符合的不使用, 用正则表达式书写。'),
    (TEST, 'url'): tr('测速时访问的网址, 默认就好。'),
    (TEST, 'interval'): tr('隔多少秒测一次。'),
    'lazy': tr('没有人在用的时候不测速, 省一点流量。'),
    'hidden': tr('在客户端的面板里不显示这个组。'),
    (PROVIDER, 'type'): tr('从网址下载, 还是读取服务器上的文件。'),
    (RULE_SET, 'type'): tr('从网址下载, 读取服务器上的文件, 或者直接写在配置里。'),
    'behavior': tr('名单里写的是什么: 域名、IP 网段, 还是完整的规则。'),
    (RULE_SET, 'format'): tr('文件的格式, 看下载地址的结尾: .mrs 选 mrs, .yaml 选 yaml, 每行一条的选 text。'),
    (RULE, 'type'): tr('按什么来判断: 域名、IP、端口, 或者别人整理好的名单(RULE-SET)。'),
    (RULE, 'target'): tr('符合的流量从哪里出去。REJECT 表示直接拦掉。'),
    (RULE, 'rule_set'): tr('用哪一份名单。没有合适的话, 先到「规则集合」里添加。'),
}


def help_for(protocol, field):
    """字段的说明: (文字, {取值: 说明} 或 ((内容, 说明), ...)); 不是部署表单时使用字段自己的说明"""
    if protocol is None:
        entry = field.help or SETTINGS.get((field.section, field.key)) or SETTINGS.get(field.key) or plain_help(field)
        return entry if isinstance(entry, tuple) else (entry, {})
    entry = SPECIAL.get((protocol.key, field.key)) or HELP.get(field.key)
    if entry is None:
        return field.help or plain_help(field), {}
    return entry if isinstance(entry, tuple) else (entry, {})


def plain_help(field):
    """没有专门说明的字段"""
    if field.path is None:
        return tr('默认就好, 不用改。')
    return tr('必须填写。') if field.required else tr('不确定的话不用改, 会使用 mihomo 的默认值。')


class FieldPanel(ActionPanel):
    """当前这一项的说明、可以选的内容和检查结果; 点击例子可以直接填入"""

    def __init__(self, protocol, **kwargs):
        super().__init__(**kwargs)
        self.protocol = protocol
        self.field = self.finding = None
        self.values, self.examples = {}, ()

    def show(self, field, values, finding=None):
        self.field, self.values, self.finding = field, values, finding
        self.repaint()

    def draw(self, canvas, colors):
        self.zones, self.examples = [], ()
        if self.field is None:
            return
        field, width = self.field, canvas.width
        text, options = help_for(self.protocol, field)
        canvas.text(1, 0, field.label, colors.heading, flags=BOLD)
        row = canvas.paragraph(1, 2, width - 4, text, colors.text) + 1
        if field.path or self.protocol is None and field.load is None:
            row = canvas.paragraph(1, row, width - 2, tr('配置项 {name}').format(name=".".join(field.path or (field.key,))), colors.faint) + 1
        if self.finding and self.finding.level != 'busy' and self.finding.detail:
            symbol, tint = ("✓", colors.ok) if self.finding.level == 'ok' else ("▲", level_color(colors, self.finding.level))
            canvas.text(1, row, symbol, tint, flags=BOLD)
            row = canvas.paragraph(3, row, width - 4, f"{self.finding.text}: {self.finding.detail}", tint) + 1
        if field.kind == 'select':
            self._draw_options(canvas, colors, row, options if isinstance(options, dict) else {})
        elif field.kind == 'multi':
            labels = dict(field.options(self.values))
            chosen = [str(labels.get(value, value)) for value in self.values.get(field.key) or []]
            canvas.text(1, row, tr('已选 {n} 个').format(n=len(chosen)) if chosen else tr('还没有选, 按空格勾选'), colors.muted)
            canvas.paragraph(1, row + 1, width - 2, ", ".join(chosen), colors.heading, limit=max(canvas.height - row - 1, 1))
        elif options:
            canvas.text(1, row, tr('可以填'), colors.muted)
            self.examples = tuple(value for value, _ in options)
            size = max(cell_len(str(value)) for value, _ in options) + 2
            for index, (value, note) in enumerate(options):
                y = row + 1 + index
                on = str(self.values.get(field.key)) == str(value)
                canvas.text(1, y, "●" if on else "○", colors.focus if on else colors.faint)
                canvas.text(3, y, str(value), colors.heading, flags=BOLD if on else 0)
                canvas.text(3 + size, y, note, colors.muted, width=width - size - 4)
                self.zone(1, y, width - 2, f"example({index})", tr('点一下填入'))

    def _draw_options(self, canvas, colors, row, notes):
        """每个选项一行: 名称和说明, 当前选中的标出"""
        field, width, current = self.field, canvas.width, self.values.get(self.field.key)
        short = SHORT.get(field.key, {})
        options = field.options(self.values)
        size = min(max((cell_len(str(short.get(value, label))) for value, label in options), default=4), width // 2)
        for value, label in options:
            if row >= canvas.height:
                return
            on, name = value == current, str(short.get(value, label))
            canvas.text(1, row, "●" if on else "○", colors.focus if on else colors.faint)
            canvas.text(3, row, name, colors.heading if on else colors.text, flags=BOLD if on else 0, width=width - 4)
            note = notes.get(value, label if value in short and label != name else '')
            row = canvas.paragraph(5 + size, row, width - size - 6, note, colors.muted, limit=3) if note else row + 1


class OutcomePanel(ActionPanel):
    """部署后会得到什么, 以及对现有节点的影响"""

    def __init__(self, title=tr('部署后会得到'), **kwargs):
        super().__init__(**kwargs)
        self.title = title
        self.rows, self.notes = [], []

    def show(self, rows, notes):
        """
        Args:
            rows: [(名称, 内容)]
            notes: 需要留意的影响 [(级别, 文字)]
        """
        self.rows, self.notes = rows, notes
        self.repaint()

    def draw(self, canvas, colors):
        self.zones = []
        width, row = canvas.width, 2
        canvas.text(1, 0, self.title, colors.heading, flags=BOLD)
        size = max([cell_len(label) for label, _ in self.rows] + [4]) + 2
        for label, value in self.rows:
            canvas.text(1, row, label, colors.faint)
            row = canvas.paragraph(1 + size, row, width - size - 2, value, colors.text, limit=2)
        for level, text in self.notes:
            if row + 1 < canvas.height:
                canvas.text(1, row + 1, "▲" if level in ('warn', 'bad') else "·", level_color(colors, level), flags=BOLD)
                row = canvas.paragraph(3, row + 1, width - 4, text, colors.text if level == 'info' else level_color(colors, level),
                                       limit=max(canvas.height - row - 1, 1)) - 1 + (len(self.notes) > 1)
