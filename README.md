# feishu-interview-retro

> **把面试逐字稿变成可直接复盘和开口练习的双稿笔记**——原貌时间线留档 + 逐题参考答法 + 可选一键同步飞书云文档与求职多维表格。

`v1.3.1` · `Python 3.9+ 纯标准库零依赖` · `Agent Skills 开放规范` · `MIT License`

---

## 10 秒看懂：你给什么 → 拿到什么

```mermaid
flowchart LR
    A["输入：面试 TXT / 飞书妙记<br/>（可选 JD / 简历参考稿）"] --> B["阶段一：完整问答稿<br/>按时间保真校订 + 疑点表"]
    B --> C["阶段二：独立面试复盘<br/>问题清单 + 逐题思路/答法 + 优先练习"]
    C --> D["本地统一归档<br/>+ 可选同步飞书云文档与求职表"]
```

| 你提供的输入 | 你最终拿到的成品 |
| --- | --- |
| **逐字稿**（必填）：本地带说话人和时间戳的 TXT，或飞书妙记链接 | **① 完整问答稿**（`*-完整问答稿.md`）：严格保留时间顺序、现场原话与语气，修正确定错字专名，拿不准处汇总为「疑点确认表」 |
| **岗位 JD**（可选）：直接粘贴、提供本地文件、留空，或只读查询飞书求职表 | **② 独立面试复盘**（`*-面试复盘.md`）：含面试与 JD 信息、浓缩问题清单、逐题「完整问题 / 现场回答 / 答题思路 / 参考答法」、反问汇总及四维优化建议 |
| **简历 / 项目稿**（可选）：仅用于专名校对与事实边界核验，绝不编造经历 | **③ 飞书同步**（可选）：自动沉淀为两份独立飞书云文档，并将链接精准回填到求职表对应记录 |

---

## 三种使用方式（按需任选，自由组合）

| 使用方式 | 需要准备什么 | 适合谁 |
| --- | --- | --- |
| **1. 纯本地复盘（免配置）** | 直接发本地逐字稿 TXT（兼容飞书网页中文导出、CLI 导出、无页头导出） | 想零配置立刻上手、只保存在本地电脑 |
| **2. 飞书只读（妙记 / 查 JD）** | 发飞书妙记链接，或用「本地 TXT + 只读查飞书求职表 JD」（可分开授权，互不捆绑） | 不想手工导出妙记，或 JD 已经整理在飞书表里 |
| **3. 飞书一条龙同步** | 飞书妙记或 TXT + 你的飞书求职表链接（无表也可在飞书新建空白表，由 Agent 一键补齐标准表头） | 希望把每一场复盘自动沉淀成飞书云文档并挂回求职进度表 |

> **小提示**：首次使用且未说明方式时，Agent 会用大白话分步引导选择；完成一次绑定后，后续复盘直接复用配置，发来新链接即可开工。

---

## 先看成品（随包脱敏示例）

仓库自带一套完整虚构脱敏示例，点开即可直观看到输入和两份成品的样子：

- **输入原稿**：[examples/sample_transcript_cli.txt](examples/sample_transcript_cli.txt)
- **成品 ① 完整问答稿**：[examples/sample_qa.md](examples/sample_qa.md)
- **成品 ② 独立面试复盘**：[examples/sample_review.md](examples/sample_review.md)

**独立复盘成品结构一览**：
```text
## 1 面试信息与岗位       ← 公司、部门、轮次、时间与完整 JD（不含面试结果）
## 2 面试官问题清单       ← Q1/Q2… 浓缩问题 + R1/R2… 候选人反问（与第 3 节 1:1 对齐）
## 3 逐题作答与分析       ← 每题固定拆为：完整问题 / 现场回答 / 答题思路 / 可直接开口练的参考答法
## 4 整体复盘             ← 面试官关注方向 + 亮点与失分点 + 知识/表达/经历/优先练习四维建议
```

---

## 3 步快速开始

### 第 1 步：安装 Skill

**方式 A：通过 `skills` CLI 一键安装（推荐）**

```bash
npx skills add YeagerZhao/feishu-interview-retro
```

**方式 B：克隆或手动放入 Agent 的 Skills 目录**

```bash
git clone https://github.com/YeagerZhao/feishu-interview-retro.git
```

将 `feishu-interview-retro` 文件夹复制到你所用客户端的 Skills 目录（如 `~/.agents/skills/feishu-interview-retro`、`.claude/skills/feishu-interview-retro` 或当前工作区）。

### 第 2 步：在 AI Agent 里直接对话使用

**示例 A｜纯本地免配置复盘**
```text
请用 feishu-interview-retro 复盘这场面试：
- 逐字稿：使用本 Skill 随附的逐字稿样例（或替换为你的本地逐字稿 TXT 路径）
- 岗位：星辰科技 AI应用开发工程师 技术二面
```

