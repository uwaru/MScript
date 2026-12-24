"""订阅链接: 订阅服务器的配置、订阅条目、请求处理(不涉及网络和系统命令)

配置文件 <工作目录>/mscript/subscription.yaml (权限 600):
    server:          订阅服务器(地址、端口、证书)
    subscriptions:   订阅条目: 名称、访问路径(token)、对应的客户端配置文件、age 加密
订阅内容是 <工作目录>/mscript/exports/ 下的客户端配置文件, 每次请求时读取, 文件更新后订阅自动更新。
"""

from __future__ import annotations

from mscript.i18n import tr

import copy
import hmac
import ipaddress
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlsplit

from . import agecrypt, validators, yamlio
from .errors import ConfigError
from .profile import MSCRIPT_DIR

CONFIG_NAME = "subscription.yaml"
EXPORT_DIR = "exports"
TOKEN_PATTERN = re.compile(r'^[A-Za-z0-9_-]{8,128}$')
NAME_PATTERN = re.compile(r'^[^/\\\n]{1,64}$')
DEFAULT_PORT = 8443
LAN_NETWORKS = tuple(ipaddress.ip_network(net) for net in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10', 'fc00::/7'))
DEFAULT_INTERVAL = 24

CERT_MODES = (
    ('domain', tr("域名证书: Let's Encrypt 正式证书(需要指向本机 IP 的域名)")),
    ('ip', tr("IP 证书: Let's Encrypt 短期证书(有效期约 6 天, 自动续期)")),
    ('self-signed', tr('自签证书: 不需要域名, 但客户端必须关闭证书校验(有风险)')),
    ('none', tr('不加密(HTTP): 不需要证书, 只能在信任的局域网里使用')),
)
CERT_LABELS = {'domain': tr('域名证书'), 'ip': tr('IP 证书'), 'self-signed': tr('自签证书'), 'none': tr('不加密')}
ACME_MODES = ('domain', 'ip')       # 要向证书机构申请、自动续期的
LAN_SUFFIXES = ('.lan', '.local', '.home', '.internal', '.home.arpa')


def config_path(config_dir):
    return Path(config_dir) / MSCRIPT_DIR / CONFIG_NAME


def exports_dir(config_dir):
    return Path(config_dir) / MSCRIPT_DIR / EXPORT_DIR


def _now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


# ============================= 数据 =============================

@dataclass
class ServerConfig:
    """
    Attributes:
        host: 订阅链接中的地址(域名或 IP)
        cert_mode: 'domain' / 'ip' / 'self-signed' / 'none' 不加密, 使用 HTTP
        cert / key: 证书和私钥文件
    """
    host: str
    port: int = DEFAULT_PORT
    cert_mode: str = 'domain'
    cert: str = ''
    key: str = ''
    email: str = ''

    @property
    def encrypted(self):
        """用 HTTPS 传输"""
        return self.cert_mode != 'none'

    @property
    def base_url(self):
        host = f"[{self.host}]" if is_ipv6(self.host) else self.host
        scheme, default = ('https', 443) if self.encrypted else ('http', 80)
        return f"{scheme}://{host}" + ('' if self.port == default else f":{self.port}")

    def to_dict(self):
        return {'host': self.host, 'port': self.port, 'cert_mode': self.cert_mode, 'cert': self.cert,
                'key': self.key, 'email': self.email}

    @classmethod
    def from_dict(cls, data):
        data = data or {}
        return cls(str(data.get('host') or ''), int(data.get('port') or DEFAULT_PORT),
                   str(data.get('cert_mode') or 'domain'), str(data.get('cert') or ''),
                   str(data.get('key') or ''), str(data.get('email') or ''))


@dataclass
class Subscription:
    """
    Attributes:
        token: 访问路径, 订阅链接为 <服务器地址>/<token>
        file: exports 目录下的客户端配置文件名
        age_recipient: age 公钥; 为空时不加密
        age_identity: MScript 生成的 age 私钥(用户自己提供公钥时为空)
        interval: 建议客户端的更新间隔(小时)
    """
    name: str
    token: str
    file: str
    age_recipient: str = ''
    age_identity: str = ''
    interval: int = DEFAULT_INTERVAL
    created: str = ''
    updated: str = ''

    @property
    def encrypted(self):
        return bool(self.age_recipient)

    def to_dict(self):
        data = {'name': self.name, 'token': self.token, 'file': self.file, 'interval': self.interval}
        if self.age_recipient:
            data['age_recipient'] = self.age_recipient
        if self.age_identity:
            data['age_identity'] = self.age_identity
        data['created'] = self.created
        data['updated'] = self.updated
        return data

    @classmethod
    def from_dict(cls, data):
        return cls(str(data.get('name') or ''), str(data.get('token') or ''), str(data.get('file') or ''),
                   str(data.get('age_recipient') or ''), str(data.get('age_identity') or ''),
                   int(data.get('interval') or DEFAULT_INTERVAL), str(data.get('created') or ''),
                   str(data.get('updated') or ''))


@dataclass
class SubscriptionConfig:
    server: Optional[ServerConfig] = None
    subscriptions: list = field(default_factory=list)

    def get(self, name):
        for item in self.subscriptions:
            if item.name == name:
                return item
        return None

    def url(self, item):
        return f"{self.server.base_url}/{item.token}" if self.server else ''

    def put(self, item, old_name=None):
        """新增或替换订阅(按 old_name 或 name 查找)"""
        key = old_name or item.name
        now = _now()
        for index, existing in enumerate(self.subscriptions):
            if existing.name == key:
                item.created = existing.created or now
                item.updated = now
                self.subscriptions[index] = item
                return 'replaced'
        item.created = item.created or now
        item.updated = now
        self.subscriptions.append(item)
        return 'added'

    def remove(self, name):
        before = len(self.subscriptions)
        self.subscriptions = [item for item in self.subscriptions if item.name != name]
        return len(self.subscriptions) != before

    def to_dict(self):
        return {'server': self.server.to_dict() if self.server else None,
                'subscriptions': [item.to_dict() for item in self.subscriptions]}


def load(path):
    """读取订阅配置; 文件不存在时返回空配置

    Raises:
        ConfigError
    """
    path = Path(path)
    if not path.exists():
        return SubscriptionConfig()
    try:
        data = yamlio.to_plain(yamlio.loads(path.read_text(encoding='utf-8'))) or {}
    except ConfigError as e:
        raise ConfigError(tr('无法解析订阅配置 {path}: {e}').format(path=path, e=e)) from e
    if not isinstance(data, dict):
        raise ConfigError(tr('订阅配置 {path} 格式不正确').format(path=path))
    server = ServerConfig.from_dict(data['server']) if data.get('server') else None
    items = [Subscription.from_dict(item) for item in data.get('subscriptions') or [] if isinstance(item, dict)]
    return SubscriptionConfig(server, items)


def save(config, path):
    text = yamlio.dumps(yamlio.to_yaml_data(config.to_dict()), yamlio.make_yaml(ignore_aliases=True))
    yamlio.write_text_atomic(Path(path), text, mode=0o600)


# ============================= 校验 =============================

def is_ip(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def is_ipv6(host):
    try:
        return ipaddress.ip_address(host).version == 6
    except ValueError:
        return False


def is_lan(host):
    """地址只在局域网或 VPN 里能用: 内网 IP, 或 .lan、.local 这类内网里的名称"""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host.lower().endswith(LAN_SUFFIXES)
    return address.is_loopback or address.is_link_local or any(address in net for net in LAN_NETWORKS)


def random_token():
    return secrets.token_urlsafe(24)


def token_error(token):
    if not TOKEN_PATTERN.match(token):
        return tr('访问路径只能包含字母、数字、- 和 _, 长度 8-128')
    return None


def name_error(name, existing=(), current=None):
    if not name or not NAME_PATTERN.match(name):
        return tr('名称不能为空, 不能包含 / \\ 和换行, 最长 64 个字符')
    if name != current and name in existing:
        return tr('订阅 {name} 已存在').format(name=name)
    return None


def host_error(host, cert_mode):
    if not host:
        return tr('不能为空')
    if cert_mode == 'domain':
        if is_ip(host):
            return tr('域名证书需要填写域名; 只有 IP 时请选择 IP 证书或自签证书')
        return validators.domain_error(host)
    if cert_mode == 'ip':
        if not is_ip(host):
            return tr('IP 证书需要填写服务器的公网 IP')
        if is_lan(host):
            return tr("需要公网 IP(Let's Encrypt 无法为内网地址签发证书)")
        return None
    return None if is_ip(host) else validators.domain_error(host)


def file_error(name):
    if not name or '/' in name or '\\' in name or name.startswith('.'):
        return tr('请选择 exports 目录下的客户端配置文件')
    return None


def export_name_error(name):
    # \w 包括各种语言的文字; \u200c 是波斯语单词中间的零宽连接符。系统限制文件名的字节数
    if not re.fullmatch(r'[\w.\-\u200c]{1,64}', name) or len(name.encode('utf-8')) > 200:
        return tr('文件名只能用文字、数字和 . _ -, 不能有空格')
    return None


def list_exports(config_dir):
    """exports 目录下的客户端配置文件名(最新的在前)"""
    directory = exports_dir(config_dir)
    if not directory.exists():
        return []
    files = [path for path in directory.glob("*.yaml") if path.is_file()]
    return [path.name for path in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)]


def subscriptions_using(config, file_name):
    return [item.name for item in config.subscriptions if item.file == file_name]


# ============================= 请求处理 =============================

@dataclass
class Response:
    status: int
    headers: dict
    body: bytes


NOT_FOUND = Response(404, {'Content-Type': 'text/plain; charset=utf-8'}, b"Not Found\n")


def find(config, request_path):
    """按请求路径查找订阅(用常量时间比较 token), 找不到返回 None"""
    token = urlsplit(request_path).path.strip('/')
    found = None
    for item in config.subscriptions:
        if hmac.compare_digest(item.token.encode(), token.encode()):
            found = item
    return found


def respond(config, config_dir, request_path):
    """订阅请求的响应: 找到订阅时返回客户端配置(按需 age 加密), 否则 404(不透露任何信息)"""
    item = find(config, request_path)
    if item is None or file_error(item.file):
        return NOT_FOUND
    path = exports_dir(config_dir) / item.file
    try:
        body = path.read_bytes()
    except OSError:
        return NOT_FOUND
    if item.age_recipient:
        body = agecrypt.encrypt(body, [item.age_recipient]).encode()
    filename = f"{item.name}.yaml"
    headers = {
        'Content-Type': 'text/plain; charset=utf-8' if item.age_recipient else 'text/yaml; charset=utf-8',
        'Content-Disposition': f"attachment; filename=\"{quote(filename)}\"; filename*=UTF-8''{quote(filename)}",
        'profile-update-interval': str(item.interval),
        'profile-title': f"base64:{_b64(item.name)}",
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
    }
    return Response(200, headers, body)


def _b64(text):
    import base64
    return base64.b64encode(text.encode('utf-8')).decode()


def mask_path(request_path):
    """日志中隐藏访问路径"""
    path = urlsplit(request_path).path.strip('/')
    return "/" + (path[:3] + "…" if path else "")


def copy_config(config):
    return copy.deepcopy(config)
