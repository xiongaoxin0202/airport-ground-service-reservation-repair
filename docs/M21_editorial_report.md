# M21 全文逐句润色与编辑核验报告

日期：2026-11-27

## 1. 润色范围与原则

本轮对主稿正文、摘要、讨论、结论、声明和 Appendices A–J 进行了逐句编辑审阅。润色以专业 SCI 期刊编辑、方法论审稿人和领域研究者视角为基准，重点检查学术英语、段落逻辑、术语一致性、证据强度、图表题注、公式叙述和复现边界。

润色遵循以下原则：

- 不改变研究问题、实验设计、数值证据或结论边界。
- 不将合成仿真结果表述为真实机场运营结论。
- 不夸大统计显著性、可移植性、计算扩展性或安全认证。
- 保留 8 个独立桌面 MathType 公式、14 幅图、16 张表和 41 条参考文献。
- 所有补充内容继续并入主稿，不提供独立 Supplementary 文件。

## 2. 语言与结构指标

| 指标 | 润色前 | 润色后 |
|---|---:|---:|
| 主稿正文词数 | 8,622 | 9,019 |
| 附录词数 | 3,411 | 1,173 |
| 主稿超过 30 词的句子 | 9 | 0 |
| 附录超过 30 词的句子 | 8 | 0 |
| 主稿最长句子 | 61 词 | 30 词 |
| 附录最长句子 | 42 词 | 30 词 |
| 重复完整句子 | 0 | 0 |
| 模板化禁用短语 | 0 | 0 |

正文和附录的所有完整句子均不超过 30 词。摘要、结果和结论中的因果表述已与 \(J_H\) 的 completed-flight 与 censoring 分解保持一致。

## 3. 科学表述修订

本轮除语言润色外，还修正了以下经证据核对的问题：

1. **细胞层异质性**：四个 operating cells 中，三个为 20/20 个 seed-level 对比支持 repair；two-vehicle stress cell 为 19/20。主稿不再表述为四个 cell 全部 20/20。
2. **Boundary study 推断**：\(\lambda=1.0\) 的区间包含零，因此该水平为 inconclusive；其余三个水平的区间排除零。
3. **Legacy raw audit 范围**：保留 recorded body-audit 状态，不声称本轮重新运行全部 legacy body audit。
4. **Policy-known bound**：整数秒 realized-work cap 与 published reservation 均为 \(\lceil\lambda N_i\rceil\)，不再将未取整表达式 \(\lambda N\) 写成实现值。
5. **Recovered vehicle-hours 分母**：3.9341 vehicle-hours 是每个 repaired-FIFO scenario 的平均值，不是全部 160 个 static/repaired records 的平均值。
6. **Distance per completion 口径**：主稿、Table 5 与 Fig. 7 统一为 mean total distance / mean completions，即 8.92 与 7.69 km。
7. **Boundary interval 末位**：\(\lambda=1.7\) 的上界由 −7.92 修正为 −7.91 min。
8. **Fig. 2 时间基准**：图中时间均相对于 accepted service start，使用 319 s 与 345 s，不再混用绝对时间 852 s 与 878 s。
9. **Compiler speedup**：删除陈旧的 13.739 倍端到端加速表述，只保留单次 integration run 的测量边界。
10. **M19/M20/M21 标签**：区分 current M21、corrected M20 quality runs 与 legacy provenance，避免把里程碑编号当作研究测量。
11. **术语与首次定义**：补充 EDD、GPU、GSE、\(r_f\)、bootstrap with replacement 等定义，统一 withdrawal-and-return suffix、export recheck 和 nominal-longest-path release key。
12. **图表与附录**：统一面板编号、Configuration B 案例大小写和附录交叉引用；删除与正文重复的 \(J_H\) 分解段落，并将附录表压缩为 S1–S5。

## 4. 最终文件核验

