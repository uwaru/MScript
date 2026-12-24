# MScript/M-TUI - 基於 Mihomo 的伺服器端多協定一鍵部署腳本/面板

<p align="center"><a href="README.en.md">English</a> | <a href="README.ru.md">Русский</a> | <a href="README.fa.md">فارسی</a> | <b>繁體中文</b> | <a href="README.md">简体中文</a></p>

<div align="center">

**一鍵部署多種代理協定，管理分流、用戶端設定、訂閱和防火牆的終端面板**

![總覽](screenshots/zh-Hant/dashboard.png)

</div>

---

## 📖 簡介

MScript(M-TUI)是一個基於 [Mihomo](https://github.com/MetaCubeX/mihomo) 的伺服器端多協定部署與管理面板。它運行在 SSH 終端裡，用數字鍵換頁，方向鍵和滑鼠都能操作。流量去了哪裡、有沒有出問題、該按哪個鍵，都直接寫在介面上。

- **部署**：一鍵部署和管理 13 種代理協定，所有協定都以 Mihomo listener 的形式運行，可以同時部署多個；部署完成後直接給出可匯入用戶端的設定、分享連結和 QR Code
- **分流與設定**：在圖上查看和修改分流，編輯線路、代理群組、規則集合(Geo / SukkaW 預設)、規則、DNS、TUN、嗅探等模組；寫入之前先列出改了什麼，並用 `mihomo -t` 驗證，隨時可以復原
- **用戶端設定**：給手機、電腦、路由器各做一份完整的設定，分流規則已經配好，還可以繼續修改；伺服器的節點變了，設定會自動跟上
- **訂閱連結**：把用戶端設定變成一個連結和 QR Code，裝置匯入一次，以後自動更新；能看到哪台裝置還沒有拿到最新的
- **防火牆**：看清哪些連接埠被擋住，直接放行或關閉；部署節點時順便放行

無需複雜設定，適合新手和進階使用者。

## ✨ 功能特性

- 🚀 **一鍵部署** - 自動下載 Mihomo、申請憑證、產生金鑰和設定，順便放行防火牆連接埠
- 🖥️ **終端圖形介面** - 數字鍵換頁，方向鍵/滑鼠操作；表單只顯示需要填寫的內容，填到哪一項就講解哪一項，連接埠和網域當場檢查
- ⚒️ **部署方式"雙料特工"** - Systemd 和 Docker 雙模式
- 🔧 **多協定支援** - 支援 13 種主流代理協定，可同時部署多個，同一協定也可以部署多個節點
- 🎯 **多種安全模式** - TLS(可選 ECH)、Reality、ShadowTLS v3 / JLS / Restls 偽裝任你選擇
- 🚚 **多種傳輸層** - WebSocket / gRPC / XHTTP，可套 CDN
- 🔒 **憑證管理** - 自動申請和續期 SSL 憑證，依網域分開存放
- 📋 **節點詳情** - 隨時查看每個節點的參數和講解、YAML、Compact、分享連結和 QR Code，一鍵複製；按 `e` 改連接埠、密碼和加密方式，給別人加使用者，沒有改的保持不變
- 🔀 **伺服器端分流** - 從左到右畫出節點、規則和去向，可以直接調整；編輯線路(WARP 等，支援分享連結/訂閱匯入)、代理集合、代理群組、規則集合(Geo / SukkaW 預設)、規則與子規則；分流精靈選好網站和線路就能產生規則
- 🧱 **防火牆管理** - 支援 ufw、firewalld、nftables、iptables，放行和關閉連接埠；mihomo 的管理連接埠不能放行，SSH 正在使用的連接埠不能關閉
- 📦 **用戶端設定管理** - 新建、匯入、改名、複製、備份；節點、分流、代理群組、DNS、TUN 等都能編輯；自動跟上伺服器的節點
- 🔗 **訂閱連結** - 網域憑證、IP 憑證、自簽憑證，或只在區域網路裡使用的 HTTP；自訂或隨機存取路徑，可選 age 加密；顯示每台裝置最近一次更新的時間
- 🧩 **所有設定項都有表單** - 28 種線路、20 種入站、DNS、hosts、連接埠轉發、TUN、嗅探、控制器、時間同步等，不用手寫 YAML；少用的設定平時收起來，需要時再展開
- ✅ **先驗證再套用** - 修改先進入草稿，列出改了什麼，`mihomo -t` 驗證通過後才寫入，支援熱重載和從備份復原
- 💾 **設定安全** - 修改 `config.yaml` 時保留其中的註解和手寫內容，每次修改前自動備份
- 🩺 **體檢** - 按 `f` 逐項檢查服務、連接埠、防火牆、憑證、線路等，寫明影響、原因和該按哪個鍵
- 📈 **即時視覺化** - 總覽顯示流量圖、流量去向和正在存取的網站；連線頁依速度排列，能看每台裝置用了多少；日誌翻譯成日常語言
- 📊 **服務管理** - 運行狀態、重新啟動、日誌、解除安裝，自動識別 Systemd / Docker 部署
- 🎨 **介面與動效** - 深色、日間、高對比三套主題，支援真彩和 256 色終端；動效可以簡化或關閉；介面有 5 種語言

## 🖼️ 介面預覽

> 截圖使用範例資料(範例 IP、範例網域、虛構的主機名稱和運行狀態)。

| 選協定：說出你的情況，最適合的排在前面 | 部署完成：掃碼就能用，接下來做什麼寫在旁邊 |
| :---: | :---: |
| ![選協定](screenshots/zh-Hant/protocols.png) | ![部署完成](screenshots/zh-Hant/deploy-done.png) |
| **分流：線越粗流量越大，選中一條規則就能看懂它** | **分流精靈：選網站和線路，自動寫好規則** |
| ![分流](screenshots/zh-Hant/overview.png) | ![分流精靈](screenshots/zh-Hant/wizard.png) |
| **防火牆：綠線能進來，紅線被擋住，按一下就放行** | **用戶端設定：每份設定怎麼到裝置上，哪台還沒更新** |
| ![防火牆](screenshots/zh-Hant/firewall.png) | ![用戶端設定](screenshots/zh-Hant/clients.png) |
| **連線：每個連線走了哪條線，每台裝置用了多少** | **日誌：翻譯成日常語言，右邊匯總報錯和處理建議** |
| ![連線](screenshots/zh-Hant/connections.png) | ![日誌](screenshots/zh-Hant/logs.png) |
| **體檢：逐項檢查，告訴你哪裡不對** | **我想…：按空格說出想做的事，直接開啟對應的頁面** |
| ![體檢](screenshots/zh-Hant/checkup.png) | ![我想…](screenshots/zh-Hant/goals.png) |
| **設定：每張卡片寫著這一項現在的狀態** | **講解：在任何頁面按 `?`，每個區域是什麼都寫在上面** |
| ![設定](screenshots/zh-Hant/modules.png) | ![講解](screenshots/zh-Hant/guide.png) |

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

**用戶端要求**：新協定和新功能(ECH、XHTTP、JLS、Restls、Sudoku、ShadowQUIC、TrustTunnel、Snell v6 等)需要用戶端使用較新版本的 Mihomo 核心，推薦直接匯入 YAML 設定。

## 🚀 快速開始

### 系統要求

- **作業系統**：Linux，如 Ubuntu 20.04+、Debian 10+、Rocky / AlmaLinux 9+、Fedora、Arch Linux、Alpine Linux
- **Python**：不需要預先安裝。安裝腳本會用 [uv](https://github.com/astral-sh/uv) 下載 Python 3.12，放在腳本目錄中，不影響系統自帶的 Python
- **權限**：Root 使用者權限
- **架構**：x86_64、ARM64、ARMv7
- **終端**：支援 UTF-8 的 SSH 終端(如 Windows Terminal、iTerm2、Xshell、FinalShell)，視窗建議 140 欄 × 40 列以上，越大顯示的內容越多。VPS 網頁上的 VNC 主控台可能顯示不正常
- **網路**：能夠存取 GitHub、PyPI 和憑證頒發機構(Let's Encrypt)；Docker 部署還需要能拉取 Docker 映像檔

### 一鍵安裝

1. 回到使用者目錄，下載最新版本並進入工作目錄(如果提示找不到 unzip，請先用 `apt install unzip` 等命令安裝)

```bash
cd ~ && wget https://github.com/uwaru/MScript/releases/latest/download/MScript-main.zip && unzip MScript-main.zip && cd MScript-main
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
cd ~ && rm -rf MScript-main MScript-main.zip main.zip
```

```bash
wget https://github.com/uwaru/MScript/releases/latest/download/MScript-main.zip && unzip MScript-main.zip && cd MScript-main && bash install_dependencies.sh
```

> 如果下載時提示 `MScript-main.zip: No such file or directory` / `Cannot write to 'MScript-main.zip'`，說明目前終端所在的目錄已經被刪除，先執行 `cd ~` 再重新下載。

### 升級 Mihomo 核心

偵測到本機已安裝 Mihomo 時，腳本不會自動升級它。新協定需要 Mihomo v1.19.35 及以上，可以用 `mihomo -v` 查看目前版本(總覽和服務頁面也會顯示)。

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

### 介面

左側是導覽，分成伺服器端和用戶端兩個工作區，按 `0` 切換：

| 按鍵 | 伺服器端 | 用戶端 |
| ---- | ---- | ---- |
| `1` | 總覽：有沒有問題、流量和節點 | 設定列表：所有用戶端設定 |
| `2` | 連線：正在進行的每個連線 | 節點管理：這份設定裡的節點 |
| `3` | 分流：節點 → 規則 → 去向 | 分流：這份設定的規則 |
| `4` | 防火牆：放行和關閉連接埠 | 代理群組 |
| `5` | 設定：線路、代理群組、DNS 等模組 | 設定：連接埠、DNS、TUN、備份等 |
| `6` | 日誌 | 訂閱：連結、QR Code 和裝置 |
| `7` | 服務：狀態、重新啟動、解除安裝 | 預覽：完整內容和放進裝置的方法 |

每一項下面都寫著它現在的狀態，比如「2 個連接埠沒放行」。任何頁面都可以使用：

| 按鍵 | 功能 |
| ---- | ---- |
| `空格` | 我想…：輸入想做的事(如 `手機`、`慢`、`廣告`)，開啟對應的頁面並選好選項 |
| `?` | 講解：在目前頁面上標出每個區域是什麼、怎麼用，並列出能用的按鍵 |
| `Ctrl+P` | 搜尋並跳轉到任意功能、協定、節點和設定模組 |
| `F2` | 切換介面語言(English / Русский / فارسی / 繁體中文 / 简体中文)，切換後自動重新啟動 |
| `F3` | 介面設定：主題、顏色數量(真彩 / 256 色)、動效(完整 / 簡化 / 關閉)、啟動動畫、語言 |
| `Ctrl+L` | 畫面錯亂時重繪 |
| `Esc` | 返回 |

螢幕底部會顯示目前頁面可用的按鍵，也可以直接用滑鼠點擊。

### 總覽

啟動後進入總覽：

- **頂部**：平時是一句「一切正常」和各項檢查的結果；出了問題時寫明影響、原因和該按哪個鍵
- **下載**：即時速率、累計流量和最近幾分鐘的流量圖，顏色代表流量去了哪裡
- **流量去向**：左邊是節點(協定、連接埠、是否在監聽、速率、連線數和裝置數)，右邊是去向，線越粗越快；按 `↑` `↓` 選中一個節點，它的線會亮起來
- **右側**：選中節點的常用操作和誰在用、正在存取的網站、伺服器的資源佔用
- **最近動靜**：新裝置連上、線路切換、報錯和部署記錄，報錯帶有處理建議
- **還沒有節點時**：顯示推薦的協定卡片(如 Vless + Reality，不需要網域和憑證)，選中即可開始部署

| 按鍵 | 功能 |
| ---- | ---- |
| `n` | 部署節點 |
| `f` | 體檢 |
| `↑` `↓` + `Enter` | 選擇節點，查看全部參數和講解 |
| `c` / `y` | 複製選中節點的分享連結 / 用戶端 YAML |
| `v` | 顯示選中節點的 QR Code(手機掃碼匯入) |
| `d` | 刪除選中的節點 |
| `e` | 開啟即時資料 |
| `t` | 重新啟動 Mihomo |
| `a` / `u` | 套用草稿中的修改 / 備份與還原 |
| `b` | 訂閱連結 |
| `q` | 結束 |

> 流量、連線和延遲來自 Mihomo 的外部控制器。還沒有開啟時按 `e`，會設定成只監聽本機並產生隨機金鑰，確認後生效。

### 體檢

按 `f` 逐項檢查服務、連接埠、防火牆、設定、憑證、去向、報錯、資源、即時資料和訂閱。有問題的寫明影響和原因，並給出可以直接按的鍵；按 `c` 複製診斷資訊(不含密碼)，方便傳給別人幫忙看。

### 部署節點

1. **選協定**：13 種協定排在一張表裡，標出傳輸方式、是否需要網域、是否抗丟包、能否過 CDN 和偽裝。按 `d`(網域)、`w`(網路)、`c`(CDN)說出你的情況，最適合的會排到前面，右邊寫著為什麼適合你、要準備什麼
2. **填設定**：只顯示目前選項需要填寫的內容，帶 `*` 的必填，其它的都有預設值。右上講解目前這一項，右下是部署後會得到什麼；連接埠有沒有被佔用、網域有沒有指向這台伺服器，當場檢查
   - **基本設定**：部署方式(Systemd / Docker)、節點名稱、連接埠(預設是未被佔用的隨機連接埠)、順便放行連接埠(防火牆會攔截時出現)
   - **安全層**：TLS / Reality / TLS 偽裝 / 無 TLS(視協定而定)；TLS 需要網域、憑證類型和信箱，可選 ECH
   - **傳輸層**：TCP / WebSocket / gRPC / XHTTP(視協定而定)
   - **多路復用**：可選 sing-mux 和 TCP Brutal
   - **協定參數**：密碼/UUID 等留空自動產生
3. **部署**：檢查環境、安裝 Mihomo、產生金鑰、放行連接埠、準備憑證、寫入設定、啟動服務，最後確認連接埠真的在監聽。有需要留意的事(如自簽憑證、需要開放 80 連接埠)時會先讓你確認
4. **完成**：右邊是 QR Code，`c` 複製連結，`y` 複製 YAML，`b` 放進用戶端設定；開啟了自動同步的用戶端設定會自動加上這個節點
5. **沒有成功時**：寫明是哪一步、為什麼(如連接埠被 nginx 佔用)和可以怎麼做：換個連接埠再試、改用自簽憑證、撤銷這次部署(還原成原來的設定，關閉這次放行的連接埠)，或複製診斷資訊

**注意：產生的用戶端設定中，server 一律是伺服器公網 IP，憑證網域放在 SNI(`sni` / `servername`)中，因此自簽憑證可以使用任意網域，不需要該網域解析到伺服器。需要經過 CDN 時，在部署表單的「透過 CDN 存取」中填寫 CDN 網域(見[傳輸層](#傳輸層))。**

### 節點詳情

在總覽中選中節點，按 `Enter` 開啟。

![節點詳情](screenshots/zh-Hant/node.png)

| 頁籤 | 內容 |
| ---- | ---- |
| 參數 | 全部參數，右邊寫著每一項的作用(按 `i` 收起)；密碼預設隱藏；防火牆有沒有放行、服務管理命令、憑證位置 |
| 用戶端 YAML | 可以直接放進用戶端設定的 proxies |
| Compact | 單行格式 |
| 分享連結 / QR Code | 支援分享連結的協定，手機用戶端可以直接掃碼 |
| Surge 格式 | 僅 Snell v4/v5 |
| 伺服器端設定 | 這個節點在 `config.yaml` 中的 listener |

| 按鍵 | 功能 |
| ---- | ---- |
| `e` | 編輯：改連接埠、密碼、加密方式等設定，新增更多使用者(每人一個連結)和更多連接埠；沒有改的保持不變 |
| `c` / `y` / `o` | 複製分享連結 / YAML / Compact |
| `v` | QR Code(多個連結時用 `←` `→` 切換) |
| `x` | 顯示或隱藏密碼 |
| `g` | 伺服器公網 IP 變化後，用新的位址重新產生用戶端設定 |
| `n` | CDN 設定：是否透過 CDN 存取、CDN 網域(WS / gRPC / XHTTP 節點) |
| `w` | 開啟防火牆 |
| `d` | 刪除節點 |
| `Esc` | 返回 |

複製使用終端的 OSC 52 功能，需要終端支援(Windows Terminal、iTerm2、kitty 等)；不支援時可以按住 `Shift` 用滑鼠選取文字複製。

### 設定模組(分流、出站、DNS 等)

按 `5` 進入「設定」，`config.yaml` 中的各項設定都可以用表單編輯；按 `3` 可以在圖上直接修改分流。所有修改先儲存在**草稿**中，確認後統一寫入：

1. 在各模組中修改(可以連續修改多個模組)，右上角會提示有未套用的修改
2. 按 `a`(在分流圖中按 `s`)開啟「套用修改」：左邊用日常語言列出改了什麼，右邊是 `config.yaml` 的逐行對比
3. 自動用 `mihomo -t` 驗證修改後的設定(Docker 部署時用 Mihomo 映像檔驗證)；驗證失敗不能寫入
4. 寫入 `config.yaml`(寫入前自動備份)並重新載入：設定了外部控制器的 Systemd 部署直接熱重載，否則重新啟動服務
5. 不滿意可以在「備份與復原」中還原到任意一次修改之前，還原前會先告訴你會變成什麼樣；按 `x` 放棄草稿中未套用的修改

| 模組 | 說明 |
| ---- | ---- |
| 分流精靈 | 選網站(預設或自訂的規則集合) → 選線路(已有的代理群組/線路、DIRECT、REJECT，或新建代理群組) → 自動產生 `rule-providers` 和 `rules`；右下角列出將要做的改動，不會生效的規則會提醒你；可以只對指定的節點生效(`IN-NAME`) |
| 分流圖 | 從左到右是節點、規則和去向，線的粗細是即時流量；選中一條規則，下面用一句話說明它。`[` `]` 調整順序，`z` 復原，`w` 開啟精靈 |
| 規則 | 列出所有規則並逐條檢查(格式、引用的出站和規則集合是否存在、MATCH 之後不會生效的規則、重複規則)；用表單或文字新增、修改、刪除、調整順序，AND / OR / NOT 每行寫一個條件，也可以從清單裡選 |
| 規則集合 | 預設 50 多個常用規則集：[MetaCubeX meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) 的 GeoSite / GeoIP(mrs 格式)和 [SukkaW](https://ruleset.skk.moe) 的規則集；也可以自訂位址、本地檔案或直接寫規則(inline) |
| 子規則 | `sub-rules`，在主規則中用 `SUB-RULE,(條件),子規則名` 進入 |
| 線路 | 伺服器存取目標網站時使用的出站代理，如 Cloudflare WARP、其它伺服器；可以貼上分享連結、base64 訂閱內容、YAML 匯入，或填寫訂閱位址一次性匯入；也可以選一種類型填表單(WireGuard/WARP、VLESS、Hysteria2、Shadowsocks、SOCKS5 等 28 種) |
| 代理群組 | `select` / `url-test` / `fallback` / `load-balance`，成員按選擇的先後排序；可以包含所有線路、排除一些類型、設定測速條件 |
| 代理集合 | `proxy-providers`：訂閱位址、本地檔案或直接寫節點，可設定篩選和健康檢查，也可以批次修改節點(改名、UDP、先經過哪條線路等) |
| 入站 | 流量從哪裡進來：部署的節點、本地代理(HTTP / SOCKS5)、透明代理(Redirect / TPROXY / TUN)、連接埠轉發等；沒有密碼又不是只監聽本機時會提醒你 |
| 本地代理和登入 / 連接埠轉發 | `mixed-port` 等連接埠、哪些裝置能用、使用者名稱和密碼；`tunnels` 把一個連接埠的流量轉發到固定的位址，可以經過某條線路 |
| DNS / hosts | 表單編輯，或套用 redir-host / fake-ip 範本(境外或國內 DNS)；可以按網域指定伺服器、設定什麼時候用備用伺服器；「新增伺服器」幫你選經過哪條線路、強制 HTTP/3 等參數 |
| TUN / 嗅探 | 哪些網段、網路卡、使用者進入 TUN；每種協定嗅探哪些連接埠、是否取代目標 |
| 一般設定 / 控制器和網頁面板 | 執行模式、日誌等級、IPv6、連線方式；外部控制器(熱重載和即時資料需要)、金鑰和網頁面板，控制器不是只監聽本機時會提醒你 |
| 時間同步 / 憑證 / Geo 資料 / 快取和實驗功能 | 系統時間不準時使用網路時間；控制器的憑證和額外信任的憑證；Geo 資料的下載和更新；重新啟動後保留什麼 |
| 其它模組 | 直接用 YAML 編輯任意頂層設定；mihomo 不認識的鍵會提醒你 |
| 備份與復原 | 查看每份備份還原後會有什麼變化，還原到任意一份 |

表單裡先列出常用的設定，開啟「顯示全部設定」可以看到其餘的；右邊講解目前這一項，並寫著它在設定檔裡的名稱。儲存時只寫入你改過的項，其它設定、註解和手寫內容保持原樣。

| ![線路表單](screenshots/zh-Hant/line.png) | ![編輯節點](screenshots/zh-Hant/node-edit.png) |
| :---: | :---: |
| **填表單新增線路：右邊講解目前這一項** | **編輯節點：給別人單獨的密碼，改連接埠和其它設定** |

各清單頁面的常用按鍵：`a` 新增、`e`/`Enter` 編輯、`y` 以 YAML 編輯、`d` 刪除(同時清理代理群組和規則中對它的引用，刪除前會列出)、`[` `]` 調整順序；改名時規則和代理群組中的引用會一起修改。

分流範例：伺服器存取 OpenAI、Claude 等 AI 服務時走 WARP

1. 「線路」→ `a` → 選擇 WireGuard / WARP，填寫 wgcf 產生的私鑰和位址
2. 「分流精靈」→「常用的網站」選擇 `OpenAI / ChatGPT`、`Anthropic / Claude` →「走哪條線路」選擇「新建代理群組…」，名稱 `AI`，成員選擇 `WARP`、`DIRECT` → 預覽並產生
3. 按 `a` 開啟「套用修改」，確認改動和驗證結果後寫入

### 🧱 防火牆

按 `4` 開啟。每條線是一個連接埠：綠線穿過牆，表示外面能連上；紅線停在牆前，表示被擋住了。

- **要放行的連接埠**：節點、訂閱伺服器、憑證續期(80)和 SSH 用到的連接埠，一眼就能看出哪個被擋住
- **放行了但沒用到**：比如刪除節點後留下的連接埠，不認識的可以關掉
- **只給本機用，不能放行**：mihomo 的管理連接埠(外部控制器)，以及沒有密碼的本地代理和 DNS 連接埠。包含它們的連接埠範圍也會被拒絕；如果現在外面能存取到，會提醒你，按 `Enter` 就能關掉

| 按鍵 | 功能 |
| ---- | ---- |
| `Enter` | 放行或關閉選中的連接埠 |
| `a` | 放行所有用到的連接埠 |
| `n` | 放行別的連接埠，如 `8080/tcp`、`5000-5010/udp` |
| `o` / `x` | 開啟 / 停用防火牆(ufw、firewalld)；開啟前會先放行 SSH 和用到的連接埠 |
| `r` | 重新檢查 |

支援 ufw、firewalld、nftables 和 iptables，自動識別正在起作用的那個。SSH 正在使用的連接埠不能在這裡關閉。nftables 中放行的連接埠在伺服器重新開機後會失效，iptables 需要安裝 `iptables-persistent` 才能保存，頁面上會說明。

> 雲端服務商的安全群組不歸這裡管，需要在服務商的網頁控制台中另外放行同樣的連接埠。

### 📦 用戶端設定

按 `0` 切換到用戶端。一份用戶端設定包含節點、分流規則、代理群組、DNS 等全部內容，可以直接匯入 Clash Verge Rev、Mihomo Party、FlClash 等使用 mihomo 核心的用戶端。

| 設定列表 | 新建設定 |
| :---: | :---: |
| ![設定列表](screenshots/zh-Hant/clients.png) | ![新建設定](screenshots/zh-Hant/client-new.png) |

1. **新建**：在設定列表按 `n`，選好給什麼裝置用(手機 / 電腦 / 路由器)就可以建立，其它的都有預設值。分流方式可以選常用分流(廣告、AI、串流媒體、Telegram 單獨分組)、精簡分流或全域代理
2. **匯入**：按 `i` 貼上完整的 YAML 或分享連結，或填寫訂閱位址(只匯入一次，不會自動更新)
3. **編輯**：選中一份設定後，左側 `2` 到 `7` 編輯的就是它：增減節點、調整分流、修改代理群組、DNS、TUN，也可以在「預覽」中直接改 YAML
4. **儲存**：按 `s` 列出改了什麼，檢查通過後儲存，裝置下次更新訂閱時就會拿到。每份設定有自己的草稿和備份

**自動跟上伺服器**：在伺服器上新增、修改或刪除節點後，開啟了自動同步的設定會一起更新，新節點會加進代理群組，你自己改過的地方會保留。按 `f` 開關自動同步，按 `g` 手動同步。

設定列表的其它按鍵：`v` QR Code、`c` 複製連結、`l` 建立訂閱連結、`r` 改名(訂閱連結不變)、`p` 複製一份、`d` 刪除(刪除前會備份)、`u` 備份與復原、`x` 放棄沒儲存的改動。

### 🔗 訂閱連結(重點功能)

把一份用戶端設定變成一個連結：裝置匯入一次，以後你改了設定，裝置會自動更新；手機可以直接掃 QR Code。在設定列表或「預覽」中按 `l` 建立，在用戶端按 `6` 管理所有連結。訂閱伺服器只用 Python 標準函式庫實現，以 `mscript-sub` 系統服務運行。

| 填寫訂閱設定 | 訂閱連結和 QR Code | 訂閱管理 |
| :---: | :---: | :---: |
| ![新建訂閱](screenshots/zh-Hant/subscription-form.png) | ![訂閱連結](screenshots/zh-Hant/subscription-result.png) | ![訂閱管理](screenshots/zh-Hant/subscription-manage.png) |

**加密方式**(第一次建立時設定，之後可以在訂閱管理頁按 `s` 修改)

| 方式 | 說明 |
| ---- | ---- |
| 網域憑證(推薦) | Let's Encrypt 正式憑證，需要一個已解析到伺服器 IP 的網域；已經為節點申請過同一網域的憑證時直接重複使用 |
| IP 憑證 | Let's Encrypt 為公網 IP 簽發的短期憑證(有效期約 6 天)，acme.sh 每 3 天自動續期；需要 acme.sh 支援 `--cert-profile`(MScript 會先執行 `acme.sh --upgrade`) |
| 自簽憑證 | 不需要網域，但**用戶端下載訂閱時必須關閉憑證校驗**(如用戶端支援)，存在被中間人竊取或竄改訂閱的風險；選擇時會再次確認 |
| 不加密(HTTP) | 不需要憑證，**只能在你信任的區域網路裡使用**，比如自己家裡的網路 |

網域憑證和 IP 憑證都需要臨時使用 80 連接埠完成 HTTP-01 驗證(會臨時停止 mihomo，完成後自動重新啟動)。

> ⚠️ **不加密的 HTTP**：訂閱內容會原樣傳輸，裡面有全部節點的密碼和金鑰。同一個網路裡的人都能看到，也能冒充這台伺服器，給你的裝置換上別的設定。不要在公共 Wi-Fi、公司網路或網際網路上使用。選擇時位址會換成伺服器的區域網路位址，訂閱伺服器只在這個位址上監聽；如果填寫公網位址，會一直提醒你。

**訂閱設定**：名稱、提供哪份設定、存取路徑(Token，留空自動產生隨機路徑)、建議的更新間隔、順便放行連接埠。

**age 加密(可選)**：訂閱內容用 [age](https://age-encryption.org) 加密(ASCII armor 格式，X25519 金鑰)，可以由 MScript 產生金鑰對，也可以填寫你自己的公鑰。

- mihomo 核心 v1.19.27 起支援解密：主設定使用環境變數 `CLASH_AGE_SECRET_KEY` 或啟動參數 `-age-secret-key`，`proxy-provider` 使用 `age-secret-key` 欄位
- **請先確認你使用的用戶端支援 age 加密的訂閱**，不支援的用戶端會匯入失敗；啟用時會再次提醒
- 完成後會顯示私鑰，請妥善保存並填寫到用戶端

**訂閱管理**：列出每個連結提供哪份設定、最近有哪些裝置更新過、拿到的是不是最新的，以及訂閱伺服器的狀態(位址、加密方式、憑證到期時間)。`a` 新建、`e` 修改、`d` 刪除(連結立即失效)、`v` QR Code、`c` 複製連結、`k` 查看 age 私鑰、`p` 編輯這份設定、`s` 伺服器設定、`t` / `x` 重新啟動 / 停止訂閱伺服器。修改訂閱後立即生效，不需要重新啟動服務；憑證續期後也會自動載入新憑證。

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
- ⚠️ 需要用戶端支援 Reality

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
- 用戶端無需額外設定

#### 自簽憑證

- 快速產生，無需網域
- 需要用戶端設定 `skip-cert-verify: true`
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
- **透過 CDN 存取**：選擇 WS / gRPC / XHTTP 且安全層為 TLS 或無 TLS 時，表單中有「透過 CDN 存取」開關。預設關閉，用戶端直連伺服器 IP；開啟後填寫 CDN 網域(需要在 CDN 中為該網域開啟代理並回源到本機連接埠)，用戶端的 server、SNI 和 Host 都使用這個網域，並開啟憑證校驗(CDN 提供憑證)。部署後可以在節點詳情中按 `n` 隨時開啟、關閉或更換 CDN 網域，只影響用戶端設定，伺服器端不變
- 伺服器端連接埠需要是 CDN 支援回源的連接埠(如 Cloudflare: TLS 節點用 443、2053、2083、2087、2096、8443；無 TLS 節點用 80、8080、8880、2052、2082、2086、2095)

### 可選功能

以下功能在部署表單中設定，預設都是關閉的：

- **ECH**：TLS 模式下可選。外層 SNI 是明文可見的網域(預設 `cloudflare-ech.com`)，真實網域被加密在內層；用戶端設定會自動帶上 `ech-opts`
- **多路復用(sing-mux)**：Vless(未啟用 Vision 流控時)、Trojan、VMess、ShadowSocks、Vless Encryption 可選
- **TCP Brutal**：在多路復用的基礎上按設定頻寬強行發送，適合丟包嚴重的線路。⚠️ 需要伺服器安裝 [tcp-brutal](https://github.com/apernet/tcp-brutal) 核心模組，未安裝時用戶端將無法連線(部署前的確認頁會提示)
- **bbr-profile**：TUIC、Hysteria2、ShadowQUIC、TrustTunnel 可選 BBR 激進程度(standard / conservative / aggressive)
- **Hysteria2**：Salamander 混淆；不啟用混淆時可設定 HTTP/3 偽裝站(反向代理一個網站或本地靜態目錄)；可選忽略用戶端頻寬
- **AnyTLS**：可從檔案讀取自訂 padding-scheme，由伺服器端下發給用戶端
- **Mieru**：可設定 traffic-pattern(伺服器端與用戶端需一致)、強制 user hint、用戶端多路復用等級
- **ShadowSocks**：多使用者(2022 方法下用戶端密碼為 `服務器PSK:使用者PSK`)；simple-obfs、ShadowTLS v3、JLS、Restls、KCP 傳輸
- **Snell**：v4/v5/v6；v4/v5 額外給出 Surge 設定行

### 金鑰產生

Reality、Vless Encryption、ECH、Sudoku 的金鑰通過 `mihomo generate` 產生：Systemd 部署時使用本機的 Mihomo；Docker 部署時使用 Mihomo 映像檔產生，首次會拉取映像檔。

## 🔧 服務管理

在伺服器端按 `7` 查看服務：運行狀態、資源佔用和檔案位置，`t` 重新啟動、`o` 查看原始狀態、`u` 解除安裝。按 `6` 查看日誌：存取記錄和報錯翻譯成日常語言，右邊匯總報錯和處理建議；`/` 篩選關鍵字，`w` 只看報錯，`o` 切換原文，`p` 暫停/繼續，`c` 清除畫面。按 `2` 查看連線：每個連線的網站、裝置、節點、符合的規則和去向；`s` 切換排序，`/` 篩選，`d` 只看選中的裝置，`p` 暫停/繼續。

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
- **節點紀錄**：`/root/.config/mihomo/mscript/state.yaml`(每個節點的部署參數和用戶端設定)
- **設定備份**：`/root/.config/mihomo/mscript/backups/`(用戶端設定的備份在其中的 `clients/` 目錄)
- **用戶端設定**：`/root/.config/mihomo/mscript/exports/`(每份設定一個 YAML 檔案，訂閱連結提供的就是這裡的檔案)，自動同步等附加資訊在 `mscript/clients.yaml`
- **訂閱設定**：`/root/.config/mihomo/mscript/subscription.yaml`(存取路徑、age 金鑰，權限 600)
- **訂閱伺服器**：`/etc/systemd/system/mscript-sub.service`(`systemctl status mscript-sub`、`journalctl -u mscript-sub -f`)
- **規則集合和代理集合的快取**：`/root/.config/mihomo/rules/`、`/root/.config/mihomo/proxy_providers/`(Mihomo 下載)
- **Mihomo 程式**(Systemd 部署)：`/usr/local/bin/mihomo`
- **服務檔案**(Systemd 部署)：`/etc/systemd/system/mihomo.service`
- **Compose 檔案**(Docker 部署)：`/root/.config/mihomo/docker-compose.yml`
- **Python 環境**：腳本目錄下的 `mscript-env/`(虛擬環境)和 `.uv/`(uv 和 Python 3.12)

### 防火牆命令

在伺服器端按 `4` 可以直接放行連接埠，見[防火牆](#-防火牆)。需要手動執行時：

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

以下為程式給出的用戶端設定範例(已替換為範例值)。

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
- 伺服器需要能直接存取偽裝目標，否則用戶端會交握逾時

</details> <details> <summary><b>Q: 如何更換連接埠?</b></summary>

A: 在總覽中選中節點，按 `Enter` 開啟詳情，再按 `e` 編輯，改好連接埠後儲存並生效；密碼和金鑰保持不變。防火牆開啟時會順便放行新連接埠，原來的連接埠可以在防火牆頁面關閉。使用訂閱連結的裝置會自動更新，其它裝置需要重新匯入。

也可以手動編輯 `/root/.config/mihomo/config.yaml` 中對應 listener 的 `port` 欄位，然後按 `7` 重新啟動服務；這種方式不會更新節點詳情和用戶端設定。

</details> <details> <summary><b>Q: 複製按鍵沒有反應?</b></summary>

A: 複製使用終端的 OSC 52 功能，需要終端支援(Windows Terminal、iTerm2、kitty、WezTerm 等)；在 tmux 中需要開啟 `set -g set-clipboard on`。不支援時可以按住 `Shift` 用滑鼠選取文字複製，或者掃描 QR Code。

</details> <details> <summary><b>Q: 介面顯示亂碼或錯位?</b></summary>

A: 請使用支援 UTF-8 的 SSH 終端，並確認伺服器的語言環境是 UTF-8(如 `export LANG=C.UTF-8`)。VPS 網頁上的 VNC 主控台通常無法正常顯示。

</details> <details> <summary><b>Q: 裝置連不上節點怎麼辦?</b></summary>

A: 在總覽按 `f` 做個體檢，然後依序看:

1. 連接埠有沒有在監聽，沒有的話體檢會寫明原因
2. 防火牆有沒有放行這個連接埠(在伺服器端按 `4`)
3. 雲端服務商的安全群組有沒有放行同樣的連接埠，注意區分 TCP 和 UDP
4. 裝置上的設定是不是舊的：設定列表會顯示哪台裝置還沒有拿到最新的
5. 用戶端的 Mihomo 核心是不是太舊，不認識這個協定

</details> <details> <summary><b>Q: 服務無法啟動怎麼辦?</b></summary>

A: 按 `f` 做個體檢，或按 `6` 查看日誌，也可以執行:

```bash
journalctl -u mihomo -n 50
```

Docker 部署使用 `docker logs --tail 50 mihomo`。

常見原因:

- 連接埠被佔用
- 設定檔案格式錯誤(可以從 `/root/.config/mihomo/mscript/backups/` 恢復修改前的設定)
- 憑證檔案不存在
- Mihomo 版本過舊，不認識新協定的設定(見[升級 Mihomo 核心](#升級-mihomo-核心))

</details> <details> <summary><b>Q: 用戶端提示不支援某個協定或欄位怎麼辦?</b></summary>

A: 新協定和新功能需要較新版本的 Mihomo 核心，請升級用戶端或其核心。分享連結只包含常見參數，使用 ECH、TLS 偽裝等功能時請匯入 YAML 設定。

</details> <details> <summary><b>Q: 啟用 TCP Brutal 後用戶端連不上?</b></summary>

A: TCP Brutal 需要伺服器安裝 [tcp-brutal](https://github.com/apernet/tcp-brutal) 核心模組。可以先安裝核心模組，或在節點詳情中按 `e`，關閉 TCP Brutal(保留多路復用即可)。

</details> <details> <summary><b>Q: 下載腳本時提示 Cannot write to 'MScript-main.zip'?</b></summary>

A: 目前終端所在的目錄已經被刪除(例如在其它終端刪除了 MScript-main)。先執行 `cd ~` 回到使用者目錄，再重新下載。

</details> <details> <summary><b>Q: 如何完全解除安裝?</b></summary>

A:

1. 使用程式的解除安裝功能(推薦，在伺服器端按 `7` 進入服務頁面，再按 `u`，輸入 `yes` 確認)。可以選擇同時刪除 Docker 映像檔，以及讓 acme.sh 不再續期 MScript 申請的憑證；acme.sh 中的其它憑證不會被處理。解除安裝不會改動防火牆，放行過的連接埠可以在解除安裝前到防火牆頁面關閉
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
cd ~ && rm -rf MScript-main MScript-main.zip main.zip
```

</details>

## 🔒 安全建議

1. **定期更新** - 保持系統、腳本和 Mihomo 核心最新版本
2. **強密碼** - 使用複雜的密碼/UUID(留空時程式會隨機產生)
3. **防火牆** - 只開放必要的連接埠，防火牆頁面會列出放行了但沒用到的；不要把 Mihomo 的管理連接埠開放到公網
4. **監控日誌** - 定期檢查異常存取
5. **備份設定** - 定期備份 `/root/.config/mihomo` 目錄(其中的 `mscript/state.yaml` 含有密碼和金鑰)
6. **訂閱連結** - 優先使用網域憑證或 IP 憑證，不加密的 HTTP 只在信任的區域網路裡使用；訂閱連結不要公開分享，洩露後在訂閱管理中修改存取路徑

## 📝 更新日誌

### v3.3.0 (2026-12-24)

- 新增用戶端設定管理：按 `0` 切換到用戶端，新建、匯入、編輯和備份給手機、電腦、路由器用的完整設定；自動跟上伺服器的節點變化，保留自己改過的地方
- 訂閱連結移到用戶端：一份設定可以有多個連結，顯示哪些裝置更新過、拿到的是不是最新的；新增不加密的 HTTP 方式，只能在信任的區域網路裡使用，選擇時會明確警告
- 新增防火牆管理：支援 ufw、firewalld、nftables、iptables，檢視、放行和關閉連接埠；mihomo 的管理連接埠不能放行，SSH 正在使用的連接埠不能關閉；部署節點和設定訂閱時可以順便放行
- 所有設定項都有表單：28 種線路、20 種入站，DNS、TUN、嗅探、代理群組和集合的全部設定；新增入站、本地代理和登入、連接埠轉發、hosts、控制器、時間同步、憑證、Geo 資料、快取等頁面；少用的設定收在「顯示全部設定」裡；填錯或漏填 mihomo 必需的內容時，儲存前就會指出來
- 已部署的節點可以直接編輯(節點詳情按 `e`)：改連接埠、密碼、加密方式，給別人加使用者，多開幾個連接埠；寫入前先用 `mihomo -t` 檢查，開啟了自動同步的用戶端設定會跟著更新
- 重做所有頁面：左側導覽和數字鍵換頁，總覽畫出流量去向，分流圖可以直接修改，日誌翻譯成日常語言
- 新增體檢(`f`)、我想…(`空格`)和原位講解(`?`)
- 部署：按你的情況推薦協定，填寫時逐項講解並檢查連接埠和網域；啟動後確認連接埠在監聽，失敗時說明原因，可以換連接埠重試或復原
- 套用修改和還原備份之前，用日常語言列出會改什麼
- 修正表單儲存：只寫入你改過的項目，其它設定、註解和手寫內容保持原樣；以前即使什麼都不改，儲存時也可能遺失一些設定(如控制器金鑰、健康檢查參數、嗅探協定)
- 補上之前被誤判為錯誤的線路類型、規則和寫法(如 MASQUE、OpenVPN、Tailscale、`REMATCH-NAME`)
- 支援 256 色終端(SSH 預設不傳遞真彩設定)，啟動時自動識別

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

- 用戶端設定的 server 改為伺服器公網 IP，憑證網域只作為 SNI(修復自簽憑證使用的網域無法解析時連線失敗)；已部署的節點在節點詳情中按 `g` 重新產生用戶端設定即可
- 新增「透過 CDN 存取」選項(WS / gRPC / XHTTP 傳輸層，TLS 或無 TLS)：預設不經過 CDN、用戶端直連伺服器 IP；開啟後填寫 CDN 網域，用戶端的 server、SNI 和 Host 都使用該網域；部署後可以在節點詳情中按 `n` 隨時修改
- 訂閱伺服器: 修復剛開機不久時修改訂閱後可能不會立即生效

### v3.1.0 (2026-12-19)

- 新增訂閱連結：把用戶端設定發布為 HTTPS 訂閱連結和 QR Code(訂閱伺服器只用 Python 標準函式庫實現，以 `mscript-sub` 服務運行)
  - 憑證可選網域憑證、IP 憑證(Let's Encrypt 短期憑證，自動續期)或自簽憑證(會明確提示關閉憑證校驗的風險)
  - 存取路徑可自訂或隨機產生；可選 age 加密(ASCII armor，X25519，用標準函式庫實現，已通過官方測試向量)
  - 訂閱管理：隨時修改訂閱對應的用戶端設定檔案、存取路徑、更新間隔和加密方式，修改後立即生效；憑證續期後自動載入
  - 部署節點成功後提醒產生用戶端設定並建立訂閱連結；首頁按 `b`、設定模組、命令面板、用戶端設定預覽頁都可以進入
- 用戶端設定可以指定檔名，重新產生同名檔案後使用它的訂閱連結自動更新
- 開關改為加長的滑塊，開啟顯示綠色「✓ 開啟」、關閉顯示「✗ 關閉」；多選清單用 ✓ / ✗ 標出是否選中
- 自簽憑證帶 subjectAltName(網域或 IP)
- 解除安裝時同時刪除訂閱伺服器
- 全新介面：MScript 配色主題(`Ctrl+T` 可切換並儲存)、漸層 Logo、帶時鐘的標題列
- 首頁即時狀態卡片：服務運行時長和記憶體、系統負載和記憶體、即時流量速率與趨勢圖(外部控制器)、節點數量
- 首頁節點預覽，`c` / `y` / `v` 直接複製分享連結、複製 YAML、顯示 QR Code；沒有節點時顯示推薦協定卡片，一鍵進入部署
- 命令面板(`Ctrl+P`)：搜尋並跳轉到任意功能、協定部署、節點和設定模組；`?` 顯示目前頁面的快捷鍵
- 部署精靈：協定卡片(傳輸層、憑證、Reality、CDN 標籤)和關鍵字篩選，步驟條，部署步驟清單與下載進度條，完成後直接顯示 QR Code
- 設定模組改為分組卡片；新增「分流總覽」，用樹狀圖和條狀圖展示流量去向
- 即時日誌依等級著色並高亮連線的目標、規則和出站，支援篩選、暫停、只看警告和錯誤
- 確認對話框支援 `y` / `n`；終端較小時自動精簡首頁布局

### v3.0.0 (2026-12-18)

- 改為終端圖形介面(TUI)：首頁、部署精靈、節點詳情、服務管理與即時日誌
- 部署表單只顯示目前選項需要填寫的內容，輸入錯誤即時提示；部署前展示完整設定供確認
- 節點詳情可隨時查看 YAML、Compact、分享連結和 QR Code，一鍵複製；公網 IP 變化後可重新產生用戶端設定
- 同一協定可以部署多個節點(修改節點名稱)
- 修改 `config.yaml` 時保留註解和手寫內容，每次修改前自動備份
- 解除安裝時只處理 MScript 申請的憑證，不再刪除 acme.sh 中的其它憑證
- 新增「設定模組」：出站代理(分享連結/訂閱匯入、WARP 等範本)、代理集合、代理群組、規則集合(Geo / SukkaW 預設)、規則與子規則編輯、分流精靈
- 新增 DNS(fake-ip / redir-host 範本)、一般設定、TUN、嗅探的表單編輯，以及任意頂層設定的 YAML 編輯
- 新增用戶端設定匯出：用已部署的節點產生完整的用戶端設定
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
- 修復:Shadowsocks ShadowTLS v3 用戶端設定缺少密碼;Hysteria2 用戶端頻寬方向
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

3. 在 v3.0.0 之前部署的節點沒有儲存用戶端設定，節點詳情中只能看到伺服器端設定；重新部署該節點後即可查看。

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

v3.3.0 的防火牆操作已在隔離環境中用真實的 ufw、iptables、nftables 命令測試(放行、關閉、拒絕管理連接埠)，HTTP 訂閱已用真實的連線測試；13 種協定的節點(包括編輯之後)和各種表單已用真實的 mihomo v1.19.35 在本機網路中測試；firewalld 只用模擬資料測試，新的介面和用戶端設定尚未在真實伺服器上完整測試，歡迎回饋問題。

v2.1.0 新增的協定和功能已使用 Mihomo v1.19.35 進行端到端測試(伺服器端設定載入、用戶端連通)；Docker 部署和 acme.sh 正式憑證流程尚未在真實伺服器上完整測試，歡迎回饋問題。

v3.1.0 的訂閱伺服器已在本機用真實的 HTTPS 連線測試(下載、404、修改後自動生效、age 加密內容可解密)，age 加密通過 age 官方測試向量驗證；IP 憑證和網域憑證的實際申請、各用戶端對 age 加密訂閱的支援尚未實測，歡迎回饋問題。

v3.0.0 的安裝腳本和終端介面已在 Ubuntu 22.04.5 LTS 上實際運行驗證，產生的節點設定與 v2.1.0 逐字一致；設定模組產生的設定尚未用真實的 Mihomo 實測，部署到真實伺服器(systemd / Docker、acme.sh)的完整流程尚未實測，歡迎回饋問題。

## 📄 下一步計畫

1. 聽取回饋，及時解決存在的 BUG。
2. ~~改用終端圖形介面(TUI)~~ (v3.0.0 已完成)
3. ~~伺服器端分流：出站代理、代理群組、規則集合(Geo / SukkaW 預設、自訂、手寫)與規則編輯，選擇分流到哪個代理群組即可自動產生規則~~ (v3.0.0 已完成)
4. ~~DNS、一般設定等其它模組的設定；產生完整的用戶端設定~~ (v3.0.0 已完成)
5. ~~訂閱連結：HTTPS 訂閱、QR Code、age 加密~~ (v3.1.0 已完成)
6. ~~用戶端 Profile：在 MScript 中管理用戶端自己的設定檔案~~ (v3.3.0 已完成)

## 📧 聯絡方式

- Issue: [GitHub Issues](https://github.com/uwaru/MScript/issues)

---

<div align="center">

**如果這個專案對你有幫助,請給個 ⭐ Star 支持一下!**

Made with ❤️ by [uwaru]

</div>
