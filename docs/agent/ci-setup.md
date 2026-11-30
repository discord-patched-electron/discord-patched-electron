# CI runners

Checks and packaging use GitHub-hosted runners. New Electron compilations use
Blacksmith through `build.yml`; package jobs never compile Electron.

## Check selection

`check.yml` uses `scripts/ci_scope.py` to select checks for pushes and pull requests.
Documentation-only changes format the changed Markdown with pinned Bun tools.
Source changes run repository-wide lint and select unit suites and integration
jobs from their inputs.

| Change                                                         | Additional checks                                                           |
| -------------------------------------------------------------- | --------------------------------------------------------------------------- |
| README, contributor guides, agent notes and skill instructions | Changed Markdown formatting                                                 |
| Release-note metadata                                          | Validate the actual metadata through the release parser                     |
| Release-note code and selected release/CI test files           | Focused Python release and CI tests                                         |
| JavaScript unit test files                                     | JavaScript unit suite                                                       |
| Other approval/AUR/discovery code and unit test files          | Full unit suite                                                             |
| App settings, updater, package assets and templates            | Arch packaging                                                              |
| Launcher                                                       | Arch packaging (shell syntax is already covered by lint)                    |
| Audio adapters or patches                                      | Arch packaging and application audio                                        |
| Krisp patcher                                                  | Arch packaging and native baselines                                         |
| Camera support                                                 | Arch packaging and camera binary compilation                                |
| Capture producers, hooks, protocols and their build scripts    | Arch packaging, native baselines and independent capture bundle compilation |
| AppImage builder, dependency bundle and dedicated fixtures     | AppImage build and launch without FUSE                                      |
| Shared release packager or AppRun                              | Arch packaging and AppImage                                                 |
| Compiler cache                                                 | Real compiler cache check                                                   |
| Native/audio test fixtures                                     | Their corresponding integration suite                                       |
| Client lock                                                    | Native, audio, Arch and AppImage package checks                             |
| Source lock, imported Electron patches and source assembler    | Focused source tooling tests and source assembly                            |
| Dev manager and manual-only benchmark/graphics/popout tools    | Unit suite only                                                             |
| Runtime compatibility/import pins                              | Native and package checks                                                   |
| Shared dependencies, selector/entry point and unfamiliar paths | Full checks                                                                 |

Mixed changes use the union of their scopes. The docs rules cover README variants,
root guides, Markdown and known image formats under `docs/`, and skill
`SKILL.md` files. Shipped notices and capture documentation also exercise the
builds that carry them. Unfamiliar inputs still select full checks.
The shared setup action, language/dependency pins, channel/input primitives,
`ci_scope.py` and `check.yml` keep full coverage because they control the complete
job graph or environment. A selector/entry-point edit therefore validates the
whole routing once; subsequent documentation edits do not inherit that scope.
Source-only changes do not run application probes against an unchanged runtime.
No check here recompiles Electron; compilation remains a separate budgeted workflow.

Only `agents/skills/*/SKILL.md` is classified as skill documentation. Executable
helpers and other new skill resources keep full checks until explicitly scoped.

AppImage validation is a job in `check.yml`, selected from the same complete diff
as Arch packaging. There is no separate AppImage push/PR workflow or path filter
to keep synchronized. Its dedicated builder changes select AppImage rather than
Arch; shared package creation and AppRun changes select both.

The **Checks complete** job requires every selected check to pass. New
revisions cancel previous runs of the same PR. Main pushes and manual runs
have independent groups so a small follow-up cannot cancel checks selected
for an earlier push.

Main can reuse source assembly, Arch, AppImage and audio checks from a
successful same-repository PR attempt with the identical Git tree, selected
checks and dependency refresh week. Missing, stale or failed evidence selects
fresh checks. The lookup gives a matching in-progress attempt up to seven
minutes. Main source tests and bundled native evidence continue to qualify
release inputs independently. A manual dispatch runs the full graph.

