# Completion-triggered repair of airport ground-service reservations

Aoxin Xiong, Wei Zhang

Civil Aviation University of China, Tianjin, China

## Abstract

Reserving only service time omits conflicts during equipment withdrawal and return. Reservations based on a conservative policy-known bound prevent these modeled conflicts but retain slack after work finishes.

We define a completion-conditioned suffix repair operator that freezes the executed prefix and re-admits only the original withdrawal-and-return suffix. Under the stated assumptions, a conditional invariant and in-memory atomic installation preserve modeled feasibility and fallback stability.

We conducted a synthetic paired study of eight flights at four stands with twenty seed bundles. Repair reduced six-hour horizon-penalized delay by 25.4 min (repaired FIFO minus static FIFO, 95% CI −27.6 to −23.3). It increased modeled stand-service completions from 6.19 to 7.50 per scenario. Completed-flight mean delay changed by −3.6 min (95% CI −7.1 to +0.02). The six-hour net gain arose from reduced censoring, partly offset by an increase in the completed-flight component of $J_H$. In a fixed-input eight-hour continuation, completed-flight mean delay was 33.1 min lower (95% CI −35.8 to −30.4). A corrected nominal-longest-path release key and disjoint-seed transfer to earliest due date (EDD) and nearest-equipment dispatch preserved the direction of the effect.

The policy-known bound, resource-hold, and boundary studies showed that the benefit varied with the reservation bound, resource-release rule, and operating congestion.

A repair-enabled scaling study completed 320/320 audited runs up to 64 flights, with 94.45% repair acceptance and no audit failures.

The results establish a local repair mechanism within the declared synthetic model; they provide no estimate of real airport capacity or operational safety.

Keywords: airport turnaround; ground support equipment; reservation repair; discrete-event simulation; simulation verification; scheduling robustness

## 1. Introduction

A ground support equipment trip occupies space beyond its service interval. A belt loader leaves parking, travels to a stand, aligns, works, withdraws, and returns through shared pavement. Its body obstructs another trip whenever the swept regions overlap before loading begins or after loading ends. Releasing the vehicle at service completion therefore yields a schedule that satisfies service-time constraints but violates physical-clearance constraints when the omitted sweep intersects another trip.
Service durations vary in the model and compound the physical-clearance problem in ground-service reservations. A service-duration upper bound available to the dispatch policy protects an accepted motion within that bound, and realized work finishes at or below the bound. Holding equipment until the bound expires preserves a simple commitment while discarding observed information. An accepted trip whose sweep intersects the withdrawal path makes unchecked removal infeasible. Recovery must distinguish finished work, dock occupation, physical clearance, and resource availability.

We address this problem through a completion-conditioned suffix repair operator. Initial admission reserves the complete trip under a policy-known bound. After observed service completion, the operator freezes the executed prefix and re-admits only the original withdrawal-and-return suffix. Other commitments and the original placement remain fixed, providing a fallback when no earlier admissible translation exists. A conditional invariant and in-memory atomic installation establish modeled feasibility. The operator neither reorders the ready set nor constructs a new route.

This study evaluates the completion and delay effects of the restricted operator in a conservative discrete-event apron model. It quantifies how these effects vary with the reservation bound, release key, resource-release rule, and observation horizon. The analysis has three objectives. The first is to estimate fixed-horizon completion and delay under a common random-number design. The second is to estimate the effect under a nominal-longest-path release key and disjoint-seed transfer to earliest due date and nearest-equipment dispatch. The third is to identify the model assumptions that constrain operational interpretation and quantify the computational cost of repair.

The contribution combines a complete physical-trip reservation, an observed-completion trigger, atomic suffix-only revision, and a separately implemented export recheck. Priority of the method, global optimality and superiority to integrated allocation-and-routing solvers are outside the claim. All causal evidence is synthetic and limited to the declared model predicates. Configuration B compiler and numerical full-cycle replay checks are reported in Appendices C and I and are not treated as repair-policy evidence.

## 2. Related work

### 2.1. Airport ground-handling decisions

Ground-handling operations combine heterogeneous vehicles, service-specific skills, precedence relations, and flight deadlines. Research in this coupled setting links vehicle use with scheduling objectives [1], addresses stochastic ground-support resource planning [2], and applies learned large-neighborhood search to routing [4]. Gök et al. combine constraints and simulation for apron planning under uncertainty [3]. A recent review covers equipment and coordination decisions across this literature [5]. Proactive mixed strategies, benchmark instances, and stability-oriented disruption recovery further broaden this airport setting [6, 7, 8]. Together, these contributions establish ordering, allocation, routing, and uncertainty as substantive optimization questions. A comparison must therefore specify the decisions available to each method and the future quantities available to its policy.

Task allocation and collision-aware routing are already combined in airport research. Van der Zwan et al. couple centralized allocation of heterogeneous autonomous equipment with multi-agent path planning [9]. This integrated decision scope extends beyond the present ready-task experiment. We neither claim the first such coupling nor compare restricted ready-set selection with an unavailable implementation under mismatched assumptions. Our contribution is the revision of an accepted physical suffix after observed work completion. This revision preserves other commitments and enables a separately implemented export recheck.

### 2.2. Reservations, priorities and adaptive commitments

Cooperative pathfinding and safe-interval planning provide established ways to coordinate motion in space and time [10, 11]. Consistent prioritization, synthesized priority rules, and blocking-aware ordering show how the sequence of commitments affects feasibility [12, 13, 14]. Our simulator reserves conservative occupied regions over primitive intervals rather than point-agent paths. This representation includes the physical extent of moving equipment but introduces conservatism. The planner rejects overlapping swept regions throughout each primitive interval even when exact simultaneous body positions are separated.

Insertion is a standard mechanism in routing and scheduling research [15]. Opportunity-cost reasoning motivates accounting for effects on later decisions [16]. However, a bounded ready-set forecast is not the true future value of a vehicle. The beam-search and random-insertion comparators share complete incumbent solutions and a cap on complete forecasts. Their local surrogate ranks the current ready set without fully representing unready tasks, later route reuse, and physical admission. They remain secondary comparators rather than part of the proposed contribution.

Reactive project scheduling provides the closest methodological precedent for this operator. Van de Vonder et al. evaluate proactive buffer placement and reactive repair in resource-constrained project schedules [17]. Rescheduling studies compare predictive and reactive policies and schedule stability after new information arrives [18]. In the formulations considered here, activities or the remaining schedule are re-timed or re-optimized. Our operator is narrower: it re-admits only the unexecuted suffix of one accepted complete-trip reservation. It keeps all other commitments and the executed poses fixed. The operator also emits a repair event record for export-based rechecking. MAPF-POST instead uses temporal slack to absorb execution variation [19]. Table 1 summarizes the distinction between the present repair operator and related approaches. The restriction supports the local invariant and fallback argument; dominance over global rescheduling is outside the claim.

Table 1. Research-gap matrix for the closest methodological precedents.

| Approach | Reservation object | Information trigger | Decisions revised | Other commitments | Checkable output |
|---|---|---|---|---|---|
| Service-interval reservation | Service time only | Dispatch/update | Activity timing | No explicit fixation rule | Schedule |
| Reactive project repair [17, 18] | Activity buffers and baseline | New duration information | Remaining activity schedule | Partial baseline protection | Repaired schedule |
| MAPF-POST [19] | Agent path timing | Execution variation | Path timing | Other paths coordinated | Feasible paths |
| Present suffix repair | Complete physical trip, including withdrawal and return | Observed service completion | Only the original unexecuted suffix translation | Executed prefix and every other accepted commitment fixed | Repair event record plus separately implemented export recheck |

### 2.3. Reusable simulation and digital representations

Airport digital representations support information management, diagnosis, visualization, and scheduling [20, 21, 22, 23]. Airport boarding and curbside pedestrian–vehicle studies demonstrate the breadth of discrete-event and cellular models [24, 25]. These studies preclude treating visualization or a simulation–optimization loop itself as the innovation. Reusable simulation frameworks also connect modular components to operational flows and stakeholder input [26].

Sargent distinguishes model verification from operational validation in simulation research [27]. We apply this distinction to geometric containment, execution consistency, decision information, and empirical validity. The digital-twin classification of Kritzinger et al. [34] provides a categorical framework. However, Configuration A is an offline numerical model rather than an automatically connected digital twin. Public geography and community meshes support the numerical implementation developed here [28, 29, 30, 31, 32]. These assets do not identify actual equipment stock, certify service connectors, or measure driver behavior. Li et al.'s multiflight ground-handling evaluation remains a process-level precedent [33]. The present source-body representation addresses the geometric component of model credibility.

## 3. Simulation model and evidence boundaries

### 3.1. Configurations and evidence boundaries

Configuration A isolates causal dispatch and reservation repair within the declared simulation model. Aircraft remain stationary during stand service, and ground vehicles share category-specific fleets and crews. A modeled stand-service completion denotes exit from the declared stand-service boundary, not off-block, taxi-out or takeoff. The final task is tug-side departure preparation rather than a mechanically coupled moving aircraft. Configuration B extends execution to arrival taxi, optional tow-in, service connection, pushback, departure taxi and runway occupancy. It uses sampled work durations known to its offline planner. Table 2 records this distinction between Configuration A and Configuration B. Detailed Configuration B methods appear in Appendix C, and compiler details appear in Appendix H.

