"""分享链接"""

from __future__ import annotations

from urllib.parse import quote, urlencode


def build_uri(scheme, userinfo, host, port, params=None, name=''):
    """拼接分享链接: scheme://userinfo@host:port?params#name (参数值和名称会做 URL 编码)"""
    query = f"?{urlencode(params, quote_via=quote, safe='')}" if params else ""
    return f"{scheme}://{userinfo}@{host}:{port}{query}#{quote(name, safe='')}"