To inspect a commit range locally:

```sh
uv run python scripts/ci_scope.py --base BEFORE_SHA --head AFTER_SHA
```

## Workflow ownership

Keep a workflow boundary when its inputs, permissions or lifecycle differ. Share
stable tool installation through `.github/actions/setup-project`; keep system
packages and sandbox rules with the job that needs them. The Arch job deliberately
installs only Bun on the host; Python and compilers live in its container.

Arch packaging and audio use one multi-stage image recipe and share its
BuildKit base layers. The Arch and AppImage dependency images refresh weekly.
AppImage downloads retain their checksum verification on cache hits. Checks
restore a bounded sccache store for Rust compilation. The audio job prepares
each Wayland client once, then gives each backend and picker case a private
copy and waits for the portal's readiness signal before launching Electron.

| Workflow               | Responsibility and reason to retain it                                                                                                                                                                                           |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `check.yml`            | One push/PR entry point, complete-diff selection, source/unit checks, source assembly, helper compilation, Arch/AppImage and selected runtime/audio checks; one required completion gate.                                        |
| `native-runtime.yml`   | Reusable exact-client native video/Krisp checks; custom runtimes also exercise frame lifetime and safeStorage. Bundled and custom runtime checks protect different compatibility boundaries.                                     |
| `app-audio.yml`        | Reusable isolated X11/Wayland capture and audio checks. PipeWire and PulseAudio cover different supported servers; the manual picker covers a separate selection path.                                                           |
| `package-check.yml`    | Reusable Arch recipe build with a dummy runtime; catches recipe/container failures without compiling Electron.                                                                                                                   |
| `update.yml`           | Discovery, durable scheduling and immutable client snapshots; polling is operational work, not a redundant test suite.                                                                                                           |
| `build.yml`            | Source preflight, paid compiler budget, checkpoint recovery and runtime artifact production. Preserve these steps and healthy retained objects.                                                                                  |
| `import-runtime.yml`   | Verify and import a locally compiled runtime without allocating a hosted compiler.                                                                                                                                               |
| `release-channels.yml` | Fan out successful imported/compiled runtimes to enabled client channels.                                                                                                                                                        |
| `release.yml`          | Qualify the exact candidate and package formats, fresh-profile relaunch, mods and signed update activation before publication. Standalone dispatches need their own lint/tests; an earlier PR run does not qualify these inputs. |
| `approve-release.yml`  | Explicit approval of already tested signed artifacts, followed by AUR publication.                                                                                                                                               |
| `publish-aur.yml`      | Retry AUR publication of an already approved release without repeating approval or rebuilding.                                                                                                                                   |

Do not merge approval into discovery or compilation just to reduce file count.
Do not replace real install/launch/update tests with assertions about workflow
text. Container setup, checksum verification, sandbox exceptions, budget checks
and diagnostic uploads each support a retained execution boundary.

## Test design and coverage

Use the existing runners: Python `unittest`, JavaScript `node:test` with strict
assertions, and Cargo. `bun run test` overlaps JavaScript with Python, then runs
the Cargo suite after Python's native fixture builds release their outputs.
It reports every suite's failures and exits nonzero if any fail. Python reports
its 15 slowest cases. JavaScript discovery
uses `tests/**/*.test.cjs`; Electron fixture entry points remain outside that
naming pattern. Python discovery uses `test_*.py`.

Choose tests by the failure they detect, not by a target count or blanket rule
that every edit needs a new test:

- Exercise observable results, recovery, ownership and invalid inputs. Keep tests
  for update atomicity/signatures, native ABI bounds/lifetimes, selector fallback,
  content identities, package installs and sandboxing even when they are costly.
- Patch-generation text assertions can protect exact byte edits or fail-closed
  upstream layouts. Prefer executing the patched fixture where practical. A
  string assertion alone does not establish desktop or native behavior.
