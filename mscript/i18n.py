"""界面语言: 英语、俄语、波斯语、繁体中文、简体中文

源代码中的界面文字是简体中文, 用 tr(文字) 取当前语言的翻译(mscript/locales/<语言>.json,
键为简体中文原文)。没有对应翻译时依次使用英语翻译、原文。

语言在导入界面模块之前设置(模块级的文字在导入时翻译), 运行中切换语言需要重新启动程序。
界面偏好文件(ui.yaml)中的 language 记录用户选择的语言。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# (代码, 本地名称, 英文名称), 按显示顺序
LANGUAGES = (
    ('en', 'English', 'English'),
    ('ru', 'Русский', 'Russian'),
    ('fa', 'فارسی', 'Persian'),
    ('zh_Hant', '繁體中文', 'Traditional Chinese'),
    ('zh_Hans', '简体中文', 'Simplified Chinese'),
)
CODES = tuple(code for code, _, _ in LANGUAGES)
DEFAULT = 'en'
SOURCE = 'zh_Hans'
LOCALE_DIR = Path(__file__).resolve().parent / "locales"
RESTART_CODE = 75

# 英语中跟在 1 后面时用单数的名词: 复数 → 单数
SINGULAR = {word: word[:-1] for word in (
    'backups', 'bytes', 'changes', 'connections', 'conns', 'cores', 'days', 'devices', 'errors', 'fields', 'groups', 'hours', 'items', 'keys', 'lines', 'links',
    'minutes', 'nodes', 'ports', 'problems', 'providers', 'rules', 'seconds', 'subscriptions', 'targets')}
SINGULAR |= {'addresses': 'address', 'copies': 'copy', 'entries': 'entry', 'proxies': 'proxy'}
_ONE = re.compile(rf"(?<![\w.,:+-])1 ((?:[a-z]+ ){{0,2}}?)({'|'.join(SINGULAR)})\b")

_language = DEFAULT
_catalog = {}
_fallback = {}


def _load(code):
    path = LOCALE_DIR / f"{code}.json"
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def set_language(code):
    """切换当前语言(未知的代码使用默认语言), 返回实际使用的语言代码"""
    global _language, _catalog, _fallback
    code = code if code in CODES else DEFAULT
    _language = code
    _catalog = {} if code == SOURCE else _load(code)
    _fallback = {} if code in (SOURCE, 'en') else _load('en')
    return code


def language():
    return _language


class _English(str):
    """带占位符的英语文字: 填入的数量是 1 时, 后面的名词用单数"""

    def format(self, *args, **kwargs):
        return _ONE.sub(lambda found: f"1 {found.group(1)}{SINGULAR[found.group(2)]}", super().format(*args, **kwargs))


def tr(text):
    """text(简体中文原文)在当前语言下的文字"""
    if _language == SOURCE:
        return text
    found = _catalog.get(text) or _fallback.get(text) or text
    return _English(found) if _language == 'en' and '{' in found else found


def label(code):
    """语言选择列表中的名称: 本地名称\\英文名称"""
    for item_code, native, english in LANGUAGES:
        if item_code == code:
            return f"{native}\\{english}"
    return code


def is_rtl(code=None):
    return (code or _language) == 'fa'


# ============================= 偏好文件 =============================

def _read_prefs(path):
    from .core import yamlio
    from .core.errors import ConfigError
    try:
        data = yamlio.to_plain(yamlio.loads(Path(path).read_text(encoding='utf-8')))
    except (OSError, ConfigError):
        return {}
    return data if isinstance(data, dict) else {}


def load_language(path):
    """偏好文件中保存的语言, 没有保存过时返回 None"""
    code = _read_prefs(path).get('language')
    return code if code in CODES else None


def save_preference(path, key, value):
    """更新偏好文件中的一项(保留其它项)"""
    from .core import yamlio
    data = _read_prefs(path)
    data[key] = value
    try:
        yamlio.write_text_atomic(Path(path), yamlio.dump_block(data), mode=0o600)
    except OSError:
        pass


def save_language(path, code):
    save_preference(path, 'language', code)
