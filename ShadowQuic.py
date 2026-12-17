#!/usr/bin/env python3
"""
ShadowQuic.py - ShadowQUIC 协议部署模块
继承 MihomoBase 基类,实现 ShadowQUIC 协议的具体部署
基于 QUIC + JLS: 无需证书, 未通过认证的连接会被转发给一个真实的 HTTP/3 网站
"""

import sh
import sys
from BaseClass import MihomoBase


class ShadowQuicInstaller(MihomoBase):
    """ShadowQUIC 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "ShadowQUIC"
        self.listener_name = "shadowquic-in-1"

    def get_deployment_config(self):
        """获取 ShadowQUIC 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ ShadowQUIC 部署配置")
        print("=" * 42)

        print("\n🎭 伪装目标: 未通过认证的连接会被转发到这个网站")
        print("  ⚠️ 该网站必须支持 HTTP/3 (QUIC)")
        target = self.ask_text("伪装网站域名", "www.cloudflare.com")
        host, _, target_port = target.partition(':')
        upstream = f"{host}:{target_port or 443}"
        print(f"✅ 伪装目标: {upstream}")

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input(transport="udp")

        # 获取用户名和密码
        print("\n👤 用户配置:")
        username = input("请输入用户名(留空则使用 'user1'): ").strip() or "user1"
        print(f"✅ 用户名: {username}")
        print("\n🔑 密码配置:")
        password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        congestion_controller = self.ask_choice("🚀 拥塞控制算法:", [
            ('bbr', 'bbr (推荐)'),
            ('cubic', 'cubic'),
            ('new_reno', 'new_reno'),
        ], default='bbr')
        bbr_profile = self.get_bbr_profile() if congestion_controller == 'bbr' else None

        if not self.confirm_config({
            "伪装目标": upstream,
            "端口": port,
            "用户名": username,
            "密码": password,
            "拥塞控制": congestion_controller + (f" ({bbr_profile})" if bbr_profile else ""),
        }):
            sys.exit(1)

        return {
            'host': host,
            'upstream': upstream,
            'port': port,
            'username': username,
            'password': password,
            'congestion_controller': congestion_controller,
            'bbr_profile': bbr_profile,
        }

    def generate_config(self, config):
        """生成 ShadowQUIC 配置"""
        print("⚙️ 生成 ShadowQUIC 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'shadowquic',
            'port': config['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': config['username'],
                    'password': config['password']
                }
            ],
            'jls-upstream': {
                'addr': config['upstream']
            },
            'alpn': ['h3'],
            'congestion-controller': config['congestion_controller'],
        }
        if config['bbr_profile']:
            listener['bbr-profile'] = config['bbr_profile']

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 ShadowQUIC 最终配置信息"""
        public_ip = self.get_public_ip()

        print("\n" + "=" * 46)
        print("✅ ShadowQUIC 部署完成!")
        print("=" * 46 + "\n")

        proxy = {
            'name': f"ShadowQUIC|{config['host']}",
            'type': 'shadowquic',
            'server': public_ip,
            'port': config['port'],
            'username': config['username'],
            'password': config['password'],
            'sni': config['host'],
            'alpn': ['h3'],
            'congestion-controller': config['congestion_controller'],
            'udp': True,
        }
        self.print_client_config("ShadowQUIC", proxy)

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  端口: {config['port']} (UDP)")
        print(f"  伪装目标: {config['upstream']}")
        print(f"  用户名: {config['username']}")
        print(f"  密码: {config['password']}\n")

        self.print_firewall(config['port'], ('udp',))
        self.print_finish()

        print("💡 ShadowQUIC 始终启用 JLS, 客户端无需额外配置 jls-opts")
        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中。")

    def install(self):
        """ShadowQUIC 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = ShadowQuicInstaller()
    installer.install()
