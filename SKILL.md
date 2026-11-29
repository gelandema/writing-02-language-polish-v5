---
name: weekly-skill
description: 对论文、摘要、综述、基金及学术信函做完整而保守的语言润色；模型先直接交付完整改稿，再用逐句对照和轻量审计保持语法、文体、术语、事实、引用与限定强度，按需完成中英双语。
---

# 写作02｜学术语言润色

## 原则与触发

用于明确要求学术润色、校对、术语统一或中英学术改写/对照的任务。纯内容问答、事实咨询不擅自改写；翻译或双语只在任务明确要求时进行。

**模型先写完整 `polished.md` 和 `result.json`；不要先填编辑计划，不要等脚本或账本齐全才写主产物。** 模型负责所有语言判断；`resources/audit_polish.py` 只在事后生成逐句 diff 草稿并审计，不自动改稿、不应用编辑，也不因发现项删除或阻断主产物。

必须遵守：
- 覆盖任务指定的全部章节、段落、标题、图表文字与双语要求；不得只给建议、摘录或几段示范。
- 只修 `grammar`、`syntax`、`collocation`、`punctuation`、`word_choice`、`terminology`、`register`；优先词形、语序、搭配和标点，保留信息顺序、作者声音与必要重复。
- 根据摘要、引言、方法、结果、讨论、综述、基金或审稿回复等实际位置调整语域；文体不明时只修硬错误，不做宣传化或“华丽化”改写。
- 保持事实、论断、数据、数字、单位、符号、公式、引用编号、参考文献、图表/方程/章节指向、URL 与 DOI 不变。可疑事实只记录，不擅改。
- 保持否定及其范围、数量词、比较范围、条件、时态所承载的事实、模态与 hedge 强度；不得混淆相关与因果，不得把 *may/some/suggest* 改成 *will/all/prove*，也不得反向削弱。
- 同一概念使用任务术语表或文中已确立的首选术语；统一缩写、大小写和连字符，但不把不同概念强行合并。缩写首次出现采用“全称（缩写）”，后文不重复定义；跨章节连续检查。
- 不新增或删除研究内容，不虚构来源，不在干净稿中插入批注、修订标记或审计警告。

## Harbor 输入与主产物

正常流程最多四条命令；模型读写文件不是额外 CLI 步骤。

### 1. 盘点真实输入

```bash
python resources/harbor_case.py inspect --case /input/case.json --task /input/task.md --out /app/work/context.json
```

读取 `context.json`、`task.md` 和实际材料，确认 `case_id`、原始 `output_contract`、指定章节、受众、语言方向、体裁与来源。不要依据文件名或领域标签猜内容。源文可整理为 `/app/work/source.md` 供对照，但文字必须忠实于原材料；PDF/Office 内容需实际读取，不能假定已有抽取层。`source.md` 与 `polished.md` 使用相同任务范围：只处理指定章节时采用对应的原始范围并记录章节/页码映射；要求交付全稿时保留未指定章节，且不要擅自翻译。

### 2. 模型直接完成全稿并先保存

立即写出 `/app/output/polished.md`（完整、干净、可编辑）和 `/app/output/result.json`。长任务先保存可用的 partial，再增量完善。初版 `result.json` 至少含：

```json
{"case_id":"实际ID","status":"draft","polished_text_path":"polished.md","sources":["实际输入相对路径及章节/页码定位"],"uncertainty":[],"limitations":[],"change_summary":"完成范围与主要修改概述"}
```

同时填写已知的原始 `output_contract` 字段；未知内容留待适配器标 `null`，不得编造。模型逐段回读原稿与改稿，检查完整覆盖、硬语言错误、语域、术语和最小编辑。术语有变更或任务要求时写 `glossary.json`；双语任务写 `bilingual.json`。

### 3. 从已完成改稿生成逐句对照草稿

```bash
python resources/audit_polish.py --source /app/work/source.md --polished /app/output/polished.md --out-dir /app/output
```

脚本总是刷新 `edits.draft.json`；`edits.json` 不存在时才复制草稿，之后绝不覆盖模型补写的理由。发现项返回码仍为 0；输入/文件错误返回非零，但已有主产物不变。

