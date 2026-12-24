"""客户端配置的管理: 新建、改名、复制、删除, 编辑草稿, 以及让配置里的节点跟上服务器

每份客户端配置是 <工作目录>/mscript/exports/ 下的一个 YAML 文件, 订阅链接直接提供这个文件的内容。
附加信息保存在 <工作目录>/mscript/clients.yaml (权限 600): 给什么设备用、是否跟随服务器的节点,
以及配置里的哪个节点来自服务器上的哪个节点。

同步节点时按三份内容合并: 上次同步时服务器给出的(base)、服务器现在给出的、配置里现在的;
只更新服务器改过的项, 用户在配置里另外加的项保持不变。
"""

from __future__ import annotations

from mscript.i18n import tr

import copy
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import client_config, deployments, links, routing, subscription, yamlio
from .errors import ConfigError
from .profile import BACKUP_DIR, MSCRIPT_DIR, ServerProfile
from .session import ConfigSession

INDEX_NAME = "clients.yaml"
CLIENT_BACKUPS = "clients"
SUFFIX = ".yaml"

# (键, 名称, 新建时的默认选项)
DEVICES = (
    ('phone', tr('手机 / 平板'), {}),
    ('pc', tr('电脑'), {}),
    ('router', tr('路由器'), {'tun': True, 'allow_lan': True}),
    ('other', tr('其它'), {}),
)
DEVICE_NAMES = {key: name for key, name, _ in DEVICES}
FIXED_MEMBERS = ('DIRECT', 'REJECT', 'REJECT-DROP', 'PASS')


def _now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def index_path(config_dir):
    return Path(config_dir) / MSCRIPT_DIR / INDEX_NAME


def profile_path(config_dir, file):
    return subscription.exports_dir(config_dir) / file


def stem(file):
    """文件名 → 配置的名称"""
    return file[:-len(SUFFIX)] if file.endswith(SUFFIX) else file


# ============================= 附加信息 =============================

@dataclass
class NodeLink:
    """配置里的一个节点与服务器节点的对应关系

    Attributes:
        node / index: 服务器节点的名称, 以及它是这个节点的第几个客户端配置
        base: 上次同步时服务器给出的内容
    """
    node: str
    index: int = 0
    base: dict = field(default_factory=dict)


@dataclass
class ProfileInfo:
    """
    Attributes:
        device: DEVICES 的键
        template: 新建时使用的分流模板
        follow: 服务器的节点有变化时自动更新这份配置
        links: 配置里的节点名称 → NodeLink
        excluded: 用户从配置里删掉的服务器节点, 同步时不再加回来
        groups: 包含全部服务器节点的代理组, 新节点会加进这些组
    """
    device: str = 'other'
    template: str = ''
    follow: bool = False
    links: dict = field(default_factory=dict)
    excluded: list = field(default_factory=list)
    groups: list = field(default_factory=list)
    created: str = ''
    updated: str = ''

    def to_dict(self):
        return {
            'device': self.device, 'template': self.template, 'follow': self.follow,
            'links': [{'proxy': name, 'node': link.node, 'index': link.index, 'base': copy.deepcopy(link.base)}
                      for name, link in self.links.items()],
            'excluded': list(self.excluded), 'groups': list(self.groups), 'created': self.created, 'updated': self.updated,
        }

    @classmethod
    def from_dict(cls, data):
        found = {str(item['proxy']): NodeLink(str(item.get('node') or ''), int(item.get('index') or 0), dict(item.get('base') or {}))
                 for item in data.get('links') or [] if isinstance(item, dict) and item.get('proxy')}
        return cls(str(data.get('device') or 'other'), str(data.get('template') or ''), bool(data.get('follow')), found,
                   [str(name) for name in data.get('excluded') or []], [str(name) for name in data.get('groups') or []],
                   str(data.get('created') or ''), str(data.get('updated') or ''))


