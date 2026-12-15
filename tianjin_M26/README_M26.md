# 天津滨海机场六日运行重建与配对仿真 — M26 复现包（Archive S1, compact）

本归档对应论文 M26 修订稿 §5.6、§6.10、Table 12、Fig. 14–17 与 Appendix G。它保存六日重建的冻结输入、模型输入、代码、逐运行行表/周转表、独立审计输出、M26 新增图件及其源数据，以及 λ 敏感性结果。**原始工作簿 `flights.xlsx` 不包含且不重分发**；12 个 `.json.gz` 原始导出单独放在 `Tianjin_Raw_Exports_M26.zip`（Archive S2）。

## 1. 证据边界（必须与论文一致）

- **观测/记录层**：2025 年 8 月 7–9 日与 10 月 6–8 日作者提供的航班运行记录（6 张有日期工作表，共 2,539 条航段：1,264 到港、1,275 离港；每日 404/428/428/428/423/428）；航段时刻仅作为**需求释放时刻**（北京时间，UTC+08:00）。无日期 423 行工作表与 10 月 7 日按航段标识/方向/端点/机型/释放时刻核对重复，故不另计（423 行口径由作者最终确认）；10 月 6 日 2 条方向与端点不一致记录保留原向并标记。另有公开 OSM 地图（2026-11-10T06:17:28Z 快照）、机场官网出发指南/航司目录（2026-12-07 访问）与 IEM ZBTJ METAR（每段 74 条，含 2 条窗口前）。
- **重建/建模层**：航空器周转配对、机位分配与邻位规则、虚拟 depot 与联络边、道路日历、车队/车组规模（187 台设备 + 187 车组）、服务时长抽样、研究目标时间、速度/能见度规则、11 项任务与 8 类设备、预约服务上界 λ=1.7（敏感性 1.5/1.9）均为规则化建模输入；道路与机位基于 **2026 年**公开地图重建并用于 2025 年需求窗口，机位图不是经运营方核定的机位图。
- **仿真层**：FIFO 与 REPAIR_FIFO 两臂共享同一需求、机位、天气、道路与同种子任务抽样；修复臂只在实际模拟服务完成事件后把原返程后缀前移。全部 12 次主运行（2 段 × 2 臂 × 3 配对种子）与 24 次 λ 敏感性运行（另加 λ=1.5、1.9 各 12 次）均通过独立日历审计。
- **不作运营验证**：本案例是规则重建 + 仿真压力测试，不声称真实天津机场运营验证、真实容量、现场绩效或安全认证。`data/reconstruction_audit.json` 记录 `operational_permissions_observed: false`、`layout_pose_status.historically_surveyed: false`、`capacity_certified: false`、`stop_pose_surveyed: false`。源工作簿使用/再分发许可及派生表公开许可仍**待作者确认**。

## 2. 需求与模型摘要

| 日期 | 到港 | 离港 | 航段 |
| --- | ---: | ---: | ---: |
| 2025-08-07 | 194 | 210 | 404 |
| 2025-08-08 | 218 | 210 | 428 |
| 2025-08-09 | 211 | 217 | 428 |
| 2025-10-06 | 214 | 214 | 428 |
| 2025-10-07 | 214 | 209 | 423 |
| 2025-10-08 | 213 | 215 | 428 |
| 合计 | 1,264 | 1,275 | 2,539 |

- 型号/45 min–6 h 先后关系重建 1,551 个建模周转：988 配对（969 same-source + 19 time-only；其中 3 个跨午夜）+ 276 仅到港 + 287 carry-in；8 月 767、10 月 784。
- 机位：57 个启用机位（47 近机位 + 10 远机位；T1 17、T2 30、remote_south 10），115/116 互斥，含宽体邻位限制与 6 类研究机型包络。**8 月段实际分配到 55 个机位，10 月段 56 个**；并非 57 个在两段全部使用。
- 航站楼偏好：856/2,539 条记录有可识别营销代码；共 295 个建模周转获得偏好（285 T2、10 T1，**全部位于 8 月段**），其中 254（86.1%）使用偏好机位，41 按有据的距离覆盖规则分配；其余 1,256 个周转无可识别承运人代码。
- METAR：每段 74 条（72 条窗口内，2 条窗口前）；能见度最低 8 月 1,500 m、10 月 3,500 m，均未低于 1,000 m，全部运行速度因子 1.0。

## 3. 主结果与 λ 敏感性

| 窗口 | 航段 | 建模周转 | 静态 FIFO 平均完成 | 修复平均完成 | Δ完成 | ΔJ_H（min/周转） | 修复尝试接受/尝试 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 月 7–9 日 | 1,260 | 767 | 685.7 | 702.7 | +17.0（16–18） | −36.88（−43.68 至 −25.29） | 22,002 / 23,545 |
| 10 月 6–8 日 | 1,279 | 784 | 704.3 | 722.7 | +18.3（15–20） | −44.34（−51.04 至 −37.39） | 22,411 / 24,053 |
| 合计 | 2,539 | 1,551 | 1,390.0 | 1,425.3 | — | — | 44,413 / 47,598（93.3%） |

