# NRS-484B-587-1 at C228131

## 2026-11-23 controlled-entry CPU continuation

The exact text prohibits driving a vehicle **onto or from** a controlled-access
highway, when official devices giving notice are erected, except at the
indicated entrances and exits. The existing selected witness and comparison
cover entry only. An exit branch and its comparison still need explicit
source-grounded planning; an entry diagnostic cannot discharge that alternative.
The frozen membership snapshot contains no accepted recording for this scope.

`entry_cpu.py` constructs two 600-frame, 20 Hz, 30-second authored entry
requests with the same highway edge and indicated gate at x=0 m. The controlled
target is a requested footprint crossing at x=0 m or x=60 m. It encodes four
distinct FFV1 synthetic color streams per request, byte-hashes each stream and
binds all 4,800 camera frame joins to the track. Two positives and two altered
source negatives passed: a fourth-camera frame join, and a changed route with
the source hash rebound. `entry-cpu-proof.json` SHA-256
`a56f9b3c34c09b497cd0f50c012639b589a43fdfb4005ea444df81a6e1e31d0d`.
Independent `audit_entry_cpu.py` rechecked both crossing coordinates, source
hashes, eight complete video decodes and all 4,800 joins.
`entry-cpu-audit.json` SHA-256
`dd4f35be45454f10edad0c17ab0b038ef4b7bd50bc942c877495734117dcfbf9`.
Generated tracks and videos are only in `.runtime-work/c228131-cpu/entry-20261123/`.

`saved_entry.py` recomputes a footprint entry event from retained pose,
frame-map, road and device-context bytes. It requires all four original camera
joins, a hashed road source, designation, authority, erection, device content
and entrance extent. Two 600-frame synthetic positives and seven missing or
altered-source negatives pass via `prove_saved_entry.py`.
`saved-entry-proof.json` SHA-256
`012025390943e7b41a7f71711d12b6782c09ae2eaed53702c58cfdad2855f6d0`.
Synthetic source declarations do not establish official authority or pixels.

`build_cpu_draft.py` binds the two exact cases in current selectable
`draft-entry-manifest.json` SHA-256
`35a48a8430e862e158aa5824872051a2c334f8454557314f808bb2011149f509`.
Both pinned `runtime.py offline` checks passed without simulation; exact logs
under `.runtime-work/c228131-cpu/offline-witness_1/` and
`offline-witness_2/` hash to
`865103f9ed93ce82df47adaa14bdf39673dd6dc998961a20b3ba3e8668125e1f`
and `97d3621a2a7041c97612366d3b0202919dc861300cd6f161fabad7855146372c`.
The bundled runner is explicitly CPU diagnostic only and has no CARLA execution.
Current pinned compatibility stops at missing `measurement_contract`.

Next CPU work: author a connected road and indicated entrance/exit map, real
Native motor-vehicle controller with four source cameras, original saved
capture/finalizer, and both entry and exit comparisons. Add source-bound
measurement contract and fixture recipe, pinned compatibility and saved-only
proofs, tested fallbacks, semantic proposals and independent delivery audits.
No physical controlled-access designation, official-device authority, actual
entry/exit, pixels, legal verdict or membership is claimed. Result stays
`partial`.

Actor: `motor_vehicle_driver`. Frozen cell: `road` / `enter_road` / `traffic_control_device`.

Exact statutory source: NRS 484B.587(1). Source text and hash are in `case-plan.json`. Historical summary status: `recovered_requires_source_review`.

Selected witness: Entry with additional controlled-access context.. Planned comparison variable: `controlled_access_entry`. Requests: driver uses an indicated controlled-access entrance; driver joins controlled-access road outside the indicated entrance. These are proposed targets, never measured behavior or legal verdicts.

Activation to verify: official traffic-control devices indicate the entrances and exits of a controlled-access highway; the subject drives onto or from the highway.

Timing to retain: the violation is the entry or exit itself, judged at the point where the footprint leaves or joins the highway.

Exceptions and numeric alternatives planned: none in supplied clause.

Unresolved judgment or rule composition: none identified in supplied summary. No judgment bound is set by this plan.

Accepted membership: 0 membership rows; exact source-hashed equivalence and reuse are unverified.

Blocker: No executable Native construction or four distinct source-preserving candidate plans have been produced; exact offline and compatibility proofs, mandatory saved measurement fixtures, and independent audits are absent. Physical feasibility and legal outcome remain unverified.

Resume: reconcile each branch against the exact law and cited provisions; establish compatible Native construction and measurement channels; produce four distinct candidate plans and exact offline, compatibility, saved-only, semantic and audit proofs; then evaluate readiness.

## 2026-11-25 selected entry CPU preparation

The fixed C228131 `enter_road` cell now has two selected exact entry cases: `witness_1` requests crossing near the source-indicated entrance and `witness_2` requests crossing 60 m away. `native/geometry.py` authors a highway, frontage road and paved entrance candidate; `native/route.py` holds the same controller and relative trajectory with the crossing location changed. `native/runner.py` requests 600 frames at 20 Hz, retains original body/trace/frame-map evidence, captures the four canonical cameras, seals its lifecycle, destroys owned actors and restores the world. `native/finalize.py` joins the original entry point and path to separate access and device reviews plus nine hashed authority/context sources. These are software requests and evidence methods. The paved entrance's Native lane connectivity and the generic sign prop's actual indicated content require original local review.

The two primary bundles and their common steering-gain fallbacks passed current pinned `runtime.py offline` and public `runtime.py compatibility`, including removal of `device-authority.txt` as a negative source. Both exact cases passed recorded-only saved processing. The eight canonical semantic stages passed direct current-runtime validation. Both cases passed synthetic physical met/not-met/unverified triads and sealed lifecycle checks. `delivery_audit.py` passed two positive and two missing-source negative checks; `comparison_audit.py` passed the fixed road/device/authority and measured indicated-versus-outside contrast, plus an omitted-case negative. The selected commands and hashes are in `execution-manifest.json`, `case-plan.json`, and `proofs/`. Direct current-runtime execution-manifest, semantic, delivery-handoff and public-receipt validators passed. No original CARLA run or accepted membership exists.

The exact law separately covers driving **from** a controlled-access highway. This assignment's frozen maneuver is `enter_road`; `inputs/coverage/candidate-cells.json` lists only C62472 and C62507 as `exit_road` cells, both with empty `candidate_ego_parties`. No motor-vehicle-driver-eligible frozen exit assignment is supplied. `case-plan.json` retains this alternative as `alternative_pending`, so the full-branch ready gate correctly cannot pass. A new eligible frozen exit binding and selected indicated/outside exit comparison are the exact prerequisite to complete full-law preparation. Keep `result.json` partial; do not treat the entry pair or synthetic authority sources as proof of the exit branch, official status, physical entry, or legal outcome.

## Unselected from-highway exit CPU construction (2026-11-26)

The exact clause says "onto or from." `native/exit_geometry.py` authors a separate outbound paved ramp in the C62507 controlled_access_road / exit_road / traffic_control_device shape. `native/exit_candidate.py` requests a 600-frame, 20 Hz highway-to-frontage route for indicated and outside exit points, then measures the first original vehicle-footprint leave event against a hashed road, independently sourced exit extent, device authority/content/erection and four source-camera joins. It rejects missing or altered source hashes, a camera mismatch, reversed direction and multiple exits. Six package tests passed in `exit-candidate-tests.log` (SHA-256 `7971df6858740157e2613d5575b24e2afa21094d50801109ec8a7bf599f7b815`). The unselected proposal is `exit-candidate-proposal.json` (SHA-256 `f97a35a83f984b32bd03869dd6014ffc51aa1c672bd6e61e325502fab4b81a2a`).

