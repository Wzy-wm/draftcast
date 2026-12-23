---
name: course-exam-workflow
description: >
  End-to-end course sprint & deep-learning orchestrator: given any course's raw materials
  (PPT/slides, homework, labs, past exams), links Fun10165's agile-learning-example skills
  (guided-course-outline, guided-concept-learning, deliberate-practice, socratic-tutor) with
  DraftCast's three-mode iPad desk (fullscreen lecture annotation + split-screen problem solving +
  interactive choice/judge/handwritten-blank quiz) and a lightweight P0-P3 Markdown pitfall ledger
  with next-day warm-up re-testing. Gracefully degrades to standalone mode if companion skills are
  not yet installed.
---

# Course Materials → Study Guide → DraftCast iPad Loop (`course-exam-workflow`)

本 Skill 是 **DraftCast 的完整课程学习总控工作流**，把「一手课程资料盘点 → 依赖有序目录 → 原理讲义与防错本 → iPad 三模态实时讲练闭环」串成一条端到端流水线。

---

## 强烈推荐搭配的上游方法论 Skills（双路径加载门禁）

本工作流默认作为轻量编排器，**强烈推荐搭配 [Fun10165/agile-learning-example](https://github.com/Fun10165/agile-learning-example) 的学习方法论 Skills 使用**（另可参考 [Fun10165/agent-era-learning](https://github.com/Fun10165/agent-era-learning) 与 [Fun10165/learning-workbench](https://github.com/Fun10165/learning-workbench)，上游仓库按各自开源协议独立维护）：

| 阶段 | 对应 Skill | 相对路径（同级 Skills 目录） | 核心职责 |
| :--- | :--- | :--- | :--- |
| 阶段 2 · 目录规划 | `guided-course-outline` | `../guided-course-outline/SKILL.md` | 按知识前置依赖生成章节顺序 |
| 阶段 3 · 原理讲义 | `guided-concept-learning` | `../guided-concept-learning/SKILL.md` | 零先用后定义、`v0 → vN` 敏捷演进、反假性流畅、覆盖审计 |
| 阶段 4 · 闭卷练习 | `deliberate-practice` | `../deliberate-practice/SKILL.md` | 母题禁跳步 / 巩固题分层、严禁代工、分级提示、客观验算 |
| 阶段 4 · iPad 交互 | `draftcast` | `../draftcast/SKILL.md` | 全屏讲义圈画提问 / 分屏推导 / 选择判断手写填空三模态闭环 |
| 按需 · 纯反问 | `socratic-tutor` | `../socratic-tutor/SKILL.md` | 用户明确要求「只提问不直讲」时切入 |
| 可选 · Anki 制卡 | `rigorous-anki-card-authoring` | `../rigorous-anki-card-authoring/SKILL.md` | 仅当用户**明确需要 Anki** 时启用；默认使用单文件 Markdown 防错本 |

### 硬性加载门禁（进入各阶段前 MUST 执行）
- **路径 A（推荐 · 已安装配套 Skill）**：进入阶段 2、3、4 前，**MUST** 先检查并 `read_file` 读取对应 Skill 的 `SKILL.md`（优先从 Agent 已注册 Skill 路径或同级相对路径 `../<skill-name>/SKILL.md` 读取），严格遵循原版细则，**严禁凭记忆跳过读取**。
- **路径 B（独立兜底 · 尚未安装上游 Skill）**：若本机未找到 Fun 的某个上游 Skill，**不要报错或中断流程**——在首轮回复中用 1 句话友好提示用户可安装 [Fun10165/agile-learning-example](https://github.com/Fun10165/agile-learning-example) 解锁完整方法论，然后无缝按下方内嵌的核心门禁继续跑完全流程。

---

## 阶段 1 — 一手资料客观盘点与考情定标

收到一门新课的目录（含 PPT / PDF / DOCX / 作业 / 往年试卷 / 压缩包）时，先递归读取全部资料（遇压缩包兼容 UTF-8 / GBK 解压到临时目录；遇扫描页、公式图、状态图或拓扑图必须用多模态视觉读取，绝不静默跳过）：

1. **权重分级（防偏题红线）**：
   - **P0 最高权重（出题风向标）**：往年期末试卷、平时作业题、实验思考题、老师划的重点/考纲。考点范围、题型与难度严格锁死在 P0。
   - **P1 辅助权重（释疑与底层补全）**：教材、PPT 课件、参考资料。仅用于讲透 P0 考点的底层原理与核对公式，**严禁把 P1 中有但 P0 从未考过的冷门内容塞进核心考点**。
2. **产出 `00_考情档案与口径台账.md`（纯客观事实，不写长文讲义）**：
   - 资料盘点表与解析状态；
   - 高频大题与小题题型热力榜；
   - **本校口径显式锁定**（如编号从 0 还是 1 起、边界端点是否计入、返程是否计入等；无明示时声明通用默认口径）；
   - **战略放弃清单**（低频高门槛偏题，按用户目标分数线决定：如保 60/70 分果断放弃，冲高分则留待二轮）。

---

## 阶段 2 — 依赖有序目录与双轨分章

> **门禁**：开始前先尝试 `read_file` 加载 `../guided-course-outline/SKILL.md`（存在则严格遵循，缺失则按下方规则执行）。

结合 `00_考情档案与口径台账.md` 与用户目标，规划按前置依赖排列的模块顺序，并在每个模块内部显式拆成**两条并列轨**：

1. **机制大题轨（`m.1, m.2, …`）**：围绕需要画图、推导、建模或分步计算的核心大题，按依赖由浅入深拆成 2～4 个小块。
2. **零碎小题专题轨（`m.K`）**：把该模块内零碎记忆型概念、正误辨析、层次职责、公式边界单独收成 1 节独立专题（不和大题推导混在一起干扰主线）。

---

## 阶段 3 — 离线复习讲义 + 单文件 `P0` 防错本 + 强制脚本验算

> **门禁**：开始前先尝试 `read_file` 加载 `../guided-concept-learning/SKILL.md`（存在则严格遵循其 `v0 → vN` 阈值、设计空间坐标表、延迟术语校准与覆盖审计；缺失则按下方精简门禁执行）。

按阶段 2 目录逐模块产出本地 Markdown 讲义（按需可生成干净无废话 PDF 合订本），同时创建 1 份单文件防错本 **`<课程名>_易错点与思维定势速查.md`**（默认零 Anki；若用户明确要用 Anki 且已装 `rigorous-anki-card-authoring`，再按其规则制卡）：

1. **讲义写作红线**：
   - 从底层硬件/系统原理出发，**零先用后定义**，贯穿单一具体演算例子，交代「必要设计 vs 可选假设」；
   - 平行方案族用**设计空间坐标表**对比，紧耦合纵向链（$\ge 3$ 个子机制或单轮全新概念 $> 3$）拆成轻量 `v0 → vN`；
   - **严禁生硬口语比喻**，严禁堆砌出处括号标签或“已脚本验算”之类的视觉噪音；
   - 适合图示的结构/时序/位宽配极简矢量 SVG 图，并核验无重叠截断。
2. **强制 Python 脚本交叉验算（铁律）**：
   - 凡涉及数值、地址换算、调度、矩阵、状态机、缓冲、位宽或概率计算，**MUST** 编写并运行 Python 脚本独立验算每一个中间值与最终结果，杜绝算错一步或过程与结论自相矛盾。
3. **单文件防错本固定结构**（`<课程名>_易错点与思维定势速查.md`）：
   - 上半部：各模块考前 5 分钟速扫的高频易错清单；
   - 下半部动态账本：
     - **5 行 `state` 接续区**（当前主攻范围 / 已通关槽位 / 活跃卡点 / 战略放弃 / 下次唯一动作）；
     - **活跃思维定势与待复验项**（四级优先级：`P0` 真实误区/母题卡点 > `P1` 边界对比 > `P2` 术语校准 > `P3` 已稳固退场；含 `[ ] 第 1 次` / `[ ] 第 2 次` 复验勾选）；
     - **延迟术语校准表（`P2`）**（`你的日常说法 | 考场标准术语 | 精确含义与注意点`）；
     - **已稳固退场项（`P3`）**（连续 2 次隔天零提示变式独立通过即退场）。

---

## 阶段 4 — DraftCast iPad 三模态实时讲练闭环

> **门禁**：开始前先 `read_file` 加载 `../draftcast/SKILL.md` 与 `../deliberate-practice/SKILL.md`（若 `deliberate-practice` 未安装则按下方精简门禁执行）。

以阶段 3 定稿的复习讲义作为唯一权威底稿，启动 DraftCast 并严格按以下顺序推进：

### 0. 每次开局先读防错本 + 3 分钟隔天 `P0` 热身
- 开启或恢复任意一轮学习前，**MUST** 先读取 `<课程名>_易错点与思维定势速查.md` 的 `5 行 state` 与 `P0` 列表。
- 若存在**未满 2 次独立通过**且距上次练习已隔天（或跨模块切换）的 `P0` 项，先用**换数字/换包装的新变式**拼 1 张短热身卡 **`R-<MMDD>`**（零碎概念进 `kind: "quiz"`，计算步进 `kind: "problem"`），复验过关并勾选 `[x]` 后再开新模块；连续 2 次零提示独立通过即移入 `P3` 退场。

### 1. 机制大题轨推进（每模块 2～4 块）
- **`L{m}-{k}`（`kind: "lecture"`，全屏直画）**：单卡聚焦 1 个小块，不填 `hint`，文末附 1 句**10 秒反假性流畅自检**；用户用 **`⭕ 圈画提问`** 笔圈出卡点即精准答疑，点右上角 **`学完了 · 出小题 →`** 自动切题。
- **`Q{m}-{k}`（`kind: "problem"`，分屏手写，显式标牌 `[母题·禁跳步]`）**：推送前先 Python 验算；要求写全前提与中间步，跳步或前提错即使蒙对答案也判未过；暴露的真实误区当轮实时写入防错本 `P0`，草稿中的非规范表述静默记入 `P2`；严禁代工，按需只给最小一步提示。
- **`S{m}`（`kind: "problem"`，阶段小综合）**：学完 2～3 块后串联综合，并顺手闭卷复验前面暴露的 `P0` 坑。
- **`E{m}`（`kind: "problem"`，期末真题大题实战）**：按真实考场踩分点逐问评分。

### 2. 零碎小题专题轨（每模块独立一章）
- **`L{m}-K`（`kind: "lecture"`）**：一页收齐本模块所有细碎记忆概念（对比表 + 判定规则），不夹杂大题长演算。
- **`K{m}-1`（`kind: "quiz"`，结构化 `questions[]`）**：使用专属**「单选/多选 + 判断 + Apple Pencil 手写填空」**测验界面一次性过筛；交卷后结合 `[QUIZ_ANSWERS]` JSON 与高清合成答卷逐题核对，错题同样实时写回防错本 `P0`。

### 3. 考前整卷模拟（可选收官）
- 全部核心模块通关后，按真实考卷题型与配分抽取 1 套 **`MOCK-1-K`（`quiz` 客观与填空卷）+ `MOCK-1-E`（`problem` 大题卷）** 闭卷实战检验保底安全线。
