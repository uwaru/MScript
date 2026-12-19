"""HTTP 请求与下载(标准库 urllib, 遵循 HTTP(S)_PROXY 环境变量)"""

from __future__ import annotations

from mscript.i18n import tr

import os
import urllib.error
import urllib.request
from pathlib import Path

from .. import __version__
from ..core.errors import DownloadError

USER_AGENT = f"MScript/{__version__}"
CHUNK_SIZE = 64 * 1024


def _request(url, headers=None):
    request_headers = {'User-Agent': USER_AGENT}
    request_headers.update(headers or {})
    return urllib.request.Request(url, headers=request_headers)


def http_get(url, timeout=15, headers=None):
    """GET 请求, 返回响应内容(bytes)

    Raises:
        DownloadError: 网络错误、超时或 HTTP 错误
    """
    try:
        with urllib.request.urlopen(_request(url, headers), timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        raise DownloadError(tr('请求 {url} 失败: HTTP {code}').format(url=url, code=e.code)) from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise DownloadError(tr('请求 {url} 失败: {v0}').format(url=url, v0=getattr(e, 'reason', e))) from e


def http_get_text(url, timeout=15, headers=None):
    return http_get(url, timeout, headers).decode('utf-8', errors='replace')


def download(url, dest, timeout=30, progress=None, headers=None):
    """下载到文件: 先写 dest.part, 完成后再改名, 中断不会留下不完整的目标文件

    Args:
        progress: 回调 progress(已下载字节数, 总字节数或 None)
    Returns:
        Path: dest
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        with urllib.request.urlopen(_request(url, headers), timeout=timeout) as response:
            total = response.headers.get('Content-Length')
            total = int(total) if total and total.isdigit() else None
            done = 0
            with open(part, 'wb') as f:
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        os.replace(part, dest)
        return dest
    except urllib.error.HTTPError as e:
        raise DownloadError(tr('下载 {url} 失败: HTTP {code}').format(url=url, code=e.code)) from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise DownloadError(tr('下载 {url} 失败: {v0}').format(url=url, v0=getattr(e, 'reason', e))) from e
    finally:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass


def http_request(method, url, body=None, headers=None, timeout=10):
    """发送 HTTP 请求(如调用 mihomo 外部控制器), 返回响应内容(bytes)

    Raises:
        DownloadError: 网络错误、超时或 HTTP 错误(错误信息包含响应内容)
    """
    request = _request(url, headers)
    request.method = method
    if body is not None:
        request.data = body if isinstance(body, bytes) else body.encode('utf-8')
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', errors='replace').strip() if e.fp else ''
        raise DownloadError(tr('请求 {url} 失败: HTTP {code} {detail}').format(url=url, code=e.code, detail=detail).rstrip()) from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise DownloadError(tr('请求 {url} 失败: {v0}').format(url=url, v0=getattr(e, 'reason', e))) from e