def load_index(config_dir):
    """{文件名: ProfileInfo}; 文件不存在时为空

    Raises:
        ConfigError
    """
    path = index_path(config_dir)
    if not path.exists():
        return {}
    try:
        data = yamlio.to_plain(yamlio.loads(path.read_text(encoding='utf-8'))) or {}
    except ConfigError as e:
        raise ConfigError(tr('无法解析 {path}: {e}').format(path=path, e=e)) from e
    profiles = data.get('profiles') if isinstance(data, dict) else None
    if not isinstance(profiles, dict):
        return {}
    return {str(file): ProfileInfo.from_dict(info) for file, info in profiles.items() if isinstance(info, dict)}


def save_index(config_dir, index):
    data = {'profiles': {file: info.to_dict() for file, info in index.items()}}
    text = yamlio.dumps(yamlio.to_yaml_data(data), yamlio.make_yaml(ignore_aliases=True))
    yamlio.write_text_atomic(index_path(config_dir), text, mode=0o600)


def _update_info(config_dir, file, info):
    index = load_index(config_dir)
    index[file] = info
    save_index(config_dir, index)


# ============================= 服务器上的节点 =============================

@dataclass
class SourceNode:
    """服务器上的一个节点; proxies 是它的客户端配置, 没有保存过时为 None"""
    name: str
    label: str
    proxies: Optional[list] = None


def source_nodes(config_dir):
    """服务器上的所有节点

    Raises:
        ConfigError: config.yaml 无法解析
    """
    result = []
    for item in deployments.list_listeners(config_dir):
        client = item.client
        result.append(SourceNode(str(item.name), item.label, [dict(proxy) for proxy in client.proxies] if client and client.proxies else None))
    return result


def _without_name(proxy):
    return {key: value for key, value in proxy.items() if key != 'name'}


def infer_links(proxies, sources):
    """没有记录时按内容判断配置里的节点来自哪里: 除名称外完全相同, 或名称和类型都相同"""
    found = {}
    for source in sources:
        for number, proxy in enumerate(source.proxies or ()):
            wanted = _without_name(proxy)
            same = next((item for item in proxies if item.get('name') not in found and _without_name(item) == wanted), None)
            named = next((item for item in proxies if item.get('name') not in found and item.get('name') == proxy.get('name')
                          and item.get('type') == proxy.get('type')), None)
            match = same or named
            if match is not None:
                found[str(match['name'])] = NodeLink(source.name, number, _without_name(match))
    return found


# ============================= 编辑草稿 =============================

class ClientProfile(ServerProfile):
    """一份客户端配置的读写和备份"""

    def __init__(self, config_dir, file):
        super().__init__(config_dir)
        self.path = profile_path(config_dir, file)
        self.backup_dir = self.config_dir / MSCRIPT_DIR / BACKUP_DIR / CLIENT_BACKUPS / stem(file)

    @classmethod
    def load(cls, config_dir, file):
        profile = cls(config_dir, file)
        profile.reload()
        return profile


