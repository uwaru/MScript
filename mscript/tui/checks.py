"""填表时的当场检查: 端口有没有被占用、域名是否指向这台服务器、伪装用的网站合不合适

检查只读取信息, 不修改任何东西; 结果只作提醒, 不阻止部署。
"""

from __future__ import annotations

from mscript.i18n import tr

import ipaddress
import socket
import ssl
from dataclasses import dataclass

from .hostinfo import port_owner

TIMEOUT = 4.0


@dataclass(frozen=True)
class Finding:
    """level: 'ok' / 'warn' / 'bad' / 'busy' 正在检查; text: 简短的结论; detail: 可以怎么处理"""
    level: str
    text: str
    detail: str = ''


BUSY = Finding('busy', tr('检查中…'))


class Probe:
    """访问网络的检查"""

    def resolve(self, domain):
        """域名指向的 IP 地址(集合), 查不到时为空"""
        try:
            return {item[4][0] for item in socket.getaddrinfo(domain, None, proto=socket.IPPROTO_TCP)}
        except (OSError, UnicodeError):
            return set()

    def website(self, host, port=443):
        """用 TLS 1.3 访问网站: (是否连得上, 是否支持 TLS 1.3, 是否支持 HTTP/2)"""
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.set_alpn_protocols(["h2", "http/1.1"])
        try:
            with socket.create_connection((host, port), timeout=TIMEOUT) as raw:
                try:
                    with context.wrap_socket(raw, server_hostname=host) as connection:
                        return True, True, connection.selected_alpn_protocol() == "h2"
                except (ssl.SSLError, OSError):
                    return True, False, False
        except (OSError, UnicodeError):
            return False, False, False


def is_address(text):
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


def check_port(port, used, proc, replacing=False):
    """
    Args:
        used: 本机正在使用的端口
        replacing: 这个端口现在由将被替换的同名节点使用
    """
    if port not in used or replacing:
        return Finding('ok', tr('空闲'))
    owner = port_owner(port, proc)
    return Finding('bad', tr('被 {name} 占用').format(name=owner[1]) if owner else tr('被别的程序占用'),
                   tr('换一个端口, 或先停掉占用它的程序, 否则节点启动不了'))


def check_domain(domain, public_ip, probe):
    """TLS 使用的域名是否指向这台服务器"""
    if is_address(domain):
        return None
    found = probe.resolve(domain)
    if not found:
        return Finding('warn', tr('查不到这个域名'), tr('先到域名服务商那里添加一条解析, 指向这台服务器; 刚加的要等几分钟'))
    if public_ip and public_ip not in found:
        return Finding('warn', tr('指向 {ip}').format(ip=sorted(found)[0]),
                       tr('不是这台服务器({ip})。申请证书会失败; 如果套了 CDN, 先把代理关掉').format(ip=public_ip))
    return Finding('ok', tr('已指向这台服务器') if public_ip else tr('能查到'))


def check_website(target, probe):
    """Reality 和 TLS 伪装借用的网站"""
    host, _, port = target.partition(':')
    reachable, modern, http2 = probe.website(host, int(port) if port.isdigit() else 443)
    if not reachable:
        return Finding('warn', tr('访问不到'), tr('这台服务器连不上它, 换一个网站'))
    if not modern:
        return Finding('warn', tr('不合适'), tr('它不支持 TLS 1.3, 或者证书有问题, 换一个网站'))
    return Finding('ok', tr('合适'), tr('能访问, 支持 TLS 1.3 和 HTTP/2') if http2 else tr('能访问, 支持 TLS 1.3'))
