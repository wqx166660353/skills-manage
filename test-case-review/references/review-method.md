# Review method

## 1. Input inventory

Before reading code, list:

- every archive/directory with size and top-level structure;
- the workbook sheet names and dimensions;
- any document (`doc/`, `docs/`, `README.md`, database design, interface spec) that states a rule the test case relies on.

If an archive contains a `target/`, `.git/`, `__MACOSX/`, log directory or a 1 GB+ nested artifact, skip it. State the exclusion in the report's method section.

### Safe extraction pattern

Use Python's `zipfile` when archive names may be non-UTF-8 or contain Windows-invalid path characters:

```python
import os, zipfile

def safe_extract(zip_path, out_root, keep=("src/", "doc/", "docs/")):
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = info.filename
            # repair UTF-8 bytes decoded as CP437 when the archive has no UTF-8 flag
            if not (info.flag_bits & 0x800):
                try:
                    fixed = name.encode("cp437").decode("utf-8")
                    if any("\u4e00" <= ch <= "\u9fff" for ch in fixed):
                        name = fixed
                except Exception:
                    pass
            name = name.replace("\\", "/")
            if name.startswith("__MACOSX/"):
                continue
            parts = [p for p in name.split("/") if p not in ("", ".", "..")]
            if parts and parts[0].endswith("__MACOSX"):
                continue
            target = os.path.join(out_root, *parts)
            target = os.path.abspath(target)
            if not target.startswith(os.path.abspath(out_root) + os.sep):
                continue
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(info) as src, open(target, "wb") as dst:
                    while chunk := src.read(1024 * 1024):
                        dst.write(chunk)
```

When the zip is a full Maven project, extract `src/main`, `src/test`, `doc`, `docs`, `pom.xml` and top-level `README.md` only. Count the extracted `.java` files and note the totals in the report.

## 2. Workbook parsing

Do not assume row 1 is the header. Scan for a row where the first cells include `编号` and `标题`. Use header names, not column letters.

Common columns and their report meaning:

| Header | Use |
|---|---|
| 编号 | case ID; keep exact string |
| 标题 | case title |
| 步骤描述 | steps; preserve line breaks |
| 预期结果 | expected result; the primary review object |
| 实际结果 | original observed result; may be blank/template (`1. 无`) |
| 步骤结果 | original per-step result; may be blank |
| 执行结果 | original pass/fail/untested/skipped |
| 重要程度 | P0/P1/P2 |
| 用例类型 | 功能测试 / 安全相关 / etc. |

If row 1 contains export rules (e.g. “单次导出最多支持 50000 条”, “分组步骤前加 →”), record it but do not treat it as a case.

Count missing IDs only if IDs match `PREFIX-<number>`; report them as `编号缺口` rather than failed cases.

## 3. Module map

Build module ownership from package/controller names, not from test titles. A practical map for Java/Spring services:

| Module | Typical controllers/services |
|---|---|
| 文件管理 | BatchFileUpload*, BatchFileQuery*, InstantFile*, UploadSourceProcessing*, UploadContentReader |
| 任务与核验结果 | BatchTask*, InstantTask*, ResultFile*, ResultProcessing*, TaskInfo* (org side) |
| 存储配置 | StorageConfig* |
| 接入方式与接口日志 | AccessConfig*, ApiLog*, OpenApi* |
| 中心端任务管理 | TaskSchedule*, TaskInfo*, TaskDetail*, TaskExecute*, TaskFileTransfer* |
| 机构管理与健康检测 | SysOrg*, HealthCheck* |
| 端到端与安全 | cross-service flows, masking, permissions, TEE/encryption |

For every module, record the controller/service/enum/mapper files actually inspected.

## 4. Evidence standard

Each finding must include:

- a relative file path (from the extracted source root);
- line numbers, e.g. `.../BatchFileUploadServiceImpl.java:240-255`;
- the exact behavioral fact in one sentence;
- whether the fact comes from code, enum, mapper XML, DDL, unit test or document.

Good evidence is specific: “`BatchFileUploadServiceImpl.java:267-269` rejects only `fileSize > maxFileSize`, so exactly 10 GiB is allowed.” Bad evidence is “the code says so”.

