#!/usr/bin/env python3
"""
Anytls.py - AnyTLS 协议部署模块
继承 MihomoBase 基类,实现 AnyTLS 协议的具体部署
支持 TLS(可选 ECH) 和 TLS 伪装(ShadowTLS v3、JLS、Restls) 两种模式
"""

import sh
import sys
from pathlib import Path
from BaseClass import MihomoBase


class AnyTLSInstaller(MihomoBase):
    """AnyTLS 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "AnyTLS"
        self.listener_name = "anytls-in-1"

    def get_padding_scheme(self):
        """可选: 从文件读取自定义 padding-scheme(服务端会下发给客户端, 客户端无需配置)"""
        print("\n🧩 padding-scheme: 自定义 AnyTLS 的填充方案, 用于改变流量长度特征")
        print("  格式见 https://github.com/anytls/anytls-go/blob/main/docs/protocol.md#cmdupdatepaddingscheme")
        if not self.ask_yes_no("是否使用自定义 padding-scheme?", default=False):
            return None

        while True:
            path = input("请输入 padding-scheme 文件路径: ").strip()
            try:
                scheme = Path(path).expanduser().read_text(encoding="utf-8").strip()
            except OSError as e:
                print(f"❌ 无法读取文件: {e}")
                continue
            if not scheme:
                print("❌ 文件内容为空")
                continue
            print(f"✅ 已读取 padding-scheme ({len(scheme.splitlines())} 行)")
            return scheme

    def get_deployment_config(self):
        """获取 AnyTLS 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ AnyTLS 部署配置")
        print("=" * 42)

        security = self.get_security_config(('tls', 'camouflage'))

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input()

        # 获取密码
        print("\n🔑 密码配置:")
        password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        padding_scheme = self.get_padding_scheme()

        summary = self.security_summary(security)
        summary.update({
            "端口": port,
            "密码": password,
            "padding-scheme": "自定义" if padding_scheme else "默认",
        })
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'security': security,
            'port': port,
            'password': password,
            'padding_scheme': padding_scheme,
        }

    def generate_config(self, config):
        """生成 AnyTLS 配置"""
        print("⚙️ 生成 AnyTLS 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'anytls',
            'port': config['port'],
            'listen': '0.0.0.0',
            'users': {
                'username1': config['password']
            },
        }
        listener.update(self.security_listener_fields(config['security']))
        if config['padding_scheme']:
            listener['padding-scheme'] = config['padding_scheme']

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 AnyTLS 最终配置信息"""
        public_ip = self.get_public_ip()
        sec = config['security']
        server = self.client_server(sec, public_ip)
        host = self.security_host(sec, public_ip)
        if sec['mode'] == 'tls':
            name = f"{host}|AnyTLS"
        else:
            name = f"AnyTLS|{self.security_mode_name(sec)}|{host}"

        print("\n" + "=" * 46)
        print("✅ AnyTLS 部署完成!")
        print("=" * 46 + "\n")

        self.warn_self_signed(sec)

        proxy = {
            'name': name,
            'type': 'anytls',
            'server': server,
            'port': config['port'],
            'password': config['password'],
            'udp': True,
            'tfo': True,
        }
        proxy.update(self.security_client_fields(sec, sni_key='sni'))

        # 分享链接只支持 TLS
        uris = None
        if sec['mode'] == 'tls':
            params = {
                'peer': sec['domain'],
                'insecure': '1' if sec['use_self_signed'] else '0',
                'fastopen': '1',
                'udp': '1',
            }
            uris = [self.build_uri('anytls', config['password'], server, config['port'], params, name)]

        self.print_client_config("AnyTLS", proxy, uris)
        if sec.get('ech'):
            print("ℹ️ ECH 配置(ech-opts)只包含在 YAML/Compact 格式中, 分享链接不包含\n")

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        for key, value in self.security_summary(sec).items():
            print(f"  {key}: {value}")
        print(f"  端口: {config['port']}")
        print(f"  密码: {config['password']}\n")

        self.print_cert_info(sec)
        self.print_firewall(config['port'], ('tcp',))
        self.print_finish(sec)

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中或直接使用URI格式分享链接。")

    def install(self):
        """AnyTLS 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = AnyTLSInstaller()
    installer.install()
