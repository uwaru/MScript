"""部署完成后给用户的提示文本: 防火墙命令、服务管理命令、证书续期命令"""

from __future__ import annotations


def firewall_commands(port, transports=('tcp', 'udp')):
    """放行端口的命令: {'Ubuntu/Debian': [...], 'CentOS/RHEL': [...]}"""
    return {
        'Ubuntu/Debian': [f"sudo ufw allow {port}/{t}" for t in transports],
        'CentOS/RHEL': [f"sudo firewall-cmd --permanent --add-port={port}/{t}" for t in transports]
                       + ["sudo firewall-cmd --reload"],
    }


def service_commands(method):
    """服务管理命令: [(说明, 命令), ...]"""
    if method == 'docker':
        return [
            ("查看状态", "docker ps -a --filter name=mihomo"),
            ("重启服务", "docker restart mihomo"),
            ("查看日志", "docker logs -f mihomo"),
            ("停止服务", "docker stop mihomo"),
        ]
    return [
        ("查看状态", "systemctl status mihomo"),
        ("重启服务", "systemctl restart mihomo"),
        ("查看日志", "journalctl -u mihomo -f"),
        ("停止服务", "systemctl stop mihomo"),
    ]


def cert_renew_commands(acme_sh, domain):
    """acme.sh 正式证书的查看/手动续期命令"""
    return [
        ("查看证书", f"{acme_sh} --info -d {domain} --ecc"),
        ("手动续期", f"{acme_sh} --renew -d {domain} --ecc --force"),
    ]
