# M21 repair-enabled scaling study

## 设计

- N=8, 16, 32, 64；固定 4 stands；fleet=1/2 × nominal/stress；FIFO/REPAIR_FIFO。
- 每规模 10 seeds × 4 cells × 2 methods = 80 runs；总计 320。Seeds 1900001–1900010，仅用于 M21，与 M20 不重叠。
- λ=1.7（服务界乘子）；work cap=bound=λ；policy-known `nominal_bound` reservation。
- 实际成功 320，失败 0；全部七项审计通过：True。
- runtime_s 为仿真循环时间；wall_total_s 含场景构建与审计。每个 run 使用独立子进程，RSS 为仿真结束时的进程峰值工作集，不含后续审计分配。
- JH 使用 M20 的 JH_h6（6 小时评价域）；fallback = attempts−accepted，即拒绝 repair 并保留原已接受后缀。

## 每规模汇总（两方法、四 cells 合并）

| N | 成功 | runtime p50/p95 (s) | wall p50/p95 (s) | peak queue p50/p95 | peak dynamic p50/p95 | RSS p50/p95 (MB) | 完成数均值 | censored 均值 | JH 均值 | 接受率 | fallback率 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 80/80 | 27.696/40.930 | 39.171/58.752 | 20.5/27.0 | 2391.0/2574.0 | 80.5/83.2 | 6.91 | 1.09 | 179.00 | 95.24% | 4.76% |
| 16 | 80/80 | 29.544/46.134 | 41.327/61.209 | 23.5/27.0 | 2778.0/3529.0 | 81.6/86.4 | 6.71 | 9.29 | 237.41 | 94.43% | 5.57% |
| 32 | 80/80 | 30.454/44.987 | 46.393/62.831 | 35.5/40.1 | 2779.5/3495.0 | 82.3/86.2 | 6.79 | 25.21 | 265.48 | 94.03% | 5.97% |
| 64 | 80/80 | 30.511/45.076 | 42.973/59.722 | 67.0/69.0 | 2731.0/3494.3 | 83.0/86.8 | 6.71 | 57.29 | 280.10 | 94.24% | 5.76% |

## 分方法汇总

| N | 方法 | runtime p50/p95 (s) | peak dynamic p50 | RSS p50 (MB) | 完成数均值 | JH 均值 | accepted/attempts | 接受率 | fallback率 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | FIFO | 27.292/40.803 | 2351.0 | 79.6 | 6.25 | 191.25 | 0/0 | — | 0.00% |
| 8 | REPAIR_FIFO | 29.814/40.948 | 2438.0 | 81.1 | 7.58 | 166.75 | 3325/3491 | 95.24% | 4.76% |
| 16 | FIFO | 28.950/42.112 | 2514.0 | 80.1 | 5.97 | 243.77 | 0/0 | — | 0.00% |
| 16 | REPAIR_FIFO | 30.683/46.691 | 2887.0 | 83.2 | 7.45 | 231.05 | 3985/4220 | 94.43% | 5.57% |
| 32 | FIFO | 29.930/43.836 | 2495.5 | 81.0 | 6.10 | 268.25 | 0/0 | — | 0.00% |
| 32 | REPAIR_FIFO | 30.454/47.542 | 2885.0 | 83.5 | 7.47 | 262.71 | 3936/4186 | 94.03% | 5.97% |
| 64 | FIFO | 29.782/44.587 | 2495.5 | 81.6 | 6.08 | 281.39 | 0/0 | — | 0.00% |
| 64 | REPAIR_FIFO | 31.205/45.223 | 2883.0 | 83.9 | 7.35 | 278.81 | 3924/4164 | 94.24% | 5.76% |

## 四 cells × 两方法明细