- 主稿：22 页，192 × 262 mm，8.5 pt Times New Roman，单倍行距，单栏。
- 对象：13 幅主图、1 幅附录图、11 张主表、5 张附录表。
- 公式：8 个独立公式均为非空、互不相同的桌面 MathType OLE 对象；8 个不同 WMF 预览；0 原生 OMML；0 占位符。
- 数学排版：简单变量使用 Times New Roman 真斜体与 Word 真上下标；表内段前/段后间距均为 0。
- PDF：22 页，0 个越界文本 span；DOCX/PDF 唯一 token 覆盖率 1.0。
- Word 重存：22 页，0 个越界文本 span，8 个 MathType 对象保留；文本覆盖率 0.98566。
- 投稿包自动核验：55/55 通过。
- 干净解压可移植核验：54/54 通过。
- 复现档案：3,007 个成员，CRC、SHA-256 和逐成员清单通过。
- 参考文献：41 条编号连续且全部被引用；References 内容在润色前后保持一致。

## 5. 残余边界

- 未连接 Turnitin/iThenticate，因此不提供外部重复率百分比。
- 天津机场 SVG/XLSX 缺少运营来源系统和授权审计，不作为真实机场校准数据。
- 研究结论仍限于声明的小规模合成 workload、共享 seed、平面/采样几何和单主机计算测量。
- 作者仍需确认 ORCID、CRediT、竞争利益、基金号、全体作者批准、独家投稿声明和公共仓库 DOI。
- 本报告不代表期刊录用保证；最终录用仍取决于同行评审和期刊编辑决定。

## 6. 2026-11-26 标题与图件再审

- 题名优化为 **Completion-triggered repair of airport ground-service reservations**，直接点明 observed-completion trigger 与 repair object。精确题名网页检索未发现相关匹配。
- Fig. 1 最终改为“研究框架—机制—验证—证据链”总览图，不再重复 Fig. 2 的记录事件和 Fig. 3 的空间场景。
- Fig. 5a 的数值标注移至误差棒上方，避免与 −25.4 和 −33.4 min 重叠。
- Fig. 6 增大右侧留白并移动 retained/nominal 标注，端点数值不再压线和越界。
- Fig. 8c 的静态与修复终点标注分别上移和下移，保持灰色在上、蓝色在下且互不遮挡。
- Fig. 9a 的 15.55 与 4.06 标注移至面板内部，避免被 panel (b) 的纵轴标题遮挡。
- 附录 compiler 图重编号为 Fig. S1，删除覆盖 Scalar 柱的 hash 说明，并分离两组 speed-ratio 标签。
- 修订后的图件仍保留 PDF/SVG 矢量、1200 dpi RGB PNG 和 2400 dpi RGB TIFF。

## 7. 2026-11-26 全文严谨化

- 删除引言中的三处修辞问句，改为三个明确的研究目标。
- 将 `may`、`might`、`could`、`inconclusive`、`uncertain`、`suggest` 等含糊或认识论不确定措辞全部替换为精确的条件、区间或范围声明。
- 将“未证明”类笼统否定改为具体的 claim scope，例如固定horizon指标、局部命题、实现一致性与运营安全验证的边界。
- 保留必要的科学不确定性：置信区间包含零、p 值、枚举下界、非劣效 margin、模型外推限制和真实机场校准缺失均以精确数字或明确范围表述。
- 新增自动门禁：正文和附录问号数必须为 0，禁用含糊情态词，所有数值 token、引用、公式和对象计数必须保持。
- 最终主稿 22 页；DOCX/PDF 问号数均为 0，文本覆盖率 1.0；投稿包核验 55/55，干净解压核验 54/54，Word 重存 22 页。

## 8. 2026-11-27 附录压缩与图件终审

- 附录由 3,314 词压缩至 1,173 词，删除 8 张重复或非必要表格、1 幅未引用图件、Algorithm S1 和 hash 显示公式。
- 附录由 A–L 压缩为 A–J；附录表由 13 张减为 5 张，附录图由 2 幅减为 1 幅。
- 主稿总页数由 27 页降至 22 页，正文内容、13 幅主图、11 张主表和 41 条参考文献保持不变。
- 8 个独立 MathType 公式全部保留；被删除的 hash 公式改为 Appendix H 中的文字定义。
- 图件包由 64 个文件降至 60 个文件；所有栅格图仍为 1200 dpi RGB PNG 和 2400 dpi RGB TIFF，PDF/SVG 矢量保留。
