"""编辑会话: 在内存中修改 config.yaml 的草稿, 预览差异后再写入

草稿是 ServerProfile 的数据(ruamel round-trip 结构), 写入前可以查看与磁盘文件的差异;
写入时检查文件在编辑期间是否被其它操作修改过。

命名集合:
    proxies / proxy-groups / listeners
                                    列表, 条目用 name 键命名
    proxy-providers / rule-providers / sub-rules
                                    映射, 键为名称(sub-rules 的值是规则列表)
"""

from __future__ import annotations

from mscript.i18n import tr

import copy
import difflib
from pathlib import Path

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from . import rules as rule_lib
from . import tunnels, yamlio
from .profile import ServerProfile

LIST_COLLECTIONS = ('proxies', 'proxy-groups', 'listeners')
MAP_COLLECTIONS = ('proxy-providers', 'rule-providers', 'sub-rules')
COLLECTIONS = LIST_COLLECTIONS + MAP_COLLECTIONS

# 新增顶层键时的排列顺序(已有的键保持原位置)
TOP_ORDER = (
    'mixed-port', 'port', 'socks-port', 'redir-port', 'tproxy-port', 'allow-lan', 'bind-address', 'mode',
    'log-level', 'ipv6', 'unified-delay', 'tcp-concurrent', 'find-process-mode', 'keep-alive-interval',
    'external-controller', 'secret', 'geodata-mode', 'geo-auto-update', 'geo-update-interval', 'profile',
    'hosts', 'dns', 'tun', 'sniffer', 'proxies', 'proxy-providers', 'proxy-groups', 'rule-providers', 'rules',
    'sub-rules', 'tunnels', 'listeners',
)


def includes_all(group):
    """代理组自动包含所有代理或所有代理集合, 不需要列出成员"""
    return any(group.get(key) for key in ('include-all', 'include-all-proxies', 'include-all-providers'))


