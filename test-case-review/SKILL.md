---
name: test-case-review
description: "Use when the user provides one or more test-case workbooks (.xlsx/.xls) plus source-code archives or directories and asks to review whether the test cases are correct, assess coverage/quality, or produce a test-case review report (测试用例评审报告). Analyzes code and documents, maps every case to implementation evidence, classifies each case as consistent / partially consistent / test-case error / implementation defect / unverifiable / design defect / requirement conflict, and generates a Word/PDF report plus an Excel detail workbook. Not for executing tests or for reviewing code without test cases."
---

# Test case review

Use this skill to perform an evidence-based review of a test-case workbook against one or more source-code baselines. The output is a review report, not a test-execution report.

## Inputs

- `test-cases`: `.xlsx`/`.xls` workbook. It may contain a leading “export rules” note row, a header row that is not row 1, merged cells, and columns such as 编号 / 标题 / 步骤描述 / 预期结果 / 实际结果 / 执行结果 / 状态 / 版本 / 维护人 / 重要程度 / 用例类型.
- `code`: one or more `.zip` archives or directories. Prefer source trees (`src/main`, `doc`, `docs`, `pom.xml`, README). Skip `__MACOSX`, `.git`, `target`, logs, `node_modules` and build artifacts unless the user explicitly asks for binary analysis.
- Optional: requirement documents, interface contracts, database design docs, prototype notes.

If a required input is missing, ask one concise question before starting the analysis. Do not ask for information that is discoverable by reading the inputs.

## Non-negotiable rules

1. **Evidence first.** Every classification beyond “unverifiable” must cite a concrete source file and line range (for example `BatchFileUploadServiceImpl.java:240-255`) or a named document section. Never invent code behavior or line numbers.
2. **Separate test-case defects from code defects.** A case can be “correct as a test” but fail because the implementation is missing. Use the verdict `不一致-代码问题` for that situation; do not rewrite the case to match a bug.
3. **Do not treat UI-only expectations as code facts.** If the frontend, job service, TEE vendor, mail/SMS gateway, object storage or load balancer is not in the provided materials, use `无法判定` or `环境依赖`. State exactly what is missing.
4. **Do not silently resolve requirements.** If the case and code/unit test contradict each other and the requirement is not authoritative, use `需求冲突` and record the decision needed from the product owner.
5. **No false pass.** A blank “实际结果” or “步骤结果” is not evidence of a pass. Report the original execution status separately and explicitly call out missing evidence.
6. **Keep the original IDs and wording.** Do not renumber cases. Keep titles exactly as in the workbook; put corrections only in the review columns.

## Workflow

### 1. Inventory and extract