class ClientSession(ConfigSession):
    """一份客户端配置的编辑草稿; 除了配置内容, 还维护 info 中节点与服务器的对应关系"""

    def __init__(self, config_dir, file, info=None):
        """info: 已经读出的附加信息, 不给出时从文件读取"""
        self.file = file
        self.info = info
        self._compared = None       # (草稿的版本, 与文件是否不同)
        super().__init__(config_dir)

    @property
    def name(self):
        return stem(self.file)

    @property
    def dirty(self):
        """有没有未保存的修改; 草稿没有再改过时使用上次比较的结果"""
        if self._compared is None or self._compared[0] != self.revision:
            self._compared = (self.revision, super().dirty)
        return self._compared[1]

    def load_profile(self):
        return ClientProfile.load(self.config_dir, self.file)

    def reload(self):
        first = self.info if not hasattr(self, 'profile') else None
        super().reload()
        self.info = first or load_index(self.config_dir).get(self.file) or ProfileInfo()

    def rename_references(self, kind, old, new):
        super().rename_references(kind, old, new)
        if kind == 'proxies' and old in self.info.links:
            self.info.links = {new if name == old else name: link for name, link in self.info.links.items()}
        elif kind == 'proxy-groups':
            self.info.groups = [new if name == old else name for name in self.info.groups]

    def remove(self, kind, name):
        notes = super().remove(kind, name)
        link = self.info.links.pop(name, None) if kind == 'proxies' else None
        if link and link.node not in self.info.excluded and all(other.node != link.node for other in self.info.links.values()):
            self.info.excluded.append(link.node)
        return notes

    def node_of(self, proxy):
        """节点来自服务器上的哪个节点, 不是来自服务器时返回 None"""
        link = self.info.links.get(proxy)
        return link.node if link else None

    def follow_groups(self):
        """包含全部服务器节点的代理组; 现在没有服务器节点时使用上次的记录"""
        linked = {name for name in self.info.links if self.get('proxies', name) is not None}
        if not linked:
            return [name for name in self.info.groups if self.get('proxy-groups', name) is not None]
        return [name for name, group in self.items('proxy-groups') if linked <= set(group.get('proxies') or [])]

    def commit(self):
        """写入文件(先备份)并更新附加信息, 返回备份文件

        Raises:
            ConfigError: 文件在编辑期间被其它操作修改过
        """
        if self.disk_changed():
            raise ConfigError(tr('{name} 在编辑期间被其它操作修改过; 请放弃当前修改, 重新打开后再编辑').format(name=self.path.name))
        text = self.candidate_text()
        backup = self.profile.save()
        self.mark_saved(text)
        names = set(self.names('proxies'))
        self.info.links = {name: link for name, link in self.info.links.items() if name in names}
        self.info.groups = self.follow_groups()
        self.info.updated = _now()
        self.info.created = self.info.created or self.info.updated
        _update_info(self.config_dir, self.file, self.info)
        return backup

    def save_info(self):
        """只保存附加信息, 不写入配置内容; 草稿中对节点的修改不在其中"""
        saved = load_index(self.config_dir).get(self.file) or ProfileInfo(created=_now())
        saved.device, saved.follow = self.info.device, self.info.follow
        _update_info(self.config_dir, self.file, saved)


# ============================= 跟上服务器的节点 =============================

@dataclass
class SyncPlan:
    """让配置跟上服务器要做的修改

    Attributes:
        added: [(服务器节点名称, 序号, 客户端配置)]
        updated: [(配置里的名称, 服务器节点名称, 合并后的内容, 服务器给出的内容)]
        removed: [(配置里的名称, 服务器节点名称)]
    """
    added: list = field(default_factory=list)
    updated: list = field(default_factory=list)
    removed: list = field(default_factory=list)

    def __bool__(self):
        return bool(self.added or self.updated or self.removed)

    def nodes(self):
        """涉及的服务器节点名称: (新增, 更新, 删除)"""
        return (list(dict.fromkeys(node for node, _, _ in self.added)), list(dict.fromkeys(node for _, node, _, _ in self.updated)),
                list(dict.fromkeys(node for _, node in self.removed)))


def merge_proxy(current, base, new):
    """把服务器的改动合并进配置里的节点: 服务器改过的项用新的, 删掉的项去掉, 其余保持配置里的样子"""
    result = {key: value for key, value in current.items() if key not in base or key in new or key == 'name'}
    for key, value in new.items():
        if key != 'name' and (base.get(key) != value or key not in base):
            result[key] = value
    return result


