"""规则集合(rule-providers): 预设目录、表单字段和条目构造

预设来源:
    MetaCubeX meta-rules-dat 的 GeoSite / GeoIP 规则集(mrs 格式)
    SukkaW 的规则集 ruleset.skk.moe(Clash 文本格式)
"""

from __future__ import annotations

from mscript.i18n import tr

import re
from dataclasses import dataclass

from . import options, validators
from .forms import Field, merge_changes, optional_int, parse_list, text

GEOSITE_URL = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/meta/geo/geosite/{}.mrs"
GEOIP_URL = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/meta/geo/geoip/{}.mrs"
SUKKA_URL = "https://ruleset.skk.moe/Clash/{}.txt"
DEFAULT_INTERVAL = 86400
NAME_PATTERN = re.compile(r'^[A-Za-z0-9_.!\-\u4e00-\u9fff]+$')

SOURCE_GEOSITE = tr('Geo 域名')
SOURCE_GEOIP = "Geo IP"
SOURCE_SUKKA = "SukkaW"

BEHAVIORS = (('domain', tr('domain 域名列表')), ('ipcidr', tr('ipcidr IP 网段列表')), ('classical', tr('classical 完整规则')))
FORMATS = (('mrs', tr('mrs 二进制')), ('yaml', 'yaml'), ('text', tr('text 每行一条')))
FORMAT_EXT = {'mrs': 'mrs', 'yaml': 'yaml', 'text': 'list'}


@dataclass(frozen=True)
class Preset:
    """一个预设的规则集合

    Attributes:
        name: 写入 rule-providers 时使用的名称
        category: 分类(ads / ai / stream / telegram / proxy / cn / private / other), 用于模板
        ip: 按 IP 匹配(分流时可以加 no-resolve)
    """
    name: str
    label: str
    source: str
    behavior: str
    format: str
    url: str
    category: str
    ip: bool = False

    @property
    def title(self):
        return f"{self.source} · {self.label} ({self.name})"

    def provider(self, proxy=None):
        return provider_entry('http', self.behavior, self.format, self.name, url=self.url, proxy=proxy)


def _geosite(code, label, category):
    return Preset(f"geosite-{code}", label, SOURCE_GEOSITE, 'domain', 'mrs', GEOSITE_URL.format(code), category)


def _geoip(code, label, category):
    return Preset(f"geoip-{code}", label, SOURCE_GEOIP, 'ipcidr', 'mrs', GEOIP_URL.format(code), category, ip=True)


def _sukka(path, label, category):
    kind, _, name = path.partition('/')
    behavior = 'domain' if kind == 'domainset' else 'classical'
    return Preset(f"sukka-{name}-{kind}".replace('_', '-'), label, SOURCE_SUKKA, behavior, 'text',
                  SUKKA_URL.format(path), category, ip=kind == 'ip')