C228131 remains frozen as `enter_road`, so this exit cannot be silently selected in its two entry cases. The unallocated C62507 catalog row has the right exit_road and traffic_control_device shape but `candidate_ego_parties: []`; a motor_vehicle_driver actor binding is not established by that row. The proposal therefore has no execution-manifest entry, semantic selection, compatibility or saved-only receipt, and it makes no Native lane-connectivity, official-authority, physical or legal claim. Lead review of a valid same-role supplemental assignment and its exact selected exit chains is the remaining CPU path. The original two entry cases and their bound receipts were not modified.

## 2026-11-27 source-bound exit candidate continuation

`native/exit_finalize.py` now joins separate access and device reviews to the exact road, pose, frame-map and five authority source hashes before invoking the 600-frame saved exit meter. It requires four named camera source paths and rejects altered exit-extent bytes or a missing device review. Its diagnostic receipt explicitly leaves video decode and original pixels unverified. The two synthetic indicated/outside exit positives and altered-source negatives passed in `exit-candidate-tests.log` (SHA-256 `e2b69a7b2aa9288d391dd212bb85c43b72dd4e4ac53da63f50274a7dcafc50b6`). Finalizer SHA-256: `916518f276236415910f0a23ef6562a8963cdd8b4c8c0118f9b3fa94910137c0`. This is unselected reusable CPU code, not a captured exit or claim of official authority.

The remaining exact binding gap is mechanical: C228131 is `enter_road`; both exported `exit_road` candidates C62472/C62507 have empty `candidate_ego_parties`, and `runtime/scenario_pipeline/worker_exchange/branch_coverage.py` rejects supplemental assignments whose actor is absent from that list. The current frozen sources therefore cannot select a `motor_vehicle_driver` exit package by editing this assignment. A source-validated catalog/actor binding is required before preparing and strictly checking the two selected exit cases, public and saved chains, delivery/comparison audits and semantic proposals. Entry readiness remains as previously proved; this assignment remains `partial`.

## 2026-11-27 outbound acquisition continuation

`native/exit_runner.py` now requests an original 600-frame, 20 Hz motor-vehicle
route from the authored highway toward the frontage road. It configures and
joins four source cameras, records body poses, frame maps and controls, and
retains the Native world restore and lifecycle seal. Its `check()` enforces the
C62507 / NRS-484B-587-1 / motor_vehicle_driver candidate identity, exact exit
case suffix, duration, camera names and controller gain. The runner does not
assert actor eligibility or physical completion. `tests/test_exit_candidate.py`
exercises the indicated and outside controller requests and rejects the frozen
C228131 entry identity and mismatched case suffix. All eight package tests pass
with exit code 0 in `exit-candidate-tests.log` (SHA-256
`c30577b8adddde95e8b161ea59b1b75f038a5f9527b3b94af4abbe8a6d4b2c67`).
`native/exit_finalize.py` now hashes all four camera sources and requires the
device review to bind the exact overview bytes. A changed overview source is
rejected even when the frame map is unchanged; video decode and actual pixels
remain unverified. Current finalizer SHA-256 is
`e8b09dd576c9faf2c44b0f9d9cd40d1cace8393179f715ecccb190bab4a934ed`.
The `exit-candidate-proposal.json` binds this acquisition
runner and finalizer and remains explicitly unselected (SHA-256
`a7400e5f8ca1f5cd68ae8c2d96a7c7c9058975632866dde7362ccc9dcbd55194`).

Resume after a source-validated same-role exit cell binding: adapt this runner
and finalizer to that exact assignment, create indicated/outside exit cases and
their comparison, run each primary and justified fallback through current
`runtime.py offline`, `runtime.py compatibility` and recorded-only processing,
then bind semantic, physical, delivery and comparison CPU proofs. Run the exact
assignment strict gate before changing status to ready. Original Native lane
connectivity, official device authority, pixels and actual exit remain local
physical and source review tasks.

## 2026-11-27 unselected exit comparison proof

`native/exit_comparison.py` now compares separately measured indicated and outside from-highway exit facts. It requires both 600-frame, four-camera source joins, separate access/device reviews, identical road and five authority-source hashes, and exactly one measured exit event per case. It requires an indicated-versus-outside crossing contrast while declining a legal verdict or physical acceptance. A new CPU test rejects changed fixed device content, reversed contrast and a comparison that mixes diagnostic with original sources. The nine package tests pass in `exit-candidate-tests.log` (SHA-256 `73086bc589f8e2bd4fc0a6d03f4adcdcb9d2376e321c38455d3ffb04abb2b361`). The comparison module SHA-256 is `13cd94604fb240a8722f7f6a471062abf90e8ab7d912652e0bb4bf437668065f`; `exit-candidate-proposal.json` binds it and remains unselected.

Exact frozen binding audit: the only NRS-484B-587-1 input assignment is C228131 `enter_road`, whose evidence inventory has no accepted recording. Both exported `exit_road` catalog cells, C62472 and C62507, have empty `candidate_ego_parties`; the pinned supplemental-binding validator requires the proposed actor in that list. Thus there is no source-authorized same-actor exit binding or accepted exit reuse in the supplied inputs. The current `worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` passes; its exact strict variant fails at `Preparation acceptance failed: partial/missing packages remain` because the result correctly remains partial. A source-authorized motor-vehicle exit assignment is required to select and prove the exit pair; original highway/device facts and physical motion remain for local review.

## 2026-11-30 exit source-continuity guard

The unselected from-highway saved meter `native/exit_candidate.py` now requires consecutive Native ticks and at most 5 m center motion per 20 Hz frame before accepting a single footprint leave event. The displacement limit is an engineering capture-integrity check, not a legal cutoff. `tests/test_exit_candidate.py` rejects a skipped tick and a 60 m teleport, while its twice-crossing fixture now uses continuous motion so the independent single-exit rule is still exercised. All 10 package tests pass in `exit-candidate-tests.log`; the updated route/meter and test hashes are bound in `exit-candidate-proposal.json` and `result.json`.

The assignment-scoped `worker_check.py --complete` still passes. Its exact strict variant still rejects the truthful partial status. The selected C228131 package remains the two-case entry comparison; this exit diagnostic is unselected because the exported exit-road catalog rows do not authorize the motor-vehicle actor. No original source review, Native exit, physical acceptance or legal result is claimed. Resume by obtaining an actor-eligible frozen exit binding, selecting its indicated/outside pair, and running their exact offline, compatibility, saved, semantic, physical and independent audit chains before the strict gate.

## 2026-11-30 exit four-camera source decode proof

`prove-exit-media.py` generated four bounded, source-hashed 600-frame, 20 Hz
synthetic camera streams at the exact capture profile dimensions under
`.runtime-work/c228131-exit-media/`. The pinned `check_four_view_sources` and
`media.audit` fully decoded all 2,400 source frames and bound each receipt to
the same original-shaped frame-map hash. A changed expected frame count and a
swapped camera source each rejected the retained decode receipt. The returned
`exit-media-cpu-proof.json` (SHA-256
`772c94c5b4768ad1e7adb97549658c90d3a6925bdaf7c1cb405487ddaa3c82f2`)
and `exit-media-cpu-tests.log` (SHA-256
`1e47f475e5f503660cc92fccb274fe365847223a1727cc10f24014847e0527d3`)
record the synthetic proof; video and decode receipts remain under scratch.
The proof script SHA-256 is
`dd19f9472b6bdaa4dd6d5de9a89ec80499b2ec673a0e4077cf580aed690b518d`.
The same proof exercised the saved finalizer's `_decode_original_sources` path:
it independently decoded all four exact-profile synthetic streams against the
600-row map and returned matching video hashes. The finalizer now requires
these full pinned decodes for an original attempt before setting
`video_decode_verified: true`, while synthetic review fixtures retain `false`.
It streams camera hashes rather than loading complete videos into memory.
`native/exit_finalize.py` SHA-256 is
`f0328871c92197fd37a78dd6723fce9dc582cc346be1b5d4a7ee4ad63eb0ad41`;
the full package test log SHA-256 is
`6b2b95fa10a0d66ebfec2660e44dcd0b285459b057eff0846a5367e887e62849`.
The independent exit comparison now rejects original-shaped facts lacking a
full source decode for each of the four cameras, and rejects a decode hash
that differs from that attempt's source inventory. Its CPU tests exercise both
rejections. `native/exit_comparison.py` SHA-256 is
`91ecb20eb889443fb889d65fd5e7ead515ae4b202f5c012119bec16e39f2b93a`.
This proves the unselected exit camera source audit path, not actual exit
pixels or original Native coverage. The source-bound saved meter, candidate
runner, selected entry receipts and truthful partial status remain as above.