| N | fleet | condition | 方法 | runtime p50/p95 (s) | peak queue p50 | peak dynamic p50 | RSS p50 (MB) | 完成数均值 | JH 均值 | 接受率 | fallback率 | 拒绝原因计数 |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 8 | 1 | nominal | FIFO | 19.132/20.145 | 15.0 | 2181.5 | 78.2 | 5.80 | 196.02 | — | 0.00% | `{}` |
| 8 | 1 | nominal | REPAIR_FIFO | 20.521/21.437 | 15.5 | 2342.0 | 79.7 | 7.80 | 161.05 | 97.49% | 2.51% | `{"no_earlier_start": 19, "no_suffix": 0, "no_unused_hold": 3}` |
| 8 | 1 | stress | FIFO | 19.364/20.789 | 15.0 | 2098.0 | 78.0 | 4.90 | 211.54 | — | 0.00% | `{}` |
| 8 | 1 | stress | REPAIR_FIFO | 20.261/21.470 | 16.0 | 2286.0 | 79.6 | 6.90 | 185.92 | 96.85% | 3.15% | `{"no_earlier_start": 24, "no_suffix": 0, "no_unused_hold": 3}` |
| 8 | 2 | nominal | FIFO | 38.489/40.210 | 25.5 | 2569.0 | 81.6 | 7.80 | 163.95 | — | 0.00% | `{}` |
| 8 | 2 | nominal | REPAIR_FIFO | 40.200/41.525 | 25.0 | 2564.0 | 82.8 | 8.00 | 141.27 | 94.32% | 5.68% | `{"no_earlier_start": 47, "no_suffix": 0, "no_unused_hold": 3}` |
| 8 | 2 | stress | FIFO | 38.477/41.662 | 25.5 | 2483.0 | 81.6 | 6.50 | 193.49 | — | 0.00% | `{}` |
| 8 | 2 | stress | REPAIR_FIFO | 39.497/40.912 | 25.5 | 2565.0 | 82.8 | 7.60 | 178.75 | 92.37% | 7.63% | `{"no_earlier_start": 64, "no_suffix": 0, "no_unused_hold": 3}` |
| 16 | 1 | nominal | FIFO | 19.310/21.095 | 19.5 | 2283.5 | 78.6 | 5.50 | 244.77 | — | 0.00% | `{}` |
| 16 | 1 | nominal | REPAIR_FIFO | 21.259/22.305 | 19.5 | 2815.0 | 81.5 | 7.70 | 227.90 | 97.17% | 2.83% | `{"no_earlier_start": 25, "no_suffix": 0, "no_unused_hold": 5}` |
| 16 | 1 | stress | FIFO | 19.402/20.484 | 18.0 | 2167.5 | 78.4 | 5.00 | 253.87 | — | 0.00% | `{}` |
| 16 | 1 | stress | REPAIR_FIFO | 21.273/21.981 | 18.0 | 2532.0 | 80.7 | 6.60 | 241.48 | 95.59% | 4.41% | `{"no_earlier_start": 37, "no_suffix": 0, "no_unused_hold": 5}` |
| 16 | 2 | nominal | FIFO | 41.353/42.337 | 26.0 | 3175.0 | 83.5 | 7.40 | 229.23 | — | 0.00% | `{}` |
| 16 | 2 | nominal | REPAIR_FIFO | 44.928/47.732 | 26.5 | 3504.0 | 86.2 | 8.50 | 217.16 | 93.43% | 6.57% | `{"no_earlier_start": 72, "no_suffix": 0, "no_unused_hold": 6}` |
| 16 | 2 | stress | FIFO | 39.069/42.327 | 25.0 | 2717.0 | 81.9 | 6.00 | 247.22 | — | 0.00% | `{}` |
| 16 | 2 | stress | REPAIR_FIFO | 42.700/45.876 | 26.0 | 3071.0 | 84.6 | 7.00 | 237.68 | 91.67% | 8.33% | `{"no_earlier_start": 80, "no_suffix": 0, "no_unused_hold": 5}` |
| 32 | 1 | nominal | FIFO | 19.974/21.153 | 34.0 | 2344.0 | 79.1 | 5.70 | 267.34 | — | 0.00% | `{}` |
| 32 | 1 | nominal | REPAIR_FIFO | 21.197/22.672 | 34.0 | 2798.0 | 82.1 | 7.60 | 260.01 | 96.68% | 3.32% | `{"no_earlier_start": 29, "no_suffix": 0, "no_unused_hold": 6}` |
| 32 | 1 | stress | FIFO | 19.372/20.522 | 34.0 | 2162.0 | 78.8 | 4.90 | 274.76 | — | 0.00% | `{}` |
| 32 | 1 | stress | REPAIR_FIFO | 20.965/21.780 | 34.0 | 2498.0 | 81.1 | 6.60 | 269.04 | 95.44% | 4.56% | `{"no_earlier_start": 38, "no_suffix": 0, "no_unused_hold": 5}` |
| 32 | 2 | nominal | FIFO | 42.006/44.453 | 37.0 | 3173.0 | 83.9 | 7.80 | 260.11 | — | 0.00% | `{}` |
| 32 | 2 | nominal | REPAIR_FIFO | 44.466/48.270 | 37.0 | 3487.0 | 86.2 | 8.60 | 254.78 | 91.78% | 8.22% | `{"no_earlier_start": 91, "no_suffix": 0, "no_unused_hold": 6}` |
| 32 | 2 | stress | FIFO | 41.023/43.732 | 36.5 | 2753.0 | 82.7 | 6.00 | 270.80 | — | 0.00% | `{}` |
| 32 | 2 | stress | REPAIR_FIFO | 43.005/43.945 | 36.5 | 2954.0 | 84.7 | 7.10 | 267.02 | 92.56% | 7.44% | `{"no_earlier_start": 70, "no_suffix": 0, "no_unused_hold": 5}` |
| 64 | 1 | nominal | FIFO | 19.446/21.324 | 66.0 | 2322.0 | 80.0 | 5.60 | 280.03 | — | 0.00% | `{}` |
| 64 | 1 | nominal | REPAIR_FIFO | 21.148/22.967 | 66.0 | 2745.5 | 82.6 | 7.40 | 276.81 | 96.43% | 3.57% | `{"no_earlier_start": 30, "no_suffix": 0, "no_unused_hold": 7}` |
| 64 | 1 | stress | FIFO | 19.141/19.991 | 66.0 | 2170.5 | 79.4 | 5.00 | 285.44 | — | 0.00% | `{}` |
| 64 | 1 | stress | REPAIR_FIFO | 21.507/22.924 | 66.0 | 2491.5 | 81.6 | 6.40 | 282.69 | 95.55% | 4.45% | `{"no_earlier_start": 35, "no_suffix": 0, "no_unused_hold": 7}` |
| 64 | 2 | nominal | FIFO | 41.970/44.854 | 68.5 | 3189.0 | 84.5 | 7.90 | 276.33 | — | 0.00% | `{}` |
| 64 | 2 | nominal | REPAIR_FIFO | 44.064/47.765 | 68.5 | 3478.0 | 86.8 | 8.70 | 273.70 | 93.23% | 6.77% | `{"no_earlier_start": 72, "no_suffix": 0, "no_unused_hold": 8}` |
| 64 | 2 | stress | FIFO | 40.643/43.791 | 68.0 | 2727.0 | 83.6 | 5.80 | 283.74 | — | 0.00% | `{}` |
| 64 | 2 | stress | REPAIR_FIFO | 43.143/44.606 | 68.0 | 2940.0 | 85.6 | 6.90 | 282.02 | 91.92% | 8.08% | `{"no_earlier_start": 74, "no_suffix": 0, "no_unused_hold": 7}` |