**示例 B｜飞书一条龙 + 中途自动持续跑完**
```text
请用 feishu-interview-retro 复盘这场面试，完成后直接同步到我的飞书求职表：
- 飞书妙记链接：<你的飞书妙记链接>
- 飞书求职表：<你的飞书多维表格链接>（已完成首次绑定后无需再贴）
- 参考简历/项目稿（可选）：<本地路径>
- 中途无需暂停确认，按默认一路跑完并同步飞书即可。
```

### 第 3 步：命令行 5 秒验证本地脚本（可选，无需任何配置）

以下 3 条命令可直接在仓库根目录复制运行，体验确定性生成与结构双校验：

```bash
# 1) 用随包示例生成完整问答稿并做结构校验
python scripts/prepare_transcript.py examples/sample_transcript_cli.txt sample_qa.md --title "星辰科技-AI应用开发工程师（技术二面）-2026-03-18-完整问答稿"
python scripts/prepare_transcript.py --check examples/sample_transcript_cli.txt sample_qa.md

# 2) 对随包成品示例复盘做结构校验
python scripts/prepare_transcript.py --check-review examples/sample_review.md

# 3) 运行全部单元测试与回归测试
python -B -m unittest discover -s tests -v
```

<details>
<summary>查看可选飞书辅助脚本命令（仅飞书联动用户需要）</summary>

详细权限清单、独立 profile 配置与跨平台说明见 [references/setup.md](references/setup.md)。

```bash
# 纯妙记只读拉取（无需岗位表配置）
python scripts/feishu_helper.py fetch-minute "<妙记链接>" --profile <profile名> --copy-to "面试复盘/原始逐字稿.txt"

# 完整分页并行检索求职表与辅助邮件表，并仅从配置的 JD 列提取文档链接
python scripts/feishu_helper.py search-base --config .interview-retro-feishu.json --keywords "星辰科技" --include-aux
```

</details>

---

## 为什么可以放心用（安全与可控设计）

- **最小精确权限，零删除操作**：只申请所选功能需要的精确权限，执行流程不包含任何删除操作（零 `*:delete`、零角色/工作流/Wiki/消息权限）。
- **不覆盖已有飞书登录**：新建专用连接前先检查 profile 名称避免占用冲突；写操作前校验 `profile`、`app_id`、读写身份及 `user_open_id`，防止账号串用。
- **防误改、防重复文档**：默认仅回填已匹配记录的「完整问答稿」「面试复盘」两列并自动回读核验链接一致；云端写操作禁用自动重试，防止网络超时产生重复文档。
- **过程透明可复核**：默认先确认疑点再生成复盘；即使选择「中途无需确认、直接自动跑完」，也会保留未确认疑点原识别，并在起步、阶段一（含完整疑点表）、阶段二（含核心看点速览）与最终交付四个节点给出轻量进度播报。

---

## 常见疑问（FAQ）

- **没有飞书能用吗？**
  完全可以。纯本地 TXT 模式零配置、零外部依赖：Python 3.9+ 脚本负责问答稿初始化与结构双校验，AI Agent 负责结合原话完成专名校订与撰写独立复盘。
- **支持哪些 AI Agent 客户端？**
  遵循开放 [`agentskills.io`](https://agentskills.io) 规范，支持所有兼容 `SKILL.md` 的 AI Agent 客户端（已在 Windows + Antigravity 环境下基于 `@larksuite/cli v1.0.100` 完成多场真实面试的本地 TXT、妙记拉取、求职表查询/补列与云文档回填验证）。
- **个人隐私数据会被上传到 Git 吗？**
  本地锁定配置 `.interview-retro-feishu.json` 仅保存非敏感坐标与字段映射，不包含密钥或 Token；`.gitignore` 也已默认排除 `.interview-retro-feishu.json`、`面试复盘/` 与临时目录。切勿手动将个人真实逐字稿、简历或凭据提交至公开仓库。

---

<details>
<summary>查看仓库目录结构</summary>

```text
feishu-interview-retro/
├── SKILL.md                           # Skill 主指令（v1.3.1，最小权限、三阶段门禁与中途播报）
├── references/
│   ├── setup.md                       # 最小 --scope 权限矩阵、独立 Profile、工作区路径与飞书操作指南
│   ├── review.md                      # 复盘文档格式规范与结构/内容双验收标准
│   └── templates.md                   # 目录命名、绑定配置、标准表结构、双稿与分模式中途播报模板
├── scripts/
│   ├── prepare_transcript.py          # 逐字稿初始化（支持 --speakers / --replace）与结构校验脚本
│   └── feishu_helper.py               # 跨平台 lark-cli 安全辅助脚本（身份锁定、全分页、写零重试、精确回读）
├── examples/
│   ├── sample_transcript_cli.txt      # 虚构脱敏示例逐字稿
│   ├── sample_qa.md                   # 完整问答稿成品示例
│   └── sample_review.md               # 独立面试复盘成品示例
├── tests/
│   └── test_prepare_transcript.py     # 单元测试与回归测试
├── .gitignore
├── LICENSE
└── README.md
```

</details>

## License

[MIT](./LICENSE)