## 2026-11-30 exit visual review and footprint joins

The unselected saved exit finalizer now requires an independently reviewed device
observation in the source-hashed overview stream. Its Native frame and time must
join the original 600-row frame map, and the observation must precede the measured
footprint leave event. The independent comparison rejects a missing review, a
post-exit review, or a review bound to another overview source. The saved meter
now derives the exit from the captured `footprint_m.min_y` and checks the
captured bounding box against the center and both half-dimensions. This removes
a route where a changed half-width could create a false crossing.

The 11 package CPU tests pass. `exit-candidate-tests.log` SHA-256 is
`3dc80f68bccde0d585fdec79c9bf7d3adcce130207af2f7390b8bb4873b8debe`.
The updated route/meter SHA-256 is
`1acd6871fea9caeb1707cbfca2f6c58a45f344beba15d08cfedfb1acd4acac8d`;
saved finalizer `dc3506073a5e31b1275f5810d883eeb9e5a41a6434cabf9992349c23c1ec5786`;
comparison `855567ba26a1895031e1562f4c15d4792b7deafed6d7245c3921894ebab76877`.
The updated unselected proposal SHA-256 is
`b25e32514eb0927665b5adc5ee6c0c790ff67ee771724e1e91e0fa856aebf008`.

`worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver
--complete` passes. The exact `--complete --require-delivery-ready` command exits
1 because this assignment remains truthfully partial. Frozen C228131 is an
entry-road cell and exported exit-road cells C62472/C62507 have no eligible
motor-vehicle actor. The current exit path is a CPU-tested unselected candidate;
original device pixels, authority and physical completion remain unverified.
Resume from a source-validated motor-vehicle exit binding, then select and run
the exact exit cases and comparison through offline, compatibility, recorded-only
and independent delivery audits before a strict ready claim.

## 2026-11-30 two-route exit paving correction

The previous unselected exit geometry paved only the indicated x=0 m route,
while the outside target asks for a footprint crossing at x=60 m. That would
have sent the outside vehicle off the authored exit road. `native/exit_geometry.py`
now creates a separate non-indicated paved road at x=60 m and checks both road
identities, types and crossing coordinates. `native/exit_runner.py` inventories
both exit roads and rejects Native survey waypoints projected more than 3 m from
each requested point; that distance is an engineering geometry guard, not a
statutory threshold. Original CARLA lane connectivity is still unverified.

All 11 package tests pass after this correction. Current SHA-256 values supersede
the prior section where they changed: geometry
`62bdaddfd6a46e5e2056ad3239f0cf6e01cbe117278e22f6722bffc445509290`,
Native runner `f8c201694e8d6796012894202b5a2fad4a48973498871c084b41e316803eb775`,
test log `bb8ae5113c1cef0f33ff6ef3210c6b8ea8c40f75817cacb68aa609f4cdf454ac`,
and unselected proposal
`ff5c53d82a290999e293fded11387629849b8cb17cefe89cd284a1e9b8db4a27`.
The selected entry bundle remains unchanged; this proposal still needs a
source-authorized motor-vehicle exit cell before selection and exact delivery
proofs.

## 2026-11-30 exit actor-inventory source join

The unselected exit finalizer now requires the captured `access-inventory.json`
and hashes it into both independent access and device reviews. It checks the
inventory's subject ID against the original pose source and the reviewed device
ID against the acquired sign actor; neither review may silently describe another
actor. Diagnostic tests reject a changed reviewed device and a changed inventory
subject. This does not verify the sign's official content or original pixels.

All 11 package tests pass. Current finalizer SHA-256 is
`98ba01cdbdb35535c9340cbe822518da9f207cf8514a312c0549a86bba83185e`;
test log `04a669e6e8c8206a5d2e7d74995ba085e619319498d33c1a19d9ca04be346c4f`;
unselected proposal `6915def34a9fcdcdc6fd7ff9c6c5630af51e9779e4a8bc87ecb3748b5ae2e6d2`.
These values supersede the corresponding hashes in the prior sections.

## 2026-12-01 exit overview pixel binding

The unselected exit saved finalizer now extracts the exact pre-exit overview
frame as decoded RGB and checks its SHA-256 against the independent device
review. This ties the review to the original camera bytes, video frame and Native
frame; a whole-video hash plus a frame index alone did not bind the reviewed
pixels. The original comparison also requires this reviewed-frame pixel receipt
for both exit cases. Diagnostic sources retain `original_device_pixels_verified:
false`; no physical content or legal status is inferred from synthetic colors.

The full four-camera synthetic decode proof passed and rejected a nonexistent
reviewed frame. `exit-media-cpu-proof.json` SHA-256 is
`ddf24075b05e663fdc5cf1b8b951d5f3febb4871b03f4ea5c7981f632ab00b28`;
`exit-media-cpu-tests.log` SHA-256 is
`21bb6570c83811721b69b91018b55afa84035d68e8b828d7e53b6baf9198d4a5`.
All 11 package tests pass in `exit-candidate-tests.log` SHA-256
`db236262d77235a0cd7bf9e0931fac9211f6d6b5dd5e94de9a877f4db1dd1e8c`.
Current saved-finalizer SHA-256 is
`4c9ff783d33c2bacfc4657bc37abc3a0c669710a85cba82f3d98f9104c4e2498`;
comparison SHA-256 is
`2010de0502bd3db03c504d949e96a9560a07ce1ad3bbb1212c6af6b703bc630a`;
unselected proposal SHA-256 is
`e9bfe087dcc938472a49c23aa719e8789182c1a45d63b7feba307e797ebbf67d`.
The selected entry pair remains unchanged. The exit branch still lacks a frozen
motor-vehicle-eligible exit cell and exact selected public proof chains, so the
result remains partial.

## 2026-12-01 exit Native path survey correction

The unselected exit runner previously surveyed hard-coded points at `(0, -3.5)`
and `(60, -3.5)`. Those points are approximately 4.4 m from their authored
ramp centerlines at that y coordinate, so they could fail the runner's own 3 m
preflight even when the paved ramp exists. `native/exit_runner.py` now derives
three survey points per candidate from the exact requested `target()` trajectory,
and requires the middle point to project to road 4 for the indicated exit and
road 5 for the outside exit. The 3 m projection limit remains an engineering
road-placement guard, not a statutory threshold. This checks Native map road
identity at the intended exit path; it does not establish lane connectivity or
physical completion.

All 12 package tests pass, including wrong-road and off-centerline negatives.
Current SHA-256 values: runner
`dd765557720dedb887aad32a6b5e7159167e307ca664e3894727964eb67d103d`,
new test module
`48ea056bb29ba4a0560f54fefd59b17819d572dffb89305626f6e0d305aa8b70`,
test log
`a1c35ae066b519c26144ef70d2c1323c332772b26049722e81f62d82cf0443eb`,
and unselected proposal
`1e35a4adfbe3e5402839cd13d95f4faa75302938dd9a7fb31bab8e9b7f2d9b07`.
The selected entry package remains unchanged. The exit candidate remains
unselected because the frozen exit-road catalog cells do not identify a
motor-vehicle-eligible actor; source authority, actual Native connectivity,
original media and legal outcome remain unverified.

Assignment-scoped `worker_check.py --complete` passes with static checks true.
The exact `--complete --require-delivery-ready` check exits 1 at the truthful
partial/missing status gate; no ready claim is made.

## 2026-12-01 Native capture-seal source binding

