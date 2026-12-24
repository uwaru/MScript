"""YAML 读写(ruamel.yaml round-trip)

保留注释、键顺序、锚点和缩进风格: 读取时探测文件现有的缩进风格, 写回时沿用;
新文件中序列的 '- ' 不缩进。
"""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError
from ruamel.yaml.scalarbool import ScalarBoolean
from ruamel.yaml.scalarfloat import ScalarFloat
from ruamel.yaml.scalarint import ScalarInt
from ruamel.yaml.scalarstring import LiteralScalarString, ScalarString

from .errors import ConfigError

# 新文件的缩进风格: (mapping 缩进, sequence 缩进, '- ' 相对父键的偏移)
DEFAULT_STYLE = (2, 2, 0)


def detect_style(text):
    """探测已有 YAML 文本的缩进风格, 返回 (mapping, sequence, offset)

    只看第一个"键: 换行 + 子映射"和第一个"键: 换行 + 块序列", 探测不到时使用默认值。
    """
    mapping = offset = None
    prev = None  # 上一个有效行: (缩进, 去掉缩进后的内容)
    for line in text.splitlines():
        content = line.strip()
        if not content or content.startswith('#') or content in ('---', '...'):
            continue
        indent = len(line) - len(line.lstrip(' '))
        if prev is not None:
            prev_indent, prev_content = prev
            if prev_content.endswith(':'):
                # 父键可能是序列项里的第一个键, 如 "- reality-config:"
                key_indent = prev_indent + (2 if prev_content.startswith('- ') else 0)
                if content.startswith('- '):
                    if offset is None and indent >= key_indent:
                        offset = indent - key_indent
                elif mapping is None and indent > key_indent:
                    mapping = indent - key_indent
        prev = (indent, content)
        if mapping is not None and offset is not None:
            break
    mapping = mapping or DEFAULT_STYLE[0]
    offset = DEFAULT_STYLE[2] if offset is None else offset
    return mapping, offset + 2, offset


def make_yaml(style=DEFAULT_STYLE, ignore_aliases=False):
    """创建 round-trip 模式的 YAML 实例

    Args:
        style: (mapping, sequence, offset), 见 detect_style
        ignore_aliases: 写出时不生成 &锚点/*别名 (状态文件等程序自己的文件使用)
    """
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.allow_unicode = True
    yaml.width = 4096  # 长字符串(如 VLESS Encryption 密钥串)不折行
    mapping, sequence, offset = style
    yaml.indent(mapping=mapping, sequence=sequence, offset=offset)
    if ignore_aliases:
        yaml.representer.ignore_aliases = lambda *args: True
    return yaml


def loads(text, yaml=None):
    """解析 YAML 文本; 语法错误时抛 ConfigError"""
    try:
        return (yaml or make_yaml()).load(text)
    except YAMLError as e:
        raise ConfigError(str(e)) from e


def dumps(data, yaml=None):
    """把数据写成 YAML 文本"""
    stream = io.StringIO()
    (yaml or make_yaml()).dump(data, stream)
    return stream.getvalue()


def to_yaml_data(obj):
    """把普通的 dict/list 转换成 ruamel 的数据结构(深拷贝)

    多行字符串(如 ECH 私钥、padding-scheme)转换为 | 块格式, 便于阅读。
    """
    if isinstance(obj, dict):
        result = CommentedMap()
        for key, value in obj.items():
            result[key] = to_yaml_data(value)
        return result
    if isinstance(obj, (list, tuple)):
        return CommentedSeq(to_yaml_data(item) for item in obj)
    if isinstance(obj, str) and not isinstance(obj, ScalarString) and '\n' in obj:
        return LiteralScalarString(obj)
    return obj


def to_plain(obj):
    """把 ruamel 读出的数据转换成普通的 dict/list/str/int/float/bool(深拷贝)"""
    if isinstance(obj, dict):
        return {to_plain(key): to_plain(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_plain(item) for item in obj]
    if isinstance(obj, ScalarBoolean):
        return bool(obj)
    if isinstance(obj, ScalarInt):
        return int(obj)
    if isinstance(obj, ScalarFloat):
        return float(obj)
    if isinstance(obj, ScalarString):
        return str(obj)
    return obj


def update_map(node, new):
    """把 node 的内容改成 new, 没有变化的键保持原样(包括注释、引号和锚点)

    Args:
        node: ruamel 的映射, 直接修改
        new: 普通的 dict
    Returns:
        bool: 做不到时(要删除的键来自 <<: 合并)返回 False, 需要整个替换
    """
    for key in [key for key in node if key not in new]:
        try:
            del node[key]
        except KeyError:
            return False
    previous = None
    for key, value in new.items():
        if key not in node:
            keys = list(node)
            position = keys.index(previous) + 1 if previous in keys else 0
            if keys and position == len(keys) and _ends_with_comment(node):
                position -= 1       # 末尾的注释属于后面的内容, 新键放在它前面
            if node.merge:
                node[key] = to_yaml_data(value)
            else:
                node.insert(position, key, to_yaml_data(value))
        elif to_plain(node[key]) != value:
            child = node[key]
            if not (isinstance(child, CommentedMap) and isinstance(value, dict) and not has_anchor(child)
                    and update_map(child, value)):
                node[key] = to_yaml_data(value)
        previous = key
    return to_plain(node) == new


def has_anchor(node):
    """节点带有 &锚点, 其它地方可能用 *别名 引用它"""
    return bool(getattr(node, 'anchor', None) and node.anchor.value)


def _ends_with_comment(node):
    while isinstance(node, (CommentedMap, CommentedSeq)) and node:
        last = next(reversed(node)) if isinstance(node, CommentedMap) else len(node) - 1
        if node.ca.items.get(last):
            return True
        node = node[last]
    return False


def write_text_atomic(path, text, mode=None):
    """先写临时文件再替换, 中途出错不会留下半份文件

    Args:
        mode: 新文件的权限; 文件已存在时保留原权限
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        mode = path.stat().st_mode & 0o777
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


# ============================= 展示用 =============================

def dump_block(data):
    """多行 YAML(展示客户端配置用)"""
    return dumps(to_yaml_data(data), make_yaml(ignore_aliases=True))


def dump_flow(data):
    """单行 Compact 格式(展示客户端配置用)"""
    yaml = make_yaml(ignore_aliases=True)
    yaml.default_flow_style = True
    return dumps(_to_flow(data), yaml).strip()


def _to_flow(obj):
    """转换成全部 flow 风格的结构(多行字符串保持为普通字符串, 由 dumper 加引号转义)"""
    if isinstance(obj, dict):
        result = CommentedMap()
        result.fa.set_flow_style()
        for key, value in obj.items():
            result[key] = _to_flow(value)
        return result
    if isinstance(obj, (list, tuple)):
        result = CommentedSeq(_to_flow(item) for item in obj)
        result.fa.set_flow_style()
        return result
    return obj