PRESETS = (
    _geosite('category-ads-all', tr('广告域名'), 'ads'),
    _geosite('private', tr('局域网与保留域名'), 'private'),
    _geosite('cn', tr('中国大陆域名'), 'cn'),
    _geosite('geolocation-!cn', tr('非中国大陆域名'), 'proxy'),
    _geosite('category-ai-!cn', tr('AI 服务(非中国大陆)'), 'ai'),
    _geosite('openai', "OpenAI / ChatGPT", 'ai'),
    _geosite('anthropic', "Anthropic / Claude", 'ai'),
    _geosite('google', "Google", 'other'),
    _geosite('youtube', "YouTube", 'stream'),
    _geosite('netflix', "Netflix", 'stream'),
    _geosite('disney', "Disney+", 'stream'),
    _geosite('hbo', "HBO", 'stream'),
    _geosite('primevideo', "Prime Video", 'stream'),
    _geosite('spotify', "Spotify", 'stream'),
    _geosite('tiktok', "TikTok", 'stream'),
    _geosite('bilibili', tr('哔哩哔哩'), 'cn'),
    _geosite('telegram', "Telegram", 'telegram'),
    _geosite('twitter', "X / Twitter", 'other'),
    _geosite('facebook', "Facebook / Instagram", 'other'),
    _geosite('github', "GitHub", 'other'),
    _geosite('microsoft', "Microsoft", 'other'),
    _geosite('bing', "Bing", 'other'),
    _geosite('apple', "Apple", 'other'),
    _geosite('steam', "Steam", 'other'),
    _geosite('category-porn', tr('成人网站'), 'other'),
    _geoip('private', tr('局域网 IP'), 'private'),
    _geoip('cn', tr('中国大陆 IP'), 'cn'),
    _geoip('telegram', "Telegram IP", 'telegram'),
    _geoip('netflix', "Netflix IP", 'stream'),
    _geoip('google', "Google IP", 'other'),
    _geoip('twitter', "X / Twitter IP", 'other'),
    _geoip('facebook', "Facebook IP", 'other'),
    _sukka('domainset/reject', tr('广告与追踪(域名)'), 'ads'),
    _sukka('non_ip/reject', tr('广告与追踪(规则)'), 'ads'),
    _sukka('ip/reject', tr('广告与追踪(IP)'), 'ads'),
    _sukka('non_ip/ai', tr('AI 服务'), 'ai'),
    _sukka('non_ip/stream', tr('流媒体'), 'stream'),
    _sukka('ip/stream', tr('流媒体 IP'), 'stream'),
    _sukka('non_ip/telegram', "Telegram", 'telegram'),
    _sukka('ip/telegram', "Telegram IP", 'telegram'),
    _sukka('non_ip/global', tr('常见境外服务'), 'proxy'),
    _sukka('non_ip/domestic', tr('常见国内服务'), 'cn'),
    _sukka('ip/domestic', tr('国内服务 IP'), 'cn'),
    _sukka('ip/china_ip', tr('中国大陆 IPv4'), 'cn'),
    _sukka('ip/china_ip_ipv6', tr('中国大陆 IPv6'), 'cn'),
    _sukka('non_ip/lan', tr('局域网'), 'private'),
    _sukka('ip/lan', tr('局域网 IP'), 'private'),
    _sukka('non_ip/microsoft', "Microsoft", 'other'),
    _sukka('non_ip/apple_services', tr('Apple 服务'), 'other'),
    _sukka('domainset/cdn', tr('常见 CDN(域名)'), 'other'),
    _sukka('non_ip/cdn', tr('常见 CDN(规则)'), 'other'),
    _sukka('domainset/download', tr('大文件下载(域名)'), 'other'),
    _sukka('non_ip/download', tr('大文件下载(规则)'), 'other'),
    _sukka('domainset/speedtest', tr('测速网站'), 'other'),
)
PRESETS_BY_NAME = {preset.name: preset for preset in PRESETS}


def preset(name):
    return PRESETS_BY_NAME[name]


def presets_in(*categories, source=None):
    return [p for p in PRESETS if p.category in categories and (source is None or p.source == source)]


# ============================= 条目构造 =============================

def default_path(name, fmt):
    return f"./rules/{name}.{FORMAT_EXT.get(fmt, 'yaml')}"


def provider_entry(provider_type, behavior, fmt, name, url=None, path=None, interval=DEFAULT_INTERVAL, proxy=None,
                   payload=None):
    """一个 rule-provider 条目(键顺序与 mihomo 文档一致)"""
    entry = {'type': provider_type, 'behavior': behavior}
    if provider_type != 'inline':
        entry['format'] = fmt
    if provider_type == 'http':
        entry['url'] = url
        entry['path'] = path or default_path(name, fmt)
        if interval:
            entry['interval'] = interval
        if proxy:
            entry['proxy'] = proxy
    elif provider_type == 'file':
        entry['path'] = path or default_path(name, fmt)
    else:
        entry['payload'] = list(payload or [])
    return entry


def name_error(name, existing=(), current=None):
    if not name:
        return tr('名称不能为空')
    if name == current:
        return None
    if not NAME_PATTERN.match(name):
        return tr('名称只能包含字母、数字、中文和 . _ - !')
    if name in existing:
        return tr('名称 {name} 已存在').format(name=name)
    return None


def more_fields():
    """少用的下载设置; 键就是配置中的键"""
    return options.declare("header:bars size-limit:int path-in-bundle", tr('下载'), visible=lambda v: v.get('type', 'http') == 'http', advanced=True,
                           scope='provider')