- 合并完成率：89.62% → 91.90%。6 次修复运行的 3,185 次未接受尝试保留原落位；回收预约车时按每次运行 467.3（8 月）/475.9（10 月）车小时，6 次合计 **2,829.6 车小时**（Fig. 17）。**注意**：`results/summary.json` 的 `reclaimed_vehicle_s`（3,395,505 s）是两段 block 均值之和（943.2 车小时），**不是**六次运行总和；请以 `source_data_m26/Fig17_summary.json` 与 `source_data_m26/Fig17_reclaimed_by_task.csv` 的六次合计 2,829.59 车小时为准。回收车时是局部预约车辆时间，不是航班延误节省。
- 独立日历审计：12 次主运行共检查 3,870,110 个导出资源区间及 stand/task/repair 谓词，逐运行日志与 `results/audit/*.json` 保存。
- **M26 λ 敏感性**（`lambda_sensitivity/`，24 次运行全部通过审计；数据来自 `lambda_rows.csv` / `lambda_paired.csv` / `lambda_summary.json`）：
  - λ=1.5：8 月完成差均值 +11.667（10–15）、ΔJ_H −25.7992 min（−28.5685 至 −24.0553）；10 月 +9.667（9–10）、−25.9807 min（−29.6857 至 −20.3987）。
  - λ=1.9：8 月 +23.667（21–26）、−57.0130 min（−64.9316 至 −49.7604）；10 月 +20.667（19–22）、−57.0432 min（−58.6429 至 −55.8486）。
  - 全部 12 个配对方向一致（完成数增加、J_H 下降）；重复仅反映固定需求/机位/天气下任务时长随机性，不用于总体显著性推断。

## 4. 文件清单

- 根目录脚本：`calendar_engine.py`、`calendar_network.py`、`calendar_verify.py`、`run_reconstruction.py`、`summarize_reconstruction.py`、`prepare_reconstruction.py`、`get_public_sources.py`、`terminal_rules.json`（与冻结 M25 原件一致）。
- `data/`：`historical_stands.csv`、`movements.csv`、`turns.csv`、`stand_svg_hints.csv`、`reconstruction_audit.json`、`航司机位分配规则.csv`、4 个 OSM T1 历史元数据 XML。
- `model_inputs/`：`MODEL_PROVENANCE.md`、`service_spec.json`、`stands_v2.json`、`tsn_metric.geojson`。
- `public_sources/`：固定公开来源文本、METAR CSV、`weather_blocks.json`、`manifest.json`（含 URL/哈希；`aip_reference_mirror.txt` 仅作来源记录，不作为航图或几何依据）。
- `results/`：`summary.json`、`paired.csv`、`block_summary.csv`、`daily.csv`、`rows/`（12 JSON）、`turns/`（12 CSV）、`audit/`（12 JSON）。
- `figures_m26/`：Fig. 14–17 的 PDF/SVG/PNG 1200 dpi/TIFF 2400 dpi LZW。
- `source_data_m26/`：Fig. 14–17 的 9 个源数据文件与 `Fig17_summary.json`。
- `lambda_sensitivity/`：λ=1.5/1.9 的 24 行结果、12 个配对差与汇总。
- `scripts_m26/`：`make_tianjin_simulation_figures.py` 与 `run_tianjin_lambda_sensitivity.py`（按 M26 工作区原样保存；脚本中 `M25` 路径常量指向冻结的 M25 目录，归档内复跑时请把该常量改为本归档根目录）。
- `MANIFEST_SHA256.csv`：本归档除自身外全部成员的大小与 SHA-256。

## 5. 复现命令

环境：Python 3.12；核心仿真仅用标准库；`summarize_reconstruction.py` 与 M26 图件脚本需 numpy、matplotlib。原始导出 JSON.gz 位于 Archive S2，解压到 `results/raw/` 后可重算图 17 的尝试次数；不解压也可用本归档中已保存的 `rows/`、`turns/`、`audit/` 与 `source_data_m26/` 复核全部论文数值。

```powershell
python -B -X utf8 run_reconstruction.py --jobs 4 --replicates 3
python -B -X utf8 summarize_reconstruction.py
```

- 上述命令在归档根目录运行即可重跑 12 次主配对并重建 `results/` 汇总；`prepare_reconstruction.py` 依赖本归档之外的上游 M24 已审计表，因此无需运行。
- λ 敏感性脚本 `scripts_m26/run_tianjin_lambda_sensitivity.py` 与图件脚本 `scripts_m26/make_tianjin_simulation_figures.py` 原样保存；在归档内运行前需将脚本顶部指向 M25 的路径常量改成本归档根目录（λ 脚本输出 24 次新运行，耗时较长）。所有论文数值亦可在不重跑仿真的情况下由归档内已保存的 rows/turns/audit/source_data 直接核对。
