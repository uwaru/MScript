# MScript/M-TUI - Server-side Multi-protocol One-click Deployment Script/Panel Based on Mihomo

<p align="center"><b>English</b> | <a href="README.ru.md">Русский</a> | <a href="README.fa.md">فارسی</a> | <a href="README.zh-Hant.md">繁體中文</a> | <a href="README.md">简体中文</a></p>

<div align="center">

**A terminal panel for one-click deployment of multiple proxy protocols and visual management of routing and configuration**

![Home](screenshots/en/dashboard.png)

</div>

---

## 📖 Introduction

MScript (M-TUI) is a server-side multi-protocol deployment and management panel based on [Mihomo](https://github.com/MetaCubeX/mihomo). It runs in an SSH terminal yet offers an experience close to a graphical interface: real-time status cards, traffic trend charts, protocol cards, routing tree diagrams and a command palette, all operable with arrow keys and the mouse.

- **Deployment**: One-click deployment and management of 13 proxy protocols. All protocols run as Mihomo listeners, and several can be deployed at the same time. After deployment, the client configuration, share links and QR codes that can be imported directly are provided.
- **Routing and configuration**: Visually edit modules such as outbound proxies, proxy groups, rule sets (Geo / SukkaW presets), rules, DNS, TUN and sniffing. The routing wizard generates rules once you pick a rule set and an outbound. Changes are previewed as a diff and validated with `mihomo -t` before being applied, and can be reverted at any time.
- **Clients and subscriptions**: Generate a complete, directly importable client configuration from deployed nodes in one step, and publish it as an HTTPS **subscription link** (domain certificate / IP certificate / self-signed certificate, optional age encryption). Scan the QR code to import.

No complex configuration is required, suitable for both beginners and advanced users.

## ✨ Features

- 🚀 **One-click deployment** - Automatically downloads Mihomo, obtains certificates, and generates keys and configuration
- 🖥️ **Terminal graphical interface** - Operated with arrow keys/mouse. Forms automatically show the fields to fill in based on the selected protocol and options, and input errors are flagged immediately
- ⚒️ **"Dual-mode" deployment** - Both Systemd and Docker modes
- 🔧 **Multi-protocol support** - Supports 13 mainstream proxy protocols. Several can be deployed at once, and multiple nodes of the same protocol are also possible
- 🎯 **Multiple security modes** - Choose from TLS (optional ECH), Reality, and ShadowTLS v3 / JLS / Restls camouflage
- 🚚 **Multiple transport layers** - WebSocket / gRPC / XHTTP, which can be placed behind a CDN
- 🔒 **Certificate management** - Automatically obtains and renews SSL certificates, stored separately by domain name
- 📋 **Node details** - View each node's YAML, Compact format, share link and QR code at any time, with one-click copy
- 🔀 **Server-side routing** - Outbound proxies (WARP, etc., importable via share links/subscriptions), proxy collections, proxy groups, rule sets (Geo / SukkaW presets), rules and sub-rule editing. The routing wizard generates rules once you pick a rule set and an outbound
- 🧩 **Other modules** - DNS (fake-ip / redir-host templates), general settings, TUN, sniffing, plus YAML editing of any top-level configuration
- 🔗 **Subscription links** - Publish the client configuration as an HTTPS subscription link and QR code: domain certificate, IP certificate or self-signed certificate, with custom or random access paths and optional age encryption. The configuration file a subscription points to and its settings can be changed at any time
- 📦 **Client configuration** - Generate a complete, directly importable client configuration from deployed nodes in one step (proxy groups, routing rules, DNS, TUN)
- ✅ **Validate before applying** - Changes enter a draft first, and are written only after the diff preview and `mihomo -t` validation pass. Supports hot reload and undo from backups
- 💾 **Configuration safety** - When modifying `config.yaml`, comments and hand-written content are preserved, and an automatic backup is made before every change
- 📊 **Service management** - Running status, restart, live logs and uninstall, with automatic detection of Systemd / Docker deployments
- 📈 **Live visualization** - A one-line status summary on the home page; braille traffic chart, per-node listening status and live rates; a live connections page sorted by rate with outbound chains; top destinations and outbounds in the logs; current selection and latency for proxy groups
- 🎨 **Interface and motion** - Dark, day and high-contrast themes; screen transitions, data transitions, status animations and a deployment success effect; reduce or turn off motion in `F3` interface settings; not sure which protocol to deploy? Press `h` and answer 3 questions for a recommendation

## 🖼️ Interface Preview

> Screenshots use sample data (sample IPs, sample domains, fictional hostnames and running status).

| Deployment wizard: protocol cards, marking transport layer, certificate, Reality and CDN | Deployment complete: step checklist and detailed log, QR code can be displayed directly |
| :---: | :---: |
| ![Choose protocol](screenshots/en/protocols.png) | ![Deployment complete](screenshots/en/deploy-done.png) |
| **Routing overview: inbound → rules → outbound → proxy, at a glance** | **Routing wizard: pick rule sets and an outbound, rules are generated automatically** |
| ![Routing overview](screenshots/en/overview.png) | ![Routing wizard](screenshots/en/wizard.png) |
| **Configuration modules: grouped cards for routing, outbound and basic settings** | **Live logs: colored by level, with rules and outbounds highlighted** |
| ![Configuration modules](screenshots/en/modules.png) | ![Live logs](screenshots/en/logs.png) |
| **Command palette (Ctrl+P): search for and jump to any feature** | **Subscription links: HTTPS subscription + QR code, optional age encryption** |
| ![Command palette](screenshots/en/palette.png) | ![Subscription links](screenshots/en/subscription-result.png) |
| **Live connections: destination, node, outbound chain and rate of every connection** | **Help me choose: answer 3 questions to get a suitable protocol** |
| ![Live connections](screenshots/en/connections.png) | ![Help me choose](screenshots/en/advice.png) |

## 🌐 Supported Protocols

The server requires Mihomo v1.19.35 or newer (a fresh install automatically installs the latest version; for an existing older version, see [Upgrading the Mihomo core](#upgrading-the-mihomo-core)).

| Protocol             | TLS mode | Reality | TLS camouflage¹ | Share link²      | Features                                                    |
| -------------------- | -------- | ------- | --------------- | ---------------- | ----------------------------------------------------------- |
| **AnyTLS**           | ✅ ECH   | ❌      | ✅              | ✅               | Secure TLS-encrypted protocol, customizable padding-scheme  |
| **Vless**            | ✅ ECH   | ✅      | ✅              | ✅               | xtls-rprx-vision flow control, WS/gRPC/XHTTP transport, sing-mux |
| **Trojan**           | ✅ ECH   | ✅      | ✅              | ✅               | Disguised as HTTPS traffic, WS/gRPC transport, sing-mux     |
| **VMess**            | ✅ ECH   | ✅      | ✅              | ✅               | Can also be used without TLS, WS/gRPC transport, sing-mux   |
| **Mieru**            | ❌       | ❌      | ❌              | ❌               | Simple and lightweight proxy protocol, optional traffic-pattern |
| **TUIC V5**          | ✅ ECH   | ❌      | ❌              | ✅               | High-performance proxy based on QUIC, optional bbr-profile  |
| **Hysteria2**        | ✅ ECH   | ❌      | ❌              | ✅               | Optimized for unstable networks, Salamander obfuscation, HTTP/3 masquerade site |
| **Vless Encryption** | ❌       | ❌      | ❌              | ❌               | Post-quantum secure encryption protocol, WS/gRPC/XHTTP transport |
| **ShadowSocks**      | ❌       | ❌      | ✅              | ✅               | 2022 / legacy encryption, multi-user, simple-obfs / KCP     |
| **Snell**            | ❌       | ❌      | ✅              | Surge config line | v4/v5/v6, http/tls obfuscation                              |
| **Sudoku**           | ❌       | ❌      | ❌              | ❌               | ED25519 key pair, HTTP camouflage (can pass through CDN)    |
| **ShadowQUIC**       | ❌       | ❌      | Built-in JLS    | ❌               | QUIC + JLS camouflage, no certificate required              |
| **TrustTunnel**      | ✅ ECH   | ❌      | ❌              | ❌               | HTTP/2 + HTTP/3                                             |

¹ TLS camouflage: ShadowTLS v3 / JLS / Restls, which borrow the TLS handshake of a real website and require no domain or certificate.

² Share links are only output for modes that common formats can express (such as Vless TLS/Reality, and ShadowSocks direct/simple-obfs). Advanced parameters such as ECH and TLS camouflage are only included in the YAML configuration. All protocols provide YAML and Compact formats.

**Client requirements**: New protocols and features (ECH, XHTTP, JLS, Restls, Sudoku, ShadowQUIC, TrustTunnel, Snell v6, etc.) require the client to use a newer Mihomo core. Importing the YAML configuration is recommended.

## 🚀 Quick Start

### System Requirements

- **Operating system**: Linux, such as Ubuntu 20.04+, Debian 10+, Rocky / AlmaLinux 9+, Fedora, Arch Linux, Alpine Linux
- **Python**: Does not need to be installed in advance. The install script uses [uv](https://github.com/astral-sh/uv) to download Python 3.12 and places it in the script directory, without affecting the system's Python
- **Permissions**: Root user privileges
- **Architecture**: x86_64, ARM64, ARMv7
- **Terminal**: An SSH terminal that supports UTF-8 (such as Windows Terminal, iTerm2, Xshell, FinalShell). The VNC console on a VPS web page may not display correctly
- **Network**: Must be able to access GitHub, PyPI and the certificate authority (Let's Encrypt); Docker deployment also needs to be able to pull Docker images

### One-click Installation

1. Return to the user's home directory, download the repository and enter the working directory (if it reports that unzip cannot be found, first install it with a command such as `apt install unzip`)

```bash
cd ~ && wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main
```

2. Install dependencies: install system dependencies (curl, openssl, socat, cron, etc.) and create the Python 3.12 virtual environment `mscript-env` in the script directory

```bash
bash install_dependencies.sh
```

3. Start the program (use `run.sh` to start it every time from now on)

```bash
bash run.sh
```

On first launch MScript asks you to choose the interface language (English, Русский, فارسی, 繁體中文, 简体中文). Switch it later on any page with `F2`, or start with `bash run.sh --language en`. The install script follows the system `LANG`; override it with `MSCRIPT_LANG=ru bash install_dependencies.sh`.

### Updating the Script

Delete the old script directory and download it again. Deployed protocols, configuration, certificates, node records and configuration backups are stored in `/root/.config/mihomo` and are not affected.

```bash
cd ~ && rm -rf MScript-main main.zip
```

```bash
wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main && bash install_dependencies.sh
```

> If downloading reports `main.zip: No such file or directory` / `Cannot write to 'main.zip'`, the directory the current terminal is in has been deleted. Run `cd ~` first, then download again.

### Upgrading the Mihomo core

When an installed Mihomo is detected on the machine, the script does not upgrade it automatically. New protocols require Mihomo v1.19.35 or above. You can check the current version with `mihomo -v` (it is also shown on the home page).

**Systemd deployment**: After deleting the old program, redeploy any node in the program (keeping the node name unchanged replaces it). The latest version is downloaded automatically and the service is restarted:

```bash
rm -f /usr/local/bin/mihomo
```

**Docker deployment**: Pull the latest image and recreate the container:

```bash
cd /root/.config/mihomo && docker compose pull && docker compose up -d
```

## Manual Dependency Installation

If the one-click installation fails, you can install manually.

### System Dependencies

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

### Python Virtual Environment (inside the MScript-main directory)

```bash
cd ~/MScript-main

# Install uv into .uv/bin under the script directory
curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=$PWD/.uv/bin UV_NO_MODIFY_PATH=1 sh

# Create a Python 3.12 virtual environment and install dependencies
export UV_PYTHON_INSTALL_DIR=$PWD/.uv/python UV_CACHE_DIR=$PWD/.uv/cache
.uv/bin/uv venv --python 3.12 mscript-env
.uv/bin/uv pip install --python mscript-env/bin/python -r requirements.txt
```

## 📚 Usage Guide

### Home Page

After startup, you enter the home page:

- **One-line status**: the top of the page states the conclusion, such as "All good · 3 nodes online" or "1 node is not listening on its port"; when something is wrong the hint bar at the bottom turns yellow and suggests the next step
- **Status cards** (refresh every 2 seconds): service (running status, Mihomo version, uptime, memory usage), system (load, memory, boot duration and trends), real-time traffic (upload/download rate, connection count and braille traffic chart; requires the external controller to be enabled in "General settings"), node count
- **Node list**: name, protocol (fixed colour and letter code), port, listening status, live connections and rate, security layer; on the right is a preview of the selected node (server address, live rate, share link)
- **When there are no nodes yet**: recommended protocol cards are shown (such as Vless + Reality, which requires no domain). Selecting one enters deployment directly
- When the terminal is small, secondary content such as the logo and preview is hidden automatically, so 80×24 still works normally

| Key | Function |
| ---- | ---- |
| `n` | Deploy a node |
| `↑` `↓` + `Enter` | View node details |
| `c` / `y` | Copy the share link / client YAML of the selected node |
| `v` | Show the QR code of the selected node (scan with a phone to import) |
| `d` | Delete the selected node |
| `m` | Configuration modules (routing, outbound proxies, proxy groups, rules, DNS, client configuration, etc.) |
| `o` | Routing overview |
| `k` | Live connections: destination, node, outbound chain and rate of current connections; `s` changes the sort order, `/` filters |
| `s` | Service management |
| `l` | Live logs |
| `b` | Subscription links |
| `r` | Refresh |
| `q` | Quit |

Available on every page:

| Key | Function |
| ---- | ---- |
| `Ctrl+P` | Command palette: type a keyword to jump directly to any feature, protocol deployment, node or configuration module (e.g. `hy2`, `rules`, `logs`) |
| `?` | Keyboard shortcut help for the current page |
| `Ctrl+T` | Switch color theme (several built-in themes; the choice is saved) |
| `F2` | Switch interface language (English / Русский / فارسی / 繁體中文 / 简体中文); MScript restarts automatically |
| `F3` | Interface settings: theme, motion level (full / reduced / off), startup animation |
| `Esc` | Back |

The keys available on the current page are shown at the bottom of the screen, and you can also click with the mouse.

### Deploying a Node

1. **Choose a protocol**: The 13 protocols are displayed as cards, marking the transport layer (TCP/UDP), whether a certificate is required, whether Reality is supported, and whether it can be placed behind a CDN. Press `/` and type a keyword to filter (e.g. `udp`, `reality`, `cdn`); not sure which one to pick? Press `h` and answer 3 questions (domain or not, stable network or not, CDN or not) for a recommendation
2. **Fill in the form**: Only the fields relevant to the current options are shown (for example, after choosing Reality, certificate-related items are no longer shown). Items with a "default" value can be left unchanged
   - **Basic settings**: Deployment method (Systemd / Docker), node name, port (defaults to a random unused port)
   - **Security layer**: TLS / Reality / TLS camouflage / no TLS (depending on the protocol); TLS requires a domain, certificate type and email, with optional ECH
   - **Transport layer**: TCP / WebSocket / gRPC / XHTTP (depending on the protocol)
   - **Multiplexing**: Optional sing-mux and TCP Brutal
   - **Protocol parameters**: Leave password/UUID etc. blank to generate them automatically
3. **Confirm**: After clicking "Deploy", the runtime environment is checked and keys are generated, then the complete configuration is shown for confirmation. No configuration is modified before confirmation
4. **Deploy**: Obtain or generate certificates, write the configuration, and start the service. The left side shows the step checklist (the current step is animated); a progress bar is shown when downloading Mihomo, and the detailed log is on the right
5. **View the node**: After deployment completes, you can display the QR code directly, or open the node details to get the client configuration

**Note: In the generated client configuration, `server` is always the server's public IP, and the certificate domain is placed in SNI (`sni` / `servername`). Therefore self-signed certificates can use any domain, and the domain does not need to resolve to the server. When traffic passes through a CDN, fill in the CDN domain under "Access via CDN" in the deployment form (see [Transport layer](#transport-layer)).**

### Node Details

| Tab | Content |
| ---- | ---- |
| Overview | Node parameters, server address, deployment time; firewall opening command, service management commands, certificate location |
| Client YAML | Can be placed directly into the proxies of a client configuration |
| Compact | Single-line format |
| Share link / QR code | For protocols that support share links; mobile clients can scan directly |
| Surge format | Snell v4/v5 only |
| Server config | The listener of this node in `config.yaml` |

| Key | Function |
| ---- | ---- |
| `y` / `c` / `u` | Copy YAML / Compact / share link |
| `v` | QR code (use `←` `→` to switch when there are multiple links) |
| `g` | After the server's public IP changes, regenerate the client configuration with the new address |
| `n` | CDN settings: whether to access via CDN, CDN domain (WS / gRPC / XHTTP nodes) |
| `d` | Delete node |
| `Esc` | Back |

Copying uses the terminal's OSC 52 feature, which requires terminal support (Windows Terminal, iTerm2, kitty, etc.). If it is not supported, hold `Shift` and select text with the mouse to copy.

### Configuration Modules (Routing, Outbounds, DNS, etc.)

On the home page, press `m` to enter "Configuration modules", where you can edit the parts of `config.yaml` other than the listeners. All changes are first saved in a **draft**, and are written together after confirmation:

1. Make changes in the modules (multiple modules can be changed in succession). The "Configuration modules" page will indicate that there are unapplied changes
2. Press `a` to preview the diff: a line-by-line comparison of `config.yaml` before and after the changes is shown
3. The modified configuration is automatically validated with `mihomo -t` (for Docker deployments, the Mihomo image is used for validation). If validation fails, nothing is written
4. Write to `config.yaml` (an automatic backup is made before writing) and reload: Systemd deployments with the external controller enabled are hot-reloaded directly, otherwise the service is restarted
5. If you are not satisfied, you can restore to any point before a change in "Backups and undo"; press `x` to discard unapplied changes in the draft

| Module | Description |
| ---- | ---- |
| Routing wizard | Choose rule sets (presets or custom) → choose an outbound (existing proxy groups/proxies, DIRECT, REJECT, or create a new proxy group) → automatically generate `rule-providers` and `rules`. It can apply only to specified inbound nodes (`IN-NAME`) |
| Routing overview | Uses a tree diagram to show where "inbound → rules → outbound → proxy" leads, a bar chart shows the number of rules assigned to each outbound, and rules that reference non-existent outbounds are flagged |
| Outbound proxies | Outbounds used when the server accesses target websites, such as Cloudflare WARP or other servers. You can paste share links, base64 subscription content, or import YAML, or enter a subscription address for a one-time import. You can also create new ones from templates (WireGuard/WARP, SOCKS5, HTTP, SS, VLESS Reality, etc.) |
| Proxy collections | `proxy-providers`: a subscription address or local file, with optional filtering and health checks |
| Proxy groups | `select` / `url-test` / `fallback` / `load-balance`; members are ordered by the sequence in which they were selected |
| Rule sets | 50+ common preset rule sets: GeoSite / GeoIP (mrs format) from [MetaCubeX meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) and rule sets from [SukkaW](https://ruleset.skk.moe). You can also define custom addresses, local files, or write rules directly (inline) |
| Rules | Lists all rules and checks each one (format, whether referenced outbounds and rule sets exist, rules that never take effect after MATCH, duplicate rules). Add, edit, delete and reorder with a form or as text |
| Sub-rules | `sub-rules`, entered from the main rules using `SUB-RULE,(condition),sub-rule-name` |
| General settings | Run mode, log level, IPv6, external controller (needed for hot reload), Geo data, etc. |
| DNS | Edit with a form, or apply a redir-host / fake-ip template (overseas or domestic DNS) |
| TUN / Sniffing | Edit with a form |
| Other modules | Edit any top-level configuration in YAML, such as `hosts`, `tunnels`, `ntp` |
| Client configuration | Use the client configuration of deployed nodes to generate a **complete client configuration** (proxy groups, routing rules, DNS, TUN, sniffing), save it to `/root/.config/mihomo/mscript/exports/` or copy it. It can be imported directly into mihomo clients such as Clash Verge Rev, Mihomo Party and FlClash |
| Backups and undo | View the difference between each backup and the current configuration, and restore any one of them |

Common keys on list pages: `a` add, `e` / `Enter` edit, `y` edit as YAML, `d` delete (also cleans up references to it in proxy groups and rules; the list is shown before deletion), `[` `]` adjust order. When renaming, references in rules and proxy groups are updated together.

Routing example: send traffic for AI services such as OpenAI and Claude through WARP on the server

1. "Outbound proxies" → `a` → choose the WireGuard / WARP template and fill in the private key and address generated by wgcf
2. "Routing wizard" → for preset rule sets choose `geosite-openai`, `geosite-anthropic` (or `geosite-category-ai-!cn`) → for the outbound choose "Create new proxy group", name it `AI`, and select `WARP` and `DIRECT` as members → preview and generate
3. Return to "Configuration modules", press `a`, and after confirming the diff and validation results, write the changes

### 🔗 Subscription Links (Key Feature)

Turn the generated complete client configuration into an **HTTPS subscription link**: add the subscription (URL) in the client to import it in one step. Later, when the client configuration with the same name is regenerated on the server, the client can update the subscription to get the new configuration. Mobile clients can also scan the QR code directly. The subscription server is implemented using only the Python standard library and runs as the `mscript-sub` system service.

| Fill in subscription settings | Subscription link and QR code | Subscription management |
| :---: | :---: | :---: |
| ![New subscription](screenshots/en/subscription-form.png) | ![Subscription link](screenshots/en/subscription-result.png) | ![Subscription management](screenshots/en/subscription-manage.png) |

**Entry points**: After a node is deployed successfully, you are asked whether to generate a client configuration and create a subscription link. You can also do so at any time by pressing `b` on the home page, clicking "⇪ Subscription link", or from "Configuration modules → Subscription links" or the client configuration preview page (press `b`).

**Creation steps**

1. **Choose a certificate** (set when first creating; afterwards it can be changed on the subscription management page by pressing `s`)
   - **Domain certificate**: A Let's Encrypt trusted certificate. Requires a domain already resolving to the server's IP; if a certificate for the same domain was already requested for a node, it is reused directly
   - **IP certificate**: A short-lived Let's Encrypt certificate issued for a public IP (valid for about 6 days). acme.sh renews it automatically every 3 days. Requires acme.sh to support `--cert-profile` (MScript runs `acme.sh --upgrade` first)
   - **Self-signed certificate**: No domain required, but **the client must disable certificate verification when downloading the subscription** (if the client supports it). After disabling, there is a risk of the subscription being intercepted or tampered with by a man-in-the-middle. You will be asked to confirm again when choosing this option
   - Domain certificates and IP certificates both temporarily need port 80 to complete HTTP-01 validation (mihomo is temporarily stopped and restarted automatically afterwards)
2. **Configure the subscription**: name, which client configuration file to use, access path (Token; leave blank to generate a random path automatically), and the suggested update interval
3. **age encryption (optional)**: The subscription content is encrypted with [age](https://age-encryption.org) (ASCII armor format, X25519 keys). MScript can generate a key pair, or you can supply your own public key.
   - Decryption is supported from mihomo core v1.19.27 onwards: the main configuration uses the environment variable `CLASH_AGE_SECRET_KEY` or the startup parameter `-age-secret-key`, and `proxy-provider` uses the `age-secret-key` field
   - **First confirm that the client you use supports age-encrypted subscriptions.** Clients that do not support it will fail to import. A reminder is shown again when enabling it
4. **Complete**: Shows the subscription link, QR code and firewall opening command. When age encryption is enabled, the private key is shown (keep it safe and enter it into the client)

**Subscription management**: View all subscription links and the subscription server status (running state, address, certificate type and expiry date). `a` create new, `e` modify (change client configuration file, access path, update interval, encryption method), `d` delete (the link becomes invalid immediately), `v` QR code, `c` copy link, `k` view age private key, `s` server settings, `g` generate client configuration, `t` / `x` restart / stop the subscription server. Changes to a subscription take effect immediately without restarting the service; the new certificate is also loaded automatically after certificate renewal.

> The access path in a subscription link works like a password: anyone who knows the link can download a configuration containing all node keys, so do not leak it. If you suspect a leak, change the access path in subscription management to invalidate the old link.

### Multiple Protocols Coexisting

Multiple protocols can be deployed on the same Mihomo at the same time:

- Each deployed node adds one listener to `config.yaml`. The default node name is the fixed name of the protocol; deploying the same protocol again replaces the original listener. Change the node name to deploy multiple nodes of the same protocol
- If the port conflicts with a deployed node, a prompt appears in the form. TCP protocols and UDP protocols (such as Vless and Hysteria2) can share the same port number
- Different protocols can use different domains and certificates, and certificates are stored separately by domain
- Everything else in `config.yaml` (hand-written configuration, comments) remains unchanged. Before every change, a backup is made to `/root/.config/mihomo/mscript/backups/` (the latest 20 are kept)

### Security Modes

#### TLS Mode

- ✅ Uses a real domain and SSL certificate, with good compatibility
- ✅ Optionally enable ECH (Encrypted Client Hello) to encrypt the real domain in the handshake
- ⚠️ Requires a domain resolving to the server
- ⚠️ Requesting a trusted certificate requires opening port 80 (certificate validation), and Mihomo is temporarily stopped during the request

#### Reality Mode

- ✅ No domain or certificate required; traffic masquerades as that of another website, making it more covert
- ✅ The camouflage domain can include a port, such as `example.com:8443` (default 443)
- ⚠️ Requires client support for Reality

#### TLS Camouflage Mode (ShadowTLS v3 / JLS / Restls)

- ✅ No domain or certificate required; borrows the TLS handshake of a real website
- ✅ ShadowTLS v3: the handshake is completed by a real website, recommended
- ✅ JLS: connections that fail authentication are transparently forwarded to a real website
- ✅ Restls: disguised as TLS 1.3 traffic of a real website
- ⚠️ The camouflage target must be a real HTTPS website that supports TLS 1.3, and the server must be able to reach it

#### No TLS (VMess and similar only)

- Relies only on the protocol's own encryption; suitable for placing behind a CDN or reverse proxy

### Certificate Options

#### Trusted Certificate (Recommended)

- Automatically requests a Let's Encrypt certificate using acme.sh
- Automatic renewal (relies on cron); Mihomo is automatically restarted after renewal to load the new certificate
- No additional client configuration required

#### Self-signed Certificate

- Quickly generated, no domain required
- The client needs to set `skip-cert-verify: true`
- Suitable for test environments

### Transport Layer

| Transport layer | Supported protocols | Description |
| --------- | ----------------------------------- | ---------------------------------------- |
| TCP       | All                                 | Default, direct connection               |
| WebSocket | Vless, Trojan, VMess, Vless Encryption | Can be placed behind a CDN            |
| gRPC      | Vless, Trojan, VMess, Vless Encryption | Can be placed behind a CDN            |
| XHTTP     | Vless, Vless Encryption             | Can be placed behind a CDN               |

- The xtls-rprx-vision flow control for Vless is only enabled over the TCP transport; it is turned off automatically when another transport layer is selected
- Reality mode does not support WebSocket; TLS camouflage mode only supports TCP
- **Access via CDN**: When WS / gRPC / XHTTP is selected and the security layer is TLS or no TLS, the form has an "Access via CDN" switch. It is off by default, and the client connects directly to the server IP. When enabled, enter the CDN domain (proxying must be enabled for this domain in the CDN, with origin pointing to the local port). The client's server, SNI and Host all use this domain, and certificate verification is enabled (the CDN provides the certificate). After deployment, you can press `n` in node details at any time to enable, disable or change the CDN domain. This only affects the client configuration; the server side is unchanged
- The server port must be one that the CDN supports for origin pulling (e.g. Cloudflare: for TLS nodes use 443, 2053, 2083, 2087, 2096, 8443; for no-TLS nodes use 80, 8080, 8880, 2052, 2082, 2086, 2095)

### Optional Features

The following features are set in the deployment form and are all off by default:

- **ECH**: Optional in TLS mode. The outer SNI is a plaintext visible domain (default `cloudflare-ech.com`), and the real domain is encrypted in the inner layer. The client configuration automatically includes `ech-opts`
- **Multiplexing (sing-mux)**: Optional for Vless (when the Vision flow control is not enabled), Trojan, VMess, ShadowSocks, Vless Encryption
- **TCP Brutal**: Built on top of multiplexing, it sends at a set bandwidth forcibly, suitable for lines with severe packet loss. ⚠️ Requires the [tcp-brutal](https://github.com/apernet/tcp-brutal) kernel module on the server. If it is not installed, clients will not be able to connect (the confirmation page before deployment will warn about this)
- **bbr-profile**: Optional BBR aggressiveness for TUIC, Hysteria2, ShadowQUIC, TrustTunnel (standard / conservative / aggressive)
- **Hysteria2**: Salamander obfuscation. When obfuscation is not enabled, an HTTP/3 masquerade site can be set (reverse-proxy a website or a local static directory); ignoring client bandwidth is optional
- **AnyTLS**: A custom padding-scheme can be read from a file and delivered to clients by the server
- **Mieru**: traffic-pattern can be set (must match on server and client), force user hint, and client multiplexing level
- **ShadowSocks**: Multi-user (under the 2022 method, the client password is `server PSK:user PSK`); simple-obfs, ShadowTLS v3, JLS, Restls, KCP transport
- **Snell**: v4/v5/v6; v4/v5 additionally provide a Surge configuration line

### Key Generation

Keys for Reality, Vless Encryption, ECH and Sudoku are generated with `mihomo generate`: for Systemd deployments the local Mihomo is used; for Docker deployments the Mihomo image is used to generate them, and the image is pulled on first use.

## 🔧 Service Management

In MScript, press `s` to enter service management (status, restart, uninstall), and press `l` to view live logs. Logs are colored by level, and the target, matched rule and outbound in connection logs are highlighted. `/` filters by keyword, `w` shows only warnings and errors, `p` pauses/resumes, and `c` clears the screen.

You can also use the following commands directly:

### Systemd Deployment

```bash
# Check service status
systemctl status mihomo

# Start / stop / restart the service
systemctl start mihomo
systemctl stop mihomo
systemctl restart mihomo

# View live logs
journalctl -u mihomo -f

# View recent logs
journalctl -u mihomo -n 100
```

### Docker Deployment

```bash
# Check container status
docker ps -a --filter name=mihomo

# Start / stop / restart the container
docker start mihomo
docker stop mihomo
docker restart mihomo

# View live logs
docker logs -f mihomo
```

The Docker deployment uses the `metacubex/mihomo:latest` image, runs in host network mode, and mounts `config.yaml` and the certificate directory read-only.

### File Locations

- **Configuration file**: `/root/.config/mihomo/config.yaml`
- **Certificate files**: `/root/.config/mihomo/certs/<domain>.crt` (stored separately by domain)
- **Private key files**: `/root/.config/mihomo/certs/<domain>.key`
- **Node records**: `/root/.config/mihomo/mscript/state.yaml` (deployment parameters and client configuration of each node)
- **Configuration backups**: `/root/.config/mihomo/mscript/backups/`
- **Exported client configurations**: `/root/.config/mihomo/mscript/exports/` (the files served by subscription links come from here)
- **Subscription configuration**: `/root/.config/mihomo/mscript/subscription.yaml` (access path, age key, permission 600)
- **Subscription server**: `/etc/systemd/system/mscript-sub.service` (`systemctl status mscript-sub`, `journalctl -u mscript-sub -f`)
- **Cache of rule sets and proxy collections**: `/root/.config/mihomo/rules/`, `/root/.config/mihomo/proxy_providers/` (downloaded by Mihomo)
- **Mihomo program** (Systemd deployment): `/usr/local/bin/mihomo`
- **Service file** (Systemd deployment): `/etc/systemd/system/mihomo.service`
- **Compose file** (Docker deployment): `/root/.config/mihomo/docker-compose.yml`
- **Python environment**: `mscript-env/` (virtual environment) and `.uv/` (uv and Python 3.12) in the script directory

### Firewall Settings

The "Overview" page of node details lists the ports and protocols (TCP/UDP) that need to be opened, along with the corresponding commands.

```bash
# Ubuntu/Debian
sudo ufw allow PORT/tcp
sudo ufw allow PORT/udp

# CentOS/RHEL
sudo firewall-cmd --permanent --add-port=PORT/tcp
sudo firewall-cmd --permanent --add-port=PORT/udp
sudo firewall-cmd --reload
```

## 🎯 Configuration Examples

The following are client configuration examples generated by the program (with values replaced by sample values).

### Vless Reality Configuration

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

### Vless TLS + XHTTP + ECH Configuration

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

### Trojan TLS Configuration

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

## ❓ FAQ

<details> <summary><b>Q: What if certificate issuance fails?</b></summary>

A: The deployment log shows the output of acme.sh. Please check:

1. Whether the domain correctly resolves to the server IP
2. Whether the firewall opens port 80
3. Whether port 80 is occupied by another program
4. Whether the server can reach the Let's Encrypt servers

</details> <details> <summary><b>Q: How do I choose the camouflage domain in Reality mode?</b></summary>

A: Recommended choices:

- Large websites (such as Microsoft, Apple, Google)
- Websites that support TLS 1.3
- Websites with heavy traffic
- The default www.microsoft.com is a good choice

The camouflage domain can include a port, such as `example.com:8443`.

</details> <details> <summary><b>Q: How do I choose the camouflage target for TLS camouflage and ShadowQUIC?</b></summary>

A:

- ShadowTLS v3 / JLS / Restls: choose a large HTTPS website that supports TLS 1.3, default www.microsoft.com
- ShadowQUIC: the camouflage target must support HTTP/3 (QUIC), default www.cloudflare.com
- The server must be able to reach the camouflage target directly, otherwise the client will time out during the handshake

</details> <details> <summary><b>Q: How do I change the port?</b></summary>

A: Redeploy the node in the program: keep the node name unchanged, enter the new port, and after deployment the original node will be replaced. Then update the firewall rules, and copy the new client configuration from the node details.

You can also manually edit the `port` field of the corresponding listener in `/root/.config/mihomo/config.yaml`, then restart the service from service management. This method does not update the client configuration saved in node details.

</details> <details> <summary><b>Q: The copy key does not respond?</b></summary>

A: Copying uses the terminal's OSC 52 feature, which requires terminal support (Windows Terminal, iTerm2, kitty, WezTerm, etc.). In tmux, `set -g set-clipboard on` must be enabled. If it is not supported, hold `Shift` and select text with the mouse to copy, or scan the QR code.

</details> <details> <summary><b>Q: The interface shows garbled or misaligned text?</b></summary>

A: Please use an SSH terminal that supports UTF-8, and confirm that the server's locale is UTF-8 (e.g. `export LANG=C.UTF-8`). VNC consoles on VPS web pages usually cannot display correctly.

</details> <details> <summary><b>Q: What if the service fails to start?</b></summary>

A: View the live logs in service management, or run:

```bash
journalctl -u mihomo -n 50
```

For Docker deployments, use `docker logs --tail 50 mihomo`.

Common causes:

- The port is occupied
- Configuration file format error (the configuration before the change can be restored from `/root/.config/mihomo/mscript/backups/`)
- The certificate file does not exist
- The Mihomo version is too old and does not recognize the new protocol configuration (see [Upgrading the Mihomo core](#upgrading-the-mihomo-core))

</details> <details> <summary><b>Q: The client reports that a protocol or field is not supported?</b></summary>

A: New protocols and features require a newer Mihomo core. Please upgrade the client or its core. Share links only contain common parameters; when using features such as ECH or TLS camouflage, import the YAML configuration.

</details> <details> <summary><b>Q: The client cannot connect after enabling TCP Brutal?</b></summary>

A: TCP Brutal requires the [tcp-brutal](https://github.com/apernet/tcp-brutal) kernel module on the server. You can install the kernel module first, or redeploy the node with TCP Brutal turned off (keeping multiplexing is fine).

</details> <details> <summary><b>Q: Downloading the script reports Cannot write to 'main.zip'?</b></summary>

A: The directory the current terminal is in has been deleted (for example, MScript-main was deleted from another terminal). First run `cd ~` to return to the user's home directory, then download again.

</details> <details> <summary><b>Q: How do I uninstall completely?</b></summary>

A:

1. Use the program's uninstall feature (recommended: press `u` on the service management page and type `yes` to confirm). You can choose to also delete the Docker image and stop acme.sh from renewing certificates requested by MScript; other certificates in acme.sh are not touched
2. Or run the following manually:

Systemd deployment:

```bash
systemctl stop mihomo
systemctl disable mihomo
rm -rf /root/.config/mihomo
rm /usr/local/bin/mihomo
rm /etc/systemd/system/mihomo.service
systemctl daemon-reload
```

Docker deployment:

```bash
cd /root/.config/mihomo && docker compose down
rm -rf /root/.config/mihomo
```

3. To completely delete the script files (including the Python environment), run the following command in the user's home directory

```bash
cd ~ && rm -rf MScript-main main.zip
```

</details>

## 🔒 Security Recommendations

1. **Update regularly** - Keep the system, the script and the Mihomo core at their latest versions
2. **Strong passwords** - Use complex passwords/UUIDs (the program generates them randomly when left blank)
3. **Firewall** - Open only the necessary ports
4. **Monitor logs** - Check for abnormal access regularly
5. **Back up configuration** - Back up the `/root/.config/mihomo` directory regularly (`mscript/state.yaml` inside contains passwords and keys)
6. **Subscription links** - Prefer a domain certificate or IP certificate; do not share subscription links publicly, and if leaked, change the access path in subscription management

## 📝 Changelog

### v3.2.1 (2026-12-19)

- Fixed form text fields (node name, port, password, etc.) not showing what you type

### v3.2.0 (2026-12-19)

- New look: dark, day and high-contrast themes with square, flat panels; protocols and outbounds use fixed colours and letter codes; the top bar shows where you are, the service status and unapplied draft changes, and the hint bar at the bottom suggests the next step
- Motion: screen transitions, data transitions, a breathing status light, a deployment success effect and a startup animation (with startup checks); choose full / reduced / off in `F3` interface settings, or set the `TEXTUAL_ANIMATIONS` environment variable
- Visualization: braille traffic chart, per-node listening status and live rates on the home page; new live connections page (`k` on the home page); rule share bar in the routing overview; four-step pipeline and diff summary when applying changes; log activity and top destinations; live selection and latency of proxy groups; backup timeline
- Easier to use: press `h` while deploying to get a protocol recommendation from 3 questions; forms show how many required fields are done; quitting with unapplied draft changes asks first; dangerous actions focus "Cancel" by default
- Live data is read from the external controller (read-only; enable the external controller in "General settings")

### v3.1.2 (2026-12-19)

- The app and documentation are available in English, Русский, فارسی, 繁體中文 and 简体中文: choose the interface language on first launch, switch it on any page with `F2` (or use `--language`); the install script follows the system language
- The README is available in every language (switch at the top of the page)

### v3.1.1 (2026-12-19)

- The server in the client configuration is now the server's public IP, and the certificate domain is used only as SNI (fixes connection failures when the domain used by a self-signed certificate cannot be resolved). For deployed nodes, press `g` in node details to regenerate the client configuration
- Added the "Access via CDN" option (WS / gRPC / XHTTP transport layers, TLS or no TLS): by default it does not go through a CDN and the client connects directly to the server IP; when enabled, enter the CDN domain, and the client's server, SNI and Host all use that domain. It can be changed at any time after deployment by pressing `n` in node details
- Subscription server: fixed an issue where changes to a subscription might not take effect immediately shortly after boot

### v3.1.0 (2026-12-19)

- Added subscription links: publish the client configuration as an HTTPS subscription link and QR code (the subscription server is implemented with only the Python standard library and runs as the `mscript-sub` service)
  - Certificate options: domain certificate, IP certificate (short-lived Let's Encrypt certificate with automatic renewal), or self-signed certificate (with an explicit warning about the risk of disabling certificate verification)
  - The access path can be custom or randomly generated; optional age encryption (ASCII armor, X25519, implemented with the standard library, verified against the official test vectors)
  - Subscription management: at any time, change the client configuration file, access path, update interval and encryption method of a subscription; changes take effect immediately, and new certificates are loaded automatically after renewal
  - After a node is deployed successfully, you are reminded to generate a client configuration and create a subscription link; it can be opened from the home page with `b`, from configuration modules, from the command palette, and from the client configuration preview page
- Client configurations can specify a file name; after regenerating a file with the same name, the subscription links using it are updated automatically
- Switches changed to longer sliders, showing a green "✓ On" when enabled and "✗ Off" when disabled; multi-select lists use ✓ / ✗ to mark whether an item is selected
- Self-signed certificates include subjectAltName (domain or IP)
- Uninstalling also deletes the subscription server
- Brand-new interface: MScript color themes (switch and save with `Ctrl+T`), gradient logo, title bar with a clock
- Real-time status cards on the home page: service uptime and memory, system load and memory, real-time traffic rate and trend chart (external controller), node count
- Node preview on the home page: `c` / `y` / `v` directly copy the share link, copy YAML, or show the QR code; when there are no nodes, recommended protocol cards are shown and deployment can be entered in one step
- Command palette (`Ctrl+P`): search for and jump to any feature, protocol deployment, node and configuration module; `?` shows the shortcut help for the current page
- Deployment wizard: protocol cards (labels for transport layer, certificate, Reality, CDN) and keyword filtering, step bar, deployment step checklist and download progress bar, QR code shown directly on completion
- Configuration modules changed to grouped cards; added "Routing overview", which uses a tree diagram and bar charts to show where traffic goes
- Live logs colored by level, with the target, rule and outbound of connections highlighted; supports filtering, pausing, and showing only warnings and errors
- Confirmation dialogs support `y` / `n`; the home page layout is simplified automatically when the terminal is small

### v3.0.0 (2026-12-18)

- Changed to a terminal graphical interface (TUI): home page, deployment wizard, node details, service management and live logs
- The deployment form shows only the fields relevant to the current options, and input errors are flagged immediately; the complete configuration is shown for confirmation before deployment
- Node details let you view YAML, Compact, share links and QR codes at any time, with one-click copy; the client configuration can be regenerated after the public IP changes
- Several nodes of the same protocol can be deployed (by changing the node name)
- When modifying `config.yaml`, comments and hand-written content are preserved, and an automatic backup is made before every change
- Uninstalling only processes certificates requested by MScript and no longer deletes other certificates in acme.sh
- Added "Configuration modules": outbound proxies (share link / subscription import, WARP and other templates), proxy collections, proxy groups, rule sets (Geo / SukkaW presets), rule and sub-rule editing, and the routing wizard
- Added form editing for DNS (fake-ip / redir-host templates), general settings, TUN and sniffing, plus YAML editing of any top-level configuration
- Added client configuration export: generate a complete client configuration from deployed nodes
- Changes enter a draft first, and are written after a diff preview and `mihomo -t` validation; hot reload via the external controller is supported, and changes can be undone from backups
- The install script now uses uv to provide Python 3.12 and no longer depends on the system's Python version; no longer performs a full system upgrade
- Removed the original command-line menu interface

### v2.1.0 (2026-12-17)

- Added the VMess, Snell, Sudoku, ShadowQUIC and TrustTunnel protocols (requires mihomo v1.19.35 or above)
- Supports deploying multiple protocols at the same time, with certificates stored separately by domain; the main menu adds "View/delete deployed protocols"
- Added optional features: ECH, WebSocket / gRPC / XHTTP transport, ShadowTLS v3 / JLS / Restls camouflage, sing-mux multiplexing (optional TCP Brutal), bbr-profile, Hysteria2 masquerade site, Mieru traffic-pattern, AnyTLS padding-scheme, Shadowsocks multi-user and simple-obfs
- Fixed: mihomo was not installed on a fresh system (dependency detection always judged the command to already exist)
- Fixed: mihomo did not load the new certificate after acme.sh renewed it
- Fixed: new configuration did not take effect after redeployment; port conflicts when switching deployment method between systemd and Docker
- Fixed: Reality / VLESS Encryption key generation failed in Docker deployments; service status, restart and logs now support Docker deployments
- Fixed: the Shadowsocks ShadowTLS v3 client configuration was missing the password; the Hysteria2 client bandwidth direction
- TUIC user identifier must now be a UUID

### v2.0.0 (2025-11-25)

- Officially added support for Docker deployment
- All configuration generation now uses Pyyaml

### v1.5.0 (2025-11-24)

- Moved methods shared by some subclasses up into the base class
- Code readability improvements
- Added support for the Vless Encryption protocol

### v1.0.0 (2025-11-22)

- ✨ First release
- ✅ Supports 6 protocols
- ✅ Dual TLS and Reality modes
- ✅ Automatic certificate management
- ✅ Complete service management features

## ⚠️ Known Issues

1. (Fixed in v2.1.0) When using acme.sh to automatically renew and manage certificates, the renewed certificate did not automatically replace the expired certificate in the mihomo working directory. Users who installed a version earlier than v2.1.0 can run the following commands to solve this (replace example.com with the domain you are using):

For installations using Systemd:

```bash
~/.acme.sh/acme.sh --install-cert -d example.com \
--key-file       /root/.config/mihomo/server.key \
--fullchain-file /root/.config/mihomo/server.crt \
--reloadcmd      "systemctl restart mihomo"
```

For installations using Docker:

```bash
~/.acme.sh/acme.sh --install-cert -d example.com \
--key-file       /root/.config/mihomo/server.key \
--fullchain-file /root/.config/mihomo/server.crt \
--reloadcmd      "docker restart mihomo"
```

2. When Mihomo is already installed on the machine, the script does not upgrade the core automatically; it must be upgraded manually. See [Upgrading the Mihomo core](#upgrading-the-mihomo-core).

3. Nodes deployed before v3.0.0 did not save their client configuration; node details only show the server configuration. Redeploying the node makes it viewable.

## 📄 License

This project is released under the MIT License - see the [LICENSE](LICENSE) file for details

## 🙏 Acknowledgements

- [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo) - Core proxy program ([documentation](https://wiki.metacubex.one/))
- [acmesh-official/acme.sh](https://github.com/acmesh-official/acme.sh) - SSL certificate management
- [Let's Encrypt](https://letsencrypt.org/) - Free SSL certificates
- [Textual](https://github.com/Textualize/textual) - Terminal UI framework
- [astral-sh/uv](https://github.com/astral-sh/uv) - Python environment management
- [Mihomo Scripts](https://github.com/iahfdoa/mihomo-scripts) - Parts of the code in this project are referenced from that project
- [Claude ](https://claude.ai/) - Special thanks! Talent in the world is like one stone shared out; Claude takes 9.5 dou of it, and I get 0.5 dou

## ⚠️ Disclaimer

This tool is for learning and exchange only. Please comply with local laws and regulations. Any consequences arising from using this tool are borne by the user.

The code is largely AI-generated, and so is the documentation. My coding ability is limited, so bug reports may be processed slowly; please bear with me. I can guarantee that every module was actually tested by the time the code was completed (on Ubuntu 22.04.5 LTS). My main goal is to offer a rough starting point, and I hope experts will help improve this script.

The protocols and features added in v2.1.0 were tested end-to-end with Mihomo v1.19.35 (server configuration loading and client connectivity). The Docker deployment and the trusted acme.sh certificate flow have not been fully tested on a real server; feedback is welcome.

The subscription server of v3.1.0 was tested locally with real HTTPS connections (download, 404, changes taking effect automatically, decryption of age-encrypted content). age encryption was verified against the official age test vectors. Actual issuance of IP and domain certificates, and support for age-encrypted subscriptions in each client, have not been tested in practice; feedback is welcome.

The install script and terminal interface of v3.0.0 were run and verified on Ubuntu 22.04.5 LTS, and the generated node configuration is identical to v2.1.0. The configuration generated by the configuration modules has not been tested with a real Mihomo, and the complete deployment flow on real servers (systemd / Docker, acme.sh) has not been tested; feedback is welcome.

## 📄 Roadmap

1. Listen to feedback and fix bugs promptly.
2. ~~Switch to a terminal graphical interface (TUI)~~ (completed in v3.0.0)
3. ~~Server-side routing: outbound proxies, proxy groups, rule sets (Geo / SukkaW presets, custom, hand-written) and rule editing, with rules generated automatically by choosing which proxy group to route to~~ (completed in v3.0.0)
4. ~~Configuration of DNS, general settings and other modules; generating a complete client configuration~~ (completed in v3.0.0)
5. ~~Subscription links: HTTPS subscriptions, QR codes, age encryption~~ (completed in v3.1.0)
6. Client Profile: manage the client's own configuration files within MScript

## 📧 Contact

- Issue: [GitHub Issues](https://github.com/uwaru/MScript/issues)

---

<div align="center">

**If this project helps you, please give it a ⭐ Star!**

Made with ❤️ by [uwaru]

</div>
