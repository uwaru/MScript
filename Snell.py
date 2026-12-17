#!/usr/bin/env python3
"""
Snell.py - Snell 协议部署模块
继承 MihomoBase 基类,实现 Snell 协议的具体部署
支持 v4 / v5 / v6, 可选 http/tls 混淆或 ShadowTLS v3 / JLS / Restls 伪装
"""

import sh
import sys
from BaseClass import MihomoBase


class SnellInstaller(MihomoBase):
    """Snell 协议安装器"""

    OBFS_LABELS = {
        'none': '不混淆',
        'http': 'http 混淆',
        'tls': 'tls 混淆',
        'shadow-tls': 'ShadowTLS v3 (TLS 伪装, 推荐)',
        'jls': 'JLS (TLS 伪装)',
        'restls': 'Restls (TLS 伪装)',
    }

    def __init__(self):
        super().__init__()
        self.protocol_name = "Snell"
        self.listener_name = "snell-in-1"

    def get_psk(self, version):
        """获取 PSK; v6 要求 12-255 字节"""
        while True:
            psk = input("请输入 PSK(留空则随机生成): ").strip()
            if not psk:
                psk = self.random_password(32)
                print(f"✅ 生成随机 PSK: {psk}")
                return psk
            if version == 6 and not 12 <= len(psk.encode()) <= 255:
                print("❌ Snell v6 的 PSK 长度必须在 12-255 字节之间")
                continue
            print("✅ 使用自定义 PSK")
            return psk

    def get_deployment_config(self):
        """获取 Snell 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ Snell 部署配置")
        print("=" * 42)

        version = self.ask_choice("📦 Snell 版本 (需与客户端一致):", [
            (4, 'v4 (兼容性最好)'),
            (5, 'v5'),
            (6, 'v6 (最新, 不支持 http/tls 混淆)'),
        ], default=4)

        # 获取端口(UDP 通过 TCP 隧道转发, 只需要 TCP)
        print("\n📌 端口配置:")
        port = self.get_port_input()

        # 获取 PSK
        print("\n🔑 PSK 配置:")
        psk = self.get_psk(version)

        # v6 的流量整形模式
        mode = None
        if version == 6:
            mode = self.ask_choice("🧬 v6 模式 (需与客户端一致):", [
                ('default', 'default - 默认'),
                ('unshaped', 'unshaped - 不做流量整形'),
                ('unsafe-raw', 'unsafe-raw - 不加密的原始模式, 不推荐'),
            ], default='default')

        # 混淆 / 伪装
        obfs_kinds = [k for k in self.OBFS_LABELS if not (version == 6 and k in ('http', 'tls'))]
        obfs = self.ask_choice("🎭 混淆方式:", [(k, self.OBFS_LABELS[k]) for k in obfs_kinds], default='none')
        obfs_config = None
        if obfs in ('http', 'tls'):
            obfs_config = {'host': self.ask_text("混淆域名", "bing.com")}
        elif obfs != 'none':
            obfs_config = self.get_camouflage_config(obfs)

        summary = {
            "版本": f"v{version}",
            "端口": port,
            "PSK": psk,
            "混淆": self.OBFS_LABELS[obfs],
        }
        if mode:
            summary["v6 模式"] = mode
        if obfs in ('http', 'tls'):
            summary["混淆域名"] = obfs_config['host']
        elif obfs_config:
            summary["伪装目标"] = obfs_config['dest']
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'version': version,
            'port': port,
            'psk': psk,
            'mode': mode,
            'obfs': obfs,
            'obfs_config': obfs_config,
        }

    def generate_config(self, config):
        """生成 Snell 配置"""
        print("⚙️ 生成 Snell 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'snell',
            'port': config['port'],
            'listen': '0.0.0.0',
            'psk': config['psk'],
            'version': config['version'],
            'udp': True,
        }
        if config['mode'] and config['mode'] != 'default':
            listener['mode'] = config['mode']

        obfs, obfs_config = config['obfs'], config['obfs_config']
        if obfs in ('http', 'tls'):
            listener['obfs-opts'] = {'mode': obfs, 'host': obfs_config['host']}
        elif obfs != 'none':
            listener.update(self.camouflage_listener_fields(obfs_config))

        self.save_listener(listener)

    def client_obfs_opts(self, obfs, obfs_config):
        """客户端 obfs-opts"""
        if obfs in ('http', 'tls'):
            return {'mode': obfs, 'host': obfs_config['host']}
        if obfs == 'shadow-tls':
            return {'mode': 'shadow-tls', 'host': obfs_config['host'],
                    'password': obfs_config['password'], 'version': 3}
        if obfs == 'jls':
            return {'mode': 'jls', 'host': obfs_config['host'],
                    'username': obfs_config['username'], 'password': obfs_config['password']}
        if obfs == 'restls':
            return {'mode': 'restls', 'host': obfs_config['host'],
                    'password': obfs_config['password'], 'version-hint': 'tls13'}
        return None

    def surge_line(self, config, name, server):
        """Surge 配置行(Surge 支持 v4/v5, 以及 http/tls 混淆和 ShadowTLS)"""
        obfs, obfs_config = config['obfs'], config['obfs_config']
        if config['version'] not in (4, 5) or obfs in ('jls', 'restls'):
            return None
        line = f"{name} = snell, {server}, {config['port']}, psk={config['psk']}, version={config['version']}"
        if obfs in ('http', 'tls'):
            line += f", obfs={obfs}, obfs-host={obfs_config['host']}"
        elif obfs == 'shadow-tls':
            line += (f", shadow-tls-password={obfs_config['password']}, shadow-tls-sni={obfs_config['host']}"
                     f", shadow-tls-version=3")
        return line

    def print_final_info(self, config):
        """输出 Snell 最终配置信息"""
        public_ip = self.get_public_ip()
        name = f"Snell|v{config['version']}|{public_ip}"

        print("\n" + "=" * 46)
        print("✅ Snell 部署完成!")
        print("=" * 46 + "\n")

        proxy = {
            'name': name,
            'type': 'snell',
            'server': public_ip,
            'port': config['port'],
            'psk': config['psk'],
            'version': config['version'],
            'udp': True,
        }
        if config['mode'] and config['mode'] != 'default':
            proxy['mode'] = config['mode']
        obfs_opts = self.client_obfs_opts(config['obfs'], config['obfs_config'])
        if obfs_opts:
            if config['obfs'] in ('shadow-tls', 'jls', 'restls'):
                proxy['client-fingerprint'] = 'chrome'
            proxy['obfs-opts'] = obfs_opts

        self.print_client_config("Snell", proxy)

        surge = self.surge_line(config, name, public_ip)
        if surge:
            print("---[ Surge 格式 ]---")
            print(f"{surge}\n")

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  端口: {config['port']}")
        print(f"  版本: v{config['version']}")
        print(f"  PSK: {config['psk']}")
        print(f"  混淆: {self.OBFS_LABELS[config['obfs']]}\n")

        self.print_firewall(config['port'], ('tcp',))
        self.print_finish()

        print("💡 Snell 的 UDP 通过 TCP 隧道转发, 只需开放 TCP 端口")
        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中。")

    def install(self):
        """Snell 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = SnellInstaller()
    installer.install()