- Do not test that a script contains a particular glob, function name or markup
  fragment when executing that script/suite already covers the requirement.
  The removed `test_fixture_markers_are_staged_with_native_receiver` only checked
  the spelling of a `package.json` glob; it neither staged nor ran a receiver.
  Recursive discovery and the actual receiver tests cover the intended behavior.
- Extend a nearby behavior test before adding a second fixture for the same
  contract. Avoid whole-workflow snapshots, duplicate syntax checks and tests for
  reversible copy/style edits. Do not delete distinct positive/negative controls
  because their setup looks similar.
- Use `t.mock` and its automatic teardown for JavaScript dependencies and clocks;
  use `unittest.mock`, temporary directories and cleanup hooks for Python.
  Advance a mock clock for scheduling assertions. Real process/IPC/native tests
  still need readiness handshakes, bounded waits and guaranteed cleanup.
- Synthetic native fixtures prove their exercised ABI/ownership contracts, not a
  real GPU, portal, camera or call. Settings mock tests do not prove layout or
  focus parity; use the settings harness for those changes. Candidate checks
  must use the candidate snapshot, not merely the bootstrap locks.

A library migration needs a specific missing capability. Adding pytest, a second
JavaScript runner, a homegrown scheduler or a coverage percentage gate does not
by itself improve these boundaries. Coverage gaps should be stated as missing
behaviors and addressed with the appropriate fixture or end-to-end check.

## Reusing source verification for release

Release packaging calls `source_verification.py` before creating release
packages. Independent staging and the initial launch can proceed while the
main test job runs. Source verification reuses the successful `tests` job from
the exact source SHA's main-branch push after source lint, Rust lint and unit
suites succeed. The repository, workflow path, event, branch and full commit
must match. Verification waits for pending jobs within a deadline.
Failed checks stop the release. Missing or partial proofs require fresh source
verification. The retained `source-verification.json` identifies the reused run
and job. API failures never authorize a skip.

Bundled native qualification can also reuse its exact main-push job when the
client entry matches the bootstrap lock and the downloaded report proves the channel,
bundled runtime, native fixture and offline Krisp all passed. The report's client
digest must match; different clients or custom runtimes require their own checks.
`native-reuse.json` retains the original job/artifact identity.

Candidate module/runtime, audio, launch/mod preservation, package installation,
signed update activation and signing gates still run against exact release
inputs. A dummy Arch runtime, bundled baseline, custom runtime and installed
package test cover different contracts. Approval validates the successful release
workflow, signatures and artifact identities, then promotes those same files;
it neither rebuilds nor repeats the qualification suites.

## Desktop launch timing and fixture ownership

A module-only portable app follows the same cold download/preparation path as a
minimal bootstrap. Both receive a bounded 300-second preparation budget; a local
app with staged modules receives 120 seconds. Completing Welcome starts one
120-second login budget after the persisted setup marker is visible and the
Welcome window has closed. Repeated polls never extend that deadline. Login,
module pins/APIs and popout handshakes remain required.

Launch reports retain the phase, elapsed time, timeout budget and last probe
error. The CLI owns one temporary profile across first launch and relaunch and
removes it on success or exception. Callers of `check()` own any supplied profile;
the mod and signed-application-update fixtures retain theirs only until their
multi-launch sequence ends. Keep reports and console logs after cleanup. The
shared mod action also removes downloaded installers through an EXIT trap.

Popout qualification captures the new browser target after its loaded handshake,
closes it, and requires that exact target ID to disappear before reusing its native
registration key. A fixed delay or `WindowProxy.closed` cannot prove teardown.
Welcome/Settings finish actions acknowledge readiness in one DevTools request,
then dispatch in another; the persisted setup marker and closed window establish
completion even if finishing destroys the target before its command replies.
Transport, protocol and JavaScript errors remain explicit failures.

