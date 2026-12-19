"""服务端配置(Profile): 管理 mihomo 工作目录下的 config.yaml

只增删改 listeners 中的条目, 其它顶层配置、其它 listener、注释和缩进风格保持不变;
每次保存前自动备份当前文件。
"""

from __future__ import annotations

from mscript.i18n import tr

import shutil
from datetime import datetime
from pathlib import Path

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from . import yamlio
from .errors import ConfigError, PortConflictError
from .ports import find_port_conflict, listener_transports, used_listener_ports

CONFIG_NAME = "config.yaml"
MSCRIPT_DIR = "mscript"   # MScript 自己的文件(状态、备份)放在工作目录下的这个子目录
BACKUP_DIR = "backups"
DEFAULT_BACKUP_KEEP = 20


class ServerProfile:
    """服务端 config.yaml

    用法:
        profile = ServerProfile.load(config_dir)
        profile.upsert_listener(listener)   # 端口冲突时抛 PortConflictError
        profile.save()                      # 备份当前文件并原子写入
    """

    def __init__(self, config_dir):
        self.config_dir = Path(config_dir)
        self.path = self.config_dir / CONFIG_NAME
        self.backup_dir = self.config_dir / MSCRIPT_DIR / BACKUP_DIR
        self.data = CommentedMap()
        self.style = yamlio.DEFAULT_STYLE
        self.exists = False

    @classmethod
    def load(cls, config_dir):
        profile = cls(config_dir)
        profile.reload()
        return profile

    def reload(self):
        """重新读取 config.yaml; 文件不存在时视为空配置

        Raises:
            ConfigError: 文件无法解析或格式不正确(此时不能继续写入, 否则会丢掉已部署的协议)
        """
        if not self.path.exists():
            self.data = CommentedMap()
            self.style = yamlio.DEFAULT_STYLE
            self.exists = False
            return

        text = self.path.read_text(encoding='utf-8')
        self.style = yamlio.detect_style(text)
        try:
            data = yamlio.loads(text, yamlio.make_yaml(self.style))
        except ConfigError as e:
            raise ConfigError(tr('无法解析 {path}, 请修复或删除后重试: {e}').format(path=self.path, e=e)) from e
        if data is None:
            data = CommentedMap()
        if not isinstance(data, dict) or not isinstance(data.get('listeners') or [], list):
            raise ConfigError(tr('{path} 格式不正确(listeners 应为列表), 请修复或删除后重试').format(path=self.path))
        self.data = data
        self.exists = True

    # ============================= listeners =============================

    @property
    def listeners(self):
        """已部署的 listener 列表(新列表, 元素是配置中的原对象)"""
        return list(self.data.get('listeners') or [])

    def get_listener(self, name):
        for listener in self.listeners:
            if listener.get('name') == name:
                return listener
        return None

    def find_port_conflict(self, port, transports, exclude_name=None):
        """与给定端口冲突的 listener, 没有返回 None"""
        return find_port_conflict(port, transports, self.listeners, exclude_name=exclude_name)

    def used_ports(self):
        """listener 占用的端口(mihomo 停止时它们不在 /proc/net 中, 选随机端口时需要避开)"""
        return used_listener_ports(self.listeners)

    def upsert_listener(self, listener):
        """写入 listener: 同名的替换(保持原位置), 否则追加到末尾

        Returns:
            str: 'added' / 'replaced'
        Raises:
            PortConflictError: 端口与其它 listener 冲突
        """
        name = listener['name']
        conflict = self.find_port_conflict(listener['port'], listener_transports(listener), exclude_name=name)
        if conflict:
            raise PortConflictError(listener['port'], conflict)

        seq = self.data.get('listeners')
        if not isinstance(seq, list):
            seq = CommentedSeq()
            self.data['listeners'] = seq

        node = yamlio.to_yaml_data(listener)
        indexes = [i for i, old in enumerate(seq) if isinstance(old, dict) and old.get('name') == name]
        if not indexes:
            seq.append(node)
            return 'added'
        seq[indexes[0]] = node
        for index in reversed(indexes[1:]):  # 同名的重复条目只保留一个
            del seq[index]
        return 'replaced'

    def remove_listener(self, name):
        """删除指定名称的 listener; 找到并删除返回 True"""
        seq = self.data.get('listeners')
        if not isinstance(seq, list):
            return False
        indexes = [i for i, old in enumerate(seq) if isinstance(old, dict) and old.get('name') == name]
        for index in reversed(indexes):
            del seq[index]
        return bool(indexes)

    # ============================= 保存 =============================

    def dumps(self):
        """当前配置的 YAML 文本(沿用文件原有的缩进风格)"""
        return yamlio.dumps(self.data, yamlio.make_yaml(self.style))

    def save(self, backup=True, keep=DEFAULT_BACKUP_KEEP):
        """原子写入 config.yaml

        Args:
            backup: 写入前把当前文件复制到 mscript/backups/
            keep: 最多保留的备份数量
        Returns:
            Path | None: 本次生成的备份文件
        """
        text = self.dumps()
        backup_path = self.backup(keep) if backup and self.path.exists() else None
        yamlio.write_text_atomic(self.path, text, mode=0o600)
        self.exists = True
        return backup_path

    def backup(self, keep=DEFAULT_BACKUP_KEEP):
        """复制当前的 config.yaml 到备份目录, 只保留最近 keep 个备份"""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        # 文件名带微秒, 按文件名排序即按时间排序
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = self.backup_dir / f"config-{stamp}.yaml"
        counter = 1
        while target.exists():
            target = self.backup_dir / f"config-{stamp}{counter:03d}.yaml"
            counter += 1
        shutil.copy2(self.path, target)
        for old in self.list_backups()[keep:]:
            try:
                old.unlink()
            except OSError:
                pass
        return target

    def list_backups(self):
        """备份文件, 最新的在前"""
        if not self.backup_dir.exists():
            return []
        return sorted(self.backup_dir.glob("config-*.yaml"), key=lambda p: p.name, reverse=True)
