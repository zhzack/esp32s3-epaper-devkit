# KiCad 9 导入嘉立创（方案 1）vs 嘉立创EDA专业版 CLI 原生建板（方案 2）实测对比与操作手册

本文档基于本项目（`esp32s3-epaper-devkit`）在 **Ubuntu 26.04 + KiCad 9.0.8 + 嘉立创EDA专业版 v4.1.128 (`lceda-pro`)** 环境下的真实交叉验证结果整理。

---

## 1. 方案 1（KiCad 9 画板 → 导入嘉立创）实测暴露的 5 个真实问题

在对本项目 KiCad 工程执行嘉立创实时器件库（`LIB_Device.getByLcscIds`）与 DRC 审计后，发现以下 5 类典型问题：

1. **BOM 与立创商城料号脱钩，且手填 `C` 编号极易出错（实测抓出 6 处错漏）**
   - KiCad 导出的 `manufacturing/bom_jlcpcb.csv` 默认不含 `LCSC Part #` 列，68 颗元件上传嘉立创 SMT 时必须人工逐项匹配。
   - 早期未接入实时库前手写参考表时，经 `lceda-pro 4.1.128` 直连立创实时库校验，**实测抓出 6 处错号/空号**：
     | 原手写编号 | 预期器件 | 立创实时库实际结果 | 已修正为实测真号（含 3D 模型） |
     | :--- | :--- | :--- | :--- |
     | `C78989` | `SY8089AAAC` (3.3V Buck) | 实际为 `SY8113BADC`（贴错芯片！） | **`C78988`** (`SY8089AAAC`) |
     | `C2856812` | `FPC-0.5mm-24P` (墨水屏座) | 实际为 `FPC-05F-40PH20`（**40-pin**，引脚数错误！） | **`C2856805`** (`FPC-05F-24PH20`) |
     | `C167220` | `2.2µH` 4020 电感 | 实际为 `FXL0630-4R7-M`（4.7µH 0630 封装！） | **`C83423`** (`SWPA4020S2R2MT`) |
     | `C167236` | `47µH` 4020 电感 | 库中无此编号（`MISS`） | **`C83427`** (`SWPA4020S470MT`) |
     | `C70441` | `MBR0530` (SOD-123) | 库中无此编号（`MISS`） | **`C2983233`** (`MBR0530`) / **`C721410`** |
     | `C77954` | `SMBJ5.0A` (SMB TVS) | 库中无此编号（`MISS`） | **`C357965`** (`SMBJ5.0A`) |

2. **现有 KiCad PCB 未收尾的飞线与规则告警，导入立创后仍会原样带入**
   - 当前 `kicad/esp32s3_epaper_devboard.kicad_pcb` 仍有 **7 根信号飞线未连通**（`/EPD_VGH`、`/EPD_VGL`、`GPIO17`、`GPIO38`、`GPIO47`、`VSYS`）、**2 处 F.Cu GND 铜皮孤岛**、以及 **1 条 `+5V` 走线触发 15 条间距规则报错**（`0.19 mm` vs Power 网络类规则 `0.20 mm`）。

3. **封装焊盘与 SMT 贴片 0° 旋转角不一致**
   - KiCad 标准库封装（如 `Hirose_FH12-24S-0.5SH`、`USB_C_Receptacle_HRO_TYPE-C-31-M-12`、`SW_SPST_TL3342`）与立创商城实际采购料号的原点、定位柱和 0° 方向定义常存在 90°/180° 差异。
   - 上传 `cpl_jlcpcb.csv` 打 SMT 时，必须在嘉立创 3D 贴片预览页逐颗人工校对方向与极性。

4. **导入后脱离系统库，后续改版维护割裂**
   - KiCad `.zip` 导入嘉立创专业版后，所有元件转为本地转换库，不再是立创系统器件（Device）。后续新增/替换芯片时容易造成工程内器件体系混杂。

5. **设计规则与铺铜/差分约束可能部分重置**
   - KiCad 的网络类、USB 差分对、热焊盘连接和过孔策略导入嘉立创后，需重新核对并配置一次嘉立创 DRC 规则。

---

## 2. 方案 1 vs 方案 2 综合工程对比

