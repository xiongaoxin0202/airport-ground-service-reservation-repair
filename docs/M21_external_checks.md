# M21 外部核验记录

核验日期：2026-11-25。对象：`Manuscript_M21_SIMPAT_Template.docx` / `.pdf` 及 41 条参考文献。本记录为作者核验材料，不用于期刊上传。

## 1. 天津机场附件性质

**结论：不能认定为真实机场运营校准数据。**

- `天津机场网络.svg` 是 Matplotlib v3.10.7 生成的公开地图网络示意图，元数据日期为 2026-04-19；含 318 个机位标签、161 个唯一机位标签及重复标注。它描述道路、滑行道、跑道和机位布局，不含航班、资源、服务事件或运营结果。
- `flights.xlsx` 含 7 个工作表。`flights` 表有 423 行，编号为 F001–F423，`earliest_start_s` 与 `planned_start_s` 全部相等；延误成本恒为 0.35 CNY/s，连接/断开时间恒为 180/120 s。日期分表覆盖 2025-08-07、08-08、08-09、10-06、10-08；部分表含真实格式航班号，但工作簿没有来源系统、提取时间、机场授权、事件字典或审计轨迹。
- 工作簿由 WPS 创建/修改，无批注、外部链接、数据连接、自定义 XML 或 VBA。项目 README 明确说明现有路线为“公开数据 + 合成案例”，不能写成天津机场实际延误下降或容量提升。

因此，这两个文件至多是未经认证的场景/布局输入，不能替代真实机场运营观测。论文附录 L 已明确写入这一边界，未将其用于校准或性能结论。

## 2. 逐条外部书目认证

最终状态：**38 Verified，3 Check suggested，0 Needs fix**。原有 8 处书目错误已修正；[16]、[36]、[41] 因在线出版状态或外部页面访问限制保留核对建议。

