## Appendix A. Input generator and experiment matrix

Configuration A contains eight flights and four selected remote stands. Aircraft types cycle A319, A320, A321 and E195 in flight-index order, with catalogue passenger counts 124, 150, 185 and 116. Planned arrivals are sorted integer parts of eight $\mathrm{Uniform}(0,W)$ draws, with $W=900$ s in the nominal cell, $W=450$ s in the stress cell and $W=1,800$ s in the boundary study. Arrival delay is $\max(0,\mathrm{int}(Z))$, where $Z$ is Gaussian with mean 80 s and standard deviation 100 s. The departure deadline is planned arrival plus 3,600 s, or 14,400 s in the boundary study.

For seed $s$ and semantic key $k$, the generator encodes `s|k` in UTF-8 and applies SHA-256. It passes the first eight digest bytes as an unsigned big-endian integer to NumPy `default_rng` (2.4.6). Aircraft-class multipliers are $a\in\{0.8,1.0,1.35\}$ and $P_0=\max(1,\mathrm{round}(150a))$. With $c_s=1.0$, nonpassenger nominal duration is $N_0=\max(20,\lceil c_sma\rceil)$; deboarding and boarding use $N_0=\max(20,\lceil c_s60P_0/r\rceil)$ with $r=20$ and 12 passengers/min. Task work is lognormal with log-mean $\log{N_0}-0.20^2/2$ and log-standard deviation 0.20, multiplied by a flight factor with parameters $(-0.12^2/2,0.12)$. The two-stage clipped duration and mapped-passenger adapter are implemented in `runtime/model/safe_apron/engine.py`. The policy-known bound sets both realized-work cap and reservation to $\lceil\lambda N_i\rceil$. Vehicle outages occur with probability 0.08 in the retained and policy-known bound studies; the boundary study generates no outages.

Table S1. Task specification for Configuration A. For nonpassenger tasks, nominal input m is the first-stage base work in seconds before class and mapped-passenger rescaling. Pred refers to service-complete precedence; zones remain reserved from service start through physical return.

| Task | GSE category | m (s) | Pred | Zones |
|---|---|---|---|---|
| secure | safety | 90 | none | passenger, cargo, rear, fuel |
| deboard | bus | 450 | secure | passenger, fuel_passenger |
| unload | belt | 300 | secure | cargo |
| fuel | fuel | 480 | deboard | fuel, fuel_passenger |
| cater | catering | 300 | deboard | rear |
| clean | cleaning | 420 | deboard | passenger |
| water | water | 180 | secure | rear |
| load | belt | 360 | unload | cargo |
| board | bus | 750 | fuel, cater, clean, load, water | passenger, fuel_passenger |
| inspect | safety | 120 | board | passenger, cargo, rear, fuel |
| push | tug | 180 | inspect | passenger, cargo, rear, fuel |

Table S2. Configuration A experiment matrix. The policy-bound studies use no realized-work reservation upper envelope.

| Study | Seeds | Cells | Methods | Levels | Executions |
|---|---|---|---|---|---|
| Retained main | 1750001–1750020 | 4 | 10 | 1.7 | 800 |
| Retained sensitivity | 1760001–1760005 | 4 | 2 | 1.2, 1.4 | 80 |
| Disjoint-seed transfer (post-protocol) | 1800001–1800020 | 4 | 4 | 1.7 | 320 |
| Policy-known bound | 1750001–1750020 | 4 | 2 | 1.0–1.7 | 1,120 |
| Nominal-longest-path release key | 1750001–1750020 | 4 | 2 | 1.7 | 160 |
| Boundary | 1750001–1750020 | 1 | 2 | 1.0, 1.2, 1.4, 1.7 | 160 |
| Resource-hold intervention | 1750001–1750020 | 4 | 2 | 1.7 | 160 |
| Fixed-input eight-hour continuation | 1750001–1750020 | 4 | 2 | 1.7 | 160 |
| Single-process cost | 1810001–1810010 | 4 | 2 | 1.7 | 240 |

## Appendix B. Numerical predicates and geometry

Configuration A enlarges each GSE source body by 0.75 m per local side. Straight primitives reserve the convex hull of endpoint rectangles; rotations use a 16-sided polygon circumscribing the rotation disc and last $\lceil|\theta|/8\rceil$ s, with $\theta$ in degrees and a minimum of one second. Straight-primitive duration uses acceleration 0.65 m/s² and braking 0.85 m/s² in a rest-to-rest calculation. Road speed uses the category speed capped at 5 m/s and multiplied by the visibility factor (1.0 or 0.65). Approach caps are 1.0, 0.8 and 0.2 m/s, with two 2 s brake holds.

