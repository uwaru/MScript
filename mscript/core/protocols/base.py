"""协议的公共部分

每个协议是 Protocol 的一个子类实例, 提供以下纯函数:
    form_fields()                    部署表单的字段定义(见 core.forms)
    key_requests(values)             按表单取值需要生成的密钥
    options_from_form(values, keys)  表单取值 + 已生成的密钥 → 选项字典
    make_options(...)                把取值组装成选项字典(补默认值/随机值, 推导派生字段, 校验)
    build_listener(opts)             服务端 config.yaml 中的 listener
    build_client(opts, ip)           客户端配置: proxies / 分享链接 / 其它格式 / 提示

可选的 'name' 键用于自定义 listener 名称(默认使用 listener_name)。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field

from .. import forms, validators
from ..errors import ValidationError
from ..ports import LISTENER_TRANSPORTS, listener_transports


@dataclass
class ClientArtifacts:
    """部署完成后给用户的客户端配置

    Attributes:
        title: 标题, 如 "Vless (Reality 模式)"
        proxies: mihomo proxy 字典列表(多用户时有多个)
        uris: 分享链接, 没有通用格式时为空
        extras: 其它格式, 如 {'Surge': '...'}
        notes: 需要提醒用户的说明
        firewall: 需要在防火墙放行的传输层协议, 如 ('tcp',)
    """
    title: str
    proxies: list
    uris: list = field(default_factory=list)
    extras: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    firewall: tuple = ('tcp',)

    def to_dict(self):
        return {
            'title': self.title,
            'proxies': self.proxies,
            'uris': list(self.uris),
            'extras': dict(self.extras),
            'notes': list(self.notes),
            'firewall': list(self.firewall),
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            title=data.get('title', ''),
            proxies=list(data.get('proxies') or []),
            uris=list(data.get('uris') or []),
            extras=dict(data.get('extras') or {}),
            notes=list(data.get('notes') or []),
            firewall=tuple(data.get('firewall') or ('tcp',)),
        )


class Protocol:
    """协议基类(子类只需覆盖类属性和 build_* / summary / make_options)"""

    key = ''               # 稳定的协议 ID, 写入状态文件
    name = ''              # 显示名称
    description = ''       # 一句话说明
    listener_name = ''     # 默认 listener 名称
    listener_type = ''     # config.yaml 中 listener 的 type
    security_modes = ()    # 可选的安全模式; 空表示协议不使用通用安全层
    transports = {}        # 安全模式 → 可选传输层(第一个为默认); 没有列出的模式只能走 TCP
    supports_mux = False   # 是否可选 sing-mux 多路复用
    supports_brutal = True  # 启用多路复用时是否可选 TCP Brutal
    short_id_length = 16   # Reality ShortID 长度
    form_options = {}      # 表单字段 → 选项名称: 内容相同、可以直接还原的字段
    user_option = None     # 用户名所在的选项, None 表示用户名固定
    secret_option = None   # 每个用户自己的密码或 UUID 所在的选项, None 表示不能增加用户

    # ---------------------------------------------------------------- 名称

    def name_of(self, opts):
        """该选项对应的 listener 名称"""
        return opts.get('name') or self.listener_name

    def matches(self, listener):
        """listener 是否由该协议生成(按类型判断, 子类可细化)"""
        return listener.get('type') == self.listener_type

    # ---------------------------------------------------------------- 能力

    def transport_choices(self, security_mode=None):
        """某个安全模式下可选的传输层"""
        return tuple(self.transports.get(security_mode, ('tcp',)))

    def port_transports(self, values):
        """按表单取值, listener 将要监听的传输层协议(用于端口冲突检查)"""
        return LISTENER_TRANSPORTS.get(self.listener_type, ('tcp', 'udp'))

    # ---------------------------------------------------------------- 表单

    def form_fields(self):
        """部署表单: 基本设置 → 安全层 → 传输层 → 多路复用 → 协议参数"""
        return (forms.basic_fields(self) + forms.security_fields(self) + forms.transport_fields(self)
                + forms.mux_fields(self, self.mux_available) + self.extra_fields())

    def extra_fields(self):
        """协议专用字段"""
        return []

    def mux_available(self, values):
        """当前取值下能否启用多路复用"""
        return True

    def key_requests(self, values):
        """需要生成的密钥, 如 [('reality',), ('ech', 外层 SNI)]"""
        return forms.security_key_requests(self, values) + self.extra_key_requests(values)

    def extra_key_requests(self, values):
        return []

    def options_from_form(self, values, keys):
        """表单取值 + 已生成的密钥 → 选项字典(经过 make_options 校验)

        Args:
            values: 显示中的字段的取值(forms.visible_values)
            keys: key_requests 对应的生成结果, 如 {'reality': (私钥, 公钥), 'ech': (私钥, config) 或 None}
        """
        raise NotImplementedError

    def form_values(self, opts):
        """选项字典 → 表单取值(编辑已部署的节点)"""
        values = {'name': self.name_of(opts), 'port': opts['port'], **forms.security_values(opts.get('security')),
                  **forms.transport_values(opts.get('transport')), **(forms.mux_values(opts.get('mux')) if self.supports_mux else {})}
        for key, option in self.form_options.items():
            value = opts.get(option)
            values[key] = ('standard' if key == 'bbr_profile' else '') if value is None else value
        return values

    def kept_keys(self, opts):
        """编辑节点时沿用的密钥, 与 key_requests 的结果合并后传给 options_from_form"""
        sec, keys = opts.get('security') or {}, {}
        if sec.get('mode') == 'reality':
            keys.update(reality=(sec['private_key'], sec['public_key']), short_id=sec['short_id'])
        elif sec.get('mode') == 'camouflage':
            keys['camouflage'] = sec['camouflage']
        elif sec.get('ech'):
            keys.update(ech=(sec['ech']['key'], sec['ech']['config']), ech_name=sec['ech']['public_name'])
        return keys

    def edit_fields(self):
        """编辑节点时的表单: 与部署表单相同, 只有不能从选项还原的字段需要换成别的写法"""
        return self.form_fields()

    def form_name(self, values):
        """表单中的节点名称; 与默认名称相同时返回 None(选项中不写 name)"""
        name = forms.text(values, 'name')
        return name if name and name != self.listener_name else None

    @staticmethod
    def form_port(values):
        return forms.parse_int(values['port'])

    # ---------------------------------------------------------------- 需要子类实现

    def build_listener(self, opts):
        raise NotImplementedError

    def build_client(self, opts, public_ip):
        raise NotImplementedError

    def summary(self, opts):
        raise NotImplementedError

    # ---------------------------------------------------------------- 校验

    def validate(self, opts):
        """返回错误说明列表, 合法时为空; 子类在 _validate 中补充协议专用的检查"""
        errors = []
        error = validators.port_error(opts.get('port'))
        if error:
            errors.append(error)
        sec = opts.get('security')
        if self.security_modes:
            if not sec or sec.get('mode') not in self.security_modes:
                errors.append(tr('{name} 不支持该安全模式').format(name=self.name))
            elif sec['mode'] == 'tls':
                errors.extend(_tls_errors(sec))
        transport = opts.get('transport')
        if isinstance(transport, dict):  # Mieru 的 transport 是 'TCP'/'UDP' 字符串, 不在这里检查
            mode = sec.get('mode') if sec else None
            if transport.get('type') not in self.transport_choices(mode):
                errors.append(tr('{name} 在当前安全模式下不支持 {v0} 传输层').format(name=self.name, v0=transport.get('type')))
            cdn = transport.get('cdn')
            if cdn:
                if transport.get('type') not in ('ws', 'grpc', 'xhttp') or mode not in ('tls', 'none', None):
                    errors.append(tr('只有 WS / gRPC / XHTTP 传输层(TLS 或无 TLS)可以经过 CDN'))
                else:
                    error = validators.domain_error(cdn)
                    if error:
                        errors.append(tr('CDN 域名: {error}').format(error=error))
        mux = opts.get('mux')
        if mux:
            if not self.supports_mux:
                errors.append(tr('{name} 不支持多路复用').format(name=self.name))
            elif mux.get('brutal') and not self.supports_brutal:
                errors.append(tr('{name} 不支持 TCP Brutal').format(name=self.name))
        errors.extend(self._validate(opts))
        return errors

    def _validate(self, opts):
        return []

    def check(self, opts):
        """校验选项, 不合法时抛 ValidationError; 返回 opts 方便链式调用"""
        errors = self.validate(opts)
        if errors:
            raise ValidationError(errors)
        return opts

    # ---------------------------------------------------------------- 便捷方法

    def ports(self, opts):
        """(端口, 实际监听的传输层协议), 用于端口冲突检查"""
        return opts['port'], listener_transports(self.build_listener(opts))


def _tls_errors(sec):
    errors = []
    error = validators.domain_error(sec.get('domain') or '')
    if error:
        errors.append(error)
    if not sec.get('use_self_signed'):
        error = validators.email_error(sec.get('email') or '')
        if error:
            errors.append(error)
    return errors


def credential_error(value, label):
    """用户名/密码等不能为空"""
    if value is None or str(value) == '':
        return tr('{label}不能为空').format(label=label)
    return None