The unselected exit saved finalizer now checks `acquisition-provenance.json` and
`capture-seal.json` before processing any original-shaped exit attempt. The
original marker and seal must both identify a non-diagnostic Native capture. The
seal must cover 600 frames, successful restoration, four successful encoders,
and the exact road, inventory, pose, frame-map and camera byte hashes consumed
by the finalizer. The independent original exit comparison requires the
resulting capture/provenance hash binding. Diagnostic fixtures remain explicitly
synthetic and cannot satisfy that original-capture path by removing their
fixture marker.

All 13 package CPU tests pass, including missing seal, changed overview source,
failed restoration and diagnostic provenance negatives. `exit-candidate-tests.log`
SHA-256 is `06d3797bc552f5b7cbeacbfaaa0750dd1f60ead430d7803945f160d3de55b36b`.
The finalizer SHA-256 is
`251c8f65360cf20e86983c3e94aef576cab4254c66b819f86c569f8034661101`;
the comparison SHA-256 is
`48ba53ab60e9ea20d76ac6b3a6028f8413a609c6fb1ac837d43b75a3222b6693`;
the updated unselected proposal SHA-256 is
`9d69e1d0653906b0deb00c31b02890c3632ca9599a0e376d0b440baff928b3a7`.
The exact scoped `worker_check.py --complete` passes. The exact strict variant
still exits 1 at the truthful partial/missing status gate. C228131 is the
frozen enter-road cell; no motor-vehicle-eligible exit-road cell is supplied,
so the exit proposal remains unselected without original authority, Native
motion or physical/ legal acceptance claims. Resume from an eligible frozen
exit binding, then select and run the exact public, saved, delivery and
comparison proof chains before setting ready.

## 2026-12-01 original exit motion-trace join

The unselected exit saved finalizer now requires the 600-row Native `trace.jsonl` for every original-shaped attempt. It checks the capture seal's exact trace hash, then joins each trace sample to the captured pose and frame-map Native identity, time and XY position. Adjacent saved displacement must agree with the saved speed to within 1 m/s; this is an engineering source-integrity tolerance, not a legal speed rule. The independent original exit comparison rejects facts lacking that bound trace receipt. Diagnostic sources remain synthetic and do not acquire original status through this check.

All 14 package CPU tests pass, including altered trace seal, position, frame, speed, missing row and comparison receipt negatives. Current saved finalizer SHA-256 is `2c6d256a4d22b2d02e135394570d04804e5ce1ffeb34326996766079d8b153d1`; independent comparison SHA-256 is `397c5f3275c663d65250b9ab06012164c0637ca7f0d2766ca1f7829437c4c578`; test log SHA-256 is `288af293dd9bd6272328d12b90306e03f7347ac567e1d06532276bde02fa6c13`; updated unselected proposal SHA-256 is `4a618f4a358575fcc431e14992ab5fa7f5e4aa75845b7d0610d9f515370f3d1f`. Reproduce tests from this assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01c SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01c/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`.

The selected entry pair was not changed. Frozen C228131 remains an enter-road cell; exported exit-road cells lack eligible motor-vehicle actors. This exit proof is still an unselected construction and does not establish original device authority, physical movement or a legal outcome. Keep `result.json` partial until a source-validated exit binding permits exact selected delivery and comparison chains and the scoped strict gate passes.

Scoped `worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` exits 0 with static checks passed. The exact scoped `--complete --require-delivery-ready` command exits 1 at `Preparation acceptance failed: partial/missing packages remain`, consistently with the truthful partial status. The missing source-authorized actor binding and selected exit delivery chains remain the next exact work.

## 2026-12-01 measured exit roadway and executable candidate configs

The unselected C62507 Native runner now saves each actual subject pose's nearest driving waypoint road ID, lane ID and projection distance. The saved exit meter requires 600 finite projections within 3 m and source-bound original road occupancy from highway road 1 through the matching branch road 4 or 5 to frontage road 2. The independent comparison requires that road-occupancy receipt for both original-shaped cases. This checks the subject's measured route in the returned pose source; it does not claim CARLA lane topology, official sign authority or a legal outcome.

The runner's CLI now requires an explicit unselected exit config. `exit-candidate/indicated_exit.json` and `exit-candidate/outside_exit.json` each pass `native/exit_runner.py --check --config PATH`, with 600 frames and four source cameras. They remain unselected and are not dispatch entries. The 15 assignment tests pass from this assignment directory using `TMPDIR=../../.runtime-work/c228131-dec01d/tmp SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01d/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`; the log is `exit-candidate-tests.log` SHA-256 `aa82e7e0e89ee7a7fa8512e80966abc629500885a13bdfe2af25f37f18901373`. Tests reject missing per-frame projections, the wrong branch road and a route that never reaches the frontage road.

Current hashes: meter `native/exit_candidate.py` `b4d17927df4784032e505a0bf80c9f621f239c63f7cf96d530bf9aeb216096aa`; runner `native/exit_runner.py` `49559beaa8fa84a07ada3d99bea1e24d6c60e0265f11e9f9ca993268763ed7ea`; saved finalizer `native/exit_finalize.py` `943b18abf2beb73347e193ca854e8c78ea9aa079926f0b1f02ae98ae5c53bfa4`; comparison `native/exit_comparison.py` `67f2b4311d13946d7c05d55740b95626e5c694048a09bb3eec072ce628704fc8`; indicated config `ea7e9909aefdde3b8a92dbe6d16304bd9a34ab0603276d5aaaa2a9b8a9675193`; outside config `91ed7d743005ed3c448321570d330bac7a5664709263498cfe85ba2a9a726bc7`; unselected proposal `131c107209e412dee7d3b2f61d24214b99dc4f41e65b86f02ac962d1fd49bc82`. These supersede older hashes for the changed files.

Exact scoped `worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` exits 0; exact `--complete --require-delivery-ready` exits 1 at `Preparation acceptance failed: partial/missing packages remain`. Logs are under `.runtime-work/c228131-dec01d/`. The frozen C228131 cell remains enter-road and the exported exit-road catalog cells still lack a motor-vehicle-eligible actor. The exit candidate cannot be selected into exact delivery until a source-validated exit binding exists; original Native connectivity and original authority remain unverified. `result.json` remains truthful partial.

## 2026-12-01 linked exit topology and fail-closed Native survey

`native/exit_geometry.py` now authors one shared OpenDRIVE source for both unselected C62507 exit modes. It splits the motorway into roads 1/6/7 and frontage into roads 8/2/9, retains indicated branch road 4 and outside branch road 5, and connects the roads with four junctions and eight lane links. Static checking verifies every link, lane ID and mating endpoint. The authored footprint leave points remain x=0 m and x=60 m. Both candidate configs use the identical road bytes, 600 frames at 20 Hz and the same four cameras; each CLI `--check --config` passes. The route requests now include short highway approach and frontage continuation segments. The original saved meter requires the actual subject's per-frame road projections on mode-specific ordered roads 1->4->2 and 6->5->9; the independent comparison checks those receipts while requiring the common road source hash.

`native/exit_runner.py` independently requires `survey_native_connectivity` before spawning the subject. It anchors on the proper highway road and follows CARLA's forward `Waypoint.next(2.0)` graph, accepting only that mode's highway, branch and frontage sequence. The requested-centerline projection survey also checks the start, midpoint and end roads. CPU tests reject a disconnected path, direct shortcut, wrong branch, broken branch/frontage link, highway reentry, changed authored lane link and displaced authored endpoint. Native import and original waypoint connectivity remain unobserved; `lane_connectivity_reviewed` remains false even if a future Native survey passes.

`native-connectivity-proof.json` SHA-256 is `add20ad648d1859f20420b4d5aebdc84f4db4a385850db852dcf2d43ea62bd69`. `native-connectivity-tests.log` records 18 passing tests, SHA-256 `2443a86016c7b2f664fa99d5bd417ce771990cdefcbccef86c86d437b1d4c4a1`. Reproduce from this assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-topology/tmp SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-topology/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`. Current source hashes: geometry `f2d94821c2f7eef022435e54b78e3f9ada81f5a29ea22c75976c76be4f5e298b`; runner `26635aacf77312110726bfcf356e919d8e09c1902ec351e2d473921a20d7cc3d`; route and meter `4ced4c94c403d00fac29b880db2dc16d1bef5b5b2d5a737b58ff1ccd7318105a`; comparison `a5044831439bac49ba981e1cba6fca1594e34c7c27828ee9c547316d23fc9a84`; updated proposal `7303a77254854eaf9a83ba7bfebb46134ae30d147505761275ed6417e2fe2057`. These supersede prior hashes and road-ID descriptions for the unselected exit candidate.

