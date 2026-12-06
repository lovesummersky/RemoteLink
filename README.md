# RemoteLink · 一键远程链接

把 **RustDesk**（远程控制）和 **Tailscale**（加密组网）组合成一个简单的本地应用：电脑端打开就显示一个「密钥链接 + 二维码」，手机扫码即可远程控制这台电脑。

---

## 🚀 全新：一键安装器（一个 exe 装好三件套）

**`RemoteLink-Setup.exe`**（29 MB）——双击这一个文件，自动依次静默安装 **RustDesk + Tailscale**，再把内嵌的 RemoteLink 主程序释放并启动。你只用装一次、桌面只有一个入口。

- 已安装的组件会自动跳过，不重复装
- 优先用 winget 静默安装，失败时自动改用官方在线安装包
- 建议右键「以管理员身份运行」
- 主程序 exe 已内嵌在安装包里，无需另外下载

> 为什么不是"三合一单二进制"？RustDesk 和 Tailscale 各自带系统服务与内核虚拟网卡驱动（Tailscale 的 `100.x` 网卡），必须作为独立组件安装——强行合并会导致驱动签名失效、连不上网。一键安装器是能做到的最简形态：**装一次、开一个窗口、用到全部功能**。

### 📱 手机端怎么装（重点）

手机是**控制方**，不需要被控端那些服务，所以更简单：

| 方案 | 手机装几个 App | 说明 |
|---|---|---|
| **极简（推荐先试）** | 只装 **1 个 RustDesk** | 电脑端 Tailscale 在线即可，手机 RustDesk 扫「直连码」连接，会自动走 P2P。**手机不需要装 Tailscale** |
| 一体化 App | 1 个（RemoteLink APK）| 内嵌扫码+深链跳转，需配合已装的 RustDesk；见 `RemoteLink-signed.apk` |
| PWA | 0 个（免安装）| 浏览器打开 `http://<电脑IP>:8765/app` → 添加到主屏幕 |

> 注意：二维码默认「直连码」=`rustdesk://ID?password=xxx`，用手机相机/微信/RustDesk 扫都能唤起连接；需要配套 App 时才切到「万能码」。

## 📦 打包交付（单文件 EXE + 手机 App）

本项目提供以下现成的交付形态，**无需自己配环境**：

| 交付物 | 位置 | 说明 |
|---|---|---|
| 🖥️ **一键安装器** | `RemoteLink-Setup.exe`（29 MB）| 双击装好 RustDesk + Tailscale + 主程序 |
| 🖥️ Windows 单文件 EXE | `build/build.bat` 一键生成 `dist/RemoteLink.exe` | 双击即用，无需装 Python |
| 📱 Android APK | `android/` 工程 → `assembleRelease` | 内嵌手机端 App，扫码/深链一键连接 |
| 📲 手机 PWA（跨 Android/iOS） | 浏览器打开 `http://<电脑IP>:8765/app` → 添加到主屏幕 | 免安装、免审核、随时更新 |

**最省事的方式 —— GitHub 自动构建：**
把项目推到 GitHub，给仓库打个 `v1.0` 标签推送，`.github/workflows/` 里的两个工作流会自动在云端构建出 `RemoteLink.exe` 和 `RemoteLink.apk`，直接在 Releases 页下载即可（也可在工作流页面手动触发 `workflow_dispatch`）。

**本地构建：**
- Windows EXE：双击 `build/build.bat`（需先装 Python 3.9+）
- Android APK：见下方「构建 APK」章节，或用 GitHub Actions

**详细说明见 [`打包说明.md`](打包说明.md)。**

---

## 一、它解决什么问题

| 单独使用 | 痛点 |
|---|---|
| RustDesk | 需要记 ID + 密码；走官方服务器速度/隐私受限；自建服务器又要配置一堆参数 |
| Tailscale | 只组网，不能远程控制桌面 |
| **RemoteLink** | 一条链接搞定：自动组网 + 自动生成密钥 + 一键连接 |

**工作流程：**

```
电脑 A（被控端）                          手机 B（控制端）
┌────────────────────┐                 ┌────────────────────┐
│ RemoteLink 打开     │                 │ 安装 Tailscale 登录 │
│  ↓ 读取 RustDesk ID │                 │ 安装 RustDesk       │
│  ↓ 生成临时密码     │                 │                    │
│  ↓ 生成密钥链接     │ ──扫码/链接──▶  │ 打开链接 → 自动连接 │
│  ↓ Tailscale 组网   │  =====加密====  │                    │
└────────────────────┘   Tailnet 通道   └────────────────────┘
```

---

## 二、安装依赖

### 1. 电脑端（Windows / macOS / Linux）

| 组件 | 作用 | 下载 |
|---|---|---|
| Python 3.9+ | 运行 RemoteLink | https://www.python.org/downloads/ |
| RustDesk | 远程控制引擎 | https://rustdesk.com/zh/ |
| Tailscale | 加密组网 | https://tailscale.com/download/ |

> Windows 安装 RustDesk 时建议选择「安装」而非绿色版，这样设置永久密码和管理服务才正常。

### 2. 手机端（Android / iOS）

- **Tailscale**：应用商店搜索安装，用**同一个账号**登录（与电脑端同一 Tailnet）
- **RustDesk**：应用商店或 https://rustdesk.com/zh/ 安装

---

## 三、首次配置（约 3 分钟）

### 步骤 1：获取 Tailscale Auth Key

