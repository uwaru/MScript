"""部署 mihomo: systemd 服务或 Docker 容器(二选一, 切换时自动移除另一种)"""

from __future__ import annotations

from mscript.i18n import tr

import tempfile
import time
from pathlib import Path

from ..core import yamlio
from ..core.errors import CommandError, MScriptError
from . import host, mihomo, net
from .report import NULL_REPORTER
from .runner import DEFAULT_RUNNER

DOCKER_INSTALL_URL = "https://get.docker.com"

SYSTEMD_UNIT = """[Unit]
Description=Mihomo Service
After=network.target

[Service]
Type=simple
WorkingDirectory={config_dir}
ExecStart={mihomo_bin} -d {config_dir}
Restart=on-failure
RestartSec=3
User=root
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
AmbientCapabilities=CAP_NET_BIND_SERVICE
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
"""


# ============================= 运行前准备 =============================

def prepare_runtime(method, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """安装前的公共步骤: 检查依赖命令, systemd 部署时安装 mihomo

    Raises:
        MScriptError: 缺少依赖命令
        UnsupportedArchError / DownloadError
    """
    missing = host.missing_commands(runner=runner)
    if missing:
        raise MScriptError(tr('缺少必要的依赖命令: {v0}, 请先运行 bash install_dependencies.sh').format(v0=', '.join(missing)))
    bin_arch, level = host.detect_architecture()
    reporter.info(tr('CPU 架构: {bin_arch}, 指令集等级: {level}').format(bin_arch=bin_arch, level=level))
    if method == 'systemd':
        mihomo.install_binary(paths, bin_arch, level, runner=runner, reporter=reporter)


def start_service(method, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, settle_seconds=2):
    """按部署方式启动(或重启) mihomo, 让新配置生效"""
    if method == 'systemd':
        install_systemd_service(paths, runner, reporter, settle_seconds=settle_seconds)
    elif method == 'docker':
        write_compose_file(paths)
        start_docker_service(paths, runner, reporter)
    else:
        raise MScriptError(tr('未知的部署方式: {method}').format(method=method))


# ============================= systemd =============================

def systemd_unit_text(paths):
    return SYSTEMD_UNIT.format(config_dir=paths.config_dir, mihomo_bin=paths.mihomo_bin)


def install_systemd_service(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, settle_seconds=2,
                            sleep=time.sleep):
    """写入 systemd 服务并(重新)启动; 用 restart 而不是 enable --now, 服务已在运行时也能加载新配置"""
    remove_docker_deployment(paths, runner, reporter)

    paths.service_file.parent.mkdir(parents=True, exist_ok=True)
    paths.service_file.write_text(systemd_unit_text(paths), encoding='utf-8')
    runner.run(["systemctl", "daemon-reload"], check=True)
    runner.run(["systemctl", "enable", "mihomo.service"], check=True)
    runner.run(["systemctl", "restart", "mihomo.service"], check=True, timeout=120)
    reporter.success(tr('mihomo 服务已启动'))
    if settle_seconds:
        sleep(settle_seconds)


def remove_systemd_service(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """停用并删除 systemd 服务(切换到 Docker 部署时调用, 避免两者占用同一端口); 存在服务文件时返回 True"""
    if not paths.service_file.exists():
        return False
    reporter.info(tr('检测到 systemd 部署, 停用 mihomo 服务...'))
    try:
        runner.run(["systemctl", "disable", "--now", "mihomo"])
    except CommandError as e:
        reporter.warn(tr('停用 systemd 服务失败: {e}').format(e=e))
    paths.service_file.unlink()
    try:
        runner.run(["systemctl", "daemon-reload"])
    except CommandError:
        pass
    return True


# ============================= Docker =============================

def compose_config(paths):
    """docker-compose.yml 的内容(字典)

    挂载整个证书目录: 各协议的证书都在里面, 之后新增的证书和续期后的证书也能直接看到。
    """
    config_dir = Path(paths.config_dir).resolve()
    certs_dir = config_dir / "certs"
    config = {
        "services": {
            "mihomo": {
                "container_name": "mihomo",
                "image": paths.mihomo_image,
                "restart": "unless-stopped",
                "environment": ["TZ=Asia/Shanghai"],
                "volumes": [
                    f"{config_dir}/config.yaml:/root/.config/mihomo/config.yaml:ro",
                    f"{certs_dir}:/root/.config/mihomo/certs:ro"
                ],
                "network_mode": "host"
            }
        }
    }
    # 工作目录下存在 server.crt/server.key 时一并挂载
    server_cert, server_key = config_dir / "server.crt", config_dir / "server.key"
    if server_cert.exists() and server_key.exists():
        config["services"]["mihomo"]["volumes"].extend([
            f"{server_cert}:/root/.config/mihomo/server.crt:ro",
            f"{server_key}:/root/.config/mihomo/server.key:ro"
        ])
    return config


def write_compose_file(paths):
    """生成 docker-compose.yml, 返回写入的文本"""
    paths.certs_dir.mkdir(parents=True, exist_ok=True)
    text = yamlio.dumps(yamlio.to_yaml_data(compose_config(paths)), yamlio.make_yaml(ignore_aliases=True))
    yamlio.write_text_atomic(paths.compose_file, text)
    return text


def compose_command(runner=DEFAULT_RUNNER):
    """可用的 Compose 命令: 优先 docker compose (插件), 其次 docker-compose (独立命令), 都没有返回 None"""
    try:
        if runner.run(["docker", "compose", "version"], timeout=5).ok:
            return ["docker", "compose"]
    except CommandError:
        pass
    if runner.which("docker-compose"):
        return ["docker-compose"]
    return None


def docker_available(runner=DEFAULT_RUNNER):
    """Docker 和 Docker Compose 是否都已安装"""
    return bool(runner.which("docker")) and compose_command(runner) is not None


def start_docker_service(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """启动(重建)容器; --force-recreate 让新配置立即生效"""
    remove_systemd_service(paths, runner, reporter)
    compose = compose_command(runner)
    if not compose:
        raise CommandError(tr('未找到 docker compose 或 docker-compose'))
    result = runner.run(compose + ["up", "-d", "--force-recreate"], cwd=str(paths.config_dir), timeout=300)
    if not result.ok:
        raise CommandError(tr('Docker compose 启动失败: {v0}').format(v0=result.stderr.strip()), result.args, result.returncode,
                           result.output)
    reporter.success(tr('Docker 容器已启动'))


def remove_docker_deployment(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """移除 Docker 部署(切换到 systemd 部署时调用, 避免两者占用同一端口); 存在 compose 文件时返回 True"""
    if not paths.compose_file.exists():
        return False
    reporter.info(tr('检测到 Docker 部署, 移除 mihomo 容器...'))
    compose = compose_command(runner)
    try:
        if compose:
            runner.run(compose + ["down"], cwd=str(paths.config_dir), timeout=60)
        else:
            runner.run(["docker", "rm", "-f", "mihomo"], timeout=60)
    except CommandError as e:
        reporter.warn(tr('移除容器失败: {e}').format(e=e))
    paths.compose_file.unlink()
    return True


def install_docker(runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, downloader=None):
    """用官方脚本安装 Docker 和 Docker Compose 插件"""
    downloader = downloader or net.download
    reporter.step(tr('安装 Docker'))
    with tempfile.TemporaryDirectory(prefix="mscript-") as tmp:
        script = Path(tmp) / "get-docker.sh"
        reporter.info(tr('下载 Docker 安装脚本...'))
        downloader(DOCKER_INSTALL_URL, script, timeout=60)
        reporter.info(tr('执行安装(可能需要几分钟)...'))
        runner.run(["sh", str(script)], timeout=600, check=True)
    runner.run(["systemctl", "start", "docker"], check=True)
    runner.run(["systemctl", "enable", "docker"], check=True)
    reporter.success(tr('Docker 安装完成'))