Table 2. Model configurations and the evidence each can support.

| Aspect | Configuration A | Configuration B |
|---|---|---|
| Aircraft representation | Stationary source hull at stand | Moving source mesh and curved poses |
| Vehicle allocation | Shared category fleets | Finite local equipment units |
| Duration information | Realized work observed only at completion | Sampled durations fixed before offline planning |
| Evidence role | Causal repair-policy evidence | Technical execution and compiler verification in Appendices C and H |
| Motion authority | Complete equipment-trip reservations | Equipment trips, aircraft motion and runway occupancy leases |
| Statistical units | Twenty main seed bundles; separate sensitivity studies | Descriptive cases and repeated local compiler measurements |

The configurations share source identities, pose conventions and export principles, but they are not treatments in one pooled optimization experiment. Configuration B changes inventory, information, task structure and motion scope. Its large workload documents execution capability within the declared model, not repair benefits at a 120-stand airport. Fig. 1 summarizes the Configuration A mechanism and its primary paired evidence.

![Fig. 1. Study framework and evidence chain. The upper row links complete-trip reservation, the observed-completion trigger, suffix-only repair, and atomic installation with export recheck. The lower row summarizes paired policy effects, robustness studies and repair-enabled scaling. Detailed recorded events are shown in Figs. 2 and 3.](../03_图表/figures_M21/Fig1_Research_Design.png)

### 3.2. Selected tasks, resources and uncertainty

Let $F$ denote flights, $T$ tasks, $V$ vehicle units and $K$ crews. Task $i$ belongs to flight $f(i)$, requires a compatible vehicle and crew, and has predecessor set $P_i$. Configuration A models selected remote-stand tasks: secure, deboard, unload, fuel, cater, clean, water, load, board, inspect and push preparation. The selected tasks in Configuration A do not represent a complete airport turnaround. Ground power units (GPUs), air-conditioning, lavatory service, baggage tractors and carts, passenger stairs, wing walkers, de-icing and detailed door-side zones are outside the model. Within Configuration A, fueling and boarding tasks are fully serialized. These choices alter the critical path and define the scope of operational interpretation.

The passenger, cargo, rear, fuel and fuel-passenger calendars impose additional mutual-exclusion constraints. Readiness requires the aircraft to own its stand and all predecessors to emit service-complete events. Equipment and crew remain unavailable through physical return; zone reservations run from service start through return. Each task returns to a private home, and one crew is assigned per vehicle. This single-task, private-home convention restricts concurrency and increases modeled road, staging and crew demand. Appendix Table S1 lists every task, predecessor and occupied zone. Equipment approach and clearance are informed by NCAA and EASA guidance [35, 36] and by the safe-docking requirements of MH/T 6131-2024 [37]. Clause-level conformity to these guidance documents is outside the study's validation scope. These cited sources are not operating procedures for Tianjin airport.

For nominal work $N_i$ and a prespecified multiplier $λ$, the M21 policy-known reservation is $Q_i(\lambda)=\lceil\lambda N_i\rceil$. The realized-work cap is also $\lceil\lambda N_i\rceil$ in the policy-known bound studies. Thus, every reservation is computable before realization, and no tested task exceeds its published bound. The retained main study uses $λ=1.7$ as the multiplier for both roles. The superseded M19 upper-envelope rule $\max(w_i,\lceil\lambda N_i\rceil)$ is not used for any M21 policy conclusion. Appendix A gives the generator, distributions, rounding order, arrivals, deadlines and pre-dispatch unavailability windows.

An accepted vehicle remains unavailable through withdrawal, return and home alignment. Its crew is released at the same declared return boundary. A pre-dispatch unavailability window blocks a new dispatch but does not interrupt an accepted nonpreemptive trip. Future unavailability windows are not available to the dispatch policy as inputs. The resource-hold intervention in Section 5.3 tests how much of the effect depends on this release convention.

### 3.3. Source geometry, coordinates and complete occupancy

Each physical entity $e$ carries a source identifier, local body representation $B_e$ and pose $q_e(t)$. Horizontal coordinates are $x$ and $z$, with positive $z$ directed south in the mapped scene; $y$ is altitude. Aircraft source meshes use positive local $z$ toward the nose. All node transforms are applied before source geometry is queried. Source hashes distinguish mesh versions that share a model name.

Configuration A uses a projected convex hull of the displayed aircraft mesh and an oriented rectangle enclosing the ground support equipment (GSE) dimensions. A primitive region contains the vehicle body throughout its declared motion interval. Constant-heading translation uses the convex hull of endpoint bodies; finite turning uses a circumscribed envelope containing the rotation disc. A stationary hold uses the vehicle body at its fixed pose. Mapped building outlines, assigned aircraft hulls and private equipment homes remain conservative static obstacles.

The planner reserves an entire primitive sweep for the entire primitive interval. It rejects two motions whenever their conservative envelopes overlap, even if exact simultaneous body positions are separated. The representation provides an inspectable envelope and a simple admission rule at the cost of reduced concurrency. Route and schedule completeness is outside the proof and experimental scope. Acceleration and braking parameters allocate durations to straight-motion primitives in the planner. Replay interpolates positions linearly and provides no certification of continuous acceleration or three-dimensional separation of hoses, personnel or articulated equipment.

For source-derived equipment clearance, let $M_e$ be transformed source triangles, $Π$ the horizontal projection, $h$ a height threshold and $p$ a point on a triangle. The retained layer definition is

$$L_e(h)=\{\Pi(p):\theta\in M_e,\ \ p\in\theta,\ \ y(p)\leq h\}.$$

The implementation clips each source triangle and unites its projected polygon. Non-watertight community meshes make this a geometric proxy rather than a certified solid. The parallel compilation of these layers is reported in Appendix H.

### 3.4. Causal observations and reported objectives

Configuration A exposes current readiness, nominal remaining work, deadlines, currently available compatible resources, declared bounded trip plans and accepted calendars. Configuration A excludes realized unfinished durations and future unavailability windows from its decision inputs. Synthetic attributes use keys derived from seed and entity identity, so differences in event order do not change the random-number sequence. Completed traces contain realized work for verification, but those values are not valid decision-time observations. The repair trigger uses only the realized service-complete event after it occurs.

The study-defined horizon-penalized delay $J_H$ includes every flight at a fixed horizon $H$. Let $D_f$ be the departure deadline and $d_f$ its modeled stand-service completion if completed by $H$. Set $d_f^H=d_f$ for a completed flight and $d_f^H=H$ otherwise. Then

$$J_H=\frac{1}{60|F|}\sum_{f\in F}\max\big(0,d_f^H-D_f\big).$$

The horizon-penalized delay $J_H$ is a fixed-horizon metric and provides no estimate of eventual delay beyond $H$. Its completed-flight component is the completed-flight lateness divided by all flights; its censoring component is the horizon penalty for unfinished flights divided by all flights. The counts of completed and censored flights are reported beside this objective. Fixed-window throughput is completed flights divided by $H$ in hours. These quantities have distinct definitions; none is a steady-state airport-capacity estimate. Executed GSE distance integrates motion executed by $H$; planned distance is allowed to include accepted travel beyond $H$.

The repair log records observed completion, old and revised suffix start, and old and revised return. It also records recovered vehicle seconds, requested and guarded start, and a hash of the unchanged suffix primitives. Recovered seconds quantify local reserved-time reduction only. Flight-delay savings require separate analysis because trips overlap and later decisions change. Processor time is measured and reported as a separate quantity.

## 4. Completion-conditioned suffix repair of complete-trip reservations

### 4.1. Initial complete-trip admission

A complete-trip reservation includes parking access, road travel, alignment, controlled approach, service occupation, retreat, return and home alignment. Static routing screens the whole vehicle body and turning envelope against usable pavement, buildings, aircraft and private parking regions. Configuration A searches an orientation-aware graph with declared road edges, cleared detours and a bounded set of dock connections. The graph search minimizes distance plus a heading-change penalty of 4 m/rad. Among generated dock solutions, the selected route has the shortest distance; the search provides no global route-optimality guarantee. Turns use finite in-place rotation at 8 degrees/s with a circumscribed full-body disc. Route caches contain immutable static templates rather than accepted dynamic calendars or realized outcomes.

Each vehicle has a private home whose parking and turning region remain unavailable to other vehicles, even when its owner is away. This protects an accepted return from finding its destination occupied. This conservative private-home convention affects the reported patterns of vehicle utilization. Parking access outside the mapped apron boundary is rejected by the planner. Local network connections are engineering interpretations of public features, not observations of actual driver route choice.

Primitive $k$ has relative interval $[a_k,b_k)$ and occupied region $W_k$ containing its body throughout that interval. For a temporal translation $\delta$, static feasibility requires containment in usable pavement $\Omega$ and separation from obstacles $O$:

$$W_k\subseteq\Omega,\ \ W_k\cap O=\varnothing.$$

