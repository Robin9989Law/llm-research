---
name: paper-writing-and-polishing
description: >-
  仅在进入正式论文（.tex）撰写、学术润色或投稿打包阶段启用。涵盖章节重构、中译英六要素重排、Results 八类瘦身、弱结果防粉饰、去 AI 味、数据代码可用性声明、LaTeX 排版排错及一致性审计。
---

# 论文撰写、润色与投稿打包指南

服务于实验已收敛、准备撰写或定稿正式英文论文的阶段，核心是把已有事实写清、写准、写紧凑，守住科研诚实与投稿合规红线。按任务按需读取 [section_and_tone.md](./references/section_and_tone.md)（写作/重构/中译英/Results 瘦身/去 AI 味）或 [submission_and_layout.md](./references/submission_and_layout.md)（投稿清单/数据声明/LaTeX 排错/体检）。

## 场景 1：开写前阶段闸、科学红线与大纲锁定

- [ ] **阶段激活硬开关（Stage Gate）**：**仅在正式进入论文（`.tex`）撰写、英文学术润色或首次投稿打包时启用**；日常选题、编码与排错阶段严格遵守 `rules/AGENTS.md`（全程简体中文大白话，禁堆学术黑话或提前加载本技能）。
- [ ] **严禁弱结果偷写成 `comparable`**：实验结果弱于基线时，未预注册双单侧等效性检验（TOST）或非劣效边界（non-inferiority margin），严禁粉饰为 `"comparable"`，须如实写差距与置信区间。
- [ ] **严禁拔高主张或编造事实**：相关性不写成因果，探索结果不冒充主结论，严禁编造数字、DOI、登录号、统计量或参考文献。
- [ ] **尊重目标会刊规格与拼写统一**：不套单一期刊死板字数锁，按目标 ML/LLM 顶会或期刊（NeurIPS/ICML/ICLR/ACL/EMNLP/Nature Machine Intelligence/Nature）页数、字数与双盲匿名要求执行，全稿保持英式或美式拼写统一。
- [ ] **正文六段式体裁与纯段落规范**：除目标刊物另有硬性模板要求外，正文固定为六段式——`1. Introduction`（纯段落，**严禁编号列表与项目符号** `bullet points / itemize`）、`2. Related works`（段落式批判评述）、`3. Methodology`（理论推导＋实验设置，尽量段落格式）、`4. Experiment results`（**严格三七开分析法**：30% 关键定量数据完整句在前＋70% 机制因果归因与边界在后，尽量段落格式）、`5. Discussion`（扩展讨论，段落格式）、`6. Conclusion`（总结＋五步 Limitations＋Future works，段落格式 -> `./references/section_and_tone.md` §1.3）。
- [ ] **全篇约 `5` 张图与 `Fig. 1` 全文机制图**：全篇配图默认控制在**约 `5` 张图**（单图一结论），其中**第 `1` 张图（`Fig. 1`）固定为全文机制图**（总览全篇核心问题、闭环机制与对照主线）。
- [ ] **先大纲过审，再逐块写、逐块评**：主控先整理大纲、核心论点与锁定数据/图表索引交独立盲审确认主张边界（`EXACT` / `NARROWER`）；过审后逐小节起草、跑 `audit_paper.py` 自检，并按 `rules/AGENTS.md` 对大纲及每块交付物新派 `1` 个全新零先验只读 `invoke_subagent` 盲审收敛后再写下一块。
- [ ] **锁定主线论证与术语台账（Terminology Ledger）**：先写清 `In [问题/系统], we show [核心推进] using [方法], supported by [实证证据], with [适用边界]`（写不出则先补论证缺口）；抽取方法/模型/数据集/指标/符号锁定唯一标准写法，**术语一致性高于修辞变化**。
- [ ] **缺失信息双占位门禁**：缺实验/基线/统计/边界写 `[Evidence needed: 具体缺失项]`；缺作者/基金/伦理/DOI/仓库链接写 `[AUTHOR_INPUT_NEEDED: 具体缺失项]` 并汇总交付清单。

## 场景 2：分节中译英、六步重构与 Results 瘦身

严格按宏观到微观**六步**“由骨到肉”推进，先修骨架再磨词句（细则 -> `./references/section_and_tone.md`）：

- [ ] **1. 读者五问顺序**：核对推进顺序为 `相关性 → 新颖性 → 可信度 → 可复用性 → 意义与边界`。
- [ ] **2. 章节职责与沙漏结构**：`Introduction` 从背景收窄至缺口；`Results` 只报观察与定量支持（不写长篇讨论）；`Discussion` 从发现外扩至定位与边界。
- [ ] **3. 证据落位与 8 类 Results 瘦身**：正文只留最短充分证据链，其余分流至图注、Methods 或附录；**凡改变核心结论方向、幅度或范围的限制/失败案例（`qualification` / `edge_case`），严禁借瘦身藏进附录**。
- [ ] **4. 主张–证据–边界与中译英六要素重排**：核心陈述配齐 `claim + evidence + boundary`；中文笔记拆出**主张、证据、条件、对比、推论、局限**六要素按英文段落职责重排，不逐字硬译。
- [ ] **5. 术语、数值与情态动词校准**：对照术语台账与真实数据校准动词强度（`shows/demonstrates` 须直接验证；`suggests/indicates` 用于间接支持；`may/could` 用于合理推测），严打无依据极限词。
- [ ] **6. 词句精简与局部靶向修改**：清扫空洞 AI 套话，控制单句核心命题数量、清理破折号滥用与冗长尾句；收到修改意见只改靶向段落，新增回复解释须先压缩或替换同段重复旧句防膨胀漂移。

## 场景 3：数据声明、LaTeX 排错、自动化体检与交付

- [ ] **数据/代码可用性声明禁空头承诺**：按目标会刊核对匿名脱敏、Cover Letter、声明项、审稿人冲突及 10 行 ML/LLM 可用性清单；严禁空写 `"available upon request"`（除非法律/隐私协议限制并列明审批路径与元数据），严禁带入商业推广链接（-> `./references/submission_and_layout.md`）。
- [ ] **LaTeX 排版诊断**：遇浮动体松散、标题孤立、`Float too large` 或 `Overfull \vbox`，坚持**编译 → 看日志 → 渲染核对**；宽扁图回源头调比例，不硬旋横版。
- [ ] **定稿前跑通 `audit_paper.py` 全部体检**：调用 `skills/experiment-redline-audit/scripts/audit_paper.py` 输出紧凑 JSON——`consistency-sweep`（尾零精度/单位/缩写）、`tex-sync`（JSON 生成宏，拦旧数字与 `TODO/pending/TBD`）、`bib-check`（含 `--verify-doi`）、`claim-hygiene`（探索期防火墙与模糊词），有图表时加跑 `svg-layout-check`、`pdf-text-check`、`fig-lint`。
- [ ] **按标准格式交付并标注就绪状态**：英文稿先给可用新版正文（带占位符），再附简短中文修改说明；Results 瘦身或投稿打包后附紧凑**结果去向记录**或**投稿就绪状态（`ready` / `ready_with_author_checks` / `blocked`）**与待作者确认清单。
