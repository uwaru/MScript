"""输入校验

*_error 函数返回 None 表示合法, 否则返回给用户看的错误说明;
validate_* 函数返回 bool。
"""

from __future__ import annotations

from mscript.i18n import tr

import base64
import binascii
import re

DOMAIN_PATTERN = re.compile(
    r'^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?(\.[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*$')
UUID_PATTERN = re.compile(
    r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')
EMAIL_PATTERN = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')

# Let's Encrypt 拒绝的测试邮箱域名
FORBIDDEN_EMAIL_DOMAINS = (
    'example.com', 'example.org', 'example.net',
    'test.com', 'test.org', 'test.net',
    'localhost.com', 'invalid.com',
    'invalid', 'local', 'localhost',
)

UUID_EXAMPLE = "550e8400-e29b-41d4-a716-446655440000"


# ============================= 通用 =============================

def validate_domain(domain):
    """域名格式(也接受 1.2.3.4 这样的纯数字点分写法)"""
    return DOMAIN_PATTERN.match(domain) is not None


def domain_error(domain):
    if not domain:
        return tr('域名不能为空')
    if not validate_domain(domain):
        return tr('域名格式不正确')
    return None


def validate_uuid(value):
    """UUID 格式(8-4-4-4-12 十六进制)"""
    return UUID_PATTERN.match(value) is not None


def uuid_error(value):
    if not validate_uuid(value):
        return tr('UUID 格式不正确(示例: {UUID_EXAMPLE})').format(UUID_EXAMPLE=UUID_EXAMPLE)
    return None


def email_error(email):
    """申请证书用的邮箱"""
    if not email:
        return tr('邮箱不能为空')
    if not EMAIL_PATTERN.match(email):
        return tr('邮箱格式不正确')
    email_domain = email.split('@')[1].lower()
    if email_domain in FORBIDDEN_EMAIL_DOMAINS:
        return tr("不能使用测试域名 '{email_domain}' 作为邮箱, 请使用真实的邮箱地址(如 Gmail, Outlook 等)").format(email_domain=email_domain)
    return None


def validate_email(email):
    return email_error(email) is None


def port_error(port):
    """端口号范围; port 可以是 int 或数字字符串"""
    try:
        value = int(port)
    except (TypeError, ValueError):
        return tr('端口号必须是整数')
    if not 1 <= value <= 65535:
        return tr('端口号必须在 1-65535 之间')
    return None


def port_warning(port):
    """合法但需要提醒的端口"""
    if int(port) < 1024:
        return tr('使用小于 1024 的端口需要 root 权限')
    return None


def int_range_error(value, minimum=None, maximum=None):
    """整数取值范围"""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return tr('请输入整数')
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        low = minimum if minimum is not None else ''
        high = maximum if maximum is not None else ''
        return tr('取值范围: {low}-{high}').format(low=low, high=high)
    return None


def web_path_error(value, rooted=False):
    """WebSocket 路径; 不合法的路径会让 mihomo 在启动时崩溃(mihomo -t 检查不出来)

    Args:
        rooted: 必须以 / 开头; 否则没有写时由程序补上
    """
    value = str(value)
    if rooted and not value.startswith('/'):
        return tr('路径要以 / 开头')
    return tr('路径里不能有空格和花括号') if any(char.isspace() or char in '{}' for char in value) else None


def base64_error(value):
    """标准 base64 字符串(如 Mieru traffic-pattern)"""
    try:
        base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return tr('不是有效的 base64 字符串')
    return None


def http_url_error(url):
    """需要 http:// 或 https:// 开头的网址(如 Hysteria2 伪装站)"""
    if not url.startswith(('http://', 'https://')):
        return tr('网址需要以 http:// 或 https:// 开头')
    return None


# ============================= 协议专用 =============================

def ss2022_password_error(password, length):
    """Shadowsocks 2022 密码: length 字节数据的 base64 编码"""
    try:
        if len(base64.b64decode(password, validate=True)) == length:
            return None
    except ValueError:
        pass
    return tr('密码必须是 {length} 字节数据的 base64 编码').format(length=length)


def snell_psk_error(psk, version):
    """Snell PSK; v6 要求 12-255 字节"""
    if not psk:
        return tr('PSK 不能为空')
    if version == 6 and not 12 <= len(psk.encode()) <= 255:
        return tr('Snell v6 的 PSK 长度必须在 12-255 字节之间')
    return None


def padding_block_error(block):
    """VLESS Encryption 的 padding/delay 块, 格式 probability-min-max"""
    try:
        parts = block.split('-')
        if len(parts) != 3:
            return tr('格式错误,应为 probability-min-max')
        probability, min_val, max_val = (int(part) for part in parts)
    except ValueError:
        return tr('必须为整数')
    if probability < 0 or probability > 100:
        return tr('概率必须在 0-100 之间')
    if min_val < 0:
        return tr('最小值不能小于 0')
    if max_val < min_val:
        return tr('最大值不能小于最小值')
    return None


def first_padding_error(block):
    """VLESS Encryption 的第一个 padding 块: 必须 100% 概率且最小长度 >= 35"""
    error = padding_block_error(block)
    if error:
        return error
    if not block.startswith("100-"):
        return tr('第一个 Padding 必须是 100% 概率')
    if int(block.split('-')[1]) < 35:
        return tr('第一个 Padding 的最小长度必须 >= 35 字节')
    return None


def padding_chain_error(chain):
    """VLESS Encryption 完整 padding 串: padding.delay.padding... 用 '.' 连接, padding 和 delay 交替出现"""
    if not chain:
        return tr('Padding 不能为空')
    blocks = chain.split('.')
    error = first_padding_error(blocks[0])
    if error:
        return tr('第 1 块: {error}').format(error=error)
    for index, block in enumerate(blocks[1:], 2):
        error = padding_block_error(block)
        if error:
            return tr('第 {index} 块: {error}').format(index=index, error=error)
    return None


def ticket_time_error(ticket_time):
    """VLESS Encryption 服务端票据时间: 0s(禁用 0-RTT) 或 300s-600s"""
    if ticket_time == '0s':
        return None
    if not ticket_time.endswith('s'):
        return tr('格式错误,请输入如 300s 的格式')
    try:
        seconds = int(ticket_time[:-1])
    except ValueError:
        return tr('格式错误,请输入如 300s 的格式')
    if not 300 <= seconds <= 600:
        return tr('时间必须在 300-600 秒之间')
    return None
