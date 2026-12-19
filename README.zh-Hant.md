# MScript/M-TUI - 基於 Mihomo 的伺服器端多協定一鍵部署腳本/面板

<p align="center"><a href="README.en.md">English</a> | <a href="README.ru.md">Русский</a> | <a href="README.fa.md">فارسی</a> | <b>繁體中文</b> | <a href="README.md">简体中文</a></p>

<div align="center">

**一鍵部署多種代理協定、視覺化管理分流與設定的終端面板**

![首頁](screenshots/zh-Hant/dashboard.png)

</div>

---

## 📖 簡介

MScript(M-TUI)是一個基於 [Mihomo](https://github.com/MetaCubeX/mihomo) 的伺服器端多協定部署與管理面板。它運行在 SSH 終端裡，卻有接近圖形介面的體驗：即時狀態卡片、流量趨勢圖、協定卡片、分流樹狀圖、命令面板，方向鍵和滑鼠都能操作。

- **部署**：一鍵部署和管理 13 種代理協定，所有協定都以 Mihomo listener 的形式運行，可以同時部署多個；部署完成後直接給出可匯入客戶端的設定、分享連結和二維碼
- **分流與設定**：視覺化編輯出站代理、代理群組、規則集合(Geo / SukkaW 預設)、規則、DNS、TUN、嗅探等模組，分流精靈選好規則集合和出站即可產生規則；修改先預覽差異、`mihomo -t` 驗證後再套用，隨時可以撤銷
- **客戶端與訂閱**：用已部署的節點一鍵產生可直接匯入的完整客戶端設定，並發布為 HTTPS **訂閱連結**(網域憑證 / IP 憑證 / 自簽憑證，可選 age 加密)，掃碼即可匯入

無需複雜設定，適合新手和進階使用者。

## ✨ 功能特性

- 🚀 **一鍵部署** - 自動下載 Mihomo、申請憑證、產生金鑰和設定
- 🖥️ **終端圖形介面** - 方向鍵/滑鼠操作，表單根據所選協定和選項自動顯示需要填寫的內容，輸入錯誤即時提示
- ⚒️ **部署方式"雙料特工"** - Systemd 和 Docker 雙模式
- 🔧 **多協定支援** - 支援 13 種主流代理協定，可同時部署多個，同一協定也可以部署多個節點
- 🎯 **多種安全模式** - TLS(可選 ECH)、Reality、ShadowTLS v3 / JLS / Restls 偽裝任你選擇
- 🚚 **多種傳輸層** - WebSocket / gRPC / XHTTP，可套 CDN
- 🔒 **憑證管理** - 自動申請和續期 SSL 憑證，依網域分開存放
- 📋 **節點詳情** - 隨時查看每個節點的 YAML、Compact、分享連結和二維碼，一鍵複製
- 🔀 **伺服器端分流** - 出站代理(WARP 等，支援分享連結/訂閱匯入)、代理集合、代理群組、規則集合(Geo / SukkaW 預設)、規則與子規則編輯；分流精靈選好規則集合和出站即可產生規則
- 🧩 **其它模組** - DNS(fake-ip / redir-host 範本)、一般設定、TUN、嗅探，以及任意頂層設定的 YAML 編輯
- 🔗 **訂閱連結** - 把客戶端設定發布為 HTTPS 訂閱連結和二維碼：網域憑證、IP 憑證或自簽憑證，自訂或隨機存取路徑，可選 age 加密；隨時修改訂閱對應的設定檔和設定
- 📦 **客戶端設定** - 用已部署的節點一鍵產生可直接匯入的完整客戶端設定(代理群組、分流規則、DNS、TUN)
- ✅ **先驗證再套用** - 修改先進入草稿，預覽差異、`mihomo -t` 驗證通過後才寫入，支援熱重載和從備份復原
- 💾 **設定安全** - 修改 `config.yaml` 時保留其中的註解和手寫內容，每次修改前自動備份
- 📊 **服務管理** - 運行狀態、重啟、即時日誌、解除安裝，自動識別 Systemd / Docker 部署
- 📈 **即時視覺化** - 首頁一句話說明執行狀態；點陣流量圖、節點監聽狀態與即時速率；即時連線頁依速率排序並顯示出站鏈路；記錄統計熱門目標與出站；代理群組顯示執行中的選擇與延遲
- 🎨 **介面與動效** - 深色、日間、高對比三種主題；頁面轉場、資料過場、狀態動畫與部署成功效果，於 `F3` 介面設定可簡化或關閉動效；不知道部署哪種協定時，按 `h` 回答 3 個問題獲得推薦

## 🖼️ 介面預覽

> 截圖使用範例資料(範例 IP、範例網域、虛構的主機名稱和運行狀態)。

| 部署精靈：協定卡片，標出傳輸層、憑證、Reality、CDN | 部署完成：步驟清單與詳細日誌，可直接顯示二維碼 |
| :---: | :---: |
| ![選擇協定](screenshots/zh-Hant/protocols.png) | ![部署完成](screenshots/zh-Hant/deploy-done.png) |
| **分流總覽：入站 → 規則 → 出站 → 代理，一目了然** | **分流精靈：選規則集合和出站，自動產生規則** |
| ![分流總覽](screenshots/zh-Hant/overview.png) | ![分流精靈](screenshots/zh-Hant/wizard.png) |
| **設定模組：分流、出站、基礎設定分組卡片** | **即時日誌：依等級著色，高亮規則與出站** |
| ![設定模組](screenshots/zh-Hant/modules.png) | ![即時日誌](screenshots/zh-Hant/logs.png) |
| **命令面板(Ctrl+P)：搜尋並跳轉到任意功能** | **訂閱連結：HTTPS 訂閱 + 二維碼，可選 age 加密** |
| ![命令面板](screenshots/zh-Hant/palette.png) | ![訂閱連結](screenshots/zh-Hant/subscription-result.png) |
| **即時連線：每個連線的目標、節點、出站鏈路與速率** | **幫我選：回答 3 個問題，推薦合適的協定** |
| ![即時連線](screenshots/zh-Hant/connections.png) | ![幫我選](screenshots/zh-Hant/advice.png) |

## 🌐 支援協定

伺服器端需要 Mihomo v1.19.35 或更新版本(全新安裝時腳本會自動安裝最新版，已安裝舊版本的請參考[升級 Mihomo 核心](#升級-mihomo-核心))。

| 協定                 | TLS 模式 | Reality | TLS 偽裝¹ | 分享連結²        | 特點                                                  |
| -------------------- | -------- | ------- | --------- | ---------------- | ----------------------------------------------------- |
| **AnyTLS**           | ✅ ECH   | ❌      | ✅        | ✅               | 安全的 TLS 加密協定，可自訂 padding-scheme            |
| **Vless**            | ✅ ECH   | ✅      | ✅        | ✅               | xtls-rprx-vision 流控，WS/gRPC/XHTTP 傳輸，sing-mux   |
| **Trojan**           | ✅ ECH   | ✅      | ✅        | ✅               | 偽裝成 HTTPS 流量，WS/gRPC 傳輸，sing-mux             |
| **VMess**            | ✅ ECH   | ✅      | ✅        | ✅               | 也可不用 TLS，WS/gRPC 傳輸，sing-mux                  |
| **Mieru**            | ❌       | ❌      | ❌        | ❌               | 簡單輕量的代理協定，可選 traffic-pattern              |
| **TUIC V5**          | ✅ ECH   | ❌      | ❌        | ✅               | 基於 QUIC 的高效能代理，可選 bbr-profile              |
| **Hysteria2**        | ✅ ECH   | ❌      | ❌        | ✅               | 專為不穩定網路最佳化，Salamander 混淆，HTTP/3 偽裝站  |
| **Vless Encryption** | ❌       | ❌      | ❌        | ❌               | 後量子安全加密協定，WS/gRPC/XHTTP 傳輸                |
| **ShadowSocks**      | ❌       | ❌      | ✅        | ✅               | 2022/傳統加密，多使用者，simple-obfs / KCP            |
| **Snell**            | ❌       | ❌      | ✅        | Surge 設定行     | v4/v5/v6，http/tls 混淆                               |
| **Sudoku**           | ❌       | ❌      | ❌        | ❌               | ED25519 金鑰對，HTTP 偽裝(可過 CDN)                   |
| **ShadowQUIC**       | ❌       | ❌      | 內建 JLS  | ❌               | QUIC + JLS 偽裝，無需憑證                             |
| **TrustTunnel**      | ✅ ECH   | ❌      | ❌        | ❌               | HTTP/2 + HTTP/3                                       |

¹ TLS 偽裝：ShadowTLS v3 / JLS / Restls，借用真實網站的 TLS 交握，無需網域和憑證。

² 分享連結只在常見格式能表達的模式下輸出(如 Vless 的 TLS/Reality、ShadowSocks 的直連/simple-obfs)。ECH、TLS 偽裝等進階參數只包含在 YAML 設定中，所有協定都會給出 YAML 和 Compact 格式。

**客戶端要求**：新協定和新功能(ECH、XHTTP、JLS、Restls、Sudoku、ShadowQUIC、TrustTunnel、Snell v6 等)需要客戶端使用較新版本的 Mihomo 核心，推薦直接匯入 YAML 設定。

## 🚀 快速開始

### 系統要求

- **作業系統**：Linux，如 Ubuntu 20.04+、Debian 10+、Rocky / AlmaLinux 9+、Fedora、Arch Linux、Alpine Linux
- **Python**：不需要預先安裝。安裝腳本會用 [uv](https://github.com/astral-sh/uv) 下載 Python 3.12，放在腳本目錄中，不影響系統自帶的 Python
- **權限**：Root 使用者權限
- **架構**：x86_64、ARM64、ARMv7
- **終端**：支援 UTF-8 的 SSH 終端(如 Windows Terminal、iTerm2、Xshell、FinalShell)。VPS 網頁上的 VNC 主控台可能顯示不正常
- **網路**：能夠存取 GitHub、PyPI 和憑證頒發機構(Let's Encrypt)；Docker 部署還需要能拉取 Docker 映像檔

### 一鍵安裝

1. 回到使用者目錄，下載儲存庫並進入工作目錄(如果提示找不到 unzip，請先用 `apt install unzip` 等命令安裝)

```bash
cd ~ && wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main
```

2. 安裝依賴：安裝系統依賴(curl、openssl、socat、cron 等)，並在腳本目錄下建立 Python 3.12 虛擬環境 `mscript-env`

```bash
bash install_dependencies.sh
```

3. 啟動程式(以後每次使用都透過 `run.sh` 啟動)

```bash
bash run.sh
```

第一次啟動時會先選擇介面語言(English、Русский、فارسی、繁體中文、简体中文)，之後可以在任意頁面按 `F2` 切換，或啟動時用 `bash run.sh --language zh_Hant` 指定。安裝腳本的提示語言跟隨系統的 `LANG`，也可以用 `MSCRIPT_LANG=zh_Hant bash install_dependencies.sh` 指定。

### 更新腳本

刪除舊的腳本目錄後重新下載即可。已部署的協定、設定、憑證、節點紀錄和設定備份都保存在 `/root/.config/mihomo`，不會受影響。

```bash
cd ~ && rm -rf MScript-main main.zip
```

```bash
wget https://github.com/uwaru/MScript/archive/refs/heads/main.zip && unzip main.zip && cd MScript-main && bash install_dependencies.sh
```

> 如果下載時提示 `main.zip: No such file or directory` / `Cannot write to 'main.zip'`，說明目前終端所在的目錄已經被刪除，先執行 `cd ~` 再重新下載。

### 升級 Mihomo 核心

偵測到本機已安裝 Mihomo 時，腳本不會自動升級它。新協定需要 Mihomo v1.19.35 及以上，可以用 `mihomo -v` 查看目前版本(首頁也會顯示)。

**Systemd 部署**：刪除舊程式後，在程式中重新部署任意一個節點(節點名稱不變即為取代)，會自動下載最新版並重啟服務：

```bash
rm -f /usr/local/bin/mihomo
```

**Docker 部署**：拉取最新映像檔並重建容器：

```bash
cd /root/.config/mihomo && docker compose pull && docker compose up -d
```

## 手動安裝依賴

如果一鍵安裝失敗，可以手動安裝。

### 系統依賴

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

### Python 虛擬環境(在 MScript-main 目錄中)

```bash
cd ~/MScript-main

# 將 uv 安裝到腳本目錄下的 .uv/bin
curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=$PWD/.uv/bin UV_NO_MODIFY_PATH=1 sh

# 建立 Python 3.12 虛擬環境並安裝依賴
export UV_PYTHON_INSTALL_DIR=$PWD/.uv/python UV_CACHE_DIR=$PWD/.uv/cache
.uv/bin/uv venv --python 3.12 mscript-env
.uv/bin/uv pip install --python mscript-env/bin/python -r requirements.txt
```

## 📚 使用說明

### 首頁

啟動後進入首頁：

- **一句話狀態**：頂部直接給出結論，如「一切正常 · 3 個節點在線」或「1 個節點沒有在監聽連接埠」；有問題時底部提示條變為黃色，並給出下一步
- **狀態卡片**（每 2 秒更新）：服務（執行狀態、Mihomo 版本、執行時間、記憶體用量）、系統（負載、記憶體、開機時間與趨勢）、即時流量（上傳／下載速率、連線數與點陣流量圖，需在「一般設定」中開啟外部控制器）、節點數量
- **節點列表**：名稱、協定（固定顏色與字母代號）、連接埠、監聽狀態、即時連線數與速率、安全層；右側為選取節點的預覽（伺服器位址、即時速率、分享連結）
- **還沒有節點時**：顯示推薦的協定卡片(如 Vless + Reality，不需要網域)，選中即可直接進入部署
- 終端較小時自動隱藏 Logo、預覽等次要內容，80×24 也能正常使用

| 按鍵 | 功能 |
| ---- | ---- |
| `n` | 部署節點 |
| `↑` `↓` + `Enter` | 查看節點詳情 |
| `c` / `y` | 複製選中節點的分享連結 / 客戶端 YAML |
| `v` | 顯示選中節點的二維碼(手機掃碼匯入) |
| `d` | 刪除選中的節點 |
| `m` | 設定模組(分流、出站代理、代理群組、規則、DNS、客戶端設定等) |
| `o` | 分流總覽 |
| `k` | 即時連線：目前連線的目標、節點、出站鏈路與速率，`s` 切換排序，`/` 篩選 |
| `s` | 服務管理 |
| `l` | 即時日誌 |
| `b` | 訂閱連結 |
| `r` | 重新整理 |
| `q` | 退出 |

任何頁面都可以使用：

| 按鍵 | 功能 |
| ---- | ---- |
| `Ctrl+P` | 命令面板：輸入關鍵字直接跳轉到任意功能、協定部署、節點和設定模組(如輸入 `hy2`、`規則`、`日誌`) |
| `?` | 目前頁面的快捷鍵說明 |
| `Ctrl+T` | 切換配色主題(內建多套主題，選擇會儲存) |
| `F2` | 切換介面語言(English / Русский / فارسی / 繁體中文 / 简体中文)，切換後自動重新啟動 |
| `F3` | 介面設定：主題、動效等級（完整／簡化／關閉）、啟動動畫 |
| `Esc` | 返回 |

螢幕底部會顯示目前頁面可用的按鍵，也可以直接用滑鼠點擊。

### 部署節點

1. **選擇協定**：13 種協定以卡片展示，標出傳輸層(TCP/UDP)、是否需要憑證、是否支援 Reality、能否套 CDN；按 `/` 輸入關鍵字篩選(如 `udp`、`reality`、`cdn`)；不知道選哪個時，按 `h` 回答 3 個問題（有沒有網域、網路是否穩定、是否經過 CDN）獲得推薦
2. **填寫表單**：只顯示目前選項需要填寫的內容(例如選擇 Reality 後不再顯示憑證相關項)，帶「預設」值的項可以不改
   - **基本設定**：部署方式(Systemd / Docker)、節點名稱、連接埠(預設是未被佔用的隨機連接埠)
   - **安全層**：TLS / Reality / TLS 偽裝 / 無 TLS(視協定而定)；TLS 需要網域、憑證類型和信箱，可選 ECH
   - **傳輸層**：TCP / WebSocket / gRPC / XHTTP(視協定而定)
   - **多路復用**：可選 sing-mux 和 TCP Brutal
   - **協定參數**：密碼/UUID 等留空自動產生
3. **確認**：點「部署」後會檢查運行環境、產生金鑰，然後顯示完整設定供確認；確認前不會修改任何設定
4. **部署**：申請或產生憑證、寫入設定、啟動服務；左側是步驟清單(目前步驟帶動畫)，下載 Mihomo 時顯示進度條，右側是詳細日誌
5. **查看節點**：部署完成後可以直接顯示二維碼，或進入節點詳情取得客戶端設定

**注意：產生的客戶端設定中，server 一律是伺服器公網 IP，憑證網域放在 SNI(`sni` / `servername`)中，因此自簽憑證可以使用任意網域，不需要該網域解析到伺服器。需要經過 CDN 時，在部署表單的「通過 CDN 存取」中填寫 CDN 網域(見[傳輸層](#傳輸層))。**

### 節點詳情

| 頁籤 | 內容 |
| ---- | ---- |
| 概要 | 節點參數、伺服器位址、部署時間；防火牆放行命令、服務管理命令、憑證位置 |
| 客戶端 YAML | 可以直接放進客戶端設定的 proxies |
| Compact | 單行格式 |
| 分享連結 / 二維碼 | 支援分享連結的協定，手機客戶端可以直接掃碼 |
| Surge 格式 | 僅 Snell v4/v5 |
| 服務端設定 | 這個節點在 `config.yaml` 中的 listener |

| 按鍵 | 功能 |
| ---- | ---- |
| `y` / `c` / `u` | 複製 YAML / Compact / 分享連結 |
| `v` | 二維碼(多個連結時用 `←` `→` 切換) |
| `g` | 伺服器公網 IP 變化後，用新的位址重新產生客戶端設定 |
| `n` | CDN 設定：是否通過 CDN 存取、CDN 網域(WS / gRPC / XHTTP 節點) |
| `d` | 刪除節點 |
| `Esc` | 返回 |

複製使用終端的 OSC 52 功能，需要終端支援(Windows Terminal、iTerm2、kitty 等)；不支援時可以按住 `Shift` 用滑鼠選取文字複製。

### 設定模組(分流、出站、DNS 等)

在首頁按 `m` 進入「設定模組」，可以編輯 `config.yaml` 中 listener 以外的部分。所有修改先儲存在**草稿**中，確認後統一寫入：

1. 在各模組中修改(可以連續修改多個模組)，「設定模組」頁面會提示有未套用的修改
2. 按 `a` 預覽差異：顯示修改前後 `config.yaml` 的逐行對比
3. 自動用 `mihomo -t` 驗證修改後的設定(Docker 部署時用 Mihomo 映像檔驗證)；驗證失敗不能寫入
4. 寫入 `config.yaml`(寫入前自動備份)並重新載入：設定了外部控制器的 Systemd 部署直接熱重載，否則重新啟動服務
5. 不滿意可以在「備份與復原」中恢復到任意一次修改之前；按 `x` 放棄草稿中未套用的修改

| 模組 | 說明 |
| ---- | ---- |
| 分流精靈 | 選擇規則集合(預設或自訂) → 選擇出站(已有的代理群組/代理、DIRECT、REJECT，或新建代理群組) → 自動產生 `rule-providers` 和 `rules`；可以只對指定的入站節點生效(`IN-NAME`) |
| 分流總覽 | 用樹狀圖展示「入站 → 規則 → 出站 → 代理」的去向，條狀圖展示各出站分到的規則數量，標出引用了不存在的出站的規則 |
| 出站代理 | 伺服器存取目標網站時使用的出站，如 Cloudflare WARP、其它伺服器；可以貼上分享連結、base64 訂閱內容、YAML 匯入，或填寫訂閱位址一次性匯入；也可以從範本(WireGuard/WARP、SOCKS5、HTTP、SS、VLESS Reality 等)新建 |
| 代理集合 | `proxy-providers`：訂閱位址或本地檔案，可設定篩選和健康檢查 |
| 代理群組 | `select` / `url-test` / `fallback` / `load-balance`，成員按選擇的先後排序 |
| 規則集合 | 預設 50 多個常用規則集：[MetaCubeX meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) 的 GeoSite / GeoIP(mrs 格式)和 [SukkaW](https://ruleset.skk.moe) 的規則集；也可以自訂位址、本地檔案或直接寫規則(inline) |
| 規則 | 列出所有規則並逐條檢查(格式、引用的出站和規則集合是否存在、MATCH 之後不會生效的規則、重複規則)；用表單或文字新增、修改、刪除、調整順序 |
| 子規則 | `sub-rules`，在主規則中用 `SUB-RULE,(條件),子規則名` 進入 |
| 一般設定 | 運行模式、日誌等級、IPv6、外部控制器(熱重載需要)、Geo 資料等 |
| DNS | 表單編輯，或套用 redir-host / fake-ip 範本(境外或國內 DNS) |
| TUN / 嗅探 | 表單編輯 |
| 其它模組 | 用 YAML 編輯任意頂層設定，如 `hosts`、`tunnels`、`ntp` |
| 客戶端設定 | 用已部署節點的客戶端設定產生**完整的客戶端設定**(代理群組、分流規則、DNS、TUN、嗅探)，儲存到 `/root/.config/mihomo/mscript/exports/` 或複製，可以直接匯入 Clash Verge Rev、Mihomo Party、FlClash 等 mihomo 客戶端 |
| 備份與復原 | 查看每份備份與目前設定的差異，恢復到任意一份 |

各清單頁面的常用按鍵：`a` 新增、`e`/`Enter` 編輯、`y` 以 YAML 編輯、`d` 刪除(同時清理代理群組和規則中對它的引用，刪除前會列出)、`[` `]` 調整順序；改名時規則和代理群組中的引用會一起修改。

分流範例：伺服器存取 OpenAI、Claude 等 AI 服務時走 WARP

1. 「出站代理」→ `a` → 選擇 WireGuard / WARP 範本，填寫 wgcf 產生的私鑰和位址
2. 「分流精靈」→ 預設規則集合選擇 `geosite-openai`、`geosite-anthropic`(或 `geosite-category-ai-!cn`)→ 出站選擇「新建代理群組」，名稱 `AI`，成員選擇 `WARP`、`DIRECT` → 預覽並產生
3. 回到「設定模組」按 `a`，確認差異和驗證結果後寫入

### 🔗 訂閱連結(重點功能)

把產生好的完整客戶端設定變成一條 **HTTPS 訂閱連結**：客戶端新增訂閱(URL)即可一鍵匯入，以後在伺服器上重新產生同名的客戶端設定，客戶端更新訂閱就能拿到新設定；手機客戶端可以直接掃二維碼。訂閱伺服器只用 Python 標準函式庫實現，以 `mscript-sub` 系統服務運行。

| 填寫訂閱設定 | 訂閱連結和二維碼 | 訂閱管理 |
| :---: | :---: | :---: |
| ![新建訂閱](screenshots/zh-Hant/subscription-form.png) | ![訂閱連結](screenshots/zh-Hant/subscription-result.png) | ![訂閱管理](screenshots/zh-Hant/subscription-manage.png) |

**入口**：部署節點成功後會詢問是否產生客戶端設定並建立訂閱連結；也可以隨時在首頁按 `b`、點「⇪ 訂閱連結」，或在「設定模組 → 訂閱連結」、客戶端設定預覽頁(按 `b`)中建立。

**建立步驟**

1. **選擇憑證**(第一次建立時設定，之後可以在訂閱管理頁按 `s` 修改)
   - **網域憑證**：Let's Encrypt 正式憑證，需要一個已解析到伺服器 IP 的網域；已經為節點申請過同一網域的憑證時直接重複使用
   - **IP 憑證**：Let's Encrypt 為公網 IP 簽發的短期憑證(有效期約 6 天)，acme.sh 每 3 天自動續期；需要 acme.sh 支援 `--cert-profile`(MScript 會先執行 `acme.sh --upgrade`)
   - **自簽憑證**：不需要網域，但**客戶端下載訂閱時必須關閉憑證校驗**(如客戶端支援)，關閉後存在被中間人竊取或竄改訂閱的風險；選擇時會再次確認
   - 網域憑證和 IP 憑證都需要臨時使用 80 連接埠完成 HTTP-01 驗證(會臨時停止 mihomo，完成後自動重新啟動)
2. **設定訂閱**：名稱、使用哪個客戶端設定檔案、存取路徑(Token，留空自動產生隨機路徑)、建議的更新間隔
3. **age 加密(可選)**：訂閱內容用 [age](https://age-encryption.org) 加密(ASCII armor 格式，X25519 金鑰)，可以由 MScript 產生金鑰對，也可以填寫你自己的公鑰。
   - mihomo 核心 v1.19.27 起支援解密：主設定使用環境變數 `CLASH_AGE_SECRET_KEY` 或啟動參數 `-age-secret-key`，`proxy-provider` 使用 `age-secret-key` 欄位
   - **請先確認你使用的客戶端支援 age 加密的訂閱**，不支援的客戶端會匯入失敗；啟用時會再次提醒
4. **完成**：顯示訂閱連結、二維碼、防火牆放行命令；啟用 age 加密時顯示私鑰(請妥善保存，填寫到客戶端)

**訂閱管理**：查看所有訂閱連結和訂閱伺服器狀態(運行狀態、位址、憑證類型和到期時間)；`a` 新建、`e` 修改(更換客戶端設定檔案、存取路徑、更新間隔、加密方式)、`d` 刪除(連結立即失效)、`v` 二維碼、`c` 複製連結、`k` 查看 age 私鑰、`s` 伺服器設定、`g` 產生客戶端設定、`t` / `x` 重新啟動 / 停止訂閱伺服器。修改訂閱後立即生效，不需要重新啟動服務；憑證續期後也會自動載入新憑證。

> 訂閱連結中的存取路徑相當於密碼，知道連結的人都能下載包含全部節點金鑰的設定，請勿洩露；懷疑洩露時在訂閱管理中修改存取路徑即可讓舊連結失效。

### 多協定共存

多個協定可以同時部署在同一個 Mihomo 上：

- 每部署一個節點，會在 `config.yaml` 中新增一條 listener。節點名稱預設是協定的固定名稱，再次部署同一協定時取代原來那條；修改節點名稱即可讓同一協定部署多個節點
- 連接埠與已部署的節點衝突時會在表單中提示；TCP 協定與 UDP 協定(如 Vless 與 Hysteria2)可以共用同一個連接埠號
- 不同協定可以使用不同的網域和憑證，憑證依網域分開存放
- `config.yaml` 中其它內容(手寫的設定、註解)保持不變，每次修改前備份到 `/root/.config/mihomo/mscript/backups/`(保留最近 20 份)

### 安全模式

#### TLS 模式

- ✅ 使用真實網域和 SSL 憑證，相容性好
- ✅ 可選啟用 ECH(Encrypted Client Hello)，加密交握中的真實網域
- ⚠️ 需要網域並解析到伺服器
- ⚠️ 申請正式憑證需要開放 80 連接埠(憑證驗證)，申請期間會臨時停止 Mihomo

#### Reality 模式

- ✅ 無需網域和憑證，偽裝成其他網站的流量，更加隱蔽
- ✅ 偽裝網域可帶連接埠，如 `example.com:8443`(預設 443)
- ⚠️ 需要客戶端支援 Reality

#### TLS 偽裝模式(ShadowTLS v3 / JLS / Restls)

- ✅ 無需網域和憑證，借用真實網站的 TLS 交握
- ✅ ShadowTLS v3：交握由真實網站完成，推薦
- ✅ JLS：未通過認證的連線會透明轉發給真實網站
- ✅ Restls：偽裝成真實網站的 TLS 1.3 流量
- ⚠️ 偽裝目標需要是支援 TLS 1.3 的真實 HTTPS 網站，伺服器需要能存取它

#### 無 TLS(僅 VMess 等)

- 只依賴協定自身的加密，適合放在 CDN 或反向代理之後

### 憑證選擇

#### 正式憑證 (推薦)

- 使用 acme.sh 自動申請 Let's Encrypt 憑證
- 自動續期(依賴 cron)，續期後自動重新啟動 Mihomo 載入新憑證
- 客戶端無需額外設定

#### 自簽憑證

- 快速產生，無需網域
- 需要客戶端設定 `skip-cert-verify: true`
- 適合測試環境

### 傳輸層

| 傳輸層    | 支援的協定                          | 說明                                     |
| --------- | ----------------------------------- | ---------------------------------------- |
| TCP       | 全部                                | 預設，直連                               |
| WebSocket | Vless、Trojan、VMess、Vless Encryption | 可套 CDN                              |
| gRPC      | Vless、Trojan、VMess、Vless Encryption | 可套 CDN                              |
| XHTTP     | Vless、Vless Encryption             | 可套 CDN                                 |

- Vless 的 xtls-rprx-vision 流控只在 TCP 傳輸下啟用；選擇其它傳輸層時自動關閉
- Reality 模式不支援 WebSocket；TLS 偽裝模式只支援 TCP
- **通過 CDN 存取**：選擇 WS / gRPC / XHTTP 且安全層為 TLS 或無 TLS 時，表單中有「通過 CDN 存取」開關。預設關閉，客戶端直連伺服器 IP；開啟後填寫 CDN 網域(需要在 CDN 中為該網域開啟代理並回源到本機連接埠)，客戶端的 server、SNI 和 Host 都使用這個網域，並開啟憑證校驗(CDN 提供憑證)。部署後可以在節點詳情中按 `n` 隨時開啟、關閉或更換 CDN 網域，只影響客戶端設定，服務端不變
- 服務端連接埠需要是 CDN 支援回源的連接埠(如 Cloudflare: TLS 節點用 443、2053、2083、2087、2096、8443；無 TLS 節點用 80、8080、8880、2052、2082、2086、2095)

### 可選功能

以下功能在部署表單中設定，預設都是關閉的：

- **ECH**：TLS 模式下可選。外層 SNI 是明文可見的網域(預設 `cloudflare-ech.com`)，真實網域被加密在內層；客戶端設定會自動帶上 `ech-opts`
- **多路復用(sing-mux)**：Vless(未啟用 Vision 流控時)、Trojan、VMess、ShadowSocks、Vless Encryption 可選
- **TCP Brutal**：在多路復用的基礎上按設定頻寬強行發送，適合丟包嚴重的線路。⚠️ 需要伺服器安裝 [tcp-brutal](https://github.com/apernet/tcp-brutal) 核心模組，未安裝時客戶端將無法連線(部署前的確認頁會提示)
- **bbr-profile**：TUIC、Hysteria2、ShadowQUIC、TrustTunnel 可選 BBR 激進程度(standard / conservative / aggressive)
- **Hysteria2**：Salamander 混淆；不啟用混淆時可設定 HTTP/3 偽裝站(反向代理一個網站或本地靜態目錄)；可選忽略客戶端頻寬
- **AnyTLS**：可從檔案讀取自訂 padding-scheme，由服務端下發給客戶端
- **Mieru**：可設定 traffic-pattern(服務端與客戶端需一致)、強制 user hint、客戶端多路復用等級
- **ShadowSocks**：多使用者(2022 方法下客戶端密碼為 `服務器PSK:使用者PSK`)；simple-obfs、ShadowTLS v3、JLS、Restls、KCP 傳輸
- **Snell**：v4/v5/v6；v4/v5 額外給出 Surge 設定行

### 金鑰產生

Reality、Vless Encryption、ECH、Sudoku 的金鑰通過 `mihomo generate` 產生：Systemd 部署時使用本機的 Mihomo；Docker 部署時使用 Mihomo 映像檔產生，首次會拉取映像檔。

## 🔧 服務管理

在 MScript 中按 `s` 進入服務管理(狀態、重新啟動、解除安裝)，按 `l` 查看即時日誌：日誌依等級著色，連線日誌中的目標、匹配的規則和使用的出站會高亮；`/` 篩選關鍵字，`w` 只看警告和錯誤，`p` 暫停/繼續，`c` 清螢幕。

也可以直接使用以下命令：

### Systemd 部署

```bash
# 查看服務狀態
systemctl status mihomo

# 啟動 / 停止 / 重新啟動服務
systemctl start mihomo
systemctl stop mihomo
systemctl restart mihomo

# 查看即時日誌
journalctl -u mihomo -f

# 查看最近日誌
journalctl -u mihomo -n 100
```

### Docker 部署

```bash
# 查看容器狀態
docker ps -a --filter name=mihomo

# 啟動 / 停止 / 重新啟動容器
docker start mihomo
docker stop mihomo
docker restart mihomo

# 查看即時日誌
docker logs -f mihomo
```

Docker 部署使用 `metacubex/mihomo:latest` 映像檔，以 host 網路模式運行，唯讀掛載 `config.yaml` 和憑證目錄。

### 檔案位置

- **設定檔案**：`/root/.config/mihomo/config.yaml`
- **憑證檔案**：`/root/.config/mihomo/certs/<網域>.crt`(依網域分開存放)
- **私鑰檔案**：`/root/.config/mihomo/certs/<網域>.key`
- **節點紀錄**：`/root/.config/mihomo/mscript/state.yaml`(每個節點的部署參數和客戶端設定)
- **設定備份**：`/root/.config/mihomo/mscript/backups/`
- **匯出的客戶端設定**：`/root/.config/mihomo/mscript/exports/`(訂閱連結提供的就是這裡的檔案)
- **訂閱設定**：`/root/.config/mihomo/mscript/subscription.yaml`(存取路徑、age 金鑰，權限 600)
- **訂閱伺服器**：`/etc/systemd/system/mscript-sub.service`(`systemctl status mscript-sub`、`journalctl -u mscript-sub -f`)
- **規則集合和代理集合的快取**：`/root/.config/mihomo/rules/`、`/root/.config/mihomo/proxy_providers/`(Mihomo 下載)
- **Mihomo 程式**(Systemd 部署)：`/usr/local/bin/mihomo`
- **服務檔案**(Systemd 部署)：`/etc/systemd/system/mihomo.service`
- **Compose 檔案**(Docker 部署)：`/root/.config/mihomo/docker-compose.yml`
- **Python 環境**：腳本目錄下的 `mscript-env/`(虛擬環境)和 `.uv/`(uv 和 Python 3.12)

### 防火牆設定

節點詳情的「概要」頁會列出需要開放的連接埠和協定(TCP/UDP)及對應命令。

```bash
# Ubuntu/Debian
sudo ufw allow 連接埠號/tcp
sudo ufw allow 連接埠號/udp

# CentOS/RHEL
sudo firewall-cmd --permanent --add-port=連接埠號/tcp
sudo firewall-cmd --permanent --add-port=連接埠號/udp
sudo firewall-cmd --reload
```

## 🎯 設定範例

以下為程式給出的客戶端設定範例(已替換為範例值)。

### Vless Reality 設定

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

### Vless TLS + XHTTP + ECH 設定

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

### Trojan TLS 設定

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

## ❓ 常見問題

<details> <summary><b>Q: 憑證申請失敗怎麼辦?</b></summary>

A: 部署日誌中會顯示 acme.sh 的輸出，請檢查:

1. 網域是否正確解析到伺服器 IP
2. 防火牆是否開放了 80 連接埠
3. 80 連接埠是否被其他程式佔用
4. 伺服器是否能存取 Let's Encrypt 伺服器

</details> <details> <summary><b>Q: Reality 模式如何選擇偽裝網域?</b></summary>

A: 建議選擇:

- 大型網站(如 Microsoft, Apple, Google)
- 支援 TLS 1.3 的網站
- 造訪量大的網站
- 預設的 www.microsoft.com 是不錯的選擇

偽裝網域可以帶連接埠，如 `example.com:8443`。

</details> <details> <summary><b>Q: TLS 偽裝和 ShadowQUIC 的偽裝目標如何選擇?</b></summary>

A:

- ShadowTLS v3 / JLS / Restls：選擇支援 TLS 1.3 的大型 HTTPS 網站，預設 www.microsoft.com
- ShadowQUIC：偽裝目標必須支援 HTTP/3(QUIC)，預設 www.cloudflare.com
- 伺服器需要能直接存取偽裝目標，否則客戶端會交握逾時

</details> <details> <summary><b>Q: 如何更換連接埠?</b></summary>

A: 在程式中重新部署該節點：節點名稱保持不變，填寫新的連接埠，部署後原來的節點會被取代。之後更新防火牆規則，並在節點詳情中複製新的客戶端設定。

也可以手動編輯 `/root/.config/mihomo/config.yaml` 中對應 listener 的 `port` 欄位，然後在服務管理中重新啟動服務；這種方式不會更新節點詳情中儲存的客戶端設定。

</details> <details> <summary><b>Q: 複製按鍵沒有反應?</b></summary>

A: 複製使用終端的 OSC 52 功能，需要終端支援(Windows Terminal、iTerm2、kitty、WezTerm 等)；在 tmux 中需要開啟 `set -g set-clipboard on`。不支援時可以按住 `Shift` 用滑鼠選取文字複製，或者掃描二維碼。

</details> <details> <summary><b>Q: 介面顯示亂碼或錯位?</b></summary>

A: 請使用支援 UTF-8 的 SSH 終端，並確認伺服器的語言環境是 UTF-8(如 `export LANG=C.UTF-8`)。VPS 網頁上的 VNC 主控台通常無法正常顯示。

</details> <details> <summary><b>Q: 服務無法啟動怎麼辦?</b></summary>

A: 在服務管理中查看即時日誌，或執行:

```bash
journalctl -u mihomo -n 50
```

Docker 部署使用 `docker logs --tail 50 mihomo`。

常見原因:

- 連接埠被佔用
- 設定檔案格式錯誤(可以從 `/root/.config/mihomo/mscript/backups/` 恢復修改前的設定)
- 憑證檔案不存在
- Mihomo 版本過舊，不認識新協定的設定(見[升級 Mihomo 核心](#升級-mihomo-核心))

</details> <details> <summary><b>Q: 客戶端提示不支援某個協定或欄位怎麼辦?</b></summary>

A: 新協定和新功能需要較新版本的 Mihomo 核心，請升級客戶端或其核心。分享連結只包含常見參數，使用 ECH、TLS 偽裝等功能時請匯入 YAML 設定。

</details> <details> <summary><b>Q: 啟用 TCP Brutal 後客戶端連不上?</b></summary>

A: TCP Brutal 需要伺服器安裝 [tcp-brutal](https://github.com/apernet/tcp-brutal) 核心模組。可以先安裝核心模組，或重新部署該節點並關閉 TCP Brutal(保留多路復用即可)。

</details> <details> <summary><b>Q: 下載腳本時提示 Cannot write to 'main.zip'?</b></summary>

A: 目前終端所在的目錄已經被刪除(例如在其它終端刪除了 MScript-main)。先執行 `cd ~` 回到使用者目錄，再重新下載。

</details> <details> <summary><b>Q: 如何完全解除安裝?</b></summary>

A:

1. 使用程式的解除安裝功能(推薦，服務管理頁面按 `u`，輸入 `yes` 確認)。可以選擇同時刪除 Docker 映像檔，以及讓 acme.sh 不再續期 MScript 申請的憑證；acme.sh 中的其它憑證不會被處理
2. 或手動執行:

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

3. 如需完全刪除腳本檔案(包括其中的 Python 環境)，請在使用者目錄下執行如下命令

```bash
cd ~ && rm -rf MScript-main main.zip
```

</details>

## 🔒 安全建議

1. **定期更新** - 保持系統、腳本和 Mihomo 核心最新版本
2. **強密碼** - 使用複雜的密碼/UUID(留空時程式會隨機產生)
3. **防火牆** - 只開放必要連接埠
4. **監控日誌** - 定期檢查異常存取
5. **備份設定** - 定期備份 `/root/.config/mihomo` 目錄(其中的 `mscript/state.yaml` 含有密碼和金鑰)
6. **訂閱連結** - 優先使用網域憑證或 IP 憑證；訂閱連結不要公開分享，洩露後在訂閱管理中修改存取路徑

## 📝 更新日誌

### v3.2.1 (2026-12-19)

- 修正表單中的輸入框(節點名稱、連接埠、密碼等)看不到輸入的內容

### v3.2.0 (2026-12-19)

- 全新視覺：深色、日間、高對比三種主題，方角色塊風格；協定與出站使用固定顏色與字母代號；頂欄顯示所在位置、服務狀態與未套用的草稿，底部提示條給出下一步
- 動效：頁面轉場、資料過場、執行狀態呼吸燈、部署成功效果、啟動動畫（含啟動自我檢查）；`F3` 介面設定可選完整／簡化／關閉，也可以用環境變數 `TEXTUAL_ANIMATIONS` 指定
- 視覺化：首頁點陣流量圖、節點監聽狀態與即時速率；新增即時連線頁（首頁按 `k`）；分流總覽的規則占比條；套用修改的四步驟流程條與差異摘要；記錄活動統計與熱門目標；代理群組顯示執行中的選擇與延遲；備份時間軸
- 更易用：部署時按 `h` 回答 3 個問題推薦協定；表單顯示必填項目完成度；草稿有未套用的修改時離開前會確認；危險操作預設聚焦「取消」
- 即時資料透過外部控制器唯讀取得（需在「一般設定」中開啟外部控制器）

### v3.1.2 (2026-12-19)

- 軟體和文件支援 English、Русский、فارسی、繁體中文、简体中文：第一次啟動時選擇介面語言，任意頁面按 `F2` 切換(也可以用 `--language` 指定)；安裝腳本的提示跟隨系統語言
- README 提供各語言版本(頁面頂部切換)

### v3.1.1 (2026-12-19)

- 客戶端設定的 server 改為伺服器公網 IP，憑證網域只作為 SNI(修復自簽憑證使用的網域無法解析時連線失敗)；已部署的節點在節點詳情中按 `g` 重新產生客戶端設定即可
- 新增「通過 CDN 存取」選項(WS / gRPC / XHTTP 傳輸層，TLS 或無 TLS)：預設不經過 CDN、客戶端直連伺服器 IP；開啟後填寫 CDN 網域，客戶端的 server、SNI 和 Host 都使用該網域；部署後可以在節點詳情中按 `n` 隨時修改
- 訂閱伺服器: 修復剛開機不久時修改訂閱後可能不會立即生效

### v3.1.0 (2026-12-19)

- 新增訂閱連結：把客戶端設定發布為 HTTPS 訂閱連結和二維碼(訂閱伺服器只用 Python 標準函式庫實現，以 `mscript-sub` 服務運行)
  - 憑證可選網域憑證、IP 憑證(Let's Encrypt 短期憑證，自動續期)或自簽憑證(會明確提示關閉憑證校驗的風險)
  - 存取路徑可自訂或隨機產生；可選 age 加密(ASCII armor，X25519，用標準函式庫實現，已通過官方測試向量)
  - 訂閱管理：隨時修改訂閱對應的客戶端設定檔案、存取路徑、更新間隔和加密方式，修改後立即生效；憑證續期後自動載入
  - 部署節點成功後提醒產生客戶端設定並建立訂閱連結；首頁按 `b`、設定模組、命令面板、客戶端設定預覽頁都可以進入
- 客戶端設定可以指定檔名，重新產生同名檔案後使用它的訂閱連結自動更新
- 開關改為加長的滑塊，開啟顯示綠色「✓ 開啟」、關閉顯示「✗ 關閉」；多選清單用 ✓ / ✗ 標出是否選中
- 自簽憑證帶 subjectAltName(網域或 IP)
- 解除安裝時同時刪除訂閱伺服器
- 全新介面：MScript 配色主題(`Ctrl+T` 可切換並儲存)、漸層 Logo、帶時鐘的標題列
- 首頁即時狀態卡片：服務運行時長和記憶體、系統負載和記憶體、即時流量速率與趨勢圖(外部控制器)、節點數量
- 首頁節點預覽，`c` / `y` / `v` 直接複製分享連結、複製 YAML、顯示二維碼；沒有節點時顯示推薦協定卡片，一鍵進入部署
- 命令面板(`Ctrl+P`)：搜尋並跳轉到任意功能、協定部署、節點和設定模組；`?` 顯示目前頁面的快捷鍵
- 部署精靈：協定卡片(傳輸層、憑證、Reality、CDN 標籤)和關鍵字篩選，步驟條，部署步驟清單與下載進度條，完成後直接顯示二維碼
- 設定模組改為分組卡片；新增「分流總覽」，用樹狀圖和條狀圖展示流量去向
- 即時日誌依等級著色並高亮連線的目標、規則和出站，支援篩選、暫停、只看警告和錯誤
- 確認對話框支援 `y` / `n`；終端較小時自動精簡首頁布局

### v3.0.0 (2026-12-18)

- 改為終端圖形介面(TUI)：首頁、部署精靈、節點詳情、服務管理與即時日誌
- 部署表單只顯示目前選項需要填寫的內容，輸入錯誤即時提示；部署前展示完整設定供確認
- 節點詳情可隨時查看 YAML、Compact、分享連結和二維碼，一鍵複製；公網 IP 變化後可重新產生客戶端設定
- 同一協定可以部署多個節點(修改節點名稱)
- 修改 `config.yaml` 時保留註解和手寫內容，每次修改前自動備份
- 解除安裝時只處理 MScript 申請的憑證，不再刪除 acme.sh 中的其它憑證
- 新增「設定模組」：出站代理(分享連結/訂閱匯入、WARP 等範本)、代理集合、代理群組、規則集合(Geo / SukkaW 預設)、規則與子規則編輯、分流精靈
- 新增 DNS(fake-ip / redir-host 範本)、一般設定、TUN、嗅探的表單編輯，以及任意頂層設定的 YAML 編輯
- 新增客戶端設定匯出：用已部署的節點產生完整的客戶端設定
- 修改先進入草稿，預覽差異、`mihomo -t` 驗證後寫入；支援外部控制器熱重載，可以從備份撤銷
- 安裝腳本改用 uv 提供 Python 3.12，不再依賴系統自帶的 Python 版本；不再執行全系統升級
- 移除原來的命令列選單介面

### v2.1.0 (2026-12-17)

- 新增 VMess、Snell、Sudoku、ShadowQUIC、TrustTunnel 協定(需要 mihomo v1.19.35 及以上)
- 支援多個協定同時部署,憑證依網域分開存放;主選單新增「查看/刪除已部署的協定」
- 新增可選功能:ECH、WebSocket / gRPC / XHTTP 傳輸、ShadowTLS v3 / JLS / Restls 偽裝、sing-mux 多路復用(可選 TCP Brutal)、bbr-profile、Hysteria2 偽裝站、Mieru traffic-pattern、AnyTLS padding-scheme、Shadowsocks 多使用者和 simple-obfs
- 修復:全新系統上不會安裝 mihomo(依賴偵測始終判定命令已存在)
- 修復:acme.sh 續期憑證後 mihomo 不會載入新憑證
- 修復:重新部署後新設定不生效;在 systemd 與 Docker 之間切換部署方式時連接埠衝突
- 修復:Docker 部署時 Reality / VLESS Encryption 無法產生金鑰;服務狀態、重新啟動、日誌支援 Docker 部署
- 修復:Shadowsocks ShadowTLS v3 客戶端設定缺少密碼;Hysteria2 客戶端頻寬方向
- TUIC 的使用者標識改為必須是 UUID

### v2.0.0 (2025-11-25)

- 正式加入對 Docker 部署的支援
- 所有的設定產生方式都改為使用 Pyyaml

### v1.5.0 (2025-11-24)

- 將部分子類共有的方法提升到基底類別裡
- 程式碼易讀性最佳化
- 新增對 Vless Encryption 協定的支援

### v1.0.0 (2025-11-22)

- ✨ 首次發布
- ✅ 支援 6 種協定
- ✅ TLS 和 Reality 雙模式
- ✅ 自動憑證管理
- ✅ 完整的服務管理功能

## ⚠️ 目前已知的存在的問題

1. (v2.1.0 已修復)在使用 acme.sh 自動更新管理憑證時，更新後的憑證不會自動替換掉 mihomo 工作目錄下的過期憑證。使用 v2.1.0 之前版本安裝的使用者可以執行以下命令解決該問題(請將 example.com 替換為你正在使用的網域)：

使用 Systemd 方式安裝的:

```bash
~/.acme.sh/acme.sh --install-cert -d example.com \
--key-file       /root/.config/mihomo/server.key \
--fullchain-file /root/.config/mihomo/server.crt \
--reloadcmd      "systemctl restart mihomo"
```

使用 Docker 方式安裝的:

```bash
~/.acme.sh/acme.sh --install-cert -d example.com \
--key-file       /root/.config/mihomo/server.key \
--fullchain-file /root/.config/mihomo/server.crt \
--reloadcmd      "docker restart mihomo"
```

2. 本機已安裝 Mihomo 時腳本不會自動升級核心，需要手動升級，見[升級 Mihomo 核心](#升級-mihomo-核心)。

3. 在 v3.0.0 之前部署的節點沒有儲存客戶端設定，節點詳情中只能看到服務端設定；重新部署該節點後即可查看。

## 📄 開源協定

本專案採用 MIT 協定 - 詳見 [LICENSE](LICENSE) 檔案

## 🙏 致謝

- [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo) - 核心代理程式([文件](https://wiki.metacubex.one/))
- [acmesh-official/acme.sh](https://github.com/acmesh-official/acme.sh) - SSL 憑證管理
- [Let's Encrypt](https://letsencrypt.org/) - 免費 SSL 憑證
- [Textual](https://github.com/Textualize/textual) - 終端介面框架
- [astral-sh/uv](https://github.com/astral-sh/uv) - Python 環境管理
- [Mihomo Scripts](https://github.com/iahfdoa/mihomo-scripts) - 本專案部分程式碼引用自該專案
- [Claude ](https://claude.ai/)- 特別鳴謝！天下才共一石，Claude 獨得 9.5 斗，我得 0.5 斗

## ⚠️ 免責聲明

本工具僅供學習交流使用，請遵守當地法律法規。使用本工具產生的任何後果由使用者自行承擔。

程式碼基本為 AI 產生，文件也為 AI 產生。本人程式能力較弱，BUG 回饋後處理較慢請見諒。我可以保證截至程式碼完成時程式碼中每一個模組均實際測試過(在 Ubuntu22.04.5 LTS 環境下)。我主要是做一個拋磚引玉的工作，希望有大佬能幫助完善該腳本。

v2.1.0 新增的協定和功能已使用 Mihomo v1.19.35 進行端到端測試(服務端設定載入、客戶端連通)；Docker 部署和 acme.sh 正式憑證流程尚未在真實伺服器上完整測試，歡迎回饋問題。

v3.1.0 的訂閱伺服器已在本機用真實的 HTTPS 連線測試(下載、404、修改後自動生效、age 加密內容可解密)，age 加密通過 age 官方測試向量驗證；IP 憑證和網域憑證的實際申請、各客戶端對 age 加密訂閱的支援尚未實測，歡迎回饋問題。

v3.0.0 的安裝腳本和終端介面已在 Ubuntu 22.04.5 LTS 上實際運行驗證，產生的節點設定與 v2.1.0 逐字一致；設定模組產生的設定尚未用真實的 Mihomo 實測，部署到真實伺服器(systemd / Docker、acme.sh)的完整流程尚未實測，歡迎回饋問題。

## 📄 下一步計畫

1. 聽取回饋，及時解決存在的 BUG。
2. ~~改用終端圖形介面(TUI)~~ (v3.0.0 已完成)
3. ~~伺服器端分流：出站代理、代理群組、規則集合(Geo / SukkaW 預設、自訂、手寫)與規則編輯，選擇分流到哪個代理群組即可自動產生規則~~ (v3.0.0 已完成)
4. ~~DNS、一般設定等其它模組的設定；產生完整的客戶端設定~~ (v3.0.0 已完成)
5. ~~訂閱連結：HTTPS 訂閱、二維碼、age 加密~~ (v3.1.0 已完成)
6. 客戶端 Profile：在 MScript 中管理客戶端自己的設定檔案

## 📧 聯絡方式

- Issue: [GitHub Issues](https://github.com/uwaru/MScript/issues)

---

<div align="center">

**如果這個專案對你有幫助,請給個 ⭐ Star 支持一下!**

Made with ❤️ by [uwaru]

</div>
