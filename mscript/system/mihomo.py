"""mihomo 程序: 下载安装、版本、配置校验、密钥生成"""

from __future__ import annotations

from mscript.i18n import tr

import gzip
import json
import os
import shutil
import tempfile
from pathlib import Path

from ..core import keys
from ..core.errors import CommandError, DownloadError, KeygenError
from . import net
from .report import NULL_REPORTER
from .runner import DEFAULT_RUNNER

LATEST_RELEASE_API = "https://api.github.com/repos/MetaCubeX/mihomo/releases/latest"
RELEASE_URL = "https://github.com/MetaCubeX/mihomo/releases/download/{version}/{name}"
KEYPAIR_TOOL = "MScriptKeypairRust"
PROJECT_DIR = Path(__file__).resolve().parents[2]


# ============================= 下载安装 =============================

def latest_version(timeout=15, fetch=None):
    """GitHub 上最新的 mihomo 版本号, 如 v1.19.35

    Raises:
        DownloadError
    """
    fetch = fetch or net.http_get_text
    try:
        data = json.loads(fetch(LATEST_RELEASE_API, timeout=timeout))
    except ValueError as e:
        raise DownloadError(tr('无法解析 GitHub 返回的版本信息: {e}').format(e=e)) from e
    version = data.get("tag_name") if isinstance(data, dict) else None
    if not version:
        raise DownloadError(tr('获取 mihomo 版本号失败'))
    return version


def asset_name(bin_arch, level, version, compatible=False):
    """发布包文件名; amd64 区分指令集等级, 失败时退回 compatible 版本"""
    if compatible:
        return f"mihomo-linux-{bin_arch}-compatible-{version}.gz"
    if bin_arch == "amd64":
        return f"mihomo-linux-{bin_arch}-{level}-{version}.gz"
    return f"mihomo-linux-{bin_arch}-{version}.gz"


def install_binary(paths, bin_arch, level, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER, version=None,
                   downloader=None):
    """下载并安装 mihomo 到 paths.mihomo_bin; 本机已有 mihomo 时跳过

    Returns:
        str | None: 安装的版本号, 跳过时为 None
    """
    if runner.which("mihomo"):
        reporter.success(tr('已检测到 mihomo,跳过安装步骤'))
        return None

    downloader = downloader or net.download
    reporter.step(tr('安装 mihomo'))
    version = version or latest_version()
    with tempfile.TemporaryDirectory(prefix="mscript-") as tmp:
        archive = Path(tmp) / "mihomo.gz"
        name = asset_name(bin_arch, level, version)
        reporter.info(tr('下载 {name} ...').format(name=name))
        try:
            downloader(RELEASE_URL.format(version=version, name=name), archive, progress=reporter.progress)
        except DownloadError:
            reporter.warn(tr('下载 {level} 版本失败, 尝试 compatible 版本...').format(level=level))
            name = asset_name(bin_arch, level, version, compatible=True)
            downloader(RELEASE_URL.format(version=version, name=name), archive, progress=reporter.progress)

        binary = Path(tmp) / "mihomo"
        try:
            with gzip.open(archive, 'rb') as src, open(binary, 'wb') as dst:
                shutil.copyfileobj(src, dst)
        except (OSError, EOFError) as e:
            raise DownloadError(tr('解压 {name} 失败: {e}').format(name=name, e=e)) from e
        os.chmod(binary, 0o755)
        paths.mihomo_bin.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(binary), str(paths.mihomo_bin))

    reporter.success(tr('mihomo {version} 安装完成').format(version=version))
    return version


def installed_version(paths, runner=DEFAULT_RUNNER):
    """本机 mihomo 的版本信息(mihomo -v 的第一行), 未安装时返回 None"""
    binary = runner.which("mihomo") or (str(paths.mihomo_bin) if paths.mihomo_bin.exists() else None)
    if not binary:
        return None
    try:
        result = runner.run([binary, "-v"], timeout=10)
    except CommandError:
        return None
    lines = result.stdout.strip().splitlines()
    return lines[0] if result.ok and lines else None


def test_config(config_dir, config_file=None, runner=DEFAULT_RUNNER, binary="mihomo", timeout=60):
    """用 mihomo -t 校验配置, 返回 Result(ok 为 True 表示校验通过)"""
    args = [binary, "-t", "-d", str(config_dir)]
    if config_file:
        args += ["-f", str(config_file)]
    return runner.run(args, timeout=timeout, merge_stderr=True)


# ============================= 密钥生成 =============================

def find_keypair_tool(runner=DEFAULT_RUNNER, project_dir=PROJECT_DIR):
    """查找 MScriptKeypairRust: PATH、项目目录、同级 Rust 工程的 release 编译产物"""
    found = runner.which(KEYPAIR_TOOL)
    if found:
        return found
    candidates = [
        Path(project_dir) / KEYPAIR_TOOL,
        Path(project_dir).parent / KEYPAIR_TOOL / "target" / "release" / KEYPAIR_TOOL,
    ]
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def generate(*args, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """执行 `mihomo generate <args>` 并返回输出

    Docker 部署时宿主机上没有 mihomo, 因此依次尝试:
    本机 mihomo → MScriptKeypairRust → mihomo Docker 镜像

    Raises:
        KeygenError: 没有任何一种方式成功
    """
    candidates = []
    if runner.which("mihomo"):
        candidates.append(["mihomo"])
    tool = find_keypair_tool(runner)
    if tool:
        candidates.append([tool])
    if runner.which("docker"):
        candidates.append(["docker", "run", "--rm", paths.mihomo_image])

    for prefix in candidates:
        if prefix[0] == "docker":
            reporter.info(tr('通过 mihomo Docker 镜像生成(首次需要拉取镜像)...'))
        try:
            result = runner.run(prefix + ["generate", *args], timeout=300)
        except CommandError:
            continue
        if result.ok and result.stdout.strip():
            return result.stdout

    raise KeygenError(tr('没有可用的密钥生成方式, 需要 mihomo、MScriptKeypairRust 或 Docker 之一'))


def reality_keypair(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """→ (PrivateKey, PublicKey)"""
    return keys.parse_reality_keypair(generate("reality-keypair", paths=paths, runner=runner, reporter=reporter))


def ech_keypair(public_name, paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """→ (服务端 PEM 私钥, 客户端 base64 config)"""
    return keys.parse_ech_keypair(generate("ech-keypair", public_name, paths=paths, runner=runner, reporter=reporter))


def vless_x25519(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """→ (PrivateKey, Password)"""
    return keys.parse_vless_x25519(generate("vless-x25519", paths=paths, runner=runner, reporter=reporter))


def vless_mlkem768(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """→ (Seed, Client)"""
    return keys.parse_vless_mlkem768(generate("vless-mlkem768", paths=paths, runner=runner, reporter=reporter))


def sudoku_keypair(paths, runner=DEFAULT_RUNNER, reporter=NULL_REPORTER):
    """→ (PrivateKey(客户端), PublicKey(服务端))"""
    return keys.parse_sudoku_keypair(generate("sudoku-keypair", paths=paths, runner=runner, reporter=reporter))
