"""界面使用的运行环境: 路径、命令执行器, 以及界面常用的读取操作"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from ..core import deployments
from ..core.errors import ConfigError
from ..core.firewall import FirewallState
from ..core.forms import FormContext
from ..core.profile import ServerProfile
from ..core.session import ConfigSession
from ..system import host, mihomo, service, stats
from ..system.paths import Paths
from ..system.runner import DEFAULT_RUNNER
from ..workflow import DeployWorkflow
from .checks import Probe


def changed_lines(session):
    """草稿与文件的差异: (新增行数, 删除行数)"""
    rows = session.diff().splitlines()
    return (sum(row.startswith('+') and not row.startswith('+++') for row in rows),
            sum(row.startswith('-') and not row.startswith('---') for row in rows))


@dataclass
class AppContext:
    """
    Attributes:
        settle_seconds: systemd 服务启动后等待的秒数
        public_ip_lookup: 获取公网 IP 的函数, 失败时返回 None
        lan_address: 获取局域网地址的函数, 没有时返回 None
        local_ports: 返回本机已占用端口的函数
        proc: 读取运行状态的 /proc 目录
        http_request: 访问外部控制器的函数(None 时使用 system.net.http_request)
        probe: 填表时查询域名和访问网站的检查(checks.Probe), None 时不检查
    """
    scope = 'server'

    paths: Paths = field(default_factory=Paths)
    runner: object = DEFAULT_RUNNER
    settle_seconds: float = 2
    public_ip_lookup: Callable[[], Optional[str]] = host.get_public_ip
    lan_address: Callable[[], Optional[str]] = host.lan_address
    local_ports: Callable[[], set] = host.used_ports
    proc: Path = stats.PROC
    http_request: Optional[Callable] = None
    probe: Optional[Probe] = field(default_factory=Probe)
    firewall: FirewallState = field(default_factory=FirewallState, init=False, repr=False)      # 最近一次检查的结果
    _session: Optional[ConfigSession] = field(default=None, init=False, repr=False)
    _endpoint: Optional[tuple] = field(default=None, init=False, repr=False)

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

    def draft_count(self):
        """草稿中未应用修改的 (新增行数, 删除行数); 没有未应用的修改时返回 None"""
        return changed_lines(self._session) if self._session is not None and self._session.dirty else None

    def saved_hint(self):
        """修改保存到草稿后的提示"""
        return tr('已保存到草稿, 在「配置模块」中按 a 应用修改')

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
        """config.yaml 中外部控制器的地址和密钥, 没有设置或无法读取时返回 None; 文件没有变化时使用上次的结果"""
        from ..system.apply import controller_endpoint
        try:
            info = self.paths.config_file.stat()
            stamp = (info.st_mtime_ns, info.st_size)
        except OSError:
            stamp = None
        if self._endpoint is None or self._endpoint[0] != stamp:
            try:
                endpoint = controller_endpoint(ServerProfile.load(self.paths.config_dir).data)
            except ConfigError:
                endpoint = None
            self._endpoint = (stamp, endpoint)
        return self._endpoint[1]
