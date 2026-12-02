# 首次使用、最小权限与飞书同步指南

## 面向用户的极简人话引导话术（直接照此风格沟通）

> **沟通红线**：首轮回复控制在 **150 字以内**，分步提问、说人话，**禁止把 `L0–L2b`、`--scope`、`--profile`、`--as user/bot`、`base_token`、`.interview-retro-feishu.json` 等内部代号或术语直接抛给用户**（仅在用户主动追问权限原理时再展开解释）。若用户开场已说明部分需求，直接跳过已确认问题进入下一步。

### 第 1 步开场模板（用户未说明方式时）

> 你好！我可以帮你把面试逐字稿整理成**完整问答稿**和**逐题复盘**（都会保存在本地）。
>
> 第一次用，先选个顺手的方式（回数字即可）：
> 1. **免配置**：直接把逐字稿 TXT 发我
> 2. **直读飞书妙记**：发妙记链接，我拉取并复盘（仅存本地）
> 3. **飞书一条龙**：读妙记 + 同步飞书求职表和复盘云文档
>
> 手头有**岗位 JD** 或**简历**，待会也能发我。

### 第 2 步分流话术（选完再问下一小步，逐字稿/JD/回写可自由组合）

- **用户选 1（本地 TXT）**：请用户发来 TXT 路径，并顺带问一句「岗位 JD 是直接粘贴/留空，还是需要连飞书只读查你已有的求职表？（如果纯本地就直接开始，不碰任何飞书配置）」。仅当用户已有飞书求职表并希望只读查 JD 时，按 `L1-jd` 最小只读查表权限配置（无需申请妙记权限，也不推销建表或补列；若无表则直接粘贴或留空 JD）。
- **用户选 2（直读飞书妙记）**：简短说明「接下来连一下你的飞书（如已有常用飞书连接可直接复用，或新建一个未占用的独立专用连接，**绝不覆盖你已有配置，且只申请读取妙记的只读权限，不会改动你任何文件**）」，确认后发起最小授权。
- **用户选 3（飞书一条龙）**：只问两个直白小问题：
  > 好的！关于飞书求职表格，你选哪种？
  > - **A. 接入我已有的表**（把表格链接发我就行；如果少了「完整问答稿 / 面试复盘」链接列，我先问过你再帮你补上，绝不删改你原来的内容）
  > - **B. 还没有求职表**：你在飞书里点一下「新建多维表格」把空白表链接发我，我帮你一键补齐标准求职表头（全程零删除权限）
  >
  > 飞书连接方面，优先复用你已确认的飞书连接，或为你新建一个**独立命名的专用连接**（不会覆盖你原有飞书配置）——只开「读妙记、读写求职表与按需补列、新建复盘云文档」这几项必要权限，**绝不申请任何删除或管理权限**。没问题的话我就继续？

---

## 内部权限映射表（仅供 Agent 后台查表，勿直接照念代号给用户）

> **重要安全红线**：
> 1. `lark-cli auth login --domain base` 会一次性打包申请 30+ 个权限（包含 `base:table:delete`、`base:field:delete`、`base:record:delete`、`base:role:*`、`base:workflow:*` 等高危权限）。**本 Skill 严禁使用 `--domain` 打包授权**，必须严格按内部档位使用 `--scope` 精确授权，**全程零 `*:delete`、零 `role`、零 `workflow`、零 `wiki`、零 `im` 权限**。
> 2. **关于为何不调用 `base +base-create`**：在 `lark-cli v1.0.100` 中，`base +base-create` 实现层面会校验并要求 `base:table:delete`（用于清理平台默认表），与本 Skill 的「100% 零删除权限」底线冲突。因此新建求职表统一采用「用户在飞书新建空白多维表格 → 本 Skill 使用 `L2b` 的 `base:field:create` 只增不删地补齐标准表头」。

| 内部档位 | 对应用户选择 | 精确最小 `--scope` 清单 |
| --- | --- | --- |
| **L1a（仅读妙记）** | 选 2（不查飞书表） | `minutes:minutes.basic:read,minutes:minutes.artifacts:read,offline_access` |
| **L1-jd（本地 TXT + 只读查已有表与 JD）** | 选 1 + 需从飞书求职表只读查 JD（不读妙记） | `base:app:read,base:table:read,base:field:read,base:record:read,docx:document:readonly,offline_access` |
| **L1b（读妙记 + 只读查已有表与 JD）** | 选 2 + 需只读查已有求职表 | `minutes:minutes.basic:read,minutes:minutes.artifacts:read,base:app:read,base:table:read,base:field:read,base:record:read,docx:document:readonly,offline_access` |
| **L2a（绑定已有库，不改表结构）** | 选 3 + A（不需补列） | 在 L1b 基础上追加：`docx:document:create,docx:document:write_only,base:record:create,base:record:update`（若逐字稿走本地 TXT，可去掉两个 `minutes:*` scope） |
| **L2b（绑定并按需增列 / 空白表初始化表头）** | 选 3 + A（允许补列）或 选 3 + B（空白表补齐标准列） | 在 L2a 基础上追加：`base:field:create` |

