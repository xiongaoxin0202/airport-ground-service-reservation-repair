Table 1. Research-gap matrix for the closest methodological precedents.

| Approach | Reservation object | Information trigger | Decisions revised | Other commitments | Checkable output |
|---|---|---|---|---|---|
| Service-interval reservation | Service time only | Dispatch/update | Activity timing | No explicit fixation rule | Schedule |
| Reactive project repair [17, 18] | Activity buffers and baseline | New duration information | Remaining activity schedule | Partial baseline protection | Repaired schedule |
| MAPF-POST [19] | Agent path timing | Execution variation | Path timing | Other paths coordinated | Feasible paths |
| Present suffix repair | Complete physical trip, including withdrawal and return | Observed service completion | Only the original unexecuted suffix translation | Executed prefix and every other accepted commitment fixed | Repair event record plus separately implemented export recheck |

Table 2. Model configurations and the evidence each can support.

| Aspect | Configuration A | Configuration B |
|---|---|---|
| Aircraft representation | Stationary source hull at stand | Moving source mesh and curved poses |
| Vehicle allocation | Shared category fleets | Finite local equipment units |
| Duration information | Realized work observed only at completion | Sampled durations fixed before offline planning |
| Evidence role | Causal repair-policy evidence | Technical execution and compiler verification in Appendices C and H |
| Motion authority | Complete equipment-trip reservations | Equipment trips, aircraft motion and runway occupancy leases |
| Statistical units | Twenty main seed bundles; separate sensitivity studies | Descriptive cases and repeated local compiler measurements |

Table 3. Common inputs and frozen comparison design for Configuration A.

| Input | Value | Interpretation |
|---|---|---|
| Flights and stands | 8 and 4 | Finite repeated stand demand |
| GSE and crews | 8 or 16 each | One or two per category; one crew per vehicle |
| Arrival window | 900 or 450 s | Nominal or stress |
| Travel factor | 1.00 or 0.65 | Nominal or stress |
| Horizon | 21,600 s | Fixed six-hour endpoint |
| Body margin | 0.75 m | Common engineering clearance |
| Retained work cap and bound | 1.7 times nominal | Same policy-known multiplier |
| Task and flight log sigma | 0.20 and 0.12 | Positively correlated work |
| Pre-dispatch unavailability | 0.08 per vehicle | Accepted trips are not interrupted |
| Main seed bundles | 20 | Four related factor cells each |
| Main executions | 800 | Twenty bundles times four cells times ten methods |

Table 4. Compared decision mechanisms. All methods share complete-body admission rules.

| Method family | Dispatch decision | Accepted-trip revision | Comparison role |
|---|---|---|---|
| Static FIFO | First base-proposal timestamp | Original bounded return retained | Primary baseline |
| EDD, critical slack, nearest | Deadline, nominal critical-path slack or distance | Same fixed complete-trip reservation | Three secondary baselines |
| Portfolio, random, beam widths 1, 4, 8 | Bounded ready-set forecasts | Same fixed complete-trip reservation | Five secondary baselines |
| Repaired FIFO | Same FIFO ordering rule | Original suffix re-admitted after observed completion | Repair-enabled dynamic policy |

Table 5. Retained main-study outcomes over twenty seed bundles. Intervals resample seed means, not executions. The km/completed column is mean distance divided by mean completions.

| Method | Mean J_H (min), 95% CI | Completed | Equal-cell mean of scenario-specific completed-flight means (min), 95% CI | Distance (km) | km/completed | Censored |
|---|---|---|---|---|---|---|
| Static FIFO | 192.10 [190.04, 194.06] | 6.1875 | 161.93 [158.96, 165.05] | 55.18 | 8.92 | 1.8125 |
| EDD | 195.69 [193.75, 197.65] | 6.1250 | 165.49 [163.87, 167.26] | 53.61 | 8.75 | 1.8750 |
| Critical slack | 211.76 [210.02, 213.40] | 5.4625 | 173.71 [169.77, 177.78] | 52.56 | 9.62 | 2.5375 |
| Nearest | 198.15 [196.20, 200.39] | 6.2750 | 173.11 [170.63, 175.77] | 52.00 | 8.29 | 1.7250 |
| Portfolio | 200.34 [197.99, 202.55] | 6.0875 | 171.79 [168.72, 174.67] | 53.96 | 8.86 | 1.9125 |
| Random insertion | 198.59 [196.84, 200.36] | 6.1875 | 171.37 [169.57, 173.18] | 54.21 | 8.76 | 1.8125 |
| Beam width 4 | 198.46 [196.91, 199.93] | 6.1000 | 169.52 [167.93, 171.10] | 54.29 | 8.90 | 1.9000 |
| Beam width 1 | 198.69 [196.98, 200.46] | 6.0500 | 168.66 [166.63, 170.64] | 54.32 | 8.98 | 1.9500 |
| Beam width 8 | 198.54 [197.00, 199.99] | 6.1000 | 169.60 [168.00, 171.19] | 54.28 | 8.90 | 1.9000 |
| Repaired FIFO | 166.67 [164.77, 168.53] | 7.5000 | 158.30 [155.55, 161.03] | 57.69 | 7.69 | 0.5000 |

