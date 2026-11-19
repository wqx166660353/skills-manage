# Report structure

The generated report should be readable by a test lead and directly actionable by a developer. Use the following sections and tables.

## 1. Cover

- Title: `<项目/版本>测试用例评审报告`
- Subtitle: project / module
- Meta: review object (workbook + case count), code baseline, review date, method (static code review + document comparison; state if no runtime execution).
- Keep the cover to one page.

## 2. 执行摘要

One paragraph with the overall conclusion, then a verdict table:

| 评审结论 | 数量 | 占比 | 说明 |
|---|---:|---:|---|
| 一致 | … | …% | 预期与当前后端实现/接口契约一致 |
| 部分一致 | … | …% | 主路径一致，存在数据/文案/前端依赖 |
| 不一致-用例问题 | … | …% | 用例预期本身错误或过期 |
| 不一致-代码问题 | … | …% | 用例预期合理，但代码未实现（有效缺陷） |
| 无法判定 | … | …% | 依赖前端/job-service/TEE/环境 |
| 设计缺陷 | … | …% | 观察型/条件型用例，无确定预期 |
| 需求冲突 | … | …% | 用例与代码/单测相反，需产品裁决 |
| 合计 | … | 100% | — |

State the original execution status separately and add: “实际结果列为空时，原‘通过’不能作为质量证据.”

## 3. 评审范围与方法

- Code scope with file counts and size.
- Document scope.
- Method: controller → service → mapper → enum/config; unit tests and docs.
- Limitations: static review, no runtime tests, missing frontend/job-service/TEE etc.
- Excluded artifacts (`target`, `.git`, logs).

## 4. 关键问题

Aggregate issues, not case-by-case repetition.

### 4.1 P0 problems

Table columns: `问题ID | 问题 | 关联用例 | 证据摘要 | 建议`.

### 4.2 P1 problems

Same table, or a compact continuation.

Each issue must state:
- what the case expects;
- what the code/spec does;
- why it matters (blocker or coverage risk);
- the exact fix recommendation (case change vs code change vs product decision).

## 5. 分模块评审结论

For each module:
- a short paragraph: what is correct, what is wrong, what is unverifiable;
- verdict count line;
- 2–5 examples with case IDs.

Suggested module order:

1. 文件管理
2. 任务与核验结果
3. 存储配置
4. 接入方式与接口日志
5. 中心端任务管理
6. 机构管理与健康检测
7. 端到端与安全

## 6. 测试用例质量评估

Cover at least:

- **执行记录不可审计**: actual/step result templates empty; status not evidence.
- **观察型/条件型用例过多**: “记录实际行为”“若…则…” cannot be pass/fail; count them.
- **缺少故障注入/数据构造**: encryption failure, validation failure, push failure, TEE, cross-org intersection.
- **固定数据不可复用**: fixed dates, fixed row counts, fixed org counts.
- **前后端/外部依赖边界不清**: UI-only cases, job-service, TEE, mail, MinIO.

## 7. 原表失败/跳过项复核

If the source workbook has `失败`/`跳过` rows, include a table:

`编号 | 原状态 | 静态复核 | 主要说明`

For each:
- say whether the code path looks correct;
- if the case data is the likely cause, say so;
- if the code is missing, mark `不一致-代码问题`;
- if the behavior needs a product decision, mark `需求冲突`;
- never claim the failure is reproduced without a run.

## 8. 修复与复测建议

- 8.1 立即可改的用例（no code change)
- 8.2 需要代码修复的项（ordered P0/P1)
- 8.3 复测顺序（P0 → P1 → frontend/external/security)
- 8.4 准入建议（what must be closed before beta/acceptance）

## 9. 附录：重点问题用例清单

List all cases whose verdict is `不一致-用例问题`, `不一致-代码问题`, `需求冲突` or `设计缺陷`, sorted by severity then ID. Columns:

`编号 | 标题 | 优先级 | 评审结论 | 问题归属 | 严重度 | 说明摘要`

The full 100+ case detail belongs in the companion XLSX, not in the DOCX appendix.

## Companion workbook

Sheets:

1. `评审总览` — object, code baseline, method, date, verdict counts, issue-type counts, module summary.
2. `用例评审明细` — one row per case with original status, verdict, issue type, severity, evidence, note, suggestion.
3. `问题清单` — aggregated issue rows with affected cases.
4. `编号缺口` — missing IDs, if any.

Use filters, frozen header row, column widths, wrapped text, and a verdict fill color:
- 一致: green
- 部分一致: amber
- 不一致-用例问题: red
- 不一致-代码问题: orange
- 无法判定: blue
- 设计缺陷: purple
- 需求冲突: peach