Scoped `worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` passes. Exact scoped `--complete --require-delivery-ready` exits 1 at `Preparation acceptance failed: partial/missing packages remain`; result status remains partial. Next: validate the authored junction topology in a Native CARLA map and address any import or waypoint graph errors, then obtain a source-validated motor-vehicle exit cell binding and official device/exit authority before selecting exit cases and producing exact public delivery proofs. Neither physical realization nor legal outcome is claimed.

## 2026-12-01 ordered original exit road occupancy

The unselected saved exit meter now checks every original per-frame road projection as one ordered highway -> matching branch -> frontage path. It records exact transition frames and requires the footprint leave event to occur while on the branch. Highway reentry, an unknown-road detour, a premature frontage transition, and returning from frontage to highway all fail. The independent comparison requires integer transition frames bounding the measured exit for both original-shaped cases. This is source-integrity and comparison preparation, not a legal cutoff or proof that Native CARLA traversed the authored map.

All 18 assignment CPU tests pass. `exit-candidate-tests.log` SHA-256 `63c421373317f0fcaa719430d0763d0a2b41322f6797081e1366381772e00abd`; route and meter `native/exit_candidate.py` SHA-256 `696c3466167011fe1fdd88b065701fb402bf4c420e5189cf729cb39ad30a7165`; independent comparison `native/exit_comparison.py` SHA-256 `8571fe923b109c8ab8dea57a53daabf1ec56050c277f88b19d2253630d7c0e86`; updated unselected proposal SHA-256 `b23ce8e9e914e041e3b8dae543098cc86134d4b448970f8783ca6ab1fa22e221`. Reproduce from this assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-resume/tmp SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-resume/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`.

The selected entry pair and its receipts remain unchanged. C228131 is frozen as enter-road; the exported exit-road catalog rows do not authorize a motor-vehicle actor. The exit candidate remains unselected until a source-validated actor binding permits selected public and saved chains. Original CARLA connectivity, official device authority, pixels, physical completion and legal outcome remain unverified. Keep `result.json` partial until the exact scoped strict gate passes.

## 2026-12-01 source-bound unselected saved exit pair

`prove-exit-saved-pair.py` executes the saved meter for the indicated and outside exit requests against the actual authored OpenDRIVE bytes, 600 synthetic body/frame rows and four named frame joins per case. It runs the independent pairwise comparison on those measured facts. The measured footprint leave events occur at frame 172, x=0.0889 m and x=60.0889 m; the source-indicated extent is [-1,1] m. Both outputs and the comparison explicitly retain synthetic provenance, false physical acceptance and no legal result. Four changed-source negatives reject altered road bytes, a missing final frame, an altered camera frame join and a mismatched road hash between cases.

`exit-saved-pair-proof.json` SHA-256 `1b0c4c89d49d430bb0c96cf47efd645840d5de71325a98ff5ae3bd3261f1e3b8`; proof script SHA-256 `24f0ed1b933be4639e6cd33a45b55359ac70b5eb6d60547032e4bcf3de4af341`; command log SHA-256 `ec64f93c7c09bf335ef5be1c918dc50fbce863a113c20ead2eff35d8f38695d3`; updated unselected proposal SHA-256 `b357aa5a80e1eb531ea5bf1be32dc03b960477e34631aaafd68fbd7a4604732f`. Reproduce from repository root with `SCENARIO_PIPELINE_OUTPUT_ROOT=.runtime-work/c228131-dec01-resume/output .venv-cpu/bin/python -B work/training__C228131__NRS-484B-587-1__motor_vehicle_driver/prove-exit-saved-pair.py`. This is a saved-meter diagnostic, not a public compatibility receipt or selected case. Full synthetic camera decode is separately recorded in `exit-media-cpu-proof.json`; this pair proof only checks frame identities.

The frozen actor-binding gap is unchanged. Exact scoped `--complete` passes and the strict variant fails at truthful partial status. Do not select an exit into the C228131 enter-road delivery manifest without a source-authorized motor-vehicle exit cell and its exact public, saved, semantic and independent audit chains.

## 2026-12-01 original exit configuration binding

The unselected C62507 Native runner now writes the exact exit mode, case ID, candidate ID and canonical candidate-config SHA-256 to acquisition provenance and the capture-sealed acquisition context. The saved finalizer checks both against its assignment-local candidate config and verifies the acquisition-context byte hash in the Native seal. The independent original exit comparison requires the corresponding mode-specific config digest and context receipt. This prevents a sealed indicated-exit attempt from being used as the outside-exit attempt, or vice versa, without claiming either attempt was physically acquired or source-authorized.

All 18 assignment CPU tests pass, including wrong-mode, changed config, changed provenance, changed sealed-context and cross-mode comparison negatives. Reproduce from this assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-next/tmp SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-next/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`. Test log `exit-candidate-tests.log` SHA-256 `d91c8e97ddba93e8339c47982e8d76d43ac77bf769f30ebacc658268f385d4f2`. Current runner SHA-256 `4e52575ddb4d255218b9ac80239013e357e3ff4903732ebc57dc1e2ee40e1a85`; finalizer `1f87dc9994b7def70781a13e2ee3b9f5b22ff4e3c1fcb18b6edc0817a89198c2`; independent comparison `79713fe1cb2e61350d4d192aab877db76dfe2d2d1e699bc04f6ebd574feec950`; unselected proposal `64e6f4195d560f5c157f51a28160a9f11fff83ee27f4e3245b88f614d9d30b7b`.

The selected entry pair is unchanged. Frozen C228131 remains enter-road and exported exit-road cells C62472/C62507 lack an eligible motor-vehicle actor. The exit candidate remains unselected without original Native motion, official device authority or physical/legal acceptance. Keep `result.json` partial until an authorized exit binding permits selected public and saved delivery chains and the exact scoped strict gate passes.

Scoped `worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` exits 0 with static checks passed. The exact `--complete --require-delivery-ready` variant exits 1 at `Preparation acceptance failed: partial/missing packages remain`, consistent with the truthful partial status. No ready claim is made.

## 2026-12-01 original exit camera packet integrity

The unselected C62507 Native exit runner now checks each source-camera packet's
Native frame, declared width and height, exact BGRA byte count and timestamp
against the same Native snapshot before writing it to an encoder. The timing
allowance is 10 ms at the 20 Hz capture rate; it is a source-integrity guard,
not a statutory timing rule. This prevents a same-frame packet with truncated
pixels, a wrong capture profile or stale/nonfinite timing from being sealed as
an original four-camera source. The packet check does not establish original
pixel content, physical exit or official sign authority.

All 19 assignment CPU tests pass, including wrong-frame, wrong-width,
wrong-height, short-payload, stale-timestamp and nonfinite-timestamp negatives.
Reproduce from this assignment directory with
`TMPDIR=../../.runtime-work/c228131-dec01-finish/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec01-finish/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-finish/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`.
Runner SHA-256 `09e830be59d6e25f6f15586684bb0ef519f6e81220282f0a916ce4fd365f0a9b`;
test module SHA-256 `bf1c2948ecfe484ec5d60518f0ad9bfb2d0a327b5e4f9f72ecea8e627255c36e`;
`exit-candidate-tests.log` SHA-256 `eb9ba6eaf4431c74a92a18a2a1cf8802e57005de0ebd4dd142d02ba1dc81a08f`;
unselected proposal SHA-256 `65a57f3c28e6fae8d9757e71dc20fdf6e428d5b33508783ba1b8dc08b8caaecc`.