def plan_sync(session, sources, include_new=True):
    """比较配置和服务器的节点, 返回 SyncPlan; 不修改草稿

    Args:
        include_new: 把服务器上新增的节点也加进来(用户从配置里删掉过的除外)
    """
    plan, info = SyncPlan(), session.info
    names = set(session.names('proxies'))
    known = {(link.node, link.index): name for name, link in info.links.items() if name in names}
    available, unknown = set(), {source.name for source in sources if source.proxies is None}
    for source in sources:
        for number, proxy in enumerate(source.proxies or ()):
            available.add((source.name, number))
            name = known.get((source.name, number))
            if name is None:
                if include_new and source.name not in info.excluded:
                    plan.added.append((source.name, number, proxy))
                continue
            current, base, new = session.get_plain('proxies', name), info.links[name].base, _without_name(proxy)
            merged = merge_proxy(current, base, new)
            if merged != current:
                plan.updated.append((name, source.name, merged, new))
    plan.removed = [(name, node) for (node, number), name in known.items() if (node, number) not in available and node not in unknown]
    return plan


def _insert_member(group, name, linked):
    """把新节点放在组里最后一个服务器节点后面; 没有时放在 DIRECT 等内置出站前面"""
    members = group.get('proxies')
    if not isinstance(members, list):
        group['proxies'] = members = yamlio.to_yaml_data([])
    if name in members:
        return
    places = [index + 1 for index, member in enumerate(members) if member in linked]
    if not places:
        places = [next((index for index, member in enumerate(members) if member in FIXED_MEMBERS), len(members))]
    members.insert(max(places), name)


def apply_sync(session, plan):
    """把计划写进草稿, 返回新加入的节点在配置里的名称"""
    info, groups = session.info, session.follow_groups()
    for name, _ in plan.removed:
        info.links.pop(name, None)
        session.remove('proxies', name)
    for name, _, merged, new in plan.updated:
        session.put('proxies', name, merged)
        info.links[name].base = new
    added = []
    for node, number, proxy in plan.added:
        name = links.unique_name(str(proxy.get('name') or proxy.get('type')), set(session.targets()))
        session.put('proxies', name, dict(proxy, name=name))
        for group in groups:
            entry = session.get('proxy-groups', group)
            if entry is not None:
                _insert_member(entry, name, set(info.links))
        info.links[name] = NodeLink(node, number, _without_name(proxy))
        added.append(name)
    if added:
        session.revision += 1
        info.groups = groups
        info.excluded = [name for name in info.excluded if name not in {node for node, _, _ in plan.added}]
    return added


def sync_all(config_dir, skip=()):
    """更新所有「跟随服务器节点」的配置并保存, 返回 [(文件名, SyncPlan)], 只包含有变化的

    Args:
        skip: 不处理的文件(正在编辑、有未保存修改的)
    Raises:
        ConfigError: 服务器的 config.yaml 或附加信息无法解析
    """
    sources, result = source_nodes(config_dir), []
    for file, info in load_index(config_dir).items():
        if not info.follow or file in skip or not profile_path(config_dir, file).exists():
            continue
        try:
            session = ClientSession(config_dir, file, info)
        except ConfigError:
            continue
        plan = plan_sync(session, sources)
        if plan:
            apply_sync(session, plan)
            session.commit()
            result.append((file, plan))
    return result


# ============================= 新建、改名、复制、删除 =============================

def names(config_dir):
    """所有客户端配置的名称"""
    return [stem(file) for file in subscription.list_exports(config_dir)]


def name_error(name, config_dir, current=None):
    error = subscription.export_name_error(name)
    if error:
        return error
    if name.startswith('.'):
        return tr('文件名不能以点开头')
    if name != current and profile_path(config_dir, name + SUFFIX).exists():
        return tr('已经有一份叫 {name} 的配置').format(name=name)
    return None


