"""客户端工作区: 正在编辑的客户端配置和它们的草稿, 以及哪些设备拿到了最新的内容"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from ..core import client_profiles, subscription
from ..core.client_profiles import ClientSession
from ..core.errors import ConfigError
from ..core.state import STATE_NAME
from ..core.profile import MSCRIPT_DIR
from .context import changed_lines


@dataclass
class DeviceFetch:
    """一台设备最近一次更新订阅

    Attributes:
        fresh: 更新之后配置没有再改过
    """
    address: str
    moment: datetime
    fresh: bool


class ClientContext:
    """客户端页面使用的运行环境: 草稿是正在编辑的客户端配置, 其余与服务端相同

    每份配置有自己的草稿, 换到另一份时没有保存的修改会留着。
    summaries() 和 follow_server() 在工作线程中调用, 其余在界面线程中调用。
    """

    scope = 'client'

    def __init__(self, base):
        self.base = base
        self.file: Optional[str] = None     # 正在编辑的配置
        self.items = []                     # 所有配置的概况(ProfileSummary)
        self._sessions = {}
        self._counts = {}                   # 文件名 → (草稿的版本, 新增和删除的行数)
        self._summaries = (None, [])        # (各文件的修改标记, 概况)
        self._followed = None
        self.fetches = {}                   # 订阅请求: {隐藏后的访问路径: {来源 IP: 最近一次时间}}
        self.config = None                  # 订阅服务器和订阅条目(SubscriptionConfig), 读不出来时为 None

    def __getattr__(self, name):
        return getattr(self.base, name)

    @property
    def config_dir(self):
        return self.base.paths.config_dir

    @property
    def current(self):
        """正在编辑的配置的概况, 没有时返回 None"""
        return next((item for item in self.items if item.file == self.file), None)

    # ============================= 草稿 =============================

    def session(self):
        """正在编辑的配置的草稿; 没有未保存的修改时, 文件变了会重新读取

        Raises:
            ConfigError: 还没有配置, 或文件无法解析
        """
        if self.file is None:
            raise ConfigError(tr('还没有客户端配置, 先新建一份'))
        session = self._sessions.get(self.file)
        if session is None:
            session = self._sessions[self.file] = ClientSession(self.config_dir, self.file)
        elif not session.dirty and session.disk_changed():
            session.reload()
        return session

    def draft_count(self):
        """没有保存的修改: (新增行数, 删除行数), 没有时返回 None"""
        session = self._sessions.get(self.file)
        if session is None or not session.dirty:
            return None
        known = self._counts.get(self.file)
        if known is None or known[0] != session.revision:
            known = self._counts[self.file] = (session.revision, changed_lines(session))
        return known[1]

    def unsaved(self):
        """有未保存修改的配置名称"""
        return [session.name for session in list(self._sessions.values()) if session.dirty]

    def saved_hint(self):
        return tr('改好了, 按 s 保存到「{name}」之后设备才会拿到').format(name=client_profiles.stem(self.file or ''))

    def discard(self):
        """放弃正在编辑的配置中没有保存的修改"""
        self._sessions.pop(self.file, None)

    # ============================= 配置列表 =============================

    def accept(self, items):
        """换上新的概况; 正在编辑的配置不在了时换成第一份"""
        # 改过的配置不会换位置: 按创建时间排列
        self.items = items = sorted(items, key=lambda item: (item.info.created, item.name))
        files = [item.file for item in items]
        for file in [file for file in self._sessions if file not in files]:
            del self._sessions[file]
        if self.file not in files:
            self.file = files[0] if files else None

    def _stamps(self):
        folder = self.config_dir / MSCRIPT_DIR
        paths = [self.base.paths.config_file, folder / STATE_NAME, client_profiles.index_path(self.config_dir),
                 subscription.config_path(self.config_dir), *sorted(subscription.exports_dir(self.config_dir).glob("*.yaml"))]
        stamps = []
        for path in paths:
            try:
                info = path.stat()
                stamps.append((path.name, info.st_mtime_ns, info.st_size))
            except OSError:
                stamps.append((path.name, None, None))
        return stamps

    def summaries(self):
        """所有客户端配置的概况; 文件都没有变化时使用上次的结果"""
        stamps = self._stamps()
        if self._summaries[0] != stamps:
            try:
                sources = client_profiles.source_nodes(self.config_dir)
            except ConfigError:
                sources = None
            try:
                items = client_profiles.list_profiles(self.config_dir, sources)
                self.config = subscription.load(subscription.config_path(self.config_dir))
            except ConfigError:
                items, self.config = [], None
            self._summaries = (stamps, items)
        return self._summaries[1]

    def refresh(self):
        """新建、改名、保存等操作之后马上更新列表"""
        self.accept(self.summaries())

    def address(self):
        """服务器的公网地址: 部署节点时记录的, 没有时写成占位的文字"""
        try:
            found = [str(item.state['public_ip']) for item in self.base.listeners() if item.state and item.state.get('public_ip')]
        except ConfigError:
            found = []
        return found[0] if found else tr('服务器IP')

    def url(self, item):
        """一份配置的订阅链接, 没有时为空字符串"""
        return self.config.url(item.subscriptions[0]) if item and item.subscriptions and self.config else ''

    # ============================= 跟上服务器 =============================

    def follow_server(self):
        """服务器的节点有变化时更新跟随它的配置, 返回 [(文件名, SyncPlan)]; 正在编辑、有未保存修改的不处理"""
        stamps = self._stamps()
        editing = tuple(session.file for session in list(self._sessions.values()) if session.dirty)
        if self._followed == (stamps, editing):
            return []
        try:
            synced = client_profiles.sync_all(self.config_dir, skip=editing)
        except (ConfigError, OSError):
            synced = []
        self._followed = (self._stamps() if synced else stamps, editing)
        return synced

    @staticmethod
    def synced_text(synced):
        """自动更新的说明: 哪些配置、节点有什么变化"""
        files = ", ".join(client_profiles.stem(file) for file, _ in synced)
        return f"{files}: {plan_text(synced[0][1])}"

    # ============================= 设备 =============================

    def devices(self, item, link=None):
        """用过这份配置的订阅链接的设备, 最近的在前: [DeviceFetch]; link 是只看其中一个订阅链接"""
        found = {}
        for entry in [link] if link else item.subscriptions:
            for address, moment in self.fetches.get(subscription.mask_path("/" + entry.token), {}).items():
                found[address] = max(moment, found.get(address, moment))
        return [DeviceFetch(address, moment, item.modified is None or moment >= item.modified)
                for address, moment in sorted(found.items(), key=lambda pair: pair[1], reverse=True)]


    def recent_devices(self):
        """所有链接的设备, 最近的在前: [(概况, 订阅链接, DeviceFetch)]"""
        found = [(item, link, device) for item in self.items for link in item.subscriptions for device in self.devices(item, link)]
        return sorted(found, key=lambda entry: entry[2].moment, reverse=True)


def plan_text(plan):
    """SyncPlan 的一句话说明"""
    added, updated, removed = plan.nodes()
    parts = [(tr('加进 {names}'), added), (tr('更新 {names}'), updated), (tr('去掉 {names}'), removed)]
    return ", ".join(text.format(names=", ".join(names)) for text, names in parts if names)
