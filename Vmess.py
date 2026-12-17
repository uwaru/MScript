#!/usr/bin/env python3
"""
Vmess.py - VMess 协议部署模块
继承 MihomoBase 基类,实现 VMess 协议的具体部署
支持 TLS / Reality / TLS 伪装(ShadowTLS v3、JLS、Restls) / 无 TLS 四种模式,
可选 WebSocket / gRPC 传输、ECH 和 sing-mux 多路复用
"""

import sh
import sys
import json
import base64
from BaseClass import MihomoBase


class VmessInstaller(MihomoBase):
    """VMess 协议安装器"""

    def __init__(self):
        super().__init__()
        self.protocol_name = "VMess"
        self.listener_name = "vmess-in-1"

    def get_deployment_config(self):
        """获取 VMess 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ VMess 部署配置")
        print("=" * 42)

        security = self.get_security_config(('tls', 'reality', 'camouflage', 'none'))

        # 传输层: VMess listener 支持 WebSocket / gRPC; Reality 不支持 WebSocket, TLS 伪装只能走 TCP
        if security['mode'] in ('tls', 'none'):
            transport = self.get_transport_config(('tcp', 'ws', 'grpc'))
        elif security['mode'] == 'reality':
            transport = self.get_transport_config(('tcp', 'grpc'))
        else:
            transport = {'type': 'tcp'}

        mux = self.get_mux_config()

        # 获取端口
        print("\n📌 端口配置:")
        port = self.get_port_input()

        # 获取 UUID
        print("\n🔑 UUID 配置:")
        uuid = self.get_password_or_uuid_input(use_uuid=True)

        summary = self.security_summary(security)
        summary.update({
            "传输层": self.transport_summary(transport),
            "多路复用": self.mux_summary(mux),
            "端口": port,
            "UUID": uuid,
        })
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'security': security,
            'transport': transport,
            'mux': mux,
            'port': port,
            'uuid': uuid,
        }

    def generate_config(self, config):
        """生成 VMess 配置"""
        print("⚙️ 生成 VMess 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'vmess',
            'port': config['port'],
            'listen': '0.0.0.0',
            'users': [
                {
                    'username': 'user1',
                    'uuid': config['uuid'],
                    'alterId': 0  # 0 表示使用 VMess AEAD
                }
            ],
        }
        listener.update(self.transport_listener_fields(config['transport']))
        listener.update(self.security_listener_fields(config['security']))
        listener.update(self.mux_listener_fields(config['mux']))

        self.save_listener(listener)

    def share_link(self, config, name, server):
        """v2rayN 格式的 vmess:// 分享链接(只支持 TLS / 无 TLS)"""
        sec, transport = config['security'], config['transport']
        if sec['mode'] not in ('tls', 'none'):
            return None

        domain = sec.get('domain', '')
        data = {
            'v': '2',
            'ps': name,
            'add': server,
            'port': str(config['port']),
            'id': config['uuid'],
            'aid': '0',
            'scy': 'auto',
            'net': transport['type'],
            'type': 'gun' if transport['type'] == 'grpc' else 'none',
            'host': domain if transport['type'] == 'ws' else '',
            'path': transport.get('path') or transport.get('service_name') or '',
            'tls': 'tls' if sec['mode'] == 'tls' else '',
            'sni': domain,
            'alpn': '',
            'fp': 'chrome' if sec['mode'] == 'tls' else '',
        }
        encoded = base64.b64encode(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()).decode()
        return f"vmess://{encoded}"

    def print_final_info(self, config):
        """输出 VMess 最终配置信息"""
        public_ip = self.get_public_ip()
        sec = config['security']
        transport = config['transport']
        server = self.client_server(sec, public_ip)
        mode_name = self.security_mode_name(sec)
        name = f"VMess|{mode_name}|{self.security_host(sec, public_ip)}"

        print("\n" + "=" * 46)
        print("✅ VMess 部署完成!")
        print("=" * 46 + "\n")

        self.warn_self_signed(sec)

        proxy = {
            'name': name,
            'type': 'vmess',
            'server': server,
            'port': config['port'],
            'uuid': config['uuid'],
            'alterId': 0,
            'cipher': 'auto',
            'udp': True,
        }
        proxy.update(self.transport_client_fields(transport, host=sec.get('domain')))
        proxy.update(self.security_client_fields(sec, sni_key='servername'))
        proxy.update(self.mux_client_fields(config['mux']))

        uri = self.share_link(config, name, server)
        self.print_client_config(f"VMess ({mode_name} 模式)", proxy, [uri] if uri else None)
        if sec.get('ech'):
            print("ℹ️ ECH 配置(ech-opts)只包含在 YAML/Compact 格式中, 分享链接不包含\n")
        if sec['mode'] == 'tls' and sec['use_self_signed']:
            print("ℹ️ 使用自签证书时, 导入分享链接后请在客户端中开启「跳过证书验证」\n")

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        for key, value in self.security_summary(sec).items():
            print(f"  {key}: {value}")
        print(f"  传输层: {self.transport_summary(transport)}")
        print(f"  端口: {config['port']}")
        print(f"  UUID: {config['uuid']}")
        print(f"  alterId: 0 (AEAD)\n")

        self.print_cert_info(sec)
        self.print_firewall(config['port'], ('tcp',))
        self.print_finish(sec)

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中或直接使用URI格式分享链接。")

    def install(self):
        """VMess 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = VmessInstaller()
    installer.install()