def create(config_dir, name, nodes, options=None, device='other', follow=True, sources=None):
    """用服务器上的节点新建一份客户端配置, 返回文件名

    Args:
        nodes: 服务器节点的名称
        options: client_config.ClientOptions
        sources: source_nodes() 的结果, 不给出时重新读取
    Raises:
        ConfigError: 名称不能用
        ValueError: 没有可用的节点
    """
    error = name_error(name, config_dir)
    if error:
        raise ConfigError(error)
    options = options or client_config.ClientOptions()
    info = ProfileInfo(device=device, template=options.template, follow=follow, created=_now())
    proxies = []
    for source in source_nodes(config_dir) if sources is None else sources:
        if source.name not in nodes:
            if source.proxies:
                info.excluded.append(source.name)
            continue
        for number, proxy in enumerate(source.proxies or ()):
            unique = links.unique_name(str(proxy.get('name') or proxy.get('type')), set(info.links))
            info.links[unique] = NodeLink(source.name, number, _without_name(proxy))
            proxies.append(dict(proxy, name=unique))
    config = client_config.build(proxies, options)
    info.groups = [group['name'] for group in config['proxy-groups'] if set(info.links) <= set(group.get('proxies') or [])]
    info.updated = info.created
    file = name + SUFFIX
    yamlio.write_text_atomic(profile_path(config_dir, file), yamlio.dump_block(config), mode=0o600)
    _update_info(config_dir, file, info)
    return file


def create_from_text(config_dir, name, text, options=None, device='other'):
    """用已有的内容新建: 完整的配置原样保存; 只有节点(分享链接、订阅内容)时套用分流模板

    Raises:
        ConfigError: 名称不能用, 或内容无法识别
    """
    error = name_error(name, config_dir)
    if error:
        raise ConfigError(error)
    try:
        data = yamlio.loads(text)
    except ConfigError:
        data = None
    data = data if isinstance(data, dict) else {}
    if not (data.get('proxy-groups') or data.get('rules') or data.get('proxy-providers')):
        found, errors = yamlio.to_plain(data.get('proxies')) if isinstance(data.get('proxies'), list) else [], []
        if not found:
            result = links.import_text(text)
            found, errors = result.proxies, result.errors
        found = [proxy for proxy in found if isinstance(proxy, dict) and proxy.get('type')]
        if not found:
            raise ConfigError("; ".join(errors[:3]) or tr('没有找到节点, 也不是完整的配置'))
        text = yamlio.dump_block(client_config.build(client_config.collect_proxies([found]), options))
    file = name + SUFFIX
    yamlio.write_text_atomic(profile_path(config_dir, file), text if text.endswith("\n") else text + "\n", mode=0o600)
    _update_info(config_dir, file, ProfileInfo(device=device, created=_now(), updated=_now()))
    return file


def _subscriptions(config_dir):
    path = subscription.config_path(config_dir)
    return path, subscription.load(path)


def rename(config_dir, file, name):
    """改名, 使用它的订阅链接和备份一起更新; 返回新的文件名

    Raises:
        ConfigError
    """
    if name == stem(file):
        return file
    error = name_error(name, config_dir)
    if error:
        raise ConfigError(error)
    new = name + SUFFIX
    path, config = _subscriptions(config_dir)
    profile_path(config_dir, file).rename(profile_path(config_dir, new))
    backups = Path(config_dir) / MSCRIPT_DIR / BACKUP_DIR / CLIENT_BACKUPS
    if (backups / stem(file)).is_dir() and not (backups / name).exists():
        (backups / stem(file)).rename(backups / name)
    used = [item for item in config.subscriptions if item.file == file]
    for item in used:
        item.file = new
    if used:
        subscription.save(config, path)
    index = load_index(config_dir)
    if file in index:
        save_index(config_dir, {new if key == file else key: info for key, info in index.items()})
    return new


def duplicate(config_dir, file, name):
    """复制一份, 返回新的文件名; 订阅链接仍然指向原来的

    Raises:
        ConfigError
    """
    error = name_error(name, config_dir)
    if error:
        raise ConfigError(error)
    new = name + SUFFIX
    shutil.copyfile(profile_path(config_dir, file), profile_path(config_dir, new))
    profile_path(config_dir, new).chmod(0o600)
    info = copy.deepcopy(load_index(config_dir).get(file) or ProfileInfo())
    info.created = info.updated = _now()
    _update_info(config_dir, new, info)
    return new