The selected entry pair and its bound receipts remain unchanged. Frozen C228131
is an enter-road cell; exported exit-road cells C62472/C62507 still lack an
eligible motor-vehicle actor. The exit proposal remains unselected pending a
source-validated actor binding and exact public/saved/semantic/audit proof
chains. Keep `result.json` partial until the scoped strict gate passes.

## 2026-12-01 exact unselected exit camera profile

The unselected C62507 Native exit runner now rejects a changed four-camera configuration before starting CARLA. It requires the fixed overview 1920x1080 and three detail 1280x720 source dimensions and a finite field of view strictly between 0 and 180 degrees for each view. This aligns runner preflight with the downstream original-source media audit; the previously added per-packet frame, timing, dimensions and BGRA checks remain in force. It makes no original pixel, physical exit or device-authority claim.

The existing indicated and outside candidate configs pass `exit_runner.py --check --config`. All 19 assignment tests pass, including four new damaged-config checks for wrong width, wrong height, zero field of view and nonfinite field of view. Run from this assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-profile/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec01-profile/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-profile/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`. Runner SHA-256 `d236d5979414e8fac78d51da891e750b671f760d13b16f244b05116be84ba3ac`; `exit-profile-tests.log` SHA-256 `cb661db85c2a7d1262b29ca103aff8c1f94689f4099331e6457933ed4babcbd0`; updated unselected proposal SHA-256 `20ebaf2a5cc534e0cb18fb265ab66780efcf13315e995845db96cad6a07f6e63`.

The selected entry pair and its receipts remain unchanged. The frozen C228131 cell is enter-road; exported C62472/C62507 exit-road cells do not list an eligible motor-vehicle actor. The exit candidate remains unselected pending a source-authorized binding and exact public/saved/semantic/audit proof chains. The scoped `--complete` check passes and the exact scoped strict command fails at `Preparation acceptance failed: partial/missing packages remain`, consistent with `result.status=partial`. Logs are under `.runtime-work/c228131-dec01-profile/`.

## 2026-12-01 fixed geometry in original-shaped exit comparison

The unselected saved exit meter now reports the parsed highway edge and indicated exit interval used at the measured footprint leave event. The independent comparison requires identical values in the indicated and outside facts, even if authority file hashes appear fixed, and recomputes each indicated/outside classification from its measured center and interval. This prevents a pair from changing the reviewed exit extent or highway edge between modes or substituting a favorable classification flag. The interval is source geometry for comparison, not a statutory numeric cutoff invented by the worker.

The two-case synthetic saved proof passes both measured exits and rejects six damaging source/fact changes, including a changed reviewed edge and a false indicated classification. All 19 assignment CPU tests pass, including separate edge, interval and classification mutations. Saved meter SHA-256 `95b86ccb56739a6385ac79f7ffeb737dcb68a794dbccb834ce288232fc7925ed`; independent comparison SHA-256 `7feabadb294dcd9b9e5e8ef689184b3826edfc0ba5df862b1a3cca4f699c6350`; proof script SHA-256 `48c50b82169cf2420387a6473205f4bd79b56a4b22f8363cb70b9eada79f2d15`; proof JSON SHA-256 `39247807d1989eb6b5a4ffab1edaea589eca20fe5a71a794cb8123d38091dc81`; test log SHA-256 `4b5a3ac0918ccfc79354c81d493067e92cff471680d4a18428608d139c432623`; proof command log SHA-256 `0f4f866b2ba8d8f81f477d20e0cbb6aeb978341f13e1723b293a8017188b8921`; updated unselected proposal SHA-256 `bb9bd766d5e275ea1fb9094b591ef6287868d2fb39d45f04f5f71d57a822b084`. Reproduce the tests from this assignment directory using `TMPDIR=../../.runtime-work/c228131-dec01-fixed/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec01-fixed/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-fixed/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`; run `prove-exit-saved-pair.py` from repository root with the same output root.

The selected entry pair remains unchanged. The frozen C228131 enter-road cell cannot supply the exit movement; C62472/C62507 exit-road cells have no eligible motor-vehicle actor in the frozen catalog. The exit proposal remains unselected pending an authorized actor binding and public/saved/semantic/audit delivery chains. These synthetic facts do not verify original CARLA motion, device authority, source pixels or legal outcome. `result.status` remains partial.

## 2026-12-01 authored OpenDRIVE capture binding

The unselected C62507 exit runner now hashes the exact authored OpenDRIVE bytes it passes to Native world generation. It writes that hash into acquisition provenance and the sealed acquisition context. The saved finalizer recomputes the assignment-local authored map hash and requires both capture records to match; the independent original-shaped comparison requires the same binding. Changed provenance, sealed context and comparison hashes are rejected in CPU tests. This joins a future original exit attempt to the actual authoring source without claiming the generated Native map was physically traversed or officially designated.

All 19 assignment tests pass in `exit-authored-road-tests.log` (SHA-256 `325858b62c3cc177576f084708c1d14f845444159cfcb1cbbab4ecf574396b40`). Current source hashes: runner `25b5f6515a5397a0876a3c34d2aa08f6a08aa7f0c5bb35486028610fa73e4610`; saved finalizer `d7aae46d9efbc6df327b799be056ade94ee685e4ca4a678a4af066a87bf3e774`; comparison `87d569846158782b68513ea9afe02d5aab680c7264770c10212e83af91ef0922`; updated unselected proposal `7859e16cfab8ee8a6572e781e52437a404366051236276ea8089b42832cde4a0`. Reproduce from this assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-authored/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec01-authored/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-authored/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`.

Current runtime verification and CPU preflight passed. The exact assignment-scoped `worker_check.py --complete` exits 0 (log SHA-256 `7f0ce8a619b9ea34bec84dc48f03076e611a47c8cb1ab7aa87276e1701a48058`). Its `--complete --require-delivery-ready` variant exits 1 at `Preparation acceptance failed: partial/missing packages remain` (log SHA-256 `d2929cd361a0bd1fb47cb67e009250981e9b9a159c8f52b614476bc8bf5f67ba`). The selected entry pair is unchanged. C228131 is frozen `enter_road`; exported C62472/C62507 exit cells still have no motor-vehicle actor eligibility. This exit construction remains unselected and `result.status` stays partial. The exact next step is a source-authorized same-actor exit binding, followed by selected public compatibility, saved-only, semantic, delivery and comparison proofs before a strict ready claim.

## 2026-12-01 original exit sign actor placement join

The unselected C62507 Native runner now records the spawned sign prop's blueprint and actual location in `access-inventory.json`. The saved original-source finalizer requires a finite prop location whose X coordinate falls within the independently reviewed indicated exit extent. The independent original-shaped comparison requires the same sign blueprint and placement in the indicated and outside attempts. This binds the actual acquired prop to the reviewed extent and fixed comparison condition; it does not establish that the prop is an official device or that the physical exit was accepted.

