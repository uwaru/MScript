#!/usr/bin/env python3
"""
TrustTunnel.py - TrustTunnel 协议部署模块
继承 MihomoBase 基类,实现 TrustTunnel 协议的具体部署
基于 HTTP/2 (TCP) 和可选的 HTTP/3 (UDP), 需要证书, 可选 ECH
"""

import sh
import sys
from BaseClass import MihomoBase


class TrustTunnelInstaller(MihomoBase):
    """TrustTunnel 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "TrustTunnel"
        self.listener_name = "trusttunnel-in-1"

    def get_deployment_config(self):
        """获取 TrustTunnel 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ TrustTunnel 部署配置")
        print("=" * 42)

        security = self.get_security_config(('tls',))

        enable_h3 = self.ask_choice("📡 传输方式:", [
            (True, 'HTTP/2 + HTTP/3 (TCP + UDP, 推荐)'),
            (False, '仅 HTTP/2 (TCP)'),
        ], default=True)
        network = ['tcp', 'udp'] if enable_h3 else ['tcp']

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input(transport=tuple(network))

        # 获取用户名和密码
        print("\n👤 用户配置:")
        username = input("请输入用户名(留空则使用 'user1'): ").strip() or "user1"
        print(f"✅ 用户名: {username}")
        print("\n🔑 密码配置:")
        password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        # HTTP/3 的拥塞控制
        bbr_profile = self.get_bbr_profile() if enable_h3 else None

        summary = self.security_summary(security)
        summary.update({
            "传输方式": "HTTP/2 + HTTP/3" if enable_h3 else "仅 HTTP/2",
            "端口": port,
            "用户名": username,
            "密码": password,
        })
        if enable_h3:
            summary["BBR 激进程度"] = bbr_profile or "standard"
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'security': security,
            'network': network,
            'port': port,
            'username': username,
            'password': password,
            'bbr_profile': bbr_profile,
        }

    def generate_config(self, config):
        """生成 TrustTunnel 配置"""
        print("⚙️ 生成 TrustTunnel 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'trusttunnel',
            'port': config['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': config['username'],
                    'password': config['password']
                }
            ],
            **self.security_listener_fields(config['security']),
            'network': config['network'],
            'congestion-controller': 'bbr',
        }
        if config['bbr_profile']:
            listener['bbr-profile'] = config['bbr_profile']

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 TrustTunnel 最终配置信息"""
        public_ip = self.get_public_ip()
        sec = config['security']
        domain = sec['domain']
        enable_h3 = 'udp' in config['network']

        print("\n" + "=" * 46)
        print("✅ TrustTunnel 部署完成!")
        print("=" * 46 + "\n")

        self.warn_self_signed(sec)

        proxy = {
            'name': f"TrustTunnel|{domain}",
            'type': 'trusttunnel',
            'server': domain,
            'port': config['port'],
            'username': config['username'],
            'password': config['password'],
            'health-check': True,
            'udp': True,
            **self.security_client_fields(sec, sni_key='sni', tls_flag=False),
        }
        if enable_h3:
            proxy['quic'] = True
            proxy['congestion-controller'] = 'bbr'
        self.print_client_config("TrustTunnel", proxy)

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  域名: {domain}")
        print(f"  端口: {config['port']}")
        print(f"  用户名: {config['username']}")
        print(f"  密码: {config['password']}")
        print(f"  传输方式: {'HTTP/2 + HTTP/3' if enable_h3 else '仅 HTTP/2'}\n")

        self.print_cert_info(sec)
        self.print_firewall(config['port'], tuple(config['network']))
        self.print_finish(sec)

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中。")

    def install(self):
        """TrustTunnel 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = TrustTunnelInstaller()
    installer.install()