An existing accepted commitment $j$ occupies its region $W_j$ during $[u_j,v_j)$. For spatially conflicting regions, exact overlap excludes translations in $(u_j-b_k,v_j-a_k)$. The implementation expands this interval by 0.01 s at each end, then sorts the expanded intervals. It starts at requested time $c$ and skips intervals ending at or before the candidate. A candidate strictly inside an interval advances to the ceiling of its upper endpoint. The scan stops when the next lower endpoint is at least the candidate. A conflict-free request with a noninteger timestamp is retained without ceiling rounding. This guarded scan is a specified scheduling rule, not an optimizer over all translations.

At initial admission, the entire trip is shifted and checked together. Realized service finishes at or before its bound, but the baseline retains the dock hold and return time until the declared plan ends. Static FIFO therefore provides a feasible and conservative baseline for the comparison. The treatment contrast measures recovery of reserved slack, not an advantage from weaker body or resource constraints.

### 4.2. Completion-conditioned suffix translation

Completion-conditioned suffix repair considers an accepted assignment whose service completes at observed time $c$. Let $s_0$ be its accepted retreat start and $r_0$ its accepted return. The unexecuted retreat-and-return primitives define a suffix with fixed relative durations and spatial regions. The method normalizes the suffix to start at zero and asks the guarded translator for an admissible start no earlier than $c$. All other owners' accepted body intervals remain fixed throughout the suffix repair. No new path, alternative vehicle, speed increase or reduced clearance is introduced.

Let $\tau(c)$ denote the guarded scan applied to the candidate suffix. Repair is attempted only if $c<s_0-10^{-8}$ s and a suffix exists. Set $s^{*}=\tau(c)$ when $\tau(c)<s_0-10^{-8}$ s; otherwise retain $s^{*}=s_0$. The acceptance predicate is

$$s^{*}=\tau(c),\ \ s^{*}<s_{0}-10^{-8}\ \mathrm{s},$$

with the original accepted placement as fallback. The selected return satisfies

$$r^{*}=s^{*}+(r_0-s_0),\ \ s^{*}\leq s_0.$$

The no-conflict scan returns requested completion unchanged, including a fractional timestamp. A calendar conflict introduces a ceiling-rounded delay in the guarded start. A ceiling jump is counted only when a noninteger request advances to a strictly later integer guarded start. The update is accepted only after the revised hold and suffix pass the stated checks. The guarded scan selects the first admissible start under its interval rule, not the earliest continuous-time start.

If $s^{*}>c$, the vehicle holds at its accepted service pose until $s^{*}$. This waiting region is a subset of the original dock occupation. The vehicle then executes exactly the original withdrawal and return path with unchanged primitive durations. An earlier start conflicts with another vehicle whenever its swept region overlaps a retained interval, even if the original start is valid; the translator and explicit recheck therefore remain necessary. Fig. 2 shows a recorded event with a blocked gap, a feasible earlier suffix and an unchanged executed prefix.

![Fig. 2. A recorded completion-conditioned repair. Observed work ends at 319 s after accepted service start, and another accepted commitment blocks withdrawal until 345 s. The vehicle holds at its dock pose for 26 s, then executes the original 143 s suffix, advancing return by 288 s. All times are relative to the accepted service start. The original and revised suffix bars have equal duration, as required by Eq. (5). The executed poses, route primitives and speeds remain unchanged.](../03_图表/figures_M21/Fig2_Repair_Event.png)

Fig. 3 places the same repair in the mapped setting. The four stands, service roads, vehicle paths and repaired bus trip are drawn from the exported numerical scene.

![Fig. 3. Configuration A spatial setting and a recorded repair. Four mapped stand envelopes (601–604), the service-road graph, exported GSE paths and the repaired bus trip are drawn from the numerical scene. The gold star marks the bus pose at observed service completion. The axes give mapped X–Z coordinates in meters for this numerical scene. The view is a numerical export, not a surveyed apron drawing.](../03_图表/figures_M21/Fig3_ConfigA_Map.png)

The repair operator uses only observed completion and the vehicle's current pose. It does not query other unfinished durations, future unavailability windows or the value of later flights. Earlier availability changes later feasible ready sets through the causal release mechanism, not through anticipatory information.

### 4.3. In-memory atomic installation and repair records

The simulator logs the service-complete event after updating the task's completed state. It then repairs the suffix before requesting the next dispatch or calculating dependent departure readiness. The accepted template and original temporal translation of the trip are stored when the trip is committed. Every successful repair emits a reservation-suffix-repaired event containing old and new temporal values.

Before installation, the implementation stages a replacement body index that removes only the current assignment's intervals. It copies every other accepted interval unchanged and inserts the revised hold and suffix. Each new future interval is checked against every other owner with overlapping time. Past trajectory frames are retained unchanged in the numerical record. At the completion boundary, position and yaw must agree with the accepted pose, even if the right-continuous status changes. The assertions reject any displacement or rotation of the executed prefix.

The numerical trajectory, future route segments and pending return event are staged with the body index. Exactly one old return event is removed, and a new event is scheduled at $r^{*}$. Assignment completion, reservation duration, stand-zone endpoints, vehicle-free time and crew-free time are updated together. Initial planned values remain available in the export record. No policy call or event execution occurs between staging and installation. This atomic installation is limited to the simulator's local in-memory state; process crashes, partial durable writes, database transactions and restart recovery are outside its scope.

Before installation, a failed assertion or admissibility check leaves the original assignment, calendars and event queue unchanged, and no repair record is emitted. During installation, the simulator executes one non-interleaved critical section; an unexpected exception aborts the run and prevents release of a repaired export. After installation, the body, resource, precedence, zone and repair-record rechecks must pass before the export is accepted. These rules distinguish rejection with the original schedule retained from transactional rollback. Crash consistency, write-ahead logging, idempotent restart and durable fail-safe behavior are outside the installation guarantee.

**Definition 1.** A repair event record for accepted assignment $i$ is the tuple

$$\Xi_i=(c_i,s_i,r_i,s_i^{*},r_i^{*},\pi_i,A_i),$$

Here, $c_i$ is observed completion, and $s_i$ and $r_i$ are the original suffix start and return. Revised values are $s_i^{*}$ and $r_i^{*}$, $\pi_i$ is the unchanged suffix primitive sequence, and $A_i$ references the body, resource, precedence and zone rechecks for the exported run. The record is valid when the executed prefix is unchanged, the suffix duration is preserved, every declared recheck passes and $r_i^{*}\leq r_i$. An SHA-256 hash of $\pi_i$ is stored alongside the record. It is not a self-contained formal proof or third-party certification. The two cases are

$$\mathcal{P}(a_i,c_i)=a_i'\quad\text{when }s_i^{*}=\tau(c_i)<s_i-10^{-8},$$

$$\mathcal{P}(a_i,c_i)=a_i\quad\text{otherwise}.$$

Algorithm 1. Completion-conditioned suffix repair with export recheck.

```text
Require: accepted assignment $a_i$, suffix $\pi_i$, observation $c_i$, calendars $C$
Ensure: repaired assignment $a_i^{′}$ and repair record $\Xi_i$, or unchanged $a_i$
1: if $c_i \geq s_i - 10^{-8}$ or $\pi_i$ is empty then
2:     return $a_i$
3: end if
4: $F_i \leftarrow$ forbidden intervals of $\pi_i$ against other calendars, expanded by 0.01 s
5: $s_i^{*} \leftarrow \tau(c_i; F_i)$
6: if $s_i^{*} \geq s_i - 10^{-8}$ then
7:     return $a_i$
8: end if
9: $r_i^{*} \leftarrow s_i^{*} + (r_i - s_i)$
10: if a revised future body interval intersects another owner then
11:     return $a_i$
12: end if
13: if any vehicle, crew, precedence or zone calendar is infeasible then
14:     return $a_i$
15: end if
16: stage $a_i^{′}$ with revised suffix, calendars and return event
17: assert prefix poses, boundary pose, route and speed unchanged
18: install $a_i^{′}$ in memory; emit $\Xi_i$ with suffix hash and recheck references
19: return $a_i^{′}$
```

The ownership rule constrains same-resource successors for each vehicle and its crew. A vehicle and its crew cannot already have another accepted trip before the old return because the availability gate prevents that assignment. Earlier return shortens the current occupied interval rather than pulling it across a same-resource successor. The physical path is still tested against all other vehicles. A more permissive engine that prebooks future trips would require explicit successor rescheduling or a different resource argument.

### 4.4. Conditional feasibility and limits

**Proposition 1.** The conclusion requires all of the following assumptions to hold. (1) The accepted initial schedule is feasible, and (2) every declared primitive contains its modeled body. (3) Static and temporal tests enforce the stated geometry, and (4) completed service ends at the accepted stationary pose. (5) No other accepted commitment changes during repair, and (6) the acceptance predicate holds. (7) Trajectory, calendar and event replacement is atomic in memory. Then an accepted suffix repair preserves modeled planar body separation and resource feasibility. It leaves the executed pose prefix unchanged and does not delay the assignment's accepted return.

