#!/usr/bin/env python3
"""
BaseClass.py - Mihomo 协议部署基础类
包含所有协议部署的通用功能
"""

import os
import sh
import re
import sys
import time
import random
import json
import yaml
import shutil
import secrets
import subprocess
from pathlib import Path
from urllib.parse import quote, urlencode
from abc import ABC, abstractmethod


class _ConfigDumper(yaml.SafeDumper):
    """写配置用的 YAML Dumper: 多行字符串(如 ECH 私钥)用 | 块格式输出, 便于阅读"""


def _represent_str(dumper, value):
    style = '|' if '\n' in value else None
    return dumper.represent_scalar('tag:yaml.org,2002:str', value, style=style)


_ConfigDumper.add_representer(str, _represent_str)


class MihomoBase(ABC):
    """Mihomo 部署基础类"""

    # ============================= 初始化 =============================
    def __init__(self):
        self.home = Path.home()
        self.cert_dir = Path("/root/.config/mihomo")  # Mihomo位置
        self.acme_sh = self.home / ".acme.sh" / "acme.sh"  # Acme.sh位置
        self.service_file = Path("/etc/systemd/system/mihomo.service")  # systemd 服务文件
        self.mihomo_bin = Path("/usr/local/bin/mihomo")  # Mihomo 程序位置
        self.compose_file = self.cert_dir / "docker-compose.yml"  # Docker Compose 配置文件
        self.mihomo_image = "metacubex/mihomo:latest"  # Mihomo Docker 镜像
        self.deployment_method = None  # 'systemd' / 'docker', 由 get_deployment_method 设置
        self.protocol_name = "Unknown"  # 子类需要覆盖
        self.listener_name = None  # 子类需要覆盖: 该协议在 config.yaml 中的 listener 名称, 重装时按它替换

    # ============================= 通用方法 =============================
    # random_free_port(self): 生成随机可用端口
    # check_command(self, cmd)：检查命令是否存在
    # check_dependencies(self): 检查必要的依赖是否已安装
    # detect_architecture(self): 检测系统架构
    # get_public_ip(self): 获取公网IP

    def _used_ports(self):
        """读取 /proc/net 下已占用的本地端口(TCP/UDP, 含 IPv6)"""
        used = set()
        for name in ("tcp", "tcp6", "udp", "udp6"):
            try:
                with open(f"/proc/net/{name}", "r") as f:
                    next(f, None)  # 跳过表头
                    for line in f:
                        fields = line.split()
                        # 第 2 列为本地地址, 格式 IP:端口(十六进制)
                        if len(fields) > 1 and ":" in fields[1]:
                            used.add(int(fields[1].rsplit(":", 1)[1], 16))
            except (OSError, ValueError):
                continue
        return used

    def random_free_port(self):
        """生成随机可用端口(同时避开已部署协议的端口, mihomo 停止时它们不在 /proc/net 中)"""
        used = self._used_ports()
        for listener in self.get_listeners():
            try:
                used.add(int(listener.get('port')))
            except (TypeError, ValueError):
                continue
        while True:
            port = random.randint(20000, 60000)
            if port not in used:
                return port

    def check_command(self, cmd):
        """检查命令是否存在"""
        # 注意: sh.which 找不到命令时返回 None 而不是抛异常, 不能用来判断
        return shutil.which(cmd) is not None

    def check_dependencies(self):
        """检查必要的依赖是否已安装"""
        required_cmds = ["curl", "wget", "gzip", "openssl", "uuidgen", "socat"]
        missing_cmds = [cmd for cmd in required_cmds if not self.check_command(cmd)]

        if missing_cmds:
            print("❌ 缺少必要的依赖命令:")
            for cmd in missing_cmds:
                print(f"   - {cmd}")
            print("\n请先运行依赖安装脚本:")
            print("   bash install_dependencies.sh")
            sys.exit(1)

    def detect_architecture(self):
        """检测系统架构"""
        arch = sh.uname("-m").strip()

        arch_map = {
            "x86_64": ("amd64", True),
            "aarch64": ("arm64", False),
            "armv7l": ("armv7", False),
            "armv6l": ("armv6", False),
        }

        if arch not in arch_map:
            print(f"❌ 不支持的架构: {arch}")
            sys.exit(1)

        bin_arch, support_level = arch_map[arch]

        # 检测 CPU 指令集
        level = "v1"
        if support_level:
            try:
                cpu_flags = sh.grep("flags", "/proc/cpuinfo", _piped=True)
                flags_line = sh.head("-n1", _in=cpu_flags).strip()
                if "avx2" in flags_line:
                    level = "v3"
                elif "avx" in flags_line:
                    level = "v2"
            except:
                level = "v1"

        print(f"🧠 检测到 CPU 架构: {arch}, 指令集等级: {level}")
        return bin_arch, level

    def get_public_ip(self):
        """获取公网 IP"""
        try:
            return sh.curl("-s", "ifconfig.me").strip()
        except:
            try:
                return sh.curl("-s", "icanhazip.com").strip()
            except:
                return "获取失败"

    # ============================= 通用配置获取方法 =============================
    # get_domain_input(self, prompt): 获取并验证域名输入
    # get_email_input(self, prompt): 获取并验证邮箱输入
    # get_port_input(self, prompt): 获取端口配置
    # get_password_or_uuid_input(self, use_uuid, prompt_type): 获取密码或UUID配置
    # get_cert_type_choice(self): 选择证书类型
    # confirm_config(self, config_dict): 确认配置信息

    def get_domain_input(self, prompt="请输入您的域名(例如: proxy.example.com): "):
        """获取并验证域名输入"""
        while True:
            domain = input(prompt).strip()
            if not domain:
                print("❌ 域名不能为空")
                continue

            if not self.validate_domain(domain):
                print("❌ 域名格式不正确")
                continue
            return domain

    def get_email_input(self, prompt="请输入您的邮箱(用于接收证书通知): "):
        """获取并验证邮箱输入"""
        while True:
            email = input(prompt).strip()
            if not email:
                print("❌ 邮箱不能为空")
                continue

            if not self.validate_email(email):
                print("❌ 邮箱格式不正确")
                continue
            return email

    def get_port_input(self, prompt="请输入端口号(留空则随机生成 20000-60000): ", transport="tcp"):
        """获取端口配置

        Args:
            transport: 该协议监听的传输层协议('tcp'/'udp', 或二者的元组), 用于检查与已部署协议的端口冲突
        """
        transports = (transport,) if isinstance(transport, str) else tuple(transport)
        while True:
            port_input = input(prompt).strip()

            if port_input:
                try:
                    port = int(port_input)
                    if port < 1 or port > 65535:
                        print("❌ 端口号必须在 1-65535 之间,使用随机端口")
                        port = self.random_free_port()
                    elif port < 1024:
                        print("⚠️ 警告: 使用小于 1024 的端口需要 root 权限")
                except ValueError:
                    print("❌ 无效的端口号,使用随机端口")
                    port = self.random_free_port()
            else:
                port = self.random_free_port()

            # 本协议旧的 listener 重装时会被替换, 不算冲突
            conflict = self.find_port_conflict(port, transports, exclude_name=self.listener_name)
            if not conflict:
                break
            print(f"❌ 端口 {port}/{'/'.join(transports)} 已被已部署的 listener "
                  f"{conflict.get('name')} ({conflict.get('type')}) 使用, 请换一个端口")

        print(f"✅ 使用端口: {port}")
        return port

    def get_password_or_uuid_input(self, use_uuid=False, prompt_type="密码", strict_uuid=False):
        """获取密码或UUID配置

        Args:
            use_uuid: True表示生成UUID, False表示生成密码
            prompt_type: 提示文本类型
            strict_uuid: True表示自定义输入必须是标准 UUID 格式(如 TUIC)
        """
        if use_uuid:
            prompt = f"请输入 UUID(留空则随机生成): "
        else:
            prompt = f"请输入节点{prompt_type}(留空则随机生成 UUID): "

        while True:
            value = input(prompt).strip()
            if not value or not strict_uuid or self.validate_uuid(value):
                break
            print("❌ UUID 格式不正确(示例: 550e8400-e29b-41d4-a716-446655440000)")

        if not value:
            value = sh.uuidgen().strip()
            if use_uuid:
                print(f"✅ 生成随机 UUID: {value}")
            else:
                print(f"✅ 生成随机{prompt_type}: {value}")
        else:
            if use_uuid:
                print(f"✅ 使用自定义 UUID")
            else:
                print(f"✅ 使用自定义{prompt_type}")

        return value

    def get_cert_type_choice(self):
        """选择证书类型

        Returns:
            bool: True表示使用自签证书, False表示使用正式证书
        """
        print("\n📜 证书类型:")
        print("  1. 使用 acme.sh 申请正式证书 (推荐)")
        print("  2. 使用自签证书 (需要客户端跳过证书验证)")

        while True:
            cert_choice = input("\n请选择证书类型 (1/2): ").strip()
            if cert_choice in ['1', '2']:
                break
            print("❌ 无效选项,请重新输入")

        use_self_signed = (cert_choice == '2')

        if use_self_signed:
            print("\n⚠️ 警告: 使用自签证书需要:")
            print("   - 客户端开启跳过证书验证 'skip-cert-verify: true'")
            print("   - 或允许使用不安全的证书(AllowInsecure)")

        return use_self_signed

    def confirm_config(self, config_dict):
        """确认配置信息

        Args:
            config_dict: 配置信息字典

        Returns:
            bool: True表示确认, False表示取消
        """
        print(f"\n📋 配置信息确认:")
        for key, value in config_dict.items():
            print(f"  {key}: {value}")
        print()

        confirm = input("确认无误?(y/n): ").strip().lower()
        if confirm not in ['y', 'yes']:
            print("❌ 已取消")
            return False
        return True

    # ============================= 证书相关 =============================
    # validate_domain(self, domain): 验证域名格式
    # validate_uuid(self, value): 验证 UUID 格式
    # install_acme_sh(self, email): 验证邮箱格式
    # install_acme_sh(self, email): 安装 acme.sh
    # cert_paths(self, domain): 某个域名的证书和私钥路径
    # listener_cert_config(self, domain): listener 引用证书的配置项
    # generate_self_signed_cert(self, domain): 生成自签证书
    # request_certificate(self, domain, email): 申请 SSL 证书

    def validate_domain(self, domain):
        """验证域名格式"""
        domain_pattern = r'^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?(\.[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*$'
        return re.match(domain_pattern, domain) is not None

    def validate_uuid(self, value):
        """验证 UUID 格式(8-4-4-4-12 十六进制)"""
        uuid_pattern = r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
        return re.match(uuid_pattern, value) is not None

    def validate_email(self, email):
        """验证邮箱格式"""
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

        if not re.match(email_pattern, email):
            return False

        # 检查是否使用了 Let's Encrypt 禁止的测试域名
        forbidden_domains = [
            'example.com', 'example.org', 'example.net',
            'test.com', 'test.org', 'test.net',
            'localhost.com', 'invalid.com',
            'invalid', 'local', 'localhost'
        ]

        email_domain = email.split('@')[1].lower()
        if email_domain in forbidden_domains:
            print(f"❌ 不能使用测试域名 '{email_domain}' 作为邮箱")
            print("   请使用真实的邮箱地址(如 Gmail, Outlook 等)")
            return False

        return True

    def install_acme_sh(self, email):
        """安装 acme.sh"""
        if self.acme_sh.exists():
            print("✅ 已检测到 acme.sh")
            return

        print("📥 安装 acme.sh...")
        try:
            # 修正: 使用正确的参数格式
            result = subprocess.run(
                f"curl -s https://get.acme.sh | sh -s email={email}",
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=120
            )

            if result.returncode != 0:
                print(f"警告: acme.sh 安装返回代码 {result.returncode}")
                if not self.acme_sh.exists():
                    print(f"错误输出: {result.stderr}")
                    raise Exception("acme.sh 安装失败")

            print("✅ acme.sh 安装完成")
        except subprocess.TimeoutExpired:
            print("❌ acme.sh 安装超时")
            sys.exit(1)
        except Exception as e:
            print(f"❌ acme.sh 安装失败: {e}")
            sys.exit(1)

        if not self.acme_sh.exists():
            print("❌ acme.sh 未找到")
            sys.exit(1)

    def cert_paths(self, domain):
        """某个域名的证书和私钥路径: 按域名分开存放在 certs/ 下, 多个协议用不同域名时互不覆盖"""
        certs_dir = self.cert_dir / "certs"
        return certs_dir / f"{domain}.crt", certs_dir / f"{domain}.key"

    def listener_cert_config(self, domain):
        """listener 引用证书的配置项(相对 mihomo 工作目录, systemd 与 Docker 下路径一致)"""
        return {
            'certificate': f'./certs/{domain}.crt',
            'private-key': f'./certs/{domain}.key'
        }

    def generate_self_signed_cert(self, domain):
        """生成自签证书"""
        print("\n🔐 生成自签证书...")

        cert_file, key_file = self.cert_paths(domain)
        cert_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            subprocess.run(
                f'openssl req -x509 -nodes -days 365 -newkey rsa:2048 '
                f'-keyout {key_file} -out {cert_file} '
                f'-subj "/C=US/ST=State/L=City/O=Organization/CN={domain}"',
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                check=True
            )

            print("✅ 自签证书生成成功")
            print(f"   证书: {cert_file}")
            print(f"   私钥: {key_file}")

        except subprocess.TimeoutExpired:
            print("❌ 证书生成超时")
            sys.exit(1)
        except Exception as e:
            print(f"❌ 证书生成失败: {e}")
            sys.exit(1)

    def request_certificate(self, domain, email):
        """申请 SSL 证书"""
        print("\n🔒 开始申请 SSL 证书...")
        print("⚠️ 请确保:")
        print(f"  1. 域名 {domain} 已解析到本机 IP")
        print("  2. 防火墙已开放 80 端口(用于证书验证)\n")
        input("按回车继续...")

        print("📝 注册 Let's Encrypt ACME 账户...")
        try:
            # 修正: 使用 --accountemail 参数
            subprocess.run(
                f"{self.acme_sh} "
                f"--server letsencrypt "
                f"--register-account "
                f"--accountemail {email} "
                f"--force",
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30
            )
        except Exception as e:
            print(f"⚠️ 账户已存在或注册失败: {e}")

        # 停止可能占用 80 端口的 mihomo
        self.stop_mihomo()

        # 切换到 Let's Encrypt
        print("🔄 切换到 Let's Encrypt ...")
        subprocess.run(
            f"{self.acme_sh} --set-default-ca --server letsencrypt",
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT
        )

        # 申请证书
        print("📜 申请证书中(HTTP-01 验证)...")
        try:
            result = subprocess.run(
                f"{self.acme_sh} --issue "
                f"--server letsencrypt "
                f"--accountemail {email} "
                f"-d {domain} "
                f"--standalone "
                f"--keylength ec-256 "
                f"--force",
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=180
            )

            if "Cert success" not in result.stdout:
                print(f"命令输出:\n{result.stdout}")
                raise Exception("证书申请失败")

        except subprocess.TimeoutExpired:
            print("❌ 证书申请超时")
            sys.exit(1)
        except Exception as e:
            print("❌ 证书申请失败,请检查:")
            print("  1. 域名解析是否正确")
            print("  2. 80 端口是否可访问")
            print("  3. 防火墙设置")
            sys.exit(1)

        # 创建证书目录
        cert_file, key_file = self.cert_paths(domain)
        cert_file.parent.mkdir(parents=True, exist_ok=True)

        # 安装证书(acme.sh 按域名记住安装路径, 续期时写回同一位置)
        # 续期后需要重启 mihomo 才能加载新证书: 服务文件没有 ExecReload, 不能用 reload;
        # systemd 部署时 restart 服务, Docker 部署时(没有服务文件) restart 容器
        print("📦 安装证书...")
        try:
            result = subprocess.run(
                f"{self.acme_sh} --install-cert "
                f"-d {domain} --ecc "
                f"--key-file {key_file} "
                f"--fullchain-file {cert_file} "
                f"--reloadcmd 'systemctl restart mihomo 2>/dev/null || docker restart mihomo 2>/dev/null || true'",
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                print(f"⚠️ 证书安装返回代码 {result.returncode}")
                if not cert_file.exists():
                    print(f"命令输出:\n{result.stdout}")
                    raise Exception("证书文件未生成")

        except subprocess.TimeoutExpired:
            print("❌ 证书安装超时")
            sys.exit(1)
        except Exception as e:
            print(f"❌ 证书安装失败: {e}")
            sys.exit(1)

        print("🎉 证书获取并安装成功!")

    # ============================= Mihomo---Systemd与Docker部署 =============================
    # install_mihomo(self, bin_arch, level): 下载并安装 Mihomo
    # create_systemd_service(self): 创建 systemd 服务
    # _remove_systemd_service(self): 改用 Docker 部署前停用旧的 systemd 服务
    # check_docker(self): 检查 Docker 和 Docker Compose 是否已安装
    # _check_docker_compose_plugin(self): 检查 docker compose (作为插件) 是否可用
    # get_compose_command(self): 返回可用的 Compose 命令
    # get_deployment_method(self): 让用户选择部署方式
    # install_docker(self): 安装 Docker 和 Docker Compose
    # create_docker_compose_file(self, config_dir, protocol_name, port=None): 创建 Docker Compose 配置文件
    # start_docker_service(self, config_dir): 启动 Docker 服务
    # _remove_docker_deployment(self): 改用 systemd 部署前移除旧的 Docker 容器

    def install_mihomo(self, bin_arch, level):
        """下载并安装 Mihomo"""
        if self.check_command("mihomo"):
            print("✅ 已检测到 mihomo,跳过安装步骤")
            return

        print("⬇️ 正在安装 mihomo ...")

        try:
            # 获取最新版本
            response = sh.curl("-s", "https://api.github.com/repos/MetaCubeX/mihomo/releases/latest")
            data = json.loads(str(response))
            latest_version = data["tag_name"]

            if not latest_version:
                print("❌ 获取版本号失败")
                sys.exit(1)

            # 构建下载 URL
            if bin_arch == "amd64":
                file_name = f"mihomo-linux-{bin_arch}-{level}-{latest_version}.gz"
            else:
                file_name = f"mihomo-linux-{bin_arch}-{latest_version}.gz"

            download_url = f"https://github.com/MetaCubeX/mihomo/releases/download/{latest_version}/{file_name}"

            print(f"📦 下载 {file_name} ...")
            try:
                sh.wget("-O", "/tmp/mihomo.gz", download_url, _fg=True)
            except:
                print(f"⚠️ 下载 {level} 版本失败,尝试兼容版本...")
                file_name = f"mihomo-linux-{bin_arch}-compatible-{latest_version}.gz"
                download_url = f"https://github.com/MetaCubeX/mihomo/releases/download/{latest_version}/{file_name}"
                sh.wget("-O", "/tmp/mihomo.gz", download_url, _fg=True)

            # 解压并安装(-f: 覆盖上次失败残留的 /tmp/mihomo)
            sh.gzip("-df", "/tmp/mihomo.gz")
            sh.chmod("+x", "/tmp/mihomo")
            sh.mv("/tmp/mihomo", "/usr/local/bin/mihomo")

            print("✅ mihomo 安装完成")
        except Exception as e:
            print(f"❌ mihomo 安装失败: {e}")
            sys.exit(1)

    def create_systemd_service(self):
        """创建 systemd 服务"""
        self._remove_docker_deployment()

        service_content = f"""[Unit]
Description=Mihomo Service
After=network.target

[Service]
Type=simple
WorkingDirectory={self.cert_dir}
ExecStart=/usr/local/bin/mihomo -d {self.cert_dir}
Restart=on-failure
RestartSec=3
User=root
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
AmbientCapabilities=CAP_NET_BIND_SERVICE
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
"""

        self.service_file.write_text(service_content)

        sh.systemctl("daemon-reload")
        sh.systemctl("enable", "mihomo.service")
        # 用 restart 而不是 enable --now: 服务已在运行时(重新部署)也能加载新配置
        sh.systemctl("restart", "mihomo.service", _fg=True)

        time.sleep(2)

    def _remove_systemd_service(self):
        """改用 Docker 部署前停用旧的 systemd 服务, 避免两者抢同一端口"""
        if not self.service_file.exists():
            return

        print("🧹 检测到旧的 systemd 部署, 停用 mihomo 服务...")
        subprocess.run(["systemctl", "disable", "--now", "mihomo"], capture_output=True)
        self.service_file.unlink()
        subprocess.run(["systemctl", "daemon-reload"], capture_output=True)

    def check_docker(self):
        """检查 Docker 和 Docker Compose 是否已安装"""
        return self.check_command("docker") and self.get_compose_command() is not None

    def _check_docker_compose_plugin(self):
        """检查 docker compose (作为插件) 是否可用"""
        try:
            result = subprocess.run(
                ["docker", "compose", "version"],
                capture_output=True,
                timeout=5
            )
            # 没有插件时 docker 会以非 0 退出, 不会抛异常
            return result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def get_compose_command(self):
        """返回可用的 Compose 命令: 优先 docker compose (插件), 其次 docker-compose (旧版), 都没有返回 None"""
        if self._check_docker_compose_plugin():
            return ["docker", "compose"]
        if self.check_command("docker-compose"):
            return ["docker-compose"]
        return None

    def get_deployment_method(self):
        """让用户选择部署方式"""
        print("\n" + "=" * 42)
        print("📦 选择部署方式")
        print("=" * 42 + "\n")

        print("  1. 直接部署 (systemd 服务)")
        print("  2. Docker 部署 (容器化)")

        # 检查 Docker 是否可用
        has_docker = self.check_docker()
        if not has_docker:
            print("\n⚠️ 注意: 未检测到 Docker 或 Docker Compose")
            print("   如需使用 Docker 部署,请先安装:")
            print("   - Docker: curl -fsSL https://get.docker.com | sh")
            print("   - 或参考: https://docs.docker.com/engine/install/")
            print("   或者你可以继续在没有安装Docker的情况下选择Docker部署方式,脚本会帮你安装Docker")

        while True:
            choice = input("\n请选择部署方式 (1/2): ").strip()
            if choice == '1':
                self.deployment_method = 'systemd'
                return self.deployment_method
            elif choice == '2':
                if not has_docker:
                    install_choice = input("是否现在安装 Docker? (y/n): ").strip().lower()
                    if install_choice in ['y', 'yes']:
                        self.install_docker()
                    else:
                        continue
                self.deployment_method = 'docker'
                return self.deployment_method
            else:
                print("❌ 无效选项,请重新输入")

    def install_docker(self):
        """安装 Docker 和 Docker Compose"""
        print("\n🐳 开始安装 Docker...")

        try:
            # 使用官方安装脚本
            print("📥 下载 Docker 安装脚本...")
            subprocess.run(
                "curl -fsSL https://get.docker.com -o /tmp/get-docker.sh",
                shell=True,
                check=True,
                timeout=60
            )

            print("🔧 执行安装...")
            subprocess.run(
                "sh /tmp/get-docker.sh",
                shell=True,
                check=True,
                timeout=300
            )

            # 启动 Docker 服务
            sh.systemctl("start", "docker")
            sh.systemctl("enable", "docker")

            print("✅ Docker 安装完成")

        except Exception as e:
            print(f"❌ Docker 安装失败: {e}")
            print("\n请手动安装 Docker:")
            print("  https://docs.docker.com/engine/install/")
            sys.exit(1)

    def create_docker_compose_file(self, config_dir, protocol_name, port=None):
        """创建 Docker Compose 配置文件"""
        
        config_dir_abs = Path(config_dir).resolve()

        # 挂载整个证书目录: 各协议的证书都在里面, 之后新增的证书和续期后的证书也能直接看到
        certs_dir = config_dir_abs / "certs"
        certs_dir.mkdir(parents=True, exist_ok=True)

        # 构造配置字典
        compose_config = {
            "services": {
                "mihomo": {
                    "container_name": "mihomo",
                    "image": self.mihomo_image,
                    "restart": "unless-stopped",
                    "environment": ["TZ=Asia/Shanghai"],
                    "volumes": [
                        f"{config_dir_abs}/config.yaml:/root/.config/mihomo/config.yaml:ro",
                        f"{certs_dir}:/root/.config/mihomo/certs:ro"
                    ],
                    "network_mode": "host"
                }
            }
        }

        # 旧版本把证书放在 server.crt/server.key, 旧的 listener 可能仍在引用, 存在时继续挂载
        legacy_cert = config_dir_abs / "server.crt"
        legacy_key = config_dir_abs / "server.key"
        if legacy_cert.exists() and legacy_key.exists():
            compose_config["services"]["mihomo"]["volumes"].extend([
                f"{legacy_cert}:/root/.config/mihomo/server.crt:ro",
                f"{legacy_key}:/root/.config/mihomo/server.key:ro"
            ])
        
        # 生成 YAML 内容
        compose_content = yaml.dump(
            compose_config,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False
        )
        
        # 写入文件
        compose_file = config_dir_abs / "docker-compose.yml"
        compose_file.write_text(compose_content, encoding="utf-8")
        
        print(f"✅ Docker Compose 配置已生成: {compose_file}")
        print("\n生成的配置内容:")
        print(compose_content)
        return compose_file

    def start_docker_service(self, config_dir):
        """启动 Docker 服务"""
        print("\n🐳 启动 Docker 容器...")

        self._remove_systemd_service()

        try:
            compose = self.get_compose_command()
            if not compose:
                raise Exception("未找到 docker compose 或 docker-compose")

            # --force-recreate: 重新部署时容器也会重建, 新配置立即生效
            result = subprocess.run(
                compose + ["up", "-d", "--force-recreate"],
                cwd=config_dir,
                capture_output=True,
                text=True,
                timeout=300
            )
            if result.returncode != 0:
                print(f"错误输出:\n{result.stderr}")
                raise Exception(f"Docker compose 启动失败: {result.stderr}")

            print("✅ Docker 容器已启动")

            # 等待容器启动
            time.sleep(3)

            # 显示容器状态
            print("\n📊 容器状态:")
            try:
                subprocess.run(["docker", "ps", "-a", "--filter", "name=mihomo"], check=False)
            except:
                pass

        except Exception as e:
            print(f"❌ 启动容器失败: {e}")
            # 显示生成的配置文件内容用于调试
            try:
                compose_file = config_dir / "docker-compose.yml"
                if compose_file.exists():
                    print(f"\n生成的 docker-compose.yml 内容:")
                    print(compose_file.read_text())
            except:
                pass
            sys.exit(1)

    def _remove_docker_deployment(self):
        """改用 systemd 部署前移除旧的 Docker 容器, 避免两者抢同一端口"""
        if not self.compose_file.exists():
            return

        print("🧹 检测到旧的 Docker 部署, 移除 mihomo 容器...")
        compose = self.get_compose_command()
        try:
            if compose:
                subprocess.run(compose + ["down"], cwd=self.cert_dir, capture_output=True, timeout=60)
            else:
                subprocess.run(["docker", "rm", "-f", "mihomo"], capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"⚠️ 移除容器失败: {e}")
        self.compose_file.unlink()

    # ============================= 配置文件(多协议共存) =============================
    # load_config(self): 读取 config.yaml
    # get_listeners(self): 已部署的 listener 列表
    # listener_transports(self, listener): listener 监听的传输层协议
    # find_port_conflict(self, port, transports, exclude_name, listeners): 查找端口冲突的 listener
    # save_listener(self, listener): 写入 listener, 同名替换, 否则追加
    # remove_listener(self, name): 删除指定 listener
    # _write_config(self, config): 写入 config.yaml

    # 各类型 listener 实际监听的传输层协议; mieru/trusttunnel 由配置字段决定, 未知类型按 TCP+UDP 处理
    LISTENER_TRANSPORTS = {
        'anytls': ('tcp',),
        'vless': ('tcp',),
        'trojan': ('tcp',),
        'vmess': ('tcp',),
        'snell': ('tcp',),
        'sudoku': ('tcp',),
        'tuic': ('udp',),
        'hysteria2': ('udp',),
        'shadowquic': ('udp',),
    }

    def load_config(self):
        """读取 config.yaml, 不存在时返回空配置

        Raises:
            ValueError: 文件无法解析(此时不能继续写入, 否则会丢掉已部署的协议)
        """
        config_file = self.cert_dir / "config.yaml"
        if not config_file.exists():
            return {}

        try:
            config = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            raise ValueError(f"无法解析 {config_file}, 请修复或删除后重试: {e}")
        if not isinstance(config, dict) or not isinstance(config.get('listeners') or [], list):
            raise ValueError(f"{config_file} 格式不正确(listeners 应为列表), 请修复或删除后重试")
        return config

    def get_listeners(self):
        """已部署的 listener 列表"""
        return self.load_config().get('listeners') or []

    def listener_transports(self, listener):
        """listener 实际监听的传输层协议, 如 ('tcp',)"""
        if listener.get('type') == 'mieru':
            return (str(listener.get('transport', 'TCP')).lower(),)
        if listener.get('type') == 'trusttunnel':
            # network 含 udp 时额外监听 HTTP/3
            return tuple(n for n in ('tcp', 'udp') if n == 'tcp' or n in (listener.get('network') or []))
        return self.LISTENER_TRANSPORTS.get(listener.get('type'), ('tcp', 'udp'))

    def find_port_conflict(self, port, transports, exclude_name=None, listeners=None):
        """查找与给定端口冲突的已部署 listener, 没有返回 None

        TCP 和 UDP 可以共用同一个端口号(如 Vless 与 Hysteria2 都用 443), 不算冲突

        Args:
            transports: 新 listener 监听的传输层协议
            exclude_name: 跳过的 listener 名称(重装时会被替换的旧 listener)
            listeners: 要检查的 listener 列表, 默认读取 config.yaml
        """
        if listeners is None:
            listeners = self.get_listeners()
        for other in listeners:
            if other.get('name') == exclude_name:
                continue
            try:
                other_port = int(other.get('port'))
            except (TypeError, ValueError):
                continue
            if other_port == int(port) and set(transports) & set(self.listener_transports(other)):
                return other
        return None

    def save_listener(self, listener):
        """把 listener 写入 config.yaml: 同名的替换(保持原位置), 否则追加; 其它 listener 和顶层配置保持不变

        Raises:
            ValueError: 端口与其它已部署的 listener 冲突, 或 config.yaml 无法解析
        """
        config = self.load_config()
        listeners = config.get('listeners') or []
        name = listener['name']

        conflict = self.find_port_conflict(listener['port'], self.listener_transports(listener),
                                           exclude_name=name, listeners=listeners)
        if conflict:
            raise ValueError(f"端口 {listener['port']} 已被已部署的 listener {conflict.get('name')} 使用")

        names = [old.get('name') for old in listeners]
        if name in names:
            index = names.index(name)
            listeners = [old for old in listeners if old.get('name') != name]
            listeners.insert(index, listener)
            action = "替换"
        else:
            listeners.append(listener)
            action = "新增"

        config['listeners'] = listeners
        self._write_config(config)
        print(f"✅ 配置文件已更新: {action} listener {name} (共 {len(listeners)} 个协议)")

    def remove_listener(self, name):
        """从 config.yaml 删除指定名称的 listener

        Returns:
            bool: 找到并删除返回 True
        """
        config = self.load_config()
        listeners = config.get('listeners') or []
        remaining = [old for old in listeners if old.get('name') != name]
        if len(remaining) == len(listeners):
            return False

        config['listeners'] = remaining
        self._write_config(config)
        return True

    def _write_config(self, config):
        """写入 config.yaml: 先写临时文件再替换, 中途出错不会留下半份配置"""
        self.cert_dir.mkdir(parents=True, exist_ok=True)
        config_file = self.cert_dir / "config.yaml"
        tmp_file = config_file.with_name(config_file.name + ".tmp")
        with open(tmp_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, Dumper=_ConfigDumper, default_flow_style=False, allow_unicode=True, sort_keys=False)
        os.replace(tmp_file, config_file)

    # ============================= 服务管理(自动区分 systemd / Docker) =============================
    # detect_deployment(self): 检测当前部署方式
    # stop_mihomo(self): 停止正在运行的 mihomo
    # show_service_status(self): 显示运行状态
    # restart_service(self): 重启服务
    # view_logs(self): 查看实时日志
    # print_service_commands(self): 输出服务管理命令

    def detect_deployment(self):
        """检测当前部署方式

        Returns:
            str: 'docker' / 'systemd', 未部署时返回 None
        """
        if self.deployment_method:
            return self.deployment_method
        if self.compose_file.exists():
            return 'docker'
        if self.service_file.exists():
            return 'systemd'
        return None

    def stop_mihomo(self):
        """停止正在运行的 mihomo(systemd 服务或 Docker 容器)"""
        try:
            status = subprocess.run(["systemctl", "is-active", "mihomo"], capture_output=True, text=True)
            if status.stdout.strip() == "active":
                print("🛑 临时停止 mihomo 服务...")
                subprocess.run(["systemctl", "stop", "mihomo"], capture_output=True)
        except OSError:
            pass

        try:
            running = subprocess.run(
                ["docker", "ps", "-q", "--filter", "name=^mihomo$"],
                capture_output=True, text=True, timeout=10
            )
            if running.stdout.strip():
                print("🛑 临时停止 mihomo 容器...")
                subprocess.run(["docker", "stop", "mihomo"], capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def show_service_status(self):
        """显示 mihomo 运行状态

        Returns:
            bool: 检测到部署且状态命令执行成功返回 True
        """
        method = self.detect_deployment()
        if method == 'docker':
            cmd = ["docker", "ps", "-a", "--filter", "name=^mihomo$"]
        elif method == 'systemd':
            cmd = ["systemctl", "status", "mihomo", "--no-pager", "-l"]
        else:
            return False

        try:
            return subprocess.run(cmd).returncode == 0
        except OSError:
            return False

    def restart_service(self):
        """重启 mihomo

        Returns:
            bool: 重启成功返回 True
        """
        method = self.detect_deployment()
        if method == 'docker':
            cmd = ["docker", "restart", "mihomo"]
        elif method == 'systemd':
            cmd = ["systemctl", "restart", "mihomo"]
        else:
            return False

        try:
            return subprocess.run(cmd).returncode == 0
        except OSError:
            return False

    def view_logs(self):
        """查看 mihomo 实时日志(Ctrl+C 退出, KeyboardInterrupt 交给调用方处理)

        Returns:
            bool: 检测到部署返回 True
        """
        method = self.detect_deployment()
        if method == 'docker':
            cmd = ["docker", "logs", "-f", "--tail", "100", "mihomo"]
        elif method == 'systemd':
            cmd = ["journalctl", "-u", "mihomo", "-f", "--no-pager"]
        else:
            return False

        try:
            subprocess.run(cmd)
        except OSError:
            return False
        return True

    def print_service_commands(self):
        """输出服务管理命令"""
        print("🔧 服务管理命令:")
        if self.detect_deployment() == 'docker':
            print("  查看状态: docker ps -a --filter name=mihomo")
            print("  重启服务: docker restart mihomo")
            print("  查看日志: docker logs -f mihomo")
            print("  停止服务: docker stop mihomo\n")
        else:
            print("  查看状态: systemctl status mihomo")
            print("  重启服务: systemctl restart mihomo")
            print("  查看日志: journalctl -u mihomo -f")
            print("  停止服务: systemctl stop mihomo\n")

    # ============================= 密钥生成 =============================
    # _find_keypair_tool(self): 查找 MScriptKeypairRust 可执行文件
    # mihomo_generate(self, *args): 执行 mihomo generate 子命令
    # generate_reality_keypair(self): 生成 Reality 密钥对
    # generate_short_id(self, length): 生成 Reality ShortID

    def _find_keypair_tool(self):
        """查找 MScriptKeypairRust: PATH、脚本目录、同级 Rust 工程的 release 编译产物"""
        found = shutil.which("MScriptKeypairRust")
        if found:
            return found

        script_dir = Path(__file__).resolve().parent
        candidates = [
            script_dir / "MScriptKeypairRust",
            script_dir.parent / "MScriptKeypairRust" / "target" / "release" / "MScriptKeypairRust",
        ]
        for candidate in candidates:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
        return None

    def mihomo_generate(self, *args):
        """执行 `mihomo generate <args>` 并返回输出

        Docker 部署时宿主机上没有 mihomo, 因此依次尝试:
        本机 mihomo → MScriptKeypairRust → mihomo Docker 镜像
        """
        candidates = []
        if self.check_command("mihomo"):
            candidates.append(["mihomo"])
        tool = self._find_keypair_tool()
        if tool:
            candidates.append([tool])
        if self.check_command("docker"):
            candidates.append(["docker", "run", "--rm", self.mihomo_image])

        for prefix in candidates:
            if prefix[0] == "docker":
                print("⏳ 通过 mihomo Docker 镜像生成(首次需要拉取镜像)...")
            try:
                result = subprocess.run(
                    prefix + ["generate", *args],
                    capture_output=True,
                    text=True,
                    timeout=300
                )
            except (OSError, subprocess.TimeoutExpired):
                continue
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout

        raise Exception("没有可用的密钥生成方式, 需要 mihomo、MScriptKeypairRust 或 Docker 之一")

    def generate_reality_keypair(self):
        """生成 Reality 密钥对"""
        print("\n🔑 生成 Reality 密钥对...")
        try:
            output = self.mihomo_generate("reality-keypair")

            private_key = None
            public_key = None

            for line in output.strip().split('\n'):
                if line.startswith("PrivateKey:"):
                    private_key = line.split(":", 1)[1].strip()
                elif line.startswith("PublicKey:"):
                    public_key = line.split(":", 1)[1].strip()

            if not private_key or not public_key:
                raise Exception("无法解析密钥对")

            print(f"✅ PrivateKey: {private_key}")
            print(f"✅ PublicKey: {public_key}")

            return private_key, public_key

        except Exception as e:
            print(f"❌ 密钥对生成失败: {e}")
            sys.exit(1)

    def generate_short_id(self, length=16):
        """生成 Reality ShortID (只包含 0-9 和 a-f, 长度为不超过 16 的偶数)"""
        return secrets.token_hex(length // 2)

    def random_password(self, length=24):
        """生成随机密码(只含 URL 安全字符, 可直接放进分享链接)"""
        return secrets.token_urlsafe(length)[:length]

    # ============================= 交互小工具 =============================
    # ask_yes_no(self, prompt, default): 是/否提问
    # ask_choice(self, title, options, default): 编号选择
    # ask_int(self, prompt, default, minimum, maximum): 输入整数
    # ask_text(self, prompt, default): 输入文本, 留空取默认值

    def ask_yes_no(self, prompt, default=False):
        """是/否提问, 直接回车取默认值"""
        hint = "Y/n" if default else "y/N"
        while True:
            answer = input(f"{prompt} ({hint}): ").strip().lower()
            if not answer:
                return default
            if answer in ('y', 'yes'):
                return True
            if answer in ('n', 'no'):
                return False
            print("❌ 请输入 y 或 n")

    def ask_choice(self, title, options, default=None):
        """从编号列表中选择一项

        Args:
            options: [(值, 说明), ...], 依次编号 1..n
            default: 直接回车时选中的值, None 表示必须选择
        """
        print(f"\n{title}")
        for i, (value, label) in enumerate(options, 1):
            mark = " (默认)" if default is not None and value == default else ""
            print(f"  {i}. {label}{mark}")
        while True:
            choice = input(f"\n请选择 (1-{len(options)}): ").strip()
            if not choice and default is not None:
                return default
            if choice.isdigit() and 1 <= int(choice) <= len(options):
                return options[int(choice) - 1][0]
            print("❌ 无效选项,请重新输入")

    def ask_int(self, prompt, default, minimum=None, maximum=None):
        """输入整数, 直接回车取默认值"""
        while True:
            raw = input(f"{prompt} (默认 {default}): ").strip()
            if not raw:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("❌ 请输入整数")
                continue
            if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
                print(f"❌ 取值范围: {minimum if minimum is not None else ''}-{maximum if maximum is not None else ''}")
                continue
            return value

    def ask_text(self, prompt, default):
        """输入文本, 直接回车取默认值"""
        return input(f"{prompt} (留空使用 {default}): ").strip() or default

    # ============================= 安全层: TLS / ECH / Reality / TLS 伪装 =============================
    # get_security_config(self, modes, ...): 选择安全层, 返回 sec 字典(下面的方法都以它为参数)
    # get_ech_config(self): 可选的 ECH 配置
    # get_camouflage_config(self): ShadowTLS v3 / JLS / Restls 伪装配置
    # security_listener_fields(self, sec): 服务端 listener 字段
    # security_client_fields(self, sec, sni_key, tls_flag): 客户端 TLS 相关字段
    # camouflage_client_opts(self, camo): 客户端 *-opts 伪装字段
    # client_server(self, sec, public_ip): 客户端连接地址
    # security_mode_name / security_host: 节点名用的模式名和域名
    # security_summary(self, sec): 用于确认配置的摘要
    # prepare_certificate(self, sec): 按需申请/生成证书

    SECURITY_LABELS = {
        'tls': 'TLS 模式 (需要域名和证书)',
        'reality': 'Reality 模式 (无需证书,更隐蔽)',
        'camouflage': 'TLS 伪装模式 (ShadowTLS v3 / JLS / Restls, 无需证书)',
        'none': '无 TLS (仅协议自身加密, 适合放在 CDN/反代之后)',
    }
    CAMOUFLAGE_NAMES = {'shadow-tls': 'ShadowTLS v3', 'jls': 'JLS', 'restls': 'Restls'}

    def get_security_config(self, modes=('tls',), allow_ech=True, short_id_length=16):
        """选择安全层

        Args:
            modes: 可选的模式, 取自 'tls' / 'reality' / 'camouflage' / 'none'
            allow_ech: TLS 模式下是否询问 ECH
            short_id_length: Reality ShortID 长度
        Returns:
            dict: {'mode': ..., 以及该模式需要的字段}
        """
        if len(modes) == 1:
            mode = modes[0]
        else:
            mode = self.ask_choice("📡 安全模式:", [(m, self.SECURITY_LABELS[m]) for m in modes])

        if mode == 'tls':
            print("\n🔒 TLS 模式配置")
            print("=" * 42)
            domain = self.get_domain_input()
            use_self_signed = self.get_cert_type_choice()
            email = None if use_self_signed else self.get_email_input()
            ech = self.get_ech_config() if allow_ech else None
            return {'mode': 'tls', 'domain': domain, 'email': email,
                    'use_self_signed': use_self_signed, 'ech': ech}

        if mode == 'reality':
            print("\n🎭 Reality 模式配置")
            print("=" * 42)
            target = input("\n请输入伪装域名(可带端口, 如 example.com:8443; 留空则使用 www.microsoft.com): ").strip()
            if not target:
                target = "www.microsoft.com"
                print(f"✅ 使用默认伪装域名: {target}")
            fake_domain, _, dest_port = target.partition(':')
            private_key, public_key = self.generate_reality_keypair()
            short_id = self.generate_short_id(short_id_length)
            print(f"✅ ShortID: {short_id}")
            return {'mode': 'reality', 'fake_domain': fake_domain, 'dest': f"{fake_domain}:{dest_port or 443}",
                    'private_key': private_key, 'public_key': public_key, 'short_id': short_id}

        if mode == 'camouflage':
            return {'mode': 'camouflage', 'camouflage': self.get_camouflage_config()}

        return {'mode': 'none'}

    def get_ech_config(self):
        """可选: ECH(Encrypted Client Hello), 加密 TLS 握手中的真实域名

        Returns:
            dict: {'public_name', 'key'(服务端 PEM), 'config'(客户端 base64)}, 不启用或生成失败返回 None
        """
        print("\n🔐 ECH (Encrypted Client Hello): 加密 TLS 握手中的真实域名")
        print("  客户端需要支持 ECH (如新版 mihomo 内核)")
        if not self.ask_yes_no("是否启用 ECH?", default=False):
            return None

        print("  外层 SNI 是明文可见的域名, 真实域名会被加密在内层")
        public_name = self.ask_text("ECH 外层 SNI", "cloudflare-ech.com")
        try:
            output = self.mihomo_generate("ech-keypair", public_name)
            config = None
            for line in output.splitlines():
                if line.startswith("Config:"):
                    config = line.split(":", 1)[1].strip()
            begin, end = "-----BEGIN ECH KEYS-----", "-----END ECH KEYS-----"
            start, stop = output.find(begin), output.find(end)
            if not config or start < 0 or stop < start:
                raise Exception("无法解析 ech-keypair 输出")
            key = output[start:stop + len(end)]
        except Exception as e:
            print(f"⚠️ ECH 密钥生成失败, 将不启用 ECH: {e}")
            return None

        print(f"✅ ECH 已启用, 外层 SNI: {public_name}")
        return {'public_name': public_name, 'key': key, 'config': config}

    def get_camouflage_config(self, kind=None):
        """TLS 伪装: 借用真实网站的 TLS 握手, 无需证书

        Args:
            kind: 'shadow-tls' / 'jls' / 'restls', None 时让用户选择
        Returns:
            dict: {'type', 'host', 'dest', 'password'[, 'username']}
        """
        if kind is None:
            kind = self.ask_choice("🎭 TLS 伪装方式:", [
                ('shadow-tls', 'ShadowTLS v3 - 借用真实网站的 TLS 握手 (推荐)'),
                ('jls', 'JLS - 未通过认证的连接透明转发给真实网站'),
                ('restls', 'Restls - 伪装成真实网站的 TLS 1.3 流量'),
            ], default='shadow-tls')

        print("\n  伪装目标需要是支持 TLS 1.3 的真实 HTTPS 网站")
        target = self.ask_text("伪装网站域名", "www.microsoft.com")
        host, _, port = target.partition(':')
        camo = {
            'type': kind,
            'host': host,
            'dest': f"{host}:{port or 443}",
            'password': self.random_password(),
        }
        if kind == 'jls':
            camo['username'] = 'user1'

        print(f"✅ {self.CAMOUFLAGE_NAMES[kind]} 伪装目标: {camo['dest']}")
        return camo

    def camouflage_listener_fields(self, camo):
        """服务端 TLS 伪装字段"""
        if camo['type'] == 'shadow-tls':
            return {'shadow-tls': {
                'enable': True,
                'version': 3,
                'users': [{'name': 'user1', 'password': camo['password']}],
                'handshake': {'dest': camo['dest']},
            }}
        if camo['type'] == 'jls':
            return {'jls-config': {
                'enable': True,
                'users': [{'username': camo['username'], 'password': camo['password']}],
                'dest': camo['dest'],
            }}
        return {'res-tls': {'enable': True, 'dest': camo['dest'], 'password': camo['password']}}

    def camouflage_client_opts(self, camo):
        """客户端 TLS 伪装字段(VLESS/Trojan/VMess/AnyTLS 等 TLS 类协议)"""
        if camo['type'] == 'shadow-tls':
            return {'shadow-tls-opts': {'version': 3, 'password': camo['password']}}
        if camo['type'] == 'jls':
            return {'jls-opts': {'username': camo['username'], 'password': camo['password']}}
        return {'restls-opts': {'password': camo['password'], 'version-hint': 'tls13'}}

    def security_listener_fields(self, sec):
        """服务端 listener 的安全层字段"""
        mode = sec['mode']
        if mode == 'tls':
            fields = self.listener_cert_config(sec['domain'])
            if sec.get('ech'):
                fields['ech-key'] = sec['ech']['key']
            return fields
        if mode == 'reality':
            return {'reality-config': {
                'dest': sec['dest'],
                'private-key': sec['private_key'],
                'short-id': [sec['short_id']],
                'server-names': [sec['fake_domain']],
            }}
        if mode == 'camouflage':
            return self.camouflage_listener_fields(sec['camouflage'])
        return {}

    def security_client_fields(self, sec, sni_key='sni', tls_flag=True, fingerprint=True):
        """客户端安全层字段

        Args:
            sni_key: VLESS/VMess 用 'servername', 其它协议用 'sni'
            tls_flag: 是否输出 tls: true (Trojan、QUIC 类等固定走 TLS 的协议不需要)
            fingerprint: 是否输出 client-fingerprint (只对 VMess/VLESS/Trojan/AnyTLS 生效)
        """
        mode = sec['mode']
        if mode == 'none':
            return {}

        fields = {'tls': True} if tls_flag else {}
        if mode == 'tls':
            fields[sni_key] = sec['domain']
            fields['skip-cert-verify'] = sec['use_self_signed']
            if sec.get('ech'):
                fields['ech-opts'] = {'enable': True, 'config': sec['ech']['config']}
        elif mode == 'reality':
            fields[sni_key] = sec['fake_domain']
            fields['reality-opts'] = {'public-key': sec['public_key'], 'short-id': sec['short_id']}
        else:
            fields[sni_key] = sec['camouflage']['host']
            fields.update(self.camouflage_client_opts(sec['camouflage']))
        if fingerprint:
            fields['client-fingerprint'] = 'chrome'
        return fields

    def client_server(self, sec, public_ip):
        """客户端连接地址: TLS 模式用域名(证书校验需要), 其它模式用服务器 IP"""
        return sec['domain'] if sec['mode'] == 'tls' else public_ip

    def security_mode_name(self, sec):
        """安全模式名称, 用于节点名, 如 TLS / Reality / ShadowTLS v3"""
        if sec['mode'] == 'camouflage':
            return self.CAMOUFLAGE_NAMES[sec['camouflage']['type']]
        return {'tls': 'TLS', 'reality': 'Reality', 'none': 'None'}[sec['mode']]

    def security_host(self, sec, public_ip):
        """节点名中显示的域名: TLS 用证书域名, Reality/伪装用伪装域名, 无 TLS 用服务器 IP"""
        if sec['mode'] == 'tls':
            return sec['domain']
        if sec['mode'] == 'reality':
            return sec['fake_domain']
        if sec['mode'] == 'camouflage':
            return sec['camouflage']['host']
        return public_ip

    def security_summary(self, sec):
        """安全层配置摘要, 用于确认配置"""
        mode = sec['mode']
        if mode == 'tls':
            summary = {"模式": "TLS", "域名": sec['domain'],
                       "证书": '自签证书' if sec['use_self_signed'] else 'acme.sh 正式证书'}
            if sec['email']:
                summary["邮箱"] = sec['email']
            summary["ECH"] = f"已启用 (外层 SNI {sec['ech']['public_name']})" if sec.get('ech') else "未启用"
            return summary
        if mode == 'reality':
            return {"模式": "Reality", "伪装目标": sec['dest'], "PrivateKey": sec['private_key'],
                    "PublicKey": sec['public_key'], "ShortID": sec['short_id']}
        if mode == 'camouflage':
            camo = sec['camouflage']
            return {"模式": f"TLS 伪装 ({self.CAMOUFLAGE_NAMES[camo['type']]})", "伪装目标": camo['dest'],
                    "伪装密码": camo['password']}
        return {"模式": "无 TLS"}

    def prepare_certificate(self, sec):
        """TLS 模式下申请正式证书或生成自签证书, 其它模式什么都不做"""
        if not sec or sec['mode'] != 'tls':
            return
        if sec['use_self_signed']:
            self.generate_self_signed_cert(sec['domain'])
        else:
            self.install_acme_sh(sec['email'])
            self.request_certificate(sec['domain'], sec['email'])

    # ============================= 传输层 / 多路复用 / 拥塞控制 =============================
    # get_transport_config(self, kinds): 选择 TCP / WebSocket / gRPC / XHTTP
    # transport_summary(self, transport): 用于确认配置的摘要
    # transport_listener_fields / transport_client_fields / transport_uri_params: 对应的配置字段
    # get_mux_config(self, allow_brutal): sing-mux 多路复用, 可选 TCP Brutal
    # mux_summary / mux_listener_fields / mux_client_fields: 摘要和对应的配置字段
    # get_bbr_profile(self): BBR 激进程度

    TRANSPORT_LABELS = {
        'tcp': 'TCP (直连)',
        'ws': 'WebSocket (可套 CDN)',
        'grpc': 'gRPC (可套 CDN)',
        'xhttp': 'XHTTP (可套 CDN)',
    }

    def get_transport_config(self, kinds=('tcp', 'ws', 'grpc', 'xhttp')):
        """选择传输层

        Returns:
            dict: {'type': 'tcp'} / {'type': 'ws'|'xhttp', 'path'} / {'type': 'grpc', 'service_name'}
        """
        kind = self.ask_choice("🚚 传输层:", [(k, self.TRANSPORT_LABELS[k]) for k in kinds], default='tcp')
        if kind in ('ws', 'xhttp'):
            path = input("请输入路径(留空随机生成): ").strip() or '/' + secrets.token_hex(6)
            if not path.startswith('/'):
                path = '/' + path
            print(f"✅ 路径: {path}")
            return {'type': kind, 'path': path}
        if kind == 'grpc':
            service_name = input("请输入 gRPC 服务名(留空随机生成): ").strip() or secrets.token_hex(6)
            print(f"✅ gRPC 服务名: {service_name}")
            return {'type': 'grpc', 'service_name': service_name}
        return {'type': 'tcp'}

    def transport_summary(self, transport):
        """传输层摘要, 用于确认配置"""
        if transport['type'] in ('ws', 'xhttp'):
            return f"{self.TRANSPORT_LABELS[transport['type']].split(' ')[0]} (路径 {transport['path']})"
        if transport['type'] == 'grpc':
            return f"gRPC (服务名 {transport['service_name']})"
        return "TCP"

    def transport_listener_fields(self, transport):
        """服务端传输层字段"""
        if transport['type'] == 'ws':
            return {'ws-path': transport['path']}
        if transport['type'] == 'grpc':
            return {'grpc-service-name': transport['service_name']}
        if transport['type'] == 'xhttp':
            return {'xhttp-config': {'path': transport['path'], 'mode': 'auto'}}
        return {}

    def transport_client_fields(self, transport, host=None):
        """客户端传输层字段; host 为 HTTP Host(经过 CDN 时需要)"""
        if transport['type'] == 'ws':
            opts = {'path': transport['path']}
            if host:
                opts['headers'] = {'Host': host}
            return {'network': 'ws', 'ws-opts': opts}
        if transport['type'] == 'grpc':
            return {'network': 'grpc', 'grpc-opts': {'grpc-service-name': transport['service_name']}}
        if transport['type'] == 'xhttp':
            opts = {'path': transport['path']}
            if host:
                opts['host'] = host
            return {'network': 'xhttp', 'xhttp-opts': opts}
        return {'network': 'tcp'}

    def transport_uri_params(self, transport, host=None):
        """分享链接中的传输层参数(v2rayN 格式)"""
        if transport['type'] == 'ws':
            params = {'type': 'ws', 'path': transport['path']}
        elif transport['type'] == 'grpc':
            params = {'type': 'grpc', 'serviceName': transport['service_name'], 'mode': 'gun'}
        elif transport['type'] == 'xhttp':
            params = {'type': 'xhttp', 'path': transport['path'], 'mode': 'auto'}
        else:
            return {'type': 'tcp', 'headerType': 'none'}
        if host and transport['type'] in ('ws', 'xhttp'):
            params['host'] = host
        return params

    def get_mux_config(self, allow_brutal=True):
        """可选: sing-mux 多路复用, 以及可选的 TCP Brutal 拥塞控制

        Args:
            allow_brutal: 是否询问 TCP Brutal (VLESS Encryption 等包装过的连接不支持)
        Returns:
            dict: {'brutal': None 或 {'up', 'down'}(服务器视角带宽, Mbps)}, 不启用返回 None
        """
        print("\n🔀 多路复用 (sing-mux): 多个连接复用同一条 TCP 连接, 减少握手延迟")
        if not self.ask_yes_no("是否启用多路复用?", default=False):
            return None

        mux = {'brutal': None}
        if allow_brutal:
            print("\n🚀 TCP Brutal: 按设定带宽强行发送, 适合丢包严重的线路")
            print("  ⚠️ 需要服务器安装 tcp-brutal 内核模块: https://github.com/apernet/tcp-brutal")
            if not Path("/sys/module/brutal").exists():
                print("  ⚠️ 当前未检测到 brutal 内核模块, 未安装时客户端将无法连接")
            if self.ask_yes_no("是否同时启用 TCP Brutal?", default=False):
                print("  ⚠️ 带宽请按服务器实际能力填写, 填得过高会造成拥塞")
                up = self.ask_int("服务器上行带宽 Mbps", 100, minimum=1)
                down = self.ask_int("服务器下行带宽 Mbps", 100, minimum=1)
                mux['brutal'] = {'up': up, 'down': down}
        return mux

    def mux_summary(self, mux):
        """多路复用摘要, 用于确认配置"""
        if not mux:
            return "未启用"
        if mux['brutal']:
            return f"已启用 (TCP Brutal 上行 {mux['brutal']['up']} / 下行 {mux['brutal']['down']} Mbps)"
        return "已启用"

    def mux_listener_fields(self, mux):
        """服务端 mux-option 字段"""
        if not mux:
            return {}
        option = {'padding': True}
        if mux['brutal']:
            option['brutal'] = {'enabled': True, 'up': mux['brutal']['up'], 'down': mux['brutal']['down']}
        return {'mux-option': option}

    def mux_client_fields(self, mux):
        """客户端 smux 字段(Brutal 带宽为客户端视角: 客户端上行 = 服务器下行)"""
        if not mux:
            return {}
        smux = {'enabled': True, 'protocol': 'h2mux', 'padding': True}
        if mux['brutal']:
            smux['brutal-opts'] = {'enabled': True, 'up': mux['brutal']['down'], 'down': mux['brutal']['up']}
        return {'smux': smux}

    def get_bbr_profile(self):
        """BBR 激进程度; 返回 None 表示使用默认的 standard"""
        profile = self.ask_choice("📈 BBR 激进程度 (bbr-profile):", [
            ('standard', 'standard - 标准'),
            ('conservative', 'conservative - 保守, 减少对其他流量的影响'),
            ('aggressive', 'aggressive - 激进, 丢包线路上抢带宽'),
        ], default='standard')
        return None if profile == 'standard' else profile

    # ============================= 输出与安装流程 =============================
    # dump_yaml(self, data, flow): 输出 YAML 文本
    # print_client_config(self, title, proxies, uris): 输出客户端配置(YAML / Compact / URI)
    # build_uri(self, scheme, userinfo, host, port, params, name): 拼接分享链接
    # print_firewall(self, port, transports): 输出防火墙命令
    # print_cert_info(self, sec): 输出证书位置
    # print_finish(self, sec): 输出服务管理命令、证书续期和运行状态
    # prepare_runtime(self): 检查依赖、选择部署方式、安装 mihomo
    # start_service(self, port): 按部署方式启动服务
    # run_install(self): 标准安装流程

    def dump_yaml(self, data, flow=False):
        """输出 YAML 文本; flow=True 时为单行 Compact 格式"""
        return yaml.dump(data, Dumper=_ConfigDumper, default_flow_style=flow, allow_unicode=True,
                         sort_keys=False, width=float('inf') if flow else 120)

    def print_client_config(self, title, proxies, uris=None):
        """输出客户端配置: YAML / Compact / URI 三种格式

        Args:
            proxies: 一个或多个 mihomo proxy 字典
            uris: 分享链接列表(没有标准分享格式的协议传 None)
        """
        if isinstance(proxies, dict):
            proxies = [proxies]

        print(f"📋 {title} 客户端配置:\n")
        print("---[ YAML 格式 ]---")
        print(self.dump_yaml(proxies))

        print("---[ Compact 格式 ]---")
        for proxy in proxies:
            print("- " + self.dump_yaml(proxy, flow=True).strip())
        print()

        if uris:
            print("---[ URI 格式 ]---")
            for uri in uris:
                print(uri)
            print()

    def build_uri(self, scheme, userinfo, host, port, params=None, name=''):
        """拼接分享链接: scheme://userinfo@host:port?params#name (值会做 URL 编码)"""
        query = f"?{urlencode(params, quote_via=quote, safe='')}" if params else ""
        return f"{scheme}://{userinfo}@{host}:{port}{query}#{quote(name, safe='')}"

    def print_firewall(self, port, transports=('tcp', 'udp')):
        """输出防火墙放行命令"""
        print("🎯 防火墙设置:")
        print(f"  请确保开放端口: {port} ({'/'.join(t.upper() for t in transports)})\n")
        print("  Ubuntu/Debian:")
        for t in transports:
            print(f"    sudo ufw allow {port}/{t}")
        print("\n  CentOS/RHEL:")
        for t in transports:
            print(f"    sudo firewall-cmd --permanent --add-port={port}/{t}")
        print("    sudo firewall-cmd --reload\n")

    def print_cert_info(self, sec):
        """TLS 模式下输出证书位置"""
        if not sec or sec['mode'] != 'tls':
            return
        cert_file, key_file = self.cert_paths(sec['domain'])
        print("🔒 证书信息:")
        print(f"  证书位置: {cert_file}")
        print(f"  私钥位置: {key_file}")
        if sec['use_self_signed']:
            print("  类型: 自签证书 (有效期 365 天)\n")
        else:
            print("  自动续期: 已配置(acme.sh 会自动续期)\n")

    def print_finish(self, sec=None):
        """输出服务管理命令、证书续期命令和当前运行状态"""
        print("=" * 46 + "\n")
        self.print_service_commands()

        if sec and sec['mode'] == 'tls' and not sec['use_self_signed']:
            print("🔄 证书续期:")
            print(f"  查看证书: {self.acme_sh} --info -d {sec['domain']} --ecc")
            print(f"  手动续期: {self.acme_sh} --renew -d {sec['domain']} --ecc --force\n")

        print("=" * 46 + "\n")
        print("📊 当前服务状态:")
        self.show_service_status()

    def warn_self_signed(self, sec):
        """自签证书提醒"""
        if sec and sec['mode'] == 'tls' and sec['use_self_signed']:
            print("\n⚠️ 警告: 使用自签证书需要:")
            print("   - 客户端开启跳过证书验证 'skip-cert-verify: true'")
            print("   - 或允许使用不安全的证书(AllowInsecure)")
            input("\n按回车继续...")

    def prepare_runtime(self):
        """安装前的公共步骤: 检查依赖、选择部署方式、systemd 部署时安装 mihomo"""
        self.check_dependencies()
        deployment_method = self.get_deployment_method()
        bin_arch, level = self.detect_architecture()
        # 只有直接部署才需要安装 Mihomo
        if deployment_method == 'systemd':
            self.install_mihomo(bin_arch, level)
        return deployment_method

    def start_service(self, port=None):
        """按部署方式启动(或重启) mihomo"""
        if self.deployment_method == 'systemd':
            self.create_systemd_service()
        else:
            self.create_docker_compose_file(self.cert_dir, self.protocol_name, port)
            self.start_docker_service(self.cert_dir)

    def run_install(self):
        """标准安装流程

        子类的 get_deployment_config() 返回配置字典(含 'port', 可含 'security'),
        generate_config(config) 写入 listener, print_final_info(config) 输出客户端配置
        """
        try:
            print("\n" + "=" * 46)
            print(f"🚀 开始安装 {self.protocol_name}")
            print("=" * 46)

            self.prepare_runtime()
            config = self.get_deployment_config()
            self.prepare_certificate(config.get('security'))
            self.generate_config(config)
            self.start_service(config.get('port'))
            self.print_final_info(config)

        except KeyboardInterrupt:
            print("\n\n❌ 用户取消操作")
            sys.exit(1)
        except Exception as e:
            print(f"\n❌ 安装过程出错: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)

    # ============================= 抽象方法 - 每个协议部署类必须实现 =============================
    # get_deployment_config(self): 获取部署配置 - 子类实现
    # generate_config(self, **kwargs): 生成协议配置 - 子类实现
    # print_final_info(self, **kwargs): 输出最终配置信息 - 子类实现
    # install(self): 安装协议

    @abstractmethod
    def get_deployment_config(self):
        """获取部署配置 - 子类实现"""
        pass

    @abstractmethod
    def generate_config(self, **kwargs):
        """生成协议配置 - 子类实现"""
        pass

    @abstractmethod
    def print_final_info(self, **kwargs):
        """输出最终配置信息 - 子类实现"""
        pass

    @abstractmethod
    def install(self):
        """安装协议 - 子类实现完整流程"""
        pass

    # ============================= 卸载 =============================
    def uninstall(self):
        """卸载 Mihomo 及相关文件"""
        print("\n" + "=" * 46)
        print("🗑️ 开始卸载 Mihomo")
        print("=" * 46 + "\n")

        # 检测部署方式(切换过部署方式时两种都可能存在)
        has_docker = self.compose_file.exists()
        has_systemd = self.service_file.exists() or self.mihomo_bin.exists() or not has_docker

        if has_docker:
            print("📦 检测到 Docker 部署\n")

        items = []
        if has_docker:
            items += ["Mihomo Docker 容器", "Docker Compose 配置文件", "Mihomo Docker 镜像(可选)"]
        if has_systemd:
            items += ["Mihomo 程序文件", "systemd 服务文件"]
        items += ["Mihomo 配置文件", "SSL 证书文件", "acme.sh 中的证书配置"]

        print("⚠️ 警告: 此操作将删除以下内容:")
        for i, item in enumerate(items, 1):
            print(f"  {i}. {item}")
        print()

        confirm = input("确认卸载? (yes/no): ").strip().lower()
        if confirm != 'yes':
            print("❌ 已取消卸载")
            return

        if has_docker:
            self._uninstall_docker()
        if has_systemd:
            self._uninstall_systemd()

        # 删除配置目录
        print("\n🗑 删除配置目录...")
        if self.cert_dir.exists():
            try:
                shutil.rmtree(self.cert_dir)
                print(f"✅ 配置目录已删除: {self.cert_dir}")
            except Exception as e:
                print(f"⚠️ 删除配置目录失败: {e}")
        else:
            print("⚠️ 配置目录不存在")

        # 处理 acme.sh 证书(两种部署方式都可能有)
        print("\n🗑 处理 SSL 证书...")
        if self.acme_sh.exists():
            try:
                result = subprocess.run(
                    f"{self.acme_sh} --list",
                    shell=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=10
                )

                if result.returncode == 0 and result.stdout:
                    print("  检测到以下证书:")
                    print(result.stdout)
                    remove_certs = input("\n是否删除 acme.sh 中的证书? (y/n): ").strip().lower()

                    if remove_certs in ['y', 'yes']:
                        for line in result.stdout.split('\n'):
                            if line.strip() and not line.startswith('Main'):
                                parts = line.split()
                                if len(parts) > 0:
                                    domain = parts[0]
                                    try:
                                        subprocess.run(
                                            f"{self.acme_sh} --remove -d {domain}",
                                            shell=True,
                                            stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE,
                                            timeout=10
                                        )
                                        print(f"  ✅ 已删除域名证书: {domain}")
                                    except Exception as e:
                                        print(f"  ⚠️ 删除 {domain} 证书失败: {e}")
            except Exception as e:
                print(f"⚠️ 处理证书失败: {e}")
        else:
            print("⚠️ acme.sh 未安装")

        print("\n" + "=" * 46)
        print("✅ 卸载完成!")
        print("=" * 46 + "\n")

        print("ℹ️ 说明:")
        print("  - acme.sh 本身未被删除(可能被其他应用使用)")
        print("  - 如需完全删除 acme.sh, 请运行:")
        print(f"    {self.acme_sh} --uninstall")
        if has_docker:
            print(f"    rm -rf {self.home}/.acme.sh")
            print("  - 如需清理未使用的 Docker 资源:")
            print("    docker system prune -a\n")
        else:
            print(f"    rm -rf {self.home}/.acme.sh\n")

    def _uninstall_docker(self):
        """卸载 Docker 部署: 删除容器, 可选删除镜像"""
        print("\n🐳 处理 Docker 容器...")

        print("🛑 停止容器...")
        compose = self.get_compose_command()
        try:
            if compose:
                cmd = compose + ["down"]
            else:
                cmd = ["docker", "rm", "-f", "mihomo"]
            result = subprocess.run(
                cmd,
                cwd=self.cert_dir,
                timeout=30,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            if result.returncode == 0:
                print("✅ 容器已停止并删除")
            else:
                print(f"⚠️ 停止容器失败: {result.stderr.strip()}")
        except Exception as e:
            print(f"⚠️ 停止容器失败: {e}")

        # 询问是否删除镜像
        print("\n🗑️ 处理 Docker 镜像...")
        remove_image = input("是否删除 Mihomo Docker 镜像? (y/n): ").strip().lower()

        if remove_image in ['y', 'yes']:
            try:
                # 查找 mihomo 相关镜像
                result = subprocess.run(
                    ["docker", "images", "-q", "metacubex/mihomo"],
                    capture_output=True,
                    text=True,
                    timeout=10
                )

                if result.stdout.strip():
                    subprocess.run(
                        ["docker", "rmi", "-f"] + result.stdout.strip().split('\n'),
                        timeout=30
                    )
                    print("✅ Mihomo 镜像已删除")
                else:
                    print("⚠️ 未找到 Mihomo 镜像")

            except Exception as e:
                print(f"⚠️ 删除镜像失败: {e}")

    def _uninstall_systemd(self):
        """卸载 systemd 部署: 停止服务, 删除服务文件和程序"""
        # 停止并禁用服务
        print("\n🛑 停止 Mihomo 服务...")
        try:
            sh.systemctl("stop", "mihomo", _ok_code=[0, 5])
            sh.systemctl("disable", "mihomo", _ok_code=[0, 1])
            print("✅ 服务已停止")
        except Exception as e:
            print(f"⚠️ 停止服务失败: {e}")

        # 删除 systemd 服务文件
        print("\n🗑 删除 systemd 服务文件...")
        if self.service_file.exists():
            try:
                self.service_file.unlink()
                sh.systemctl("daemon-reload")
                print("✅ 服务文件已删除")
            except Exception as e:
                print(f"⚠️ 删除服务文件失败: {e}")
        else:
            print("⚠️ 服务文件不存在")

        # 删除 Mihomo 程序
        print("\n🗑️ 删除 Mihomo 程序...")
        if self.mihomo_bin.exists():
            try:
                self.mihomo_bin.unlink()
                print("✅ Mihomo 程序已删除")
            except Exception as e:
                print(f"⚠️ 删除程序失败: {e}")
        else:
            print("⚠️ Mihomo 程序不存在")
