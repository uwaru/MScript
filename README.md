# MScript/M-TUI - 基于 Mihomo 的服务端多协议一键部署脚本/面板

<p align="center"><a href="README.en.md">English</a> | <a href="README.ru.md">Русский</a> | <a href="README.fa.md">فارسی</a> | <a href="README.zh-Hant.md">繁體中文</a> | <b>简体中文</b></p>

<div align="center">

**一键部署多种代理协议、可视化管理分流与配置的终端面板**

![首页](screenshots/dashboard.png)

</div>

---

## 📖 简介

MScript(M-TUI)是一个基于 [Mihomo](https://github.com/MetaCubeX/mihomo) 的服务端多协议部署与管理面板。它运行在 SSH 终端里，却有接近图形界面的体验：实时状态卡片、流量趋势图、协议卡片、分流树形图、命令面板，方向键和鼠标都能操作。

- **部署**：一键部署和管理 13 种代理协议，所有协议都以 Mihomo listener 的形式运行，可以同时部署多个；部署完成后直接给出可导入客户端的配置、分享链接和二维码
- **分流与配置**：可视化编辑出站代理、代理组、规则集合(Geo / SukkaW 预设)、规则、DNS、TUN、嗅探等模块，分流向导选好规则集合和出站即可生成规则；修改先预览差异、`mihomo -t` 校验后再应用，随时可以撤销
- **客户端与订阅**：用已部署的节点一键生成可直接导入的完整客户端配置，并发布为 HTTPS **订阅链接**(域名证书 / IP 证书 / 自签证书，可选 age 加密)，扫码即可导入

无需复杂配置，适合新手和进阶用户。

## ✨ 功能特性

- 🚀 **一键部署** - 自动下载 Mihomo、申请证书、生成密钥和配置
- 🖥️ **终端图形界面** - 方向键/鼠标操作，表单根据所选协议和选项自动显示需要填写的内容，输入错误即时提示
- ⚒️ **部署方式"双料特工"** - Systemd 和 Docker 双模式
- 🔧 **多协议支持** - 支持 13 种主流代理协议，可同时部署多个，同一协议也可以部署多个节点
- 🎯 **多种安全模式** - TLS(可选 ECH)、Reality、ShadowTLS v3 / JLS / Restls 伪装任你选择
- 🚚 **多种传输层** - WebSocket / gRPC / XHTTP，可套 CDN
- 🔒 **证书管理** - 自动申请和续期 SSL 证书，按域名分开存放
- 📋 **节点详情** - 随时查看每个节点的 YAML、Compact、分享链接和二维码，一键复制
- 🔀 **服务端分流** - 出站代理(WARP 等，支持分享链接/订阅导入)、代理集合、代理组、规则集合(Geo / SukkaW 预设)、规则与子规则编辑；分流向导选好规则集合和出站即可生成规则
- 🧩 **其它模块** - DNS(fake-ip / redir-host 模板)、常规设置、TUN、嗅探，以及任意顶层配置的 YAML 编辑
- 🔗 **订阅链接** - 把客户端配置发布为 HTTPS 订阅链接和二维码：域名证书、IP 证书或自签证书，自定义或随机访问路径，可选 age 加密；随时修改订阅对应的配置文件和设置
- 📦 **客户端配置** - 用已部署的节点一键生成可直接导入的完整客户端配置(代理组、分流规则、DNS、TUN)
- ✅ **先校验再应用** - 修改先进入草稿，预览差异、`mihomo -t` 校验通过后才写入，支持热重载和从备份撤销
- 💾 **配置安全** - 修改 `config.yaml` 时保留其中的注释和手写内容，每次修改前自动备份
- 📊 **服务管理** - 运行状态、重启、实时日志、卸载，自动识别 Systemd / Docker 部署
- 📈 **实时可视化** - 首页一句话说明运行状态；点阵流量图、节点监听状态和实时速率；实时连接页按速率排序并显示出站链路；日志统计热门目标和出站；代理组显示运行中的选择和延迟
- 🎨 **界面与动效** - 深色、日间、高对比三套主题；页面转场、数据过渡、状态动画和部署成功效果，`F3` 界面设置可以简化或关闭动效；不知道部署哪个协议时按 `h` 回答 3 个问题获得推荐

## 🖼️ 界面预览

> 截图使用示例数据(示例 IP、示例域名、虚构的主机名和运行状态)。

| 部署向导：协议卡片，标出传输层、证书、Reality、CDN | 部署完成：步骤清单与详细日志，可直接显示二维码 |
| :---: | :---: |
| ![选择协议](screenshots/protocols.png) | ![部署完成](screenshots/deploy-done.png) |
| **分流总览：入站 → 规则 → 出站 → 代理，一目了然** | **分流向导：选规则集合和出站，自动生成规则** |
| ![分流总览](screenshots/overview.png) | ![分流向导](screenshots/wizard.png) |
| **配置模块：分流、出站、基础设置分组卡片** | **实时日志：按等级着色，高亮规则与出站** |
| ![配置模块](screenshots/modules.png) | ![实时日志](screenshots/logs.png) |
| **命令面板(Ctrl+P)：搜索并跳转到任意功能** | **订阅链接：HTTPS 订阅 + 二维码，可选 age 加密** |
| ![命令面板](screenshots/palette.png) | ![订阅链接](screenshots/subscription-result.png) |
| **实时连接：每个连接的目标、节点、出站链路和速率** | **帮我选：回答 3 个问题，推荐合适的协议** |
| ![实时连接](screenshots/connections.png) | ![帮我选](screenshots/advice.png) |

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
- **终端**：支持 UTF-8 的 SSH 终端(如 Windows Terminal、iTerm2、Xshell、FinalShell)。VPS 网页上的 VNC 控制台可能显示不正常
- **网络**：能够访问 GitHub、PyPI 和证书颁发机构(Let's Encrypt)；Docker 部署还需要能拉取 Docker 镜像

### 一键安装

1. 回到用户目录，下载仓库并进入工作目录(如果提示找不到 unzip，请先用 `apt install unzip` 等命令安装)

```bash
cd ~ && wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main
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
cd ~ && rm -rf MScript-main main.zip
```

```bash
wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main && bash install_dependencies.sh
```

> 如果下载时提示 `main.zip: No such file or directory` / `Cannot write to 'main.zip'`，说明当前终端所在的目录已经被删除，先执行 `cd ~` 再重新下载。

### 升级 Mihomo 内核

检测到本机已安装 Mihomo 时，脚本不会自动升级它。新协议需要 Mihomo v1.19.35 及以上，可以用 `mihomo -v` 查看当前版本(首页也会显示)。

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

### 首页

启动后进入首页：

- **一句话状态**：顶部直接给出结论，如「一切正常 · 3 个节点在线」或「1 个节点没有在监听端口」；有问题时底部提示条变成黄色，给出下一步
- **状态卡片**(每 2 秒刷新)：服务(运行状态、Mihomo 版本、运行时长、内存占用)、系统(负载、内存、开机时长和趋势)、实时流量(上传/下载速率、连接数和点阵流量图，需要在「常规设置」中开启外部控制器)、节点数量
- **节点列表**：名称、协议(固定颜色和字母代号)、端口、监听状态、实时连接数和速率、安全层；右侧是选中节点的预览(服务器地址、实时速率、分享链接)
- **还没有节点时**：显示推荐的协议卡片(如 Vless + Reality，不需要域名)，选中即可直接进入部署
- 终端较小时自动隐藏 Logo、预览等次要内容，80×24 也能正常使用

| 按键 | 功能 |
| ---- | ---- |
| `n` | 部署节点 |
| `↑` `↓` + `Enter` | 查看节点详情 |
| `c` / `y` | 复制选中节点的分享链接 / 客户端 YAML |
| `v` | 显示选中节点的二维码(手机扫码导入) |
| `d` | 删除选中的节点 |
| `m` | 配置模块(分流、出站代理、代理组、规则、DNS、客户端配置等) |
| `o` | 分流总览 |
| `k` | 实时连接：当前连接的目标、节点、出站链路和速率，`s` 切换排序，`/` 筛选 |
| `s` | 服务管理 |
| `l` | 实时日志 |
| `b` | 订阅链接 |
| `r` | 刷新 |
| `q` | 退出 |

任何页面都可以使用：

| 按键 | 功能 |
| ---- | ---- |
| `Ctrl+P` | 命令面板：输入关键字直接跳转到任意功能、协议部署、节点和配置模块(如输入 `hy2`、`规则`、`日志`) |
| `?` | 当前页面的快捷键帮助 |
| `Ctrl+T` | 切换配色主题(内置多套主题，选择会保存) |
| `F2` | 切换界面语言(English / Русский / فارسی / 繁體中文 / 简体中文)，切换后自动重新启动 |
| `F3` | 界面设置：主题、动效等级(完整 / 简化 / 关闭)、启动动画 |
| `Esc` | 返回 |

屏幕底部会显示当前页面可用的按键，也可以直接用鼠标点击。

### 部署节点

1. **选择协议**：13 种协议以卡片展示，标出传输层(TCP/UDP)、是否需要证书、是否支持 Reality、能否套 CDN；按 `/` 输入关键字筛选(如 `udp`、`reality`、`cdn`)；不知道选哪个时按 `h` 回答 3 个问题(有没有域名、网络是否稳定、是否经过 CDN)获得推荐
2. **填写表单**：只显示当前选项需要填写的内容(例如选择 Reality 后不再显示证书相关项)，带「默认」值的项可以不改
   - **基本设置**：部署方式(Systemd / Docker)、节点名称、端口(默认是未被占用的随机端口)
   - **安全层**：TLS / Reality / TLS 伪装 / 无 TLS(视协议而定)；TLS 需要域名、证书类型和邮箱，可选 ECH
   - **传输层**：TCP / WebSocket / gRPC / XHTTP(视协议而定)
   - **多路复用**：可选 sing-mux 和 TCP Brutal
   - **协议参数**：密码/UUID 等留空自动生成
3. **确认**：点「部署」后会检查运行环境、生成密钥，然后显示完整配置供确认；确认前不会修改任何配置
4. **部署**：申请或生成证书、写入配置、启动服务；左侧是步骤清单(当前步骤带动画)，下载 Mihomo 时显示进度条，右侧是详细日志
5. **查看节点**：部署完成后可以直接显示二维码，或进入节点详情获取客户端配置

**注意：生成的客户端配置中，server 一律是服务器公网 IP，证书域名放在 SNI(`sni` / `servername`)中，因此自签证书可以使用任意域名，不需要该域名解析到服务器。需要经过 CDN 时，在部署表单的「通过 CDN 访问」中填写 CDN 域名(见[传输层](#传输层))。**

### 节点详情

| 页签 | 内容 |
| ---- | ---- |
| 概要 | 节点参数、服务器地址、部署时间；防火墙放行命令、服务管理命令、证书位置 |
| 客户端 YAML | 可以直接放进客户端配置的 proxies |
| Compact | 单行格式 |
| 分享链接 / 二维码 | 支持分享链接的协议，手机客户端可以直接扫码 |
| Surge 格式 | 仅 Snell v4/v5 |
| 服务端配置 | 这个节点在 `config.yaml` 中的 listener |

| 按键 | 功能 |
| ---- | ---- |
| `y` / `c` / `u` | 复制 YAML / Compact / 分享链接 |
| `v` | 二维码(多个链接时用 `←` `→` 切换) |
| `g` | 服务器公网 IP 变化后，用新的地址重新生成客户端配置 |
| `n` | CDN 设置：是否通过 CDN 访问、CDN 域名(WS / gRPC / XHTTP 节点) |
| `d` | 删除节点 |
| `Esc` | 返回 |

复制使用终端的 OSC 52 功能，需要终端支持(Windows Terminal、iTerm2、kitty 等)；不支持时可以按住 `Shift` 用鼠标选择文本复制。

### 配置模块(分流、出站、DNS 等)

在首页按 `m` 进入「配置模块」，可以编辑 `config.yaml` 中 listener 以外的部分。所有修改先保存在**草稿**中，确认后统一写入：

1. 在各模块中修改(可以连续修改多个模块)，「配置模块」页面会提示有未应用的修改
2. 按 `a` 预览差异：显示修改前后 `config.yaml` 的逐行对比
3. 自动用 `mihomo -t` 校验修改后的配置(Docker 部署时用 Mihomo 镜像校验)；校验失败不能写入
4. 写入 `config.yaml`(写入前自动备份)并重新加载：设置了外部控制器的 Systemd 部署直接热重载，否则重启服务
5. 不满意可以在「备份与撤销」中恢复到任意一次修改之前；按 `x` 放弃草稿中未应用的修改

| 模块 | 说明 |
| ---- | ---- |
| 分流向导 | 选择规则集合(预设或自定义) → 选择出站(已有的代理组/代理、DIRECT、REJECT，或新建代理组) → 自动生成 `rule-providers` 和 `rules`；可以只对指定的入站节点生效(`IN-NAME`) |
| 分流总览 | 用树形图展示「入站 → 规则 → 出站 → 代理」的去向，条形图展示各出站分到的规则数量，标出引用了不存在的出站的规则 |
| 出站代理 | 服务器访问目标网站时使用的出站，如 Cloudflare WARP、其它服务器；可以粘贴分享链接、base64 订阅内容、YAML 导入，或填写订阅地址一次性导入；也可以从模板(WireGuard/WARP、SOCKS5、HTTP、SS、VLESS Reality 等)新建 |
| 代理集合 | `proxy-providers`：订阅地址或本地文件，可设置筛选和健康检查 |
| 代理组 | `select` / `url-test` / `fallback` / `load-balance`，成员按选择的先后排序 |
| 规则集合 | 预设 50 多个常用规则集：[MetaCubeX meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) 的 GeoSite / GeoIP(mrs 格式)和 [SukkaW](https://ruleset.skk.moe) 的规则集；也可以自定义地址、本地文件或直接写规则(inline) |
| 规则 | 列出所有规则并逐条检查(格式、引用的出站和规则集合是否存在、MATCH 之后不会生效的规则、重复规则)；用表单或文本新增、修改、删除、调整顺序 |
| 子规则 | `sub-rules`，在主规则中用 `SUB-RULE,(条件),子规则名` 进入 |
| 常规设置 | 运行模式、日志等级、IPv6、外部控制器(热重载需要)、Geo 数据等 |
| DNS | 表单编辑，或套用 redir-host / fake-ip 模板(境外或国内 DNS) |
| TUN / 嗅探 | 表单编辑 |
| 其它模块 | 用 YAML 编辑任意顶层配置，如 `hosts`、`tunnels`、`ntp` |
| 客户端配置 | 用已部署节点的客户端配置生成**完整的客户端配置**(代理组、分流规则、DNS、TUN、嗅探)，保存到 `/root/.config/mihomo/mscript/exports/` 或复制，可以直接导入 Clash Verge Rev、Mihomo Party、FlClash 等 mihomo 客户端 |
| 备份与撤销 | 查看每份备份与当前配置的差异，恢复到任意一份 |

各列表页面的常用按键：`a` 新增、`e`/`Enter` 编辑、`y` 以 YAML 编辑、`d` 删除(同时清理代理组和规则中对它的引用，删除前会列出)、`[` `]` 调整顺序；改名时规则和代理组中的引用会一起修改。

分流示例：服务器访问 OpenAI、Claude 等 AI 服务时走 WARP

1. 「出站代理」→ `a` → 选择 WireGuard / WARP 模板，填写 wgcf 生成的私钥和地址
2. 「分流向导」→ 预设规则集合选择 `geosite-openai`、`geosite-anthropic`(或 `geosite-category-ai-!cn`)→ 出站选择「新建代理组」，名称 `AI`，成员选择 `WARP`、`DIRECT` → 预览并生成
3. 回到「配置模块」按 `a`，确认差异和校验结果后写入

### 🔗 订阅链接(重点功能)

把生成好的完整客户端配置变成一条 **HTTPS 订阅链接**：客户端添加订阅(URL)即可一键导入，以后在服务器上重新生成同名的客户端配置，客户端更新订阅就能拿到新配置；手机客户端可以直接扫二维码。订阅服务器只用 Python 标准库实现，以 `mscript-sub` 系统服务运行。

| 填写订阅设置 | 订阅链接和二维码 | 订阅管理 |
| :---: | :---: | :---: |
| ![新建订阅](screenshots/subscription-form.png) | ![订阅链接](screenshots/subscription-result.png) | ![订阅管理](screenshots/subscription-manage.png) |

**入口**：部署节点成功后会询问是否生成客户端配置并创建订阅链接；也可以随时在首页按 `b`、点「⇪ 订阅链接」，或在「配置模块 → 订阅链接」、客户端配置预览页(按 `b`)中创建。

**创建步骤**

1. **选择证书**(第一次创建时设置，之后可以在订阅管理页按 `s` 修改)
   - **域名证书**：Let's Encrypt 正式证书，需要一个已解析到服务器 IP 的域名；已经为节点申请过同一域名的证书时直接复用
   - **IP 证书**：Let's Encrypt 为公网 IP 签发的短期证书(有效期约 6 天)，acme.sh 每 3 天自动续期；需要 acme.sh 支持 `--cert-profile`(MScript 会先执行 `acme.sh --upgrade`)
   - **自签证书**：不需要域名，但**客户端下载订阅时必须关闭证书校验**(如客户端支持)，关闭后存在被中间人窃取或篡改订阅的风险；选择时会再次确认
   - 域名证书和 IP 证书都需要临时使用 80 端口完成 HTTP-01 验证(会临时停止 mihomo，完成后自动重启)
2. **设置订阅**：名称、使用哪个客户端配置文件、访问路径(Token，留空自动生成随机路径)、建议的更新间隔
3. **age 加密(可选)**：订阅内容用 [age](https://age-encryption.org) 加密(ASCII armor 格式，X25519 密钥)，可以由 MScript 生成密钥对，也可以填写你自己的公钥。
   - mihomo 内核 v1.19.27 起支持解密：主配置使用环境变量 `CLASH_AGE_SECRET_KEY` 或启动参数 `-age-secret-key`，`proxy-provider` 使用 `age-secret-key` 字段
   - **请先确认你使用的客户端支持 age 加密的订阅**，不支持的客户端会导入失败；启用时会再次提醒
4. **完成**：显示订阅链接、二维码、防火墙放行命令；启用 age 加密时显示私钥(请妥善保存，填写到客户端)

**订阅管理**：查看所有订阅链接和订阅服务器状态(运行状态、地址、证书类型和到期时间)；`a` 新建、`e` 修改(更换客户端配置文件、访问路径、更新间隔、加密方式)、`d` 删除(链接立即失效)、`v` 二维码、`c` 复制链接、`k` 查看 age 私钥、`s` 服务器设置、`g` 生成客户端配置、`t` / `x` 重启 / 停止订阅服务器。修改订阅后立即生效，不需要重启服务；证书续期后也会自动加载新证书。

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

在 MScript 中按 `s` 进入服务管理(状态、重启、卸载)，按 `l` 查看实时日志：日志按等级着色，连接日志中的目标、匹配的规则和使用的出站会高亮；`/` 筛选关键字，`w` 只看警告和错误，`p` 暂停/继续，`c` 清屏。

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
- **配置备份**：`/root/.config/mihomo/mscript/backups/`
- **导出的客户端配置**：`/root/.config/mihomo/mscript/exports/`(订阅链接提供的就是这里的文件)
- **订阅配置**：`/root/.config/mihomo/mscript/subscription.yaml`(访问路径、age 密钥，权限 600)
- **订阅服务器**：`/etc/systemd/system/mscript-sub.service`(`systemctl status mscript-sub`、`journalctl -u mscript-sub -f`)
- **规则集合和代理集合的缓存**：`/root/.config/mihomo/rules/`、`/root/.config/mihomo/proxy_providers/`(Mihomo 下载)
- **Mihomo 程序**(Systemd 部署)：`/usr/local/bin/mihomo`
- **服务文件**(Systemd 部署)：`/etc/systemd/system/mihomo.service`
- **Compose 文件**(Docker 部署)：`/root/.config/mihomo/docker-compose.yml`
- **Python 环境**：脚本目录下的 `mscript-env/`(虚拟环境)和 `.uv/`(uv 和 Python 3.12)

### 防火墙设置

节点详情的「概要」页会列出需要开放的端口和协议(TCP/UDP)及对应命令。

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

A: 在程序中重新部署该节点：节点名称保持不变，填写新的端口，部署后原来的节点会被替换。之后更新防火墙规则，并在节点详情中复制新的客户端配置。

也可以手动编辑 `/root/.config/mihomo/config.yaml` 中对应 listener 的 `port` 字段，然后在服务管理中重启服务；这种方式不会更新节点详情中保存的客户端配置。

</details> <details> <summary><b>Q: 复制按键没有反应?</b></summary>

A: 复制使用终端的 OSC 52 功能，需要终端支持(Windows Terminal、iTerm2、kitty、WezTerm 等)；在 tmux 中需要开启 `set -g set-clipboard on`。不支持时可以按住 `Shift` 用鼠标选择文本复制，或者扫描二维码。

</details> <details> <summary><b>Q: 界面显示乱码或错位?</b></summary>

A: 请使用支持 UTF-8 的 SSH 终端，并确认服务器的语言环境是 UTF-8(如 `export LANG=C.UTF-8`)。VPS 网页上的 VNC 控制台通常无法正常显示。

</details> <details> <summary><b>Q: 服务无法启动怎么办?</b></summary>

A: 在服务管理中查看实时日志，或执行:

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

A: TCP Brutal 需要服务器安装 [tcp-brutal](https://github.com/apernet/tcp-brutal) 内核模块。可以先安装内核模块，或重新部署该节点并关闭 TCP Brutal(保留多路复用即可)。

</details> <details> <summary><b>Q: 下载脚本时提示 Cannot write to 'main.zip'?</b></summary>

A: 当前终端所在的目录已经被删除(例如在其它终端删除了 MScript-main)。先执行 `cd ~` 回到用户目录，再重新下载。

</details> <details> <summary><b>Q: 如何完全卸载?</b></summary>

A:

1. 使用程序的卸载功能(推荐，服务管理页面按 `u`，输入 `yes` 确认)。可以选择同时删除 Docker 镜像，以及让 acme.sh 不再续期 MScript 申请的证书；acme.sh 中的其它证书不会被处理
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
cd ~ && rm -rf MScript-main main.zip
```

</details>

## 🔒 安全建议

1. **定期更新** - 保持系统、脚本和 Mihomo 内核最新版本
2. **强密码** - 使用复杂的密码/UUID(留空时程序会随机生成)
3. **防火墙** - 只开放必要端口
4. **监控日志** - 定期检查异常访问
5. **备份配置** - 定期备份 `/root/.config/mihomo` 目录(其中的 `mscript/state.yaml` 含有密码和密钥)
6. **订阅链接** - 优先使用域名证书或 IP 证书；订阅链接不要公开分享，泄露后在订阅管理中修改访问路径

## 📝 更新日志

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

v2.1.0 新增的协议和功能已使用 Mihomo v1.19.35 进行端到端测试(服务端配置加载、客户端连通)；Docker 部署和 acme.sh 正式证书流程尚未在真实服务器上完整测试，欢迎反馈问题。

v3.1.0 的订阅服务器已在本机用真实的 HTTPS 连接测试(下载、404、修改后自动生效、age 加密内容可解密)，age 加密通过 age 官方测试向量验证；IP 证书和域名证书的实际申请、各客户端对 age 加密订阅的支持尚未实测，欢迎反馈问题。

v3.0.0 的安装脚本和终端界面已在 Ubuntu 22.04.5 LTS 上实际运行验证，生成的节点配置与 v2.1.0 逐字一致；配置模块生成的配置尚未用真实的 Mihomo 实测，部署到真实服务器(systemd / Docker、acme.sh)的完整流程尚未实测，欢迎反馈问题。

## 📄 下一步计划

1. 听取反馈，及时解决存在的 BUG。
2. ~~改用终端图形界面(TUI)~~ (v3.0.0 已完成)
3. ~~服务端分流：出站代理、代理组、规则集合(Geo / SukkaW 预设、自定义、手写)与规则编辑，选择分流到哪个代理组即可自动生成规则~~ (v3.0.0 已完成)
4. ~~DNS、常规设置等其它模块的配置；生成完整的客户端配置~~ (v3.0.0 已完成)
5. ~~订阅链接：HTTPS 订阅、二维码、age 加密~~ (v3.1.0 已完成)
6. 客户端 Profile：在 MScript 中管理客户端自己的配置文件

## 📧 联系方式

- Issue: [GitHub Issues](https://github.com/uwaru/MScript/issues)

---

<div align="center">

**如果这个项目对你有帮助,请给个 ⭐ Star 支持一下!**

Made with ❤️ by [uwaru]

</div>