Settings hover/pressed checks wait for the exact computed state; resize checks
wait for both dimensions and restore the observed bounds. Initial settings size
is display-clamped, so a test must not assume every Xvfb display permits
1100×800. Polling uses monotonic clocks; deadlines bound failures rather than
substitute for readiness. Other fixed sampling/animation waits are not all
replaced by this focused release/settings audit.

The shared fixture storage helper removes private runtime/profile copies and
retains cleanup receipts. Native diagnostics preserve processed synthetic WAVs
and voice logs outside the profile for post-run analysis. CI retains these logs
and receipts; completed checks do not require retaining executable copies.

## Failure-history triage

The 2026-11-12 CI review inspected the latest 100 runs and available failed-job
logs (2026-11-04 through 2026-11-12). Local raw evidence is under `out/ci-review/`
(`runs.json`, `<run-id>.log`); hosted links below identify the retained inputs.
This sample is not a coverage measurement and does not prove hosted fixes until
new workflows execute.

- Local verification exposed a KMS descriptor-count race: `strace -f` showed
  libtest opening `/sys/devices/system/cpu/online` while the DRM fixture counted
  `/proc/self/fd`. The count changed despite correct resource cleanup, then the
  failed assertion poisoned the shared test mutex. Count aliases of the fixture's
  resource instead: named memfd exports for DRM and the transferred socket's inode
  for rejected requests. Keep positive live-descriptor and post-cleanup assertions;
  do not disable parallel tests or relax leak checks to a permitted range. The
  failing full-suite log, isolated reproducer and syscall trace are in
  `out/ci-review/tests-final.log`, `kms-repeat.log` and `kms.strace`.
- [Compiler recovery run 43222756115](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/43222756115)
  and repeated attempts fail in `git am --abort` because the runner has no
  committer identity. Recovery now supplies command-scoped identity. The regression
  creates a real conflicted mail patch with global/system identity disabled and
  checks that recovery preserves an untracked compiled object. It fails before
  the fix. This fixes recovery, not the original upstream patch conflict in
  [run 42057144790](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/42057144790).
- [Run 43114815671](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/43114815671)
  rejects an unreviewed H.264 VA-API native module in audio qualification, while
  package qualification also fails its launch checks. Keep those gates; resolve
  the candidate through the complete upstream review. Passing local bootstrap-lock
  tests does not resolve this candidate.
- [Run 42415765822](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/42415765822)
  exposed an unavailable PipeWire header constant and a read-only HEVC build path
  in the Arch container. The current workflow mounts `out/` writable. Retain both
  Ubuntu compilation and Arch packaging: they catch different host assumptions.
- [Run 42418384745](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/42418384745)
  failed encoder scope and native call-shape assertions. These are meaningful
  contract failures, not evidence to delete native tests.
- [Run 42436865424](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/42436865424)
  failed the Wayland fixture; later startup changes address cold enumeration.
  Native runtime, initial bootstrap and module API failures also appear elsewhere
  in the sample. Keep isolated launch/relaunch and audio diagnostics to distinguish
  timing/setup failures from regressions; do not add blanket retries.
- [Run 42583651023](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/42583651023)
  includes an external AppImage-tool download failure; discovery
  [run 42393622829](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/42393622829)
  fails an HTTP request with 403. Tool and API availability are separate from test
  quality. Preserve checksum checks and surface infrastructure failures.

Read the failing step's final result, not every occurrence of “error” in its log.
Tests intentionally print rejected patches and simulated failed state pushes;
those messages followed by `ok` are not the run's cause. Some older failed runs
have unavailable logs, and several runs were cancelled by newer pushes. Neither
supports a claim of a flaky test. See the [upstream review](upstream-update-review.md)
for unresolved native candidates and [runtime validation](runtime-validation.md)
for real desktop checks.

## Blacksmith compilation

Reuse a verified runtime first. New attempts require source preflight, fresh
organization-wide usage and a budget reservation in `ci-state`. Missing/stale
usage or credentials block allocation. The allowance is 3,000 x64 2-vCPU minutes
per month; existing reservations and other repositories also consume it.

