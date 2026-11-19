# correct-from-memory · 使用说明

> 给人看的说明书。给 **agent** 执行的完整指令在同目录的 `SKILL.md`。
> 一句话：**让 claude-mem 记住「哪些错误在重复」，让 correct 把它们变成「不可能再犯」的机器约束，并把规则同时写回仓库和记忆两处。**

---

## 它解决什么

两个工具各缺一半：

| | 有证据 | 有约束 |
|---|---|---|
| **claude-mem** | ✅ 自动记 bugfix / change / decision 观察 | ❌ 只记，不拦 |
| **pstack:correct** | ❌ 每次靠重读 commit / 评论 | ✅ 能把错误变约束 |

本技能给两边补上缺的一半：**claude-mem 提供「哪个错误、重了几次」的证据，correct 负责「什么仓库改动让它犯不出来」**，然后规则同时落到仓库 `AGENTS.md` 和 claude-mem 的 `my-rules` 列表。

---

## 什么时候用

- 同一类错误被纠正了好几次，「这话怎么这么熟」。
- 一个 bug 换个症状又回来了，根因其实是同一个。
- 阶段收尾前，想把记忆里攒下的一堆纠正一次性固化成约束。

**别用**：仓库在 claude-mem 里没有历史（同一模式不足两次，跑出来就是「装成严谨的猜」）。

---

## 怎么用（三种，从轻到重）

### 1. 先只出清单，不改代码（推荐首次）
```
用 correct-from-memory 先只出「错误类别清单 + 各自证据」，不要改代码
```
你先看它归的类对不对，再决定哪条落成约束。最安全。

### 2. 直接说人话，让它跑完整闭环
```
从 claude-mem 翻出这个项目反复出现的 bugfix，按 correct 的方式做成约束
```

### 3. 手动叠加在 /correct 之上
```
/correct
```
（`/correct` 是 pstack 原技能，`disable-model-invocation: true`，必须你手动敲。）
再补一句「证据用 claude-mem 的 observation，别靠回忆」，就等于跑本技能。

---

## 它内部跑的五步（agent 视角概览）

| 步 | 做什么 | 要点 |
|---|---|---|
| 1 取证 | 直接查 `bugfix / change / refactor` 观察 | 不靠回忆、不信 session-start 列表；同一 `files_modified` 反复出现＝热点 |
| 2 分类 | 归「错误类型」不归「症状」 | 重复标识符 / 手工计数 / 重复推导值 → 架构；观感漂移 → 测试；编码陷阱 → 工具约束+lint；缺前置 → 类型守卫 |
| 3 定层 | 架构 → 类型/lint → 测试 → 文档 | 每个新检查必须能在**一条真实历史错误**上先失败，否则只是猜 |
| 4 回写 | 规则写进两处 | 仓库 `AGENTS.md` 规则表 + claude-mem `my-rules` 列表，**同文本防漂移**；空格子「Enforced by」＝迟早重犯 |
| 5 存档 | 存一条 run observation | 成为下次第 1 步的直接输入，管线自喂 |

---

## 用之前的三条硬前提

1. **目标仓库得是 git 仓库**。`correct` 靠 git 历史取证、按 commit 落地；非 git 目录只能做取证+分类，落地打折扣。
2. **没有记忆就别跑**。一个模式出现少于两次不算「类」。
3. **依赖 claude-mem 工具是否可用**。第 4 步用 `work_state_write`、第 5 步用 `save_memory`——这些是 claude-mem 侧工具，DSH 里是否暴露需实跑一次确认；缺失时技能会退回 worker API。

---

## 常见坑

- **证据 ≠ 规则**：一次 bugfix 只是「出过一次错」，出现两次或跨两个文件才配当规则。
- **`learned / suggested` 只是提案**，不是护栏；不能当既有约束引用。
- **别用 lint 代替架构**：给已有大量存量问题加 lint，一周内就会被关掉；要么只拦新增，要么从结构上消除根因。
- **别手写第三份 `MY-RULES.md`**：本机 `work_state_entries` 为空、`SHARED_STATE=false`，手写只会多一份会漂的副本。只用 `my-rules` 工作态列表做单一数据源。
- **中文全角引号别内联 `python -c`**：本机已记两次这个坑，写脚本文件再执行。

---

## 装在哪 / 怎么改

| 位置 | 路径 |
|---|---|
| DSH 实际加载（junction） | `~/.dsh/skills/correct-from-memory` |
| 技能库母体（真文件） | `~/.skills-manager/skills/correct-from-memory` |

改内容请改**母体**那份（两处是同一文件，改任一处即生效，但别另建副本）。
重装 / 更新：`skills-manager-cli skills update correct-from-memory`。

---

## 配套技能

- `correct`（pstack）：提供四层阶梯与「出现两次才算类」的规则，需手动 `/correct` 触发。
- `mem-search`：三步取证（search → timeline → get_observations），本技能第 1 步首选。
