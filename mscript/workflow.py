"""部署流程: 把表单取值变成运行中的节点

分两步执行, 界面层在两步之间展示摘要并让用户确认:
    workflow = DeployWorkflow(paths, runner, reporter)
    if workflow.needs_docker_install(method):
        workflow.install_docker()
    prepared = workflow.prepare(protocol, values)   # 检查依赖、安装 mihomo、生成密钥、组装并校验选项
    result = workflow.deploy(prepared, public_ip)    # 证书 → 写入 config.yaml 和状态文件 → 启动服务
"""

from __future__ import annotations

from mscript.i18n import tr

from dataclasses import dataclass, field
from pathlib import Path

from .core import deployments, nodes, security
from .core.errors import ConfigError, KeygenError
from .core.profile import ServerProfile
from .system import apply, certs, deploy, host, mihomo, service
from .system.report import NULL_REPORTER
from .system.runner import DEFAULT_RUNNER

BRUTAL_MODULE = Path("/sys/module/brutal")


def is_kept(request, kept):
    """编辑节点时不需要重新生成的密钥; ECH 换了外层域名时要重新生成"""
    return request[0] in kept and (request[0] != 'ech' or kept.get('ech_name') == request[1])


@dataclass
class Prepared:
    """第一步的结果: 已生成密钥、已校验的选项"""
    protocol: object
    method: str
    options: dict
    warnings: list = field(default_factory=list)
    previous: dict = None      # 编辑节点时原来的选项

    @property
    def name(self):
        return self.protocol.name_of(self.options)

    @property
    def summary(self):
        return self.protocol.summary(self.options)