模型以草稿为证据，在 `edits.json` 中为**每个有变化的句对**填写：
- `original`、`revised`：保留脚本生成的完整句对，不改写证据；`location` 定位源文/改文。
- `type`：一个或多个允许标签；未改句保留 `unchanged`，无需额外撰写理由。
- `reason`：具体指出错误、适用规则及为何属于最小修改，例如“复数主语 samples 要求 were；仅修正主谓一致”。不得只写“更学术”“优化表达”。
- 一句含多类修改时列出全部类型并共同解释。对齐疑似错误时保留证据，在理由与 `uncertainty` 标明，不编造句对。

若审计后改动 `polished.md`，重跑本命令取得新草稿，将有效理由迁移到与新句对完全匹配的 `edits.json`；不要沿用旧哈希或错位记录。草稿是账本起点，不是新的前置计划。

### 4. 复审计并适配官方合同

模型补理由、修正确认的问题后，再次运行同一审计命令；双语任务两次均附加 `--bilingual-required`，任务要求独立术语表时附加 `--glossary-required`，可用重复的 `--required-section "标题"` 检查指定标题。

复审计后，先更新 `result.json` 的 `status`、修改计数、来源、人工确认项和不确定性，再执行第四条、也是最后一条命令：

```bash
python resources/harbor_case.py finalize --case /input/case.json --task /input/task.md --output-dir /app/output
```

`harbor_case.py` 保留全部原始合同字段，绑定实际产物并登记哈希；缺字段会写 `null` 并降级 `partial`。finalize 之后不要再改其他产物，以免清单哈希过期。审计完成不是语言质量评分。

## 审计解释

- `structure`：标题缺失、句数变化、源句消失；模型另行逐段确认指定章节完整性。
- `ledger`：完整性、当前哈希、句对、类型、具体理由；`protected_pairs` 列出事实或修辞标记的增删。确实无意变更时恢复原标记；任务明确允许格式变化时解释并复核等价性。
- `terminology`：仅对 `glossary.json` 中明确的非首选 `aliases` 回扫；报告残留、冲突与首选词缺失，不自动传播。受保护公式/代码不纳入字面回扫。
- `abbreviations`：检查先用后定义、重复定义和未检测定义；常见无需展开的缩写可说明后保留。
- `bilingual`：检查每条 `location/source/polished/translation/back_translation/terminology_matches/notes` 及源文、改文覆盖；回译仅作审校证据，语义等价仍需模型对照来源。
- 机械报告不能证明事实正确、术语适切、文风优秀或翻译等价。`resources/rubric.md` 是人工交付清单，`resources/style_guides.json` 提供体裁提示。

## 术语与双语结构

`glossary.json`：`{"entries":[{"term_id":"t001","canonical":"首选术语","abbreviation":"可选","aliases":["仅列同概念的非首选写法"],"definition":"来源支持的定义或空字符串","source":"章节/句ID","note":"歧义或人工确认项"}]}`。同一缩写的冲突释义不得自动统一。

仅任务要求时生成 `bilingual.json`：`{"entries":[{"location":"源句ID","source":"完整原句","polished":"完整改句","translation":"目标语译文","back_translation":"用于检查的回译","terminology_matches":[{"source_term":"…","target_term":"…","term_id":"t001"}],"notes":"歧义/确认项"}]}`。每个源句和改句恰好覆盖一次；按任务另交可编辑双语 Markdown 时不得替代此结构记录。

## 异常与限制

- 材料缺失、无法判断、来源冲突分别记录；不将三者混作运行失败。可以处理的部分先交付，`status=partial` 并列出未处理章节。
- 编码无法可靠解码时保留原文件，不用替换字符覆盖；混合 Markdown/LaTeX、公式、引用、中英日文本无法可靠分句时保持原样并标记人工复核。
- 目标文体不明时限制为硬错误；术语表冲突或一词多义时保留原文并请求确认。只有明确授权才翻译、压缩、重组或扩写。
- 超长或预算不足时按章节处理但共用全篇术语规范；`polished.md` 未处理部分保留原文，结果列 `processed_sections`、`unprocessed_sections` 和原因。
- 重复运行须核对源哈希；启发式分句不是完整 Markdown/TeX AST，保护标记不全等于语义守恒，审计通过不代表投稿或科学正确性保证。

合成示例见 `resources/example/`（全部标为 synthetic，不是正式案例答案）。运行 `python resources/selftest.py` 可执行含正向、负向的真实 CLI 自测。
