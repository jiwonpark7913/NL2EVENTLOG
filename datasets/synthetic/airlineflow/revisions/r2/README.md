# AirlineFlow R2 — semantic-review candidate

Base: `a86c8348f6674c2a43100f6f8c6a1bde317878f2`. Separate opt-in revision; legacy registry, DB, Gold, method and results remain unchanged. **Not frozen or approved.**

Main L15: 90 requests (55 EE, 20 EI, 15 IE, 0 II). Keep 57 prior Test requests; move Q52/Q56/Q60 to diagnostic only. Add Q73–Q76 (four distinct logical-depth-4 Golds), Q77–Q93 (17 EI paraphrases), Q94–Q105 (12 IE paraphrases). Q106–Q107 are separate L20 physical-four-JOIN candidates, not pooled with L15. Pilot Q01–Q12 unchanged. Main panel contains 53 distinct Gold groups. Counts are candidates, not targets requiring retention if semantic review fails.

## Depth convention

The original registry counts a logical source-to-case FK path including the terminal entity, even if the key can be projected from the referencing table. Q73–Q76 have 4 logical edges and 3 physical joins; do not report these as four physical joins. Q106–Q107 use four authored physical joins (event → bag leg/security visit → passenger leg → flight dispatch via shared flight_id → aircraft) and project the operating airline key. They are L20 supplementary tests, not a proof of minimal SQL depth. No forced redundant terminal joins.

## Gates

1. Run build.py from a checkout that includes DB binaries, with a new output directory. It checks pinned DB and Standard DD checksums, independently reconstructs new references, checks expected source occurrence totals, verifies old reference SQL against committed Gold for retained groups and generates evaluator-only CSV and manifests. A successful run is technical evidence only.
2. Independently adjudicate all candidate texts, especially Q51/Q55/Q59 and new IE, with query and ordinary DD before revealing Gold. Reject ambiguous Case Notions or event boundaries rather than treating fixture bijections as semantic equivalence. Aggregate flight/reservation/passenger/airline logs are chronological occurrence logs; no individual duration inference from aggregated traces.
3. Recompute occurrence-level Pilot overlap for new Golds, refresh PI/ESpec, DFG, HTML and production scorer tests; do not overwrite old scores. Record actual reviewer verdicts. No model inference until approved. Use a common Standard DD per variant and group-aware uncertainty estimates.

The existing Q57–Q60 Gold is 35,030 events; old 1,488/48 caveat is stale. This revision does not copy the stale caveat. Existing scorer contracts remain unchanged. No SQL replay was executed by this commit.