**Proof.** The executed trajectory prefix is retained without any pose modification. Continued waiting occupies the same stationary body over a subset of the old dock interval. The original suffix regions and durations are unchanged, and the selected translation is checked against every retained overlapping body interval. Static feasibility is unchanged because regions, routes and clearances are unchanged. The acceptance predicate gives $s^{*}\leq s_0$ and therefore $r^{*}\leq r_0$. Vehicle, crew and affected zone reservations end no later than before, and no conflicting same-resource successor was admitted during the old occupied interval. Atomic in-memory installation keeps the shortened logical intervals consistent with the revised physical return and event. The pose at the completion boundary agrees with the accepted stationary pose. If an earlier translation is unavailable, the unchanged schedule satisfies the conclusion.

The proposition applies only to the declared body representation and has no implication for global delay monotonicity, optimality, routing completeness or deadlock freedom. Earlier availability changes later ordering, with effects that differ across flights. Continuous three-dimensional separation of hoses, stairs, towbar bodies and personnel is outside the proposition's scope. The separately implemented export recheck tests software consistency while sharing source inputs, model assumptions and Shapely/GEOS with the planner. Operational assurance requires empirical validation and approved operating procedures.

**Proposition 2.** Under the assumptions of Proposition 1, every commitment and $c_i$ remain fixed. The repair operator is idempotent: $P(P(a_i,c_i),c_i)=P(a_i,c_i)$. The same operator is also fallback-stable under the unchanged state. If the first application returns $a_i$, every later application on the same state also returns $a_i$.

**Proof.** After an accepted repair, the revised suffix is conflict-free for every retained commitment and $s_i^{*}<s_i-10^{-8}$. A second scan from the same $c_i$ cannot return a start strictly below $s_i^{*}$ without intersecting a checked interval. The acceptance predicate requires strict improvement over the current start, so the operator retains $s_i^{*}$. If the first application rejects, no earlier admissible start exists under the unchanged state, and the same scan cannot create one.

## 5. Experimental design

### 5.1. Retained ten-method study

The retained study fixes source hashes, methods, random keys, factor cells, outcomes and stopping rules before the held-out seeds are evaluated. Development uses seeds 1700001–1700002, while a development boundary fixture uses seed 1700003. Main seed bundles 1750001–1750020 each define two fleet inventories and two conditions. The ten methods together produce 800 executions in the retained study. This study is reanalyzed without rerunning it, so the original protocol and raw exports remain the primary record.

The eight flights share four mapped remote stands within each simulated scenario. The four aircraft types are A319, A320, A321 and E195. One or two vehicles per category yield eight or sixteen GSE units and the same number of crews. Nominal and stress conditions alter the arrival window and travel factor. Table 3 lists the common inputs shared by these methods. Values are declared research parameters, not parameters fitted to Tianjin measurements. Common keyed draws preserve the association of generated task work across policies even when event orders diverge.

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

The primary contrast is repaired FIFO against unchanged static FIFO. Both use the same candidate-generation rules, routes, body definitions, speed factors, finite resources and observation boundary. The estimand is the total effect of enabling repair in the dynamic dispatch policy. Earlier returns change resource availability, first-proposal timestamps, candidate sets and task order; those changes are consequences of repair. The study does not isolate a pure physical-time-shift effect with decision sequences held fixed. Additional static methods are EDD, critical slack, nearest equipment, portfolio, random insertion, selected beam insertion, width-one beam and width-eight beam. Their parameters are fixed and are not retuned after outcomes are observed.

Candidates require an on-stand flight, completed predecessors, an available same-category crew and a compatible vehicle not in a current unavailability window. At most two vehicles are considered per task, ordered by home-to-aircraft distance and vehicle ID. FIFO uses the task timestamp stored at first base-proposal construction, followed by proposed service start, deadline and candidate identity. This stored first-proposal timestamp is not the task release time. Critical slack equals the deadline minus the proposed service start minus the remaining nominal critical-path duration from task $i$ through its descendants. It is computed before dispatch from nominal task durations and contains no realized work. Appendix Table S3 gives every ranking key and search boundary. Portfolio, random insertion and beam methods share a bounded pool of at most eight ready tasks with at most two vehicle alternatives each. The searched methods have a cap of sixteen complete forecasts, width four for the selected beam and flow weight 0.10. Equal caps on complete forecasts do not imply equal processor work.

Table 4. Compared decision mechanisms. All methods share complete-body admission rules.

| Method family | Dispatch decision | Accepted-trip revision | Comparison role |
|---|---|---|---|
| Static FIFO | First base-proposal timestamp | Original bounded return retained | Primary baseline |
| EDD, critical slack, nearest | Deadline, nominal critical-path slack or distance | Same fixed complete-trip reservation | Three secondary baselines |
| Portfolio, random, beam widths 1, 4, 8 | Bounded ready-set forecasts | Same fixed complete-trip reservation | Five secondary baselines |
| Repaired FIFO | Same FIFO ordering rule | Original suffix re-admitted after observed completion | Repair-enabled dynamic policy |

### 5.2. Policy-known bound study

The retained bound defines both the reservation and the realized-work cap. To examine deployable bound choices without future information, the M21 policy-known bound study sets both roles to $\lceil\lambda N_i\rceil$. Realized work is clipped at this integer-second bound, and the published reservation uses the same value. The study uses $λ=1.0$, 1.1, 1.2, 1.3, 1.4, 1.5 and 1.7, with twenty seed bundles and four cells. Using two methods per level gives 1,120 executions across the study. The work distribution changes with $λ$ because the cap changes. The study therefore compares policy packages, not a fixed-work causal effect of reservation alone. Every raw export is checked to confirm that the reservation equals the policy-known bound and that no task exceeds it.

A loosely scheduled boundary study uses four vehicles per category, eight stands, a 1,800 s arrival window, a 14,400 s schedule allowance and no unavailability windows. Applying levels 1.0, 1.2, 1.4 and 1.7 to twenty seed bundles gives 160 executions. It tests whether repair changes delay when all flights complete in both arms.

### 5.3. Release key, resource holds, horizon and cost

The retained FIFO key is endogenous because its first-proposal timestamp depends on resource availability. A corrected same-seed sensitivity study uses the nominal-longest-path release key $r_f+L_i$, where $r_f$ is the arrival time of flight $f(i)$. For task $i$, $L_i$ is computed recursively as the maximum predecessor release plus nominal predecessor duration, anchored at flight arrival. Both study arms use this same nominal-longest-path release key throughout. At every decision, the policy also evaluates the original key and records the disagreement rate. The study has twenty seeds, four cells and two methods, giving 160 executions. Task-level keys are independently recomputed from the exported task network.

Two resource-hold interventions use the same twenty seed bundles and four cells at $λ=1.7$. The crew-hold variant moves the suffix and releases vehicle and zone earlier but keeps the crew unavailable until the original return. The zone-hold variant moves the suffix and releases vehicle and crew earlier but keeps stand-zone bookings until the original return. Assignment-level and global reservation views are synchronized and checked for equality. The resource-hold intervention study yields 160 executions across its variants. Direct variant-versus-full-repair contrasts are reported alongside the corresponding variant-versus-static contrasts.

The fixed-input eight-hour continuation uses the same seeds, work draws, arrivals and six-hour unavailability-window rule as the retained study, then extends the horizon to 28,800 s. Its six-hour outputs are required to match the retained six-hour outputs before the eight-hour contrast is interpreted. The fixed-input eight-hour continuation yields 160 executions across its cells.

The cost study uses ten new seeds, four cells and two methods in one process, giving forty matched pairs with three timed repeats per pair. One untimed execution for each method is completed before timing begins. Pair order alternates between FIFO-first and repair-first within each pair and across repeats. Scene construction, event loop and body/resource/precedence/zone/record rechecks are timed separately. Export writing is excluded from the separately reported timing measurements. The result characterizes local overhead on the tested host and provides no hardware-general overhead model.

### 5.4. Outcomes and inference

The independent sampling unit for inference is a seed bundle. Flights, tasks and the four factor cells within a bundle share generated inputs and are not independent replicates. For each method, the four cell outcomes are averaged within each seed before inference over twenty seeds. The primary estimand is an equal-cell mixture, not a flight-weighted pooled mean. Completed-flight mean delay is the equal-cell mean of scenario-specific completed-flight means and is reported beside the completed count because the completed set changes.

The paired difference is defined as repaired FIFO minus static FIFO. Negative values favor repair for delay and positive values favor completion. A fixed-seed bootstrap uses 20,000 paired seed-bundle draws with replacement and percentile 95% limits [39, 40]. Marginal intervals likewise resample twenty seed means rather than 80 or 160 executions. Two-sided sign flips enumerate all $2^{20}$ patterns under null sign-exchangeability. The smallest attainable two-sided $p$ value is $2/2^{20}=1.91\times10^{-6}$. Values at that floor are reported with the same-sign seed count and are not used to rank effect strength. The pointwise limits are not simultaneous confidence bands. The percentile bootstrap is a small-sample approximation, and 20,000 draws do not increase the independent sample size.

The prespecified throughput criterion requires the lower completion-difference limit above zero, the upper completed-flight mean-delay difference below +10 min, and every declared recheck to pass. The 10 min margin is author-specified, not a field standard. Distance is reported as a descriptive outcome in this study. The eight non-FIFO secondary $J_H$ contrasts form the only Holm-adjusted family [41].
### 5.5. Geometric, resource and boundary verification