Table 6. Primary contrast and fixed-input horizon continuation. Differences are repaired minus static.

| Horizon / outcome | Static mean | Repaired mean | Difference [95% CI] | Same-sign seeds |
|---|---|---|---|---|
| 3 h, J_H | 106.55 | 101.19 | -5.37 [-6.04, -4.72] | 20/20 lower |
| 4 h, J_H | 144.44 | 135.06 | -9.37 [-10.32, -8.43] | 20/20 lower |
| 6 h, J_H | 192.10 | 166.67 | -25.43 [-27.61, -23.30] | 20/20 lower |
| 8 h fixed-input continuation, J_H | 201.43 | 168.03 | -33.40 [-36.11, -30.60] | 20/20 lower |
| 3 h, completed flights | 2.1250 | 2.6750 | +0.5500 [+0.3875, +0.7125] | 18/20 higher; 2 tied |
| 4 h, completed flights | 3.5000 | 4.2625 | +0.7625 [+0.6375, +0.8875] | 20/20 higher; 0 tied |
| 6 h, completed flights | 6.1875 | 7.5000 | +1.3125 [+1.1500, +1.5000] | 20/20 higher; 0 tied |
| 8 h fixed-input continuation, completed flights | 7.9875 | 8.0000 | +0.0125 [+0.0000, +0.0375] | 1/20 higher; 19 tied |
| 3 h, completed-flight mean delay | 88.85 | 77.81 | -11.03 [-13.16, -9.03] | 20/20 lower |
| 4 h, completed-flight mean delay | 108.75 | 102.60 | -6.15 [-9.00, -3.27] | 16/20 lower |
| 6 h, completed-flight mean delay | 161.93 | 158.30 | -3.63 [-7.11, +0.02] | 14/20 lower |
| 8 h fixed-input continuation, completed-flight mean delay | 201.43 | 168.03 | -33.09 [-35.77, -30.36] | 20/20 lower |

Table 7. Policy-known bound study. The integer-second work cap equals the published policy-known bound; no realized-work upper envelope is used.

| λ | Static J_H | Repaired J_H | ΔJ_H [95% CI] | Static completed | Repaired completed | Δ completed [95% CI] |
|---|---|---|---|---|---|---|
| 1.0 | 162.48 | 160.35 | -2.13 [-3.40, -0.89] | 7.6625 | 7.7500 | +0.0875 [-0.0125, +0.1875] |
| 1.1 | 167.41 | 163.41 | -4.00 [-5.78, -2.35] | 7.5625 | 7.6250 | +0.0625 [-0.0375, +0.1625] |
| 1.2 | 171.09 | 163.39 | -7.70 [-10.13, -5.52] | 7.4125 | 7.7250 | +0.3125 [+0.2125, +0.4250] |
| 1.3 | 176.07 | 165.19 | -10.89 [-13.16, -8.54] | 7.1500 | 7.5750 | +0.4250 [+0.2625, +0.6000] |
| 1.4 | 181.07 | 165.06 | -16.01 [-18.63, -13.60] | 6.8750 | 7.5875 | +0.7125 [+0.5750, +0.8750] |
| 1.5 | 185.25 | 165.81 | -19.44 [-21.76, -17.21] | 6.7500 | 7.5250 | +0.7750 [+0.6125, +0.9500] |
| 1.7 | 192.10 | 166.67 | -25.43 [-27.61, -23.30] | 6.1875 | 7.5000 | +1.3125 [+1.1500, +1.5000] |

Table 8. Boundary, release-key, resource-hold and disjoint-seed transfer contrasts.