class DeployWorkflow:
    def __init__(self, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, settle_seconds=2,
                 brutal_module=BRUTAL_MODULE):
        self.paths = paths
        self.runner = runner
        self.reporter = reporter
        self.settle_seconds = settle_seconds
        self.brutal_module = Path(brutal_module)

    # ============================= Docker =============================

    def needs_docker_install(self, method):
        return method == 'docker' and not deploy.docker_available(self.runner)

    def install_docker(self):
        deploy.install_docker(self.runner, self.reporter)

    # ============================= 第一步 =============================

    def prepare(self, protocol, values, previous=None, fields=None):
        """检查依赖、(systemd 部署时)安装 mihomo、生成密钥、组装选项

        Args:
            values: 表单中显示的字段的取值
            previous: 编辑已部署的节点时原来的选项, 没有改动的密钥继续使用
            fields: 编辑表单的字段(nodes.edit_fields)
        Raises:
            MScriptError: 缺少依赖、下载失败、密钥生成失败、选项不合法(ValidationError)
        """
        method = values.get('method') or 'systemd'
        self.reporter.step(tr('检查运行环境'))
        deploy.prepare_runtime(method, self.paths, self.runner, self.reporter)
        requests = protocol.key_requests(values)
        if previous is None:
            keys, warnings = self.generate_keys(requests)
            options = protocol.options_from_form(values, keys)
        else:
            kept = protocol.kept_keys(previous)
            keys, warnings = self.generate_keys([request for request in requests if not is_kept(request, kept)])
            options = nodes.edited_options(protocol, previous, fields, values, {**kept, **keys})
        if previous is None or options.get('security') != previous.get('security') or options.get('mux') != previous.get('mux'):
            warnings += self.option_warnings(options)
        self.reporter.success(tr('配置已生成, 等待确认'))
        return Prepared(protocol, method, options, warnings, previous)

    def generate_keys(self, requests):
        """按 key_requests 生成密钥, 返回 (密钥字典, 警告列表)

        ECH 和 Sudoku 密钥对生成失败时不中断: 分别改为不启用 ECH、使用 UUID 共享密钥。
        """
        keys, warnings = {}, []
        if requests:
            self.reporter.step(tr('生成密钥'))
        kwargs = {'paths': self.paths, 'runner': self.runner, 'reporter': self.reporter}
        for request in requests:
            kind = request[0]
            if kind == 'reality':
                keys[kind] = mihomo.reality_keypair(**kwargs)
            elif kind == 'ech':
                try:
                    keys[kind] = mihomo.ech_keypair(request[1], **kwargs)
                except KeygenError as e:
                    keys[kind] = None
                    warnings.append(tr('ECH 密钥生成失败, 将不启用 ECH: {e}').format(e=e))
            elif kind == 'vless-x25519':
                keys[kind] = mihomo.vless_x25519(**kwargs)
            elif kind == 'vless-mlkem768':
                keys[kind] = mihomo.vless_mlkem768(**kwargs)
            elif kind == 'sudoku':
                try:
                    keys[kind] = mihomo.sudoku_keypair(**kwargs)
                except KeygenError as e:
                    keys[kind] = None
                    warnings.append(tr('Sudoku 密钥对生成失败, 改用 UUID 共享密钥: {e}').format(e=e))
            else:
                raise ValueError(tr('未知的密钥类型: {kind}').format(kind=kind))
            self.reporter.info(tr('已生成 {kind} 密钥').format(kind=kind))
        return keys, warnings

    def option_warnings(self, options):
        """部署前需要用户知道的事项"""
        warnings = []
        sec = options.get('security')
        if sec and sec['mode'] == 'tls':
            if sec['use_self_signed']:
                warnings.append(security.self_signed_warning(sec))
            else:
                warnings.append(tr('申请证书前请确认: 域名 {v0} 已解析到本机 IP, 防火墙已开放 80 端口; 申请期间会临时停止 mihomo').format(v0=sec['domain']))
        mux = options.get('mux')
        if mux and mux.get('brutal') and not self.brutal_module.exists():
            warnings.append(tr('未检测到 brutal 内核模块, 未安装 tcp-brutal 时客户端将无法连接'))
        return warnings

    # ============================= 第二步 =============================

    def public_ip(self):
        return host.get_public_ip()

    def deploy(self, prepared, public_ip):
        """申请/生成证书, 写入配置, 启动服务

        Returns:
            ApplyResult
        """
        sec = prepared.options.get('security')
        if not self.has_certificate(prepared):
            certs.prepare_certificate(sec, self.paths, self.runner, self.reporter)
        if prepared.previous is not None:
            self.check_listener(nodes.build_listener(prepared.protocol, prepared.options))

        self.reporter.step(tr('写入配置'))
        result = deployments.apply_listener(self.paths.config_dir, prepared.protocol, prepared.options, public_ip)
        action = tr('新增') if result.action == 'added' else tr('替换')
        self.reporter.success(f"{action} listener {result.listener['name']}")
        if result.backup:
            self.reporter.info(tr('原配置已备份到 {backup}').format(backup=result.backup))
        if result.warning:
            self.reporter.warn(result.warning)

        self.reporter.step(tr('启动服务'))
        deploy.start_service(prepared.method, self.paths, self.runner, self.reporter,
                             settle_seconds=self.settle_seconds)
        return result

    def has_certificate(self, prepared):
        """编辑节点时没有改证书设置, 证书文件也还在"""
        sec = prepared.options.get('security') or {}
        return (prepared.previous is not None and sec.get('mode') == 'tls' and sec == prepared.previous.get('security')
                and all(path.exists() for path in self.paths.cert_paths(sec['domain'])))

    def check_listener(self, listener):
        """写入之前用 mihomo -t 检查修改后的配置; 有错误时抛 ConfigError, 原来的配置不变"""
        self.reporter.step(tr('检查有没有写错'))
        profile = ServerProfile.load(self.paths.config_dir)
        profile.upsert_listener(listener)
        result = apply.check_text(profile.dumps(), self.paths, self.runner)
        if result.ok is False:
            raise ConfigError(tr('mihomo 不接受这些设置, 没有写入: {output}').format(output=result.output))

    # ============================= 删除 =============================

    def remove_node(self, name):
        """删除节点并重启服务

        Returns:
            tuple: (是否删除, 重启结果: True/False, 未部署时为 None)
        """
        removed = deployments.remove_listener(self.paths.config_dir, name)
        method = service.detect_deployment(self.paths)
        restarted = service.restart(method, self.runner) if removed and method else None
        return removed, restarted