> **说明**：若后续需要按关键词在飞书云空间搜索文档/多维表格，再按需追加单个只读权限 `search:docs:read`；用户直接提供 Base 链接或 `base_token` 时无需该权限。

---

## 身份与权限隔离策略（策略 A vs 策略 B）

| 维度 | 策略 A（默认推荐：`--as user` + 命名 Profile + 本地锁定） | 策略 B（进阶物理隔离：`user` 读妙记 + `bot` 写库/文档） |
| --- | --- | --- |
| **操作方式** | 固定使用独立命名 `--profile <name>` 与 `--as user` 搭配上表精确 `--scope` | 仅拉取妙记使用 `--as user`（只授 L1a 两个只读 scope）；补列、写记录、建云文档均使用 `--as bot` |
| **隔离层级** | 独立命名 profile 不干扰其他 CLI 登录 + 最小权限 + 工作区 `.interview-retro-feishu.json` 锁定唯一 `profile` / `base_token` / `table_id` + 写入前首次确认 | **服务端物理级隔离**：Bot 默认看不到用户云空间中的其他任何多维表格与文档，只能访问用户手动「添加文档应用」授权的那一个库 |
| **上手成本** | 低（CLI 一键引导 OAuth 授权即可） | 中（需在飞书开发者后台给 Bot 开通相应应用权限并发布版本，并手动给目标表「添加文档应用」） |
| **适用人群** | 绝大多数个人与开源用户 | 云空间存有大量高敏业务/财务多维表格、要求服务端物理零越权的用户 |

---

## 桌面 CLI 安装、独立命名配置与最小授权步骤

### 1. 检查环境与已有配置（绝不盲目覆盖已有登录）

```bash
lark-cli --version
lark-cli profile list
lark-cli whoami
```

若未安装且本机具备 Node.js / `npm`，经用户确认后执行 `npm install -g @larksuite/cli`。

### 2. 复用已有 Profile vs 新建独立命名 Profile

- **默认优先复用用户确认的已有连接**：先通过 `lark-cli profile list` 和 `lark-cli whoami` 确认现有配置；如果本机已有可用 profile 且用户希望直接复用，记录其 `profile` 名称与 `appId` 写入 `.interview-retro-feishu.json`，不重新执行 `config init`。
- **新建独立专用应用（创建前必须先检查名称未被占用）**：
  先检查 `lark-cli profile list` 输出：若 `interview-retro` 已被其他应用占用，**切勿同名覆盖**（同名且 App ID 不同时 CLI 会覆盖该 profile 并清理旧凭据），应改用未占用名称（如 `interview-retro-2` 或用户指定名称）：
  ```bash
  lark-cli config init --new --name <未占用的profile名，如 interview-retro>
  ```
  将输出的配置链接原样发给用户在飞书租户下确认完成。后续所有授权、查询、回写命令**全程固定携带 `--profile <profile名>`**，并将 `"profile"`、`"app_id"`、`"identity"` 一起写入 `.interview-retro-feishu.json`；写操作遇到冲突的 `--profile`、`--identity` 或不匹配的 `appId` 时直接报错中止。
- **绑定已有自建应用至未占用的独立 Profile**：
  ```bash
  lark-cli config init --name <未占用的profile名> --app-id <ID> --app-secret-stdin --brand feishu
  ```
