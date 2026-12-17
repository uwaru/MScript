#!/usr/bin/env python3
"""
MScript.py - Mihomo 协议部署管理主程序
支持多种协议的安装、卸载和管理
"""

import sys
import sh
from Anytls import AnyTLSInstaller
from Vless import VlessInstaller
from Mieru import MieruInstaller
from Tuic import TuicInstaller
from Hysteria import HysteriaInstaller
from Trojan import TrojanInstaller
from VlessEncryption import VlessEncryptionInstaller
from ShadowSocks import ShadowSocksInstaller
from Vmess import VmessInstaller
from Snell import SnellInstaller
from Sudoku import SudokuInstaller
from ShadowQuic import ShadowQuicInstaller
from TrustTunnel import TrustTunnelInstaller


class MihomoManager:
    """Mihomo 管理器主类"""

    def __init__(self):
        # 协议映射表 - 便于扩展新协议
        self.protocols = {
            '1': {
                'name': 'AnyTLS',
                'description': 'AnyTLS 协议 - TLS(可选 ECH) 或 ShadowTLS/JLS/Restls 伪装',
                'installer': AnyTLSInstaller
            },
            '2': {
                'name': 'Vless',
                'description': 'Vless 协议 - TLS/Reality/TLS 伪装, 可选 WS/gRPC/XHTTP 传输',
                'installer': VlessInstaller
            },
            '3': {
                'name': 'Mieru',
                'description': 'Mieru 协议 - 简单轻量的代理协议',
                'installer': MieruInstaller
            },
            '4': {
                'name': 'TUIC V5',
                'description': 'TUIC V5 协议 - 基于 QUIC 的高性能代理',
                'installer': TuicInstaller
            },
            '5': {
                'name': 'Hysteria2',
                'description': 'Hysteria2 协议 - 专为不稳定网络优化',
                'installer': HysteriaInstaller
            },
            '6': {
                'name': 'Trojan',
                'description': 'Trojan 协议 - TLS/Reality/TLS 伪装, 可选 WS/gRPC 传输',
                'installer': TrojanInstaller
            },
            '7': {
                'name': 'VLESS Encryption',
                'description': 'VLESS Encryption - 后量子安全加密协议',
                'installer': VlessEncryptionInstaller
            },
            '8': {
                'name': 'Shadowsocks',
                'description': 'Shadowsocks 协议 - 2022/传统加密, 多用户, obfs/ShadowTLS/JLS/Restls/KCP',
                'installer': ShadowSocksInstaller
            },
            '9': {
                'name': 'VMess',
                'description': 'VMess 协议 - TLS/Reality/TLS 伪装/无 TLS, 可选 WS/gRPC 传输',
                'installer': VmessInstaller
            },
            '10': {
                'name': 'Snell',
                'description': 'Snell 协议 - v4/v5/v6, 可选 http/tls 混淆或 ShadowTLS 伪装',
                'installer': SnellInstaller
            },
            '11': {
                'name': 'Sudoku',
                'description': 'Sudoku 协议 - ED25519 密钥, 带 HTTP 伪装(可过 CDN)',
                'installer': SudokuInstaller
            },
            '12': {
                'name': 'ShadowQUIC',
                'description': 'ShadowQUIC 协议 - QUIC + JLS 伪装, 无需证书',
                'installer': ShadowQuicInstaller
            },
            '13': {
                'name': 'TrustTunnel',
                'description': 'TrustTunnel 协议 - HTTP/2 + HTTP/3, 需要证书',
                'installer': TrustTunnelInstaller
            }
        }

    def print_banner(self):
        """打印程序横幅"""
        banner = r"""
    ╔══════════════════════════════════════════════════════════════════════╗
    ║                                                                      ║
    ║     ███╗   ███╗    ███████╗    ██████╗    ██████╗     ██╗   ██████╗  ║
    ║     ████╗ ████║    ██╔════╝   ██╔════╝    ██╔══██╗    ██║   ██╔══██╗ ║
    ║     ██╔████╔██║    ███████╗   ██║         ██████╔╝    ██║   ██████╔╝ ║
    ║     ██║╚██╔╝██║    ╚════██║   ██║         ██╔══██╗    ██║   ██╔═══╝  ║
    ║     ██║ ╚═╝ ██║    ███████║   ╚██████╗    ██║  ██║    ██║   ██║      ║
    ║     ╚═╝     ╚═╝    ╚══════╝    ╚═════╝    ╚═╝  ╚═╝    ╚═╝   ╚═╝      ║
    ║                                                                      ║
    ║  ═══════════════════════════════════════════════════════════════════ ║
    ║                                                                      ║
    ║         ⚡ Multi-Protocol Deployment & Orchestration Suite ⚡          ║
    ║                                                                      ║
    ║                           Version 2.1.0                              ║
    ║                                                                      ║
    ║  ═══════════════════════════════════════════════════════════════════ ║
    ║                                                                      ║
    ║     ▶ High Performance    ▶ Multi-Protocol    ▶ Auto Deployment      ║
    ║                                                                      ║
    ╚══════════════════════════════════════════════════════════════════════╝
    """
        print(banner)

    def print_main_menu(self):
        """打印主菜单"""
        print("\n" + "─" * 63)
        print("                       M S C r i p t 主菜单")
        print("─" * 63 + "\n")

        print("  1. 安装协议")
        print("  2. 卸载Mihomo及删除相关配置文件")
        print("  3. 查看服务状态")
        print("  4. 重启服务")
        print("  5. 查看日志")
        print("  6. 查看/删除已部署的协议")
        print("  0. 退出程序")

        print("\n" + "─" * 63)

    def print_protocol_menu(self):
        """打印协议选择菜单"""
        print("\n" + "─" * 63)
        print("                       选择协议类型")
        print("─" * 63 + "\n")

        for key, protocol in self.protocols.items():
            print(f"  {key}. {protocol['name']}")
            print(f"       → {protocol['description']}\n")

        print("  0. 返回主菜单")
        print("\n" + "─" * 63)

    def install_protocol(self):
        """安装协议"""
        while True:
            self.print_protocol_menu()

            choice = input("\n请选择协议 (输入编号): ").strip()

            if choice == '0':
                return

            if choice in self.protocols:
                protocol_info = self.protocols[choice]
                print(f"\n✨ 准备安装 {protocol_info['name']} 协议...")

                # 确认安装
                confirm = input(f"\n确认安装 {protocol_info['name']}? (y/n): ").strip().lower()
                if confirm not in ['y', 'yes']:
                    print("❌ 已取消安装")
                    continue

                try:
                    # 实例化对应的安装器并执行安装
                    installer = protocol_info['installer']()
                    installer.install()

                    input("\n按回车键返回主菜单...")
                    return

                except Exception as e:
                    print(f"\n❌ 安装失败: {e}")
                    import traceback
                    traceback.print_exc()
                    input("\n按回车键继续...")
            else:
                print("❌ 无效的选项,请重新选择")

    def uninstall_mihomo(self):
        """卸载 Mihomo"""
        print("\n" + "═" * 63)
        print("                    🗑️  卸载 Mihomo 🗑️                       ")
        print("═" * 63)

        # 使用任意一个安装器的卸载方法即可(卸载逻辑在基类中)
        installer = AnyTLSInstaller()
        installer.uninstall()

        input("\n按回车键返回主菜单...")

    def check_service_status(self):
        """查看服务状态"""
        print("\n" + "═" * 63)
        print("                   📊 服务状态查询 📊                        ")
        print("═" * 63 + "\n")

        # 状态查询逻辑在基类中(自动区分 systemd / Docker),使用任意一个安装器即可
        if not AnyTLSInstaller().show_service_status():
            print("\n⚠️  Mihomo 服务未运行或未安装")

        input("\n按回车键返回主菜单...")

    def restart_service(self):
        """重启服务"""
        print("\n" + "═" * 63)
        print("                    🔄 重启服务 🔄                          ")
        print("═" * 63 + "\n")

        confirm = input("确认重启 Mihomo 服务? (y/n): ").strip().lower()
        if confirm not in ['y', 'yes']:
            print("❌ 已取消重启")
            input("\n按回车键返回主菜单...")
            return

        installer = AnyTLSInstaller()
        print("\n🔄 正在重启服务...")
        if installer.restart_service():
            print("✅ 服务重启成功!")

            # 显示新的状态
            print("\n📊 当前状态:")
            installer.show_service_status()
        else:
            print("\n❌ 服务重启失败,请检查服务是否已安装")

        input("\n按回车键返回主菜单...")

    def view_logs(self):
        """查看日志"""
        print("\n" + "═" * 63)
        print("                   📖 服务日志查看 📖                       ")
        print("═" * 63 + "\n")

        print("提示: 按 Ctrl+C 退出日志查看\n")

        try:
            if not AnyTLSInstaller().view_logs():
                print("\n⚠️  无法查看日志,请检查服务是否已安装")
        except KeyboardInterrupt:
            print("\n\n退出日志查看")

        input("\n按回车键返回主菜单...")

    def manage_protocols(self):
        """查看/删除已部署的协议(config.yaml 中的 listener)"""
        print("\n" + "═" * 63)
        print("                  📋 已部署的协议 📋                         ")
        print("═" * 63 + "\n")

        # 配置读写逻辑在基类中,使用任意一个安装器即可
        installer = AnyTLSInstaller()
        try:
            listeners = installer.get_listeners()
        except ValueError as e:
            print(f"❌ {e}")
            input("\n按回车键返回主菜单...")
            return

        if not listeners:
            print("⚠️  尚未部署任何协议")
            input("\n按回车键返回主菜单...")
            return

        # listener 名称 → 协议名称
        protocol_names = {info['installer']().listener_name: info['name'] for info in self.protocols.values()}

        labels = []
        for i, listener in enumerate(listeners, 1):
            name = listener.get('name')
            label = protocol_names.get(name, listener.get('type', '未知'))
            labels.append(label)
            transports = '/'.join(installer.listener_transports(listener))
            print(f"  {i}. {label}  端口 {listener.get('port')}/{transports}  [{name}]")
            if 'reality-config' in listener:
                server_names = listener['reality-config'].get('server-names') or ['?']
                print(f"       Reality 伪装域名: {server_names[0]}")
            elif 'certificate' in listener:
                print(f"       证书: {listener['certificate']}")
            # TLS 伪装 / ShadowQUIC 的伪装目标
            for key, field in (('shadow-tls', ('handshake', 'dest')), ('jls-config', ('dest',)),
                               ('res-tls', ('dest',)), ('jls-upstream', ('addr',))):
                value = listener.get(key)
                for part in field:
                    value = value.get(part) if isinstance(value, dict) else None
                if value:
                    print(f"       伪装目标: {value}")

        choice = input("\n输入编号删除对应协议(留空返回主菜单): ").strip()
        if not choice:
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(listeners):
            print("❌ 无效的编号")
            input("\n按回车键返回主菜单...")
            return

        target = listeners[int(choice) - 1]
        label = labels[int(choice) - 1]
        confirm = input(f"\n确认删除 {label} (端口 {target.get('port')})? (y/n): ").strip().lower()
        if confirm not in ['y', 'yes']:
            print("❌ 已取消删除")
            input("\n按回车键返回主菜单...")
            return

        installer.remove_listener(target.get('name'))
        print(f"✅ 已从配置中删除 {label}")

        if installer.detect_deployment():
            print("\n🔄 正在重启服务使配置生效...")
            if installer.restart_service():
                print("✅ 服务重启成功!")
            else:
                print("❌ 服务重启失败,请手动重启 Mihomo")

        if 'certificate' in target:
            print(f"\nℹ️  证书文件未删除(可能仍被其它协议使用): {target['certificate']}")
        if len(listeners) == 1:
            print("\nℹ️  已没有部署的协议,如需彻底移除 Mihomo 请使用主菜单的卸载功能")

        input("\n按回车键返回主菜单...")

    def run(self):
        """运行主程序"""
        # 检查是否为 root 用户
        if sh.whoami().strip() != "root":
            print("❌ 请使用 root 用户运行此脚本")
            sys.exit(1)

        # 打印横幅
        self.print_banner()

        # 主循环
        while True:
            try:
                self.print_main_menu()

                choice = input("\n请选择操作 (输入编号): ").strip()

                if choice == '0':
                    print("\n" + "═" * 63)
                    print("                  👋 感谢使用,再见! 👋                    ")
                    print("═" * 63 + "\n")
                    sys.exit(0)

                elif choice == '1':
                    self.install_protocol()

                elif choice == '2':
                    self.uninstall_mihomo()

                elif choice == '3':
                    self.check_service_status()

                elif choice == '4':
                    self.restart_service()

                elif choice == '5':
                    self.view_logs()

                elif choice == '6':
                    self.manage_protocols()

                else:
                    print("\n❌ 无效的选项,请重新选择")
                    input("按回车键继续...")

            except KeyboardInterrupt:
                print("\n\n" + "═" * 63)
                print("                  👋 感谢使用,再见! 👋                    ")
                print("═" * 63 + "\n")
                sys.exit(0)

            except Exception as e:
                print(f"\n❌ 发生错误: {e}")
                import traceback
                traceback.print_exc()
                input("\n按回车键继续...")


def main():
    """主函数入口"""
    manager = MihomoManager()
    manager.run()


if __name__ == "__main__":
    main()