"""界面使用的运行环境: 路径、命令执行器, 以及界面常用的读取操作"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from ..core import deployments
from ..core.errors import ConfigError
from ..core.forms import FormContext
from ..core.profile import ServerProfile
from ..core.session import ConfigSession
from ..system import host, mihomo, service, stats
from ..system.paths import Paths
from ..system.runner import DEFAULT_RUNNER
from ..workflow import DeployWorkflow


@dataclass
class AppContext:
    """
    Attributes:
        settle_seconds: systemd 服务启动后等待的秒数
        public_ip_lookup: 获取公网 IP 的函数, 失败时返回 None
        local_ports: 返回本机已占用端口的函数
        proc: 读取运行状态的 /proc 目录
        http_request: 访问外部控制器的函数(None 时使用 system.net.http_request)
    """
    paths: Paths = field(default_factory=Paths)
    runner: object = DEFAULT_RUNNER
    settle_seconds: float = 2
    public_ip_lookup: Callable[[], Optional[str]] = host.get_public_ip
    local_ports: Callable[[], set] = host.used_ports
    proc: Path = stats.PROC
    http_request: Optional[Callable] = None
    _session: Optional[ConfigSession] = field(default=None, init=False, repr=False)

    def session(self):
        """配置模块共用的编辑草稿; 没有未应用的修改时重新读取 config.yaml(获取部署等操作写入的内容)

        Raises:
            ConfigError: config.yaml 无法解析
        """
        if self._session is None:
            self._session = ConfigSession(self.paths.config_dir)
        elif not self._session.dirty:
            self._session.reload()
        return self._session

    def deployment(self):
        """当前部署方式: 'systemd' / 'docker' / None"""
        return service.detect_deployment(self.paths)

    def listeners(self):
        """已部署的节点(DeployedListener 列表); config.yaml 无法解析时抛 ConfigError"""
        return deployments.list_listeners(self.paths.config_dir)

    def find(self, name):
        for item in self.listeners():
            if item.name == name:
                return item
        return None

    def form_context(self):
        """部署表单的校验环境; config.yaml 无法解析时抛 ConfigError"""
        profile = ServerProfile.load(self.paths.config_dir)
        used = set(self.local_ports()) | profile.used_ports()
        return FormContext(listeners=profile.listeners, deployment=self.deployment(),
                           random_port=lambda: host.random_free_port(used))

    def workflow(self, reporter):
        return DeployWorkflow(self.paths, self.runner, reporter, settle_seconds=self.settle_seconds)

    def service_info(self):
        """(部署方式, 是否运行中, mihomo 版本或镜像)"""
        method = self.deployment()
        running = service.is_running(method, self.runner) if method else False
        if method == 'docker':
            version = self.paths.mihomo_image
        else:
            version = mihomo.installed_version(self.paths, self.runner)
        return method, running, version

    def controller(self):
        """config.yaml 中外部控制器的地址和密钥, 没有设置或无法读取时返回 None"""
        from ..system.apply import controller_endpoint
        try:
            return controller_endpoint(ServerProfile.load(self.paths.config_dir).data)
        except ConfigError:
            return None
