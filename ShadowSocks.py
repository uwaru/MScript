#!/usr/bin/env python3
"""
ShadowSocks.py - Shadowsocks 协议部署模块
继承 MihomoBase 基类,实现 Shadowsocks 协议的具体部署
支持 2022 新版和传统 AEAD 加密方法、多用户,
以及 simple-obfs / ShadowTLS v3 / JLS / Restls / KCP 传输和 sing-mux 多路复用
"""

import sh
import sys
import base64
import secrets
from urllib.parse import quote
from BaseClass import MihomoBase


class ShadowSocksInstaller(MihomoBase):
    """Shadowsocks 协议安装器"""

    # 传输层 / 插件
    PLUGIN_LABELS = {
        'none': '直接传输 (无额外封装)',
        'obfs': 'simple-obfs (HTTP/TLS 混淆)',
        'shadow-tls': 'ShadowTLS v3 (TLS 伪装, 推荐)',
        'jls': 'JLS (TLS 伪装)',
        'restls': 'Restls (TLS 伪装)',
        'kcp': 'KCP (UDP 加速)',
    }

    def __init__(self):
        super().__init__()
        self.protocol_name = "Shadowsocks"
        self.listener_name = "ss-in"

    def get_cipher_choice(self):
        """选择加密方法"""
        cipher = self.ask_choice("🔐 加密方法:", [
            ('2022-blake3-aes-128-gcm', '2022-blake3-aes-128-gcm (推荐,需要 16 字节密码)'),
            ('2022-blake3-aes-256-gcm', '2022-blake3-aes-256-gcm (推荐,需要 32 字节密码)'),
            ('2022-blake3-chacha20-poly1305', '2022-blake3-chacha20-poly1305 (推荐,需要 32 字节密码)'),
            ('aes-128-gcm', 'aes-128-gcm (传统方法)'),
            ('aes-256-gcm', 'aes-256-gcm (传统方法)'),
            ('chacha20-ietf-poly1305', 'chacha20-ietf-poly1305 (传统方法)'),
            ('xchacha20-ietf-poly1305', 'xchacha20-ietf-poly1305 (传统方法)'),
        ])
        print(f"✅ 已选择: {cipher}")
        return cipher

    def psk_length(self, cipher):
        """2022 方法的密钥长度(字节)"""
        return 16 if 'aes-128' in cipher else 32

    def random_psk(self, cipher):
        """生成 2022 方法使用的 base64 密钥"""
        return base64.b64encode(secrets.token_bytes(self.psk_length(cipher))).decode()

    def get_2022_password(self, cipher):
        """获取 Shadowsocks 2022 密码"""
        length = self.psk_length(cipher)
        print(f"\n💡 {cipher} 需要 {length} 字节的 base64 编码密码")

        while True:
            password_input = input("请输入密码(留空则自动生成): ").strip()
            if not password_input:
                password = self.random_psk(cipher)
                print(f"✅ 生成随机密码: {password}")
                return password
            try:
                if len(base64.b64decode(password_input, validate=True)) == length:
                    print(f"✅ 使用自定义密码")
                    return password_input
            except ValueError:
                pass
            print(f"❌ 密码必须是 {length} 字节数据的 base64 编码")

    def get_users(self, cipher):
        """可选: 多用户(只支持传统 AEAD 方法和 2022-blake3-aes-*)

        Returns:
            dict: {用户名: 密码}, 不启用返回 None
        """
        if cipher == '2022-blake3-chacha20-poly1305':
            return None

        print("\n👥 多用户: 每个用户使用独立的密码, 可以在规则中按用户(IN-USER)分流")
        if not self.ask_yes_no("是否配置多个用户?", default=False):
            return None

        count = self.ask_int("用户数量", 2, minimum=1, maximum=100)
        if cipher.startswith('2022'):
            users = {f"user{i}": self.random_psk(cipher) for i in range(1, count + 1)}
        else:
            users = {f"user{i}": self.random_password() for i in range(1, count + 1)}
        print(f"✅ 已生成 {count} 个用户的密码")
        return users

    def get_obfs_config(self):
        """simple-obfs 混淆配置"""
        mode = self.ask_choice("🎭 混淆模式:", [('http', 'http'), ('tls', 'tls')], default='http')
        host = self.ask_text("混淆域名(客户端使用)", "bing.com")
        return {'mode': mode, 'host': host}

    def config_kcp(self):
        """配置 KCP"""
        print("\n🚀 KCP 配置:")
        print("  KCP 是基于 UDP 的传输协议,适合不稳定网络")

        mode = self.ask_choice("📌 选择传输模式:", [
            ('fast3', 'fast3 (最快,适合高速网络)'),
            ('fast2', 'fast2 (较快)'),
            ('fast', 'fast  (快速,推荐)'),
            ('normal', 'normal (正常)'),
        ], default='fast')

        crypt = self.ask_choice("🔐 选择加密方式:", [
            ('aes', 'aes     (推荐)'),
            ('aes-128', 'aes-128'),
            ('aes-192', 'aes-192'),
            ('salsa20', 'salsa20'),
            ('none', 'none    (无加密,最快)'),
        ], default='aes')

        # 预共享密钥
        key = input("\n请输入预共享密钥(留空则随机生成): ").strip()
        if not key:
            key = self.random_password()
            print(f"✅ 生成随机密钥: {key}")

        config = {
            'enable': True,
            'key': key,
            'crypt': crypt,
            'mode': mode,
            'conn': 1,
            'autoexpire': 0,
            'scavengettl': 600,
            'mtu': 1350,
            'sndwnd': 128,
            'rcvwnd': 512,
            'datashard': 10,
            'parityshard': 3,
            'dscp': 0,
            'nocomp': False,
            'acknodelay': False,
            'nodelay': 0,
            'interval': 50,
            'resend': 0,
            'sockbuf': 4194304,
            'smuxver': 1,
            'smuxbuf': 4194304,
            'streambuf': 2097152,
            'keepalive': 10
        }

        print(f"\n✅ KCP {mode} 模式配置完成")
        return config

    def get_deployment_config(self):
        """获取 Shadowsocks 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️  Shadowsocks 部署配置")
        print("=" * 42)

        # 选择加密方法
        cipher = self.get_cipher_choice()

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input()

        # 多用户
        users = self.get_users(cipher)

        # 获取密码: 2022 方法的服务端密码是服务器 PSK; 传统方法多用户时服务端密码留空
        print("\n🔑 密码配置:")
        if cipher.startswith('2022'):
            password = self.get_2022_password(cipher)
        elif users:
            password = ""
            print("✅ 多用户模式下服务端密码留空, 客户端使用各自用户的密码")
        else:
            password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        # 选择传输层 / 插件
        plugin = self.ask_choice("🚀 传输层协议:", list(self.PLUGIN_LABELS.items()), default='none')
        plugin_config = None
        if plugin == 'obfs':
            plugin_config = self.get_obfs_config()
        elif plugin in ('shadow-tls', 'jls', 'restls'):
            plugin_config = self.get_camouflage_config(plugin)
        elif plugin == 'kcp':
            plugin_config = self.config_kcp()

        # KCP 自带 smux 多路复用
        mux = None if plugin == 'kcp' else self.get_mux_config()

        # 确认配置
        config_info = {
            "加密方法": cipher,
            "端口": port,
            "密码": password if password else "(多用户)",
            "用户": ", ".join(users) if users else "单用户",
            "传输协议": self.PLUGIN_LABELS[plugin],
        }
        if plugin == 'obfs':
            config_info["混淆"] = f"{plugin_config['mode']} ({plugin_config['host']})"
        elif plugin in ('shadow-tls', 'jls', 'restls'):
            config_info["伪装目标"] = plugin_config['dest']
        elif plugin == 'kcp':
            config_info.update({"KCP模式": plugin_config['mode'], "加密方式": plugin_config['crypt']})
        config_info["多路复用"] = self.mux_summary(mux)

        if not self.confirm_config(config_info):
            sys.exit(1)

        return {
            'cipher': cipher,
            'port': port,
            'password': password,
            'users': users,
            'plugin': plugin,
            'plugin_config': plugin_config,
            'mux': mux,
        }

    def generate_config(self, config):
        """生成 Shadowsocks 配置"""
        print("⚙️  生成 Shadowsocks 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'shadowsocks',
            'port': config['port'],
            'listen': '0.0.0.0',
            'cipher': config['cipher'],
            'password': config['password'],
            'udp': True
        }
        if config['users']:
            listener['users'] = config['users']

        # 添加传输层配置
        plugin, plugin_config = config['plugin'], config['plugin_config']
        if plugin == 'obfs':
            listener['simple-obfs'] = {'enable': True, 'mode': plugin_config['mode']}
        elif plugin in ('shadow-tls', 'jls', 'restls'):
            listener.update(self.camouflage_listener_fields(plugin_config))
        elif plugin == 'kcp':
            listener['kcp-tun'] = plugin_config
        listener.update(self.mux_listener_fields(config['mux']))

        self.save_listener(listener)

    def client_plugin_fields(self, plugin, plugin_config):
        """客户端插件字段"""
        if plugin == 'obfs':
            return {'plugin': 'obfs', 'plugin-opts': {'mode': plugin_config['mode'], 'host': plugin_config['host']}}
        if plugin == 'shadow-tls':
            return {'client-fingerprint': 'chrome', 'plugin': 'shadow-tls', 'plugin-opts': {
                'host': plugin_config['host'], 'password': plugin_config['password'], 'version': 3}}
        if plugin == 'jls':
            return {'client-fingerprint': 'chrome', 'plugin': 'jls', 'plugin-opts': {
                'host': plugin_config['host'], 'username': plugin_config['username'],
                'password': plugin_config['password']}}
        if plugin == 'restls':
            return {'client-fingerprint': 'chrome', 'plugin': 'restls', 'plugin-opts': {
                'host': plugin_config['host'], 'password': plugin_config['password'], 'version-hint': 'tls13'}}
        if plugin == 'kcp':
            # KCP 参数(如 datashard/parityshard/nocomp/smuxver)两端必须一致, 全部照搬服务端
            return {'plugin': 'kcptun', 'plugin-opts': {k: v for k, v in plugin_config.items() if k != 'enable'}}
        return {}

    def share_link(self, cipher, password, server, port, plugin, plugin_config, tag):
        """SIP002 分享链接; 只有直接传输和 simple-obfs 有通用格式"""
        if plugin not in ('none', 'obfs'):
            return None
        if cipher.startswith('2022'):
            # 2022 方法的 userinfo 不做 base64, 使用百分号编码
            userinfo = f"{cipher}:{quote(password, safe='')}"
        else:
            userinfo = base64.urlsafe_b64encode(f"{cipher}:{password}".encode()).decode().rstrip('=')
        query = ""
        if plugin == 'obfs':
            query = "?plugin=" + quote(f"obfs-local;obfs={plugin_config['mode']};obfs-host={plugin_config['host']}",
                                       safe='')
        return f"ss://{userinfo}@{server}:{port}{query}#{quote(tag, safe='')}"

    def print_final_info(self, config):
        """输出 Shadowsocks 最终配置信息"""
        public_ip = self.get_public_ip()
        cipher, port = config['cipher'], config['port']
        plugin, plugin_config = config['plugin'], config['plugin_config']
        suffix = "" if plugin == 'none' else f"-{self.PLUGIN_LABELS[plugin].split(' ')[0]}"

        print("\n" + "=" * 46)
        print("✅ Shadowsocks 部署完成!")
        print("=" * 46 + "\n")

        # 每个用户一份客户端配置; 2022 多用户的客户端密码为 "服务器PSK:用户PSK"
        if config['users']:
            accounts = []
            for user, user_password in config['users'].items():
                client_password = f"{config['password']}:{user_password}" if cipher.startswith('2022') else user_password
                accounts.append((f"{public_ip}|SS{suffix}|{user}", client_password))
        else:
            accounts = [(f"{public_ip}|SS{suffix}", config['password'])]

        proxies, uris = [], []
        for tag, client_password in accounts:
            proxy = {
                'name': tag,
                'type': 'ss',
                'server': public_ip,
                'port': port,
                'cipher': cipher,
                'password': client_password,
                'udp': True,
            }
            proxy.update(self.client_plugin_fields(plugin, plugin_config))
            proxy.update(self.mux_client_fields(config['mux']))
            proxies.append(proxy)

            uri = self.share_link(cipher, client_password, public_ip, port, plugin, plugin_config, tag)
            if uri:
                uris.append(uri)

        self.print_client_config("Shadowsocks", proxies, uris)

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  端口: {port}")
        print(f"  加密方法: {cipher}")
        if config['password']:
            print(f"  {'服务器 PSK' if config['users'] else '密码'}: {config['password']}")
        if config['users']:
            print(f"  用户:")
            for user, user_password in config['users'].items():
                print(f"    - {user}: {user_password}")
        print(f"  传输协议: {self.PLUGIN_LABELS[plugin]}")

        if plugin in ('shadow-tls', 'jls', 'restls'):
            print(f"\n🔐 {self.CAMOUFLAGE_NAMES[plugin]} 配置:")
            print(f"  伪装目标: {plugin_config['dest']}")
            print(f"  密码: {plugin_config['password']}")
        elif plugin == 'kcp':
            print(f"\n🚀 KCP 配置:")
            print(f"  模式: {plugin_config['mode']}")
            print(f"  加密: {plugin_config['crypt']}")
            print(f"  密钥: {plugin_config['key']}")
        print()

        if plugin == 'kcp':
            print("  注意: KCP 使用 UDP 协议")
        self.print_firewall(port)
        self.print_finish()

        if plugin != 'none':
            print("💡 客户端配置说明:")
            print(f"  - 确保客户端支持 {proxies[0].get('plugin')} 插件(mihomo 内核均已内置)")
            if plugin == 'kcp':
                print("  - KCP 可显著提升不稳定网络下的速度")
            if not uris:
                print("  - 该插件没有通用的分享链接格式, 请使用上面的 YAML 配置")
            print()

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中或直接使用URI格式分享链接。")

    def install(self):
        """Shadowsocks 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = ShadowSocksInstaller()
    installer.install()
