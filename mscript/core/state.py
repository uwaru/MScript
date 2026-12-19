"""MScript 状态文件: 记录每个 listener 的协议、选项和客户端配置

文件位于 <工作目录>/mscript/state.yaml, 用于查看客户端配置, 以及在公网 IP 变化后重新生成。
文件里有密码和私钥(与 config.yaml 相同的敏感程度), 权限为 600。
"""

from __future__ import annotations

from mscript.i18n import tr

import copy
from datetime import datetime
from pathlib import Path

from . import yamlio
from .errors import ConfigError
from .profile import MSCRIPT_DIR
from .protocols import ClientArtifacts

STATE_NAME = "state.yaml"
STATE_VERSION = 1


def _now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


class StateStore:
    """用法:
        state = StateStore.load(config_dir)
        state.record(name, protocol.key, opts, artifacts, public_ip)
        state.save()
    """

    def __init__(self, config_dir):
        self.path = Path(config_dir) / MSCRIPT_DIR / STATE_NAME
        self.data = {'version': STATE_VERSION, 'listeners': {}}

    @classmethod
    def load(cls, config_dir):
        store = cls(config_dir)
        store.reload()
        return store

    def reload(self):
        if not self.path.exists():
            self.data = {'version': STATE_VERSION, 'listeners': {}}
            return
        try:
            data = yamlio.to_plain(yamlio.loads(self.path.read_text(encoding='utf-8')))
        except ConfigError as e:
            raise ConfigError(tr('无法解析状态文件 {path}: {e}').format(path=self.path, e=e)) from e
        if not isinstance(data, dict) or not isinstance(data.get('listeners') or {}, dict):
            raise ConfigError(tr('状态文件 {path} 格式不正确').format(path=self.path))
        data.setdefault('version', STATE_VERSION)
        data['listeners'] = data.get('listeners') or {}
        self.data = data

    # ============================= 读写记录 =============================

    @property
    def listeners(self):
        return self.data['listeners']

    def get(self, name):
        """某个 listener 的记录(副本), 没有返回 None"""
        entry = self.listeners.get(name)
        return copy.deepcopy(entry) if entry is not None else None

    def client(self, name):
        """某个 listener 保存的客户端配置, 没有返回 None"""
        entry = self.listeners.get(name)
        if not entry or not entry.get('client'):
            return None
        return ClientArtifacts.from_dict(copy.deepcopy(entry['client']))

    def record(self, name, protocol_key, options, client, public_ip, now=None):
        """新增或更新一个 listener 的记录(保留最初的创建时间)"""
        now = now or _now()
        old = self.listeners.get(name) or {}
        self.listeners[name] = {
            'protocol': protocol_key,
            'created': old.get('created', now),
            'updated': now,
            'public_ip': public_ip,
            'options': copy.deepcopy(options),
            'client': copy.deepcopy(client.to_dict() if isinstance(client, ClientArtifacts) else client),
        }

    def remove(self, name):
        """删除记录; 存在并删除返回 True"""
        return self.listeners.pop(name, None) is not None

    def prune(self, existing_names):
        """删除 config.yaml 中已不存在的 listener 的记录, 返回被删除的名称"""
        stale = [name for name in self.listeners if name not in set(existing_names)]
        for name in stale:
            del self.listeners[name]
        return stale

    def save(self):
        text = yamlio.dumps(yamlio.to_yaml_data(self.data), yamlio.make_yaml(ignore_aliases=True))
        yamlio.write_text_atomic(self.path, text, mode=0o600)
