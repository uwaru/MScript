#!/usr/bin/env python3
"""
Hysteria.py - Hysteria2 协议部署模块
继承 MihomoBase 基类,实现 Hysteria2 协议的具体部署
可选 Salamander 混淆、HTTP/3 伪装站(masquerade)、ECH 和 BBR 激进程度
"""

import sh
import sys
from BaseClass import MihomoBase


class HysteriaInstaller(MihomoBase):
    """Hysteria2 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "Hysteria2"
        self.listener_name = "hy2-in"

    def get_masquerade(self):
        """HTTP/3 伪装: 非 Hysteria2 客户端访问时返回的内容"""
        kind = self.ask_choice("🎭 HTTP/3 伪装 (masquerade): 浏览器等普通客户端访问时看到的内容", [
            ('none', '不伪装 (返回 404 Not Found)'),
            ('proxy', '反向代理一个网站 (如 https://www.bing.com)'),
            ('file', '本地静态文件目录 (如 /var/www)'),
        ], default='none')

        if kind == 'proxy':
            while True:
                url = input("请输入要反向代理的网址: ").strip()
                if url.startswith(('http://', 'https://')):
                    return url
                print("❌ 网址需要以 http:// 或 https:// 开头")
        if kind == 'file':
            path = input("请输入静态文件目录 (留空使用 /var/www): ").strip() or "/var/www"
            return f"file://{path}" if path.startswith('/') else path
        return ""

    def get_deployment_config(self):
        """获取 Hysteria2 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ Hysteria2 部署配置")
        print("=" * 42)

        security = self.get_security_config(('tls',))

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input(transport="udp")

        # 获取用户名
        print("\n👤 用户配置:")
        username = self.get_password_or_uuid_input(use_uuid=False, prompt_type="用户名")

        # 获取密码
        print("\n🔑 密码配置:")
        password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        # 带宽配置(服务器视角)
        print("\n🚀 带宽配置 (单位: Mbps):")
        print("  提示: 请根据您的 VPS 实际带宽设置")
        print("  常见配置: 100/200/500/1000")
        up_mbps = self.ask_int("请输入服务器上行带宽", 1000, minimum=1)
        down_mbps = self.ask_int("请输入服务器下行带宽", 1000, minimum=1)
        print(f"✅ 上行带宽: {up_mbps} Mbps, 下行带宽: {down_mbps} Mbps")

        ignore_client_bandwidth = self.ask_yes_no(
            "\n是否忽略客户端设置的带宽、始终使用 BBR? (ignore-client-bandwidth)", default=False)
        bbr_profile = self.get_bbr_profile()

        # QUIC 混淆配置
        print("\n🔒 QUIC 流量混淆:")
        print("  提示: 启用混淆可以增强抗封锁能力")
        print("  ⚠️  注意: 启用后将失去 HTTP/3 伪装能力")

        if self.ask_yes_no("是否启用 QUIC 混淆?", default=False):
            obfs_type = "salamander"
            obfs_password = input("\n请输入 QUIC 混淆密码 (留空则自动生成): ").strip()
            if not obfs_password:
                obfs_password = sh.uuidgen().strip()
                print(f"✅ 生成随机混淆密码: {obfs_password}")
            else:
                print(f"✅ 使用自定义混淆密码")
            masquerade = ""
        else:
            obfs_type = None
            obfs_password = None
            print("✅ 未启用 QUIC 混淆")
            masquerade = self.get_masquerade()

        summary = self.security_summary(security)
        summary.update({
            "端口": port,
            "用户名": username,
            "密码": password,
            "上行带宽": f"{up_mbps} Mbps",
            "下行带宽": f"{down_mbps} Mbps",
            "忽略客户端带宽": "是" if ignore_client_bandwidth else "否",
            "BBR 激进程度": bbr_profile or "standard",
            "QUIC 混淆": f"已启用 ({obfs_type}), 密码 {obfs_password}" if obfs_type else "未启用",
            "HTTP/3 伪装": masquerade or "未启用 (返回 404)",
        })
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'security': security,
            'port': port,
            'username': username,
            'password': password,
            'up_mbps': up_mbps,
            'down_mbps': down_mbps,
            'ignore_client_bandwidth': ignore_client_bandwidth,
            'bbr_profile': bbr_profile,
            'obfs_type': obfs_type,
            'obfs_password': obfs_password,
            'masquerade': masquerade,
        }

    def generate_config(self, config):
        """生成 Hysteria2 配置"""
        print("⚙️ 生成 Hysteria2 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'hysteria2',
            'port': config['port'],
            'listen': '0.0.0.0',
            'users': {
                config['username']: config['password']
            },
            'up': config['up_mbps'],
            'down': config['down_mbps'],
            'ignore-client-bandwidth': config['ignore_client_bandwidth'],
            'masquerade': config['masquerade'],
            'alpn': ['h3'],
            **self.security_listener_fields(config['security'])
        }
        if config['bbr_profile']:
            listener['bbr-profile'] = config['bbr_profile']

        # 添加混淆配置
        if config['obfs_type'] and config['obfs_password']:
            listener['obfs'] = config['obfs_type']
            listener['obfs-password'] = config['obfs_password']

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 Hysteria2 最终配置信息"""
        public_ip = self.get_public_ip()
        sec = config['security']
        domain = sec['domain']
        name = f"{domain}|Hysteria2"

        print("\n" + "=" * 46)
        print("✅ Hysteria2 部署完成!")
        print("=" * 46 + "\n")

        self.warn_self_signed(sec)

        proxy = {
            'name': name,
            'type': 'hysteria2',
            'server': domain,
            'port': config['port'],
            'password': config['password'],
            **self.security_client_fields(sec, sni_key='sni', tls_flag=False, fingerprint=False),
            'alpn': ['h3'],
        }
        if config['obfs_type'] and config['obfs_password']:
            proxy['obfs'] = config['obfs_type']
            proxy['obfs-password'] = config['obfs_password']
        # 客户端带宽是客户端视角: 客户端上行 = 服务器下行
        proxy['up'] = config['down_mbps']
        proxy['down'] = config['up_mbps']
        proxy['udp'] = True

        params = {
            'sni': domain,
            'insecure': '1' if sec['use_self_signed'] else '0',
        }
        if config['obfs_type'] and config['obfs_password']:
            params['obfs'] = config['obfs_type']
            params['obfs-password'] = config['obfs_password']
        uris = [self.build_uri('hysteria2', config['password'], domain, config['port'], params, name)]

        self.print_client_config("Hysteria2", proxy, uris)
        if sec.get('ech'):
            print("ℹ️ ECH 配置(ech-opts)只包含在 YAML/Compact 格式中, 分享链接不包含\n")

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  域名: {domain}")
        print(f"  端口: {config['port']}")
        print(f"  用户名: {config['username']}")
        print(f"  密码: {config['password']}")
        print(f"  上行带宽: {config['up_mbps']} Mbps")
        print(f"  下行带宽: {config['down_mbps']} Mbps")
        if config['obfs_type']:
            print(f"  QUIC 混淆: {config['obfs_type']}")
            print(f"  混淆密码: {config['obfs_password']}")
        else:
            print(f"  QUIC 混淆: 未启用")
            print(f"  HTTP/3 伪装: {config['masquerade'] or '未启用'}")
        print()

        self.print_cert_info(sec)
        # Hysteria2 主要使用 UDP, 同时开放 TCP 以防万一
        self.print_firewall(config['port'])
        self.print_finish(sec)

        print("💡 Hysteria2 协议特点:")
        print("  - 基于 QUIC 协议,专为不稳定网络优化")
        print("  - 自适应带宽控制,充分利用网络资源")
        print("  - 支持 BBR 拥塞控制算法")
        print("  - 原生 UDP 支持,适合游戏和流媒体")
        if config['obfs_type']:
            print("  - QUIC 混淆已启用,增强抗封锁能力")
        print()

        print("⚙️ 带宽说明:")
        print(f"  - 服务器: 上行 {config['up_mbps']} Mbps / 下行 {config['down_mbps']} Mbps")
        print("  - 客户端配置中的 up/down 是客户端视角(客户端上行 = 服务器下行)")
        print("  - 建议设置为实际带宽的 80-90%")
        print("  - 可通过修改配置文件调整带宽设置")

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中或直接使用URI格式分享链接。")

    def install(self):
        """Hysteria2 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = HysteriaInstaller()
    installer.install()
