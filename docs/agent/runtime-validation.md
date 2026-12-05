# Native runtime checks

Use these fixtures to check native video, capture lifetime and offline Krisp
against a bundled baseline or verified custom runtime. Start with reproduction
below; [earlier baseline results](#baseline-measured-on-23-october-2026) are retained
for comparison.

The fixture copies the runtime and gives it a private profile, HOME, XDG paths,
display and unavailable audio/DBus endpoints. It does not open the normal Discord
bootstrap or use an account. Private runtime/module copies and profile state
are removed when the probe ends, including on failure. Reports,
`fixture-storage.json`, `audio-output/` synthetic WAVs and `voice-logs/` remain for
analysis. Native client checks share verified archives with `out/dev/downloads`
and discard their unpacked input trees. Synthetic results do not establish live-call quality.

## Reproduction

Run `uv sync --locked` and `bun install --frozen-lockfile --ignore-scripts`. Install a C++ compiler,
Node development headers at `/usr/include/node`, Xvfb and `xauth`.
Run the bundled Canary baseline with a fresh output directory:

```sh
uv run python scripts/check_runtime_clients.py --output out/native-check
```

This downloads the locked core/voice/Krisp payloads, verifies their channel identity,
patches Krisp and runs the native video and offline audio checks. Stable and PTB
are disabled. To reuse a compiled runtime:

```sh
uv run python scripts/check_runtime_clients.py \
  --runtime /path/to/extracted-runtime \
  --provenance /path/to/artifact-provenance.json \
  --output out/custom-runtime-check
```

### Test manually staged modules

For direct control of each check, use an extracted distribution and staged,
patched modules from the same locked Discord channel:

```sh
uv run python scripts/check_krisp_audio.py generate out/audio-fixture
uv run python scripts/probe_runtime.py /path/to/runtime \
  --executable electron --modules /path/to/staged/modules \
  --audio-fixtures out/audio-fixture/input --output out/runtime-test
uv run python scripts/check_krisp_audio.py analyze \
  out/audio-fixture out/runtime-test --report out/runtime-test/audio-report.json
```

For the active Canary bundled baseline, use `DiscordCanary` as the
executable name. Every probe requires a fresh output directory. It copies inputs,
uses a bounded subprocess group, and retains reports and logs on failure. The
speech fixture was generated with eSpeak NG; its phrase, generator and checksum
are recorded in `tests/audio/speech.json`. No recorded user speech is used.

Run the same fixture for each custom runtime and channel combination before
publication. Additional acceptance remains necessary: starting/joining/stopping
real Discord streams, microphone noise suppression, hardware/GPU paths, X11 and
Wayland capture, and two-application screen-share audio isolation. The reports
explicitly leave those claims false and are not publication authorization.

### CI environment

The `native-baselines` job
in the Checks workflow runs the bundled baseline on standard GitHub runners,
without spending Blacksmith compiler minutes. Failures retain diagnostics.
Ubuntu's CI image requires an AppArmor user-namespace exception for these copied
executables. The workflow scopes that exception to its private test paths using
[Chromium's documented profile approach](https://chromium.googlesource.com/chromium/src/+/main/docs/security/apparmor-userns-restrictions.md),
and keeps Chromium's sandbox enabled.
The first successful sandbox launch also identified `libpulse.so.0` as a required
voice-module dependency. The package now declares `libpulse` as required, rather
than relying on a system Electron package to bring it in. Clean Arch packaging
checks inspect the native modules for unresolved shared libraries.
The packaging check permits missing `libssl.so.1.1` and `libcrypto.so.1.1` for
reviewed `discord_dispatch.node` hashes. It records the missing libraries and
rejects other missing dependencies. The optional dispatch feature still
requires OpenSSL 1.1 on the host. [Nixpkgs' merged fix](https://github.com/NixOS/nixpkgs/pull/517309)
documents the original packaging exception.

## Release workflow

The shared `Native runtime validation` workflow is called by release qualification
after a successful candidate compiler run. It downloads the artifact, verifies
its checksum against the completed compiler report, and checks Canary's modules.
A manual `reference_run` input can retest a retained artifact without compilation.
Only successful main-branch compiler runs qualify. Reports record the compiler
and validation commits separately. Earlier three-channel results are retained in
[prerelease evidence](../evidence/prerelease-runtime-local.json); current release
qualification is Canary-only. Publication and approval are described in the
[release guide](releases.md).

The separate [Wayland audio fixture](audio.md#routing-and-teardown) covers actual native
portal video and selective application audio, including multiple processes and
both Pulse servers. Its bundled-runtime result does not replace the custom-runtime
and real-call checks above.

## Frame-capture lifetime

Run the capture check with the runtime executable and a fresh output directory:

```sh
uv run python scripts/check_frame_capture.py /path/to/runtime/electron \
  --provenance /path/to/artifact-provenance.json \
  --output out/frame-capture-check
```

This exercises Discord's main-process capture API with two synthetic local
windows. It checks wrapper creation, started/stopped events, constraint
changes, repeated stops, immediate stop, and target/consumer destruction after
forced garbage collection. Active captures must remain alive until stopped;
each stopped event must arrive exactly once. The test denies device permissions
and external requests and saves no frame pixels.

The fixture passes against the compiled reference on native Wayland. Native CI
runs it against downloaded compiler artifacts under Xvfb, alongside the separate
native-sink video delivery and offline Krisp checks. A passing lifecycle test
alone does not establish native-sink delivery or a working Discord call.

## Xwayland disconnect

From a Wayland session, run the disposable X server fixture with a patched
runtime and the verified `discord_utils.node` from the selected client lock.

```sh
uv run python scripts/check_x_display_disconnect.py \
  --runtime /path/to/runtime/electron \
  --utils /path/to/discord_utils.node --x-server Xwayland
```

The script defaults to Xvfb. Both variants stop the private X server after
Discord's input watchers start in the main process and renderer. Both processes
must observe the disconnect, answer a native idle query and exit cleanly.

## Baseline measured on 23 October 2026

| Discord payload | Bundled Electron | Native frame and teardown | Offline Krisp noise reduction |
| --------------- | ---------------- | ------------------------- | ----------------------------- |
| Stable 1.0.166  | 42.11.15         | Pass                      | 53.6 dB                       |
| PTB 1.0.223     | 44.9.3           | Pass                      | 53.6 dB                       |
| Canary 1.0.2354 | 44.9.3           | Pass                      | 53.6 dB                       |

The input modules are the real channel-specific modules with the existing AUR
Krisp patch applied. Evidence is in `evidence/*-runtime-baseline.json`, including
executable/module hashes, runtime versions, fixture hashes and measurements.
**These are bundled-runtime baselines, not compiled custom-runtime results.**

The same checks passed for all three channels in GitHub Actions run
[`40010461967`](https://github.com/discord-patched-electron/discord-patched-electron/actions/runs/40010461967),
at `3933811`, on Ubuntu 24.04. [CI evidence](../evidence/native-ci.json) records each
runtime's input hashes, native frame result, fixture identity and audio checks.

The native helper compiles against the pinned Discord public frame header and
resolves `DeliverDiscordFrame` from the runtime. A real renderer calls
`electron.discord.install('createDiscordStream')` through its preload, creates a
MediaStream, and receives a synthetic 64×48 I420 red frame. Canvas readback measured
RGBA `[255, 1, 1, 255]`. All 11 frames were released, including the checks for a
missing stream and a stopped stream. The fixture also loads each channel's native
voice module and enumerates four Krisp models.

The optional audio test initializes the native voice engine with fake capture
devices and calls its offline `processBatchAudioFiles` API. It processes the same
synthetic speech/noise file with Krisp **off, on, then off again**, while disabling
ordinary noise suppression, gain control and echo cancellation. Each pass
processed one file with zero failures, and the processing error callback stayed
empty. Native logs confirmed Krisp initialization.

The analyzer permits up to 200 ms of processing latency. It requires at least
15 dB reduction in a noise-only interval, speech correlation of at least 0.6 with
the clean reference and an improvement of at least 0.03, retention of at least
half the disabled speech gain, and restoration of the disabled behavior. Negative
tests demonstrate that unchanged noisy output and fully muted output fail. This
is a reproducible regression signal, not a human intelligibility assessment.

## Other affected boundaries

Inspect current `--help`, pass exact candidate client locks and use a fresh output
for every script. A bootstrap-lock pass cannot qualify a newer discovered client.

| Boundary                                                            | Fixture                                         |
| ------------------------------------------------------------------- | ----------------------------------------------- |
| Actual bootstrap, module APIs, login page and same-profile relaunch | `scripts/check_desktop_launch.py --relaunch`    |
| Preact controls, focus, responsive/token layout                     | `scripts/check_launch_settings.py`              |
| Main/popout placement, media sizing and close/reopen                | `scripts/check_popout.py`                       |
| Native audio wrapper/picker                                         | `scripts/check_app_audio.py`                    |
| Portal video plus selected app audio across both Pulse servers      | `scripts/check_wayland_audio.py`                |
| Camera format probing, async startup, metadata only                 | `scripts/check_camera_startup.py`               |
| Codec/framing, actual hardware encode/decode, source lifecycle      | `scripts/check_screenshare.py`                  |
| Matched capture cost and lifecycle transitions                      | [Benchmark runners](benchmarks.md#reproduction) |

Use private HOME/profile/display/audio/D-Bus services and owned synthetic content.
Do not infer the RunAsNode fuse is enabled: a bundled executable has opened its
normal app instead. Verify test-runtime behavior and environment before probing.
No unattended account login/messages/calls; physical-camera pixels must never be
saved/uploaded and desktop screenshots are forbidden during those tests.

Documentation-only changes require lint/link review, not a runtime benchmark.
Code changes need affected integrations plus repository checks. Synthetic success
never clears an explicitly failed native/presentation/qualification gate.
