# MScript - 基于 Mihomo 的服务端多协议一键部署脚本

<div align="center">

**一键部署多种代理协议的自动化脚本**

</div>

---

## 📖 简介

MScript 是一个基于 [Mihomo](https://github.com/MetaCubeX/mihomo) 的服务端多协议部署管理工具，提供友好的交互式界面，支持一键部署和管理 13 种代理协议。所有协议都以 Mihomo listener 的形式运行，可以同时部署多个；安装完成后直接输出可导入客户端的配置。无需复杂配置，适合新手和进阶用户。

## ✨ 功能特性

- 🚀 **一键部署** - 自动下载 Mihomo、申请证书、生成密钥和配置
- ⚒️ **部署方式"双料特工"** - Systemd 和 Docker 双模式
- 🔧 **多协议支持** - 支持 13 种主流代理协议，可同时部署多个
- 🎯 **多种安全模式** - TLS(可选 ECH)、Reality、ShadowTLS v3 / JLS / Restls 伪装任你选择
- 🚚 **多种传输层** - WebSocket / gRPC / XHTTP，可套 CDN
- 🔒 **证书管理** - 自动申请和续期 SSL 证书，按域名分开存放
- 📊 **服务管理** - 内置服务状态、重启、日志查看，自动识别 Systemd / Docker 部署
- 🎨 **友好界面** - 清晰的菜单和详细的提示信息，进阶功能均为可选项、默认关闭
- 📋 **多格式输出** - YAML、Compact、URI(分享链接) 三种配置格式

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

² 分享链接只在常见格式能表达的模式下输出(如 Vless 的 TLS/Reality、ShadowSocks 的直连/simple-obfs)。ECH、TLS 伪装等进阶参数只包含在 YAML 配置中，所有协议都会输出 YAML 和 Compact 格式。

**客户端要求**：新协议和新功能(ECH、XHTTP、JLS、Restls、Sudoku、ShadowQUIC、TrustTunnel、Snell v6 等)需要客户端使用较新版本的 Mihomo 内核，推荐直接导入 YAML 配置。

## 🚀 快速开始

### 系统要求

- **操作系统**：Ubuntu 20.04+、Debian 10+、Rocky / AlmaLinux 9+、Fedora、Arch Linux、Alpine Linux
- **Python**：3.7 或更高版本(Ubuntu 18.04、CentOS 7、RHEL 8 系自带的 Python 3.6 无法运行，需要先自行安装更新的 Python)
- **权限**：Root 用户权限
- **架构**：x86_64、ARM64、ARMv7、ARMv6
- **网络**：能够访问 GitHub 和证书颁发机构(Let's Encrypt)；Docker 部署还需要能拉取 Docker 镜像

### 一键安装

1. 回到用户目录，下载仓库并进入工作目录(如果提示找不到 unzip，请先用 `apt install unzip` 等命令安装)

```bash
cd ~ && wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main
```

2. 安装依赖(会创建 Python 虚拟环境 `mscript-env`)

```bash
bash install_dependencies.sh
```

3. 运行主程序(以后每次使用都通过 `run.sh` 启动，它会自动激活虚拟环境)

```bash
bash run.sh
```

**注意：若要选择使用自签证书，请在一开始的输入域名处输入服务器 IP。若有自签任意域名证书需求，请在最后导入客户端配置后自行将服务器地址从你自签的域名改为 IP，并在 SNI 处填写你之前输入的域名。**

### 更新脚本

删除旧的脚本目录后重新下载即可。已部署的协议、配置和证书都保存在 `/root/.config/mihomo`，不会受影响。

```bash
cd ~ && rm -rf MScript-main main.zip
```

```bash
wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main && bash install_dependencies.sh
```

> 如果下载时提示 `main.zip: No such file or directory` / `Cannot write to 'main.zip'`，说明当前终端所在的目录已经被删除，先执行 `cd ~` 再重新下载。

### 升级 Mihomo 内核

检测到本机已安装 Mihomo 时，脚本不会自动升级它。新协议需要 Mihomo v1.19.35 及以上，可以用 `mihomo -v` 查看当前版本。

**Systemd 部署**：删除旧程序后，在脚本中重新安装任意一个已部署的协议，脚本会自动下载最新版并重启服务：

```bash
rm -f /usr/local/bin/mihomo
```

**Docker 部署**：拉取最新镜像并重建容器：

```bash
cd /root/.config/mihomo && docker compose pull && docker compose up -d
```

## 手动安装依赖

如果一键安装失败，可以手动安装。Python 包(`sh`、`pyyaml`)统一安装在虚拟环境中，见最后的「创建虚拟环境」。

### Ubuntu/Debian 系统

```bash
# 更新软件源
apt update

# 安装系统依赖
apt install -y curl wget gzip openssl uuid-runtime socat git unzip python3 python3-pip

# 安装 Python 虚拟环境支持（重要！）
apt install -y python3-venv
```

### CentOS/RHEL 系统

```bash
# 安装系统依赖(RHEL 9 系; 8 系请先安装 python39 等 3.7 以上版本)
dnf install -y curl wget gzip openssl util-linux socat git unzip tar python3 python3-pip

# 如果 python3 -m venv 不可用，安装 virtualenv
dnf install -y python3-virtualenv
```

### Fedora 系统

```bash
# 更新系统
dnf upgrade -y

# 安装系统依赖
dnf install -y curl wget gzip openssl util-linux socat git unzip python3 python3-pip
```

### Arch Linux 系统

```bash
# 同步并更新系统
pacman -Syu --noconfirm

# 安装系统依赖(Arch 的 Python 已包含 venv 模块)
pacman -S --noconfirm curl wget gzip openssl util-linux socat git unzip python python-pip
```

### Alpine Linux 系统

```bash
# 更新软件源
apk update

# 安装系统依赖(Alpine 的 Python3 已包含 venv 模块)
apk add --no-cache curl wget gzip openssl util-linux socat git unzip python3 py3-pip
```

### 验证安装

```bash
# 检查 Python 版本（需要 3.7+）
python3 --version

# 检查 venv 模块是否可用
python3 -m venv --help

# 检查其他工具
curl --version
git --version
uuidgen --version
```

### 创建虚拟环境（在 MScript-main 目录中）

```bash
cd ~/MScript-main

# 创建虚拟环境
python3 -m venv mscript-env

# 激活虚拟环境
source mscript-env/bin/activate

# 在虚拟环境中安装 Python 包
pip install sh pyyaml

# 退出虚拟环境
deactivate
```

## 📚 使用说明

### 使用流程

1. **启动程序**

   ```bash
   bash run.sh
   ```

2. **主菜单**

   - `1` - 安装协议
   - `2` - 卸载 Mihomo 及删除相关配置文件
   - `3` - 查看服务状态
   - `4` - 重启服务
   - `5` - 查看日志
   - `6` - 查看/删除已部署的协议
   - `0` - 退出程序

3. **选择协议**

   | 编号 | 协议             | 编号 | 协议        |
   | ---- | ---------------- | ---- | ----------- |
   | 1    | AnyTLS           | 8    | Shadowsocks |
   | 2    | Vless            | 9    | VMess       |
   | 3    | Mieru            | 10   | Snell       |
   | 4    | TUIC V5          | 11   | Sudoku      |
   | 5    | Hysteria2        | 12   | ShadowQUIC  |
   | 6    | Trojan           | 13   | TrustTunnel |
   | 7    | VLESS Encryption |      |             |

4. **配置参数**(不同协议会略有差异，带「默认」的选项直接回车即可)

   - **部署方式**：Systemd 或 Docker
   - **安全模式**：TLS / Reality / TLS 伪装 / 无 TLS(视协议而定)
   - **域名、证书、邮箱**：TLS 模式需要；可选启用 ECH
   - **传输层**：TCP / WebSocket / gRPC / XHTTP(视协议而定)
   - **多路复用**：可选 sing-mux 和 TCP Brutal
   - **端口**：留空随机生成
   - **密码/UUID**：留空自动生成

5. **获取配置**

   - 安装完成后会显示 YAML、Compact 和分享链接(支持的协议)三种格式的客户端配置
   - 复制到客户端即可使用

### 多协议共存

多个协议可以同时部署在同一个 Mihomo 上：

- 每装一个协议，会在 `config.yaml` 中新增一条 listener；重装同一协议只替换它自己那条，其它协议不受影响
- 端口与已部署的协议冲突时会提示换一个；TCP 协议与 UDP 协议(如 Vless 与 Hysteria2)可以共用同一个端口号
- 不同协议可以使用不同的域名和证书，证书按域名分开存放
- 主菜单 `6` 可以查看已部署的协议，并删除不需要的协议

### 安全模式

#### TLS 模式

- ✅ 使用真实域名和 SSL 证书，兼容性好
- ✅ 可选启用 ECH(Encrypted Client Hello)，加密握手中的真实域名
- ⚠️ 需要域名并解析到服务器
- ⚠️ 申请正式证书需要开放 80 端口(证书验证)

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
- 自动续期，续期后自动重启 Mihomo 加载新证书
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
- 经过 CDN 时，客户端的服务器地址要改成 CDN 上的域名，并按 CDN 要求设置 Host/SNI；服务端端口需要是 CDN 支持回源的端口

### 可选功能

以下功能在安装过程中逐项询问，默认都是关闭的：

- **ECH**：TLS 模式下可选。外层 SNI 是明文可见的域名(默认 `cloudflare-ech.com`)，真实域名被加密在内层；客户端配置会自动带上 `ech-opts`
- **多路复用(sing-mux)**：Vless(未启用 Vision 流控时)、Trojan、VMess、ShadowSocks、Vless Encryption 可选
- **TCP Brutal**：在多路复用的基础上按设定带宽强行发送，适合丢包严重的线路。⚠️ 需要服务器安装 [tcp-brutal](https://github.com/apernet/tcp-brutal) 内核模块，未安装时客户端将无法连接
- **bbr-profile**：TUIC、Hysteria2、ShadowQUIC、TrustTunnel 可选 BBR 激进程度(standard / conservative / aggressive)
- **Hysteria2**：Salamander 混淆；不启用混淆时可设置 HTTP/3 伪装站(反向代理一个网站或本地静态目录)；可选忽略客户端带宽
- **AnyTLS**：可从文件读取自定义 padding-scheme，由服务端下发给客户端
- **Mieru**：可设置 traffic-pattern(服务端与客户端需一致)、强制 user hint、客户端多路复用级别
- **ShadowSocks**：多用户(2022 方法下客户端密码为 `服务器PSK:用户PSK`)；simple-obfs、ShadowTLS v3、JLS、Restls、KCP 传输
- **Snell**：v4/v5/v6；v4/v5 额外输出 Surge 配置行

### 密钥生成

Reality、Vless Encryption、ECH、Sudoku 的密钥通过 `mihomo generate` 生成：Systemd 部署时使用本机的 Mihomo；Docker 部署时使用 Mihomo 镜像生成，首次会拉取镜像。

## 🔧 服务管理

主菜单的「查看服务状态」「重启服务」「查看日志」会自动识别部署方式，也可以直接使用以下命令。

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
- **Mihomo 程序**(Systemd 部署)：`/usr/local/bin/mihomo`
- **服务文件**(Systemd 部署)：`/etc/systemd/system/mihomo.service`
- **Compose 文件**(Docker 部署)：`/root/.config/mihomo/docker-compose.yml`

### 防火墙设置

安装完成后脚本会提示需要开放的端口和协议(TCP/UDP)。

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

以下为脚本输出的客户端配置示例(已替换为示例值)。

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

A: 请检查:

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

A:

1. 编辑配置文件: `nano /root/.config/mihomo/config.yaml`
2. 修改对应 listener 的 `port` 字段
3. 重启服务: 主菜单 `4`，或 `systemctl restart mihomo` / `docker restart mihomo`
4. 更新防火墙规则，并修改客户端配置中的端口

也可以在脚本中重新安装该协议，输入新的端口。

</details> <details> <summary><b>Q: 服务无法启动怎么办?</b></summary>

A: 查看日志排查:

```bash
journalctl -u mihomo -n 50
```

Docker 部署使用 `docker logs --tail 50 mihomo`。

常见原因:

- 端口被占用
- 配置文件格式错误
- 证书文件不存在
- Mihomo 版本过旧，不认识新协议的配置(见[升级 Mihomo 内核](#升级-mihomo-内核))

</details> <details> <summary><b>Q: 客户端提示不支持某个协议或字段怎么办?</b></summary>

A: 新协议和新功能需要较新版本的 Mihomo 内核，请升级客户端或其内核。分享链接只包含常见参数，使用 ECH、TLS 伪装等功能时请导入 YAML 配置。

</details> <details> <summary><b>Q: 启用 TCP Brutal 后客户端连不上?</b></summary>

A: TCP Brutal 需要服务器安装 [tcp-brutal](https://github.com/apernet/tcp-brutal) 内核模块。可以先安装内核模块，或重新安装该协议并关闭 TCP Brutal(保留多路复用即可)。

</details> <details> <summary><b>Q: 下载脚本时提示 Cannot write to 'main.zip'?</b></summary>

A: 当前终端所在的目录已经被删除(例如在其它终端删除了 MScript-main)。先执行 `cd ~` 回到用户目录，再重新下载。

</details> <details> <summary><b>Q: 如何完全卸载?</b></summary>

A:

1. 使用脚本卸载功能(推荐，主菜单 `2`)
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

3. 如需完全删除脚本文件，请在用户目录下运行如下命令

```bash
cd ~ && rm -rf MScript-main main.zip
```

</details>

## 🔒 安全建议

1. **定期更新** - 保持系统、脚本和 Mihomo 内核最新版本
2. **强密码** - 使用复杂的密码/UUID(留空时脚本会随机生成)
3. **防火墙** - 只开放必要端口
4. **监控日志** - 定期检查异常访问
5. **备份配置** - 定期备份 `/root/.config/mihomo` 目录

## 📝 更新日志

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

## 📄 开源协议

本项目采用 MIT 协议 - 详见 [LICENSE](LICENSE) 文件

## 🙏 致谢

- [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo) - 核心代理程序([文档](https://wiki.metacubex.one/))
- [acmesh-official/acme.sh](https://github.com/acmesh-official/acme.sh) - SSL 证书管理
- [Let's Encrypt](https://letsencrypt.org/) - 免费 SSL 证书
- [Mihomo Scripts](https://github.com/iahfdoa/mihomo-scripts) - 本项目部分代码引用自该项目
- [Claude ](https://claude.ai/)- 特别鸣谢！天下才共一石，Claude 独得 9.5 斗，我得 0.5 斗

## ⚠️ 免责声明

本工具仅供学习交流使用,请遵守当地法律法规。使用本工具产生的任何后果由使用者自行承担。

代码基本为 AI 生成，文档也为 AI 生成。本人代码能力较弱，BUG 反馈后处理较慢请见谅。我可以保证截止代码完成时代码中每一个模块均实际测试过（在 Ubuntu22.04.5 LTS 环境下）。我主要是做一个抛砖引玉的工作，希望有大佬能帮助完善该脚本。

v2.1.0 新增的协议和功能已使用 Mihomo v1.19.35 进行端到端测试(服务端配置加载、客户端连通)；Docker 部署和 acme.sh 正式证书流程尚未在真实服务器上完整测试，欢迎反馈问题。

## 📄 下一步计划

1. 听取反馈，及时解决存在的 BUG。
2. ~~进一步组织代码，将协议部署模块类目前共有的一些方法提升到基类里。~~ (v2.1.0 已完成)
3. ~~通过转为使用 pyyaml 生成配置文件等操作使代码更易读且更便于维护。~~ (v2.0.0 已完成)
4. ~~添加 shadowsocks 等协议的支持。~~ (v2.1.0 已完成)
5. ~~添加对 Docker 部署的支持。~~ (v2.0.0 已完成)
6. ......

## 📧 联系方式

- Issue: [GitHub Issues](https://github.com/uwaru/MScript/issues)

---

<div align="center">

**如果这个项目对你有帮助,请给个 ⭐ Star 支持一下!**

Made with ❤️ by [uwaru]

</div>
