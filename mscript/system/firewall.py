"""防火墙的系统操作: 识别正在使用的防火墙, 放行和关闭端口, 开启 ufw 或 firewalld

每次修改后重新读取状态确认生效。mihomo 的管理端口等内部端口不能放行(core.firewall.internal_ports)。
"""

from __future__ import annotations

from mscript.i18n import tr

import os
import re
from pathlib import Path

from ..core import firewall, subscription
from ..core.errors import CommandError, ConfigError, MScriptError
from ..core.firewall import ANY, FirewallInfo
from ..core.profile import ServerProfile
from .runner import DEFAULT_RUNNER

TAG = "mscript"
SSHD_CONFIG = Path("/etc/ssh/sshd_config")
ENGLISH = {'LANG': "C", 'LC_ALL': "C"}


def _run(runner, args, timeout=20, check=False):
    """执行命令, 输出固定为英文"""
    return runner.run(args, timeout=timeout, env={**os.environ, **ENGLISH}, check=check)


# ============================= 识别 =============================

def _zone(runner):
    """默认网卡所在的 firewalld 区域, 找不到时使用默认区域"""
    device = re.search(r'\bdev (\S+)', _run(runner, ["ip", "route", "show", "default"]).stdout) if runner.which("ip") else None
    zone = None
    for line in _run(runner, ["firewall-cmd", "--get-active-zones"]).stdout.splitlines():
        if line and not line.startswith((' ', '\t')):
            zone = line.split()[0]
        elif device and device.group(1) in line.partition(':')[2].split():
            return zone
    return _run(runner, ["firewall-cmd", "--get-default-zone"]).stdout.strip() or "public"


def _firewalld(runner):
    if not _run(runner, ["firewall-cmd", "--state"]).ok:
        return None
    zone = _zone(runner)
    text = _run(runner, ["firewall-cmd", f"--zone={zone}", "--list-all"]).stdout
    names = re.search(r'^\s*services:(.*)$', text, re.M)
    services = {}
    for name in names.group(1).split() if names else ():
        if name not in firewall.SERVICE_PORTS:
            found = re.search(r'^\s*ports:(.*)$', _run(runner, ["firewall-cmd", f"--info-service={name}"]).stdout, re.M)
            services[name] = found.group(1).strip() if found else ''
    info = firewall.parse_firewalld(text, services)
    info.place = zone
    return info


def detect(runner=DEFAULT_RUNNER):
    """正在起作用的防火墙; 都没有起作用时返回装了但没有开启的那个, 什么都没有时 kind 为空"""
    idle = None
    try:
        if runner.which("ufw"):
            info = firewall.parse_ufw(_run(runner, ["ufw", "status", "verbose"]).stdout)
            if info.active:
                return info
            info.rules = firewall.parse_ufw_added(_run(runner, ["ufw", "show", "added"]).stdout)
            idle = info
        if runner.which("firewall-cmd"):
            info = _firewalld(runner)
            if info:
                return info
            idle = idle or FirewallInfo('firewalld')
        if runner.which("nft"):
            info = firewall.parse_nft(_run(runner, ["nft", "-j", "list", "ruleset"]).stdout)
            if info:
                return info
        if runner.which("iptables"):
            info = firewall.parse_iptables(_run(runner, ["iptables", "-S", "INPUT"]).stdout)
            if info.blocking:
                info.permanent = bool(runner.which("netfilter-persistent"))
                return info
    except CommandError as error:
        return FirewallInfo(error=str(error))
    return idle or FirewallInfo()


def ssh_ports(config=SSHD_CONFIG, environ=os.environ):
    """SSH 使用的端口: 当前连接用的、sshd 的设置; 都找不到时为 22"""
    found = []
    connection = environ.get('SSH_CONNECTION', '').split()
    if len(connection) == 4 and connection[3].isdigit():
        found.append(int(connection[3]))
    files = [config, *sorted(config.parent.glob("sshd_config.d/*.conf"))]
    for file in files:
        try:
            text = file.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        found += [int(port) for port in re.findall(r'^\s*Port\s+(\d+)', text, re.M | re.I)]
    return list(dict.fromkeys(port for port in found if firewall.FIRST <= port <= firewall.LAST)) or [22]


