"""已部署 listener 的增删查: 把协议构造、config.yaml 和状态文件串起来

部署一个节点的流程:
    1. system.deploy.prepare_runtime(...)          检查依赖、安装 mihomo
    2. 收集用户输入, protocol.make_options(...)     组装并校验选项
    3. system.certs.prepare_certificate(...)       TLS 模式申请/生成证书
    4. apply_listener(...)                         写入 config.yaml 和状态文件
    5. system.deploy.start_service(...)            启动/重启 mihomo
    6. 展示 ApplyResult.artifacts 中的客户端配置
"""

from __future__ import annotations

from mscript.i18n import tr

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from . import nodes, protocols
from .errors import ConfigError
from .profile import ServerProfile
from .protocols import ClientArtifacts
from .state import StateStore


@dataclass
class ApplyResult:
    listener: dict
    action: str                    # 'added' / 'replaced'
    artifacts: ClientArtifacts
    backup: Optional[object] = None  # 本次保存前的 config.yaml 备份路径
    warning: Optional[str] = None


@dataclass
class DeployedListener:
    """config.yaml 中的一个 listener, 以及能找到的协议和客户端配置"""
    name: str
    listener: dict
    protocol: Optional[protocols.Protocol]
    state: Optional[dict]          # 状态文件中的记录, 没有记录时为 None

    @property
    def label(self):
        return self.protocol.name if self.protocol else str(self.listener.get('type', tr('未知')))

    @property
    def client(self):
        if self.state and self.state.get('client'):
            return ClientArtifacts.from_dict(self.state['client'])
        return None


def load_state(config_dir):
    """读取状态文件; 文件损坏时改名备份并从空状态开始(状态文件只是辅助信息, 不应阻止部署)

    Returns:
        tuple: (StateStore, 警告信息或 None)
    """
    try:
        return StateStore.load(config_dir), None
    except ConfigError as e:
        store = StateStore(config_dir)
        broken = store.path.with_name(f"{store.path.name}.broken-{datetime.now():%Y%m%d-%H%M%S}")
        os.replace(store.path, broken)
        return store, tr('{e}; 已将其改名为 {name} 并重新记录').format(e=e, name=broken.name)


def apply_listener(config_dir, protocol, opts, public_ip):
    """校验选项, 把 listener 写入 config.yaml(同名替换), 并在状态文件中记录客户端配置

    Raises:
        ValidationError: 选项不合法
        PortConflictError: 端口与其它 listener 冲突
        ConfigError: config.yaml 无法解析
    """
    protocol.check(opts)
    listener = nodes.build_listener(protocol, opts)
    artifacts = nodes.build_client(protocol, opts, public_ip)

    profile = ServerProfile.load(config_dir)
    action = profile.upsert_listener(listener)
    backup = profile.save()

    state, warning = load_state(config_dir)
    state.record(listener['name'], protocol.key, opts, artifacts, public_ip)
    state.save()
    return ApplyResult(listener, action, artifacts, backup, warning)


def remove_listener(config_dir, name):
    """从 config.yaml 和状态文件中删除 listener; config.yaml 中存在并删除时返回 True"""
    profile = ServerProfile.load(config_dir)
    removed = profile.remove_listener(name)
    if removed:
        profile.save()
    state, _ = load_state(config_dir)
    if state.remove(name):
        state.save()
    return removed


def list_listeners(config_dir):
    """所有已部署的 listener(按 config.yaml 中的顺序)"""
    profile = ServerProfile.load(config_dir)
    state, _ = load_state(config_dir)
    result = []
    for listener in profile.listeners:
        name = listener.get('name')
        entry = state.get(name)
        protocol = None
        if entry:
            try:
                protocol = protocols.get(entry.get('protocol'))
            except KeyError:
                protocol = None
        result.append(DeployedListener(name, listener, protocol or protocols.detect(listener), entry))
    return result


def regenerate_client(config_dir, name, public_ip):
    """用保存的选项重新生成客户端配置(如服务器公网 IP 变化后), 返回新的 ClientArtifacts

    Raises:
        KeyError: 状态文件中没有这个 listener 的记录
    """
    state, _ = load_state(config_dir)
    entry = state.get(name)
    if not entry:
        raise KeyError(name)
    protocol = protocols.get(entry['protocol'])
    artifacts = nodes.build_client(protocol, entry['options'], public_ip)
    state.record(name, protocol.key, entry['options'], artifacts, public_ip)
    state.save()
    return artifacts


def cdn_supported(entry):
    """节点(状态文件中的记录)能否经过 CDN: WS / gRPC / XHTTP 传输层, 安全层为 TLS 或无 TLS"""
    from .transport import CDN_TRANSPORTS
    options = (entry or {}).get('options') or {}
    transport = options.get('transport')
    if not isinstance(transport, dict) or transport.get('type') not in CDN_TRANSPORTS:
        return False
    sec = options.get('security')
    return (sec or {}).get('mode') in ('tls', 'none', None)


def set_cdn(config_dir, name, cdn):
    """修改节点的 CDN 域名(None 或空字符串表示直连服务器 IP)并重新生成客户端配置

    只影响客户端配置, 服务端 listener 不变。

    Returns:
        ClientArtifacts
    Raises:
        KeyError: 状态文件中没有这个节点的记录
        ValidationError: CDN 域名不合法或节点不能经过 CDN
    """
    from .errors import ValidationError
    from .transport import with_cdn
    state, _ = load_state(config_dir)
    entry = state.get(name)
    if not entry:
        raise KeyError(name)
    if cdn and not cdn_supported(entry):
        raise ValidationError(tr('只有 WS / gRPC / XHTTP 传输层(TLS 或无 TLS)的节点可以经过 CDN'))
    protocol = protocols.get(entry['protocol'])
    options = dict(entry['options'])
    options['transport'] = with_cdn(options['transport'], cdn)
    protocol.check(options)
    artifacts = nodes.build_client(protocol, options, entry.get('public_ip'))
    state.record(name, protocol.key, options, artifacts, entry.get('public_ip'))
    state.save()
    return artifacts
