# 写作02｜学术语言润色

这是一个仅依赖 Python 标准库的本地 Skill 工作副本。核心改动是：**模型直接润色并先保存完整 `polished.md` 与 `result.json`；脚本只在主产物之后生成逐句 diff 草稿和审计报告。** 不需要、也不提供前置 JSONL 编辑计划。

## 适用范围

用于明确要求的学术论文、摘要、综述、基金、研究计划、审稿回复或学术信函润色，以及按需的中英学术翻译/双语对照。模型处理语法、句法、搭配、标点、用词、术语和语域，遵循最小编辑并保持事实、数字、单位、引用、图表指向、否定、量词、相关/因果与限定强度。纯内容问答不应触发改写；未明确授权时不翻译、不扩写、不重组。

## 文件与接口

- `SKILL.md`：模型执行规则与 Harbor 四命令工作流。
- `resources/audit_polish.py`：stdlib 事后工具；生成 `edits.draft.json`，首次生成 `edits.json`，并写出 `audit_report.json`。
- `resources/harbor_case.py`：统一运行时适配器，盘点真实输入并保留 `case.json` 的原始 `output_contract` 字段，支持 inspect/finalize/selftest。
- `resources/style_guides.json`：可复用体裁与最小编辑提示，不是自动评分器。
- `resources/rubric.md`：交付后人工复核清单。
- `resources/example/`：完整 synthetic 输入/输出示例，不是正式案例、白板或预写答案。
- `resources/selftest.py`、`resources/selftest_report.json`：实际 CLI 正向/负向自测及其运行记录。

无需安装依赖，无网络访问、无个人文件依赖。Python 3.9+；脚本仅读写命令行指定的本地文件。所有资源均为 UTF-8 文本。

## 正常使用（最多四条命令）

详细规则见 `SKILL.md`。在 Harbor 中：

1. 用 `harbor_case.py inspect` 读取 `/input/case.json` 和 `/input/task.md`，生成工作上下文。
2. **模型读取实际材料并直接写出** `/app/output/polished.md` 与 `/app/output/result.json`，然后运行 `audit_polish.py`，得到逐句草稿。
3. 模型只在已生成的 `edits.json` 中补充变化句对的 `type` 和具体 `reason`，按需完善 `glossary.json`、`bilingual.json`，修正确认的问题，再运行同一审计命令。
4. 更新结果状态和说明，运行 `harbor_case.py finalize`，绑定实际产物、来源哈希和官方合同字段。

`audit_polish.py` 的常用形式：

```bash
python resources/audit_polish.py --source /app/work/source.md --polished /app/output/polished.md --out-dir /app/output
```

任务要求双语时加 `--bilingual-required`，要求独立术语表时加 `--glossary-required`，可用 `--required-section "实际标题"` 重复声明指定章节。发现项不会使审计命令失败，也不会改动主产物；输入或文件错误才返回非零。

## 逐句账本不是前置计划

第一次审计从 source 与模型已经完成的 polished 自动生成所有句对，包括 `original`、`revised`、`location` 和保护标记差异。未改句自动标为 `unchanged`。模型只需为变化句对填写：

- `type`：`grammar`、`syntax`、`collocation`、`punctuation`、`word_choice`、`terminology`、`register` 中一个或多个；
- `reason`：具体错误、语言规则及最小编辑依据。

`edits.draft.json` 每次刷新，`edits.json` 不会被后续审计覆盖。若改稿变化，应从新草稿刷新句对并迁移仍适用的理由，不能沿用旧哈希。脚本不自动应用术语，也不替模型生成语言理由。

## 输出

| 文件 | 内容 |
|---|---|
| `polished.md` | 首先交付的完整、干净、可编辑改稿；partial 时未处理部分保留原文并明确标识范围 |
| `result.json` | 真实案件 ID、状态、来源、限制、不确定性、修改摘要、产物与官方合同字段 |
| `edits.json` | 全部源/改句对；变化句具有具体类型和理由 |
| `audit_report.json` | 章节结构、账本、保护标记、术语、缩写和双语结构检查 |
| `glossary.json` | 按需；首选术语、非首选别名、缩写、来源和冲突说明 |
| `bilingual.json` | 仅任务要求时；逐句原文/改文/译文/回译/术语对应及说明 |

机械审计不能判断科学事实、领域术语适切性或翻译语义等价；`mechanical_checks_completed` 不是质量分数或投稿保证。

## Synthetic 最小示例

`resources/example/source.md` 和 `polished.md` 展示一处主谓一致、一处冠词及一处术语统一；`result.json`、`glossary.json`、`bilingual.json`、`edits.json` 和 `audit_report.json` 展示完整接口。所有示例均标记 synthetic。

复现示例审计：

```bash
python resources/audit_polish.py --source resources/example/source.md --polished resources/example/polished.md --out-dir resources/example --glossary-required --bilingual-required --case-id synthetic-001
```

该命令会刷新示例 diff/审计，但不会覆盖已有 `edits.json`。

## 自测

```bash
python resources/selftest.py
```

自测实际调用 CLI 和 Harbor 适配器，包含正向与负向：完整最小修改及理由、数字/单位/引用/限定词保持、术语与缩写、双语结构；以及数字/引用/hedge 改变、源句删除、空泛理由、术语残留、缩写先用后定义、双语缺失和 `case_id` 不匹配。报告写入 `resources/selftest_report.json`。负向测试的预期是**报告问题且保留主产物**，不是要求脚本阻止模型先写稿。

## 异常与维护边界

材料缺失、事实冲突、无法判断与运行失败分别记录。无法可靠解码时不覆盖原文件；目标文体不明时只修硬错误；术语冲突保留原文并请求确认；长文本共用全篇术语规范，预算不足先保存 partial。修改规则后应重跑自测，并检查示例仍标为 synthetic。

分句与标题识别不是完整 Markdown/TeX AST；保护规则无法覆盖所有学科符号或语义限定；术语 alias 回扫不处理语义歧义；双语检查只验证结构和覆盖。重复运行的模型语言输出不保证确定，必须重新核对源/改稿哈希。任何自动审计均不能替代来源对照与必要的人工审阅。
