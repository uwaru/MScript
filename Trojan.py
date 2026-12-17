#!/usr/bin/env python3
"""
Trojan.py - Trojan 协议部署模块
继承 MihomoBase 基类,实现 Trojan 协议的具体部署
支持 TLS / Reality / TLS 伪装(ShadowTLS v3、JLS、Restls) 三种模式,
可选 WebSocket / gRPC 传输、ECH 和 sing-mux 多路复用
"""

import sh
import sys
from BaseClass import MihomoBase


class TrojanInstaller(MihomoBase):
    """Trojan 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "Trojan"
        self.listener_name = "trojan-in-1"

    def get_deployment_config(self):
        """获取 Trojan 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ Trojan 部署配置")
        print("=" * 42)

        security = self.get_security_config(('tls', 'reality', 'camouflage'))

        # 传输层: Trojan listener 支持 WebSocket / gRPC; Reality 不支持 WebSocket, TLS 伪装只能走 TCP
        if security['mode'] == 'tls':
            transport = self.get_transport_config(('tcp', 'ws', 'grpc'))
        elif security['mode'] == 'reality':
            transport = self.get_transport_config(('tcp', 'grpc'))
        else:
            transport = {'type': 'tcp'}

        mux = self.get_mux_config()

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input()

        # 获取密码
        print("\n🔐 密码配置:")
        password = self.get_password_or_uuid_input(use_uuid=False, prompt_type="密码")

        summary = self.security_summary(security)
        summary.update({
            "传输层": self.transport_summary(transport),
            "多路复用": self.mux_summary(mux),
            "端口": port,
            "密码": password,
        })
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'security': security,
            'transport': transport,
            'mux': mux,
            'port': port,
            'password': password,
        }

    def generate_config(self, config):
        """生成 Trojan 配置"""
        print("⚙️ 生成 Trojan 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'trojan',
            'port': config['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': 'user1',
                    'password': config['password']
                }
            ],
        }
        listener.update(self.transport_listener_fields(config['transport']))
        listener.update(self.security_listener_fields(config['security']))
        listener.update(self.mux_listener_fields(config['mux']))

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 Trojan 最终配置信息"""
        public_ip = self.get_public_ip()
        sec = config['security']
        transport = config['transport']
        server = self.client_server(sec, public_ip)
        mode_name = self.security_mode_name(sec)
        name = f"Trojan|{mode_name}|{self.security_host(sec, public_ip)}"

        print("\n" + "=" * 46)
        print("✅ Trojan 部署完成!")
        print("=" * 46 + "\n")

        self.warn_self_signed(sec)

        proxy = {
            'name': name,
            'type': 'trojan',
            'server': server,
            'port': config['port'],
            'password': config['password'],
            'udp': True,
        }
        if transport['type'] != 'tcp':
            proxy.update(self.transport_client_fields(transport, host=sec.get('domain')))
        # Trojan 固定使用 TLS, 不需要 tls: true
        proxy.update(self.security_client_fields(sec, sni_key='sni', tls_flag=False))
        proxy.update(self.mux_client_fields(config['mux']))

        # 分享链接只支持 TLS / Reality
        uris = None
        if sec['mode'] in ('tls', 'reality'):
            params = {'security': sec['mode'], 'sni': proxy['sni'], 'fp': 'chrome'}
            if sec['mode'] == 'reality':
                params['pbk'] = sec['public_key']
                params['sid'] = sec['short_id']
            params.update(self.transport_uri_params(transport, host=sec.get('domain')))
            if sec['mode'] == 'tls':
                params['insecure'] = '1' if sec['use_self_signed'] else '0'
            uris = [self.build_uri('trojan', config['password'], server, config['port'], params, name)]

        self.print_client_config(f"Trojan ({mode_name} 模式)", proxy, uris)
        if sec.get('ech'):
            print("ℹ️ ECH 配置(ech-opts)只包含在 YAML/Compact 格式中, 分享链接不包含\n")

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        for key, value in self.security_summary(sec).items():
            print(f"  {key}: {value}")
        print(f"  传输层: {self.transport_summary(transport)}")
        print(f"  端口: {config['port']}")
        print(f"  密码: {config['password']}\n")

        self.print_cert_info(sec)
        self.print_firewall(config['port'], ('tcp',))
        self.print_finish(sec)

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中或直接使用URI格式分享链接。")

    def install(self):
        """Trojan 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = TrojanInstaller()
    installer.install()