All 20 assignment CPU tests pass, including wrong blueprint, out-of-extent placement, nonfinite and incomplete locations, and a pairwise prop displacement. Reproduce from the assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-device/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec01-device/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-device/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`. Test log `exit-device-profile-tests.log` SHA-256 `c90dc391f47f25d361b3cba2044f8ade08935fc8b9ee09d7020e7b1029d5c42e`. Current runner SHA-256 `6aad3e95be1fe3f6403e4a5ef91cff77700fb5b392d64ed8e5d908501309f3d4`; saved finalizer `a8fd608f91dff682be348a41397bec80f36869419342edf508d81d7ec7abc776`; independent comparison `1d8d096dae599709a9c39bf1bb432d57cf9718df76597441fa2d540a1328e763`; unselected proposal `04ed4f375e42414dbb2bebf5e3b9c28540abe3efa9b17529fbd4f0f8c7ee7e72`.

Assignment-scoped `worker_check.py --complete` exits 0 with static checks passed. The exact `--complete --require-delivery-ready` command exits 1 at `Preparation acceptance failed: partial/missing packages remain`. The frozen C228131 enter-road cell and the absence of an eligible motor actor for C62507 leave the exit candidate unselected. `result.status` stays partial pending a source-authorized exit binding and its selected public, saved, semantic, delivery and comparison proofs.

## 2026-12-01 decoded sign-region source check

The unselected original exit saved finalizer now requires a reviewed bounding rectangle within the exact overview source frame and verifies both the full decoded RGB frame hash and the cropped sign-region RGB hash. The independent comparison rejects original-shaped facts without that region hash and bounds. This binds a human sign-region annotation to source pixels; it does not determine device content, official authority or physical acceptance from pixels. Diagnostic sources remain synthetic.

A real FFmpeg decode of the retained synthetic overview source at frame 100 passes `prove-exit-sign-region.py` with a 100 by 100 pixel reviewed region; an out-of-frame region is rejected. Proof `exit-sign-region-cpu-proof.json` SHA-256 `867d3ebf437796c2ebe123f44862364b8e6190536fd7185da066573808420197`. All 21 assignment CPU tests pass, including invalid and absent regions in original-shaped comparison. Test log `exit-sign-region-tests.log` SHA-256 `28e024b5c7e0334dd3d9c0ad9c6c53fbf89fc23c4b003f29ec07308828bd306f`; proof command log `exit-sign-region-proof.log` SHA-256 `39d5488e72548a16253fad00a2c543501612a8091049782a89294e4c764097aa`. Reproduce tests from the assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-roi/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec01-roi/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-roi/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`; reproduce the source decode from repository root with `SCENARIO_PIPELINE_OUTPUT_ROOT=$PWD/.runtime-work/c228131-dec01-roi/output .venv-cpu/bin/python -B work/training__C228131__NRS-484B-587-1__motor_vehicle_driver/prove-exit-sign-region.py`.

Current saved finalizer SHA-256 `2cca617b1b80469e5e6b8d7d238a39450edea43381c3fa2ae94298c1a1357f1c`; independent comparison `0f1ece319d9eceb59c1a54b00174c8f5a0afc9fb2c89e8582a4686a857412c99`; updated unselected proposal `6a408a9c63bdf4e25e560052d2a452c7fadc33fb0e0f3426c052d3d10755ca18`. Scoped `worker_check.py --complete` exits 0 with static checks passed; the exact scoped `--complete --require-delivery-ready` exits 1 at `Preparation acceptance failed: partial/missing packages remain`. The selected C228131 entry pair remains unchanged; the C62507 exit proposal remains unselected without a source-authorized actor binding. Keep `result.status=partial` until selected public, saved, semantic, delivery and comparison proofs pass the strict gate.

## 2026-12-01 original sign actor continuity source

The unselected C62507 Native runner now writes `device-poses.jsonl` at every one of the 600 captured frames. Each row records the spawned sign actor ID, blueprint, location, Native frame, video frame and time. The original capture seal includes this file; the saved finalizer requires its seal hash, then joins every row to the frame map and the actor/location in `access-inventory.json`. The independent original-shaped comparison requires the 600-frame join and its exact source hash. This guards the reviewed device identity and placement throughout each attempt; it does not establish legal official-device authority or physical acceptance.

All 22 assignment CPU tests pass, including changed sign actor ID, blueprint, location, frame, time, missing row and altered independent comparison receipt. Test log `exit-device-trace-tests.log` SHA-256 `72b47b8ac81ad1de2daf5a2593ae2ec5dfd4840f1f97ab41e28da69252bb1708`. Reproduce from the assignment directory with `TMPDIR=../../.runtime-work/c228131-dec01-roi/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec01-roi/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec01-roi/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`. Current runner SHA-256 `eabac20b796136531cf5373462e2392b301c1d7157bcc3cbb454b4e8132f1598`; saved finalizer `23541426ecbfa8a974346cb5ff25fdfeaf9b4a322a7315df24e1ac1cc8125dcf`; independent comparison `18bde88e01d250580b8092b0dc8cda80aa80ce117bf701121434975ae4e40c85`; proposal `59f8ee7a687bab7a2d5af9aec5beeae0c90b4a2328d6fe8eb59c26805bb4aec1`.

Assignment-scoped `worker_check.py --complete` exits 0. The exact `--complete --require-delivery-ready` exits 1 at `Preparation acceptance failed: partial/missing packages remain`. The selected C228131 enter-road pair is unchanged; the C62507 exit proposal remains unselected without a source-authorized actor binding. `result.status` stays partial until selected public, saved, semantic, delivery and comparison proofs pass the strict gate.

## 2026-12-01 original exit sign orientation continuity

The unselected C62507 Native runner now records the spawned sign prop yaw in `access-inventory.json` and every one of the 600 `device-poses.jsonl` rows. The saved original-source finalizer requires finite yaw and the same actor orientation throughout the attempt, allowing only 0.0001 degree serialization tolerance. The independent original-shaped comparison requires the same finite yaw in both exit-mode attempts. A changed orientation can change the visible sign face even when the prop location and camera source stay fixed; this CPU guard does not establish the actual sign content or legal authority.

All 22 assignment tests pass (`exit-device-yaw-tests.log` SHA-256 `d721981ebdca18dff4a37b62aa2eaecdd39c79867ecae7f001a1d4943b7fa76e`), including changed single-frame yaw, nonfinite inventory yaw and pairwise yaw displacement negatives. Runner SHA-256 `7ae43bc6826f125de0e510bd23ec06e5bede45042345ebf62592671c8d0c5f8c`; saved finalizer `95637f5ed86ba4dd991b6ac11515dd2e6974a2642680d1a173b5c9758fbd1edc`; comparison audit `32b2d8c18a22fefe0cb8f5026fdb32b7630121fd43ae944d9102c036fa115dc5`; updated unselected proposal `edb441c486da7153d6050206fb363051370d7869c37772818756b419261253c9`.

Exact assignment-scoped `worker_check.py --complete` exited 0 (`owner-scoped-complete-yaw.log` SHA-256 `7f0ce8a619b9ea34bec84dc48f03076e611a47c8cb1ab7aa87276e1701a48058`). Exact `--complete --require-delivery-ready` exited 1 at truthful partial status (`owner-scoped-strict-yaw.log` SHA-256 `d2929cd361a0bd1fb47cb67e009250981e9b9a159c8f52b614476bc8bf5f67ba`). C228131 is frozen as enter-road; the exit-road catalog cells have no source-authorized motor-vehicle actor binding. Keep the exit candidate unselected and status partial until an eligible allocation and selected public, saved, semantic, delivery and comparison proofs pass. No original Native capture or legal result is claimed.

## 2026-12-01 original exit full sign orientation continuity

The unselected C62507 Native exit runner now records the spawned sign prop's pitch and roll alongside its yaw in `access-inventory.json` and all 600 `device-poses.jsonl` frames. The saved original-source finalizer requires finite values and checks each angle against the captured actor's inventoried orientation within 0.0001 degree. The independent original-shaped comparison requires the same full orientation in indicated and outside attempts. This closes a source-integrity gap where the sign face could tilt while its position and yaw stayed fixed. It does not prove the prop is an official device or that its face is readable.