Temporal translation scans forbidden intervals expanded by 0.01 s at both endpoints. A conflict advances the candidate to `ceil(hi)`; exact endpoint equality is accepted. Repair requires `candidate < old_start - 1e-8` s. Every revised future body interval is rechecked against retained other-owner intervals. Geometry hashes use normalized little-endian WKB with an 8-byte length prefix and SHA-256. The compiler retains source-face order and reproduces all 312 layer hashes.

## Appendix C. Configuration B process and checks

Configuration B models approach, landing roll, taxi in, optional tow-in, servicing, pushback, taxi out, hold short, line up and takeoff roll. Mapped10 uses selected public map labels; Mixed16 and Capacity120 use designed research layouts. All durations and interlock delays are engineering assumptions. The planner uses quintic nominal joins, a 15 m mapped or 25 m laboratory reference radius, acceleration 0.6 m/s², braking 0.8 m/s² and lateral acceleration 0.8 m/s².

The export auditor checks body sweeps, resource/calendar consistency, source-relative geometry and finite connector samples. Aircraft and connected GSE remain stationary during service; service trips and stairs return before departure preparation. Tug attachment, pushback, detachment and taxi release follow the event sequence implemented in `compiler/full_ops`. The inspected body representation excludes personnel, jet blast, hose sag, articulated stairs and connector reach. Source-surface endpoints are geometric locations, not approved aircraft service interfaces.

## Appendix D. Dispatch rules

Table S3 fixes the ranking keys and bounded-search settings used in the retained study.

Table S3. Fixed-rule ranking and bounded-search settings. Keys are compared lexicographically, with candidate identity breaking final ties.

| Policy | Decision key or procedure | Search boundary |
|---|---|---|
| FIFO | ready_time (first base-proposal timestamp), service_start, deadline, identity | all generated candidates |
| FIFO-release | r_f + L_i (flight release plus nominal longest-path offset), service_start, deadline, identity | all generated candidates |
| EDD | deadline, service_start, distance, identity | all generated candidates |
| Critical slack | deadline − service_start − remaining nominal critical-path duration, computed from task i through its descendants | all generated candidates |
| Nearest | distance, service_start, deadline, identity | all generated candidates |
| Portfolio | best of complete FIFO/EDD/critical/nearest orders in surrogate | at most 8 tasks, 2 vehicle alternatives per task |
| Random insertion | retain incumbents; sample task permutations and vehicle alternatives | at most 16 distinct complete evaluations; 128 attempts |
| Beam widths 1,4,8 | complete each prefix using a critical-order tail | prefix depth <= 4; common 16-evaluation cap |
| Searched-pool ordering | task minimum critical-slack candidate key | first 8 tasks |
| Repaired rule | same ranking; completion-conditioned suffix repair revises own remaining suffix on observed completion | fixed route, speed and other commitments |

## Appendix E. Outcomes and inference

The sampling unit is a seed bundle. For each method, the four factor-cell outcomes are averaged within each seed before inference over twenty seeds. The paired difference is repaired FIFO minus static FIFO. A fixed-seed bootstrap uses 20,000 paired seed-bundle draws with replacement and percentile limits, with bootstrap seed 20261030. Two-sided sign flips enumerate all $2^{20}$ patterns; the minimum two-sided $p$ value is $2/2^{20}=1.91\times10^{-6}$. Values at that floor are reported with the same-sign seed count. Holm adjustment is used only within the declared family of eight non-FIFO secondary $J_H$ contrasts.

## Appendix F. Contract checks and fault injection

The AdmissionGuard inspects every proposed stand-zone interval after the bounded constructor. It rejects a proposal when `start < other_end` and `other_start < end` for a retained same-zone interval; endpoint touching is accepted. Replaying 1,200 retained and disjoint-seed transfer cases leaves the specified execution fields unchanged and rejects no retained proposal.

The Configuration A fault study constructs 44 cases. Eight variants cover each of four conflict classes: vehicle-capacity overlap, crew double occupancy, stand-zone overlap and precedence violation. Three cases cover each of four additional classes: nonfinite values, degenerate geometry, cross-view reservation mismatch and metadata/source-hash mismatch. All 44 cases are detected and all three valid controls are accepted. Configuration B retains four targeted classes with 32/32 detections and three accepted controls. These tests measure detection of specified mutations only.

## Appendix G. Reproducibility and raw audits

The compact archive contains the manuscript source, builders, table sidecars, figure scripts, portable runners and corrected per-run rows. It also contains representative raw exports, compiler code, the Configuration B engine, numerical scenes, fault records and SHA-256 manifests. The corrected M20 quality archive contains 1,760 JSON.gz exports; all pass the recomputed resource, zone, repair-record, reservation-information, geometry-schema and finite-value checks. The legacy archive contains 3,200 JSON.gz exports; its CRC and member count pass, recorded body-audit statuses are retained, and resource, zone, repair-record and finite-value checks are recomputed. Eighty superseded M19 zone-hold files remain in the issue log. The M21 scaling archive contains 320 JSON.gz exports, all passing the seven declared audits.

