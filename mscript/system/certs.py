"""证书: acme.sh 申请 Let's Encrypt 正式证书, 或 openssl 生成自签证书"""

from __future__ import annotations

from mscript.i18n import tr

import ipaddress

from ..core.errors import CommandError, MScriptError
from . import net, service
from .report import NULL_REPORTER
from .runner import DEFAULT_RUNNER

ACME_INSTALL_URL = "https://get.acme.sh"
# acme.sh 续期后重启 mihomo 加载新证书: 服务文件没有 ExecReload, 不能用 reload;
# systemd 部署时 restart 服务, Docker 部署时(没有服务文件) restart 容器
RELOAD_CMD = "systemctl restart mihomo 2>/dev/null || docker restart mihomo 2>/dev/null || true"
SELF_SIGNED_DAYS = 365


def prepare_certificate(sec, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """TLS 模式下申请正式证书或生成自签证书, 其它模式什么都不做"""
    if not sec or sec['mode'] != 'tls':
        return
    if sec['use_self_signed']:
        generate_self_signed(sec['domain'], paths, runner, reporter)
    else:
        install_acme(sec['email'], paths, runner, reporter)
        issue_certificate(sec['domain'], sec['email'], paths, runner, reporter)


def generate_self_signed(domain, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, days=SELF_SIGNED_DAYS):
    """生成自签证书(RSA 2048); 证书带 subjectAltName(域名为 DNS, IP 地址为 IP)"""
    reporter.step(tr('生成自签证书'))
    cert_file, key_file = paths.cert_paths(domain)
    cert_file.parent.mkdir(parents=True, exist_ok=True)
    san = f"IP:{domain}" if _is_ip(domain) else f"DNS:{domain}"
    runner.run([
        "openssl", "req", "-x509", "-nodes", "-days", str(days), "-newkey", "rsa:2048",
        "-keyout", str(key_file), "-out", str(cert_file),
        "-subj", f"/C=US/ST=State/L=City/O=Organization/CN={domain}",
        "-addext", f"subjectAltName={san}",
    ], timeout=30, check=True)
    reporter.success(tr('自签证书生成成功'))
    return cert_file, key_file


def _is_ip(value):
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def install_acme(email, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, fetch=None):
    """安装 acme.sh(已安装时跳过); 返回是否执行了安装"""
    if paths.acme_sh.exists():
        reporter.success(tr('已检测到 acme.sh'))
        return False

    fetch = fetch or net.http_get_text
    reporter.step(tr('安装 acme.sh'))
    script = fetch(ACME_INSTALL_URL, timeout=60)
    result = runner.run(["sh", "-s", f"email={email}"], input=script, timeout=120)
    if not result.ok:
        reporter.warn(tr('acme.sh 安装返回代码 {returncode}').format(returncode=result.returncode))
        if not paths.acme_sh.exists():
            raise CommandError(tr('acme.sh 安装失败'), result.args, result.returncode, result.output)
    if not paths.acme_sh.exists():
        raise MScriptError(tr('acme.sh 安装后仍未找到 {acme_sh}').format(acme_sh=paths.acme_sh))
    reporter.success(tr('acme.sh 安装完成'))
    return True


def issue_certificate(domain, email, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER,
                      stop=service.stop_running):
    """用 HTTP-01 standalone 方式申请证书并安装到 certs/ 目录

    调用前请提醒用户: 域名已解析到本机, 防火墙已开放 80 端口。
    acme.sh 按域名记住安装路径, 续期时写回同一位置并执行 RELOAD_CMD。

    Raises:
        CommandError: 申请或安装失败(output 中有 acme.sh 的输出)
    """
    acme = str(paths.acme_sh)
    reporter.step(tr('申请 SSL 证书'))

    reporter.info(tr("注册 Let's Encrypt ACME 账户..."))
    try:
        runner.run([acme, "--server", "letsencrypt", "--register-account", "--accountemail", email, "--force"],
                   timeout=30)
    except CommandError as e:
        reporter.warn(tr('账户已存在或注册失败: {e}').format(e=e))

    # 停止可能占用 80 端口的 mihomo
    stop(runner, reporter)

    reporter.info(tr("切换到 Let's Encrypt ..."))
    try:
        runner.run([acme, "--set-default-ca", "--server", "letsencrypt"], timeout=30)
    except CommandError as e:
        reporter.warn(tr('切换默认 CA 失败: {e}').format(e=e))

    reporter.info(tr('申请证书中(HTTP-01 验证)...'))
    result = runner.run([acme, "--issue", "--server", "letsencrypt", "--accountemail", email, "-d", domain,
                         "--standalone", "--keylength", "ec-256", "--force"], timeout=180, merge_stderr=True)
    if "Cert success" not in result.stdout:
        raise CommandError(tr('证书申请失败, 请检查: 1. 域名解析是否正确 2. 80 端口是否可访问 3. 防火墙设置'),
                           result.args, result.returncode, result.output)

    cert_file, key_file = paths.cert_paths(domain)
    cert_file.parent.mkdir(parents=True, exist_ok=True)
    reporter.info(tr('安装证书...'))
    result = runner.run([acme, "--install-cert", "-d", domain, "--ecc", "--key-file", str(key_file),
                         "--fullchain-file", str(cert_file), "--reloadcmd", RELOAD_CMD],
                        timeout=30, merge_stderr=True)
    if not result.ok:
        reporter.warn(tr('证书安装返回代码 {returncode}').format(returncode=result.returncode))
        if not cert_file.exists():
            raise CommandError(tr('证书文件未生成'), result.args, result.returncode, result.output)
    reporter.success(tr('证书获取并安装成功!'))
    return cert_file, key_file


def list_acme_domains(paths, runner=DEFAULT_RUNNER):
    """acme.sh 管理的所有证书域名(acme.sh --list 的第一列)"""
    if not paths.acme_sh.exists():
        return []
    try:
        result = runner.run([str(paths.acme_sh), "--list"], timeout=10)
    except CommandError:
        return []
    if not result.ok:
        return []
    return [line.split()[0] for line in result.stdout.splitlines()
            if line.strip() and not line.startswith('Main')]


def mscript_cert_domains(paths):
    """MScript 申请/生成过证书的域名(certs/ 目录下的 <域名>.crt)"""
    if not paths.certs_dir.exists():
        return []
    return sorted(path.name[:-len(".crt")] for path in paths.certs_dir.glob("*.crt"))


def remove_acme_domain(domain, paths, runner=DEFAULT_RUNNER):
    """让 acme.sh 不再管理(续期)该域名的证书; 成功返回 True"""
    try:
        return runner.run([str(paths.acme_sh), "--remove", "-d", domain], timeout=10).ok
    except CommandError:
        return False


def issue_ip_certificate(ip, email, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, stop=service.stop_running):
    """为公网 IP 申请 Let's Encrypt 短期证书(shortlived 配置, 有效期约 6 天, acme.sh 每 3 天续期)

    需要 acme.sh 支持证书配置(--cert-profile), 会先执行 acme.sh --upgrade; HTTP-01 验证需要 80 端口。

    Raises:
        CommandError
    """
    acme = str(paths.acme_sh)
    reporter.step(tr('申请 IP 证书'))
    reporter.info(tr('更新 acme.sh(IP 证书需要较新的版本)...'))
    try:
        runner.run([acme, "--upgrade"], timeout=120)
    except CommandError as e:
        reporter.warn(tr('acme.sh 更新失败, 继续使用当前版本: {e}').format(e=e))
    try:
        runner.run([acme, "--server", "letsencrypt", "--register-account", "--accountemail", email, "--force"],
                   timeout=30)
    except CommandError as e:
        reporter.warn(tr('账户已存在或注册失败: {e}').format(e=e))
    stop(runner, reporter)
    reporter.info(tr('申请证书中(HTTP-01 验证, 需要 80 端口)...'))
    result = runner.run([acme, "--issue", "--server", "letsencrypt", "--accountemail", email, "-d", ip,
                         "--standalone", "--keylength", "ec-256", "--cert-profile", "shortlived", "--days", "3",
                         "--force"], timeout=180, merge_stderr=True)
    if "Cert success" not in result.stdout:
        raise CommandError(tr('IP 证书申请失败, 请检查: 1. 填写的是本机公网 IP 2. 80 端口可以从外网访问 3. acme.sh 版本是否支持 --cert-profile'), result.args, result.returncode, result.output)
    cert_file, key_file = paths.cert_paths(ip)
    cert_file.parent.mkdir(parents=True, exist_ok=True)
    result = runner.run([acme, "--install-cert", "-d", ip, "--ecc", "--key-file", str(key_file),
                         "--fullchain-file", str(cert_file)], timeout=30, merge_stderr=True)
    if not result.ok and not cert_file.exists():
        raise CommandError(tr('证书文件未生成'), result.args, result.returncode, result.output)
    reporter.success(tr('IP 证书获取并安装成功, acme.sh 会自动续期'))
    return cert_file, key_file
