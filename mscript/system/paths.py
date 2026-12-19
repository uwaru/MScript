"""MScript 用到的系统路径"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


def _default_acme_home():
    return Path.home() / ".acme.sh"


@dataclass(frozen=True)
class Paths:
    """所有路径集中在这里, 测试或 --dry-run 时可以整体换到一个临时目录(见 under)"""

    config_dir: Path = Path("/root/.config/mihomo")              # mihomo 工作目录(-d)
    service_file: Path = Path("/etc/systemd/system/mihomo.service")
    mihomo_bin: Path = Path("/usr/local/bin/mihomo")
    acme_home: Path = field(default_factory=_default_acme_home)
    mihomo_image: str = "metacubex/mihomo:latest"
    ui_file: Path = Path("/root/.config/mscript/ui.yaml")         # 界面偏好(主题)
    sub_service_file: Path = Path("/etc/systemd/system/mscript-sub.service")   # 订阅服务器

    @classmethod
    def under(cls, root):
        """把所有路径放到 root 下(开发预览、测试用)"""
        root = Path(root)
        return cls(
            config_dir=root / "root" / ".config" / "mihomo",
            service_file=root / "etc" / "systemd" / "system" / "mihomo.service",
            mihomo_bin=root / "usr" / "local" / "bin" / "mihomo",
            acme_home=root / "root" / ".acme.sh",
            ui_file=root / "root" / ".config" / "mscript" / "ui.yaml",
            sub_service_file=root / "etc" / "systemd" / "system" / "mscript-sub.service",
        )

    @property
    def config_file(self):
        return self.config_dir / "config.yaml"

    @property
    def compose_file(self):
        return self.config_dir / "docker-compose.yml"

    @property
    def certs_dir(self):
        return self.config_dir / "certs"

    @property
    def acme_sh(self):
        return self.acme_home / "acme.sh"

    def cert_paths(self, domain):
        """某个域名的证书和私钥: 按域名分开存放在 certs/ 下"""
        return self.certs_dir / f"{domain}.crt", self.certs_dir / f"{domain}.key"
