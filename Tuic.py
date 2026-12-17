#!/usr/bin/env python3
"""
Tuic.py - TUIC V5 协议部署模块
继承 MihomoBase 基类,实现 TUIC V5 协议的具体部署
可选 ECH 和 BBR 激进程度(bbr-profile)
"""

import sh
import sys
from urllib.parse import quote
from BaseClass import MihomoBase


class TuicInstaller(MihomoBase):
    """TUIC V5 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "TUIC V5"
        self.listener_name = "tuicv5-in"

    def get_deployment_config(self):
        """获取 TUIC V5 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ TUIC V5 部署配置")
        print("=" * 42)

        security = self.get_security_config(('tls',))

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input(transport="udp")

        # 获取 UUID (mihomo 的 TUIC 用户名必须是标准 UUID)
        print("\n🔑 UUID 配置:")
        uuid = self.get_password_or_uuid_input(use_uuid=True, strict_uuid=True)

        # 获取密码
        print("\n🔑 密码配置:")
        password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        # 拥塞控制算法选择
        congestion_controller = self.ask_choice("🚀 拥塞控制算法:", [
            ('bbr', 'bbr (推荐) - 适合大部分场景'),
            ('cubic', 'cubic - 传统算法'),
            ('new_reno', 'new_reno - 保守算法'),
        ], default='bbr')
        print(f"✅ 使用拥塞控制算法: {congestion_controller}")

        bbr_profile = self.get_bbr_profile() if congestion_controller == 'bbr' else None

        summary = self.security_summary(security)
        summary.update({
            "端口": port,
            "UUID": uuid,
            "密码": password,
            "拥塞控制": congestion_controller + (f" ({bbr_profile})" if bbr_profile else ""),
        })
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'security': security,
            'port': port,
            'uuid': uuid,
            'password': password,
            'congestion_controller': congestion_controller,
            'bbr_profile': bbr_profile,
        }

    def generate_config(self, config):
        """生成 TUIC V5 配置"""
        print("⚙️ 生成 TUIC V5 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'tuic',
            'port': config['port'],
            'listen': '0.0.0.0',
            'users': {
                config['uuid']: config['password']
            },
            **self.security_listener_fields(config['security']),
            'congestion-controller': config['congestion_controller'],
            'max-idle-time': 15000,
            'authentication-timeout': 1000,
            'alpn': ['h3'],
            'max-udp-relay-packet-size': 1500
        }
        if config['bbr_profile']:
            listener['bbr-profile'] = config['bbr_profile']

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 TUIC V5 最终配置信息"""
        public_ip = self.get_public_ip()
        sec = config['security']
        domain = sec['domain']
        name = f"{domain}|TUIC-V5"

        print("\n" + "=" * 46)
        print("✅ TUIC V5 部署完成!")
        print("=" * 46 + "\n")

        self.warn_self_signed(sec)

        proxy = {
            'name': name,
            'type': 'tuic',
            'server': domain,
            'port': config['port'],
            'uuid': config['uuid'],
            'password': config['password'],
            **self.security_client_fields(sec, sni_key='sni', tls_flag=False, fingerprint=False),
            'alpn': ['h3'],
            'congestion-controller': config['congestion_controller'],
            'udp-relay-mode': 'native',
            'udp': True,
            'disable-sni': False,
        }

        params = {
            'sni': domain,
            'alpn': 'h3',
            'congestion_control': config['congestion_controller'],
            'allow_insecure': '1' if sec['use_self_signed'] else '0',
        }
        userinfo = f"{quote(config['uuid'], safe='')}:{quote(config['password'], safe='')}"
        uris = [self.build_uri('tuic', userinfo, domain, config['port'], params, name)]

        self.print_client_config("TUIC V5", proxy, uris)
        if sec.get('ech'):
            print("ℹ️ ECH 配置(ech-opts)只包含在 YAML/Compact 格式中, 分享链接不包含\n")

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  域名: {domain}")
        print(f"  端口: {config['port']}")
        print(f"  UUID: {config['uuid']}")
        print(f"  密码: {config['password']}")
        print(f"  拥塞控制: {config['congestion_controller']}\n")

        self.print_cert_info(sec)
        # TUIC 主要使用 UDP, 同时开放 TCP 以防万一
        self.print_firewall(config['port'])
        self.print_finish(sec)

        print("💡 TUIC V5 协议特点:")
        print("  - 基于 QUIC 协议,性能优异")
        print("  - 原生 UDP 支持,适合游戏和语音")
        print("  - 支持 0-RTT 连接恢复")
        print("  - 多路复用,低延迟")

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中或直接使用URI格式分享链接。")

    def install(self):
        """TUIC V5 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = TuicInstaller()
    installer.install()