class ConfigSession:
    """config.yaml 的编辑草稿

    用法:
        session = ConfigSession(config_dir)
        session.put('proxy-groups', 'AI', group)
        print(session.diff())
        session.mark_saved(...)     # 由 system.apply.commit 写入后调用
    """

    def __init__(self, config_dir):
        self.config_dir = Path(config_dir)
        self.revision = 0       # 每次修改草稿后加 1
        self.reload()

    def load_profile(self):
        """草稿对应的文件"""
        return ServerProfile.load(self.config_dir)

    def reload(self):
        """丢弃草稿, 重新读取文件

        Raises:
            ConfigError: 文件无法解析
        """
        self.profile = self.load_profile()
        path = self.profile.path
        self.file_text = path.read_bytes().decode('utf-8') if path.exists() else ''
        self.base_dump = self.profile.dumps()
        self.revision += 1

    @property
    def data(self):
        return self.profile.data

    @property
    def path(self):
        return self.profile.path

    @property
    def dirty(self):
        return self.profile.dumps() != self.base_dump

    def candidate_text(self):
        """写入后的 config.yaml 内容"""
        return self.profile.dumps()

    def diff(self, context=3):
        """磁盘文件 → 草稿的差异(unified diff), 没有差异时为空字符串"""
        before = self.file_text.splitlines(keepends=True)
        after = self.candidate_text().splitlines(keepends=True)
        name = self.path.name
        return ''.join(difflib.unified_diff(before, after, name, tr('{name} (修改后)').format(name=name), n=context))

    def disk_changed(self):
        """文件在打开草稿之后是否被修改过"""
        current = self.path.read_bytes().decode('utf-8') if self.path.exists() else ''
        return current != self.file_text

    def mark_saved(self, text):
        """草稿已写入磁盘"""
        self.file_text = text
        self.base_dump = self.profile.dumps()
        self.revision += 1

    # ============================= 顶层键 =============================

    def section(self, key, default=None):
        value = self.data.get(key)
        return default if value is None else value

    def set_section(self, key, value):
        """设置顶层键; 新键按 TOP_ORDER 插在排在它前面的最后一个已有键之后(没有时放在最前面)"""
        self.revision += 1
        if key in self.data and self._update(self.data[key], value):
            return
        node = value if isinstance(value, (CommentedMap, CommentedSeq)) else yamlio.to_yaml_data(value)
        if key in self.data:
            self.data[key] = node
            return
        order = {name: index for index, name in enumerate(TOP_ORDER)}
        rank = order.get(key, len(TOP_ORDER) - 1)
        position = 0
        for index, existing in enumerate(self.data):
            if order.get(existing, len(TOP_ORDER) - 1) <= rank:
                position = index + 1
        self.data.insert(position, key, node)

    @staticmethod
    def _update(existing, value):
        """在原对象上修改, 保留没有变化的内容和注释; 不能这样修改时返回 False"""
        if isinstance(value, (CommentedMap, CommentedSeq)):
            return False
        if yamlio.to_plain(existing) == value:
            return True
        return (isinstance(existing, CommentedMap) and isinstance(value, dict) and not yamlio.has_anchor(existing)
                and yamlio.update_map(existing, value))

    def remove_section(self, key):
        if key in self.data:
            self.revision += 1
            del self.data[key]
            return True
        return False

    def top_keys(self):
        return list(self.data.keys())

    # ============================= 没有名称的列表 =============================

    def set_entry(self, key, index, value):
        """修改顶层列表中的一项: index 为 None 时加在最后, value 为 None 时删除; 其它项和它们的注释不变"""
        self.revision += 1
        entries = self.data.get(key)
        if not isinstance(entries, list):
            self.data.pop(key, None)
            self.set_section(key, [value])
        elif value is None:
            del entries[index]
            if not entries:
                del self.data[key]
        elif index is None:
            entries.append(yamlio.to_yaml_data(value))
        elif not self._update(entries[index], value):
            entries[index] = yamlio.to_yaml_data(value)

    def move_entry(self, key, index, delta):
        self.revision += 1
        entries = self.data[key]
        entries.insert(index + delta, entries.pop(index))

    # ============================= 命名集合 =============================

    def _container(self, kind, create=False):
        value = self.data.get(kind)
        expected = list if kind in LIST_COLLECTIONS else dict
        if not isinstance(value, expected):
            if not create:
                return CommentedSeq() if expected is list else CommentedMap()
            self.set_section(kind, CommentedSeq() if expected is list else CommentedMap())
            value = self.data[kind]
        return value

    def items(self, kind):
        """[(名称, 条目)], 条目是草稿中的原对象"""
        container = self._container(kind)
        if kind in LIST_COLLECTIONS:
            return [(item.get('name'), item) for item in container if isinstance(item, dict)]
        return list(container.items())

    def names(self, kind):
        return [name for name, _ in self.items(kind)]

    def get(self, kind, name):
        for item_name, item in self.items(kind):
            if item_name == name:
                return item
        return None

    def get_plain(self, kind, name):
        """条目的普通 dict/list 副本"""
        item = self.get(kind, name)
        return None if item is None else yamlio.to_plain(item)

    def put(self, kind, name, item, old_name=None):
        """新增或替换条目; old_name 不同于 name 时为改名(保持原位置, 并更新其它地方的引用)

        Returns:
            str: 'added' / 'replaced'
        """
        self.revision += 1
        container = self._container(kind, create=True)
        key = old_name if old_name is not None else name
        # ruamel 结构(如 YAML 编辑器解析出的内容)直接使用, 保留其中的注释
        made = isinstance(item, (CommentedMap, CommentedSeq))
        if kind in LIST_COLLECTIONS:
            if made:
                item['name'] = name
            else:
                item = dict(item, name=name)
            index = next((i for i, existing in enumerate(container)
                          if isinstance(existing, dict) and existing.get('name') == key), None)
            if index is None:
                container.append(item if made else yamlio.to_yaml_data(item))
                return 'added'
            if not self._update(container[index], item):
                container[index] = item if made else yamlio.to_yaml_data(item)
        elif key not in container:
            container[name] = item if made else yamlio.to_yaml_data(item)
            return 'added'
        else:
            node = container[key]
            if not self._update(node, item):
                node = item if made else yamlio.to_yaml_data(item)
            if key == name:
                container[name] = node
            else:
                position = list(container.keys()).index(key)
                del container[key]
                container.insert(position, name, node)
        if old_name is not None and old_name != name:
            self.rename_references(kind, old_name, name)
        return 'replaced'

    def move(self, kind, name, delta):
        """把条目上移(delta<0)或下移; 移动了返回 True"""
        container = self._container(kind)
        names = self.names(kind)
        if name not in names:
            return False
        index = names.index(name)
        target = index + delta
        if not 0 <= target < len(names):
            return False
        self.revision += 1
        if kind in LIST_COLLECTIONS:
            item = container.pop(index)
            container.insert(target, item)
        else:
            value = container[name]
            del container[name]
            container.insert(target, name, value)
        return True

    def remove(self, kind, name):
        """删除条目, 并清理其它地方对它的引用; 返回清理说明列表"""
        self.revision += 1
        container = self._container(kind)
        if kind in LIST_COLLECTIONS:
            indexes = [i for i, item in enumerate(container) if isinstance(item, dict) and item.get('name') == name]
            for index in reversed(indexes):
                del container[index]
        elif name in container:
            del container[name]
        return self._cascade(kind, name, apply=True)

    def references(self, kind, name):
        """其它地方对条目的引用(删除时会被清理), 返回说明列表"""
        return self._cascade(kind, name, apply=False)

    # ============================= 规则 =============================

    def rules(self, sub=None):
        """规则列表(字符串); sub 为子规则名称时返回该子规则"""
        if sub is None:
            value = self.data.get('rules')
        else:
            value = self._container('sub-rules').get(sub)
        return [str(line) for line in value] if isinstance(value, list) else []

    def set_rules(self, lines, sub=None):
        self.revision += 1
        seq = CommentedSeq(str(line) for line in lines)
        if sub is None:
            if not lines and 'rules' not in self.data:
                return
            self.set_section('rules', seq)
        else:
            self._container('sub-rules', create=True)[sub] = seq

    def rule_lists(self):
        """所有规则列表: [(None, rules), (子规则名, rules), ...]"""
        result = [(None, self.rules())]
        result += [(name, self.rules(name)) for name in self.names('sub-rules')]
        return result

    def targets(self):
        """规则和代理组可以使用的出站: 代理和代理组名称"""
        return self.names('proxies') + self.names('proxy-groups')

    def rule_context(self):
        return rule_lib.RuleContext(targets=set(self.targets()), rule_sets=set(self.names('rule-providers')),
                                    sub_rules=set(self.names('sub-rules')))

    def listener_names(self):
        return [item.get('name') for item in self.data.get('listeners') or [] if isinstance(item, dict)]

    # ============================= 引用 =============================

    def rename_references(self, kind, old, new):
        """条目改名后更新引用它的地方"""
        self.revision += 1
        if kind in ('proxies', 'proxy-groups'):
            for _, group in self.items('proxy-groups'):
                members = group.get('proxies')
                if isinstance(members, list):
                    for index, member in enumerate(members):
                        if member == old:
                            members[index] = new
            self._rewrite_rules(lambda line: rule_lib.rename_target(line, old, new))
            for provider_kind in ('proxy-providers', 'rule-providers'):
                for _, entry in self.items(provider_kind):
                    if isinstance(entry, dict) and entry.get('proxy') == old:
                        entry['proxy'] = new
            for _, proxy in self.items('proxies'):
                if proxy.get('dialer-proxy') == old:
                    proxy['dialer-proxy'] = new
            for _, item in self.items('listeners'):
                if item.get('proxy') == old:
                    item['proxy'] = new
            for index, tunnel in enumerate(self.section('tunnels') or []):
                if tunnels.proxy_of(tunnel) == old:
                    self.data['tunnels'][index] = tunnels.with_proxy(tunnel, new)
        elif kind == 'proxy-providers':
            for _, group in self.items('proxy-groups'):
                use = group.get('use')
                if isinstance(use, list):
                    for index, member in enumerate(use):
                        if member == old:
                            use[index] = new
        elif kind == 'rule-providers':
            self._rewrite_rules(lambda line: rule_lib.rename_rule_set(line, old, new))
        elif kind == 'sub-rules':
            self._rewrite_rules(lambda line: rule_lib.rename_sub_rule(line, old, new))
            for _, item in self.items('listeners'):
                if item.get('rule') == old:
                    item['rule'] = new
            for _, item in self.items('proxies'):
                if item.get('target-sub-rule') == old:
                    item['target-sub-rule'] = new
        elif kind == 'listeners':
            self._rewrite_rules(lambda line: rule_lib.rename_inbound(line, old, new))

    def _rewrite_rules(self, rewrite):
        for sub, lines in self.rule_lists():
            new_lines = [rewrite(line) for line in lines]
            if new_lines != lines:
                self.set_rules(new_lines, sub)

    def _drop_rules(self, predicate, apply):
        notes = []
        for sub, lines in self.rule_lists():
            dropped = [line for line in lines if predicate(line)]
            if not dropped:
                continue
            where = tr('规则') if sub is None else tr('子规则 {sub}').format(sub=sub)
            notes += [tr('{where}: 删除 {line}').format(where=where, line=line) for line in dropped]
            if apply:
                self.set_rules([line for line in lines if not predicate(line)], sub)
        return notes

    def _cascade(self, kind, name, apply):
        notes = []
        if kind in ('proxies', 'proxy-groups'):
            for group_name, group in self.items('proxy-groups'):
                members = group.get('proxies')
                if not isinstance(members, list) or name not in members:
                    continue
                notes.append(tr('代理组 {group_name}: 移除成员 {name}').format(group_name=group_name, name=name))
                if apply:
                    for index in reversed([i for i, m in enumerate(members) if m == name]):
                        del members[index]
                    if not members and not group.get('use') and not includes_all(group):
                        members.append('DIRECT')
                        notes.append(tr('代理组 {group_name} 没有成员了, 已加入 DIRECT').format(group_name=group_name))
            notes += self._drop_rules(lambda line: rule_lib.references_target(line, name), apply)
            for provider_kind in ('proxy-providers', 'rule-providers'):
                for provider_name, entry in self.items(provider_kind):
                    if isinstance(entry, dict) and entry.get('proxy') == name:
                        notes.append(tr('{provider_kind} {provider_name}: 不再通过 {name} 下载').format(provider_kind=provider_kind, provider_name=provider_name, name=name))
                        if apply:
                            del entry['proxy']
            for proxy_name, proxy in self.items('proxies'):
                if proxy.get('dialer-proxy') == name:
                    notes.append(tr('代理 {proxy_name}: 移除 dialer-proxy').format(proxy_name=proxy_name))
                    if apply:
                        del proxy['dialer-proxy']
        elif kind == 'proxy-providers':
            for group_name, group in self.items('proxy-groups'):
                use = group.get('use')
                if isinstance(use, list) and name in use:
                    notes.append(tr('代理组 {group_name}: 不再使用代理集合 {name}').format(group_name=group_name, name=name))
                    if apply:
                        for index in reversed([i for i, m in enumerate(use) if m == name]):
                            del use[index]
                        if not use:
                            del group['use']
                        if not group.get('proxies') and not group.get('use') and not includes_all(group):
                            group['proxies'] = CommentedSeq(['DIRECT'])
                            notes.append(tr('代理组 {group_name} 没有成员了, 已加入 DIRECT').format(group_name=group_name))
        elif kind == 'rule-providers':
            notes += self._drop_rules(lambda line: rule_lib.references_rule_set(line, name), apply)
        elif kind == 'sub-rules':
            notes += self._drop_rules(lambda line: rule_lib.references_sub_rule(line, name), apply)
            notes += self._clear('listeners', 'rule', name, apply)
        elif kind == 'listeners':
            notes += self._drop_rules(lambda line: rule_lib.references_inbound(line, name), apply)
            if apply:
                self._rewrite_rules(lambda line: rule_lib.rename_inbound(line, name, None))
        if kind in ('proxies', 'proxy-groups'):
            notes += self._clear('listeners', 'proxy', name, apply)
            for index, tunnel in enumerate(self.section('tunnels') or []):
                if tunnels.proxy_of(tunnel) == name:
                    notes.append(tr('端口转发 {address}: 不再经过 {name}').format(address=tunnels.parse(tunnel)['address'], name=name))
                    if apply:
                        self.data['tunnels'][index] = tunnels.with_proxy(tunnel, None)
        return notes

    def _clear(self, kind, key, name, apply):
        """清除条目中引用 name 的一项"""
        notes = []
        for item_name, item in self.items(kind):
            if item.get(key) == name:
                notes.append(tr('{item}: 不再使用 {name}').format(item=item_name, name=name))
                if apply:
                    del item[key]
        return notes

    def snapshot(self):
        """草稿的深拷贝(撤销单步操作用)"""
        return copy.deepcopy(self.data)

    def restore_snapshot(self, data):
        self.revision += 1
        self.profile.data = data