## Appendix H. Parallel compilation of source geometry

The compiler fixes 312 aircraft-height layer tasks before timing. Each task applies the same height guard, vertex-inside tolerance, edge clipping, validity repair, area filter and union as the scalar implementation. Source-face order is restored before union, and results are returned in input order. The comparison uses normalized little-endian WKB with an 8-byte length prefix and SHA-256; all 312 layer hashes match the scalar output.

The benchmark uses five randomized blocks with cache bypass. Median scalar time is 40.35 s and median eight-thread batched time is 2.98 s; the median paired scalar/eight-thread ratio is 13.561. A four-aircraft integration run compiles 32 requested layers in 0.286 s, with equal semantic hashes for baseline and precompiled execution. These are single-host measurements and provide no end-to-end simulation speedup estimate.

![Fig. S1. Order-preserving source-layer compiler benchmark. Panel (a) shows median wall time and observed range over five randomized blocks. Panel (b) shows median paired scalar/mode and batch-1/mode ratios. Panel (c) shows the stage share of one sequential batched pass. All 312 normalized-WKB layer hashes match the scalar output.](../03_图表/supplementary_figures_M21/FigS1_Compiler.png)

## Appendix I. Retained-study cell heterogeneity

The primary estimand gives equal weight to four inventory-condition cells. Table S4 reports all cell-level contrasts.

Table S4. Retained-study cell heterogeneity. The one-vehicle stress cell exceeds the prespecified delay margin, so the equal-cell estimand does not satisfy non-inferiority in every cell.

| Cell | ΔJ_H [95% CI] | Δ completed [95% CI] | Δ completed-flight mean delay [95% CI] | J_H same-sign | Delay same-sign |
|---|---|---|---|---|---|
| 1 vehicle(s) per category, nominal | -35.30 [-39.64, -30.91] | +2.1500 [+1.8500, +2.4500] | -0.26 [-5.74, +5.13] | 20/20 lower | 11/20 lower |
| 1 vehicle(s) per category, stress | -26.78 [-31.01, -22.82] | +2.1000 [+1.7500, +2.4500] | +10.78 [+3.67, +18.06] | 20/20 lower | 4/20 lower |
| 2 vehicle(s) per category, nominal | -21.98 [-25.40, -18.96] | +0.4500 [+0.2500, +0.6500] | -14.05 [-19.56, -8.49] | 20/20 lower | 16/20 lower |
| 2 vehicle(s) per category, stress | -17.67 [-21.64, -13.36] | +0.5500 [+0.2500, +0.9000] | -11.00 [-17.73, -4.34] | 19/20 lower | 14/20 lower |

## Appendix J. Operational calibration schema and protocol

No authorized real-airport operational records were available to the authors. The supplied Tianjin network SVG is a Matplotlib-rendered public-map schematic, and the flight workbook contains scenario sheets and a normalized 423-row table with sequential identifiers and fixed cost/connection parameters. Neither file includes an operational source system, extraction audit or airport authorization. Table S5 specifies the minimum data required for operational calibration.

Table S5. Minimum operational calibration schema. All timestamps use a declared time zone and synchronized clock source; identifiers are pseudonymized before release.

| Field group | Required fields | Unit / format | Quality rule |
|---|---|---|---|
| Flight and stand | flight_id, airport_code, stand_id, aircraft_type, scheduled_on_block, actual_on_block, actual_off_block, actual_takeoff | ISO 8601 with zone | one row per flight; off-block ≥ on-block; missingness flagged |
| Task event | task_id, flight_id, task_type, service_start, service_end, dispatch_time, trip_return_time | seconds from synchronized epoch | service_end ≥ service_start; trip_return ≥ service_end |
| Resource | vehicle_id, vehicle_type, crew_id, crew_type, home_node, assigned_stand | pseudonymous IDs | stable many-to-one mapping; no personal names |
| Unavailability | resource_id, unavailable_start, unavailable_end, reason_code, planned_flag | interval + code | nonnegative duration; planned and unplanned separated |
| Geometry and procedure | layout_version, node_version, service_interface_id, procedure_version, source_hash | version + SHA-256 | approved layout and procedure versions only |
| Data provenance | source_system, extraction_time, license_or_approval, deidentification_method | text + timestamp | written authorization and audit trail required |

Calibration requires airport authorization, clock synchronization, event-dictionary definition, distribution fitting by operating cell, mapping to approved geometry and procedures, and held-out validation on later time blocks. Until these steps are completed, calibrated airport demand, operational punctuality gains, certified safety, real airport capacity and deployment readiness remain outside the paper's claims.