The 22 assignment tests pass in `exit-device-orientation-tests.log` (SHA-256 `52e636b9db846a1c002607b4a179a92e1a679c8cae4f147751599c6d4eb33135`), including changed single-frame pitch and roll, nonfinite inventory pitch, missing roll, and pairwise pitch and roll displacement negatives. Runner SHA-256 `9590cdc3e2bf07f647a34ab4c15f0684a14c6d37791c1ccddd875bc80a5555b0`; saved finalizer `3efd4dfaae35fd8f0159843bc78af2517711addcd3747454a67d88b580aa6840`; independent comparison `2d38c787d7949aa0641151d35ba752bc14ce1f86a9c7c892cf476ccdfb4124b9`; unselected proposal `5fa6113789a6faf0123aa511174516f432b4f617f9b1d807cca5e5d35bda476a`. Reproduce from the assignment directory with `TMPDIR=../../.runtime-work/c228131-dec02-orientation/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec02-orientation/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec02-orientation/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`. Both `exit_runner.py --check --config exit-candidate/{indicated_exit,outside_exit}.json` commands pass. Runtime verify and CPU preflight also pass on the installed environment.

Scoped `worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` exits 0 (`exit-orientation-scoped-complete.log`, SHA-256 `7f0ce8a619b9ea34bec84dc48f03076e611a47c8cb1ab7aa87276e1701a48058`). The exact `--complete --require-delivery-ready` variant exits 1 at the truthful partial status (`exit-orientation-scoped-strict.log`, SHA-256 `d2929cd361a0bd1fb47cb67e009250981e9b9a159c8f52b614476bc8bf5f67ba`). The selected entry pair is unchanged. The frozen C228131 cell is `enter_road`; the exported exit-road cells do not authorize a motor-vehicle actor. Keep this exit construction unselected and `result.status=partial` until source eligibility and the selected public, saved, semantic, delivery and comparison chains pass. No original Native capture or legal result is claimed.

## 2026-12-01 reviewed exit sign actor/frame binding

The unselected original exit saved finalizer now requires the reviewer-marked pre-exit sign frame to name the captured sign actor ID. It joins that ID and Native frame/time to the same row of the capture-sealed `device-poses.jsonl` source, then returns the pose-source SHA-256 with the reviewed frame receipt. The independent original-shaped comparison checks both against the inventoried actor and source hash. This rejects a visually marked region attached to another sign actor or a mismatched pose row; it does not establish that the pixels depict an official device or that the original exit was physically accepted.

All 23 assignment tests pass (`exit-reviewed-actor-tests.log`, SHA-256 `7b65824e1b263e7602786de85d110ce4b9a0136337cc7be86685e4888f074e12`), including wrong review actor, wrong captured actor, wrong Native pose frame and independent comparison source-hash negatives. Current saved finalizer SHA-256 `b3d326171ccd0cb11349669803cb62cc37600aa0246f6ce000e5425dba0b3f16`; independent comparison `ccdbb40cd6135b41e7edfe979342bcee71a447df127dbf7a387293c3b4dd01f2`; unselected proposal `0897e444f8cd69c6920ce706c1a8469495a23fb80eb9d4defa4dfa9a2a5599fd`. Reproduce from the assignment directory with `TMPDIR=../../.runtime-work/c228131-dec02-review-actor/tmp MPLCONFIGDIR=../../.runtime-work/c228131-dec02-review-actor/mpl SCENARIO_PIPELINE_OUTPUT_ROOT=../../.runtime-work/c228131-dec02-review-actor/output PYTHONDONTWRITEBYTECODE=1 ../../.venv-cpu/bin/python -B -m unittest discover -s tests -p 'test*.py' -v`.

Scoped `worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` exits 0 (`exit-reviewed-actor-scoped-complete.log`, SHA-256 `7f0ce8a619b9ea34bec84dc48f03076e611a47c8cb1ab7aa87276e1701a48058`). Its exact `--complete --require-delivery-ready` variant exits 1 at truthful partial status (`exit-reviewed-actor-scoped-strict.log`, SHA-256 `d2929cd361a0bd1fb47cb67e009250981e9b9a159c8f52b614476bc8bf5f67ba`). The selected entry pair is unchanged. Frozen C228131 remains `enter_road`; `inputs/coverage/candidate-cells.json` gives both exported exit-road cells C62472 and C62507 `candidate_ego_parties=[]`. Thus no source-authorized motor-vehicle exit binding is available for selecting this candidate; original official-device authority and Native capture also remain unverified. `result.status=partial`.

## 2026-12-04 current catalog correction

The current frozen `inputs/coverage/candidate-cells.json` does authorize `motor_vehicle_driver` for grounded, unallocated C62507 `exit_road` under NRS-484B-587-1. This supersedes the November empty-actor catalog diagnosis above. Lead reviewed `work/_shared/branch-coverage.json` `additional_bindings` now binds the same-law, same-actor, same-set supplemental assignment `training__C62507__NRS-484B-587-1__motor_vehicle_driver` to this original C228131 entry assignment. Its two exit cases are in partial CPU construction. This entry package remains partial until full-branch delivery is actually complete and its own strict gate passes.

## 2026-12-04 selected supplemental exit strict pass

`training__C62507__NRS-484B-587-1__motor_vehicle_driver` is now a separate CPU `ready` supplement with two selected exit cases, three tested fallbacks per case and exact scoped strict gate exit 0. The frozen C228131 `enter_road` package still truthfully remains `partial`; its from-highway requirement remains `alternative_pending` rather than falsely assigning exit observations to an entry-only case. The next original-package task is assignment-level full-branch reconciliation under the existing contract and a fresh exact scoped strict gate, while preserving the selected entry proofs. No original physical or official-device acceptance is claimed.

## 2026-12-04 entry fallback expansion and current scoped gate

The two selected frozen C228131 entry cases now each have primary, fallback1, fallback2 and fallback3. Fallback2 uses common steering gain 0.05 for persistent lateral oscillation after fallback1; fallback3 uses 0.13 for understeer or delayed edge crossing with stable low lateral error. Their triggers are recorded in `execution-manifest.json`; law, cell, actor, selected case, four cameras, 30 s capture and observations stay fixed. Four new constructions each passed `runtime.py offline` and public `runtime.py compatibility` with positive and missing-source negative receipts. Direct current-runtime `candidate_constructions.validate(required=True, candidate_count=4)` passed for both cases. The selected manifest SHA-256 is `bcfc9503d8bd10b7ec067a3546343127d887b5d58e0df409d941442918bb8622`.

The exact `.venv-cpu/bin/python worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete` command exits 0. The exact `--complete --require-delivery-ready` command exits 1 with `Preparation acceptance failed: partial/missing packages remain`, as required by truthful `result.status=partial`. An in-memory ready dry probe reaches the specific validator error `Full branch ready plans cannot leave requirements pending or unassigned to cases`: the from-highway exit alternative has C62507 supplemental case IDs, while the frozen C228131 `enter_road` assignment contains only entry case IDs. C62507 separately passes its own scoped strict gate. Reconciliation must preserve the frozen cell and the separate exit branch without presenting exit observations as entry-case measurements. Original Native capture and legal acceptance are unclaimed.

## 2026-12-04 C228131 selected entry strict CPU pass

The earlier `alternative_pending` diagnostic above is superseded. `case-plan.json` now keeps the four entry-specific dispositions as `selected_required` and records the from-highway alternative in `supplemental_branch_dispositions`, with the reviewed C62507 same-law, same-actor exit-road binding. This preserves the frozen C228131 `enter_road` cell and does not assert exit measurements for entry cases. The shared full-law matrix now has runnable onto-highway C228131 and from-highway C62507 comparisons.

Both C228131 entry cases have a primary and three distinct fallback constructions. All eight candidates pass current pinned runtime public compatibility with positive and missing-source negative receipts; the manifest is bound to runtime SHA-256 `c29d825006b7fc21c92013810d0089bf2866084eb953cecbe3bc62443830b5fc`. Exact GPU preparation, execution, capture, saved processing, owner release, additional audit and comparison commands are authored. An in-memory ready probe passed the scoped preparation check. The required on-disk `.venv-cpu/bin/python worker_check.py --assignment training__C228131__NRS-484B-587-1__motor_vehicle_driver --complete --require-delivery-ready` command exited 0 with `static_checks_passed: true`; `result.status=ready` means CPU delivery preparation only. Original Native motion, installed-device authority and content, actual pixels, physical acceptance and legal outcome remain unverified.