def read(paths, nodes, runner=DEFAULT_RUNNER, info=None):
    """防火墙的状态和需要放行的端口

    Args:
        nodes: 节点(deployments.DeployedListener)
        info: detect() 的结果, 不给出时重新识别
    """
    try:
        server = subscription.load(subscription.config_path(paths.config_dir)).server
    except ConfigError:
        server = None
    try:
        config = ServerProfile.load(paths.config_dir).data
    except ConfigError:
        config = {}
    return firewall.judge(info or detect(runner), firewall.needs(nodes, server, ssh_ports()), firewall.internal_ports(config))


# ============================= 放行和关闭 =============================

def _protos(proto):
    return ('tcp', 'udp') if proto == ANY else (proto,)


def _save(info, runner):
    """iptables 的规则写入磁盘, 重启后仍然有效"""
    if info.kind == 'iptables' and info.permanent:
        _run(runner, ["netfilter-persistent", "save"], timeout=60)


def _change(info, low, high, proto, note, runner, allow):
    """执行放行或撤销的命令"""
    span = str(low) if low == high else f"{low}-{high}"
    colon = span.replace('-', ':')
    if info.kind == 'ufw':
        spec = colon if proto == ANY else f"{colon}/{proto}"
        if ':' in colon and proto == ANY:
            for item in _protos(proto):
                _change(info, low, high, item, note, runner, allow)
            return
        args = ["ufw", "allow", spec, "comment", f"{TAG} {note}".strip()] if allow else ["ufw", "delete", "allow", spec]
        _run(runner, args, check=True)
        return
    for item in _protos(proto):
        if info.kind == 'firewalld':
            action = "--add-port" if allow else "--remove-port"
            # 立即生效和写入设置分开执行, 不重新加载(重新加载会断开已有的连接)
            _run(runner, ["firewall-cmd", f"--zone={info.place}", f"{action}={span}/{item}"], check=True)
            _run(runner, ["firewall-cmd", "--permanent", f"--zone={info.place}", f"{action}={span}/{item}"], check=True)
        elif info.kind == 'nftables':
            family, table, chain = info.place
            if allow:
                _run(runner, ["nft", "insert", "rule", family, table, chain, item, "dport", span, "accept", "comment", f'"{TAG}"'], check=True)
            else:
                _delete_nft(info, low, high, item, runner)
        elif info.kind == 'iptables':
            for command in ("iptables", "ip6tables"):
                if not runner.which(command):
                    continue
                rule = ["-p", item, "--dport", colon, "-m", "comment", "--comment", TAG, "-j", "ACCEPT"]
                _run(runner, [command, "-I", "INPUT", "1", *rule] if allow else [command, "-D", "INPUT", *rule], check=command == "iptables")
    _save(info, runner)


def _delete_nft(info, low, high, proto, runner):
    """按编号删除放行这段端口的规则"""
    import json
    family, table, chain = info.place
    text = _run(runner, ["nft", "-j", "-a", "list", "chain", family, table, chain]).stdout
    for item in json.loads(text or '{}').get('nftables') or []:
        entry = item.get('rule') or {}
        rules, _, verdict = firewall._nft_rule(entry)
        if verdict and any((rule.low, rule.high) == (low, high) and rule.proto in (ANY, proto) and not rule.source for rule in rules):
            _run(runner, ["nft", "delete", "rule", family, table, chain, "handle", str(entry.get('handle'))], check=True)


def allow(paths, ports, runner=DEFAULT_RUNNER, info=None):
    """放行端口, 返回修改后的 FirewallInfo

    Args:
        ports: [(起始, 结束, 协议 'tcp' / 'udp' / 'any', 备注)]
    Raises:
        MScriptError: 其中有不能放行的内部端口, 没有可以管理的防火墙, 或修改后仍然没有放行
        CommandError
    """
    try:
        internal = firewall.internal_ports(ServerProfile.load(paths.config_dir).data)
    except ConfigError as e:
        raise MScriptError(tr('读不出 config.yaml, 不能确认哪些是内部端口, 所以没有修改防火墙: {e}').format(e=e)) from e
    for low, high, _, _ in ports:
        reason = firewall.refusal(low, high, internal)
        if reason:
            raise MScriptError(reason)
    info = info or detect(runner)
    if not info.active:
        raise MScriptError(tr('防火墙没有开启, 端口本来就能访问, 不需要放行'))
    for low, high, proto, note in ports:
        if all(info.state(low, item, high) == firewall.OPEN for item in _protos(proto)):
            continue
        _change(info, low, high, proto, note, runner, True)
    after = detect(runner)
    failed = [f"{low}/{item.upper()}" for low, high, proto, _ in ports for item in _protos(proto) if after.state(low, item, high) != firewall.OPEN]
    if failed:
        raise MScriptError(tr('命令执行了, 但 {ports} 仍然没有放行。可能前面有一条拦截它的规则').format(ports=", ".join(failed)))
    return after


