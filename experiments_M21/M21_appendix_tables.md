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

Table S3. Fixed-rule ranking and bounded-search settings. Keys are compared lexicographically, with candidate identity breaking final ties.

| Policy | Decision key or procedure | Search boundary |
|---|---|---|
| FIFO | ready_time (first base-proposal timestamp), service_start, deadline, identity | all generated candidates |
| FIFO-release | r_f + L_i (flight release plus nominal longest-path offset), service_start, deadline, identity | all generated candidates |
| EDD | deadline, service_start, distance, identity | all generated candidates |
| Critical slack | deadline − service_start − remaining nominal critical-path duration; computed from task i through its descendants | all generated candidates |
| Nearest | distance, service_start, deadline, identity | all generated candidates |
| Portfolio | best of complete FIFO/EDD/critical/nearest orders in surrogate | at most 8 tasks, 2 vehicle alternatives per task |
| Random insertion | retain incumbents; sample task permutations and vehicle alternatives | at most 16 distinct complete evaluations; 128 attempts |
| Beam widths 1,4,8 | complete each prefix using a critical-order tail | prefix depth <= 4; common 16-evaluation cap |
| Searched-pool ordering | task minimum critical-slack candidate key | first 8 tasks |
| Repaired rule | same ranking; completion-conditioned suffix repair revises own remaining suffix on observed completion | fixed route, speed and other commitments |

Table S4. Retained-study cell heterogeneity. The one-vehicle stress cell exceeds the prespecified delay margin, so the equal-cell estimand does not satisfy non-inferiority in every cell.

| Cell | ΔJ_H [95% CI] | Δ completed [95% CI] | Δ completed-flight mean delay [95% CI] | J_H same-sign | Delay same-sign |
|---|---|---|---|---|---|
| 1 vehicle(s) per category, nominal | -35.30 [-39.64, -30.91] | +2.1500 [+1.8500, +2.4500] | -0.26 [-5.74, +5.13] | 20/20 lower | 11/20 lower |
| 1 vehicle(s) per category, stress | -26.78 [-31.01, -22.82] | +2.1000 [+1.7500, +2.4500] | +10.78 [+3.67, +18.06] | 20/20 lower | 4/20 lower |
| 2 vehicle(s) per category, nominal | -21.98 [-25.40, -18.96] | +0.4500 [+0.2500, +0.6500] | -14.05 [-19.56, -8.49] | 20/20 lower | 16/20 lower |
| 2 vehicle(s) per category, stress | -17.67 [-21.64, -13.36] | +0.5500 [+0.2500, +0.9000] | -11.00 [-17.73, -4.34] | 19/20 lower | 14/20 lower |

Table S5. Minimum operational calibration schema. All timestamps use a declared time zone and synchronized clock source; identifiers are pseudonymized before release.

| Field group | Required fields | Unit / format | Quality rule |
|---|---|---|---|
| Flight and stand | flight_id, airport_code, stand_id, aircraft_type, scheduled_on_block, actual_on_block, actual_off_block, actual_takeoff | ISO 8601 with zone | one row per flight; off-block ≥ on-block; missingness flagged |
| Task event | task_id, flight_id, task_type, service_start, service_end, dispatch_time, trip_return_time | seconds from synchronized epoch | service_end ≥ service_start; trip_return ≥ service_end |
| Resource | vehicle_id, vehicle_type, crew_id, crew_type, home_node, assigned_stand | pseudonymous IDs | stable many-to-one mapping; no personal names |
| Unavailability | resource_id, unavailable_start, unavailable_end, reason_code, planned_flag | interval + code | nonnegative duration; planned and unplanned separated |
| Geometry and procedure | layout_version, node_version, service_interface_id, procedure_version, source_hash | version + SHA-256 | approved layout and procedure versions only |
| Data provenance | source_system, extraction_time, license_or_approval, deidentification_method | text + timestamp | written authorization and audit trail required |