1. List the archives/directories and the workbook.
2. Extract archives into a task workspace under a dedicated `work/` folder. Zip entry names may use non-UTF-8 encodings or contain invalid Windows path characters (`:`, `\`, drive prefixes). Use a Python extractor that:
   - repairs CP437/UTF-8 mojibake when possible;
   - skips `__MACOSX`, `.git`, `target`, logs and huge binary directories;
   - sanitizes path segments and prevents path traversal.
3. Record what was excluded; do not claim to have reviewed code that was not extracted.

### 2. Parse the workbook

Use openpyxl (`data_only=True`). Find the header row by scanning the first 20 rows for `编号` and `标题`. Map columns by header names rather than fixed letters. Preserve:
- case ID, title, priority, case type, original execution status, actual result, step result;
- any “导出规则” note in row 1 that changes how steps are represented.

Compute:
- total cases;
- counts by priority and type;
- missing numeric IDs between the minimum and maximum (e.g. `KHJ-465` absent) and report them as a workbook gap, not as a failed case.

### 3. Map cases to modules and code

Build a module map from controllers/services and package names, for example:
- file upload / file management;
- task and result;
- storage configuration;
- access configuration / API log;
- center task management;
- institution management / health check;
- end-to-end / security.

For each module, inspect in this order:
1. Controller request/response models and validation annotations.
2. Service implementation: date/size/duplicate checks, status transitions, transaction boundaries, default values.
3. Enums and constants: statuses, file types, retry counts, tag domains, hash algorithms.
4. Mapper XML and DDL for filters, ordering, nullable columns and uniqueness.
5. Unit tests — they often state the intended behavior more precisely than comments.
6. Docs (`doc/db`, interface specs, SM3 upgrade notes) — use them to decide whether a mismatch is a test error or a code defect.

### 4. Classify every case

Use exactly these verdicts:

| Verdict | Meaning |
|---|---|
| `一致` | Expected behavior matches the current implementation or authoritative contract; only non-material UI wording may be unverified. |
| `部分一致` | Core path matches, but one sub-expectation is wrong, data-dependent, or requires frontend verification. |
| `不一致-用例问题` | The case itself is wrong, stale, impossible to execute, or contradicts the current code/contract. |
| `不一致-代码问题` | The case is valid per the specification/requirement, but the current code does not implement it (a real defect). |
| `无法判定` | Requires frontend, external job service, TEE/vendor, network capture, mail/SMS, timing control, or an environment not provided. |
| `设计缺陷` | The expected result is observational/conditional (“record actual behavior”, “if X then Y”), has no deterministic pass/fail, or is a requirements-clarification item rather than a test case. |
| `需求冲突` | Code and case/unit test contradict each other; a product decision is required before either side can be changed. |

For every case record:
- verdict, issue type, severity (`P0`/`P1`/`P2`), evidence, note, suggestion;
- module;
- original execution status.

### 5. Produce `review-data.json`

Create a JSON file using `references/review-data-schema.json` as the schema. It contains:
- `meta`: project, code baseline, review date, method, scope, limitations;
- `module_notes`: module name → short narrative;
- `issues`: aggregated issue list with IDs, severity, type, affected cases, description, evidence, recommendation;
- `cases`: every case with the fields above (a map keyed by case ID is accepted by the script).

Do not omit cases. Missing cases should appear in the workbook-gap list, not in the case map.

### 6. Generate the report

Run the bundled generator:

```bash
python scripts/build_review_report.py \
  --cases "/path/to/测试用例.xlsx" \
  --review "/path/to/review-data.json" \
  --outdir "/path/to/output" \
  --title "Beta版本测试用例评审报告" \
  --code-baseline "cddcp-org-service / cddcp-center-service"
```

It writes:
- `测试用例评审报告.docx`
- `测试用例评审报告.xlsx`

Then use the DSH `office_convert` tool to convert the DOCX to PDF, copy the temporary PDF into the output directory, and call `present` with the DOCX, PDF and XLSX.

### 7. Validate before delivery

- Re-open the XLSX with openpyxl: sheet names, row count, case IDs (no duplicates), verdict counts, issue count, missing-ID sheet.
- Re-open the DOCX with python-docx: headings and table row counts.
- Render the PDF with `office_render` at 120–144 DPI and inspect at least the cover, executive summary, key-issue table, module section, and appendix.
- Check that counts in the report match the workbook and that every `不一致-代码问题` case has an issue row.
- If a section is missing or a table is cut off, fix the generator or the JSON and regenerate; do not deliver a half-rendered report.

## Report structure

Follow `references/report-structure.md`. At minimum:
1. Cover.
2. 执行摘要: scope, overall conclusion, verdict distribution, original execution status.
3. 评审范围与方法: code files, documents, limitations (state that this is static review unless tests were actually executed).
4. 关键问题: P0/P1 aggregated issues with evidence and recommendations.
5. 分模块评审结论: counts and the main mismatches per module.
6. 测试用例质量评估: evidence gaps, observational cases, fixed data, missing frontend/external dependencies.
7. 原表失败/跳过项复核: if the source workbook has execution statuses, explain each failed/skipped case rather than silently reclassifying it.
8. 修复与复测建议.
9. 附录: top problem cases, with the full detail in the XLSX.

## Quality gate

Before claiming completion:
- All 135-ish cases (or the actual count) are present in the detail sheet exactly once.
- Total counts by verdict sum to the case count.
- Every cited file and line exists; if a line number is approximate, mark it as such.
- The report explicitly says what was not verifiable.
- The report does not claim a test “passed” when the actual-result cell is empty.

## Related files

- `references/review-method.md` — extraction, module mapping, evidence standards and common Spring Boot backend checks.
- `references/report-structure.md` — report outline and table definitions.
- `references/review-data-schema.json` — JSON schema for the review data.
- `scripts/build_review_report.py` — generic DOCX/XLSX generator.
- `assets/example/` — the Beta review report and workbook produced from this skill; useful as a formatting reference only. Do not copy its project-specific findings into another project.
