#!/usr/bin/env python3
"""
Mieru.py - Mieru 协议部署模块
继承 MihomoBase 基类,实现 Mieru 协议的具体部署
可选 traffic-pattern 流量特征调整和强制 user hint
"""

import sh
import sys
import base64
import binascii
from BaseClass import MihomoBase


class MieruInstaller(MihomoBase):
    """Mieru 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "Mieru"
        self.listener_name = "mieru-in-1"

    def get_traffic_pattern(self):
        """可选: traffic-pattern(base64), 服务端和客户端需要一致"""
        print("\n🧬 traffic-pattern: 调整 Mieru 的流量特征(base64 字符串, 服务端与客户端需一致)")
        print("  生成方法见 mieru 官方文档; 不需要可直接回车跳过")
        while True:
            pattern = input("请输入 traffic-pattern (留空不使用): ").strip()
            if not pattern:
                return None
            try:
                base64.b64decode(pattern, validate=True)
                return pattern
            except (binascii.Error, ValueError):
                print("❌ 不是有效的 base64 字符串")

    def get_deployment_config(self):
        """获取 Mieru 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ Mieru 部署配置")
        print("=" * 42)

        transport = self.ask_choice("📡 传输协议:", [
            ('TCP', 'TCP'),
            ('UDP', 'UDP (推荐)'),
        ])

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input(transport=transport.lower())

        # 获取用户名
        print("\n👤 用户名配置:")
        username = input("请输入用户名(留空则使用 'user1'): ").strip()
        if not username:
            username = "user1"
            print(f"✅ 使用默认用户名: {username}")
        else:
            print(f"✅ 使用自定义用户名: {username}")

        # 获取密码
        print("\n🔑 密码配置:")
        password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        traffic_pattern = self.get_traffic_pattern()
        user_hint_mandatory = self.ask_yes_no(
            "\n是否拒绝不发送 user hint 的客户端? (user-hint-is-mandatory, 需要较新的客户端)", default=False)
        multiplexing = self.ask_choice("🔀 客户端多路复用级别:", [
            ('MULTIPLEXING_OFF', '关闭'),
            ('MULTIPLEXING_LOW', '低'),
            ('MULTIPLEXING_MIDDLE', '中'),
            ('MULTIPLEXING_HIGH', '高'),
        ], default='MULTIPLEXING_LOW')

        if not self.confirm_config({
            "传输协议": transport,
            "端口": port,
            "用户名": username,
            "密码": password,
            "traffic-pattern": traffic_pattern or "未使用",
            "强制 user hint": "是" if user_hint_mandatory else "否",
            "客户端多路复用": multiplexing,
        }):
            sys.exit(1)

        return {
            'transport': transport,
            'port': port,
            'username': username,
            'password': password,
            'traffic_pattern': traffic_pattern,
            'user_hint_mandatory': user_hint_mandatory,
            'multiplexing': multiplexing,
        }

    def generate_config(self, config):
        """生成 Mieru 配置"""
        print("⚙️ 生成 Mieru 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'mieru',
            'port': config['port'],
            'listen': '0.0.0.0',
            'transport': config['transport'],
            'users': {
                config['username']: config['password']
            }
        }
        if config['traffic_pattern']:
            listener['traffic-pattern'] = config['traffic_pattern']
        if config['user_hint_mandatory']:
            listener['user-hint-is-mandatory'] = True

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 Mieru 最终配置信息"""
        public_ip = self.get_public_ip()
        transport = config['transport']

        print("\n" + "=" * 46)
        print("✅ Mieru 部署完成!")
        print("=" * 46 + "\n")

        print("⚠️ 注意: Mieru 协议不支持分享链接")
        print("   请在客户端手动添加节点配置\n")

        proxy = {
            'name': f"Mieru|{transport}|{public_ip}",
            'server': public_ip,
            'type': 'mieru',
            'port': config['port'],
            'transport': transport,
            'username': config['username'],
            'password': config['password'],
            'multiplexing': config['multiplexing'],
            'udp': True,
        }
        if config['traffic_pattern']:
            proxy['traffic-pattern'] = config['traffic_pattern']
        self.print_client_config("Mieru", proxy)

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  传输协议: {transport}")
        print(f"  端口: {config['port']}")
        print(f"  用户名: {config['username']}")
        print(f"  密码: {config['password']}\n")

        self.print_firewall(config['port'], (transport.lower(),))
        self.print_finish()

        print("📖 客户端配置说明:")
        print("  1. 打开您的 Clash/Mihomo 客户端")
        print("  2. 找到配置文件或节点添加界面")
        print("  3. 手动输入上述 YAML 配置信息")
        print("  4. 或将上述 YAML 格式配置复制到配置文件中")

        print("\n✅ 安装完成!")
        print("⚠️ 重要提醒: Mieru 不生成分享链接,请按照上述信息手动添加节点。")

    def install(self):
        """Mieru 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = MieruInstaller()
    installer.install()
