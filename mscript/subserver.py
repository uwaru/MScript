"""订阅服务器: python -m mscript.subserver --config <订阅配置文件>

只用 Python 标准库(http.server + ssl)。订阅配置和证书文件变化后自动重新加载
(证书续期、修改订阅不需要重启); 端口变化需要重启服务。
设置为不加密时使用 HTTP, 并且只在订阅地址所在的局域网网卡上监听。
日志不记录完整的访问路径。
"""

from __future__ import annotations

from mscript.i18n import tr

import argparse
import os
import socket
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .core import subscription
from .core.errors import ConfigError

CHECK_INTERVAL = 30


def _mtime(path):
    """文件的修改标记: 修改时间、inode 和大小(原子替换会换 inode, 时间精度不够时也能发现变化)"""
    try:
        info = os.stat(path)
        return info.st_mtime_ns, info.st_ino, info.st_size
    except OSError:
        return None


class SubscriptionServer(ThreadingHTTPServer):
    """订阅服务器: 使用 HTTPS 时, 每个连接在处理线程里完成 TLS 握手"""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, config_file, config_dir, bind=None, port=None):
        self.config_file = Path(config_file)
        self.config_dir = Path(config_dir)
        self.lock = threading.Lock()
        self.config = None
        self.config_mtime = None
        self.context = None
        self.cert_mtimes = None
        self.last_check = None
        self.reload(force=True)
        if self.config.server is None:
            raise ConfigError(tr('订阅配置中没有 server 部分'))
        port = port or self.config.server.port
        bind = bind or self.lan_address()
        if bind and subscription.is_ipv6(bind):
            self.address_family = socket.AF_INET6
        if bind is None and socket.has_ipv6:
            self.address_family = socket.AF_INET6
            bind = '::'
        super().__init__((bind or '0.0.0.0', port), SubscriptionHandler)

    def lan_address(self):
        """不加密时监听的局域网地址; 地址不属于本机(如经过路由器转发)或使用 HTTPS 时返回 None, 监听所有地址"""
        server = self.config.server
        if server.encrypted or not subscription.is_ip(server.host) or not subscription.is_lan(server.host):
            return None
        family = socket.AF_INET6 if subscription.is_ipv6(server.host) else socket.AF_INET
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.bind((server.host, 0))
        except OSError:
            return None
        return server.host

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            try:
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except OSError:
                pass
        super().server_bind()

    # ============================= 重新加载 =============================

    def reload(self, force=False):
        """订阅配置或证书文件变化时重新读取; 读取失败时继续使用旧的配置"""
        now = time.monotonic()
        if not force and self.last_check is not None and now - self.last_check < CHECK_INTERVAL:
            return
        with self.lock:
            self.last_check = now
            mtime = _mtime(self.config_file)
            if force or mtime != self.config_mtime:
                try:
                    self.config = subscription.load(self.config_file)
                    self.config_mtime = mtime
                except ConfigError as e:
                    self.log(tr('读取订阅配置失败, 继续使用旧配置: {e}').format(e=e))
                    if self.config is None:
                        raise
            server = self.config.server
            if server is None:
                return
            if not server.encrypted:
                self.context = self.cert_mtimes = None
                return
            mtimes = (_mtime(server.cert), _mtime(server.key))
            if force or mtimes != self.cert_mtimes or self.context is None:
                try:
                    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    context.minimum_version = ssl.TLSVersion.TLSv1_2
                    context.load_cert_chain(server.cert, server.key)
                    self.context = context
                    self.cert_mtimes = mtimes
                except (OSError, ssl.SSLError) as e:
                    self.log(tr('加载证书失败: {e}').format(e=e))
                    if self.context is None:
                        raise

    def current_config(self):
        self.reload()
        return self.config

    def get_request(self):
        sock, address = super().get_request()
        self.reload()
        if self.config.server is not None and not self.config.server.encrypted:
            return sock, address
        if self.context is None:
            # 设置为 HTTPS 但证书读不出来: 拒绝连接, 不改用不加密的方式
            sock.close()
            raise OSError("no certificate")
        return self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), address

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if not isinstance(error, (ssl.SSLError, ConnectionError, TimeoutError, socket.timeout)):
            self.log(tr('处理请求出错: {error!r}').format(error=error))

    @staticmethod
    def log(message):
        print(message, file=sys.stderr, flush=True)


class SubscriptionHandler(BaseHTTPRequestHandler):
    server_version = "MScript-Sub"
    sys_version = ""
    timeout = 20

    def setup(self):
        super().setup()
        if isinstance(self.connection, ssl.SSLSocket):
            self.connection.do_handshake()

    def do_GET(self):
        self.reply(send_body=True)

    def do_HEAD(self):
        self.reply(send_body=False)

    def reply(self, send_body):
        server = self.server
        response = subscription.respond(server.current_config(), server.config_dir, self.path)
        self.send_response(response.status)
        for key, value in response.headers.items():
            self.send_header(key, value)
        self.send_header('Content-Length', str(len(response.body)))
        self.end_headers()
        if send_body:
            self.wfile.write(response.body)

    def version_string(self):
        return self.server_version

    def log_request(self, code='-', size='-'):
        server = self.server
        address = self.client_address[0] if self.client_address else '-'
        address = address.removeprefix('::ffff:')
        server.log(f"{address} {self.command} {subscription.mask_path(self.path)} {code}")

    def log_message(self, format, *args):
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m mscript.subserver", description=tr('MScript 订阅服务器'))
    parser.add_argument('--config', required=True, help=tr('订阅配置文件(<mihomo 工作目录>/mscript/subscription.yaml)'))
    args = parser.parse_args(argv)
    config_file = Path(args.config).resolve()
    config_dir = config_file.parent.parent
    try:
        server = SubscriptionServer(config_file, config_dir)
    except (ConfigError, OSError, ssl.SSLError) as e:
        print(tr('订阅服务器启动失败: {e}').format(e=e), file=sys.stderr)
        return 1
    host, port = server.server_address[:2]
    server.log(tr('订阅服务器已启动, 监听端口 {port}').format(port=port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