The 16-vCPU job has a 120-minute limit, including 15 minutes for checkpoints and
uploads. Routine new Electron versions wait 96 hours; verified security fixes
and bounded retries follow [discovery policy](upstream-update-review.md#discovery-and-scheduling).
Healthy or already successful builds of the same identity are not restarted.

Both compiler jobs fetch Chromium from its official GitHub mirror. When
resuming an existing checkout, the build resolves the Chromium version in
Electron's DEPS to a commit before sync. If the tag is absent locally, Git
fetches that single tag. This avoids gclient's general fetch during a resume.

For an authorized new attempt, dispatch rather than rerun an old compiler job:

```sh
gh workflow run build.yml --ref main -f target=prerelease \
  --repo discord-patched-electron/discord-patched-electron
```

Preserve retained local workspace paths and objects. Inspect an existing compiler
before changing limits; never run a second Ninja in its directory. Detailed usage
accounting, local-runner commands and credential scopes are in the
[budget details](#compiler-budget-detail). Only change a retained runner for a current task.

## Compiler budget detail

Blacksmith CLI usage is weighted vCPU `billing_minutes`; divide by two for the
free-tier accounting unit. Usage must be no older than five minutes. Completed
provider-reported jobs settle reservations; missing/running/deleted jobs retain
their maximum reservation, including across month rollover. GitHub wall time
cannot refund them. Missing credentials, stale/inconsistent usage or changed
pricing block allocation. Other repositories can still consume the shared account
balance; the provider has no transactional spending-cap API.

`BLACKSMITH_API_TOKEN` belongs only to the allocator. `CACHE_TOKEN` has Contents
write access only to the runtime-cache repository. `AUR_SSH_PRIVATE_KEY` belongs
only to publication, with `packaging/aur-known-hosts` and temporary key cleanup.
Signing uses `RELEASE_SIGNING_KEY`; do not move credentials into compiler jobs.

For a currently authorized local-runner adjustment, inspect container logs,
`docker stats`, actual cgroups and the active Ninja first. Docker's
`--memory-swap` is RAM plus swap; reducing it below current use can kill work.
An updated CPU quota does not change an existing Ninja `-j`. Never start a second
Ninja in the same output or restart a healthy compiler. Historical container
names, machine inventory and dispatch commands are not current authorization.

## One-off compilation on the PC

Blacksmith remains the default for scheduled and manual builds. Dispatch
`build.yml` with `compiler=local` to run the same source preflight and compiler
entry point on the registered `discord-electron-compiler` Docker runner. Local
builds accept `dev` as well as `main`, retain `/work/build-cache` and never reserve
Blacksmith allowance. They upload candidate runtime and capacity artifacts but
`dev` runs do not enter automatic release qualification or publication.

The local runner has no Docker CPU, memory, swap or PID quota. This exposes host
capacity rather than creating extra RAM; automatic Ninja concurrency still uses
measured CPU/RAM. GitHub limits this job to 72 hours. Do not restart healthy
compilers, start a second Ninja in their output, or delete retained dependencies.
For this one-off build use:

```sh
gh workflow run build.yml --ref dev -f target=prerelease -f compiler=local
```

`sync-dev.yml` merges `main` into `dev` after main pushes, hourly and on manual
dispatch. It preserves development commits and fails on conflicts or concurrent
pushes; it never force-pushes or merges generated `ci-state`. The workflow is installed on the default branch and its initial push-triggered
merge passed. Also merge `origin/main` into `dev` before starting development and
before pushing it, so local work does not wait for the next scheduled merge.

Fetch a successful manual `dev` compiler run for local testing with
`scripts/fetch_reference.py RUN --output out/dev-runtime --allow-development`.
The opt-in accepts only a successful project `build.yml` workflow dispatch on
`dev`, with the same checksum/source/configuration validation. Ordinary release
fetches retain their main-branch restriction; dev artifacts are not automatically
published or approved.
