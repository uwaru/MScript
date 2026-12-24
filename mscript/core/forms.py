"""表单字段定义

协议用 Field 列表声明部署时需要填写的内容, 界面层据此生成表单:
    kind='text'   → str      kind='int'  → int
    kind='select' → 选项值    kind='bool' → bool
    kind='list'   → [str]    (输入框中用 sep 分隔, 默认逗号)
    kind='multi'  → [选项值]  (多选, 保持选择的顺序)
    kind='area'   → str      (多行文字)
    kind='map'    → str      (每行一项 "名称: 内容", 用 parse_map 解析)
    kind='yaml'   → str      (一段 YAML, 用于嵌套很深的少见设置)
list 的 sep 为换行时用多行输入框, 每行一项。
字段可以按其它字段的当前值决定是否显示(visible)和可选项(choices)。
本模块还提供各协议共用的字段组(部署方式/名称/端口、安全层、传输层、多路复用)以及对应的选项构造函数。
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field, replace
from typing import Any, Callable, Optional

from . import gen, security, transport as tp, validators, yamlio
from .errors import ConfigError
from .ports import find_port_conflict

SECTION_BASIC = tr('基本设置')
SECTION_SECURITY = tr('安全层')
SECTION_TRANSPORT = tr('传输层')
SECTION_MUX = tr('多路复用')
SECTION_PROTOCOL = tr('协议参数')

METHOD_CHOICES = (
    ('systemd', tr('直接部署 (systemd 服务)')),
    ('docker', tr('Docker 部署 (容器化)')),
)
CERT_CHOICES = (
    ('acme', tr('acme.sh 申请正式证书 (需要域名解析到本机, 开放 80 端口)')),
    ('self-signed', tr('自签证书 (客户端需要跳过证书验证)')),
)
RANDOM_PLACEHOLDER = tr('留空随机生成')
TEXT_KINDS = ('text', 'area', 'map', 'yaml')


@dataclass
class Field:
    """一个表单字段

    Attributes:
        default: 默认值, 或 default(ctx) 计算默认值
        choices: select 的可选项 [(值, 说明)], 或 choices(values) 按当前取值计算
        visible: visible(values) 为假时隐藏该字段(隐藏的字段不校验、不取值)
        check: check(value, values, ctx) 返回错误说明, 合法时返回 None
        required: text / list / multi 字段是否必填
        needed: needed(values) 为真时必须填写, 用于由其它字段决定的必填项
        optional: int 字段允许留空(取值为 None)
        path: 在配置条目中的位置, 如 ('ws-opts', 'path'); None 表示就是 key
        codec: 配置中的内容与表单取值的转换方式, 见 core.options
        advanced: 少用的设置, 打开「显示全部设置」或配置中已经有时才显示
        load: load(条目) 计算取值, 用于不直接对应某个位置的字段
        apply: apply(条目, 取值) 修改条目, 与 load 配合使用
    """
    key: str
    label: str
    kind: str = 'text'
    default: Any = None
    choices: Any = ()
    placeholder: str = ''
    help: str = ''
    section: str = SECTION_PROTOCOL
    visible: Optional[Callable[[dict], bool]] = None
    check: Optional[Callable[[Any, dict, 'FormContext'], Optional[str]]] = None
    required: bool = False
    needed: Optional[Callable[[dict], bool]] = None
    optional: bool = False
    sep: str = ','
    path: Optional[tuple] = None
    codec: str = ''
    advanced: bool = False
    load: Optional[Callable[[dict], Any]] = None
    apply: Optional[Callable[[dict, Any], None]] = None

    @property
    def multiline(self):
        return self.kind in ('area', 'map', 'yaml') or self.kind == 'list' and self.sep == '\n'

    def is_visible(self, values):
        return self.visible is None or bool(self.visible(values))

    def options(self, values):
        choices = self.choices(values) if callable(self.choices) else self.choices
        return list(choices)

    def initial(self, ctx):
        return self.default(ctx) if callable(self.default) else self.default


@dataclass
class FormContext:
    """校验和默认值需要的环境信息

    Attributes:
        listeners: config.yaml 中已有的 listener
        deployment: 当前部署方式('systemd' / 'docker' / None)
        random_port: 返回一个未被占用的随机端口
        editing: 正在编辑的节点名称, 检查端口冲突时跳过它自己
    """
    listeners: list = field(default_factory=list)
    deployment: Optional[str] = None
    random_port: Callable[[], int] = lambda: 20000
    editing: str = ''


# ============================= 取值与校验 =============================

def initial_values(fields, ctx):
    """所有字段的初始值; select 没有默认值时取第一个选项"""
    values = {}
    for f in fields:
        value = f.initial(ctx)
        if f.kind == 'select':
            options = [v for v, _ in f.options(values)]
            if value not in options:
                value = options[0] if options else None
        elif f.kind == 'bool':
            value = bool(value)
        elif f.kind in TEXT_KINDS and value is None:
            value = ''
        elif f.kind == 'list':
            value = parse_list(value, f.sep)
        elif f.kind == 'multi':
            options = [v for v, _ in f.options(values)]
            value = [v for v in (value or []) if v in options]
        values[f.key] = value
    return values


def keep_current(fields, values):
    """编辑已有内容时, 让表单能显示和保留原来的取值

    不在可选项里的取值加为一个选项; 列表中的某一项含有分隔符时改为每行一项, 内容有多行时改用多行输入框。
    """
    result = []
    for f in fields:
        value = values.get(f.key)
        if f.kind in ('select', 'multi') and value is not None:
            known = [v for v, _ in f.options(values)]
            extra = [v for v in (value if f.kind == 'multi' else [value]) if v not in known]
            if extra:
                f = replace(f, choices=_with_extra(f, extra))
        elif f.kind == 'list' and any(f.sep in str(item) for item in value or []):
            f = replace(f, sep='\n')
        elif f.kind == 'text' and '\n' in str(value or ''):
            f = replace(f, kind='area')
        result.append(f)
    return result


def _with_extra(f, extra):
    labels = [(v, tr('不指定, 由 mihomo 决定') if v == '' else tr('{value} (配置中的值)').format(value=v)) for v in extra]

    def choices(values):
        options = f.options(values)
        known = [v for v, _ in options]
        return options + [(v, label) for v, label in labels if v not in known]
    return choices


def merge_changes(base, before, after):
    """只把表单中改过的内容写进原来的条目

    Args:
        base: 原来的条目
        before: 不做修改时表单得到的条目
        after: 修改后表单得到的条目
    """
    result = dict(base)
    for key in [*after, *(key for key in before if key not in after)]:
        if key in before and key in after and before[key] == after[key]:
            continue
        if key not in after:
            result.pop(key, None)
        elif isinstance(after[key], dict) and isinstance(result.get(key), dict):
            result[key] = merge_changes(result[key], before.get(key) or {}, after[key])
        else:
            result[key] = after[key]
    return result


def visible_fields(fields, values):
    return [f for f in fields if f.is_visible(values)]


def visible_values(fields, values):
    """只包含当前显示的字段的取值"""
    return {f.key: values.get(f.key) for f in visible_fields(fields, values)}


def parse_int(raw):
    """把输入框中的文本转换为整数; 无法转换时抛 ValueError"""
    if isinstance(raw, bool):
        raise ValueError(raw)
    if isinstance(raw, int):
        return raw
    return int(str(raw).strip())


def validate(fields, values, ctx):
    """校验所有显示中的字段, 返回 {字段: 错误说明}"""
    errors = {}
    for f in visible_fields(fields, values):
        error = validate_field(f, values, ctx)
        if error:
            errors[f.key] = error
    return errors


def validate_field(f, values, ctx):
    """校验单个字段, 合法时返回 None"""
    value = values.get(f.key)
    if f.needed and f.needed(values) and (value is None or value == [] or str(value).strip() == ''):
        return tr('不能为空')
    if f.kind == 'int':
        if f.optional and (value is None or str(value).strip() == ''):
            return None
        try:
            value = parse_int(value)
        except (TypeError, ValueError):
            return tr('请输入整数')
    elif f.kind == 'select':
        if value not in [v for v, _ in f.options(values)]:
            return tr('请选择一项')
    elif f.kind in TEXT_KINDS:
        value = (value or '').strip()
        if f.required and not value:
            return tr('不能为空')
        if not value:
            return None
        if f.kind == 'map':
            try:
                parse_map(value)
            except ValueError as e:
                return str(e)
        elif f.kind == 'yaml':
            try:
                yamlio.loads(value)
            except ConfigError as e:
                return tr('YAML 格式不正确: {e}').format(e=str(e).splitlines()[0])
    elif f.kind == 'list':
        value = parse_list(value, f.sep)
        if f.required and not value:
            return tr('不能为空')
    elif f.kind == 'multi':
        options = [v for v, _ in f.options(values)]
        value = list(value or [])
        if any(v not in options for v in value):
            return tr('包含无效的选项')
        if f.required and not value:
            return tr('至少选择一项')
    if f.check:
        return f.check(value, values, ctx)
    return None


def parse_list(raw, sep=','):
    """把用 sep 或换行分隔的文本转换为列表(去掉空白项); 已是列表时只去掉空白项"""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        items = [str(item) for item in raw]
    else:
        items = str(raw).replace('\n', sep).split(sep)
    return [item.strip() for item in items if item.strip()]


def parse_map(text):
    """多行 "名称: 内容" → {名称: 内容}; 名称里可以有冒号(如 geosite:cn), 这时后面的冒号要跟着空格

    Raises:
        ValueError: 有一行不是这种格式, 或名称重复
    """
    result = {}
    for line in str(text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        name, mark, value = line.partition(': ')
        if not mark:
            name, mark, value = (line[:-1], ':', '') if line.endswith(':') else line.partition(':')
        name = name.strip()
        if not mark or not name:
            raise ValueError(tr('「{line}」要写成 名称: 内容').format(line=line))
        if name in result:
            raise ValueError(tr('{name} 写了两次').format(name=name))
        result[name] = value.strip()
    return result


def format_map(items):
    """{名称: 内容} → 多行文字"""
    return "\n".join(f"{name}: {value}" for name, value in items.items())


def optional_int(values, key):
    """取 int 字段(optional)的值, 留空时为 None"""
    value = values.get(key)
    if value is None or str(value).strip() == '':
        return None
    return parse_int(value)


def text(values, key, default=''):
    """取 text 字段去掉首尾空白后的值"""
    return (values.get(key) or default).strip()


# ============================= 公共字段: 部署方式、名称、端口 =============================

def basic_fields(protocol):
    def name_check(value, values, ctx):
        for listener in ctx.listeners:
            if listener.get('name') == value and not protocol.matches(listener):
                return tr('名称已被 {v0} 类型的节点使用').format(v0=listener.get('type'))
        return None

    def port_check(value, values, ctx):
        error = validators.port_error(value)
        if error:
            return error
        transports = protocol.port_transports(values)
        conflict = find_port_conflict(value, transports, ctx.listeners, exclude_name=ctx.editing or text(values, 'name'))
        if conflict:
            return (tr('端口 {value}/{v0} 已被 {v1} ({v2}) 使用').format(value=value, v0='/'.join(transports), v1=conflict.get('name'), v2=conflict.get('type')))
        return None

    return [
        Field('method', tr('部署方式'), 'select', default=lambda ctx: ctx.deployment or 'systemd',
              choices=METHOD_CHOICES, section=SECTION_BASIC,
              help=tr('systemd 与 Docker 二选一, 切换时会自动移除另一种部署')),
        Field('name', tr('节点名称'), default=protocol.listener_name, required=True, section=SECTION_BASIC,
              help=tr('config.yaml 中 listener 的名称; 与已部署的同协议节点同名时替换该节点'), check=name_check),
        Field('port', tr('端口'), 'int', default=lambda ctx: ctx.random_port(), section=SECTION_BASIC,
              help=tr('默认是一个未被占用的随机端口'), check=port_check),
    ]


# ============================= 安全层 =============================

def target_error(value):
    """'host[:port]' 形式的伪装目标"""
    host, _, port = value.partition(':')
    error = validators.domain_error(host)
    if error:
        return error
    if port:
        return validators.port_error(port)
    return None


def security_mode(protocol, values):
    if not protocol.security_modes:
        return None
    return values.get('security_mode') or protocol.security_modes[0]


def security_fields(protocol):
    modes = protocol.security_modes
    if not modes:
        return []

    def mode_is(*names):
        return lambda values: security_mode(protocol, values) in names

    def tls_with(predicate):
        return lambda values: security_mode(protocol, values) == 'tls' and predicate(values)

    fields = []
    if len(modes) > 1:
        fields.append(Field('security_mode', tr('安全模式'), 'select', default=modes[0],
                            choices=[(m, security.SECURITY_LABELS[m]) for m in modes], section=SECTION_SECURITY))
    fields += [
        Field('domain', tr('域名'), required=True, section=SECTION_SECURITY, visible=mode_is('tls'),
              placeholder="proxy.example.com", help=tr('使用自签证书时可以填服务器 IP'),
              check=lambda v, values, ctx: validators.domain_error(v)),
        Field('cert_type', tr('证书'), 'select', default='acme', choices=CERT_CHOICES, section=SECTION_SECURITY,
              visible=mode_is('tls')),
        Field('email', tr('邮箱'), required=True, section=SECTION_SECURITY,
              visible=tls_with(lambda values: values.get('cert_type') == 'acme'),
              help=tr("用于注册 Let's Encrypt 账户和接收证书通知"),
              check=lambda v, values, ctx: validators.email_error(v)),
        Field('ech', tr('启用 ECH'), 'bool', default=False, section=SECTION_SECURITY, visible=mode_is('tls'),
              help=tr('加密 TLS 握手中的真实域名, 客户端需要支持 ECH')),
        Field('ech_public_name', tr('ECH 外层 SNI'), default=security.DEFAULT_ECH_PUBLIC_NAME, required=True,
              section=SECTION_SECURITY, visible=tls_with(lambda values: values.get('ech')),
              help=tr('握手中明文可见的域名'), check=lambda v, values, ctx: validators.domain_error(v)),
        Field('reality_target', tr('伪装域名'), default=security.DEFAULT_REALITY_TARGET, required=True,
              section=SECTION_SECURITY, visible=mode_is('reality'), help=tr('可带端口, 如 example.com:8443'),
              check=lambda v, values, ctx: target_error(v)),
        Field('camouflage_kind', tr('伪装方式'), 'select', default='shadow-tls',
              choices=list(security.CAMOUFLAGE_LABELS.items()), section=SECTION_SECURITY,
              visible=mode_is('camouflage')),
        Field('camouflage_target', tr('伪装网站'), default=security.DEFAULT_CAMOUFLAGE_TARGET, required=True,
              section=SECTION_SECURITY, visible=mode_is('camouflage'),
              help=tr('支持 TLS 1.3 的 HTTPS 网站, 服务器需要能访问它'), check=lambda v, values, ctx: target_error(v)),
    ]
    return fields


def security_key_requests(protocol, values):
    """安全层需要生成的密钥: [('reality',)] / [('ech', 外层 SNI)]"""
    mode = security_mode(protocol, values)
    if mode == 'reality':
        return [('reality',)]
    if mode == 'tls' and values.get('ech'):
        return [('ech', text(values, 'ech_public_name', security.DEFAULT_ECH_PUBLIC_NAME))]
    return []


def build_security(protocol, values, keys):
    """按表单取值和已生成的密钥构造安全层选项; ECH 密钥生成失败(keys['ech'] 为 None)时不启用 ECH"""
    mode = security_mode(protocol, values)
    if mode == 'tls':
        ech = None
        if values.get('ech') and keys.get('ech'):
            key, config = keys['ech']
            ech = security.ech(text(values, 'ech_public_name', security.DEFAULT_ECH_PUBLIC_NAME), key, config)
        self_signed = values.get('cert_type') == 'self-signed'
        return security.tls(text(values, 'domain'), self_signed, text(values, 'email') or None, ech=ech)
    if mode == 'reality':
        private_key, public_key = keys['reality']
        return security.reality(text(values, 'reality_target'), private_key, public_key,
                                keys.get('short_id') or gen.short_id(protocol.short_id_length))
    if mode == 'camouflage':
        kind = values.get('camouflage_kind') or 'shadow-tls'
        return security.camouflage(kind, text(values, 'camouflage_target'), kept_password(keys, kind))
    return security.none()


def kept_password(keys, kind):
    """编辑节点时沿用原来的伪装密码; 换了伪装方式时返回 None(重新生成)"""
    old = keys.get('camouflage') or {}
    return old.get('password') if old.get('type') == kind else None


def target_text(dest):
    """'www.example.com:443' → 'www.example.com'; 其它端口保留"""
    return str(dest or '').removesuffix(':443')


def security_values(sec):
    """安全层选项 → 表单取值"""
    sec = sec or {}
    mode = sec.get('mode')
    if mode is None:
        return {}
    values = {'security_mode': mode}
    if mode == 'tls':
        ech = sec.get('ech') or {}
        values.update(domain=sec['domain'], cert_type='self-signed' if sec['use_self_signed'] else 'acme', email=sec.get('email') or '', ech=bool(ech))
        if ech:
            values['ech_public_name'] = ech['public_name']
    elif mode == 'reality':
        values['reality_target'] = target_text(sec['dest'])
    elif mode == 'camouflage':
        values.update(camouflage_kind=sec['camouflage']['type'], camouflage_target=target_text(sec['camouflage']['dest']))
    return values


def transport_values(transport):
    """传输层选项 → 表单取值"""
    if not isinstance(transport, dict):
        return {}
    cdn = tp.cdn_domain(transport)
    return {'transport': transport['type'], 'path': transport.get('path') or '', 'service_name': transport.get('service_name') or '',
            'cdn': bool(cdn), 'cdn_domain': cdn or ''}


def mux_values(mux):
    """多路复用选项 → 表单取值"""
    brutal = (mux or {}).get('brutal') or {}
    return {'mux': bool(mux), 'brutal': bool(brutal), **({'brutal_up': brutal['up'], 'brutal_down': brutal['down']} if brutal else {})}


# ============================= 传输层 =============================

def transport_kind(protocol, values):
    """当前选中的传输层; 不在可选范围内时为 tcp"""
    choices = protocol.transport_choices(security_mode(protocol, values))
    kind = values.get('transport') or 'tcp'
    return kind if kind in choices else choices[0]


def transport_fields(protocol):
    if not protocol.transports:
        return []

    def choices(values):
        return [(t, tp.TRANSPORT_LABELS[t]) for t in protocol.transport_choices(security_mode(protocol, values))]

    return [
        Field('transport', tr('传输层'), 'select', default='tcp', choices=choices, section=SECTION_TRANSPORT,
              visible=lambda values: len(choices(values)) > 1),
        Field('path', tr('路径'), placeholder=RANDOM_PLACEHOLDER, section=SECTION_TRANSPORT,
              check=lambda value, values, ctx: validators.web_path_error(value),
              visible=lambda values: transport_kind(protocol, values) in ('ws', 'xhttp')),
        Field('service_name', tr('gRPC 服务名'), placeholder=RANDOM_PLACEHOLDER, section=SECTION_TRANSPORT,
              visible=lambda values: transport_kind(protocol, values) == 'grpc'),
        Field('cdn', tr('通过 CDN 访问'), 'bool', default=False, section=SECTION_TRANSPORT,
              visible=lambda values: cdn_available(protocol, values),
              help=tr('不开启时客户端直连服务器 IP; 开启后客户端连接 CDN 域名(之后可以在节点详情中修改)')),
        Field('cdn_domain', tr('CDN 域名'), required=True, section=SECTION_TRANSPORT,
              placeholder=tr('已在 CDN 上开启代理并回源到本机的域名'),
              visible=lambda values: cdn_available(protocol, values) and bool(values.get('cdn')),
              check=lambda value, values, ctx: validators.domain_error(value)),
    ]


def cdn_available(protocol, values):
    """当前选项能否经过 CDN: WS / gRPC / XHTTP 传输层, 且安全层是 TLS 或无 TLS(Reality / 伪装无法经过 CDN)"""
    return (transport_kind(protocol, values) in tp.CDN_TRANSPORTS
            and security_mode(protocol, values) in ('tls', 'none', None))


def build_transport(protocol, values):
    kind = transport_kind(protocol, values)
    cdn = text(values, 'cdn_domain') if values.get('cdn') and cdn_available(protocol, values) else None
    return tp.make_transport(kind, text(values, 'path'), text(values, 'service_name'), cdn=cdn)


# ============================= 多路复用 =============================

def min_one(value, values, ctx):
    return validators.int_range_error(value, minimum=1)


def mux_fields(protocol, available=None):
    """sing-mux 字段; available(values) 为假时整组隐藏"""
    if not protocol.supports_mux:
        return []
    available = available or (lambda values: True)

    def brutal_on(values):
        return available(values) and values.get('mux') and protocol.supports_brutal and values.get('brutal')

    fields = [
        Field('mux', tr('启用多路复用'), 'bool', default=False, section=SECTION_MUX, visible=available,
              help=tr('sing-mux: 多个连接复用同一条 TCP 连接, 减少握手延迟')),
    ]
    if protocol.supports_brutal:
        fields += [
            Field('brutal', tr('启用 TCP Brutal'), 'bool', default=False, section=SECTION_MUX,
                  visible=lambda values: available(values) and bool(values.get('mux')),
                  help=tr('按设定带宽强行发送, 需要服务器安装 tcp-brutal 内核模块, 否则客户端无法连接')),
            Field('brutal_up', tr('服务器上行带宽 (Mbps)'), 'int', default=100, section=SECTION_MUX, visible=brutal_on,
                  check=min_one),
            Field('brutal_down', tr('服务器下行带宽 (Mbps)'), 'int', default=100, section=SECTION_MUX,
                  visible=brutal_on, check=min_one),
        ]
    return fields


def build_mux(protocol, values, available=True):
    if not protocol.supports_mux or not available or not values.get('mux'):
        return None
    if protocol.supports_brutal and values.get('brutal'):
        return tp.make_mux(True, parse_int(values['brutal_up']), parse_int(values['brutal_down']))
    return tp.make_mux(True)


# ============================= 常用字段 =============================

def secret_field(key, label, help=''):
    """留空随机生成的密码/UUID 字段"""
    return Field(key, label, placeholder=RANDOM_PLACEHOLDER, help=help)


def bbr_profile_field(visible=None):
    return Field('bbr_profile', tr('BBR 激进程度'), 'select', default='standard',
                 choices=list(tp.BBR_PROFILES.items()), visible=visible)
