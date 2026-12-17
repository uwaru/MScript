#!/usr/bin/env python3
"""
Sudoku.py - Sudoku 协议部署模块
继承 MihomoBase 基类,实现 Sudoku 协议的具体部署
支持 ED25519 密钥对或 UUID 共享密钥, 以及 HTTP 伪装 (httpmask)
"""

import sh
import sys
import secrets
from BaseClass import MihomoBase


class SudokuInstaller(MihomoBase):
    """Sudoku 协议安装器"""

    HTTPMASK_LABELS = {
        'legacy': 'legacy - 传统 HTTP 伪装 (默认, 直连)',
        'stream': 'stream - 分离流, 可套 CDN/反代',
        'poll': 'poll - 轮询, 可套 CDN/反代',
        'auto': 'auto - 先 stream 后 poll, 可套 CDN/反代',
        'ws': 'ws - WebSocket 隧道, 可套 CDN/反代',
    }

    def __init__(self):
        super().__init__()
        self.protocol_name = "Sudoku"
        self.listener_name = "sudoku-in-1"

    def generate_keys(self):
        """生成密钥

        Returns:
            tuple: (服务端 key, 客户端 key); 密钥对生成失败时退回 UUID 共享密钥
        """
        kind = self.ask_choice("🔑 密钥类型:", [
            ('keypair', 'ED25519 密钥对 (推荐, 服务端只保存公钥)'),
            ('uuid', 'UUID 共享密钥 (两端相同)'),
        ], default='keypair')

        if kind == 'keypair':
            print("\n🔑 生成 Sudoku 密钥对...")
            try:
                output = self.mihomo_generate("sudoku-keypair")
                private_key = public_key = None
                for line in output.strip().split('\n'):
                    if line.startswith("PrivateKey:"):
                        private_key = line.split(":", 1)[1].strip()
                    elif line.startswith("PublicKey:"):
                        public_key = line.split(":", 1)[1].strip()
                if not private_key or not public_key:
                    raise Exception("无法解析密钥对")
                print(f"✅ PublicKey (服务端): {public_key}")
                print(f"✅ PrivateKey (客户端): {private_key}")
                return public_key, private_key
            except Exception as e:
                print(f"⚠️ 密钥对生成失败, 改用 UUID 共享密钥: {e}")

        key = sh.uuidgen().strip()
        print(f"✅ 共享密钥: {key}")
        return key, key

    def get_deployment_config(self):
        """获取 Sudoku 部署配置"""
        print("\n" + "=" * 42)
        print("⚙️ Sudoku 部署配置")
        print("=" * 42)

        server_key, client_key = self.generate_keys()

        # 获取端口(Sudoku 只支持单个端口)
        print("\n📌 端口配置:")
        port = self.get_port_input()

        aead_method = self.ask_choice("🔐 AEAD 加密方式:", [
            ('chacha20-poly1305', 'chacha20-poly1305'),
            ('aes-128-gcm', 'aes-128-gcm'),
        ], default='chacha20-poly1305')

        print("\n🧩 填充比例 (0-100):")
        padding_min = self.ask_int("最小填充比例", 1, minimum=0, maximum=100)
        padding_max = self.ask_int("最大填充比例", max(15, padding_min), minimum=padding_min, maximum=100)

        table_type = self.ask_choice("🔤 编码表类型 (需与客户端一致):", [
            ('prefer_ascii', 'prefer_ascii - 偏向 ASCII'),
            ('prefer_entropy', 'prefer_entropy - 偏向高熵'),
            ('up_ascii_down_entropy', 'up_ascii_down_entropy - 上行 ASCII / 下行高熵'),
            ('up_entropy_down_ascii', 'up_entropy_down_ascii - 上行高熵 / 下行 ASCII'),
        ], default='prefer_ascii')

        httpmask_mode = self.ask_choice("🎭 HTTP 伪装模式 (httpmask):",
                                        list(self.HTTPMASK_LABELS.items()), default='legacy')
        path_root = None
        if httpmask_mode != 'legacy':
            path_root = input("请输入隧道路径前缀(留空随机生成): ").strip().strip('/') or secrets.token_hex(4)
            print(f"✅ 路径前缀: /{path_root}/")

        summary = {
            "端口": port,
            "服务端 key": server_key,
            "客户端 key": client_key,
            "AEAD": aead_method,
            "填充比例": f"{padding_min}-{padding_max}",
            "编码表": table_type,
            "HTTP 伪装": httpmask_mode + (f" (路径前缀 /{path_root}/)" if path_root else ""),
        }
        if not self.confirm_config(summary):
            sys.exit(1)

        return {
            'port': port,
            'server_key': server_key,
            'client_key': client_key,
            'aead_method': aead_method,
            'padding_min': padding_min,
            'padding_max': padding_max,
            'table_type': table_type,
            'httpmask_mode': httpmask_mode,
            'path_root': path_root,
        }

    def httpmask(self, config):
        """服务端/客户端共用的 httpmask 字段"""
        mask = {'disable': False, 'mode': config['httpmask_mode']}
        if config['path_root']:
            mask['path-root'] = config['path_root']
        return mask

    def generate_config(self, config):
        """生成 Sudoku 配置"""
        print("⚙️ 生成 Sudoku 配置...")

        listener = {
            'name': self.listener_name,
            'type': 'sudoku',
            'port': config['port'],
            'listen': '0.0.0.0',
            'key': config['server_key'],
            'aead-method': config['aead_method'],
            'padding-min': config['padding_min'],
            'padding-max': config['padding_max'],
            'table-type': config['table_type'],
            'handshake-timeout': 5,
            'enable-pure-downlink': False,
            'httpmask': self.httpmask(config),
        }

        self.save_listener(listener)

    def print_final_info(self, config):
        """输出 Sudoku 最终配置信息"""
        public_ip = self.get_public_ip()

        print("\n" + "=" * 46)
        print("✅ Sudoku 部署完成!")
        print("=" * 46 + "\n")

        proxy = {
            'name': f"Sudoku|{public_ip}",
            'type': 'sudoku',
            'server': public_ip,
            'port': config['port'],
            'key': config['client_key'],
            'aead-method': config['aead_method'],
            'padding-min': config['padding_min'],
            'padding-max': config['padding_max'],
            'table-type': config['table_type'],
            'httpmask': self.httpmask(config),
            'enable-pure-downlink': False,
        }
        self.print_client_config("Sudoku", proxy)

        if config['httpmask_mode'] != 'legacy':
            print("ℹ️ 如果通过 CDN/反代访问: 客户端 server 改为 CDN 域名, 并在 httpmask 中设置")
            print("   tls: true 和 host: <CDN 域名>; 服务端端口需要是 CDN 支持回源的端口\n")

        print("=" * 46)
        print("📌 重要信息:")
        print(f"  服务器 IP: {public_ip}")
        print(f"  端口: {config['port']}")
        print(f"  服务端 key: {config['server_key']}")
        print(f"  客户端 key: {config['client_key']}")
        print(f"  HTTP 伪装: {config['httpmask_mode']}\n")

        self.print_firewall(config['port'], ('tcp',))
        self.print_finish()

        print("\n✅ 安装完成!请将上面的配置信息添加到您的客户端中。")

    def install(self):
        """Sudoku 完整安装流程"""
        self.run_install()


if __name__ == "__main__":
    # 检查是否为 root 用户
    if sh.whoami().strip() != "root":
        print("❌ 请使用 root 用户运行此脚本")
        sys.exit(1)

    installer = SudokuInstaller()
    installer.install()