| # | 最终状态 | 原问题 / 处理 | 权威来源 |
|---|---|---|---|
| 1 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.cor.2015.12.010) |
| 2 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1111%2Fitor.13104) |
| 3 | Verified | 在线 2022、印刷 2023；现引 2023 正确 | [Crossref](https://api.crossref.org/works/10.1007%2Fs10479-022-04547-0) |
| 4 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1109%2Ftkde.2023.3249799) |
| 5 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.tre.2025.104341) |
| 6 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.cie.2024.110182) |
| 7 | Verified | `W. Gao,. Feng` 改为 `W. Gao, R. Feng` | [Crossref](https://api.crossref.org/works/10.1016%2Fj.asoc.2024.112555) |
| 8 | Verified | 印刷年 2026；2025 为在线年 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.jairtraman.2025.102915) |
| 9 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.jairtraman.2025.102855) |
| 10 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1609%2Faiide.v1i1.18726) |
| 11 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1109%2Ficra.2011.5980306) |
| 12 | Verified | 刊名删除 `and Interactive Digital Entertainment` | [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/4758) |
| 13 | Verified | DOI 改为 `10.1609/aiide.v19i1.27532` | [AAAI](https://ojs.aaai.org/index.php/AIIDE/article/view/27532) |
| 14 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.aei.2024.102523) |
| 15 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1287%2Ftrsc.1030.0046) |
| 16 | Check suggested | Crossref 显示 2024-12-20 在线出版，尚无卷期页；OpenAlex 的 2022 为 SSRN 预印本。保留在线出版表述 | [Crossref](https://api.crossref.org/works/10.1287%2Ftrsc.2024.0644) / [OpenAlex](https://api.openalex.org/works/W4405807275) |
| 17 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.ejor.2006.10.061) |
| 18 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.cor.2021.105372) |
| 19 | Verified | 期号 1 由 AAAI 确认 | [AAAI](https://ojs.aaai.org/index.php/ICAPS/article/view/13796) |
| 20 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.aei.2022.101723) |
| 21 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1038%2Fs41598-024-66350-0) |
| 22 | Verified | DOI 改为 `10.1155/int/7458758` | [Crossref](https://api.crossref.org/works/10.1155%2Fint%2F7458758) |
| 23 | Verified | arXiv v1，2026-10-19 | [arXiv](https://arxiv.org/abs/2610.26270) |
| 24 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.simpat.2026.103296) |
| 25 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.simpat.2026.103300) |
| 26 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.simpat.2026.103284) |
| 27 | Verified | 印刷年 2013；平台上线 2017 不影响卷期 | [Crossref](https://api.crossref.org/works/10.1057%2Fjos.2012.20) |
| 28 | Verified | 官网对应 `AC_A320_01-Jul-2026` | [Airbus](https://www.aircraft.airbus.com/en/customer-care/fleet-wide-care/airport-operations-and-aircraft-characteristics/aircraft-characteristics) |
| 29 | Verified | 改为 [dataset]，补 Overpass 时间戳、下载时间、查询 SHA256 和 ODbL 链接 | [OSM](https://www.openstreetmap.org/copyright) / [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| 30 | Verified | commit 存在，含 A320 与 Services 模型 | [GitHub commit](https://github.com/legoboyvdlp/A320-family/commit/fec1ecba767c8fffd145337b27012e89c01e3ade) |
| 31 | Verified | 改为两个精确 Debian 源文件链接；HEAD 均 200，且与归档文件字节数一致 | [Cobus](https://sources.debian.org/src/flightgear-data/1%3A2020.3.16%2Bdfsg-1/Scenery/Models/Airport/Vehicle/Cobus_3000.ac/) / [FollowMe](https://sources.debian.org/src/flightgear-data/1%3A2020.3.16%2Bdfsg-1/Scenery/Models/Airport/Vehicle/EDDT-FollowMe.ac/) |
| 32 | Verified | commit 存在，含 `AI/Aircraft` 模型 | [GitHub commit](https://github.com/FGDATA/fgdata/commit/e41d83b90f80b88b28a2027aa9caa6e02ae0d64a) |
| 33 | Verified | 无 | [MDPI](https://www.mdpi.com/2226-4310/9/5/273) / [Crossref](https://api.crossref.org/works/10.3390%2Faerospace9050273) |
| 34 | Verified | 无 | [Crossref](https://api.crossref.org/works/10.1016%2Fj.ifacol.2018.08.474) |
| 35 | Verified | Chapter 34、Revision 02、2023-09-01、§11.3 均一致 | [NCAA PDF](https://ncaa.gov.ng/media/bwxfpa0d/chapter-34-ground-operations-procedure_amended_01092023.pdf) |
| 36 | Check suggested | EASA 页面 HTTP 200 但正文受 Client Challenge 限制；EUR-Lex 确认 GH.OPS.305 | [EASA](https://www.easa.europa.eu/en/document-library/easy-access-rules/online-publications/easy-access-rules-ground-handling) / [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32025R0020) |
| 37 | Verified | 标准号、发布日、实施日一致 | [CAAC PDF](https://www.caac.gov.cn/XXGK/XXGK/BZGF/HYBZ/202411/P020241111523302486219.pdf) |
| 38 | Verified | `stable` 改为版本固定链接 `/en/2.1.2/` | [Shapely 2.1.2](https://shapely.readthedocs.io/en/2.1.2/) |
| 39 | Verified | 无 | [DOI](https://doi.org/10.1214/aos/1176344552) / [Crossref](https://api.crossref.org/works/10.1214%2Faos%2F1176344552) |
| 40 | Verified | 第五版作者改为 `A.M. Law`，删除 `W.D. Kelton` | [McGraw Hill](https://www.mheducation.com/highered/product/simulation-modeling-and-analysis-law.html) |
| 41 | Check suggested | JSTOR 正文访问受限；题名、作者、卷期、页码由多个独立来源一致确认 | [JSTOR](https://www.jstor.org/stable/4615733) |

## 3. 外部查重服务状态

- 本会话未连接 Turnitin、iThenticate 或期刊机构查重账号；MCP 中没有可用查重工具，External Browser Connector 亦未连接。
- 因此**未执行服务端外部查重，不提供重复率百分比，也不声称通过 Turnitin/iThenticate**。
- 已执行的外部精确检索：完整题名 `"Completion-triggered repair of airport ground-service reservations"`（2026-11-26 复核）与摘要首句 `"Reserving only service time can miss conflicts during equipment withdrawal and return"`，未找到相关精确匹配页面。
- 本地版本重叠检查（8-gram，主文，不含参考文献）：M21 对 M20 的 8-gram 包含率 82.96%，对 M19 39.80%，对 M18 39.40%。这是同一论文修订链的预期版本重叠，不是抄袭率。M21 主文未发现重复的完整句子（长度 ≥8 词）。

## 4. 使用限制

逐条书目认证不等同于全文相似性认证；网页精确检索不等同于 Turnitin 数据库覆盖。若期刊或单位要求正式查重报告，需在连接机构账号后上传最终 DOCX/PDF，并以服务端报告为准。