- **如需清理或管理旧 Profile**：通过 `lark-cli profile`（查看/切换/删除指定 profile）精准操作，**切勿直接运行会清掉本机其他配置凭据的全局清理命令**；如需撤销云端授权，请前往飞书「授权管理」页或 [飞书开发者后台](https://open.feishu.cn/app) 处理。

### 3. 发起最小 `--scope` 用户态授权（推荐 Split-Flow 非阻塞模式）

**Windows PowerShell 避坑（必读）**：PowerShell 会将未加双引号的逗号拆成数组导致报错，逗号分隔的 `--scope` 参数**必须加双引号**。

以下以 **L2b（绑定并按需增列）+ 独立 profile `interview-retro`** 为例（若复用默认 profile 则省略 `--profile interview-retro`）：

```powershell
# 第一步（当前轮）：发起非阻塞授权，获取 verification_url 与 device_code
lark-cli --profile interview-retro auth login --scope "minutes:minutes.basic:read,minutes:minutes.artifacts:read,base:app:read,base:table:read,base:field:read,base:field:create,base:record:read,base:record:create,base:record:update,docx:document:readonly,docx:document:create,docx:document:write_only,offline_access" --no-wait --json

# 可选：生成二维码图片方便手机扫码
lark-cli --profile interview-retro auth qrcode "<verification_url>" --output "<路径.png>"
```

将 `verification_url`（原样，不得改写或截断）发给用户，等待用户在网页点击同意并回复「已完成授权」后，由 Agent 执行轮询完成登录：

```powershell
# 第二步（下一轮）：由 Agent 亲自完成轮询并核验实际生效的 scope
lark-cli --profile interview-retro auth login --device-code "<本次 device_code>" --json
lark-cli --profile interview-retro whoami
```

> 若返回 `refresh_token_issued: false`，提示用户在飞书开发者后台开启「刷新 user_access_token」并发布新版本后重登，避免 2 小时后 Token 过期。

### 4. 拉取逐字稿与 `--output-dir` 工作区白名单避坑

`lark-cli` 拒绝写入白名单以外的路径（在 Windows 沙箱环境中系统 `%TEMP%` 也可能受限），`feishu_helper.py` 默认使用**当前工作区内的任务独占临时目录**（`.feishu-helper-tmp/`），确保跨平台与沙箱环境下均通过路径校验；拉取后强制校验 `artifacts.transcript_file` 存在且非空，拷贝为本地 `原始逐字稿.txt` 时默认不覆盖已有原稿。

- **推荐直接使用跨平台辅助脚本**（纯妙记模式直接传 `--profile <name>` 即可，无需岗位表配置；如传 `--config` 也支持仅含 `profile`/`identity` 的只读配置）：
  ```bash
  # 纯妙记只读模式（无需表格配置）
  python scripts/feishu_helper.py fetch-minute "<妙记链接>" --profile <profile名> --copy-to "<场次目录>/原始逐字稿.txt"

  # 已绑定工作区模式（复用 .interview-retro-feishu.json 中的 profile 与身份）
  python scripts/feishu_helper.py fetch-minute "<妙记链接>" --config .interview-retro-feishu.json --copy-to "<场次目录>/原始逐字稿.txt"
  ```
- **或手工执行（Windows PowerShell 示例，使用工作区目录与唯一子目录避免覆盖和沙箱受限）**：
  ```powershell
  $outDir = Join-Path (Get-Location) ".feishu-helper-tmp\minutes_<minute_token>"
  New-Item -ItemType Directory -Force -Path $outDir | Out-Null
  lark-cli --profile <profile名> minutes +detail --as user --minute-tokens <minute_token> --summary --chapter --keyword --transcript --output-dir $outDir
  ```

---

## 飞书数据库绑定、补列、分页查岗与回写操作指南

### 1. 绑定已有求职表或初始化空白表表头（L2a / L2b）

1. **只读探测表结构**：
   ```bash
   lark-cli --profile interview-retro base +table-list --as user --base-token <base_token> --format json
   lark-cli --profile interview-retro base +field-list --as user --base-token <base_token> --table-id <table_id> --format json
   ```
   > **分页与 JSON 结构提示**：`base +record-list --format json` 返回列式结构（`data.fields`、`data.data`、`data.record_id_list`）且单页最多 200 行；若 `has_more` 为 `true`，须用 `--offset <next_offset>` 翻页查全（`scripts/feishu_helper.py search-base` 已内置完整分页与主表/邮件表并行查询）。
2. **字段对照与增列确认（L2b）**：
   - 接入已有表时：将现有字段与复盘闭环所需字段做映射对照；若缺少「完整问答稿」「面试复盘」等列，列出拟新增字段名与类型，**经用户确认后**仅执行 `+field-create` 补列，绝不删改原有列。
   - 初始化空白表时：用户在飞书新建空白多维表格并发来链接，经用户确认后按 [templates.md](templates.md#标准求职与面试复盘多维表格字段模板) 一次性 `+field-create` 补齐标准求职列（全程零删除权限）。
3. **落盘锁定配置**：在当前工作区创建 `.interview-retro-feishu.json`（模板见 [templates.md](templates.md)），锁定唯一允许读写的 `profile`、`base_token`、`table_id`、身份模式与字段映射。

### 2. 日期冲突与场次消歧

当求职表漏填后续轮次时间，或记录日期与录音日期有偏差时，可按用户授权只读核查同 Base 内可能存在的邮件/邀约记录表或日历邀约进行交叉比对；仍无法确证时在复盘第 1 节标明「相关岗位 JD（场次待核）」。

### 3. 写入岗位 JD 与阶段三回写复盘（首次确认，默认只改两列链接、写操作不自动重试）

1. **创建独立云文档（Markdown 导入，严禁自动重试）**：
   ```bash
   python scripts/feishu_helper.py create-doc --config .interview-retro-feishu.json --title "<公司>-<岗位>（<轮次>）-<日期>-面试复盘" --file "<本地复盘.md路径>"
   ```
   > 创建云文档是非幂等写操作：`feishu_helper.py` 已强制禁用写操作自动重试（`retries=0`）。若遇网络 `unexpected EOF` 等状态不明的报错，必须先在飞书核查文档是否已创建，再决定是否重新创建，避免生成重复云文档。
   > **策略 B（`--as bot`）访问权限提示**：由 Bot 创建云文档时，即使文档创建成功，自动授予用户访问权限的步骤仍可能失败或被跳过；必须检查返回输出中的权限授予结果，如未成功授权应明确提示用户，避免回填无法打开的链接。
2. **回填多维表格记录（必须指定已匹配 `record_id`，默认仅更新两列链接）**：
   ```bash
   python scripts/feishu_helper.py upsert-record --config .interview-retro-feishu.json --record-id "<匹配到的record_id>" --fields '{"完整问答稿":"[标题](url)","面试复盘":"[标题](url)"}'
   ```
   - 写入前自动通过 `whoami` 校验目标 `profile`、`app_id` 与 `user_open_id`（用户态写入必选）与 `.interview-retro-feishu.json` 完全一致，缺项或不匹配立即中止；
   - 默认强制校验必须传入已匹配的 `--record-id`（防止静默新增空行），且默认仅允许更新 `完整问答稿`、`面试复盘` 两列超链接；写入后默认自动调用 `+record-get` 回读确认目标记录两列链接非空落位（不改动原有 JD、投递状态、面试时间或手写备注；仅在用户明确要求同步修改其他字段或新建行时，才显式传入 `--allow-mapped-fields` / `--allow-create`）；
   - 首次回写须先向用户展示变更字段与文档标题预览并确认；后续如用户明确说明“无需确认/直接回写”或本地配置已开启 `"auto_writeback": true`，则在本地校验通过后自动执行；
   - 重做历史场次时默认新建修订版云文档（如追加 `（修订版）`），绝不静默覆盖或清空用户已手写的内容。

---

## Windows / 跨平台 CLI 避坑与可选辅助脚本（`scripts/feishu_helper.py`）

为避免跨平台壳层差异拖慢执行或引发误写，可按需直接调用 `scripts/feishu_helper.py`（纯 Python 3.9+ 标准库，不限制 Agent 自由组合），或手工调用 `lark-cli` 时注意以下坑点：

- **Windows `subprocess` 路径**：`lark-cli` 在 Windows 下常为 `.cmd` 垫片，Python 调用须经 `shutil.which("lark-cli")` 解析。
- **UTF-8 无 BOM**：PowerShell 5.1 的 `Set-Content -Encoding UTF8` 默认写入 BOM，会导致 `--json @file` 解析失败；务必以无 BOM UTF-8 落盘。
- **URL 字段创建与回填格式**：`base +field-create` 新增超链接列使用 `{"name":"完整问答稿","type":"text","style":{"type":"url"}}`；`+record-upsert` 传参标志为 `--json`（不是 `--fields`）。
- **读写重试分离**：仅对 `fetch-minute` / `search-base` / `fetch-doc` 等只读操作做网络 EOF 自动重试；对 `create-doc` / `create-url-fields` / `upsert-record` 等写操作**零自动重试**。

常用快捷调用示例（按需取用）：
```bash
# 1. 拉取妙记、验证非空并安全留存原稿（默认不覆盖已有文件）
python scripts/feishu_helper.py fetch-minute "<妙记链接>" --config .interview-retro-feishu.json --copy-to "<场次目录>/原始逐字稿.txt"

# 2. 按关键词完整分页并行检索锁定求职表与辅助邮件表，并自动提取关联 JD 文档链接
python scripts/feishu_helper.py search-base --config .interview-retro-feishu.json --keywords "星辰科技" --include-aux

# 3. 拉取关联 JD 云文档（只读操作，遇网络 EOF 自动重试）
python scripts/feishu_helper.py fetch-doc "<docx链接>" --config .interview-retro-feishu.json

# 4. 补列 / 创建云文档 / 回填锁定表格的两列复盘链接（均固定绑定 profile 且零自动重试）
python scripts/feishu_helper.py create-url-fields --config .interview-retro-feishu.json --names "完整问答稿,面试复盘"
python scripts/feishu_helper.py create-doc --config .interview-retro-feishu.json --title "<文档标题>" --file "<本地md路径>"
python scripts/feishu_helper.py upsert-record --config .interview-retro-feishu.json --record-id "<record_id>" --fields '{"完整问答稿":"[标题](url)","面试复盘":"[标题](url)"}'
```

参考文档：[飞书 CLI 身份与权限说明](https://github.com/larksuite/cli/blob/v1.0.100/skills/lark-shared/references/lark-shared-identity-and-permissions.md) · [飞书访问凭证说明](https://open.feishu.cn/document/server-docs/api-call-guide/calling-process/get-access-token)
