"""MScript - 基于 Mihomo 的服务端部署与配置管理工具

包结构:
    mscript.core    纯逻辑: 不调用 input/print/sys.exit, 不执行外部命令
    mscript.system  副作用: systemd/Docker、acme.sh、mihomo 下载与密钥生成等外部命令
"""

__version__ = "3.0.0"