| Study / contrast | Reference J_H | Treatment J_H | ΔJ_H [95% CI] | Δ completed [95% CI] |
|---|---|---|---|---|
| Boundary λ=1.0 | 6.62 | 5.40 | -1.22 [-2.94, +0.35] | +0.0000 [+0.0000, +0.0000] |
| Boundary λ=1.2 | 8.35 | 6.11 | -2.23 [-4.32, -0.20] | +0.0000 [+0.0000, +0.0000] |
| Boundary λ=1.4 | 10.82 | 6.11 | -4.71 [-6.12, -3.37] | +0.0000 [+0.0000, +0.0000] |
| Boundary λ=1.7 | 15.30 | 4.97 | -10.33 [-12.51, -7.91] | +0.0000 [+0.0000, +0.0000] |
| Nominal longest-path key, λ=1.7 | 197.95 | 174.47 | -23.48 [-25.71, -21.29] | +0.9250 [+0.7375, +1.1125] |
| Full repair, λ=1.7 | 192.10 | 166.67 | -25.43 [-27.61, -23.30] | +1.3125 [+1.1500, +1.5000] |
| Crew hold vs static | 192.10 | 184.33 | -7.76 [-9.86, -5.57] | +0.2625 [+0.1250, +0.4000] |
| Zone hold vs static | 192.10 | 174.79 | -17.30 [-19.37, -15.24] | +0.9750 [+0.7875, +1.1625] |
| Crew hold vs full repair | 149.00 | 166.67 | -17.67 [-19.53, -15.86] | +1.0500 [+0.9250, +1.1875] |
| Zone hold vs full repair | 158.54 | 166.67 | -8.13 [-9.39, -6.85] | +0.3375 [+0.1875, +0.5000] |
| Disjoint-seed transfer, EDD | 196.03 | 170.38 | -25.65 [-28.40, -23.12] | +1.2000 [+1.0375, +1.3875] |
| Disjoint-seed transfer, NEAREST | 198.59 | 172.91 | -25.67 [-27.91, -23.63] | +0.8000 [+0.6625, +0.9500] |

Table 9. Single-process, warmed, alternating-order cost measurement on forty matched pairs.

| Component | Static median (s) | Repaired median (s) | Ratio |
|---|---|---|---|
| Scene construction | 0.027 | 0.026 | 0.99 |
| Event loop | 1.111 | 1.696 | 1.53 |
| Export rechecks | 1.868 | 1.886 | 1.01 |
| Total (ratio of medians) | 2.978 | 3.667 | 1.23 |
| Median paired total ratio | — | — | 1.216 [1.195, 1.255] IQR |

Table 10. Configuration B diagnostic case inputs and outcomes. Multiple inputs change together; the cases are not performance comparisons.

| Metric | Mixed16 laboratory | Mapped10 Tianjin | Capacity120 stress case |
|---|---|---|---|
| Aircraft types | A319/A320/A321/E195 | A320 | A319/A320/A321/E195 |
| Arrival mode | tow-in | taxi-in | tow-in |
| Stands / flights | 16 / 16 | 10 / 10 | 120 / 120 |
| Initial parked aircraft | 8 | 8 | 100 |
| Peak active aircraft | 16 | 10 | 119 |
| Registered GSE | 144 | 90 | 1,080 |
| Crews per category | 4 | 3 | 30 |
| Reference turn radius | 25 m | 15 m | 25 m |
| Completed flight cycles | 16 | 10 | 120 |
| Completed tasks | 192 | 120 | 1,440 |
| Events | 1,076 | 634 | 7,672 |
| Audited intervals | 41,004 | 18,534 | 285,423 |
| Detected checked body overlaps | 0 | 0 | 0 |

Table 11. Repair-enabled scaling on four stands. Each size has ten disjoint seed bundles, four cells and two methods (80 runs). Values are p50/p95 unless marked as means.

| Flights | Runtime p50/p95 (s) | Peak queue p50/p95 | Peak intervals p50/p95 | RSS p50/p95 (MB) | Completed mean | Censored mean | J_H mean (min) | Acceptance | Fallback |
|---|---|---|---|---|---|---|---|---|---|
| 8 | 27.70 / 40.93 | 20.5 / 27.0 | 2391 / 2574 | 80.5 / 83.2 | 6.91 | 1.09 | 179.00 | 95.24% | 4.76% |
| 16 | 29.54 / 46.13 | 23.5 / 27.0 | 2778 / 3529 | 81.6 / 86.4 | 6.71 | 9.29 | 237.41 | 94.43% | 5.57% |
| 32 | 30.45 / 44.99 | 35.5 / 40.1 | 2780 / 3495 | 82.3 / 86.2 | 6.79 | 25.21 | 265.48 | 94.03% | 5.97% |
| 64 | 30.51 / 45.08 | 67.0 / 69.0 | 2731 / 3494 | 83.0 / 86.8 | 6.71 | 57.29 | 280.10 | 94.24% | 5.76% |