Every M21 run receives a body audit from the separately implemented exporter. Vehicle/crew capacity and precedence constraints are reconstructed independently by the exporter. Stand-zone intervals are independently reconstructed from assignment-level and global views, checked for endpoint agreement and scanned for same-zone overlap. Repair records are checked for suffix-duration preservation, non-delayed return, matching assignment records and suffix hashes. Reservations in the policy-known bound study are checked against the nominal bound and realized-work cap. All exported floating-point values are scanned to detect any nonfinite entries. The auditor uses a separate overlap predicate but shares source inputs, model assumptions and Shapely/GEOS with the production planner.

Targeted repair tests cover thirteen boundary checks, including a blocked early-withdrawal gap, fallback, resource/event synchronization and a no-slack intervention. The base implementation retains six adversarial geometry cases, 300 translator comparisons with a brute-force integer oracle and forty small incumbent tests. The entry point adds a final zone-overlap check because the original thirty-iteration constructor has no explicit exhaustion rejection. Replaying 1,200 retained and disjoint-seed transfer cases with the guard leaves the specified execution fields unchanged and rejects no retained proposal.

The Configuration A fault study injects vehicle-capacity overlap, crew double occupancy, stand-zone overlap and precedence violation into a retained export, with eight variants per class. It adds three cases each for nonfinite values, degenerate geometry, cross-view reservation mismatch and metadata/source-hash mismatch. Controls include the unchanged export, an independent valid export and a complete time translation of assignment, trajectory, reservation, event and final-state fields. Configuration B retains its four targeted classes in Appendix F. These constructed challenges measure detection of specified mutations only; they provide no estimate of incident prevalence, population sensitivity or false-positive rates.

## 6. Results

### 6.1. Completeness and recheck outcomes

The retained study contributed 800 main and 80 sensitivity executions, and the disjoint-seed transfer study contributed 320. M21 reanalyzed 1,760 corrected M20 executions: 1,120 policy-bound, 160 release-key, 160 boundary, 160 resource-hold, and 160 horizon. The single-process cost study added a further 240 timed executions. Every corrected M20 and repair-enabled M21 raw export passed body, resource, precedence, zone, repair-record, reservation-information, finite-value, and geometry-schema checks. The legacy archive was re-audited for resource, zone, repair-record and finite-value checks; recorded body-audit statuses were retained, not rerun. Superseded M19 release-key and zone-hold files were excluded from M21 conclusions.

The retained main study comprised 6,400 flight executions, 70,400 tasks, and 220,777 events. Recorded geometric audits inspected 1,956,862 declared body intervals. Across 80 repair runs, the logs recorded 6,963 observed-completion opportunities and 6,578 accepted repairs, recovering 1,133,025 vehicle seconds. The corrected ceiling-jump predicate was applied in all M21 runs. The Configuration A fault study detected all 44 constructed cases and accepted all three valid controls. The auditor detected each designed failure type on these executions; the tests provide no false-negative-rate estimate.

### 6.2. Retained policy effect and censoring decomposition

Table 5 and Fig. 4 reported all ten methods with seed-level marginal intervals. For horizon-penalized delay $J_H$, repaired FIFO had the lowest mean and completed the most flights. Total executed distance increased from 55.18 to 57.69 km as more work was completed. Distance per completion, calculated as mean total distance divided by mean completions, decreased from 8.92 to 7.69 km. Distance per completion is a workload-specific ratio and provides no comprehensive airport-efficiency measure. The results show the workload-specific trade-off: more completed work and less distance per completion.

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

The primary repaired-minus-static contrast was −25.431 min in $J_H$, with a paired 95% interval [−27.615, −23.300] and a sign-flip $p$ value at the enumeration floor. All twenty paired seed differences consistently favored the repaired FIFO policy. Modeled stand-service completions differed by +1.3125 per scenario [1.1500, 1.5000], with all twenty differences positive. Completed-flight mean delay differed by −3.632 min, with its paired interval [−7.106, +0.021]. The interval included zero, and the sign-flip $p$ value was 0.0667. The prespecified throughput criterion was met; the six-hour punctuality criterion was not met because the delay interval included zero.

![Fig. 4. All ten methods in the retained study. Marginal intervals resample twenty seed means, retaining the four related cells together. Completed-flight mean delay is shown separately because the completed set changes. Repaired FIFO is a repair-enabled dynamic policy; its ordering rule remains FIFO. Marginal overlap does not constitute a paired significance test.](../03_图表/figures_M21/Fig4_Ten_Methods.png)

$J_H$ combined completed-flight lateness with a penalty for unfinished flights. For static FIFO, the six-hour 192.10 min comprised 125.96 min from completed flights and 66.13 min from censoring. For repaired FIFO, the completed component increased by 22.37 min to 148.34 min as more flights were included. The censoring component decreased by 47.80 min to 18.33 min. Accordingly, the censoring component supplied the net 25.43 min gain. Completed-flight mean delay changed by −3.63 min, with an interval including zero. The six-hour result supports a throughput claim only; the completed-flight delay interval includes zero.

The repair effect differed across operating cells. All twenty seed-level $J_H$ contrasts favored repair in three cells; one contrast favored static FIFO in the two-vehicle stress cell. However, completed-flight mean delay worsened in the one-vehicle stress cell by +10.78 min [3.67, 18.06]. Across the 80 seed-by-cell outcomes, 45 completed-flight means improved and 35 worsened. The one-vehicle stress cell exceeded the prespecified delay margin, so the equal-cell analysis does not satisfy non-inferiority in every operating cell. Appendix Table S4 reported the contrasts for all four operating cells.

### 6.3. Fixed-input horizon continuation

Table 6 and Fig. 5 showed the retained three-, four-, and six-hour results and the corrected eight-hour continuation. The fixed-input eight-hour continuation reproduced the retained six-hour means exactly before extending the horizon. At eight hours, $J_H$ differed by −33.40 min [−36.11, −30.60], and completed-flight mean delay differed by −33.09 min [−35.77, −30.36]. At eight hours, completed sets were identical in all but one seed pair. This continuation remained a result of the same synthetic input process, not a field observation.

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

![Fig. 5. Horizon sensitivity and six-hour decomposition. Panel (a) reports paired repaired-minus-static $J_H$ at 3, 4 and 6 h from the retained study and at 8 h from the fixed-input continuation. Panel (b) splits the six-hour $J_H$ into completed-flight and censoring components. The completed component rises because more flights are included; the censoring component supplies the net gain.](../03_图表/figures_M21/Fig5_Horizon_Decomposition.png)

### 6.4. Policy-known bound and boundary studies

Table 7 and Fig. 6 reported the policy-known bound study. Because the integer-second work cap and published reservation both equaled $\lceil\lambda N_i\rceil$, the comparison did not use realized work to construct a reservation. The comparison contrasted deployable policy packages with different work distributions. The results described how the repair effect changed with the conservative bound. The comparison changes the work cap and reservation together and therefore does not isolate a fixed-work reservation-only effect.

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

![Fig. 6. Policy-known bound study. Panels show seed-level mean $J_H$ and modeled stand-service completions at six hours. The integer-second work cap and published bound both equal $\lceil\lambda N_i\rceil$. Bands are pointwise 95% bootstrap intervals over twenty seed bundles. No realized-work upper envelope is used in these comparisons.](../03_图表/figures_M21/Fig6_Policy_Bound.png)

In the loosely scheduled boundary study, all eight flights completed in both arms at every level. Repair changed $J_H$ (min) by −1.22 [−2.94, +0.35] at $λ=1.0$, −2.23 [−4.32, −0.20] at $λ=1.2$, −4.71 [−6.12, −3.37] at $λ=1.4$, and −10.33 [−12.51, −7.91] at $λ=1.7$. Completion differences were zero at every level. The interval at the lowest bound included zero; the other three excluded zero.

Across the saturated policy-bound levels, the repaired-minus-static $J_H$ contrast increased in magnitude from −2.13 min at $λ=1.0$ to −25.43 min at $λ=1.7$. The completion interval included zero at $λ=1.0$ (+0.0875 [−0.0125, +0.1875]) and excluded zero at $λ=1.7$ (+1.3125 [1.1500, 1.5000]). Static FIFO at $λ=1.0$ had a lower mean $J_H$ (162.48 min) than repaired FIFO at $λ=1.2$ (163.39 min). The results define a bound-dependent policy trade-off within this workload rather than a universal policy ranking.

### 6.5. Release-key, resource-hold and transfer robustness

The corrected nominal-longest-path release key changed the selected candidate at 1,322 of 13,380 decisions (9.88%). Under this key, repair changed $J_H$ by −23.48 min [−25.71, −21.29] and completions by +0.925 [0.738, 1.113]. This same-seed sensitivity analysis shows that the effect persists under the specified release key, with no independent seed replication.