| 维度 | 方案 1：KiCad 9 → 导入嘉立创 | 方案 2：`lceda-pro` CLI 原生从零建板 |
| :--- | :--- | :--- |
| **选型可靠性** | 容易手写错 `C` 编号或与库存脱钩 | 直连立创实时系统库（`LIB_Device.getByLcscIds`/`search`），每颗器件均经实时校验 |
| **符号 / 封装 / 3D 一致性** | KiCad 近似封装，SMT 需人工校对 0° 旋转角 | 符号 + 封装 + 3D 模型 + 立创编号四位一体，天然对齐嘉立创 SMT 产线 |
| **原理图自动化** | Python（`kiutils`）生成快，纯文本 Git diff 友好 | `SCH_Source*` 异步 Source API 直接写 `.eprj3`，提供 `SCH_SourcePin.getGeometry()` 防引脚误连 |
| **PCB 布局布线** | 依赖 `pcbnew` 脚本或 KiCad 手动补线 | `PCB_Document.importChanges` 同步，可调用嘉立创原生自动布线作业引擎（`startAutoRouting`）+ 原生 DRC |
| **ECAD-MCAD 协同** | 直接与 `cad/build_enclosure.py` 共享 `board_mechanics.json` | 沿用同一份 `board_mechanics.json`（82×50 mm + 4×M2.5），导出 STEP 后同样兼容现有 3D 外壳 |
| **主要局限** | 见上文 5 点（偏开源通用生态，立创 SMT 对接需额外人工收口） | ① `PCB_Source*` 仍在 alpha，PCB 阶段需走 `PCB_Primitive*` 画布 API；② `.eprj3` 默认存放在 `~/Documents/LCEDA-Pro/projects`，同步到 Git 需做导出/拷贝 |

---

## 3. 嘉立创EDA专业版 CLI（`lceda-pro` v4.1.128）Ubuntu 配置与使用速查

### 3.1 免 `sudo` 用户态安装（Ubuntu 24.04 / 26.04 实测通过）

1. 下载官方便携版 Linux x64 压缩包（官网页面：https://lceda.cn/page/download ）：
   ```bash
   curl -L --noproxy '*' -o ~/Downloads/lceda-pro-linux-x64-4.1.128.zip \
     "https://image.lceda.cn/files/lceda-pro-linux-x64-4.1.128.zip"
   unzip -q ~/Downloads/lceda-pro-linux-x64-4.1.128.zip -d /tmp/lceda-unpack
   mv /tmp/lceda-unpack/lceda-pro ~/.local/share/lceda-pro
   ```
2. 创建命令行入口 `~/.local/bin/lceda-pro`（**关键**：使用 `ELECTRON_DISABLE_SANDBOX=1` 解决 Ubuntu 24.04/26.04 下 `chrome-sandbox` 非 root SUID 报错，同时避免把 `--no-sandbox` 传进 `lceda-pro` 的子命令解析器）：
   ```bash
   cat > ~/.local/bin/lceda-pro <<'EOF'
   #!/usr/bin/env bash
   export ELECTRON_DISABLE_SANDBOX=1
   exec "${HOME}/.local/share/lceda-pro/lceda-pro" "$@"
   EOF
   chmod +x ~/.local/bin/lceda-pro
   ```
3. 安装官方 AI Agent Skill（本仓库已在 `.agents/skills/easyeda-cli/` 内置）：
   ```bash
   mkdir -p ~/.claude/skills
   cp -r .agents/skills/easyeda-cli ~/.claude/skills/easyeda-cli
   ```

### 3.2 三种运行模式（无需登录即可使用）

| 模式 | 是否需要登录 | 工程/库位置 | CLI 与立创系统库可用性 |
| :--- | :--- | :--- | :--- |
| **`HALF_OFFLINE`（默认，推荐）** | **无需登录** | 工程与本地库在 `~/Documents/LCEDA-Pro` | CLI 全功能可用，可匿名检索立创商城系统库（`lcsc`） |
| **`OFFLINE`** | **无需登录** | 全本地 | CLI 可用，但云端 `LIB_Device` 联网搜索不可用 |
| **`ONLINE`** | 需登录 | 云端工程 | CLI 可用，支持云端同步与协作（不可切换到离线模式） |

### 3.3 常用 CLI 命令速查

```bash
# 1. 环境与版本检测（只读）
bash .agents/skills/easyeda-cli/scripts/detect-easyeda-cli.sh --text --doctor

# 2. 查看运行模式与本地桥接健康状态
lceda-pro mode query
lceda-pro doctor

# 3. 渐进式查询内置 API 文档（避免裸跑 doc api 撑爆上下文）
lceda-pro doc api --search createProject
lceda-pro doc api --class-name LIB_Device
lceda-pro doc api --class-name LIB_Device --method-name getByLcscIds

# 4. 启动/管理会话与执行脚本
lceda-pro open --headless true
lceda-pro session list
lceda-pro invoke --session <sessionId> --code-file script.js --timeout 60000
lceda-pro session close --session <sessionId> --destroy

# 5. 启动内置 MCP Server（供支持 MCP 的 AI 客户端直接连接）
lceda-pro --mcp stdio
lceda-pro --mcp http --port 3030
```