def close(rule, runner=DEFAULT_RUNNER, info=None, keep=()):
    """撤销一条放行规则, 返回修改后的 FirewallInfo

    Args:
        keep: SSH 的端口, 覆盖到它们的规则不能撤销
    Raises:
        MScriptError
        CommandError
    """
    info = info or detect(runner)
    if any(rule.covers(port, 'tcp') for port in keep):
        raise MScriptError(tr('{port} 是 SSH 用的端口, 关掉后你就连不上这台服务器了').format(port=rule.ports))
    if rule.everything:
        raise MScriptError(tr('这条规则放行了所有端口, 请用命令行修改'))
    if rule.source and info.kind != 'ufw':
        raise MScriptError(tr('这条规则只对 {source} 放行, 请用命令行修改').format(source=rule.source))
    if info.kind == 'ufw' and rule.service:
        _run(runner, ["ufw", "delete", "allow", rule.service], check=True)
    elif info.kind == 'ufw' and rule.source:
        for item in _protos(rule.proto):
            _run(runner, ["ufw", "delete", "allow", "from", rule.source, "to", "any", "port", rule.ports.replace('-', ':'), "proto", item],
                 check=True)
    elif rule.service:
        _run(runner, ["firewall-cmd", f"--zone={info.place}", f"--remove-service={rule.service}"], check=True)
        _run(runner, ["firewall-cmd", "--permanent", f"--zone={info.place}", f"--remove-service={rule.service}"], check=True)
    elif info.kind == 'iptables' and rule.note != TAG:
        _delete_iptables(rule, runner)
        _save(info, runner)
    else:
        _change(info, rule.low, rule.high, rule.proto, '', runner, False)
    return detect(runner)


def _delete_iptables(rule, runner):
    """删除不是 MScript 添加的规则: 按原文找到它, 把 -A 换成 -D 执行"""
    import shlex
    for line in _run(runner, ["iptables", "-S", "INPUT"]).stdout.splitlines():
        found = firewall.parse_iptables(line).rules
        if len(found) == 1 and found[0] == rule:
            _run(runner, ["iptables", "-D", *shlex.split(line)[1:]], check=True)
            return
    raise MScriptError(tr('这条规则同时管着好几个端口, 请用命令行修改'))


# ============================= 开启和关闭防火墙 =============================

def enable(paths, nodes, runner=DEFAULT_RUNNER, info=None):
    """开启已经安装的 ufw 或 firewalld: 先放行 SSH 和正在使用的端口, 再开启

    Raises:
        MScriptError
        CommandError
    """
    info = info or detect(runner)
    if info.active or info.kind not in ('ufw', 'firewalld'):
        raise MScriptError(tr('没有可以开启的防火墙'))
    state = read(paths, nodes, runner, info)
    wanted = [item.need for item in state.ports]
    if not any(need.purpose == 'ssh' for need in wanted):
        raise MScriptError(tr('不知道 SSH 用的是哪个端口, 为了不把你锁在外面, 没有开启防火墙'))
    if info.kind == 'ufw':
        for need in wanted:
            _run(runner, ["ufw", "allow", f"{need.span.replace('-', ':')}/{need.proto}", "comment", f"{TAG} {need.name or need.purpose}"], check=True)
        _run(runner, ["ufw", "default", "deny", "incoming"], check=True)
        _run(runner, ["ufw", "--force", "enable"], timeout=60, check=True)
    else:
        for need in wanted:
            _run(runner, ["firewall-offline-cmd", f"--add-port={need.span}/{need.proto}"], timeout=60)
        _run(runner, ["systemctl", "enable", "--now", "firewalld"], timeout=60, check=True)
    after = detect(runner)
    if not after.active:
        raise MScriptError(tr('防火墙没有开启成功'))
    return after


def disable(runner=DEFAULT_RUNNER, info=None):
    """停用 ufw 或 firewalld

    Raises:
        MScriptError
        CommandError
    """
    info = info or detect(runner)
    if info.kind == 'ufw':
        _run(runner, ["ufw", "disable"], timeout=60, check=True)
    elif info.kind == 'firewalld':
        _run(runner, ["systemctl", "disable", "--now", "firewalld"], timeout=60, check=True)
    else:
        raise MScriptError(tr('这个防火墙不能在这里停用'))
    return detect(runner)
