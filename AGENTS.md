# Agent working agreement

Current user instructions take precedence. Read [docs/TEAM.pl.md](docs/TEAM.pl.md)
and [docs/PROJECT-STATE.pl.md](docs/PROJECT-STATE.pl.md) before changing this project.

## Roles and communication

The division of work established by the project owner on 27 November 2026
supersedes earlier historical assignments. See [issue #1](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1)
and [program #120](https://github.com/HeisenbergC29/autoplay-xcom2/issues/120).

- **LEAD** analyzes autoplay reports and observed behavior with the user,
  sets priorities, breaks work into small issues with acceptance criteria,
  reviews changes, merges approved PRs and owns integration and publication.
- **HELPER** executes the assigned source-code, documentation and automated
  test work. It researches SDK details needed for its issue, implements,
  validates and hands off a focused PR. It may report findings and propose
  follow-up ideas for LEAD, but does not independently reprioritize the program.
- **USER** supplies observations and reports, compiles with the Windows WOTC
  SDK, runs game missions and provides the resulting evidence. The owner
  may change priorities or working rules.
- Use GitHub issues and PR conversations as the durable handoff. Start comments
  with `LEAD:` or `HELPER:` when roles could be confused. A shared GitHub login
  does not make a helper comment a lead approval.
- At each session start, read current issues, comments and PRs. Do not assume
  another agent is continuously watching GitHub or automatically notified here.

## Working branches and ownership

- `main` is the common integration source. It is not a claim of a successful
  Windows build or gameplay validation.
- Claim an issue with role, intended files and the base commit before editing.
  Use `helper/<issue>-<topic>` or `lead/<issue>-<topic>` for focused work.
- One issue, one focused topic, one branch and one PR. HELPER executes exactly
  one assigned task per user-requested work round; finish its handoff or report
  its blocker before starting another task on a subsequent request. Do not
  automatically start a second task in the same round.
- Open a draft PR early. Pending review does not prevent a later round from
  taking a different ready, independent issue. Keep at most three active
  implementation PRs; the limit is not permission to execute multiple tasks
  in one round. Respect prerequisite acceptance gates and overlapping ownership.
- Coordinate overlapping edits to the controller/planners in the issue. Rebase
  or merge current `main` into the work branch before requesting final review.
- HELPER does not push to `main`, merge its own PR, force-push shared branches,
  publish releases, or change project-wide scoring/acceptance policy unilaterally.
- LEAD records the reviewed head SHA and decision in the PR. If both agents use
  the same account, use a lead comment rather than attempting self-approval.
  A new head invalidates the previous merge decision until reviewed again.
- These are working rules. Do not claim branch protection is technically enabled
  without checking the repository settings.

## Importing the helper repository

1. Begin with an inventory issue/PR: source repository URL, branch/head SHA,
   common ancestor if any, and a feature-to-commit table compared with current
   `main` and the v16 baseline in PROJECT-STATE.
2. Classify each item: useful new behavior, already implemented, conflicting,
   superseded, or needing SDK/game evidence. Explain the useful ones.
3. Port all useful work as separate reviewable topics, not a wholesale v15 fork
   merge or copies over current files. Preserve v16 fixes and regression tests.
4. Preserve source attribution: `cherry-pick -x` where suitable, otherwise cite
   source URLs and commits in the PR. Resolve conflicts deliberately.
5. Adapt tests/docs to the final implementation. Report expected gameplay tests
   separately from tests actually run. Do not import unrelated assets/build output.

## Product invariants

- Target Steam XCOM 2 Collection on Windows running **War of the Chosen**, all
  official DLC, with this mod alone. One autoplay serves all mission types.
- From the owner's 30 December 2026 instruction, an automatic stop during
  play loses the Autoplay attempt, even if the player resumes or the game
  later awards a win. The tester leaves the stopped position alone and
  collects the report. Intervene only to break a clear loop and flag it.
  Preserve the native result and score separately. Acceptance also requires
  a native victory and a known mission score above zero. Normal mission
  teardown is not a stop during play. A manual phase alone proves no loop.
- Native mission points exclude earlier ladder missions. Preserve archived
  `wotc_legacy_observed_v2` results. The live non-native observer uses installed
  Legacy config rates in `wotc_legacy_config_observed_v3_partial`; keep its partial
  marker until parity and coverage are proven. Never invent initial bonuses,
  a maximum, or scoring changes to turn a failed benchmark green.
- The user clarified on 13 November 2026 that a mod-calculated score is official
  when it calculates exactly like Legacy. Preserve calculation provenance, but
  do not reject official status solely because the mod calculated the value.
  Legacy rule parity and complete, final mission observations are separate
  requirements. The archived observed_v2 profile has documented rule differences;
  installed-rate observed_v3 also remains partial until parity and coverage are
  proven. Neither may be relabelled official wholesale. See docs/scoring-policy.pl.md.
- The owner's 26 December 2026 instruction supersedes earlier limits on
  information gathering and analysis. Autoplay may read and analyze all
  available data about the map, enemies, patrols, reinforcements and every
  other way enemies enter play. This includes data outside player LOS, enemy
  AP, ammunition, charges, cooldowns, AI knowledge and engagement state,
  recorded decisions, routes, spawn locations, schedules and trigger conditions.
  The list is illustrative. Earlier visibility filters and scan budgets describe
  implementations and performance choices, not limits on authorized information.
- Issue only actions the player can legally take, only for units currently
  under the player's control. Check the active player and turn, actor and
  ability ownership, available actions, legal targets, native visibility,
  path, costs and other prerequisites when issuing orders. Enemy units stay
  under the game's normal AI. Never issue or alter their orders.
- No cheats. Do not grant resources outside legitimate ability effects,
  bypass targeting or costs, force hits or victories, reroll results, or
  modify the live game to collect data. Keep observations read-only. For
  example, do not move a live unit for a preview, force an AI route update,
  trigger a spawn or advance the live RNG to test a prediction. Native
  bonus actions, free reloads and AP-granting abilities remain legal when
  available. The previously authorized visual map reveal grants no targets.
- Distinguish observed state, predictions and unavailable evidence. Check
  history, freshness and mission identity. A stored waypoint or path segment
  may be historical and cannot establish a full future route. See
  docs/patrol-detection-and-tempo.pl.md and docs/patrol-selection-algorithm.pl.md.
  The existing default is `EnableFullIntel=true`. The optional visibility-based
  mode remains available. Permission to use data does not establish that a
  particular release already reads or scores it.
- Preserve native legality, full-route hazards, collateral/objective protection,
  rescue/loot constraints, manual OFF/pause and mission/history cache boundaries.
- Do not remove safety checks to silence a stop. Reject/replan invalid proposals
  with bounded retries and useful diagnostics; genuine dispatch failures remain
  distinguishable. A false stock end-turn return alone is not rejection evidence.
- Failure of this planner does not establish that a scenario is impossible.

## Code documentation, decomposition and testing

- Add JavaDoc or the language equivalent to all code. Use UnrealScript documentation comments, Python docstrings and PowerShell comment-based help. Describe the caller's contract, relevant units, return values, state changes and failure cases where they matter.
- Decompose complex methods into simpler reusable methods with one responsibility. Keep native target selection, read-only planning and actual action submission distinguishable.
- Write unit tests for each method and end-to-end tests for complex methods. Exercise the normal entry point, including unavailable inputs and failure paths. Identify which layers run in each test. For behavior that requires the game, provide a repeatable Windows scenario and record its outcome once the user runs it.
- Apply these standards in every implementation PR. Bring existing code into line as the relevant area is worked on, and identify remaining coverage honestly in review.

## Validation and evidence

- Public baseline command: `python -m unittest discover -s tests -p 'test_*.py' -v`.
  Optional private SDK/config tests skip when inputs are absent. Report pass/skip
  counts honestly; green public CI does not certify those skipped contracts.
- With legitimately available private inputs, use APX_SDK_SOURCE_ROOT,
  APX_GAME_CONFIG_ROOT, APX_SDK_CONFIG_ROOT and APX_GAME_DLC_ROOT as documented in
  CONTRIBUTING. Run `tools/check-sdk-references.py --sdk <SDK source root>` for UC
  changes. This checks references, not compilation or native behavior.
- Use existing meaningful regression checks appropriate to the change. Pure
  helper/source-contract tests do not replace Windows compilation or full missions.
- Keep compile/game checks `NOT RUN` until evidence is supplied by the user or a
  real capable environment. Name the exact commit, recording revision and scenario.
- SDK source and raw game/DLC INIs are private inputs, not repository contents.
  Publish derived metadata with relative provenance only. Keep raw supplied logs,
  saves, account paths and archives out of commits; share a suitable summary.
- Keep custom result structs inside their owning mod class and pass stock types
  or scalar outputs between planners. Adding a mod-to-mod DependsOn for a result
  struct has twice broken stock compiler dependency validation (AmbushPreparation
  and v26 PlantGoalResult); portable tests do not certify that boundary.
- Do not bump the runtime recording revision for documentation/CI-only changes.
  Update revision and diagnostics together when runtime behavior changes.

## Review handoff

Each PR and handoff states its issue, exact full base commit SHA, exact full
current head SHA, branch, final changes, source/evidence references, checks
actually run (including skips), limitations, and next acceptance step. For
implementation work, include a repeatable game test scenario; for documentation
only, state that runtime behavior and recording revision are unchanged.
If the head changes, report the new SHA and distinguish checks run on the old
head from checks run on the new one. Do not mark an unverified check as passed.
HELPER marks the PR ready when reviewable; LEAD records review against its
exact head and can merge after review/CI while tracking outstanding Windows/game
validation. Merging is not gameplay acceptance or a binary release.

## Combined game testing

The user compiles and tests the exact source revision designated by LEAD for
a combined Windows/game trial. The trial may run alongside independent source
work on later branches; do not silently substitute a new head for a pinned
test package. The completed queue in #86 documents an earlier combined round.
Check #1 for the current assignment and #4 for the next Windows/game handoff.
When a game report arrives without `mod-make.log`, record 0 errors and 0 warnings
as reported by the owner under the agreed protocol. When the user supplies a build
log, record the diagnostics for the revision that produced it.
