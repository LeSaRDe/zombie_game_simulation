# TASK 3: Decision-Making Modeling Proposal

**Status: proposed for review; implementation and training are not authorized by this document.**

Prepared on November 29, 2026, for the current step in [the project plan](zombie_game_plans.md#task-3-decision-making-modeling-for-humans-and-zombies). This proposal covers model selection, objectives, emergent behavior, training, evaluation, resources, ontology compatibility, and the framework changes needed to support them.

## 1. Recommended decision

Build **two deployable recurrent policies: one Human policy and one Zombie policy**. Within each species, share learned parameters across individuals and condition decisions on role, capabilities, current local observations, and each individual's private history. Train with a **recurrent MAPPO-derived algorithm**, using centralized value estimation during training and strictly local decision-making during simulation. Compare it with recurrent independent PPO (IPPO), the existing utility policies, and the existing heuristic-assisted PPO example. Use historical opponents during training to reduce forgetting and over-specialization.

The recommendation is a starting hypothesis supported by existing multi-agent RL research and this framework's interfaces. It is not a claim that one algorithm is universally state of the art or guaranteed to be best for this game. In particular, the event-driven timing, conversion, competing factions, and mixture of individual and cohort objectives require adaptations and direct experiments beyond published cooperative MAPPO benchmarks. [MAPPO paper](https://arxiv.org/abs/2103.01955).

Use an observation-only action proposal system without tactical utility scores for the principal emergence experiments. Roles grant capabilities; the learner must discover when to use them, whom to cooperate with, and whether grouping helps. Do not reward proximity, group size, formations, or role diversity in the principal experiment.

Start with small, informative worlds on the available machine. Establish simulation throughput, learning correctness, and history-storage costs before authorizing larger decision budgets. A GPU is an optional acceleration path after profiling, not a prerequisite for the first implementation or a solution to simulator I/O costs.

**Confirmed user preferences:** use the current machine for initial training, with GPU/cloud scaling optional, and lead with cohort survival balanced with individual survival. These preferences were confirmed on November 29, 2026. The precise reward weights, decision budgets and implementation plan below remain proposed for review. The alternative objective regimes remain part of the scientific design.

## 2. What the existing framework already provides

The proposal builds on a substantial implemented simulator, rather than proposing another simulator.

| Existing capability | Verified location | Consequence for TASK 3 |
| --- | --- | --- |
| Typed policies return an action and private memory from a detached local observation | [modeling.py](../src/zombie_sim/modeling.py), `ObjectDecisionModel` | New actors can use an existing integration contract. |
| Human and Zombie model assignments, role applicability, registry metadata and versioning | [model_catalog.py](../src/zombie_sim/model_catalog.py), [MODELS.md](../docs/MODELS.md) | Two species policies fit the present scenario and GUI model-selection design. |
| Conversion preserves identity but retires Human memory and assigns the configured Zombie model | [lifecycle.py](../src/zombie_sim/game_rules/lifecycle.py), `ConversionRules` | Training must distinguish persistent identity from controller episode. |
| Continuous/event-driven execution, equal-time arbitration, local observations, durable history | [ontology](../ontology/zombie_game_ontology_v0.1.md), [ARCHITECTURE.md](../docs/ARCHITECTURE.md) | RL must adapt to these semantics, including unequal action durations. |
| A recurrent candidate-scoring PPO implementation, imitation example, reward accounting, Gymnasium and PettingZoo AEC adapters | [learning.py](../src/zombie_sim/learning.py), [TRAINING.md](../docs/TRAINING.md) | Useful compatibility and engineering baselines already exist. |
| Injectable training/evaluation backends | [training_pipeline.py](../src/zombie_sim/training_pipeline.py) | Add a versioned backend without replacing the historical PPO implementation. |
| Recorded observations, events, fixed/dynamic cohorts and analysis infrastructure | [measurements.py](../src/zombie_sim/measurements.py), [cohort_survival.py](../src/zombie_sim/cohort_survival.py) | Extend measurements for scientific outcomes and functional cooperation. |

The current trainer controls one selected identity, normally the lexicographically first living member of the selected species, against frozen configured policies. Its value head uses the local encoding. It does not implement joint cohort training, a centralized critic, or an opponent league. Its learned encoder uses 32 context features, heuristic candidate features including utility score, and the first 128 generated candidates. These are properties of the current example, not evidence of a failed multi-agent implementation.

The recorded 4,096-decision smoke training run verified training and artifact reload. Utility, random, imitation and PPO all survived its easy 60-second task, so it did not establish a learned advantage. The new experiments must be discriminating. [Existing training evidence](../docs/TRAINING.md#recorded-cpu-smoke-result).

## 3. Ontology assessment and scientific scope

### 3.1 Core proposal requires no ontology revision

Ontology sections 8.1–8.2 explicitly permit shared model parameters with private memory and leave reward definitions, network design and optimization outside TASK 1. Two policies, role embeddings, recurrent memory, training-only critics, historical opponents, and measurements can therefore be introduced without changing the meanings of agents, actions, resources, roles, or lifecycle transitions.

Centralized training means a critic may learn from training-only current world information. It does **not** give an executable actor global perception, another agent's memory, unrestricted communication, future randomness, or a hidden feasibility oracle. The actor package must not require a critic, global state, or a trainer at inference time.

| Semantic area | Constraint preserved | Modeling implication |
| --- | --- | --- |
| Population | No ordinary births, resurrection, reverse conversion or autonomous role reassignment | Human growth means preserving humans or increasing the healthy subset through cure; it cannot mean increasing total Human count under v0.1. |
| Infection | Baseline incubation is 300 simulated seconds; a lethal hit prevents subsequent conversion | Zombie growth requires infected hosts to remain alive until conversion. Killing and converting are different objectives. |
| Conversion | Same identity; fresh Zombie model memory; no role; life and stamina preserved | End the Human controller sequence and begin a new role-free Zombie sequence. Never bootstrap Human individual value from a Zombie value. |
| Death | Permanent terminal identity state | No later actions or individual-survival credit; cohort consequences of earlier actions can still matter. |
| Human survival | Hunger continues during all activities | Food, travel, treatment and stamina tradeoffs belong in long-horizon experiments. |
| Zombie survival | No starvation or passive decay | Hiding can be a rational survival-only solution. Hunting requires an expansion/competition objective. |
| Perception | Rich local visible state, including visible infection/inventory; locally discovered geometry; dated reports | Do not invent hidden infection, global maps, or current locations from stale reports. |
| Roles | Four roles plus role-free for each species; capabilities do not dictate behavior | Role conditioning is permitted; automatic creation of teams or new roles is not part of this proposal. |
| Communication | Existing bounded, dated signals; opponents hear noise; reports do not enable unseen direct targeting | Learn whether and when to use existing signals. No free broadcast of embeddings or new arbitrary message alphabet. |
| Time and conflicts | Positive unequal durations; shared frozen decision batches; authoritative admission and resolution | Do not turn AEC iteration order into a physical action order. |
| Termination | Finite task horizon or no living agents; one species' extinction alone does not end the baseline | Continue remaining agents and the applicable cohort reward stream to the declared horizon. |
| Recording | Full evolution and restart-relevant state must be retained | Optimize representation and streaming, not silently discard training histories. |

These constraints come from ontology sections 3.4, 5–10, 13, 14, 16 and 17. Important examples include cure versus healing: Doctor treatment cures infection without healing life, while first aid heals without curing. Warrior guard protects only the Warrior; it neither shields nearby agents nor creates a movement obstacle. Expected “defense” must mean actual combat, information use or barrier work, rather than unsupported body-blocking formations. [Ontology](../ontology/zombie_game_ontology_v0.1.md).

### 3.2 Changes that would need a separate semantic proposal

Ordinary human reproduction, recruitment of newly created identities during normal play, reverse conversion, revival, new actions, arbitrary learned communication symbols, multiple simultaneous roles, autonomous role changes, global perception, or physical shielding would require an explicit extension assessment and the approval/ontology-validation/test sequence in the project plan. They are excluded from the recommended first study.

Scenario changes within existing parameter domains—population, layout, resource supply, horizon and declared observation-policy variants—remain versioned scenarios. Changing incubation to a shorter allowed value for a tutorial does not demonstrate competence under the baseline 300-second incubation. Every such difference must be recorded, and baseline claims require baseline parameters.

The requested implementation work still requires approval even though the core modeling proposal requires no ontology rewrite. Section 12 is the concrete modification plan for that review.

## 4. How many models and why

| Organization | Benefits | Costs and scientific concerns | Decision |
| --- | --- | --- | --- |
| One species/role-conditioned policy for everybody | Maximum experience sharing; fewer weights | Opposed objectives and incompatible capabilities can interfere; conversion and species evaluation are less transparent | Useful later ablation, not the initial default. |
| **Two policies, one per species, conditioned on role** | Separates adversaries; reuses experience among compatible agents; naturally matches current assignments | Rare roles may receive weak gradients; negative transfer must be measured | **Recommended.** |
| Ten policies: role-free plus four roles in each species | Strong specialization | Splits scarce experience, increases league combinations and maintenance | Add small role-specific heads/adapters first if role sharing fails; independent role policies require evidence. |
| One policy per individual | Individual specialization | Population-dependent parameters, poor sample reuse and expensive replacement/conversion management | Reject for the first 1,000-agent design. |
| Several strategy policies per species | Explicit behavioral diversity; population-based research | More training, checkpoint selection and cross-play evaluation | Later research stage after a reliable two-policy system. |

“Two models” means **two actor parameter sets deployed into the simulator**, not two agents. Each actor serves all agents of its species with a separate recurrent state per controller episode. Both actors use the same architectural design but independently trained weights. No actor depends on a permanent agent identifier as a neural input.

Training additionally uses **two critic parameter sets**, one per species, with cohort and individual value heads. Critics are training aids and are absent from deployment. A league stores frozen actor checkpoints; it does not train a new network for every agent. Three separately trained reward regimes produce up to six deployable actor artifacts, not one universal policy that silently changes objectives during a run.

Human role inputs cover NONE, DOCTOR, WARRIOR, SCOUT and ENGINEER; Zombie inputs cover NONE, TYRANT, RUNNER, SPITTER and SCREAMER. Here NONE is only an encoder token for absence of a role, never a persisted ontology role or role assignment. Include actual skills, costs and capabilities as well as role labels so policies need not assume every scenario uses identical numeric profiles. Converted zombies use the role-absence case. Shared weights do not force identical decisions: observation, private history and sampled actions differ across individuals.

## 5. Algorithm selection and current research

| Candidate | Fit and limitation | Proposed use |
| --- | --- | --- |
| Recurrent MAPPO-derived actor–critic | Cooperative MAPPO has strong benchmark evidence. A training-only centralized critic can reduce ambiguity about shared outcomes, while recurrent actors handle local information. Our competitive, asynchronous, mixed-objective design is an adaptation, without a transferred convergence guarantee. | Primary method. [MAPPO](https://arxiv.org/abs/2103.01955). |
| Recurrent IPPO | Removes global critic inputs and is simpler to debug; nonstationary teammates/opponents and shared rewards can raise variance. | Required learned baseline using the same actors, action vocabulary, scenarios and budgets. [Comparative MARL benchmark](https://arxiv.org/abs/2006.07869). |
| HAPPO / heterogeneous-agent RL | Supports distinct agent policies and sequential updates; attractive if role sharing causes measurable harm. Applying it at role rather than individual level is an adaptation. | Conditional follow-up, not ten networks at the outset. [HARL, JMLR 2024](https://www.jmlr.org/papers/v25/23-0488.html). |
| Multi-Agent Transformer (MAT) | Joint sequence modeling can coordinate cooperative actions, but standard joint conditioning is awkward for independent local actors and asynchronous decisions. | Borrow local entity attention; do not adopt joint actor observation/action access. [MAT](https://proceedings.nips.cc/paper_files/paper/2022/hash/69413f87e5a34897cd010ca698097d0a-Abstract-Conference.html). |
| QMIX | Off-policy sample reuse is attractive; monotonic joint value factorization and discrete action maximization restrict the model, especially with conflicting individual/team rewards. | Optional small discrete-task comparison if PPO sample cost becomes prohibitive. [QMIX](https://proceedings.mlr.press/v80/rashid18a.html). |
| MF-MAPPO | A recent method directly addresses large competing populations through mean-field interactions. Its zero-sum/exchangeability assumptions and population estimates need scrutiny for scarce roles, objects and conversion. Its partial-observation experiments use connected communication graphs and multiple communication rounds, which cannot be granted to our actors for free. | Scaling research candidate after a measured need. The October 21, 2026 version reports NeurIPS 2026 acceptance; its reported results are not Zombie Game results. [MF-MAPPO v4](https://arxiv.org/abs/2504.21164v4), [method details](https://arxiv.org/html/2504.21164v4). |

Model-based world models, unrestricted language-model decision agents, and large distributed population training are not necessary for the first deliverable. Each would add a major research variable or deployment cost before the simulator-specific learning problem has been established. The staged comparison above provides a way to change algorithms based on failures rather than fashion.

Historical opponents are motivated by competitive-learning experience such as AlphaStar, but this proposal uses a small archive, not AlphaStar's scale or training recipe. [AlphaStar](https://www.nature.com/articles/s41586-019-1724-z). Competition can produce coordinated behavior without explicit strategy scripts, as demonstrated in hide-and-seek research; that supports testing the hypothesis here, not predicting its outcome. [Emergent Tool Use](https://arxiv.org/abs/1909.07528).

## 6. Concrete actor, action and critic design

### 6.1 Local actor inputs

Implement a new versioned encoder with an explicit field allowlist. Do not pass arbitrary observation dictionaries directly into a neural encoder: fields used by bookkeeping, such as model assignment paths or identifiers, must not become accidental features.

| Input block | Proposed features and initial bounds |
| --- | --- |
| Self | Type/role/capabilities; life, stamina, speed, sensing; hunger; infection progress and deadline slack; available and reserved inventory; charges, effects and cooldown time remaining; current time and finite task time remaining; world-boundary distances. |
| Visible agents | Relative position/distance; ally/opponent; role/status; public life/stamina, skills, inventory, action, infection and effects. Shared entity MLP; initially up to 64 nearest visible agents with observed overflow counts by type/role. |
| Environment | Observed barrier surface segments, mode/integrity, visible resources/remains and available amounts; relative geometry. Initially up to 64 surface segments and 32 resource/remains records. Hidden footprint corners are excluded. |
| Signals | Kind, sender relation, age/expiry, allowed payload location/resource facts, reported observation age and noise status; initially up to 32 live signals. |
| Private history | GRU state; last selected action/outcome and elapsed time; a separate dated cache of up to 128 observed entities/geometry records. Cache fields retain provenance and staleness. Historical geometry is not automatically current. |

Use physical units and fixed, documented scales; clip with explicit overflow indicators. If running normalization is used, fit only on training data, freeze it for evaluation and package its statistics. Do not normalize using held-out episodes. Unknown/not-applicable values need presence masks, not fabricated zeros indistinguishable from real measurements.

Encode each entity/object with a shared two-layer 128-unit MLP. Pool using self-query attention (four heads, 128 total dimensions) separately by entity kind, plus counts/mean/max summaries. This avoids all-pairs attention among all agents. Concatenate with a 128-dimensional self embedding, project to 128, and update a **128-unit GRU**. Evaluate 256 units only if memory-dependent tasks reveal a limitation. Entity order should not alter policy probabilities except documented tie/cap selection effects.

These sizes and caps are engineering starting points. Report truncation frequency, which action targets disappear, and performance at doubled caps. At 1,000 agents, local density can still overwhelm a local cap even though the total population does not appear in network dimensions. ID permutation tests, shuffled candidate order, and map rotation/reflection tests expose accidental indexing shortcuts; axis-aligned barricade mechanics constrain which geometric transformations are valid.

### 6.2 Action representation

The actor scores a variable set of typed action candidates and samples from a masked categorical distribution. A candidate includes action kind, selected visible/known target references, permitted numerical parameters, duration/cost fields, and observation-derived relative geometry. The target reference resolves to an engine ID in the codec; raw IDs are not embedded as arbitrary numbers or strings. Preserve the exact candidate-to-intent map and old log probability in the rollout.

Use a 128-dimensional candidate embedding and a scorer combining that embedding with the GRU output. Mask padding and locally known impossibilities. Include a valid `wait` option. The authoritative engine remains the final validator: a hidden blockage or simultaneous resource claim may invalidate an observable proposal. Record rejection versus stochastic miss versus failed completion separately. Action masking itself has a policy-gradient basis, but an authoritative hidden-state mask would violate our observation contract. [Invalid Action Masking](https://arxiv.org/abs/2006.14171).

**Proposed neutral action generator, version 1:**

1. Enumerate applicable ontology actions using capability, cooldown, own resources and currently observed eligibility/range. Offer all eligible visible targets before bounded sampling, not just preferred allies or the four nearest enemies. Reserve coverage for each nonempty action kind.
2. Offer movement along 16 evenly spaced headings at durations 0.5, 1 and 3 seconds, subject to observed bounds/geometry/speed/stamina. Offer approach paths to observed or dated remembered coordinates uniformly across entity kinds, without “Doctor rendezvous,” “Warrior interception,” or “flee if non-Warrior” rules. Routing may use only perceived/remembered geometry.
3. Offer `wait` for 0.5, 1, 3 and 5 seconds and `rest` for 1, 3 and 5 seconds. Role-fixed action durations remain fixed; Runner dash follows its configured duration and speed. Time is learned through these choices within legal bounds.
4. For portable-resource quantities, offer 1 and the maximum locally feasible quantity, deduplicated. Include all portable resource types that meet observed conditions. These discretizations restrict policy expressiveness and are recorded explicitly.
5. Offer Engineer footprints on a local 0.5 m center grid within reach, in the two legal orientations and lengths 2, 4, 6 and 8 m. Apply only observable geometric/occupancy conditions; do not require a threat, an entrance or a predefined defense goal. Use bounded balanced sampling when this set is large.
6. Offer existing signal kinds with factual payloads from self, observations or dated memory, including legal locations and resource facts. No utility threshold decides whether a warning, mark, scream or help request is worth sending. No new communication semantics are introduced.
7. Deduplicate identical intents. Start with a 128-candidate cap, using action-kind stratification and balanced geometric/target subsampling, never utility-score order. Use deterministic observation-derived ordering or the supplied per-agent RNG, record the retained set, and reuse that exact set when computing PPO ratios. Test 256 candidates and finer movement/construction grids.

Do not include heuristic utility score, “ally value,” predefined objectives or tactical preference labels in the principal neural input. All 29 ontology action names must be representable and exercised in capability witnesses across the ten role/type cases; this does not claim exhaustive coverage of continuous paths, arbitrary quantities or every legal construction footprint. Publish both vocabulary coverage and parameter restrictions.

The current generator remains valuable as a **heuristic-assisted comparison arm**. It already encodes approaches to Doctors, Warrior interception, non-Warrior evasion and context-specific barrier work. Its learned output cannot establish that these tactical structures arose solely from reward-driven learning. Likewise, behavior cloning from the utility policy is a separate assisted arm; the principal emergence arm begins from random weights.

### 6.3 Centralized critics

Use one critic module per species, independent of actor weights. Pool current world entities by species/role and spatial cells; include population counts, resources, infection clocks, active actions/residual durations, effects, barrier summaries, task time and behavior-policy version tags. Start with a 16 × 16 spatial summary and pooled entity embeddings, processed by a small spatial encoder and 128-unit recurrent team critic. Increase resolution only after a spatial-disambiguation test identifies a need. This is a compressed value approximation, not an exact representation of the full world.

The **team head** estimates remaining faction reward and survives individual deaths/conversions. The **individual head** additionally conditions on the focal agent's own state/history and estimates that controller's remaining individual reward. A recurrent team critic helps summarize hidden policy-history effects; world state alone need not be Markov when actors retain private memory. No future event draws, held-out outcomes or unrecorded information enter the critic.

Own exactly one team-critic recurrent state per `(environment, species)`, advancing once per unique frozen global boundary, never once per focal actor or AEC callback. Train this recurrence on contiguous **global-timeline** sequences with its own burn-in and horizon masks. Actor sequences follow individual controller timestamps. Individual value heads reference the corresponding global embedding and detached focal history; critic replay reconstructs those embeddings with the correct team history. Train each team-value target once per boundary rather than duplicating its loss for every actor. A single agent's death or conversion never resets the team critic.

Compute reusable team/global embeddings once per frozen batch. Avoid concatenating 1,000 identity-specific slots or recomputing all global entities for every actor. Actor inference cost is bounded by local records and candidate count; global pooling is approximately linear in population plus fixed spatial-grid work. Actual simulator observation/routing costs must still be measured.

```mermaid
flowchart LR
    W[Authoritative world and event history] --> O[Separate local observations]
    O --> H[Human actor plus private Human memories]
    O --> Z[Zombie actor plus private Zombie memories]
    H --> I[Typed action intents]
    Z --> I
    I --> V[Existing engine validation and resolution]
    V --> W
    W --> C[Training only critics and reward accounting]
    C --> U[PPO updates from recorded trajectories]
    U --> H
    U --> Z
```

The arrows from training to actors mean parameter optimization between collection segments, not privileged information passed during a decision.

## 7. Objectives and time-correct learning

### 7.1 Define outcomes before optimizing rewards

Let `T` be the declared finite task horizon and `N0` the total initial number of identities. Let `N_H(t)` and `N_Z(t)` count living agents of their **current biological species**. Infected humans count as Human until conversion. Deaths retain identities but leave both living counts. With no creation interventions, `N_H + N_Z + N_dead = N0`.

For species `f`, define the cohort survival/expansion score:

`C_f = integral_0^T N_f(t)/(N0*T) dt + eta * N_f(T)/N0`.

Define adversarial pressure through:

`F_f = C_f - q_f * C_opponent`.

For a controller episode starting at `b`, its individual score is:

`S_i = integral_b^T I(identity i is alive and still in its controller species)/(N0*T) dt + eta * I(controller survives in that species at T)/N0`.

The individual integral ends at death or conversion. Use the global `T` and fixed `N0`, not favorable per-survivor denominators. Dividing both self and cohort contributions by `N0` keeps the marginal tradeoff between one own life and one ally's life consistent across population sizes. Leaving self reward unscaled while normalizing cohort reward would make a fixed self weight increasingly dominate benefits to a few allies as population grows. The common scale changes reward magnitude, so critic normalization must be recorded and inverted before combining advantages. These bounded outcome definitions avoid arbitrary reward per action and do not reward attempts, damage farming, repeated cure/infection cycles, or merely standing in a group. All component scores are retained separately.

The actual undiscounted faction reward rate is `(N_f(t) - q_f*N_opponent(t))/(N0*T)`, with one terminal reward `eta*(N_f(T) - q_f*N_opponent(T))/N0`. Individual reward rate is `1/(N0*T)` while its controller is alive in that species, and its terminal reward is `eta/N0` only if that controller survives to `T`. At a decision, compute returns from that time forward, not rewards already earned before the action.

For an accounting example, take `N0=10`, `T=600`, `eta=0.5`, initially six humans and four zombies. One human converts at 300 s and one zombie dies at 450 s, with no other lifecycle changes. Then `C_H=0.55+0.25=0.80` and `C_Z=0.425+0.20=0.625`. The converted Human controller earns `S_i=0.05` and no Human terminal bonus. If its new Zombie controller survives to 600 s, that controller earns `0.05+0.05=0.10` separately. Final counts are five humans, four zombies and one dead identity. This example tests population conservation, time integration and controller separation without requiring a trained policy.

| Regime | Initial weights | Scientific purpose |
| --- | --- | --- |
| Individual survival | Individual weight `alpha=1`; `q_H=q_Z=0`; `eta=0.5` | Test selfish survival. Zombie avoidance is an admissible outcome. |
| **Cohort preservation** | **`alpha=0.25`, team weight `1-alpha=0.75`; `q_H=q_Z=0`; `eta=0.5`** | First proposed study: balance self-preservation with a living cohort. Zombie conversion raises its population score. |
| Adversarial competition | `alpha=0.25`; `q_H=q_Z=0.25`; `eta=0.5` | Preserve own cohort while reducing the opposing cohort. Test `q=0` and `q=1` as explicit tradeoff ablations, not unreported tuning. |

Each actor update combines its individual and faction advantages as `alpha*A_individual + (1-alpha)*A_team`. This defines a mixed individual/team incentive. With shared parameters and adversarial learning, it is not a proof of optimizing a unique global welfare function or reaching a Nash equilibrium. With `alpha=0`, the species has a common team objective; with nonzero alpha, record the resulting tradeoff rather than calling the game purely cooperative or zero-sum.

Include an `alpha=0` team-only control in the emergence study. It distinguishes failure to discover useful cooperation from an objective that makes a particular individual sacrifice unattractive. Independently report unnormalized individual survival in seconds so population normalization does not obscure its meaning.

Use outcome-only rewards for the principal study. Do not add positive rewards for communication, treatment, transfer, construction or damage there. Those actions should pay through survival/population consequences. If sparse credit prevents learning, add a separately labeled tutorial/shaping arm and test its final actor under the unshaped objective. A potential-based shaping extension must specify its potential, terminal correction and time discount and undergo independent accounting tests; do not assume an arbitrary cure bonus preserves the objective.

Report final counts, integrated population, healthy/infected counts, deaths and conversions in natural units as well as reward. For example, a cure increases healthy humans but does not create a human; killing an infected human can reduce Human population without increasing Zombie population. A single “win” number obscures that distinction.

### 7.2 Two timelines are needed

**Individual timeline:** store each action transition from its admission decision to its next decision or exact controller termination. Key it by `(run_id, agent_id, controller_generation, species, policy_version)`. Attribute interval rewards using actual physical event times. End individual recurrence/returns on death, conversion or finite task end. A training collection cutoff is not death.

**Faction timeline:** at every frozen decision-batch boundary, plus collection cutoffs and task end, capture the training-only pre-admission critic state. Integrate each faction's population rewards over the following interval, processing all intervening lifecycle events at their actual times. Compute faction returns/advantages on this common timeline. Every action taken at a batch indexes its faction's corresponding advantage.

This separation is essential for cooperation. A Warrior's action can save other humans even if that Warrior dies; an old Human action can benefit humans after its actor converts. Its faction credit must continue along the **Human** timeline, while the new Zombie controller starts an independent sequence and receives **Zombie** credit. Do not extend a dead actor's hidden state, and do not switch an old Human return to the Zombie critic. Shared faction credit is attached to multiple action log probabilities, but each underlying population event is accounted for only once in the faction ledger.

For interval length `dt`, use `Gamma(dt) = exp(-beta*dt)` and `Lambda(dt) = exp(-dt/tau)`:

`delta_k = R_k + Gamma(dt_k)*V_next - V_k`

`A_k = delta_k + Gamma(dt_k)*Lambda(dt_k)*A_next`.

Set `beta=0` initially, i.e. **undiscounted finite-horizon objectives**, so the reward definitions above are optimized without devaluing delayed conversion. Time remaining is an input. Start trace timescale `tau=120 s`; compare 30 and 300 s on validation tasks. GAE bootstrapping introduces approximation; compare with full-episode Monte Carlo returns on small worlds to check delayed-credit behavior. The original `gamma=0.99 per second` discounts a 300-second consequence to approximately 0.049, which is an undesirable inherited default for the growth study.

If a later experiment chooses `beta>0`, integrate continuous reward rates with that discount and discount discrete events by their offsets within the interval. Merely multiplying an undiscounted interval reward by the end-of-interval discount is incorrect. Temporally extended actions motivate this semi-Markov treatment. [Sutton, Precup and Singh](https://www.sciencedirect.com/science/article/pii/S0004370299000521).

True individual terminals have zero individual bootstrap; faction bootstrap remains available at an external cutoff even if that actor is dead. Faction traces end at task horizon or a proven world terminal, not species extinction alone. Apply the terminal population term once. At a cutoff during a long action, the critic state includes the active commitment and remaining duration; individual pending transitions remain buffered until their next real decision or termination. In version 1, a mid-world pause/checkpoint resumes under the same behavior weights and does not trigger an optimizer update; training updates wait for complete world episodes as specified below. Cutoff-bootstrap tests establish accounting semantics without authorizing stale fragments in a later PPO update. Do not execute extra actions just to fit a tensor batch.

Aggregate all phases at an equal-time boundary in the engine's existing order. Preserve treatment-at-deadline failure, reciprocal attack arbitration, resource contention and rejection fallback. An AEC turn is a collection operation, not one simulated second.

## 8. Concrete training program

### 8.1 Curriculum and task distributions

| Stage | Worlds and duration | Purpose and gate |
| --- | --- | --- |
| 0: correctness and profiling | Hand-calculated 2–8-agent cases; short runs; selected long clock cases | Verify masks, rewards, timing, conversion, credit and restart before learning-quality claims. |
| 1: elementary skills | 4–12 agents; 60–180 s; controlled treatment, combat, resources, barriers and signals | Show improvement on individual task families. Sample all role cases; include infected agents near a known deadline for treatment, without claiming this tests infection creation-to-conversion. |
| 2: delayed consequences | 12–32 agents; 600 s; baseline 300 s incubation; food scarcity/hunger and supplies configured within ontology domains | Learn infection-versus-kill, treatment allocation and repeated resource decisions. Require actual conversions, cures and nontrivial survival variance in baseline task distributions. |
| 3: mixed-role cohort learning | 32–128 agents; 600–1,800 s; varied maps, ratios, resources and opponents | Primary cooperation and cross-play study. Preserve some earlier task families to limit forgetting. |
| 4: scale/generalization | 128, 256, then 1,000 agents; selected 1,800 s runs | Measure density/population transfer and execution cost; large-scale fine-tuning only after throughput/storage gates. |

Use approximately 50% current-stage tasks, 25% prior-stage tasks and 25% randomized mixed tasks after Stage 1. These are initial mixture settings, recorded per run. Curriculum promotion requires validation improvement in the stage's predefined outcome, adequate action/role exposure, and no regression outside a predefined tolerance on retained tasks. If a stage fails, diagnose the encoder, reward signal or task solvability before simply extending training.

Distinguish **population scaling at fixed density** from **crowding at fixed map size**. Change one factor at a time in evaluation. Hold baseline physics and profiles fixed in the main experiment; optional randomized numeric profiles are a separate robustness arm. Randomize layouts, gate positions, starting sides, resource positions, infection prevalence and role proportions within valid scenario constraints. Include settings where cooperation is beneficial and settings where it is unnecessary.

The ontology's initial hunger 20 and rate 0.05 reach hunger 100 at 1,600 s without eating; the first starvation damage occurs at 1,610 s. A short 60-second healthy/supplied world cannot teach ordinary long-run food survival. Short hunger tutorials must start nearer hunger 100 as an explicit scenario change; final tests include the unmodified baseline clock.

### 8.2 Collection and PPO update

1. Freeze actor/critic behavior versions for collection and the selected opponent version for each episode. **Version 1 collects complete finite-world episodes before updating.** Treat the decision target as soft: stop launching new worlds when it is reached, drain already-running worlds to their declared endpoints, and record the overshoot. Stream episodes to disk so this does not require unbounded RAM. Segmented live-world policy updates are deferred until a separately tested protocol specifies hidden-state replay, pending-action ownership and version-consistent bootstrap targets.
2. Run several independent worlds in separate CPU processes, with one simulator worker each initially. Collect every controlled faction member's eligible decision, including converted role-free zombies in Zombie-training episodes. Never train only the first identity.
3. Freeze each common decision batch; construct all local observations and candidate sets before submitting intents together. Batch neural inference by species and artifact while retaining one RNG and private memory per actor.
4. Stream durable events, decision records and encoded rollouts to bounded shards. Compute team trajectories and individual trajectories separately. Combine weighted advantages **before** a single per-species training normalization; separately standardizing each component would silently change the declared tradeoff.
5. Update on contiguous sequences; shuffle sequences, not individual recurrent steps. Keep behavior hidden states, masks, policy versions, old log probabilities and exact action mappings. Separate controller episodes at conversion/death; no recurrent gradient crosses them.
6. Publish a new immutable checkpoint after an update, with optimizer, normalization, RNG and sampler/league state. Workers adopt new weights only when starting the next world episode; no old-policy live world remains in version 1. Do not mix stale worker data into an on-policy batch without explicitly measuring and addressing policy lag.

Initial tuning values:

| Setting | Proposed initial value and reason |
| --- | --- |
| Actor/critic optimizer | Adam, learning rate `3e-4`; lower to `1e-4` if validation/KL shows instability. |
| PPO clipping | `0.2`; compare `0.1` only after the first stable baseline. |
| Epochs per collected batch | 4, with approximate KL early stop at 0.02; limits over-updating correlated multi-agent data. |
| Entropy coefficient | 0.01 initially, optionally reduce to 0.002 after exploration evidence, then compare final zero-entropy fine-tuning and a zero-entropy control. Report entropy by role/action family and chosen duration. |
| Value loss and gradients | Value coefficient 0.5; gradient norm cap 0.5; record return scaling and value errors. |
| Rollout target | About 8,192 learning-faction action decisions; 2,048 for initial CPU debugging. This counts decisions, not events, AEC calls or simulated seconds. It is a soft target; finish all in-flight world episodes before the version 1 update. |
| Recurrent batches | 32 loss-bearing steps plus up to 16 prior burn-in steps; approximately 256 loss-bearing decisions per minibatch. Compare 64-step sequences on long-memory tasks. |
| Sequence starting state | Stored behavior state followed by burn-in replay under current weights; document the remaining recurrent PPO approximation and compare full-episode replay on tiny cases. |
| Duration handling | `beta=0`, trace `tau=120 s`, with the terminal/cutoff rules in Section 7. |
| Replication | 3 independent training seeds for the pilot; 5 for confirmatory comparisons if the resource gate permits. |

Entropy is a training regularizer, not a physical outcome reward. Applied per decision, it can favor more frequent short choices when durations are learned. Outcome reward partition invariance therefore does not establish invariance of the entropy-regularized optimization objective. Report duration distributions and the zero-entropy comparison; do not quietly count entropy in survival or population results.

Role-balanced scenario sampling ensures rare-role exposure. Do not oversample rare-role transitions in PPO without recording the changed weighting or applying justified sampling correction. Report optimizer decisions per role, faction, curriculum stage and simulated hour. Multiple decisions from one world are correlated samples, not independent experimental replicates.

### 8.3 Opponents and self-play

First train each faction against frozen utility opponents to debug learning. Then alternate short Human and Zombie update rounds. During a Human round, all Human actors use the current frozen Human behavior version and zombies use an episode-fixed sampled opponent. Converted humans join that frozen Zombie opponent, with fresh memory. During a Zombie round, humans use a frozen opponent and newly converted zombies join the trainable Zombie faction's frozen behavior version.

Start opponent sampling at 50% latest opposing policy, 30% historical archive and 20% utility policy. Keep 8–16 immutable snapshots spanning training progress and diverse measured behavior. Freeze the opponent per episode; do not swap it mid-encounter. Use validation cross-play to choose archive retention, not held-out results. Weighting difficult opponents more heavily can be a later ablation; retain fixed anchors to detect forgetting.

Each side's learning can make the other's return fall despite improvements. Therefore track fixed-opponent performance, historical cross-play, and population outcomes. Do not claim convergence from a single co-training reward curve. If cycling persists, enlarge/stratify the archive and shorten update rounds before introducing an expensive exploiter population.

### 8.4 Reproducibility and recoverability

Record separate seeds for network initialization, scenario generation, simulator stochastic outcomes, policy sampling, candidate subsampling, worker assignment and minibatch order. Derive seed streams deterministically and avoid collisions across partitions. Preserve all version tags and the command/configuration that produced each artifact.

Training resume must restore both actors/critics, optimizer state, normalization, RNGs, counters, curriculum sampler, opponent archive references, in-flight world checkpoints, pending controller transitions and rollout-shard commit offsets. Alternatively, support a deliberately narrower resume only at completed collection/update boundaries and label it accordingly. A file named `optimizer.pt` alone does not provide exact training continuation.

Use finite JSON for deployment memory and tensor-only weights with verified hashes. Pin model source dependencies, encoder/reward/action versions, scenario and ontology fingerprints, Python/ML versions, and deterministic settings. CPU reference execution is the initial exact-replay target. Bitwise CPU/GPU or cross-platform equality must not be promised; provide declared numerical tolerances and environment-qualified reproducibility.

## 9. Testing, evaluation and evidence of emergence

### 9.1 New acceptance tests before implementation

After approval, first add independently calculated cases and expected results. They must fail or explicitly report unimplemented capabilities before the new backend exists; do not derive expected values by calling the production reward/encoder implementation.

| Test family | Concrete required checks |
| --- | --- |
| Observability | Change hidden agents/geometry/private opponent memory while preserving the supplied local observation: actor tensors, candidate sets and action probabilities remain equal. Critic may change. Received stale reports do not permit unseen attacks. |
| Action coverage | Witness all 29 action names across eligible roles; reject padding; retain wait; check costs/duration/quantity/grid restrictions and every cap/overflow path. Test close-gate/build proposals under hidden occupancy. |
| Batch semantics | Reorder AEC collection without changing frozen observations or admitted batch semantics; preserve resource arbitration and reciprocal attacks. |
| Physical-time rewards | Hand-calculate unequal intervals and event offsets; partition an interval in different ways and obtain the same integrated outcome reward; no outcome-reward benefit from splitting waits into tiny choices. Test/report entropy regularization separately. |
| Lifecycles | Death, nonlethal infection, cure just before deadline, cure exactly at deadline, conversion while busy, inventory release, newly enrolled Zombie controller and fresh memory. |
| Team credit | A dying Warrior's earlier action receives later Human team reward; Human individual return ends at conversion while Human team return continues; no duplicate faction events or Zombie bootstrap leakage. |
| Terminals/truncation | Exact finite horizon, all dead, single-species extinction, external rollout cutoff, pending long action, terminal bonus once and proper bootstrap masks. |
| Learning mechanics | Old/new log-probability ratio at unchanged weights equals one; mask/order mapping consistent; recurrence replay matches collection; actor receives no critic input; controlled gradient and parameter changes; finite losses. |
| Persistence | Save/restore both normal simulation with learned models and training at a supported boundary; restore private memories/RNGs; detect altered weights/source/encoder; preserve legacy paths. |
| Integration and performance | CLI/API/model selectors, per-agent overrides, conversion assignment, missing dependencies, worker startup registration, serial/batched outputs, cancellation rollback, bounded buffers and disk-stop recovery. |

The existing ontology/action/storage suites remain authoritative. Run affected architecture, lifecycle, model, training and replay tests during development; run the complete required acceptance/formal regression suite for release. Include the full 1,000-agent default baseline if decision-service, persistence or scheduler changes affect that path. Record the actual run and scope; the historical passing report is not a new pass.

### 9.2 Experimental splits and comparators

Create a new split manifest for Task 3. Use disjoint seed namespaces for training, validation and sealed test, with **disjoint layout/task instances as well as random seeds**. Do not reuse the published Task 2 smoke held-out seeds as unseen Task 3 evidence. Network-initialization seeds are a different replication axis from scenario seeds.

During development, use 20 fixed validation episodes per task family/opponent mixture. After selecting architecture, objective weights, hyperparameters and checkpoints using validation only, evaluate each confirmatory training replicate on at least 30 held-out scenarios per primary family. Increase the number according to pilot variance and the minimum effect of interest, not a universal “30 is enough” rule. Keep final tests sealed until the selection recipe is frozen; repeated testing creates a new development set.

Required comparisons on the same scenario distributions:

- Existing full-candidate utility and random policies, preserving their original semantics.
- Neutral-candidate random and utility-scored policies where meaningful, to separate the candidate-space effect from learning. The utility-scored neutral arm is explicitly heuristic assisted.
- Existing heuristic-assisted recurrent PPO, including its imitation initialization, labeled as a legacy baseline.
- New recurrent IPPO and the proposed centralized-critic method with matched actor architecture, candidate sets, seeds and decision budgets.
- Learned policies versus utility opponents, historical checkpoints, independently trained held-out opponents, and partners from other training seeds.

Compare equal action-decision budgets and separately report wall time, simulator seconds, world episodes, energy/hardware availability if measured, and retained bytes. Equal decisions do not imply equal computational cost. Do not require a huge full-factorial experiment: screen the necessary baselines first, then run focused ablations on informative 32–128-agent tasks. Large-scale tests are a separate budget.

For the strict IPPO-versus-centralized-critic comparison, use complete finite-world episodes with frozen behavior weights and full Monte Carlo faction returns for **both** methods. IPPO value heads receive only the acting agent's local observation/history and predict those returns at its decision time. Preserve the earlier decisions of agents that die/convert until the world's outcome is available; no dead-agent local bootstrap is needed. Use the same return estimator for the centralized counterpart, so the comparison changes critic information rather than the objective or terminal rule. The scalable GAE variant in Section 7 is an additional comparison, not a claim that an IPPO baseline can secretly use a global faction critic. Bound/stream episode buffers and reject a comparison budget that cannot finish its declared episodes.

### 9.3 Primary outcomes and statistics

Primary Human outcomes are integrated living-Human fraction and final living-Human fraction. Primary Zombie outcomes are integrated/final living-Zombie fraction, net population change and completed conversions. Report original-Zombie survival separately from growth through converted humans. Also report healthy/infected trajectories, individual survival times, deaths by cause, resource depletion, useful cure/healing amounts, rejected actions, communication costs and action frequencies.

Distinguish initial-identity cohorts, current species cohorts and controller episodes in every chart. Conversion is Human survival failure, a Zombie entry, and continued persistent-identity life. A survival analysis must not silently call all three the same event. Record finite-horizon censoring; use cause-specific summaries for death versus conversion. Avoid winner-only censoring of unsuccessful runs.

Use paired scenario comparisons where possible, but recognize that different policies can consume different stochastic events; a common seed does not guarantee identical realized battles. Estimate uncertainty by resampling independent training runs and scenario episodes hierarchically, never treating 1,000 agents in one world as 1,000 independent trials. Report 95% intervals, per-training-seed outcomes, robust aggregates such as interquartile means where appropriate, and failure tails. For many exploratory metrics, label them exploratory or correct the planned family of comparisons. [Reliable RL evaluation](https://arxiv.org/abs/2108.13264).

Proposed success criterion for the confirmatory medium-scale cohort experiment: for each species, its mean **`C_f`** improves over the strongest matched baseline with a paired 95% interval excluding zero and a point improvement **`Delta C_f >= 0.05`**. Separately propose no more than a 0.05 decline in mean individual same-species survival duration divided by `T`, measured among that species' initial identities. The latter guard is especially useful for distinguishing Zombie growth from losses of the original zombies. These are proposed effect-size/tradeoff thresholds, not results. Freeze them and the power/budget calculation after pilot variance, before sealed tests; a scientific objective that deliberately accepts greater individual sacrifice needs a separately declared threshold. A performance regression can still be scientifically informative but does not meet the capability-release gate.

For adversarial objectives, report the full cross-play payoff/outcome matrix. Higher results against only the latest training partner do not demonstrate general superiority. If differences are uncertain, report uncertainty instead of selecting an attractive replay as evidence.

### 9.4 What counts as emergent grouping or cooperation

The main emergence condition uses random initialization, neutral candidates, local observations, ordinary role capabilities, no assigned team leader/group ID, no persistent team plan, and no grouping/role-complementarity reward. Parameter sharing and species-level incentives are explicit design choices; the claim is that coordination structure was learned without tactical group scripts, not that the system has no inductive biases.

Predefine measurements on held-out trajectories:

| Measurement | Operational definition |
| --- | --- |
| Persistent groups | At 1 s analysis samples, connect same-species living agents within 10 m; track connected components of at least 3 members for at least 10 s, matching by membership overlap. Publish sensitivity at 5/20 m and 5/20 s and disclose chaining artifacts. |
| Role composition | Role entropy/complementarity within persistent components, compared with expected composition conditional on local role availability and density. |
| Coordinated motion | Alignment and target-approach timing within components, controlling for common resource/threat attraction. |
| Functional interaction | Dated transfers, cures, first aid, repair/rally effects, signal-response timing and resource costs; distinguish attempts from successful consequences. |
| Collective benefit | Change in survival/population outcomes under controlled information/partner perturbations, with uncertainty across independent worlds and training seeds. |

Use null comparisons that retain map bottlenecks, resource locations, density, speed distributions and local role availability as far as practicable. Examples are matched random/utility trajectories, role-label permutation for descriptive composition statistics, and time-shifted trajectories within stable scenario windows. Do not interpret a null that destroys all spatial constraints as strong evidence. Physical role changes are a different causal experiment, not the same as relabeling observations for a statistic.

Run separate interventions: a documented actor signal-input ablation, a capability/role-composition scenario ablation, shuffled cross-seed partners, and memory removal. Apply signal ablation from episode start to live signal features, signal-derived cache facts and candidate construction; otherwise remembered reports or report-based navigation still carry the removed information. Preserve raw observations/history even when a model intentionally ignores signal inputs. For role removal/reassignment use legal recorded interventions or new initial scenarios with appropriate baselines; role removal also changes mechanics and must be interpreted accordingly. No ablation alone isolates every cause.

For example, clustering near a stockpile is proximity evidence. It becomes evidence of useful cooperation only when coordinated transfer/treatment or defense is observed and controlled comparisons support a survival benefit beyond the shared attraction. Failure to find emergence is a valid result, particularly under individual survival rewards or resource-rich settings.

## 10. Hardware, software, time and storage feasibility

### 10.1 Available environment and existing performance evidence

Read-only inspection on November 29, 2026 found an Intel i9-12950HX with 24 logical CPUs, approximately 123 GiB RAM, and approximately 399 GiB free on the workspace filesystem. These are host-reported resources, not a promise of exclusive availability. `nvidia-smi` could not communicate with the driver, so a usable NVIDIA GPU was **not verified**; this does not prove that the machine has no GPU hardware.

The current `.runtimeenv` reports Python 3.14.4 and has NumPy/Gymnasium/PettingZoo discoverable but no PyTorch. The current `.venv` reports Python 3.12.3 and lacks the learning packages. The historical CPU smoke used a different documented Python 3.12/PyTorch 2.5.1+cpu stack. Therefore the learning environment must be provisioned and checked after approval; the smoke report is not evidence that training can run in the present environments unchanged. [Dependency declarations](../pyproject.toml), [historical learning lock](../requirements-learning.lock).

Start with a dedicated Python 3.12 environment and an explicitly resolved/pinned CPU learning stack. Verify actual package availability and compatibility at installation time, then run import, encoder, one-update, serialization and integration checks. If a GPU becomes available, select a supported PyTorch/driver build and produce a separate lock/environment record; do not assume the historical CPU lock is a CUDA recipe. Keep learning dependencies optional so the core simulator still operates without them.

The latest recorded original 1,000-agent/1,800-second default-policy qualification took **36,129 seconds (about 10 hours)** including complete result collection, with **26,982,576,128 bytes (about 27 GB decimal)** of retained ledger. It is not a learned-policy training throughput measurement. It demonstrates that full-scale replicated experiments are expensive. [Responsiveness qualification](../docs/RESPONSIVENESS_FIXES.md#verification-records).

For scale illustration only, 30 comparable runs would be approximately 301 serial hours and 810 GB decimal of ledger; five training replicates each evaluated on 30 such runs would be approximately 1,505 serial hours and 4.05 TB. Runtime and log size will change with policy behavior and concurrency. The current free disk is insufficient for that naive full-scale evaluation matrix. These arithmetic projections rule out treating full-baseline training/evaluation as a casual next step.

### 10.2 Profile before fixing a training budget

Benchmark 8-, 32-, 128- and selected 1,000-agent prefixes, preserving full recording. Separate initialization, observation/routing, neural inference, engine resolution, serialization/write time and optimizer time. Measure aggregate **learning-faction decisions per second**, simulated seconds per wall second, RAM peak, bytes per decision/episode, p50/p95 batch latency and worker utilization. Dense first batches and late-world histories require separate measurements.

Start with two environment processes and one numerical-library thread each; compare 1/2/4/8 environments on the current host. Avoid nesting each environment's simulator process pool under many environment workers. Increase concurrency only when measured aggregate throughput improves without memory/disk contention or responsiveness failure. Reserve resources for the user's interactive simulation work.

Planning formula: for `D` training decisions and measured aggregate rate `r`, collection wall time is approximately `D/r`; add measured optimizer, validation, checkpoint and initialization time. For **10 million decisions**, hypothetical collection rates of 100, 1,000 and 5,000 decisions/s imply 27.8, 2.78 and 0.56 hours respectively. These are examples of the formula, **not measured rates or promised completion times**. The budget gate uses end-to-end measurements, not neural inference throughput alone.

### 10.3 Staged budgets and memory

| Budget level | Proposed envelope | Meaning |
| --- | --- | --- |
| Correctness | Thousands of decisions on tiny cases | Establish execution and accounting only. |
| Pilot | 100,000–500,000 decisions per species, up to 3 training seeds, small worlds | Determine whether learning signal and task difficulty are useful; stop early for accounting failure or no demonstrated capacity to improve. |
| Research comparison | Initially 1–5 million decisions per species per training seed; 3 seeds before expanding to 5 | A conditional budget request after the pilot, not a guarantee of convergence. Bound validation/ablation spend explicitly. |
| Large population | Selected transfer tests first; dedicated budget for fine-tuning and confirmatory 1,000-agent replications | Requires adequate storage and measured throughput; do not promise a full matrix on the current disk. |

If an illustrative rollout stores 8,192 decisions × 128 candidates × 64 float32 features, candidate tensors alone use 256 MiB; 256 candidates double that. Entity tensors, recurrent replay, gradients, global states, raw mappings and history add to this. Candidate embedding activations should be generated minibatch by minibatch, not retained for every training decision. Calculate actual shapes before choosing worker counts.

For 1,000 agents, 128 float32 recurrent values per agent use about 0.49 MiB in packed form. Python/JSON memory and historical copies cost substantially more; world histories and observations, rather than actor weights alone, can dominate. Store team state once per batch, not once per participating agent. Use bounded RAM buffers, streamed shards and lossless compression/content-addressed deduplication where supported. Retain all mandatory world/decision/restart data; do not erase unsuccessful training runs or silently omit history to reach a throughput target.

Before a job starts, estimate disk use from pilot bytes/decision and reserve a safety margin, e.g. 20% free space in addition to the projected job allocation. Check available space while running and checkpoint/stop cleanly before exhaustion. Full-scale history requires additional storage or a smaller declared experiment. Any new compact history representation needs exact reconstruction, corruption and restart tests before replacing a representation.

A 16–24 GB accelerator would be a reasonable candidate for batched small-network training if profiling identifies neural work as material, but this is a provisional capacity estimate, not a purchase recommendation or current requirement. CPU simulator throughput may remain dominant. Multi-GPU distribution, Ray/RLlib adoption, kernel compilation and reduced precision are deferred until a measured bottleneck justifies their complexity.

### 10.4 Principal failure modes and responses

| Risk | Detection | Response |
| --- | --- | --- |
| No useful reward signal | Baselines all achieve the same outcome; little contact/cure/conversion | Redesign training scenario distributions within the ontology and rerun baselines. |
| Delayed conversion not learned | Good infection rate, poor conversion outcomes; weak long-horizon value fit | Longer episodes, deadline features, trace/critic validation and comparison with full returns; separately labeled tutorial arm if needed. |
| Rare-role negative transfer | Doctor/Engineer performance degrades despite aggregate gains | Balance scenario exposure, inspect per-role metrics, then test small role heads/adapters. |
| Nonstationary/cycling opponents | Co-training oscillation; losses against older anchors | Frozen collection, historical mixtures, cross-play selection and measured archive adjustments. |
| Apparent emergence from scripts | Grouping disappears with neutral candidates or exists equally in utility baseline | Report engineered bias; do not claim spontaneous discovery. |
| Reward exploitation | Endless infection/cure cycles, stalling, suicidal attrition or empty resource behavior | Inspect outcome components and terminal handling; revise objectives as a new preregistered experiment, not an invisible fix. |
| Centralized leakage | Hidden-world perturbation changes actor output | Fail the release gate and repair encoder/collector separation before training proceeds. |
| Cost exceeds budget | Throughput/disk projections exceed the agreed envelope | Reduce the declared study, optimize only verified bottlenecks, or request a concrete additional resource budget. |

## 11. Expected abilities and limits

If training and held-out tests succeed, the Human policy should make context-dependent choices among avoidance/combat, rest, food/resource acquisition, healing, treatment, protection and construction. Doctors may become treatment destinations, Scouts may provide useful warnings, Warriors may engage threats while other humans use resources, and Engineers may repair/build at useful moments. These are testable hypotheses; the main reward does not prescribe those patterns.

The Zombie policy may learn when biting is more valuable than lethal clawing, whether to leave infected hosts alive, how to approach or abandon a pursuit, when to feed, and when rally, dash, spit, scream or demolition improves population outcomes. Survival-only zombies may instead avoid conflict, which would be consistent with their objective and lack of starvation.

Expected practical deliverables are versioned species actor artifacts, documented objective profiles, reproducible training/evaluation configurations, cross-play reports, replayable held-out runs, emergence measurements and ordinary GUI/API integration. Report competence separately for each trained distribution and population scale.

The proposal does not promise optimal policies, universal superiority, guaranteed grouping, a human-like theory of mind, novel role creation, human reproduction, global coordination, transfer to arbitrary unseen layouts/roles, or 1,000-agent learning at interactive speed. A fixed amount of training cannot guarantee emergence. A failed emergence hypothesis can still produce a useful, interpretable research result.

## 12. Framework modification plan for approval

### 12.1 Gaps, causes, solutions and justification

These are proposed TASK 3 additions or compatibility risks found by source inspection. No fix is applied in this step.

| ID | Cause / current limit | Proposed solution | Why it addresses the requirement |
| --- | --- | --- | --- |
| M1 | The current trainer controls one identity and has a local scalar value head | New multi-agent backend, species actors and training-only critics | Enables experience from all roles and explicit cohort outcomes without replacing game rules. |
| M2 | AEC collection does not automatically enroll conversion as a new Zombie learning episode | Controller lifecycle manager keyed by identity/species/generation; separate individual and team trajectories | Preserves atomic conversion and memory reset while learning consequences of earlier actions. |
| M3 | Current candidates/encodings contain tactical utility preferences and generation-order truncation | New neutral encoder/candidate codec and cap audits; preserve existing generator as a baseline | Makes the main emergence question meaningful and exposes the remaining action discretization. |
| M4 | `decide_batch` currently loops; native decision service calls per-agent inference | First vectorize the new training collector; later add optional artifact-grouped batch inference in the decision service | Accelerates neural work without changing frozen observations, per-agent RNG, validation or commit order. |
| M5 | Current rollout records accumulate in RAM until final JSONL write; optimizer saving is not a complete resume mechanism | Bounded streamed rollouts, atomic training checkpoints and explicit supported resume boundaries | Prevents memory growth and makes sustained research runs recoverable. |
| M6 | Existing rewards/evaluation focus on one identity and an easy smoke task | Versioned outcome accounting, faction timelines, discriminating scenario families, hierarchical statistics and emergence analysis | Tests the actual population/cooperation objectives instead of only successful execution. |
| M7 | Learned artifact loading/decisions alone do not prove normal engine checkpoint compatibility | Implement full `ObjectDecisionModel` manifest/memory/artifact contract for new models; test normal learned simulation save/restore | Makes deployment compatible with pinning and exact-restart requirements. |
| M8 | Existing workflow has no opponent archive or full cohort cross-play | Small immutable league, separate train/validation/test manifests and cross-play evaluator | Detects cycling, partner overfitting and catastrophic forgetting. |

**Specific legacy compatibility finding for review:** `LearnedModel` in [learning.py](../src/zombie_sim/learning.py) defines save/load but no `manifest()` method, while [artifact_pins.py](../src/zombie_sim/artifact_pins.py) calls `model.manifest()` when pinning a model. This is a source-level contract mismatch; it was not reproduced by a new PyTorch checkpoint run in this step because PyTorch is absent from the inspected environments. The cause is the difference between the learned artifact's on-disk manifest and the engine's callable model-manifest contract. The proposed new model inherits/implements the full contract, then exercises checkpoint/restore directly. If legacy `ppo:` checkpoint support is required in the same change, reproduce the failure first and propose a compatibility-preserving adapter with its own tests. Do not silently edit the hash-pinned legacy learner. Successful tensor reload alone cannot justify claiming this integration issue is resolved.

### 12.2 Proposed component ownership

Paths below marked “new” are proposed, not existing implementation promises.

| Area | Proposed component / affected files | Scope |
| --- | --- | --- |
| Training configuration | New `src/zombie_sim/marl/config.py`; existing [training_pipeline.py](../src/zombie_sim/training_pipeline.py), [cli.py](../src/zombie_sim/cli.py) | Separate MARL config/backend selection; validate objective/seed/budget schemas. Avoid forcing new settings through legacy `TrainingConfig`. |
| Encoders and policies | New `marl/encoding.py`, `marl/candidates.py`, `marl/networks.py`, `marl/model.py` | Observation-only codec, species actors, private-memory contract, immutable manifests. |
| Collection/rewards | New `marl/collector.py`, `marl/trajectories.py`, `marl/rewards.py` | Frozen batches, lifecycle tracking, duration integration and faction timelines via existing simulation ports. |
| Optimization/league | New `marl/trainer.py`, `marl/league.py`, `marl/checkpoint.py` | PPO updates, recurrent replay, frozen opponents, bounded storage and recoverable state. |
| Registration and serving | [model_catalog.py](../src/zombie_sim/model_catalog.py), [modeling.py](../src/zombie_sim/modeling.py), startup paths; optional [core/decisions.py](../src/zombie_sim/core/decisions.py) | Proposed IDs `marlHuman/v1`, `marlZombie/v1` with artifact-path parameters; register in each process. Add native batching only with demonstrated benefit. |
| Analysis | New `marl/evaluation.py`, `marl/emergence.py`; existing research measurement ports | Outcome tables, cross-play, grouping statistics and perturbation studies. |
| Configurations/tests | New `training/task3/`, `tests/task3/`, focused architecture/acceptance additions | Versioned scenario/split manifests and independent test oracles. |
| Documentation | [MODELS.md](../docs/MODELS.md), [TRAINING.md](../docs/TRAINING.md), architecture/class documentation when APIs are added | Explain actual artifacts, commands, limitations and verified behavior after implementation. |

Keep `learning.py` and `policies.py` byte-preserved where feasible: the current architecture deliberately retains historical model hashes. Preserve model IDs, existing default behavior, public action/observation contracts and previous histories. New models use new versions and source/artifact pins. Runtime-v2 checkpoints currently pin the executable build; a new build does not automatically resume old runtime-v2 checkpoints. Preserve the original runtime or provide a separately verified migration, as documented in the existing responsiveness report.

New inference batching must compute on the same frozen batch, isolate failures per model according to the current recorded fallback contract, preserve per-agent randomness and return detached memory updates. Existing preparation cancellation, atomic publication, checkpoint pinning and worker cleanup must remain intact. A tensor batch must not partially publish world state. There is no reason to rewrite action handlers or semantic scheduling for this proposal.

### 12.3 Ordered delivery and review gates

1. **Review this proposal.** Assess model organization, precise reward weights, neutral versus assisted study arms, integration scope and staged decision budgets within the confirmed local-machine resource envelope. Cohort survival balanced with individual survival is the confirmed first objective. No implementation begins until that review approves the plan, as required by TASK 3.
2. **Freeze the scientific and acceptance specification.** Record the ontology compatibility decision, objective math, scenarios, new schema versions, action restrictions, test oracles and budget gates. If review introduces semantic changes, first prepare the separate ontology amendment, obtain approval, formalize/validate it, then update tests.
3. **Implement tests and a minimal correct backend.** Provision the learning environment, write independent acceptance cases, implement all-role collection, timing, conversion, reward accounting and the two actor/critic modules. Demonstrate correctness on tiny worlds before claiming learned skill.
4. **Integrate deployment and recovery.** Register models, verify artifact/memory pins, ordinary simulation checkpoint/restore, GUI selection, worker registration and CPU reference reproducibility. Preserve old models.
5. **Run and report the bounded pilot.** Establish informative baselines and measured performance, demonstrate update/return correctness and basic learning, and produce an explicit time/disk forecast for the next budget. This gate can reject a proposed large run without invalidating the implementation.
6. **Run the approved comparative study.** Train replicated species policies, execute cross-play and focused ablations, freeze selections, then open the held-out test partition. Report uncertainty and unsuccessful hypotheses.
7. **Qualify scaling separately.** Evaluate larger populations and the full baseline within the agreed resources, retain histories, perform any required full regression qualification, and report the actual supported scale. Decide from evidence whether MF-MAPPO, role-specific heads or further serving optimization deserves another proposal.

Approval of an architecture is not a claim that the pilot or full-scale study will succeed, and it is not open-ended compute authorization. Each budget gate produces a concrete forecast and reviewable results.

## 13. Requirement coverage and review decisions

| TASK 3 requirement | Proposal coverage |
| --- | --- |
| Decide and justify model count | Sections 1 and 4: two species actors, role conditioning, critics and archives distinguished. |
| Propose appropriate modern RL models | Section 5: primary MAPPO-derived design, required IPPO comparison, contemporary alternatives and evidence limits. |
| Individual/cohort survival, growth and adversary reduction | Sections 3 and 7: ontology-feasible population definitions and three explicit objective regimes. |
| Enable emergent behavior studies | Sections 6 and 9: neutral action proposals, unshaped grouping objective, metrics, nulls and causal interventions. |
| Very concrete models | Sections 6–8: fields, dimensions, action parameters, time accounting, hyperparameters, curriculum and opponent mixture. |
| Concrete training/testing and feasibility | Sections 8–10: independent tests, splits, replications, metrics, hardware inspection, budget arithmetic and storage gates. |
| Smooth integration and approval for changes | Sections 2 and 12: existing ports, explicit gaps/solutions/justifications, new modules, compatibility and ordered review gates. |
| Expected abilities | Section 11: role-specific hypotheses and semantic/capability limits. |
| Comprehensive proposal before implementation | This document is the current deliverable; no implementation, ontology edits, dependency installation or training was performed. |

The proposed approval is for the **two-species recurrent actor design, centralized training with separate individual/faction credit, neutral main emergence arm, and the staged implementation/test plan**. The user has confirmed cohort survival balanced with individual survival as the first objective and the current machine as the initial resource envelope, with GPU/cloud scaling optional. Those preferences do not constitute approval of the remaining implementation plan or its detailed experimental settings. Human reproduction or any other new mechanic would require a separate semantic decision.