1. 打开 https://login.tailscale.com/admin/settings/keys
2. 生成一个 **Auth key**（建议勾选 *Pre-authorized* 和 *Ephemeral* 视需求）
3. 复制密钥（`tskey-auth-...` 开头）

### 步骤 2：启动 RemoteLink

```bash
# Windows：双击 scripts/start.bat
# macOS / Linux：
chmod +x scripts/start.sh
./scripts/start.sh
```

首次运行会自动安装 Python 依赖并打开浏览器控制台。

### 步骤 3：填写配置

点击右上角 **设置**：

- **Tailscale → Auth Key**：粘贴刚才生成的密钥
- **设备名前缀**：默认 `rl-`，会生成类似 `rl-my-pc` 的设备名
- **服务器模式**：
  - `官方服务器（开箱即用）`：无需 RustDesk 服务器配置，最简单
  - `自建服务器（隐私保护）`：填写你的 ID/中继/API 服务器地址

点击 **保存设置**，再点击 **连接 Tailscale**。

### 步骤 4：生成密钥

回到主界面：

1. 点击 **更换密码**（生成随机强密码并写入 RustDesk）
2. 点击 **生成密钥链接**

此时你会看到：
- **二维码**：手机直接扫
- **连接链接**：`rustdesk://<ID>?password=<密码>`
- **服务器配置链接**：自建服务器时，手机先打开它导入配置
- **临时密码**：备用手动输入

---

## 四、日常使用

```
电脑：双击 start.bat / start.sh  →  打开页面  →  点击「生成密钥链接」
手机：扫二维码 或 打开链接  →  RustDesk 自动连接
```

> 密码每次点「更换密码」都会变。旧链接立即失效，安全性更高。

---

## 五、安全设计

- **端到端加密**：RustDesk 自带端到端加密；Tailscale 是基于 WireGuard 的加密组网
- **双重网络隔离**：手机必须先加入你的 Tailnet 才能访问电脑
- **一次性密钥**：密码可随时轮换，链接不长期有效
- **密钥不上云**：Auth Key 和密码只保存在本地 `config.json`，不上传任何服务器

> ⚠️ 不要把 Auth Key 或密钥链接发给陌生人。链接包含连接密码，等同于远程控制授权。

---

## 六、技术细节（链接格式）

RemoteLink 生成三种链接，兼容 RustDesk 原生协议：

| 类型 | 格式 | 用途 |
|---|---|---|
| 直接连接 | `rustdesk://<ID>?password=<pwd>` | 手机/电脑 RustDesk 直接打开连接 |
| 服务器配置 | `rustdesk://config/<base64反转串>` | 导入自建服务器配置 |
| 万能链接 | `remotelink://p/<base64 payload>` | 包含 ID/密码/组网IP/配置，配合内置解码器使用 |

RustDesk 服务器配置编码规则（与官方 `ServerConfig.encode()` 一致）：

```json
{"host":"...","relay":"...","api":"...","key":"..."}
→ base64url → 字符串反转
```

---

## 七、目录结构

```
remotelink/
├── bootstrap.py              # 启动引导（装依赖 + 检测 + 启动）
├── requirements.txt
├── host/
│   ├── app.py                # Flask Web 服务 + API
│   ├── config.py             # 配置管理
│   ├── core.py               # Tailscale / RustDesk 编排逻辑
│   ├── links.py              # 链接与二维码生成
│   ├── utils.py              # 工具函数
│   ├── templates/            # 页面
│   └── static/               # 样式与脚本
├── scripts/
│   ├── start.bat             # Windows 启动器
│   └── start.sh              # macOS/Linux 启动器
└── examples/
    └── config.example.json   # 配置示例
```

---

## 八、常见问题

**Q：提示「未找到 RustDesk / Tailscale」？**
A：v1.0.2 起会自动扫描注册表、运行进程、所有盘符、开始菜单快捷方式、便携版与商店版路径。若仍找不到，点击 RustDesk 卡片上的「🔍 诊断检测问题」查看完整检测轨迹，或在设置里手动填写 rustdesk.exe 的完整路径（如 `D:\软件\RustDesk\rustdesk.exe`）。

**Q：找到了 RustDesk 但读不到设备 ID？**
A：先手动启动一次 RustDesk 并让它联网（ID 在首次连接服务器后生成）。程序会从命令行输出和多个配置文件位置自动提取 ID。

**Q：更换密码失败？**
A：Windows 下需要以管理员身份运行（设置永久密码需要权限）；或确保 RustDesk 已安装为系统服务。

**Q：手机连不上？**
A：① 手机 Tailscale 是否登录同一账号并在线；② 自建服务器时手机是否导入了服务器配置；③ 电脑 RustDesk 是否运行中。

**Q：可以用 iOS 吗？**
A：可以。iOS 上 RustDesk 和 Tailscale 都可用，流程相同；注意 iOS 上中继服务器配置会被忽略（官方限制）。

**Q：能打包成独立 exe 吗？**
A：可以，用 PyInstaller：`pip install pyinstaller && pyinstaller -F bootstrap.py`。但 RustDesk 和 Tailscale 仍是外部依赖，需要单独安装。

---

## 九、限制说明

- RemoteLink 是**编排层**，不是把 RustDesk/Tailscale 源码合并编译；两个核心组件仍需单独安装
- 密码写入依赖 RustDesk CLI（`rustdesk --password`），需要安装版 RustDesk + 管理员权限
- 自建服务器需自行部署 hbbs/hbbr（参考 https://github.com/rustdesk/rustdesk-server ）

---

*RemoteLink v1.0 · 让远程连接回归简单*