In the resource-hold intervention analysis, crew hold reduced the $J_H$ benefit from −25.43 to −7.76 min and the completion benefit from +1.3125 to +0.2625. Zone hold reduced these benefits to −17.30 min and +0.975. Full repair outperformed crew hold by 17.67 min and 1.050 completions, and it outperformed zone hold by 8.13 min and 0.338 completions. Both release channels therefore contributed in this workload, with crew hold producing the larger loss. These intervention contrasts identify crew and zone release as workload-specific contributors, without identifying a general mediation effect or a field-validated release rule.

The disjoint-seed transfer study provides transfer evidence within the synthetic generator. Repaired EDD changed $J_H$ by −25.65 min [−28.40, −23.12] and completions by +1.200 [1.038, 1.388]. Repaired nearest changed $J_H$ by −25.67 min [−27.91, −23.63] and completions by +0.800 [0.663, 0.950]. All twenty seed-level $J_H$ differences favored repair for both rules. These were within-rule repair contrasts on new seeds, not comparisons of repaired policy packages against different static rules.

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

![Fig. 7. Paired robustness contrasts. Panel (a) reports paired repaired-minus-static $J_H$ for retained FIFO, the corrected nominal-longest-path release key, and disjoint-seed EDD/nearest transfer. Panel (b) reports corresponding completion differences, and panel (c) reports retained distance per completion. Intervals are paired 95% bootstrap percentile intervals over twenty seed bundles. The key study shares seeds with the retained study, whereas transfer uses disjoint seeds.](../03_图表/figures_M21/Fig7_Paired_Effects.png)

### 6.6. Process and resource outcomes

Fig. 8 showed when completion and backlog differences emerged in the retained records. At six hours, mean completed service tasks increased from 83.25 to 87.04 out of 88. Unfinished arrived-flight work decreased from 4.75 to 0.96 tasks per scenario. The flight curves ended at the same 6.1875 and 7.5000 completions as Table 5. The 21.21% increase applies to the eight-flight workload and provides no steady-state airport-capacity estimate.

![Fig. 8. Event-prefix process outcomes for static and repaired FIFO. Panels show completed flights, completed service tasks, and unfinished tasks belonging to arrived flights. Each curve averages four cells within each of twenty seed bundles. Shading gives pointwise seed-level 95% bootstrap intervals from the same 160 retained records. Events are sampled on a 60 s grid without smoothing or extra simulated trials.](../03_图表/figures_M21/Fig8_Process_Outcomes.png)

Fig. 9 distinguished committed equipment, active service, and accepted return-time recovery. At the horizon, mean committed-fleet fraction was 15.55% under static FIFO and 4.06% under repaired FIFO, while the repaired arm completed more work. The recorded cumulative return-time recovery reached 3.9341 vehicle-hours per repaired-FIFO scenario. These values summed individual return-time advancements; overlapping reductions were not additive airport elapsed-time savings.

![Fig. 9. Resource dynamics reconstructed from observed event prefixes. Panel (a) shows fleet fraction committed between dispatch and actual return; panel (b) isolates service start to observed work completion; panel (c) accumulates accepted return-time advancement. Curves and pointwise bands use the same seed bundles as Fig. 8. Recovered vehicle-hours are not equivalent to flight-delay or processor-time savings.](../03_图表/figures_M21/Fig9_Resource_Dynamics.png)

### 6.7. Single-process computational cost

Table 9 reported the warmed, alternating-order, single-process computational cost study. The median paired total-time ratio and interquartile range summarized forty local pairs, using the median of three repeats within each pair. Event-loop time and recheck time were reported separately because both arms included the same export-recheck stages. The eight-flight cost study characterizes local overhead only. The main computational costs arose from repeated forbidden-interval construction and scanning, replacement-index copying, and pairwise future-interval checks. Their cost grew with the number of accepted commitments and candidate conflicts. Configuration B's 120-stand check measures execution without repair and provides no repair-enabled scaling estimate.

Table 9. Single-process, warmed, alternating-order cost measurement on forty matched pairs.

| Component | Static median (s) | Repaired median (s) | Ratio |
|---|---|---|---|
| Scene construction | 0.027 | 0.026 | 0.99 |
| Event loop | 1.111 | 1.696 | 1.53 |
| Export rechecks | 1.868 | 1.886 | 1.01 |
| Total (ratio of medians) | 2.978 | 3.667 | 1.23 |
| Median paired total ratio | — | — | 1.216 [1.195, 1.255] IQR |

### 6.8. Implementation verification with numerical full-cycle replay

The repair policy evidence and full-cycle implementation were kept separate. Configuration B used offline durations, finite local equipment, and sampled source geometry. Configuration B provides no repair-performance or airport-capacity estimate. It demonstrates execution, export, and replay of the same reservation-calendar contract through arrival taxi, optional tow-in, connected service, pushback, departure taxi, and simplified takeoff roll. Fig. 10 compared occupancy and phase intervals in the three diagnostic cases. Fig. 11 showed six stages of one retained numerical flight replay. Fig. 12 showed the mapped ten-stand and designed 120-stand renderer views. Figures 11 and 12 are numerical renderer captures, not airport photographs; none of these figures is an independent policy replication.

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

![Fig. 10. Configuration B full-cycle diagnostic cases. Panel (a) shows active-aircraft counts for Mixed16, Mapped10, and Capacity120. Panel (b) shows phase intervals for the sixteen-flight laboratory case. The diagnostic cases differ in geometry, resources, and information structure. They are not competing policies or evidence of repair-enabled scaling.](../03_图表/figures_M21/Fig10_Full_Cycle_Cases.png)

![Fig. 11. Six-stage numerical replay of flight F0008 in the sixteen-flight research layout: arrival taxi, optional tow-in, connected ground service, pushback, departure taxi, and simplified takeoff roll. Stage times come from the retained trace. Camera and overlay changes do not alter the recorded body poses. These are numerical renderer captures, not airport photographs or new performance replications.](../03_图表/figures_M21/Fig11_Flight_Stage_Replay.png)

![Fig. 12. Numerical renderer views of the modeled scenes. Panel (a) shows the Mapped10 Configuration B diagnostic case. Panel (b) shows the designed Capacity120 execution-stress case for Configuration B. The renderer views document modeled scene construction and occupancy. They are not operational performance comparisons or evidence of airport procedures.](../03_图表/figures_M21/Fig12_Renderer_Views.png)

### 6.9. Repair-enabled scaling

The eight-flight cost study characterizes local overhead only. We therefore repeated the paired FIFO/repair comparison at 8, 16, 32, and 64 flights on four stands, using ten disjoint seed bundles and the same four inventory-condition cells. The policy-known multiplier remained fixed at $λ=1.7$. The study recorded event-loop time, peak queue length, peak dynamic-interval count, process peak RSS, repair acceptance and fallback, and fixed-horizon outcomes. The study measures computational feasibility only and provides no airport-capacity estimate.

Table 11. Repair-enabled scaling on four stands. Each size has ten disjoint seed bundles, four cells and two methods (80 runs). Values are p50/p95 unless marked as means.

| Flights | Runtime p50/p95 (s) | Peak queue p50/p95 | Peak intervals p50/p95 | RSS p50/p95 (MB) | Completed mean | Censored mean | J_H mean (min) | Acceptance | Fallback |
|---|---|---|---|---|---|---|---|---|---|
| 8 | 27.70 / 40.93 | 20.5 / 27.0 | 2391 / 2574 | 80.5 / 83.2 | 6.91 | 1.09 | 179.00 | 95.24% | 4.76% |
| 16 | 29.54 / 46.13 | 23.5 / 27.0 | 2778 / 3529 | 81.6 / 86.4 | 6.71 | 9.29 | 237.41 | 94.43% | 5.57% |
| 32 | 30.45 / 44.99 | 35.5 / 40.1 | 2780 / 3495 | 82.3 / 86.2 | 6.79 | 25.21 | 265.48 | 94.03% | 5.97% |
| 64 | 30.51 / 45.08 | 67.0 / 69.0 | 2731 / 3494 | 83.0 / 86.8 | 6.71 | 57.29 | 280.10 | 94.24% | 5.76% |

![Fig. 13. Repair-enabled scaling on four stands. Panel (a) shows engine-loop time, with observed run ranges. Panel (b) shows peak dynamic-interval counts and observed ranges. Panel (c) shows mean completed flights by six hours. Each size uses ten disjoint seed bundles, four cells and two methods. The runtime log2(N) slope is descriptive, not an asymptotic complexity claim.](../03_图表/figures_M21/Fig13_Repair_Scaling.png)

## 7. Discussion

### 7.1. Interpretation and relation to prior work

Within the declared synthetic workload, enabling completion-conditioned suffix repair in the static FIFO policy increased fixed-horizon modeled stand-service completions and reduced horizon-penalized delay $J_H$. The six-hour improvement was driven by reduced censoring, partly offset by a higher completed-flight component of $J_H$. The fixed-input eight-hour continuation shows lower mean delay among completed flights. The corrected nominal-longest-path release key and disjoint-seed EDD/nearest transfer show that the effect is not specific to the original first-proposal timestamp or the FIFO dispatch rule.

