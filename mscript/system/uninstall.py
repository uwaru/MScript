"""卸载 mihomo 及相关文件

先用 plan() 生成卸载计划给用户确认, 确认后再 execute()。
acme.sh 中的证书只移除调用方指定的域名; plan() 列出其中属于 MScript 的域名(certs/ 下有证书文件)。
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field

from ..core.errors import CommandError
from . import certs
from .deploy import compose_command
from .report import NULL_REPORTER
from .runner import DEFAULT_RUNNER


@dataclass
class UninstallPlan:
    has_docker: bool
    has_systemd: bool
    items: list = field(default_factory=list)          # 将被删除的内容(展示给用户)
    acme_domains: list = field(default_factory=list)   # acme.sh 管理的全部证书域名
    mscript_domains: list = field(default_factory=list)  # 其中属于 MScript 的域名(建议删除)


def plan(paths, runner=DEFAULT_RUNNER):
    """检测部署方式(切换过部署方式时两种都可能存在), 列出将被删除的内容"""
    has_docker = paths.compose_file.exists()
    has_systemd = paths.service_file.exists() or paths.mihomo_bin.exists() or not has_docker

    items = []
    if has_docker:
        items += ["Mihomo Docker 容器", "Docker Compose 配置文件", "Mihomo Docker 镜像(可选)"]
    if has_systemd:
        items += ["Mihomo 程序文件", "systemd 服务文件"]
    if paths.sub_service_file.exists():
        items += ["订阅服务器(mscript-sub 服务)"]
    items += ["Mihomo 配置文件(含订阅配置和导出的客户端配置)", "SSL 证书文件", "acme.sh 中的证书配置(可选)"]

    acme_domains = certs.list_acme_domains(paths, runner)
    own = set(certs.mscript_cert_domains(paths))
    return UninstallPlan(has_docker, has_systemd, items, acme_domains,
                         [domain for domain in acme_domains if domain in own])


def execute(uninstall_plan, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, remove_image=False,
            remove_cert_domains=()):
    """执行卸载

    Args:
        remove_image: 是否删除 mihomo Docker 镜像
        remove_cert_domains: 要从 acme.sh 中移除的证书域名
    """
    if uninstall_plan.has_docker:
        _uninstall_docker(paths, runner, reporter, remove_image)
    if uninstall_plan.has_systemd:
        _uninstall_systemd(paths, runner, reporter)
    if paths.sub_service_file.exists():
        reporter.step("删除订阅服务器")
        from .subscription import remove_service
        remove_service(paths, runner, reporter)

    reporter.step("删除配置目录")
    if paths.config_dir.exists():
        try:
            shutil.rmtree(paths.config_dir)
            reporter.success(f"配置目录已删除: {paths.config_dir}")
        except OSError as e:
            reporter.warn(f"删除配置目录失败: {e}")
    else:
        reporter.warn("配置目录不存在")

    for domain in remove_cert_domains:
        if certs.remove_acme_domain(domain, paths, runner):
            reporter.success(f"已从 acme.sh 移除证书: {domain}")
        else:
            reporter.warn(f"从 acme.sh 移除 {domain} 失败")


def _uninstall_docker(paths, runner, reporter, remove_image):
    reporter.step("删除 Docker 容器")
    compose = compose_command(runner)
    cmd = compose + ["down"] if compose else ["docker", "rm", "-f", "mihomo"]
    try:
        result = runner.run(cmd, cwd=str(paths.config_dir) if paths.config_dir.exists() else None, timeout=30)
        if result.ok:
            reporter.success("容器已停止并删除")
        else:
            reporter.warn(f"停止容器失败: {result.stderr.strip()}")
    except CommandError as e:
        reporter.warn(f"停止容器失败: {e}")

    if not remove_image:
        return
    try:
        images = runner.run(["docker", "images", "-q", "metacubex/mihomo"], timeout=10).stdout.split()
        if images:
            runner.run(["docker", "rmi", "-f", *images], timeout=30)
            reporter.success("Mihomo 镜像已删除")
        else:
            reporter.warn("未找到 Mihomo 镜像")
    except CommandError as e:
        reporter.warn(f"删除镜像失败: {e}")


def _uninstall_systemd(paths, runner, reporter):
    reporter.step("停止并删除 systemd 服务")
    for cmd in (["systemctl", "stop", "mihomo"], ["systemctl", "disable", "mihomo"]):
        try:
            runner.run(cmd, timeout=60)
        except CommandError as e:
            reporter.warn(f"{' '.join(cmd)} 失败: {e}")

    if paths.service_file.exists():
        try:
            paths.service_file.unlink()
            runner.run(["systemctl", "daemon-reload"])
            reporter.success("服务文件已删除")
        except (OSError, CommandError) as e:
            reporter.warn(f"删除服务文件失败: {e}")

    if paths.mihomo_bin.exists():
        try:
            paths.mihomo_bin.unlink()
            reporter.success("Mihomo 程序已删除")
        except OSError as e:
            reporter.warn(f"删除程序失败: {e}")
