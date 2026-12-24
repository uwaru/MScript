# MScript/M-TUI - 基于 Mihomo 的服务端多协议一键部署脚本/面板

<p align="center"><a href="README.en.md">English</a> | <a href="README.ru.md">Русский</a> | <a href="README.fa.md">فارسی</a> | <a href="README.zh-Hant.md">繁體中文</a> | <b>简体中文</b></p>

<div align="center">

**一键部署多种代理协议，管理分流、客户端配置、订阅和防火墙的终端面板**

![总览](screenshots/dashboard.png)

</div>

---

## 📖 简介

MScript(M-TUI)是一个基于 [Mihomo](https://github.com/MetaCubeX/mihomo) 的服务端多协议部署与管理面板。它运行在 SSH 终端里，用数字键换页，方向键和鼠标都能操作。流量去了哪里、有没有出问题、该按哪个键，都直接写在界面上。

- **部署**：一键部署和管理 13 种代理协议，所有协议都以 Mihomo listener 的形式运行，可以同时部署多个；部署完成后直接给出可导入客户端的配置、分享链接和二维码
- **分流与配置**：在图上查看和修改分流，编辑线路、代理组、规则集合(Geo / SukkaW 预设)、规则、DNS、TUN、嗅探等模块；写入之前先列出改了什么，并用 `mihomo -t` 校验，随时可以撤销
- **客户端配置**：给手机、电脑、路由器各做一份完整的配置，分流规则已经配好，还可以继续修改；服务器的节点变了，配置会自动跟上
- **订阅链接**：把客户端配置变成一个链接和二维码，设备导入一次，以后自动更新；能看到哪台设备还没有拿到最新的
- **防火墙**：看清哪些端口被拦住，直接放行或关闭；部署节点时顺便放行

无需复杂配置，适合新手和进阶用户。

## ✨ 功能特性

- 🚀 **一键部署** - 自动下载 Mihomo、申请证书、生成密钥和配置，顺便放行防火墙端口
- 🖥️ **终端图形界面** - 数字键换页，方向键/鼠标操作；表单只显示需要填写的内容，填到哪一项就讲解哪一项，端口和域名当场检查
- ⚒️ **部署方式"双料特工"** - Systemd 和 Docker 双模式
- 🔧 **多协议支持** - 支持 13 种主流代理协议，可同时部署多个，同一协议也可以部署多个节点
- 🎯 **多种安全模式** - TLS(可选 ECH)、Reality、ShadowTLS v3 / JLS / Restls 伪装任你选择
- 🚚 **多种传输层** - WebSocket / gRPC / XHTTP，可套 CDN
- 🔒 **证书管理** - 自动申请和续期 SSL 证书，按域名分开存放
- 📋 **节点详情** - 随时查看每个节点的参数和讲解、YAML、Compact、分享链接和二维码，一键复制；按 `e` 改端口、密码和加密方式，给别人加用户，没有改的保持不变
- 🔀 **服务端分流** - 从左到右画出节点、规则和去向，可以直接调整；编辑线路(WARP 等，支持分享链接/订阅导入)、代理集合、代理组、规则集合(Geo / SukkaW 预设)、规则与子规则；分流向导选好网站和线路就能生成规则
- 🧱 **防火墙管理** - 支持 ufw、firewalld、nftables、iptables，放行和关闭端口；mihomo 的管理端口不能放行，SSH 正在使用的端口不能关闭
- 📦 **客户端配置管理** - 新建、导入、改名、复制、备份；节点、分流、代理组、DNS、TUN 等都能编辑；自动跟上服务器的节点
- 🔗 **订阅链接** - 域名证书、IP 证书、自签证书，或只在局域网里使用的 HTTP；自定义或随机访问路径，可选 age 加密；显示每台设备最近一次更新的时间
- 🧩 **所有配置项都有表单** - 28 种线路、20 种入站、DNS、hosts、端口转发、TUN、嗅探、控制器、时间同步等，不用手写 YAML；少用的设置平时收起来，需要时再展开
- ✅ **先校验再应用** - 修改先进入草稿，列出改了什么，`mihomo -t` 校验通过后才写入，支持热重载和从备份撤销
- 💾 **配置安全** - 修改 `config.yaml` 时保留其中的注释和手写内容，每次修改前自动备份
- 🩺 **体检** - 按 `f` 逐项检查服务、端口、防火墙、证书、线路等，写明影响、原因和该按哪个键
- 📈 **实时可视化** - 总览显示流量图、流量去向和正在访问的网站；连接页按速度排列，能看每台设备用了多少；日志翻译成日常语言
- 📊 **服务管理** - 运行状态、重启、日志、卸载，自动识别 Systemd / Docker 部署
- 🎨 **界面与动效** - 深色、日间、高对比三套主题，支持真彩和 256 色终端；动效可以简化或关闭；界面有 5 种语言

## 🖼️ 界面预览

> 截图使用示例数据(示例 IP、示例域名、虚构的主机名和运行状态)。

| 选协议：说出你的情况，最适合的排在前面 | 部署完成：扫码就能用，接下来做什么写在旁边 |
| :---: | :---: |
| ![选协议](screenshots/protocols.png) | ![部署完成](screenshots/deploy-done.png) |
| **分流：线越粗流量越大，选中一条规则就能看懂它** | **分流向导：选网站和线路，自动写好规则** |
| ![分流](screenshots/overview.png) | ![分流向导](screenshots/wizard.png) |
| **防火墙：绿线能进来，红线被拦住，按一下就放行** | **客户端配置：每份配置怎么到设备上，哪台还没更新** |
| ![防火墙](screenshots/firewall.png) | ![客户端配置](screenshots/clients.png) |
| **连接：每个连接走了哪条线，每台设备用了多少** | **日志：翻译成日常语言，右边汇总报错和处理建议** |
| ![连接](screenshots/connections.png) | ![日志](screenshots/logs.png) |
| **体检：逐项检查，告诉你哪里不对** | **我想…：按空格说出想做的事，直接打开对应的页面** |
| ![体检](screenshots/checkup.png) | ![我想…](screenshots/goals.png) |
| **配置：每张卡片写着这一项现在的状态** | **讲解：在任何页面按 `?`，每个区域是什么都写在上面** |
| ![配置](screenshots/modules.png) | ![讲解](screenshots/guide.png) |

## 🌐 支持协议

服务端需要 Mihomo v1.19.35 或更新版本(全新安装时脚本会自动安装最新版，已安装旧版本的请参考[升级 Mihomo 内核](#升级-mihomo-内核))。

| 协议                 | TLS 模式 | Reality | TLS 伪装¹ | 分享链接²        | 特点                                                  |
| -------------------- | -------- | ------- | --------- | ---------------- | ----------------------------------------------------- |
| **AnyTLS**           | ✅ ECH   | ❌      | ✅        | ✅               | 安全的 TLS 加密协议，可自定义 padding-scheme          |
| **Vless**            | ✅ ECH   | ✅      | ✅        | ✅               | xtls-rprx-vision 流控，WS/gRPC/XHTTP 传输，sing-mux   |
| **Trojan**           | ✅ ECH   | ✅      | ✅        | ✅               | 伪装成 HTTPS 流量，WS/gRPC 传输，sing-mux             |
| **VMess**            | ✅ ECH   | ✅      | ✅        | ✅               | 也可不用 TLS，WS/gRPC 传输，sing-mux                  |
| **Mieru**            | ❌       | ❌      | ❌        | ❌               | 简单轻量的代理协议，可选 traffic-pattern              |
| **TUIC V5**          | ✅ ECH   | ❌      | ❌        | ✅               | 基于 QUIC 的高性能代理，可选 bbr-profile              |
| **Hysteria2**        | ✅ ECH   | ❌      | ❌        | ✅               | 专为不稳定网络优化，Salamander 混淆，HTTP/3 伪装站    |
| **Vless Encryption** | ❌       | ❌      | ❌        | ❌               | 后量子安全加密协议，WS/gRPC/XHTTP 传输                |
| **ShadowSocks**      | ❌       | ❌      | ✅        | ✅               | 2022/传统加密，多用户，simple-obfs / KCP              |
| **Snell**            | ❌       | ❌      | ✅        | Surge 配置行     | v4/v5/v6，http/tls 混淆                               |
| **Sudoku**           | ❌       | ❌      | ❌        | ❌               | ED25519 密钥对，HTTP 伪装(可过 CDN)                   |
| **ShadowQUIC**       | ❌       | ❌      | 内置 JLS  | ❌               | QUIC + JLS 伪装，无需证书                             |
| **TrustTunnel**      | ✅ ECH   | ❌      | ❌        | ❌               | HTTP/2 + HTTP/3                                       |

¹ TLS 伪装：ShadowTLS v3 / JLS / Restls，借用真实网站的 TLS 握手，无需域名和证书。

² 分享链接只在常见格式能表达的模式下输出(如 Vless 的 TLS/Reality、ShadowSocks 的直连/simple-obfs)。ECH、TLS 伪装等进阶参数只包含在 YAML 配置中，所有协议都会给出 YAML 和 Compact 格式。

**客户端要求**：新协议和新功能(ECH、XHTTP、JLS、Restls、Sudoku、ShadowQUIC、TrustTunnel、Snell v6 等)需要客户端使用较新版本的 Mihomo 内核，推荐直接导入 YAML 配置。

## 🚀 快速开始

### 系统要求

- **操作系统**：Linux，如 Ubuntu 20.04+、Debian 10+、Rocky / AlmaLinux 9+、Fedora、Arch Linux、Alpine Linux
- **Python**：不需要预先安装。安装脚本会用 [uv](https://github.com/astral-sh/uv) 下载 Python 3.12，放在脚本目录中，不影响系统自带的 Python
- **权限**：Root 用户权限
- **架构**：x86_64、ARM64、ARMv7
- **终端**：支持 UTF-8 的 SSH 终端(如 Windows Terminal、iTerm2、Xshell、FinalShell)，窗口建议 140 列 × 40 行以上，越大显示的内容越多。VPS 网页上的 VNC 控制台可能显示不正常
- **网络**：能够访问 GitHub、PyPI 和证书颁发机构(Let's Encrypt)；Docker 部署还需要能拉取 Docker 镜像

### 一键安装

1. 回到用户目录，下载最新版本并进入工作目录(如果提示找不到 unzip，请先用 `apt install unzip` 等命令安装)

```bash
cd ~ && wget https://github.com/uwaru/MScript/releases/latest/download/MScript-main.zip && unzip MScript-main.zip && cd MScript-main
```

2. 安装依赖：安装系统依赖(curl、openssl、socat、cron 等)，并在脚本目录下创建 Python 3.12 虚拟环境 `mscript-env`

```bash
bash install_dependencies.sh
```

3. 启动程序(以后每次使用都通过 `run.sh` 启动)

```bash
bash run.sh
```

第一次启动时会先选择界面语言(English、Русский、فارسی、繁體中文、简体中文)，之后可以在任意页面按 `F2` 切换，或启动时用 `bash run.sh --language en` 指定。安装脚本的提示语言跟随系统的 `LANG`，也可以用 `MSCRIPT_LANG=ru bash install_dependencies.sh` 指定。

### 更新脚本

删除旧的脚本目录后重新下载即可。已部署的协议、配置、证书、节点记录和配置备份都保存在 `/root/.config/mihomo`，不会受影响。

```bash
cd ~ && rm -rf MScript-main MScript-main.zip main.zip
```

```bash
wget https://github.com/uwaru/MScript/releases/latest/download/MScript-main.zip && unzip MScript-main.zip && cd MScript-main && bash install_dependencies.sh
```

> 如果下载时提示 `MScript-main.zip: No such file or directory` / `Cannot write to 'MScript-main.zip'`，说明当前终端所在的目录已经被删除，先执行 `cd ~` 再重新下载。

### 升级 Mihomo 内核

检测到本机已安装 Mihomo 时，脚本不会自动升级它。新协议需要 Mihomo v1.19.35 及以上，可以用 `mihomo -v` 查看当前版本(总览和服务页面也会显示)。

**Systemd 部署**：删除旧程序后，在程序中重新部署任意一个节点(节点名称不变即为替换)，会自动下载最新版并重启服务：

```bash
rm -f /usr/local/bin/mihomo
```

**Docker 部署**：拉取最新镜像并重建容器：

```bash
cd /root/.config/mihomo && docker compose pull && docker compose up -d
```

## 手动安装依赖

如果一键安装失败，可以手动安装。

### 系统依赖

```bash
# Ubuntu/Debian
apt update && apt install -y curl openssl socat tar ca-certificates cron

# CentOS/RHEL/Rocky/AlmaLinux/Fedora
dnf install -y curl openssl socat tar ca-certificates cronie

# Arch Linux
pacman -Syu --noconfirm --needed curl openssl socat tar ca-certificates cronie

# Alpine Linux
apk add --no-cache curl openssl socat tar ca-certificates
```

### Python 虚拟环境(在 MScript-main 目录中)

```bash
cd ~/MScript-main

# 安装 uv 到脚本目录下的 .uv/bin
curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=$PWD/.uv/bin UV_NO_MODIFY_PATH=1 sh

# 创建 Python 3.12 虚拟环境并安装依赖
export UV_PYTHON_INSTALL_DIR=$PWD/.uv/python UV_CACHE_DIR=$PWD/.uv/cache
.uv/bin/uv venv --python 3.12 mscript-env
.uv/bin/uv pip install --python mscript-env/bin/python -r requirements.txt
```

## 📚 使用说明

### 界面

左侧是导航，分成服务端和客户端两个工作区，按 `0` 切换：

| 按键 | 服务端 | 客户端 |
| ---- | ---- | ---- |
| `1` | 总览：有没有问题、流量和节点 | 配置列表：所有客户端配置 |
| `2` | 连接：正在进行的每个连接 | 节点管理：这份配置里的节点 |
| `3` | 分流：节点 → 规则 → 去向 | 分流：这份配置的规则 |
| `4` | 防火墙：放行和关闭端口 | 代理组 |
| `5` | 配置：线路、代理组、DNS 等模块 | 设置：端口、DNS、TUN、备份等 |
| `6` | 日志 | 订阅：链接、二维码和设备 |
| `7` | 服务：状态、重启、卸载 | 预览：完整内容和放进设备的方法 |

每一项下面都写着它现在的状态，比如「2 个端口没放行」。任何页面都可以使用：

| 按键 | 功能 |
| ---- | ---- |
| `空格` | 我想…：输入想做的事(如 `手机`、`慢`、`广告`)，打开对应的页面并选好选项 |
| `?` | 讲解：在当前页面上标出每个区域是什么、怎么用，并列出能用的按键 |
| `Ctrl+P` | 搜索并跳转到任意功能、协议、节点和配置模块 |
| `F2` | 切换界面语言(English / Русский / فارسی / 繁體中文 / 简体中文)，切换后自动重新启动 |
| `F3` | 界面设置：主题、颜色数量(真彩 / 256 色)、动效(完整 / 简化 / 关闭)、启动动画、语言 |
| `Ctrl+L` | 画面错乱时重绘 |
| `Esc` | 返回 |

屏幕底部会显示当前页面可用的按键，也可以直接用鼠标点击。

### 总览

启动后进入总览：

- **顶部**：平时是一句「一切正常」和各项检查的结果；出了问题时写明影响、原因和该按哪个键
- **下载**：实时速率、累计流量和最近几分钟的流量图，颜色代表流量去了哪里
- **流量去向**：左边是节点(协议、端口、是否在监听、速率、连接数和设备数)，右边是去向，线越粗越快；按 `↑` `↓` 选中一个节点，它的线会亮起来
- **右侧**：选中节点的常用操作和谁在用、正在访问的网站、服务器的资源占用
- **最近动静**：新设备连上、线路切换、报错和部署记录，报错带有处理建议
- **还没有节点时**：显示推荐的协议卡片(如 Vless + Reality，不需要域名和证书)，选中即可开始部署

| 按键 | 功能 |
| ---- | ---- |
| `n` | 部署节点 |
| `f` | 体检 |
| `↑` `↓` + `Enter` | 选择节点，查看全部参数和讲解 |
| `c` / `y` | 复制选中节点的分享链接 / 客户端 YAML |
| `v` | 显示选中节点的二维码(手机扫码导入) |
| `d` | 删除选中的节点 |
| `e` | 开启实时数据 |
| `t` | 重启 Mihomo |
| `a` / `u` | 应用草稿中的修改 / 备份与恢复 |
| `b` | 订阅链接 |
| `q` | 退出 |

> 流量、连接和延迟来自 Mihomo 的外部控制器。还没有开启时按 `e`，会设置成只监听本机并生成随机密钥，确认后生效。

### 体检

按 `f` 逐项检查服务、端口、防火墙、配置、证书、去向、报错、资源、实时数据和订阅。有问题的写明影响和原因，并给出可以直接按的键；按 `c` 复制诊断信息(不含密码)，方便发给别人帮忙看。

### 部署节点

1. **选协议**：13 种协议排在一张表里，标出传输方式、是否需要域名、是否抗丢包、能否过 CDN 和伪装。按 `d`(域名)、`w`(网络)、`c`(CDN)说出你的情况，最适合的会排到前面，右边写着为什么适合你、要准备什么
2. **填设置**：只显示当前选项需要填写的内容，带 `*` 的必填，其它的都有默认值。右上讲解当前这一项，右下是部署后会得到什么；端口有没有被占用、域名有没有指向这台服务器，当场检查
   - **基本设置**：部署方式(Systemd / Docker)、节点名称、端口(默认是未被占用的随机端口)、顺便放行端口(防火墙会拦截时出现)
   - **安全层**：TLS / Reality / TLS 伪装 / 无 TLS(视协议而定)；TLS 需要域名、证书类型和邮箱，可选 ECH
   - **传输层**：TCP / WebSocket / gRPC / XHTTP(视协议而定)
   - **多路复用**：可选 sing-mux 和 TCP Brutal
   - **协议参数**：密码/UUID 等留空自动生成
3. **部署**：检查环境、安装 Mihomo、生成密钥、放行端口、准备证书、写入配置、启动服务，最后确认端口真的在监听。有需要留意的事(如自签证书、需要开放 80 端口)时会先让你确认
4. **完成**：右边是二维码，`c` 复制链接，`y` 复制 YAML，`b` 放进客户端配置；打开了自动同步的客户端配置会自动加上这个节点
5. **没有成功时**：写明是哪一步、为什么(如端口被 nginx 占用)和可以怎么做：换个端口再试、改用自签证书、撤销这次部署(恢复原来的配置，关闭这次放行的端口)，或复制诊断信息

**注意：生成的客户端配置中，server 一律是服务器公网 IP，证书域名放在 SNI(`sni` / `servername`)中，因此自签证书可以使用任意域名，不需要该域名解析到服务器。需要经过 CDN 时，在部署表单的「通过 CDN 访问」中填写 CDN 域名(见[传输层](#传输层))。**

### 节点详情

在总览中选中节点，按 `Enter` 打开。

![节点详情](screenshots/node.png)

| 页签 | 内容 |
| ---- | ---- |
| 参数 | 全部参数，右边写着每一项的作用(按 `i` 收起)；密码默认隐藏；防火墙有没有放行、服务管理命令、证书位置 |
| 客户端 YAML | 可以直接放进客户端配置的 proxies |
| Compact | 单行格式 |
| 分享链接 / 二维码 | 支持分享链接的协议，手机客户端可以直接扫码 |
| Surge 格式 | 仅 Snell v4/v5 |
| 服务端配置 | 这个节点在 `config.yaml` 中的 listener |

| 按键 | 功能 |
| ---- | ---- |
| `e` | 编辑：改端口、密码、加密方式等设置，添加更多用户(每人一个链接)和更多端口；没有改的保持不变 |
| `c` / `y` / `o` | 复制分享链接 / YAML / Compact |
| `v` | 二维码(多个链接时用 `←` `→` 切换) |
| `x` | 显示或隐藏密码 |
| `g` | 服务器公网 IP 变化后，用新的地址重新生成客户端配置 |
| `n` | CDN 设置：是否通过 CDN 访问、CDN 域名(WS / gRPC / XHTTP 节点) |
| `w` | 打开防火墙 |
| `d` | 删除节点 |
| `Esc` | 返回 |

复制使用终端的 OSC 52 功能，需要终端支持(Windows Terminal、iTerm2、kitty 等)；不支持时可以按住 `Shift` 用鼠标选择文本复制。

### 配置模块(分流、出站、DNS 等)

按 `5` 进入「配置」，`config.yaml` 中的各项设置都可以用表单编辑；按 `3` 可以在图上直接修改分流。所有修改先保存在**草稿**中，确认后统一写入：

1. 在各模块中修改(可以连续修改多个模块)，右上角会提示有未应用的修改
2. 按 `a`(在分流图中按 `s`)打开「应用修改」：左边用日常语言列出改了什么，右边是 `config.yaml` 的逐行对比
3. 自动用 `mihomo -t` 校验修改后的配置(Docker 部署时用 Mihomo 镜像校验)；校验失败不能写入
4. 写入 `config.yaml`(写入前自动备份)并重新加载：设置了外部控制器的 Systemd 部署直接热重载，否则重启服务
5. 不满意可以在「备份与撤销」中恢复到任意一次修改之前，恢复前会先告诉你会变成什么样；按 `x` 放弃草稿中未应用的修改

| 模块 | 说明 |
| ---- | ---- |
| 分流向导 | 选网站(预设或自定义的规则集合) → 选线路(已有的代理组/线路、DIRECT、REJECT，或新建代理组) → 自动生成 `rule-providers` 和 `rules`；右下角列出将要做的改动，不会生效的规则会提醒你；可以只对指定的节点生效(`IN-NAME`) |
| 分流图 | 从左到右是节点、规则和去向，线的粗细是实时流量；选中一条规则，下面用一句话说明它。`[` `]` 调整顺序，`z` 撤销，`w` 打开向导 |
| 规则 | 列出所有规则并逐条检查(格式、引用的出站和规则集合是否存在、MATCH 之后不会生效的规则、重复规则)；用表单或文本新增、修改、删除、调整顺序，AND / OR / NOT 每行写一个条件，也可以从列表里选 |
| 规则集合 | 预设 50 多个常用规则集：[MetaCubeX meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) 的 GeoSite / GeoIP(mrs 格式)和 [SukkaW](https://ruleset.skk.moe) 的规则集；也可以自定义地址、本地文件或直接写规则(inline) |
| 子规则 | `sub-rules`，在主规则中用 `SUB-RULE,(条件),子规则名` 进入 |
| 线路 | 服务器访问目标网站时使用的出站代理，如 Cloudflare WARP、其它服务器；可以粘贴分享链接、base64 订阅内容、YAML 导入，或填写订阅地址一次性导入；也可以选一种类型填表单(WireGuard/WARP、VLESS、Hysteria2、Shadowsocks、SOCKS5 等 28 种) |
| 代理组 | `select` / `url-test` / `fallback` / `load-balance`，成员按选择的先后排序；可以包含所有线路、排除一些类型、设置测速条件 |
| 代理集合 | `proxy-providers`：订阅地址、本地文件或直接写节点，可设置筛选和健康检查，也可以批量修改节点(改名、UDP、先经过哪条线路等) |
| 入站 | 流量从哪里进来：部署的节点、本地代理(HTTP / SOCKS5)、透明代理(Redirect / TPROXY / TUN)、端口转发等；没有密码又不是只监听本机时会提醒你 |
| 本地代理和登录 / 端口转发 | `mixed-port` 等端口、哪些设备能用、用户名和密码；`tunnels` 把一个端口的流量转发到固定的地址，可以经过某条线路 |
| DNS / hosts | 表单编辑，或套用 redir-host / fake-ip 模板(境外或国内 DNS)；可以按域名指定服务器、设置什么时候用备用服务器；「添加服务器」帮你选经过哪条线路、强制 HTTP/3 等参数 |
| TUN / 嗅探 | 哪些网段、网卡、用户进入 TUN；每种协议嗅探哪些端口、是否替换目标 |
| 常规设置 / 控制器和网页面板 | 运行模式、日志等级、IPv6、连接方式；外部控制器(热重载和实时数据需要)、密钥和网页面板，控制器不是只监听本机时会提醒你 |
| 时间同步 / 证书 / Geo 数据 / 缓存和实验功能 | 系统时间不准时使用网络时间；控制器的证书和额外信任的证书；Geo 数据的下载和更新；重启后保留什么 |
| 其它模块 | 直接用 YAML 编辑任意顶层配置；mihomo 不认识的键会提醒你 |
| 备份与撤销 | 查看每份备份恢复后会有什么变化，恢复到任意一份 |

表单里先列出常用的设置，打开「显示全部设置」可以看到其余的；右边讲解当前这一项，并写着它在配置文件里的名称。保存时只写入你改过的项，其它设置、注释和手写内容保持原样。

| ![线路表单](screenshots/line.png) | ![编辑节点](screenshots/node-edit.png) |
| :---: | :---: |
| **填表单新增线路：右边讲解当前这一项** | **编辑节点：给别人单独的密码，改端口和其它设置** |

各列表页面的常用按键：`a` 新增、`e`/`Enter` 编辑、`y` 以 YAML 编辑、`d` 删除(同时清理代理组和规则中对它的引用，删除前会列出)、`[` `]` 调整顺序；改名时规则和代理组中的引用会一起修改。

分流示例：服务器访问 OpenAI、Claude 等 AI 服务时走 WARP

1. 「线路」→ `a` → 选择 WireGuard / WARP，填写 wgcf 生成的私钥和地址
2. 「分流向导」→「常用的网站」选择 `OpenAI / ChatGPT`、`Anthropic / Claude` →「走哪条线路」选择「新建代理组…」，名称 `AI`，成员选择 `WARP`、`DIRECT` → 预览并生成
3. 按 `a` 打开「应用修改」，确认改动和校验结果后写入

### 🧱 防火墙

按 `4` 打开。每条线是一个端口：绿线穿过墙，表示外面能连上；红线停在墙前，表示被拦住了。

- **要放行的端口**：节点、订阅服务器、证书续期(80)和 SSH 用到的端口，一眼就能看出哪个被拦住
- **放行了但没用到**：比如删除节点后留下的端口，不认识的可以关掉
- **只给本机用，不能放行**：mihomo 的管理端口(外部控制器)，以及没有密码的本地代理和 DNS 端口。包含它们的端口范围也会被拒绝；如果现在外面能访问到，会提醒你，按 `Enter` 就能关掉

| 按键 | 功能 |
| ---- | ---- |
| `Enter` | 放行或关闭选中的端口 |
| `a` | 放行所有用到的端口 |
| `n` | 放行别的端口，如 `8080/tcp`、`5000-5010/udp` |
| `o` / `x` | 开启 / 停用防火墙(ufw、firewalld)；开启前会先放行 SSH 和用到的端口 |
| `r` | 重新检查 |

支持 ufw、firewalld、nftables 和 iptables，自动识别正在起作用的那个。SSH 正在使用的端口不能在这里关闭。nftables 中放行的端口在服务器重启后会失效，iptables 需要安装 `iptables-persistent` 才能保存，页面上会说明。

> 云服务商的安全组不归这里管，需要在服务商的网页控制台中另外放行同样的端口。

### 📦 客户端配置

按 `0` 切换到客户端。一份客户端配置包含节点、分流规则、代理组、DNS 等全部内容，可以直接导入 Clash Verge Rev、Mihomo Party、FlClash 等使用 mihomo 内核的客户端。

| 配置列表 | 新建配置 |
| :---: | :---: |
| ![配置列表](screenshots/clients.png) | ![新建配置](screenshots/client-new.png) |

1. **新建**：在配置列表按 `n`，选好给什么设备用(手机 / 电脑 / 路由器)就可以创建，其它的都有默认值。分流方式可以选常用分流(广告、AI、流媒体、Telegram 单独分组)、精简分流或全局代理
2. **导入**：按 `i` 粘贴完整的 YAML 或分享链接，或填写订阅地址(只导入一次，不会自动更新)
3. **编辑**：选中一份配置后，左侧 `2` 到 `7` 编辑的就是它：增减节点、调整分流、修改代理组、DNS、TUN，也可以在「预览」中直接改 YAML
4. **保存**：按 `s` 列出改了什么，检查通过后保存，设备下次更新订阅时就会拿到。每份配置有自己的草稿和备份

**自动跟上服务器**：在服务器上新增、修改或删除节点后，打开了自动同步的配置会一起更新，新节点会加进代理组，你自己改过的地方会保留。按 `f` 开关自动同步，按 `g` 手动同步。

配置列表的其它按键：`v` 二维码、`c` 复制链接、`l` 建订阅链接、`r` 改名(订阅链接不变)、`p` 复制一份、`d` 删除(删除前会备份)、`u` 备份与撤销、`x` 放弃没保存的改动。

### 🔗 订阅链接(重点功能)

把一份客户端配置变成一个链接：设备导入一次，以后你改了配置，设备会自动更新；手机可以直接扫二维码。在配置列表或「预览」中按 `l` 创建，在客户端按 `6` 管理所有链接。订阅服务器只用 Python 标准库实现，以 `mscript-sub` 系统服务运行。

| 填写订阅设置 | 订阅链接和二维码 | 订阅管理 |
| :---: | :---: | :---: |
| ![新建订阅](screenshots/subscription-form.png) | ![订阅链接](screenshots/subscription-result.png) | ![订阅管理](screenshots/subscription-manage.png) |

**加密方式**(第一次创建时设置，之后可以在订阅管理页按 `s` 修改)

| 方式 | 说明 |
| ---- | ---- |
| 域名证书(推荐) | Let's Encrypt 正式证书，需要一个已解析到服务器 IP 的域名；已经为节点申请过同一域名的证书时直接复用 |
| IP 证书 | Let's Encrypt 为公网 IP 签发的短期证书(有效期约 6 天)，acme.sh 每 3 天自动续期；需要 acme.sh 支持 `--cert-profile`(MScript 会先执行 `acme.sh --upgrade`) |
| 自签证书 | 不需要域名，但**客户端下载订阅时必须关闭证书校验**(如客户端支持)，存在被中间人窃取或篡改订阅的风险；选择时会再次确认 |
| 不加密(HTTP) | 不需要证书，**只能在你信任的局域网里使用**，比如自己家里的网络 |

域名证书和 IP 证书都需要临时使用 80 端口完成 HTTP-01 验证(会临时停止 mihomo，完成后自动重启)。

> ⚠️ **不加密的 HTTP**：订阅内容会原样传输，里面有全部节点的密码和密钥。同一个网络里的人都能看到，也能冒充这台服务器，给你的设备换上别的配置。不要在公共 Wi-Fi、公司网络或互联网上使用。选择时地址会换成服务器的局域网地址，订阅服务器只在这个地址上监听；如果填写公网地址，会一直提醒你。

**订阅设置**：名称、提供哪份配置、访问路径(Token，留空自动生成随机路径)、建议的更新间隔、顺便放行端口。

**age 加密(可选)**：订阅内容用 [age](https://age-encryption.org) 加密(ASCII armor 格式，X25519 密钥)，可以由 MScript 生成密钥对，也可以填写你自己的公钥。

- mihomo 内核 v1.19.27 起支持解密：主配置使用环境变量 `CLASH_AGE_SECRET_KEY` 或启动参数 `-age-secret-key`，`proxy-provider` 使用 `age-secret-key` 字段
- **请先确认你使用的客户端支持 age 加密的订阅**，不支持的客户端会导入失败；启用时会再次提醒
- 完成后会显示私钥，请妥善保存并填写到客户端

**订阅管理**：列出每个链接提供哪份配置、最近有哪些设备更新过、拿到的是不是最新的，以及订阅服务器的状态(地址、加密方式、证书到期时间)。`a` 新建、`e` 修改、`d` 删除(链接立即失效)、`v` 二维码、`c` 复制链接、`k` 查看 age 私钥、`p` 编辑这份配置、`s` 服务器设置、`t` / `x` 重启 / 停止订阅服务器。修改订阅后立即生效，不需要重启服务；证书续期后也会自动加载新证书。

> 订阅链接中的访问路径相当于密码，知道链接的人都能下载包含全部节点密钥的配置，请勿泄露；怀疑泄露时在订阅管理中修改访问路径即可让旧链接失效。

### 多协议共存

多个协议可以同时部署在同一个 Mihomo 上：

- 每部署一个节点，会在 `config.yaml` 中新增一条 listener。节点名称默认是协议的固定名称，再次部署同一协议时替换原来那条；修改节点名称即可让同一协议部署多个节点
- 端口与已部署的节点冲突时会在表单中提示；TCP 协议与 UDP 协议(如 Vless 与 Hysteria2)可以共用同一个端口号
- 不同协议可以使用不同的域名和证书，证书按域名分开存放
- `config.yaml` 中其它内容(手写的配置、注释)保持不变，每次修改前备份到 `/root/.config/mihomo/mscript/backups/`(保留最近 20 份)

### 安全模式

#### TLS 模式

- ✅ 使用真实域名和 SSL 证书，兼容性好
- ✅ 可选启用 ECH(Encrypted Client Hello)，加密握手中的真实域名
- ⚠️ 需要域名并解析到服务器
- ⚠️ 申请正式证书需要开放 80 端口(证书验证)，申请期间会临时停止 Mihomo

#### Reality 模式

- ✅ 无需域名和证书，伪装成其他网站的流量，更加隐蔽
- ✅ 伪装域名可带端口，如 `example.com:8443`(默认 443)
- ⚠️ 需要客户端支持 Reality

#### TLS 伪装模式(ShadowTLS v3 / JLS / Restls)

- ✅ 无需域名和证书，借用真实网站的 TLS 握手
- ✅ ShadowTLS v3：握手由真实网站完成，推荐
- ✅ JLS：未通过认证的连接会透明转发给真实网站
- ✅ Restls：伪装成真实网站的 TLS 1.3 流量
- ⚠️ 伪装目标需要是支持 TLS 1.3 的真实 HTTPS 网站，服务器需要能访问它

#### 无 TLS(仅 VMess 等)

- 只依赖协议自身的加密，适合放在 CDN 或反向代理之后

### 证书选择

#### 正式证书 (推荐)

- 使用 acme.sh 自动申请 Let's Encrypt 证书
- 自动续期(依赖 cron)，续期后自动重启 Mihomo 加载新证书
- 客户端无需额外配置

#### 自签证书

- 快速生成，无需域名
- 需要客户端设置 `skip-cert-verify: true`
- 适合测试环境

### 传输层

| 传输层    | 支持的协议                          | 说明                                     |
| --------- | ----------------------------------- | ---------------------------------------- |
| TCP       | 全部                                | 默认，直连                               |
| WebSocket | Vless、Trojan、VMess、Vless Encryption | 可套 CDN                              |
| gRPC      | Vless、Trojan、VMess、Vless Encryption | 可套 CDN                              |
| XHTTP     | Vless、Vless Encryption             | 可套 CDN                                 |

- Vless 的 xtls-rprx-vision 流控只在 TCP 传输下启用；选择其它传输层时自动关闭
- Reality 模式不支持 WebSocket；TLS 伪装模式只支持 TCP
- **通过 CDN 访问**：选择 WS / gRPC / XHTTP 且安全层为 TLS 或无 TLS 时，表单中有「通过 CDN 访问」开关。默认关闭，客户端直连服务器 IP；开启后填写 CDN 域名(需要在 CDN 中为该域名开启代理并回源到本机端口)，客户端的 server、SNI 和 Host 都使用这个域名，并开启证书校验(CDN 提供证书)。部署后可以在节点详情中按 `n` 随时开启、关闭或更换 CDN 域名，只影响客户端配置，服务端不变
- 服务端端口需要是 CDN 支持回源的端口(如 Cloudflare: TLS 节点用 443、2053、2083、2087、2096、8443；无 TLS 节点用 80、8080、8880、2052、2082、2086、2095)

### 可选功能

以下功能在部署表单中设置，默认都是关闭的：

- **ECH**：TLS 模式下可选。外层 SNI 是明文可见的域名(默认 `cloudflare-ech.com`)，真实域名被加密在内层；客户端配置会自动带上 `ech-opts`
- **多路复用(sing-mux)**：Vless(未启用 Vision 流控时)、Trojan、VMess、ShadowSocks、Vless Encryption 可选
- **TCP Brutal**：在多路复用的基础上按设定带宽强行发送，适合丢包严重的线路。⚠️ 需要服务器安装 [tcp-brutal](https://github.com/apernet/tcp-brutal) 内核模块，未安装时客户端将无法连接(部署前的确认页会提示)
- **bbr-profile**：TUIC、Hysteria2、ShadowQUIC、TrustTunnel 可选 BBR 激进程度(standard / conservative / aggressive)
- **Hysteria2**：Salamander 混淆；不启用混淆时可设置 HTTP/3 伪装站(反向代理一个网站或本地静态目录)；可选忽略客户端带宽
- **AnyTLS**：可从文件读取自定义 padding-scheme，由服务端下发给客户端
- **Mieru**：可设置 traffic-pattern(服务端与客户端需一致)、强制 user hint、客户端多路复用级别
- **ShadowSocks**：多用户(2022 方法下客户端密码为 `服务器PSK:用户PSK`)；simple-obfs、ShadowTLS v3、JLS、Restls、KCP 传输
- **Snell**：v4/v5/v6；v4/v5 额外给出 Surge 配置行

### 密钥生成

Reality、Vless Encryption、ECH、Sudoku 的密钥通过 `mihomo generate` 生成：Systemd 部署时使用本机的 Mihomo；Docker 部署时使用 Mihomo 镜像生成，首次会拉取镜像。

## 🔧 服务管理

在服务端按 `7` 查看服务：运行状态、资源占用和文件位置，`t` 重启、`o` 查看原始状态、`u` 卸载。按 `6` 查看日志：访问记录和报错翻译成日常语言，右边汇总报错和处理建议；`/` 筛选关键字，`w` 只看报错，`o` 切换原文，`p` 暂停/继续，`c` 清屏。按 `2` 查看连接：每个连接的网站、设备、节点、符合的规则和去向；`s` 切换排序，`/` 筛选，`d` 只看选中的设备，`p` 暂停/继续。

也可以直接使用以下命令：

### Systemd 部署

```bash
# 查看服务状态
systemctl status mihomo

# 启动 / 停止 / 重启服务
systemctl start mihomo
systemctl stop mihomo
systemctl restart mihomo

# 查看实时日志
journalctl -u mihomo -f

# 查看最近日志
journalctl -u mihomo -n 100
```

### Docker 部署

```bash
# 查看容器状态
docker ps -a --filter name=mihomo

# 启动 / 停止 / 重启容器
docker start mihomo
docker stop mihomo
docker restart mihomo

# 查看实时日志
docker logs -f mihomo
```

Docker 部署使用 `metacubex/mihomo:latest` 镜像，以 host 网络模式运行，只读挂载 `config.yaml` 和证书目录。

### 文件位置

- **配置文件**：`/root/.config/mihomo/config.yaml`
- **证书文件**：`/root/.config/mihomo/certs/<域名>.crt`(按域名分开存放)
- **私钥文件**：`/root/.config/mihomo/certs/<域名>.key`
- **节点记录**：`/root/.config/mihomo/mscript/state.yaml`(每个节点的部署参数和客户端配置)
- **配置备份**：`/root/.config/mihomo/mscript/backups/`(客户端配置的备份在其中的 `clients/` 目录)
- **客户端配置**：`/root/.config/mihomo/mscript/exports/`(每份配置一个 YAML 文件，订阅链接提供的就是这里的文件)，自动同步等附加信息在 `mscript/clients.yaml`
- **订阅配置**：`/root/.config/mihomo/mscript/subscription.yaml`(访问路径、age 密钥，权限 600)
- **订阅服务器**：`/etc/systemd/system/mscript-sub.service`(`systemctl status mscript-sub`、`journalctl -u mscript-sub -f`)
- **规则集合和代理集合的缓存**：`/root/.config/mihomo/rules/`、`/root/.config/mihomo/proxy_providers/`(Mihomo 下载)
- **Mihomo 程序**(Systemd 部署)：`/usr/local/bin/mihomo`
- **服务文件**(Systemd 部署)：`/etc/systemd/system/mihomo.service`
- **Compose 文件**(Docker 部署)：`/root/.config/mihomo/docker-compose.yml`
- **Python 环境**：脚本目录下的 `mscript-env/`(虚拟环境)和 `.uv/`(uv 和 Python 3.12)

### 防火墙命令

在服务端按 `4` 可以直接放行端口，见[防火墙](#-防火墙)。需要手动执行时：

```bash
# Ubuntu/Debian
sudo ufw allow 端口号/tcp
sudo ufw allow 端口号/udp

# CentOS/RHEL
sudo firewall-cmd --permanent --add-port=端口号/tcp
sudo firewall-cmd --permanent --add-port=端口号/udp
sudo firewall-cmd --reload
```

## 🎯 配置示例

以下为程序给出的客户端配置示例(已替换为示例值)。

### Vless Reality 配置

```yaml
- name: Vless|Reality|www.microsoft.com
  type: vless
  server: 1.2.3.4
  port: 12345
  uuid: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
  udp: true
  network: tcp
  flow: xtls-rprx-vision
  tls: true
  servername: www.microsoft.com
  reality-opts:
    public-key: xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
    short-id: xxxxxxxxxxxx
  client-fingerprint: chrome
```

### Vless TLS + XHTTP + ECH 配置

```yaml
- name: Vless|TLS|proxy.example.com
  type: vless
  server: proxy.example.com
  port: 443
  uuid: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
  udp: true
  network: xhttp
  xhttp-opts:
    path: /xxxxxxxxxxxx
    host: proxy.example.com
  tls: true
  servername: proxy.example.com
  skip-cert-verify: false
  ech-opts:
    enable: true
    config: xxxxxxxxxxxxxxxxxxxxxxxxxxxx
  client-fingerprint: chrome
```

### Trojan TLS 配置

```yaml
- name: Trojan|TLS|proxy.example.com
  type: trojan
  server: proxy.example.com
  port: 443
  password: your-password-here
  udp: true
  sni: proxy.example.com
  skip-cert-verify: false
  client-fingerprint: chrome
```

## ❓ 常见问题

<details> <summary><b>Q: 证书申请失败怎么办?</b></summary>

A: 部署日志中会显示 acme.sh 的输出，请检查:

1. 域名是否正确解析到服务器 IP
2. 防火墙是否开放了 80 端口
3. 80 端口是否被其他程序占用
4. 服务器是否能访问 Let's Encrypt 服务器

</details> <details> <summary><b>Q: Reality 模式如何选择伪装域名?</b></summary>

A: 建议选择:

- 大型网站(如 Microsoft, Apple, Google)
- 支持 TLS 1.3 的网站
- 访问量大的网站
- 默认的 www.microsoft.com 是不错的选择

伪装域名可以带端口，如 `example.com:8443`。

</details> <details> <summary><b>Q: TLS 伪装和 ShadowQUIC 的伪装目标如何选择?</b></summary>

A:

- ShadowTLS v3 / JLS / Restls：选择支持 TLS 1.3 的大型 HTTPS 网站，默认 www.microsoft.com
- ShadowQUIC：伪装目标必须支持 HTTP/3(QUIC)，默认 www.cloudflare.com
- 服务器需要能直接访问伪装目标，否则客户端会握手超时

</details> <details> <summary><b>Q: 如何更换端口?</b></summary>

A: 在总览中选中节点，按 `Enter` 打开详情，再按 `e` 编辑，改好端口后保存并生效；密码和密钥保持不变。防火墙开启时会顺便放行新端口，原来的端口可以在防火墙页面关闭。使用订阅链接的设备会自动更新，其它设备需要重新导入。

也可以手动编辑 `/root/.config/mihomo/config.yaml` 中对应 listener 的 `port` 字段，然后按 `7` 重启服务；这种方式不会更新节点详情和客户端配置。

</details> <details> <summary><b>Q: 复制按键没有反应?</b></summary>

A: 复制使用终端的 OSC 52 功能，需要终端支持(Windows Terminal、iTerm2、kitty、WezTerm 等)；在 tmux 中需要开启 `set -g set-clipboard on`。不支持时可以按住 `Shift` 用鼠标选择文本复制，或者扫描二维码。

</details> <details> <summary><b>Q: 界面显示乱码或错位?</b></summary>

A: 请使用支持 UTF-8 的 SSH 终端，并确认服务器的语言环境是 UTF-8(如 `export LANG=C.UTF-8`)。VPS 网页上的 VNC 控制台通常无法正常显示。

</details> <details> <summary><b>Q: 设备连不上节点怎么办?</b></summary>

A: 在总览按 `f` 做个体检，然后依次看:

1. 端口有没有在监听，没有的话体检会写明原因
2. 防火墙有没有放行这个端口(在服务端按 `4`)
3. 云服务商的安全组有没有放行同样的端口，注意区分 TCP 和 UDP
4. 设备上的配置是不是旧的：配置列表会显示哪台设备还没有拿到最新的
5. 客户端的 Mihomo 内核是不是太旧，不认识这个协议

</details> <details> <summary><b>Q: 服务无法启动怎么办?</b></summary>

A: 按 `f` 做个体检，或按 `6` 查看日志，也可以执行:

```bash
journalctl -u mihomo -n 50
```

Docker 部署使用 `docker logs --tail 50 mihomo`。

常见原因:

- 端口被占用
- 配置文件格式错误(可以从 `/root/.config/mihomo/mscript/backups/` 恢复修改前的配置)
- 证书文件不存在
- Mihomo 版本过旧，不认识新协议的配置(见[升级 Mihomo 内核](#升级-mihomo-内核))

</details> <details> <summary><b>Q: 客户端提示不支持某个协议或字段怎么办?</b></summary>

A: 新协议和新功能需要较新版本的 Mihomo 内核，请升级客户端或其内核。分享链接只包含常见参数，使用 ECH、TLS 伪装等功能时请导入 YAML 配置。

</details> <details> <summary><b>Q: 启用 TCP Brutal 后客户端连不上?</b></summary>

A: TCP Brutal 需要服务器安装 [tcp-brutal](https://github.com/apernet/tcp-brutal) 内核模块。可以先安装内核模块，或在节点详情中按 `e`，关闭 TCP Brutal(保留多路复用即可)。

</details> <details> <summary><b>Q: 下载脚本时提示 Cannot write to 'MScript-main.zip'?</b></summary>

A: 当前终端所在的目录已经被删除(例如在其它终端删除了 MScript-main)。先执行 `cd ~` 回到用户目录，再重新下载。

</details> <details> <summary><b>Q: 如何完全卸载?</b></summary>

A:

1. 使用程序的卸载功能(推荐，在服务端按 `7` 进入服务页面，再按 `u`，输入 `yes` 确认)。可以选择同时删除 Docker 镜像，以及让 acme.sh 不再续期 MScript 申请的证书；acme.sh 中的其它证书不会被处理。卸载不会改动防火墙，放行过的端口可以在卸载前到防火墙页面关闭
2. 或手动执行:

Systemd 部署:

```bash
systemctl stop mihomo
systemctl disable mihomo
rm -rf /root/.config/mihomo
rm /usr/local/bin/mihomo
rm /etc/systemd/system/mihomo.service
systemctl daemon-reload
```

Docker 部署:

```bash
cd /root/.config/mihomo && docker compose down
rm -rf /root/.config/mihomo
```

3. 如需完全删除脚本文件(包括其中的 Python 环境)，请在用户目录下运行如下命令

```bash
cd ~ && rm -rf MScript-main MScript-main.zip main.zip
```

</details>

## 🔒 安全建议

1. **定期更新** - 保持系统、脚本和 Mihomo 内核最新版本
2. **强密码** - 使用复杂的密码/UUID(留空时程序会随机生成)
3. **防火墙** - 只开放必要的端口，防火墙页面会列出放行了但没用到的；不要把 Mihomo 的管理端口开放到公网
4. **监控日志** - 定期检查异常访问
5. **备份配置** - 定期备份 `/root/.config/mihomo` 目录(其中的 `mscript/state.yaml` 含有密码和密钥)
6. **订阅链接** - 优先使用域名证书或 IP 证书，不加密的 HTTP 只在信任的局域网里使用；订阅链接不要公开分享，泄露后在订阅管理中修改访问路径

## 📝 更新日志

### v3.3.0 (2026-12-24)

- 新增客户端配置管理：按 `0` 切换到客户端，新建、导入、编辑和备份给手机、电脑、路由器用的完整配置；自动跟上服务器的节点变化，保留自己改过的地方
- 订阅链接移到客户端：一份配置可以有多个链接，显示哪些设备更新过、拿到的是不是最新的；新增不加密的 HTTP 方式，只能在信任的局域网里使用，选择时会明确警告
- 新增防火墙管理：支持 ufw、firewalld、nftables、iptables，查看、放行和关闭端口；mihomo 的管理端口不能放行，SSH 正在使用的端口不能关闭；部署节点和设置订阅时可以顺便放行
- 所有配置项都有表单：28 种线路、20 种入站，DNS、TUN、嗅探、代理组和集合的全部设置；新增入站、本地代理和登录、端口转发、hosts、控制器、时间同步、证书、Geo 数据、缓存等页面；少用的设置收在「显示全部设置」里；填错或漏填 mihomo 必需的内容时，保存前就会指出来
- 已部署的节点可以直接编辑(节点详情按 `e`)：改端口、密码、加密方式，给别人加用户，多开几个端口；写入前先用 `mihomo -t` 检查，打开了自动同步的客户端配置会跟着更新
- 重做所有页面：左侧导航和数字键换页，总览画出流量去向，分流图可以直接修改，日志翻译成日常语言
- 新增体检(`f`)、我想…(`空格`)和原位讲解(`?`)
- 部署：按你的情况推荐协议，填写时逐项讲解并检查端口和域名；启动后确认端口在监听，失败时说明原因，可以换端口重试或撤销
- 应用修改和恢复备份之前，用日常语言列出会改什么
- 修复表单保存：只写入你改过的项，其它设置、注释和手写内容保持原样；以前即使什么都不改，保存时也可能丢掉一些设置(如控制器密钥、健康检查参数、嗅探协议)
- 补上之前被误判为错误的线路类型、规则和写法(如 MASQUE、OpenVPN、Tailscale、`REMATCH-NAME`)
- 支持 256 色终端(SSH 默认不传递真彩设置)，启动时自动识别

### v3.2.1 (2026-12-19)

- 修复表单中的输入框(节点名称、端口、密码等)看不到输入的内容

### v3.2.0 (2026-12-19)

- 全新视觉：深色、日间、高对比三套主题，方角色块风格；协议和出站使用固定颜色与字母代号；顶栏显示所在位置、服务状态和未应用的草稿，底部提示条给出下一步
- 动效：页面转场、数据过渡、运行状态呼吸灯、部署成功效果、启动动画(含启动自检)；`F3` 界面设置可选完整 / 简化 / 关闭，也可以用环境变量 `TEXTUAL_ANIMATIONS` 指定
- 可视化：首页点阵流量图、节点监听状态和实时速率；新增实时连接页(首页按 `k`)；分流总览的规则占比条；应用修改的四步流程条和差异摘要；日志活动统计与热门目标；代理组显示运行中的选择和延迟；备份时间线
- 更易用：部署时按 `h` 回答 3 个问题推荐协议；表单显示必填项完成度；草稿有未应用的修改时退出前确认；危险操作默认聚焦「取消」
- 实时数据通过外部控制器只读获取(需要在「常规设置」中开启外部控制器)

### v3.1.2 (2026-12-19)

- 软件和文档支持 English、Русский、فارسی、繁體中文、简体中文：第一次启动时选择界面语言，任意页面按 `F2` 切换(也可以用 `--language` 指定)；安装脚本的提示跟随系统语言
- README 提供各语言版本(页面顶部切换)

### v3.1.1 (2026-12-19)

- 客户端配置的 server 改为服务器公网 IP，证书域名只作为 SNI(修复自签证书使用的域名无法解析时连接失败)；已部署的节点在节点详情中按 `g` 重新生成客户端配置即可
- 新增「通过 CDN 访问」选项(WS / gRPC / XHTTP 传输层，TLS 或无 TLS)：默认不经过 CDN、客户端直连服务器 IP；开启后填写 CDN 域名，客户端的 server、SNI 和 Host 都使用该域名；部署后可以在节点详情中按 `n` 随时修改
- 订阅服务器: 修复刚开机不久时修改订阅后可能不会立即生效

### v3.1.0 (2026-12-19)

- 新增订阅链接：把客户端配置发布为 HTTPS 订阅链接和二维码(订阅服务器只用 Python 标准库实现，以 `mscript-sub` 服务运行)
  - 证书可选域名证书、IP 证书(Let's Encrypt 短期证书，自动续期)或自签证书(会明确提示关闭证书校验的风险)
  - 访问路径可自定义或随机生成；可选 age 加密(ASCII armor，X25519，用标准库实现，已通过官方测试向量)
  - 订阅管理：随时修改订阅对应的客户端配置文件、访问路径、更新间隔和加密方式，修改后立即生效；证书续期后自动加载
  - 部署节点成功后提醒生成客户端配置并创建订阅链接；首页按 `b`、配置模块、命令面板、客户端配置预览页都可以进入
- 客户端配置可以指定文件名，重新生成同名文件后使用它的订阅链接自动更新
- 开关改为加长的滑块，开启显示绿色「✓ 开启」、关闭显示「✗ 关闭」；多选列表用 ✓ / ✗ 标出是否选中
- 自签证书带 subjectAltName(域名或 IP)
- 卸载时同时删除订阅服务器
- 全新界面：MScript 配色主题(`Ctrl+T` 可切换并保存)、渐变 Logo、带时钟的标题栏
- 首页实时状态卡片：服务运行时长和内存、系统负载和内存、实时流量速率与趋势图(外部控制器)、节点数量
- 首页节点预览，`c` / `y` / `v` 直接复制分享链接、复制 YAML、显示二维码；没有节点时显示推荐协议卡片，一键进入部署
- 命令面板(`Ctrl+P`)：搜索并跳转到任意功能、协议部署、节点和配置模块；`?` 显示当前页面的快捷键
- 部署向导：协议卡片(传输层、证书、Reality、CDN 标签)和关键字筛选，步骤条，部署步骤清单与下载进度条，完成后直接显示二维码
- 配置模块改为分组卡片；新增「分流总览」，用树形图和条形图展示流量去向
- 实时日志按等级着色并高亮连接的目标、规则和出站，支持筛选、暂停、只看警告和错误
- 确认对话框支持 `y` / `n`；终端较小时自动精简首页布局

### v3.0.0 (2026-12-18)

- 改为终端图形界面(TUI)：首页、部署向导、节点详情、服务管理与实时日志
- 部署表单只显示当前选项需要填写的内容，输入错误即时提示；部署前展示完整配置供确认
- 节点详情可随时查看 YAML、Compact、分享链接和二维码，一键复制；公网 IP 变化后可重新生成客户端配置
- 同一协议可以部署多个节点(修改节点名称)
- 修改 `config.yaml` 时保留注释和手写内容，每次修改前自动备份
- 卸载时只处理 MScript 申请的证书，不再删除 acme.sh 中的其它证书
- 新增「配置模块」：出站代理(分享链接/订阅导入、WARP 等模板)、代理集合、代理组、规则集合(Geo / SukkaW 预设)、规则与子规则编辑、分流向导
- 新增 DNS(fake-ip / redir-host 模板)、常规设置、TUN、嗅探的表单编辑，以及任意顶层配置的 YAML 编辑
- 新增客户端配置导出：用已部署的节点生成完整的客户端配置
- 修改先进入草稿，预览差异、`mihomo -t` 校验后写入；支持外部控制器热重载，可以从备份撤销
- 安装脚本改用 uv 提供 Python 3.12，不再依赖系统自带的 Python 版本；不再执行全系统升级
- 移除原来的命令行菜单界面

### v2.1.0 (2026-12-17)

- 新增 VMess、Snell、Sudoku、ShadowQUIC、TrustTunnel 协议(需要 mihomo v1.19.35 及以上)
- 支持多个协议同时部署,证书按域名分开存放;主菜单新增「查看/删除已部署的协议」
- 新增可选功能:ECH、WebSocket / gRPC / XHTTP 传输、ShadowTLS v3 / JLS / Restls 伪装、sing-mux 多路复用(可选 TCP Brutal)、bbr-profile、Hysteria2 伪装站、Mieru traffic-pattern、AnyTLS padding-scheme、Shadowsocks 多用户和 simple-obfs
- 修复:全新系统上不会安装 mihomo(依赖检测始终判定命令已存在)
- 修复:acme.sh 续期证书后 mihomo 不会加载新证书
- 修复:重新部署后新配置不生效;在 systemd 与 Docker 之间切换部署方式时端口冲突
- 修复:Docker 部署时 Reality / VLESS Encryption 无法生成密钥;服务状态、重启、日志支持 Docker 部署
- 修复:Shadowsocks ShadowTLS v3 客户端配置缺少密码;Hysteria2 客户端带宽方向
- TUIC 的用户标识改为必须是 UUID

### v2.0.0 (2025-11-25)

- 正式添加对 Docker 部署的支持
- 所有的配置生成方式都改为使用 Pyyaml

### v1.5.0 (2025-11-24)

- 将部分子类共有的方法提升到基类里
- 代码易读性优化
- 新增对 Vless Encryption 协议的支持

### v1.0.0 (2025-11-22)

- ✨ 首次发布
- ✅ 支持 6 种协议
- ✅ TLS 和 Reality 双模式
- ✅ 自动证书管理
- ✅ 完整的服务管理功能

## ⚠️ 目前已知的存在的问题

1. (v2.1.0 已修复)在使用 acme.sh 自动更新管理证书时，更新后的证书不会自动替换掉 mihomo 工作目录下的过期证书。使用 v2.1.0 之前版本安装的用户可以运行以下命令解决该问题(请将 example.com 替换为你正在使用的域名)：

使用 Systemd 方式安装的:

```bash
~/.acme.sh/acme.sh --install-cert -d example.com \
--key-file       /root/.config/mihomo/server.key \
--fullchain-file /root/.config/mihomo/server.crt \
--reloadcmd      "systemctl restart mihomo"
```

使用 Docker 方式安装的:

```bash
~/.acme.sh/acme.sh --install-cert -d example.com \
--key-file       /root/.config/mihomo/server.key \
--fullchain-file /root/.config/mihomo/server.crt \
--reloadcmd      "docker restart mihomo"
```

2. 本机已安装 Mihomo 时脚本不会自动升级内核，需要手动升级，见[升级 Mihomo 内核](#升级-mihomo-内核)。

3. 在 v3.0.0 之前部署的节点没有保存客户端配置，节点详情中只能看到服务端配置；重新部署该节点后即可查看。

## 📄 开源协议

本项目采用 MIT 协议 - 详见 [LICENSE](LICENSE) 文件

## 🙏 致谢

- [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo) - 核心代理程序([文档](https://wiki.metacubex.one/))
- [acmesh-official/acme.sh](https://github.com/acmesh-official/acme.sh) - SSL 证书管理
- [Let's Encrypt](https://letsencrypt.org/) - 免费 SSL 证书
- [Textual](https://github.com/Textualize/textual) - 终端界面框架
- [astral-sh/uv](https://github.com/astral-sh/uv) - Python 环境管理
- [Mihomo Scripts](https://github.com/iahfdoa/mihomo-scripts) - 本项目部分代码引用自该项目
- [Claude ](https://claude.ai/)- 特别鸣谢！天下才共一石，Claude 独得 9.5 斗，我得 0.5 斗

## ⚠️ 免责声明

本工具仅供学习交流使用,请遵守当地法律法规。使用本工具产生的任何后果由使用者自行承担。

代码基本为 AI 生成，文档也为 AI 生成。本人代码能力较弱，BUG 反馈后处理较慢请见谅。我可以保证截止代码完成时代码中每一个模块均实际测试过（在 Ubuntu22.04.5 LTS 环境下）。我主要是做一个抛砖引玉的工作，希望有大佬能帮助完善该脚本。

v3.3.0 的防火墙操作已在隔离环境中用真实的 ufw、iptables、nftables 命令测试(放行、关闭、拒绝管理端口)，HTTP 订阅已用真实的连接测试；13 种协议的节点(包括编辑之后)和各种表单已用真实的 mihomo v1.19.35 在本机网络中测试；firewalld 只用模拟数据测试，新的界面和客户端配置尚未在真实服务器上完整测试，欢迎反馈问题。

v2.1.0 新增的协议和功能已使用 Mihomo v1.19.35 进行端到端测试(服务端配置加载、客户端连通)；Docker 部署和 acme.sh 正式证书流程尚未在真实服务器上完整测试，欢迎反馈问题。

v3.1.0 的订阅服务器已在本机用真实的 HTTPS 连接测试(下载、404、修改后自动生效、age 加密内容可解密)，age 加密通过 age 官方测试向量验证；IP 证书和域名证书的实际申请、各客户端对 age 加密订阅的支持尚未实测，欢迎反馈问题。

v3.0.0 的安装脚本和终端界面已在 Ubuntu 22.04.5 LTS 上实际运行验证，生成的节点配置与 v2.1.0 逐字一致；配置模块生成的配置尚未用真实的 Mihomo 实测，部署到真实服务器(systemd / Docker、acme.sh)的完整流程尚未实测，欢迎反馈问题。

## 📄 下一步计划

1. 听取反馈，及时解决存在的 BUG。
2. ~~改用终端图形界面(TUI)~~ (v3.0.0 已完成)
3. ~~服务端分流：出站代理、代理组、规则集合(Geo / SukkaW 预设、自定义、手写)与规则编辑，选择分流到哪个代理组即可自动生成规则~~ (v3.0.0 已完成)
4. ~~DNS、常规设置等其它模块的配置；生成完整的客户端配置~~ (v3.0.0 已完成)
5. ~~订阅链接：HTTPS 订阅、二维码、age 加密~~ (v3.1.0 已完成)
6. ~~客户端 Profile：在 MScript 中管理客户端自己的配置文件~~ (v3.3.0 已完成)

## 📧 联系方式

- Issue: [GitHub Issues](https://github.com/uwaru/MScript/issues)

---

<div align="center">

**如果这个项目对你有帮助,请给个 ⭐ Star 支持一下!**

Made with ❤️ by [uwaru]

</div>
