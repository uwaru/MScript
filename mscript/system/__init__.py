"""系统层: 执行外部命令、读写系统文件、访问网络

和 core 层一样不 print、不 sys.exit, 也不向用户提问:
    - 出错时抛 mscript.core.errors 中的异常
    - 进度和提示通过 Reporter 报告(界面层决定如何显示)
    - 外部命令通过可替换的 Runner 执行(测试时换成假的 Runner)
"""