The contribution differs from reactive project repair and MAPF-POST in what is revised. The method does not optimize a remaining activity schedule or a set of agent paths. It revises only the original unexecuted suffix of an accepted complete equipment trip, while freezing the executed prefix and every other commitment. This restriction supports the local invariant, idempotence and fallback argument. It also limits recoverable capacity because routes and other trips cannot be revised jointly. The study therefore supplies a checkable local mechanism; superiority to global rescheduling is outside the evidence.

The policy-known bound study removes realized-work information from the superseded M19 reservation rule. Because the work cap and reservation change together, it compares policy packages rather than isolating reservation slack. The boundary and resource-hold studies show that the benefit varies with congestion and the assumed crew-release rule. In particular, the crew-hold contrast prevents the main throughput result from being interpreted independently of the one-crew-per-vehicle, return-boundary release convention.

### 7.2. Scope and limits of the export recheck

The separately implemented exporter verifies the declared body, resource, precedence and zone predicates on the tested runs. Assignment-level and global zone views are synchronized, repair records carry suffix hashes, and policy-bound reservations are checked to ensure that no realized-work upper envelope is used. These checks test software consistency and provide an auditable record of the repaired export.

The export recheck verifies implementation consistency within the declared model; operational safety requires separate validation. The planner and rechecker share source meshes, dimensions, model assumptions, and the Shapely/GEOS library [38]. The rechecker is implemented within the same project and provides no third-party certification. The fault study measures detection of constructed mutations only and provides no estimate of natural incident prevalence or diagnostic sensitivity. Clause-level conformity with MH/T 6131-2024 is outside the validation scope. The evidence establishes satisfaction of the declared modeled predicates on the tested executions.

### 7.3. Limitations and resolving tests

The operational claim is bounded by synthetic inputs and a selected task network. Arrivals, work, unavailability windows and procedural times are declared rather than measured. Each task returns to a private home, one crew is assigned per vehicle, fueling and boarding are serialized, and important turnaround activities are omitted. The eight-flight, four-stand layout is structurally congested, although repair-enabled scaling extends the computational check to 64 flights. These choices determine effect magnitude and resource attribution within the model. The study provides no airport-capacity estimate, no validation of Tianjin procedures and no deployment assessment. Appendix J specifies the authorized operational data, quality checks, operational calibration and held-out validation needed to test transportability.

The geometric claim is bounded by planar envelopes and sampled motion. Body expansion, rotation envelopes and temporal guards are engineering assumptions, not certified safety margins. The source-derived service-clearance geometry is not an approved aircraft service interface. Continuous hose, personnel, jet-blast and articulated-equipment separation are outside the model. An operational-safety claim requires a state-based docking and service interlock model mapped to approved procedures and accounting for uncertainty in pose and clearance.

The inferential claim is bounded by twenty seed bundles and the synthetic generator. The release-key, resource-hold, boundary and horizon sensitivity studies reuse the same common-random-number bundles and provide no independent replication. The disjoint-seed transfer study provides transfer evidence within the same generator. The sign-flip floor prevents fine discrimination among same-sign contrasts. A preregistered transfer on independently calibrated demand and resource distributions is required to test transportability beyond the declared generator.

The computational results are specific to the tested implementation and host. Cost timing comes from one process on one host, and compiler measurements use repeated local blocks rather than independent hardware samples. Across N=8–64, median engine-loop time changed from 27.70 to 30.51 s and the pooled log2(N) slope was 0.936. All 320 runs passed the seven declared audits; repair acceptance was 94.45% and fallback was 5.55%. The 64-flight scenarios were computationally feasible but highly censored at the six-hour evaluation horizon. The repair-enabled scaling study measures computational feasibility across the tested sizes and identifies implementation bottlenecks; it provides no airport-capacity scaling or hardware-independent overhead estimate.

## 8. Conclusions

Completion-conditioned suffix repair recovers unused accepted GSE reservation time while freezing the executed prefix and preserving modeled separation under stated assumptions. Its contribution is a local, checkable repair mechanism for the declared synthetic model, not evidence of superiority to global rescheduling.

In the paired eight-flight, four-stand static FIFO and repaired FIFO study, six-hour modeled stand-service completions rose from 6.19 to 7.50 and $J_H$ fell by 25.4 min. Reduced censoring drove the six-hour net gain, while an increase in the completed-flight component of $J_H$ partly offset it. Completed-flight mean delay changed by −3.6 min, with an interval including zero. In the fixed-input eight-hour continuation, completed-flight mean delay was 33.1 min lower. The corrected nominal-longest-path release key and disjoint-seed EDD/nearest transfer preserved the direction of the effect. The policy-known bound, boundary and resource-hold studies quantified variation in the benefit with congestion, the reservation bound and the assumed crew-release rule. The repair-enabled scaling study completed 320/320 audited runs up to 64 flights; the largest scenarios remained computationally feasible but highly censored at six hours.

The findings apply to the declared synthetic model and its stated assumptions. They provide no estimate of real airport capacity, operational safety or superiority to global rescheduling. Transportability requires the authorized operational data, quality checks, operational calibration and held-out validation specified in Appendix J.

## Funding

Supported by the Fundamental Research Funds for the Central Universities, No. 3122026046, and the Graduate Research and Innovation Project of Civil Aviation University of China, No. 2025YJSKC09102.

## CRediT authorship contribution statement

Aoxin Xiong: Conceptualization; Methodology; Software; Validation; Formal analysis; Investigation; Visualization; Writing – original draft. Wei Zhang: Conceptualization; Supervision; Funding acquisition; Project administration; Resources; Writing – review & editing.

## Declaration of competing interest

The authors declare that they have no known competing financial interests or personal relationships relevant to the work reported in this paper.

## Data and code availability

Operational inputs are synthetic. The M21 reproducibility package contains retained and corrected per-run rows, representative raw exports, portable study runners, analysis scripts, source meshes and licenses. It also contains compiler code, the benchmark driver, the Configuration B engine, numerical scenes, fault records, repair-event audits and SHA-256 manifests. No confidential airport operating records were used. All supplementary definitions, tables, figures and reproducibility details are included as appendices in this manuscript rather than as a separate supplementary file. The compact submission archive supports inspection and table-row reanalysis. The full legacy raw archive, corrected M20/M21 raw archives and licensed source assets are supplied separately because of their size. The authors will deposit versioned code, derived data and legally redistributable assets in a public repository and add the DOI at proof stage. Appendices G and K state exactly which artifacts are included, which are separate and which claims each artifact supports rebuilding.

## Declaration of generative AI and AI-assisted technologies

During preparation of this work, the authors used AI-assisted desktop tools for manuscript organization, language revision, code development, experiment orchestration, literature checks, analysis scripts and figure-layout code. The authors reviewed and edited the content as needed and take full responsibility for the publication. Numerical results were computed by executable simulation and analysis programs from retained inputs. Data plots use those numerical records, and scene images are captures of the numerical renderer.

## Acknowledgements

The authors thank the developers of the open-source geospatial and mesh libraries used in this study. Public map data are © OpenStreetMap contributors under the Open Database License.

## References

[1] S. Padrón, D. Guimarans, J.J. Ramos, S. Fitouri-Trabelsi, A bi-objective approach for scheduling ground-handling vehicles in airports, *Computers & Operations Research* 71 (2016) 34–53. https://doi.org/10.1016/j.cor.2015.12.010.

[2] D. Guimarans, S. Padrón, A stochastic approach for planning airport ground support resources, *International Transactions in Operational Research* 29(6) (2022) 3316–3345. https://doi.org/10.1111/itor.13104.

[3] Y.S. Gök, S. Padrón, M. Tomasella, D. Guimarans, C. Ozturk, Constraint-based robust planning and scheduling of airport apron operations through simheuristics, *Annals of Operations Research* 320(2) (2023) 795–830. https://doi.org/10.1007/s10479-022-04547-0.

[4] J. Zhou, Y. Wu, Z. Cao, W. Song, J. Zhang, Z. Chen, Learning large neighborhood search for vehicle routing in airport ground handling, *IEEE Transactions on Knowledge and Data Engineering* 35(9) (2023) 9769–9782. https://doi.org/10.1109/tkde.2023.3249799.

[5] P. Zhou, Y. Shen, Y. Zheng, Y. Zheng, B. Guo, Y. Du, A comprehensive review of ground support equipment scheduling for aircraft ground handling services, *Transportation Research Part E: Logistics and Transportation Review* 203 (2025) 104341. https://doi.org/10.1016/j.tre.2025.104341.

[6] D. Bao, Z. Chen, D. Kang, Proactive real-time scheduling method for apron service vehicles based on mixed strategies, *Computers & Industrial Engineering* 192 (2024) 110182. https://doi.org/10.1016/j.cie.2024.110182.

[7] Z. Cai, W. Gao, R. Feng, Y. Li, M. Xu, Benchmark for the scheduling problems of airport ground support operations and a case study, *Applied Soft Computing* 169 (2025) 112555. https://doi.org/10.1016/j.asoc.2024.112555.

[8] D. Bao, Z. Chen, D. Kang, J. Zhou, Real-time disruption recovery method for apron vehicles based on stability, *Journal of Air Transport Management* 131 (2026) 102915. https://doi.org/10.1016/j.jairtraman.2025.102915.