If line numbers are approximate because the file was reformatted, mark `约:NN`.

## 5. Common backend checks (use as a starter, not a complete list)

### File upload / file management

- filename regex: prefix (`BT`/`OD`), date length and “date = server today”, random segment length/case, suffix;
- duplicate scope: same `task_type`, `clear_status`, `file_status`; exact filename vs fuzzy;
- size boundary: `>` vs `>=`, bytes vs MiB/GiB;
- status enum: `UPLOADING / UPLOAD_FAILED / VALIDATING / VALIDATE_FAILED / ENCRYPTING / ENCRYPT_SUCCESS / ENCRYPT_FAILED` — check whether the page exposes an option that is not a persisted status;
- mutual exclusion: does it block only `VALIDATING`, or also `UPLOADING`/`ENCRYPTING`?
- hash algorithm: MD5 vs SM3, length (32 vs 64 hex); look for `SM3`, `SM3Service`, `DigestUtils`, `MessageDigest`;
- fail-file download flag: only `VALIDATE_FAILED` plus non-empty `fail_path`;
- latest file selection: `ORDER BY enc_end_time DESC, id DESC`, `ENCRYPT_SUCCESS` only.

### Result / masking

- result snapshot limit (often 1000) vs UI/preview language;
- result file name contract (`source base + _RESULT.gz` vs task ID prefix);
- preview detail vs downloadable plaintext: preview may use `name_dst`/`cert_no_dst` (masked), download may use decrypted `name_enc`/`cert_no_enc` (plaintext);
- task status timing: `push_status=SUCCESS` does not necessarily set `task_status=SUCCESS`; result processing/decrypt may set it later;
- metric definitions: risk_customer_count vs collision_hit_count; mock implementations may use “total rows” rather than an intersection.

### Storage configuration

- defaults from `SysInitRunner` / seed SQL: path, `clean_type`, `clean_days`;
- directory validation: must exist vs may be creatable; check unit tests for the intended semantics;
- max custom cleanup days (e.g. 999) — `@Max` may be missing;
- append-only table: old `latest=1` becomes `latest=0`, page may return history rows; clarify whether the page filters `latest=1`.

### Access config / API log

- mutual exclusion between API and database access — check whether the service forces the other switch to `CLOSE` or simply copies request values;
- API log enum: `UPLOAD`, `QUERY`, `DOWNLOAD`; `PULL`/`PUSH` may be commented out;
- ordering: `create_time` vs `request_time`.

### Institution / health check

- organization name max length (`@Length(max = ...)` vs DB column);
- org type enum and UI labels (numeric 1-6 vs A-E);
- license file: `@NotNull` on `licenseFileId`, allowed suffix/attachment biz type;
- `apiUrl`: `@NotBlank` / URL regex;
- `join_time`: set in `addOrg` or only when health check succeeds and status becomes `ACTIVE`;
- health check error reason exact text; refresh scope is driven by the `ids` the client sends.

### Security

- storage encryption (`*_enc`, SM4), hash (`*_hash`, SM3), display (`*_dst`, masked);
- log statements must not contain plaintext identifiers;
- export VO fields: check whether phone/email/cert fields are commented out;
- tenant isolation: inspect whether the service has `org_id`; a single-tenant deployment cannot demonstrate cross-organization isolation.

## 6. Original execution status

Treat the source workbook's execution status as metadata, not truth:

- `通过` with an empty `实际结果` is unsupported;
- `失败` needs a reproduction note; explain it in the report if static analysis suggests the code path should work;
- `跳过` needs the skip reason;
- `未测` should be included in the retest plan.

## 7. Severity

- **P0**: blocks beta/acceptance: wrong hash algorithm, impossible fixed dates, wrong task terminal state, default storage path/cleanup conflict, missing mandatory validation, sensitive export fields missing, TEE security unverified, security isolation premise wrong.
- **P1**: material quality issue but not an immediate blocker: wrong result filename, preview/download mismatch, API log type gap, org name/type mismatch, invalid retry validation.
- **P2**: wording, formatting, low-risk UI-only or data-setup issue.