def form_fields(existing_names, proxy_choices, current=None):
    """rule-provider 的表单字段

    Args:
        existing_names: 已有的 rule-providers 名称(检查重名)
        proxy_choices: 下载时可以使用的出站 [(值, 说明)], 第一项为不使用代理
        current: 编辑时的原名称
    """
    http = lambda v: v.get('type') == 'http'
    return [
        Field('name', tr('名称'), required=True, section=tr('规则集合'),
              check=lambda value, v, ctx: name_error(value, existing_names, current)),
        Field('type', tr('来源'), 'select', default='http', section=tr('规则集合'),
              choices=(('http', tr('http 远程下载')), ('file', tr('file 本地文件')), ('inline', tr('inline 直接写在配置中')))),
        Field('behavior', tr('类型'), 'select', default='domain', choices=BEHAVIORS, section=tr('规则集合')),
        Field('format', tr('文件格式'), 'select', default='mrs', section=tr('规则集合'),
              choices=lambda v: FORMATS if v.get('behavior') != 'classical' else FORMATS[1:],
              visible=lambda v: v.get('type') != 'inline', help=tr('mrs 只支持 domain 和 ipcidr')),
        Field('url', tr('下载地址'), required=True, section=tr('规则集合'), visible=http,
              check=lambda value, v, ctx: validators.http_url_error(value)),
        Field('path', tr('保存路径'), section=tr('规则集合'), visible=lambda v: v.get('type') != 'inline',
              placeholder=tr('留空自动生成 ./rules/<名称>.<格式>'), required=False,
              help=tr('相对 mihomo 工作目录; file 类型需要自己放置该文件')),
        Field('interval', tr('更新间隔(秒)'), 'int', default=DEFAULT_INTERVAL, optional=True, section=tr('规则集合'),
              visible=http),
        Field('proxy', tr('下载使用的出站'), 'select', default='', choices=proxy_choices, section=tr('规则集合'),
              visible=http),
        Field('payload', tr('规则内容'), 'list', section=tr('规则集合'), visible=lambda v: v.get('type') == 'inline',
              required=True, sep='\n', help=tr('每行一条; classical 类型写完整规则(如 DOMAIN-SUFFIX,a.com)')),
        *more_fields(),
    ]


def values_from(name, entry):
    """已有条目 → 表单初始值"""
    entry = entry or {}
    return {
        'name': name,
        'type': entry.get('type', 'http'),
        'behavior': entry.get('behavior', 'domain'),
        'format': entry.get('format', 'yaml'),
        'url': entry.get('url', ''),
        'path': entry.get('path', ''),
        'interval': entry.get('interval'),
        'proxy': entry.get('proxy', ''),
        'payload': list(entry.get('payload') or []),
        **options.read(more_fields(), entry),
    }


def entry_from(values, base=None):
    """表单取值 → 条目; 编辑已有的条目(base)时只改动表单中修改过的内容"""
    if base:
        shown = values_from(values.get('name'), base)
        result = merge_changes(base, _built(shown), _built({**shown, **values}))
        return options.write(more_fields(), result, values, shown)
    return options.write(more_fields(), _built(values), values, options.read(more_fields(), {}))


def _built(values):
    name = text(values, 'name')
    provider_type = values.get('type') or 'http'
    fmt = values.get('format') or 'yaml'
    return provider_entry(provider_type, values.get('behavior') or 'domain', fmt, name,
                          url=text(values, 'url'), path=text(values, 'path') or None,
                          interval=optional_int(values, 'interval'), proxy=values.get('proxy') or None,
                          payload=parse_list(values.get('payload'), '\n'))


def describe(entry):
    """表格中显示的来源说明"""
    entry = entry or {}
    kind = entry.get('type')
    if kind == 'http':
        return entry.get('url', '')
    if kind == 'file':
        return entry.get('path', '')
    if kind == 'inline':
        return tr('{v0} 条内联规则').format(v0=len(entry.get('payload') or []))
    return ''


def is_ip(entry):
    """规则集合按 IP 匹配(ipcidr), 或 classical 中可能包含 IP 规则"""
    return (entry or {}).get('behavior') in ('ipcidr', 'classical')