[9] M. van der Zwan, G. Ermiş, A. Sharpanskykh, Multi-agent task allocation and path planning for autonomous ground support equipment, *Journal of Air Transport Management* 129 (2025) 102855. https://doi.org/10.1016/j.jairtraman.2025.102855.

[10] D. Silver, Cooperative pathfinding, *Proceedings of the AAAI Conference on Artificial Intelligence and Interactive Digital Entertainment* 1(1) (2005) 117–122. https://doi.org/10.1609/aiide.v1i1.18726.

[11] M. Phillips, M. Likhachev, SIPP: Safe interval path planning for dynamic environments, in: *2011 IEEE International Conference on Robotics and Automation*, IEEE, 2011, pp. 5628–5635. https://doi.org/10.1109/icra.2011.5980306.

[12] H. Ma, D. Harabor, P.J. Stuckey, J. Li, S. Koenig, Searching with consistent prioritization for multi-agent path finding, *Proceedings of the AAAI Conference on Artificial Intelligence* 33(1) (2019) 7643–7650. https://doi.org/10.1609/aaai.v33i01.33017643.

[13] S. Wang, V. Bulitko, T. Huang, S. Koenig, M. Stern, Synthesized priority planning formulae for multi-agent pathfinding, *Proceedings of the AAAI Conference on Artificial Intelligence and Interactive Digital Entertainment* 19(1) (2023) 360–369. https://doi.org/10.1609/aiide.v19i1.27532.

[14] K. Zhang, J. Mao, M. Chen, H. Wu, S. Zhang, R. Li, Multi-agent priority gaming for path planning in chain-like blocking situation, *Advanced Engineering Informatics* 61 (2024) 102523. https://doi.org/10.1016/j.aei.2024.102523.

[15] A.M. Campbell, M. Savelsbergh, Efficient insertion heuristics for vehicle routing and scheduling problems, *Transportation Science* 38(3) (2004) 369–378. https://doi.org/10.1287/trsc.1030.0046.

[16] D. Fleckenstein, R. Klein, V. Klein, C. Steinhardt, On the concept of opportunity cost in integrated demand management and vehicle routing, *Transportation Science* (2024), published online 20 December 2024. https://doi.org/10.1287/trsc.2024.0644.

[17] S. Van de Vonder, E. Demeulemeester, W. Herroelen, Proactive heuristic procedures for robust project scheduling: An experimental analysis, *European Journal of Operational Research* 189(3) (2008) 723–733. https://doi.org/10.1016/j.ejor.2006.10.061.

[18] A. Tighazoui, C. Sauvey, N. Sauer, Predictive-reactive strategy for identical parallel machine rescheduling, *Computers & Operations Research* 134 (2021) 105372. https://doi.org/10.1016/j.cor.2021.105372.

[19] W. Hoenig, T.K. Kumar, T. Cohen, H. Ma, H. Xu, N. Ayanian, S. Koenig, Multi-agent path finding with kinematic constraints, *Proceedings of the International Conference on Automated Planning and Scheduling* 26(1) (2016) 477–485. https://doi.org/10.1609/icaps.v26i1.13796.

[20] J. Conde, A. Munoz-Arcentales, A. Romero, J. Rojo, J. Salvachúa, G. Huecas, Á. Alonso, Applying digital twins for the management of information in turnaround event operations in commercial airports, *Advanced Engineering Informatics* 54 (2022) 101723. https://doi.org/10.1016/j.aei.2022.101723.

[21] Q. Luo, H. Liu, C. Liu, Q. Deng, Multi-strategy cooperative scheduling for airport specialized vehicles based on digital twins, *Scientific Reports* 14(1) (2024) 15533. https://doi.org/10.1038/s41598-024-66350-0.

[22] C. Liu, Y. Zhang, Y. Chen, S. Liu, S. Hu, Q. Luo, L. Chen, Digital twin-enabled delay diagnosis traceability and propagation process for airport flight ground service, *International Journal of Intelligent Systems* 2024(1) (2024) 7458758. https://doi.org/10.1155/int/7458758.

[23] J.P. Bertucci, M. Salazar, T. Hofman, Optimizing airport electric ground support fleets with digital-twin-guided predictive control, arXiv:2610.26270v1, preprint, 2026. https://arxiv.org/abs/2610.26270.

[24] X. Dong, T. Tang, Y. Dong, X. Zhao, Research on boarding strategy optimization using multi-agent reinforcement learning based on spatio-temporal graph attention, *Simulation Modelling Practice and Theory* 150 (2026) 103296. https://doi.org/10.1016/j.simpat.2026.103296.

[25] J. Zhang, L. Jia, L. Chen, Z. Qi, T.-Q. Tang, A fuzzy cellular automata framework for modeling pedestrian–vehicle interactions at airport departure curbsides, *Simulation Modelling Practice and Theory* 150 (2026) 103300. https://doi.org/10.1016/j.simpat.2026.103300.

[26] M. Brunetti, E. Lalla-Ruiz, M. Mes, A discrete-event simulation framework for smart logistics nodes with agent-based control of hub-to-hub transport, *Simulation Modelling Practice and Theory* 150 (2026) 103284. https://doi.org/10.1016/j.simpat.2026.103284.

[27] R.G. Sargent, Verification and validation of simulation models, *Journal of Simulation* 7(1) (2013) 12–24. https://doi.org/10.1057/jos.2012.20.

[28] Airbus, Aircraft characteristics: A320, Airbus Customer Care, 2026. https://www.aircraft.airbus.com/en/customer-care/fleet-wide-care/airport-operations-and-aircraft-characteristics/aircraft-characteristics (accessed 23 November 2026).

[29] [dataset] OpenStreetMap contributors, Tianjin Binhai Airport mapped features, Overpass snapshot timestamp 2026-10-24T16:26:05Z, downloaded 2026-10-24T16:27:13Z, retained query SHA256 cbc834da0d4444917aba62f16a8d2f9af5cfb3988bdbf7e5913ff580ff9c6630, Open Database License 1.0. https://www.openstreetmap.org/copyright; https://opendatacommons.org/licenses/odbl/1-0/.

[30] FlightGear A320-family contributors, A320-family aircraft and service models, commit fec1ecba767c8fffd145337b27012e89c01e3ade. https://github.com/legoboyvdlp/A320-family/tree/fec1ecba767c8fffd145337b27012e89c01e3ade.

[31] FlightGear contributors, FlightGear data, version 1:2020.3.16+dfsg-1, Cobus 3000 and EDDT FollowMe source models, Debian Sources. https://sources.debian.org/src/flightgear-data/1%3A2020.3.16%2Bdfsg-1/Scenery/Models/Airport/Vehicle/Cobus_3000.ac/; https://sources.debian.org/src/flightgear-data/1%3A2020.3.16%2Bdfsg-1/Scenery/Models/Airport/Vehicle/EDDT-FollowMe.ac/ (accessed 25 November 2026).

[32] FlightGear data contributors, FGDATA AI aircraft models, commit e41d83b90f80b88b28a2027aa9caa6e02ae0d64a. https://github.com/FGDATA/fgdata/tree/e41d83b90f80b88b28a2027aa9caa6e02ae0d64a.

[33] B. Li, L. Wang, Z. Xing, Q. Luo, Performance evaluation of multiflight ground handling process, *Aerospace* 9(5) (2022) 273. https://doi.org/10.3390/aerospace9050273.

[34] W. Kritzinger, M. Karner, G. Traar, J. Henjes, W. Sihn, Digital Twin in manufacturing: A categorical literature review and classification, *IFAC-PapersOnLine* 51(11) (2018) 1016–1022. https://doi.org/10.1016/j.ifacol.2018.08.474.

[35] Nigerian Civil Aviation Authority, Ground operations procedure, in: *Operations Aviation Safety Inspector Guide*, Chapter 34, Revision 02, 1 September 2023, Section 11.3. https://ncaa.gov.ng/media/bwxfpa0d/chapter-34-ground-operations-procedure_amended_01092023.pdf.

[36] European Union Aviation Safety Agency, *Easy Access Rules for Ground Handling*, November 2025 edition, GH.OPS.305. https://www.easa.europa.eu/en/document-library/easy-access-rules/online-publications/easy-access-rules-ground-handling.

[37] Civil Aviation Administration of China, *Technical requirements for safe docking of aircraft ground service equipment*, MH/T 6131-2024, issued 8 November 2024, effective 1 December 2024. https://www.caac.gov.cn/XXGK/XXGK/BZGF/HYBZ/202411/P020241111523302486219.pdf.

[38] Shapely developers, *Shapely 2.1.2 Documentation*, 2025. https://shapely.readthedocs.io/en/2.1.2/.

[39] B. Efron, Bootstrap methods: Another look at the jackknife, *The Annals of Statistics* 7(1) (1979) 1–26. https://doi.org/10.1214/aos/1176344552.

[40] A.M. Law, *Simulation Modeling and Analysis*, fifth ed., McGraw-Hill, New York, 2015.

[41] S. Holm, A simple sequentially rejective multiple test procedure, *Scandinavian Journal of Statistics* 6(2) (1979) 65–70. https://www.jstor.org/stable/4615733.

## Appendices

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