def delete(config_dir, file):
    """删除一份配置(先备份)和使用它的订阅条目, 返回这些订阅的名称"""
    profile = ClientProfile(config_dir, file)
    if profile.path.exists():
        profile.backup()
        profile.path.unlink()
    path, config = _subscriptions(config_dir)
    used = [item.name for item in config.subscriptions if item.file == file]
    if used:
        config.subscriptions = [item for item in config.subscriptions if item.file != file]
        subscription.save(config, path)
    index = load_index(config_dir)
    if index.pop(file, None) is not None:
        save_index(config_dir, index)
    return used


# ============================= 列表 =============================

@dataclass
class ProfileSummary:
    """
    Attributes:
        error: 文件无法解析时的说明, 其余内容为空
        proxies: [(名称, 类型, 服务器节点名称或 None)]
        groups / rules / providers: 代理组名称、规则条数、规则集合数量
        routes: [(去向, [规则])], 按规则中第一次出现的顺序
        subscriptions: 使用它的订阅条目
        pending: 与服务器的差别(SyncPlan), 不能比较时为 None
    """
    file: str
    info: ProfileInfo
    error: str = ''
    proxies: list = field(default_factory=list)
    groups: list = field(default_factory=list)
    rules: int = 0
    providers: int = 0
    routes: list = field(default_factory=list)
    dns: str = ''
    tun: bool = False
    port: Optional[int] = None
    size: int = 0
    modified: Optional[datetime] = None
    subscriptions: list = field(default_factory=list)
    pending: Optional[SyncPlan] = None

    @property
    def name(self):
        return stem(self.file)

    @property
    def outdated(self):
        """服务器改过或删掉了配置里正在用的节点: 设备可能连不上"""
        return bool(self.pending and (self.pending.updated or self.pending.removed))


def _mapping(value):
    return value if isinstance(value, dict) else {}


def summarize(config_dir, file, sources=None, subscriptions=(), info=None):
    """一份配置的概况; info 为 None 时读取附加信息"""
    path = profile_path(config_dir, file)
    summary = ProfileSummary(file, info or ProfileInfo(), subscriptions=[item for item in subscriptions if item.file == file])
    try:
        stat = path.stat()
        summary.size, summary.modified = stat.st_size, datetime.fromtimestamp(stat.st_mtime).astimezone()
        session = ClientSession(config_dir, file, copy.deepcopy(info))
    except (OSError, ConfigError) as e:
        summary.error = str(e)
        return summary
    summary.info = session.info
    if not session.info.links and sources:
        session.info.links = infer_links([yamlio.to_plain(proxy) for _, proxy in session.items('proxies')], sources)
    summary.proxies = [(str(name), str(proxy.get('type') or ''), session.node_of(name)) for name, proxy in session.items('proxies')]
    summary.groups = [str(name) for name in session.names('proxy-groups')]
    summary.rules, summary.providers = len(session.rules()), len(session.names('rule-providers'))
    summary.routes = [(item.name, [line for _, line in item.rules]) for item in routing.summarize(session)[0]]
    dns = _mapping(session.section('dns'))
    summary.dns = str(dns.get('enhanced-mode') or 'normal') if dns.get('enable') else ''
    summary.tun = bool(_mapping(session.section('tun')).get('enable'))
    port = session.section('mixed-port')
    summary.port = int(port) if isinstance(port, int) else None
    if sources is not None:
        summary.pending = plan_sync(session, sources, include_new=bool(session.info.links))
    return summary


def list_profiles(config_dir, sources=None):
    """所有客户端配置的概况, 最近改过的在前

    Raises:
        ConfigError: 附加信息或订阅配置无法解析
    """
    index = load_index(config_dir)
    _, config = _subscriptions(config_dir)
    return [summarize(config_dir, file, sources, config.subscriptions, index.get(file)) for file in subscription.list_exports(config_dir)]