## 规模斜率

斜率定义为四个规模的 p50 对 log2(N) 的 OLS 系数；幂律 N^b 时约为 b，b>1 表示超线性。

| 范围 | runtime 斜率 | wall 斜率 | peak queue 斜率 | peak dynamic 斜率 | RSS 斜率 | JH 斜率 |
|---|---:|---:|---:|---:|---:|---:|
| 合并 | 0.936 | 1.647 | 15.150 | 102.150 | 0.805 | 31.645 |
| FIFO | 0.845 | 1.031 | 15.150 | 41.500 | 0.686 | 28.866 |
| REPAIR_FIFO | 0.395 | 1.082 | 15.150 | 133.300 | 0.846 | 35.589 |
| F1:nominal:FIFO | 0.160 | 1.057 | 16.750 | 48.200 | 0.597 | 27.054 |
| F1:nominal:REPAIR_FIFO | 0.182 | 0.730 | 16.600 | 119.350 | 0.906 | 38.615 |
| F1:stress:FIFO | -0.070 | -0.312 | 16.900 | 21.200 | 0.471 | 24.963 |
| F1:stress:REPAIR_FIFO | 0.343 | 0.028 | 16.600 | 58.250 | 0.650 | 31.492 |
| F2:nominal:FIFO | 1.110 | 1.653 | 14.000 | 185.800 | 0.896 | 36.191 |
| F2:nominal:REPAIR_FIFO | 1.113 | 1.836 | 14.100 | 272.500 | 1.190 | 43.688 |
| F2:stress:FIFO | 0.845 | 0.755 | 13.900 | 76.800 | 0.680 | 30.416 |
| F2:stress:REPAIR_FIFO | 1.124 | 1.523 | 13.800 | 100.800 | 0.821 | 33.956 |

合并 runtime 的 log2 规模斜率为 0.936。该斜率是描述性结果，不能直接视为渐近复杂度：固定 4 stands 与 6 小时评价域会使大 N 的未完成/截断任务增加，候选提案和动态区间数未必随 N 单调增长。

## 64-flight 可行性

- **64-flight construction is feasible for audited simulation; this does not imply full completion.**
- 成功 80/80；七项审计全部通过：True；所有 flight 均完成：False。
- 完成数 p50/p95=7.00/9.00，范围 5.00–10.00；censored 均值 57.29。
- JH_h6 均值 280.10 min；runtime p50/p95=30.511/45.076 s，最大 48.741 s。
- peak dynamic intervals 最大 3714.0；peak queue 最大 71.0；进程 RSS 峰值最大 88.0 MB。

## 失败记录

无失败。

## 文件与诊断说明

- 每个 raw 均含 body/resource/zone/record/reservation/geometry/finite 审计明细；rows 含七项审计布尔值、repair accepted/attempts、拒绝原因、completed/censored、JH、runtime_s 和低开销诊断。
- peak_queue_length 在每次入堆后更新；peak/final_dynamic_intervals 在每次区间插入后更新（当前索引不清理历史区间，因此常相等）。candidate_proposals 复用 M20 既有计数。
- Windows 无 resource 模块，RSS 使用 GetProcessMemoryInfo.PeakWorkingSetSize；POSIX 使用 resource.getrusage(RUSAGE_SELF).ru_maxrss。
- 诊断改动前后，8-flight 基线的 flights/tasks/vehicles/crews/assignments/events/reservations/final_state/physical_trajectories/kpis 逐字节一致；证据见 `diagnostics_validation_M21.json`。
- 汇总：`analysis_M21.json`、`scaling_M21.json`；逐 run：`results_M21/rows/`、`results_M21/raw/`；失败：`results_M21/failures/`。
