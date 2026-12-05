"""Assemble a private, directly runnable test app from pinned client/compiler inputs.

This uses the same bootstrap, Krisp, audio and webcam patches as the AUR package.
Use --portable for a relocatable release tree. No installation needed.
"""

from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build_camera_support import build as camera_build
from build_hevc_support import stage_source as stage_hevc_source
from camera_scope import write_scope
from channels import enabled_discord_channels
from client_inputs import load_clients, validate_channel
from common import (
    ROOT,
    download,
    package_name,
    read_json,
    require_enabled_electron,
    sha256,
    write_json,
)
from desktop_identity import desktop_id, display_name, profile_name
from fetch_reference import extract, validate_provenance
from patch_app_audio import patch as audio_patch
from patch_desktop_core import patch as desktop_patch
from patch_krisp import patch as krisp_patch
from prepare_app import prepare
from stage_capture_backends import stage as stage_capture
from stage_updater import configure_runtime
from stage_updater import stage as stage_updater


def build(
    output: Path,
    channel: str,
    artifact: Path | None,
    cache: Path,
    clients: Path = ROOT / "config/clients.lock.json",
    *,
    portable: bool = False,
):
    output = output.resolve()
    if output.exists():
        raise ValueError("Choose a fresh output directory")
    client = load_clients(clients, [channel])[channel]
    validate_channel(channel, client)
    capacity = None
    if artifact:
        artifact = artifact.resolve()
        provenance = read_json(artifact / "artifact-provenance.json")
        capacity = provenance["capacity"]
        candidate = capacity["source"]["target"] != "reference"
        validate_provenance(provenance, candidate)
    if portable and (not capacity or not candidate):
        raise ValueError("Portable releases require a verified compiled candidate runtime")
    electron = capacity["source"]["target"] if capacity and candidate else "prerelease"
    require_enabled_electron(electron)
    output.mkdir(parents=True)
    cache.mkdir(parents=True, exist_ok=True)

    def fetch(item):
        name, source = item
        archive = download(source["url"], cache / (name + ".tar.br"), source["sha256"])
        target = output / "core" if name == "core" else output / "modules" / name
        target.mkdir(parents=True)
        subprocess.run(
            [
                "tar",
                "-xf",
                str(archive),
                "--use-compress-program=brotli",
                "--strip-components=1",
                "-C",
                str(target),
                "files/",
            ],
            check=True,
        )

    core = output / "core"
    if portable:
        stage_updater(
            output, channel, client["version"], str(ROOT / "node_modules/.bin/asar"), client=client
        )
    else:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(fetch, client["sources"].items()))
        info = read_json(core / "resources/build_info.json")
        if info["version"] != client["version"]:
            raise ValueError("Client host version differs from its lock")
        prepare(core, channel, electron, str(ROOT / "node_modules/.bin/asar"), install_root=output)
        shutil.move(core / "resources", output / "resources")
        shutil.copy2(core / "discord.png", output)
        codec_helpers = output / "integration/updater"
        codec_helpers.mkdir(parents=True)
        for filename in (
            "openh264.py",
            "openh264.json",
            "support.py",
            "diagnostic_log.py",
            "download_transfer.py",
            "OPENH264-BINARY-LICENSE.txt",
        ):
            shutil.copy2(ROOT / "integration/updater" / filename, codec_helpers / filename)
    if capacity:
        archive = artifact / "binary" / ("runtime-dist.zip" if candidate else "reference-dist.zip")
        extract(archive, output / "runtime", capacity["archive_sha256"])
    else:
        # This explicitly labelled baseline exercises packaging while C++ builds.
        # It never qualifies as a compiled prerelease or a releasable artifact.
        shutil.copytree(core, output / "runtime")
        executable = {"stable": "Discord", "ptb": "DiscordPTB", "canary": "DiscordCanary"}[channel]
        (output / "runtime" / executable).rename(output / "runtime/electron")
    if core.exists():
        shutil.rmtree(core)
    # Use Electron's normal packaged-app entry point. A directory symlink keeps
    # the official mod installer's resources/app.asar and Electron's lookup in sync.
    runtime_resources = output / "runtime/resources"
    if runtime_resources.exists():
        shutil.rmtree(runtime_resources)
    runtime_resources.symlink_to("../resources", target_is_directory=True)
    if portable:
        configure_runtime(
            output,
            channel,
            electron,
            capacity["compiled_version"],
            capacity["runtime_key"],
            capacity["archive_sha256"],
        )
    if not portable:
        shutil.copytree(
            ROOT / "integration/launcher",
            output / "integration/launcher",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        krisp = output / "modules/discord_krisp"
        write_json(output / "krisp-patch.json", krisp_patch(krisp / "discord_krisp.node"))
        (krisp / "KMS/logs").mkdir(parents=True, exist_ok=True)
        write_json(
            output / "app-audio-patch.json",
            audio_patch(output / "modules/discord_voice", ROOT / "integration/audio/app-audio.cjs"),
        )
        write_json(
            output / "desktop-patch.json",
            desktop_patch(
                output / "modules/discord_desktop_core",
                ROOT / "integration/desktop/safe-storage.cjs",
                str(ROOT / "node_modules/.bin/asar"),
            ),
        )
        write_scope(output / "modules/discord_voice/discord_voice.node", output)
        shutil.copy2(output / "camera-flip.json", output / "modules/discord_voice/camera-flip.json")
        shutil.copy2(
            output / "capture-scope.json", output / "modules/discord_voice/capture-scope.json"
        )
        shutil.copy2(
            output / "capture-upstream-scope.json",
            output / "modules/discord_voice/capture-upstream-scope.json",
        )
        shutil.copy2(
            output / "capture-scale-scope.json",
            output / "modules/discord_voice/capture-scale-scope.json",
        )
        shutil.copy2(
            output / "encoder-scope.json", output / "modules/discord_voice/encoder-scope.json"
        )
    if not portable:
        stage_capture(output / "capture")
    camera = camera_build(output / "camera-support", hevc=True)
    shutil.copy2(output / "camera-support/libdpe-camera-probe.so", output)
    stage_hevc_source(output)
    name = package_name(channel, electron)
    launcher = (
        (ROOT / "integration/launcher/discord-launcher.sh")
        .read_text()
        .replace("@PKGNAME@", name)
        .replace("@DESKTOP_ID@", desktop_id(channel))
        .replace("@PROFILE_NAME@", profile_name(channel))
    )
    root_line = (
        'root=$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")'
        if portable
        else "root=" + shlex.quote(str(output))
    )
    launcher = launcher.replace("root=/usr/lib/" + name, root_line)
    if not portable:
        launcher = launcher.replace(
            f'"${{DISCORD_USER_DATA_DIR:-$config_root}}/{profile_name(channel)}"',
            '"${DISCORD_USER_DATA_DIR:-$config_root}/$name-local"',
        )
    entry = output / "launch.sh"
    entry.write_text(launcher)
    entry.chmod(0o755)
    desktop_exec = f"/usr/bin/{name}" if portable else f'"{entry}"'
    (output / (desktop_id(channel) + ".desktop")).write_text(
        f"[Desktop Entry]\nType=Application\nName={display_name(channel)}\n"
        f"Exec={desktop_exec} %U\nIcon={desktop_id(channel)}\nTerminal=false\nCategories=Network;InstantMessaging;\nMimeType=x-scheme-handler/discord;\nStartupWMClass={desktop_id(channel)}\n"
    )
    (output / "licenses").mkdir()
    for filename in ("LICENSE", "THIRD_PARTY.md"):
        shutil.copy2(ROOT / filename, output / "licenses")
    if not portable:
        write_json(output / "client-inputs.json", client)
    write_json(
        output / "local-build.json",
        {
            "schema": 1,
            "channel": channel,
            "client_version": client["version"],
            "source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "openasar_commit": read_json(ROOT / "config/openasar.lock.json")["commit"],
            "source_dirty": bool(
                subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True)
            ),
            "runtime_kind": "compiled" if capacity else "bundled-baseline",
            "capacity": capacity,
            "runtime_provenance": {
                # Retained local builds have source/patch provenance rather
                # than a CI run. Keep that distinction in the test package.
                key: provenance[key]
                for key in (
                    "compiler_run",
                    "compiler_commit",
                    "kind",
                    "native_patch",
                    "native_patch_sha256",
                )
                if key in provenance
            }
            if capacity
            else None,
            "camera_support": camera,
            "executable_sha256": sha256(output / "runtime/electron"),
            "launch_verified": False,
            "publishable": False,
            "portable": portable,
            "client_distribution": "module-only" if portable else "local-test-only",
        },
    )
    if portable:
        (output / "README.txt").write_text(
            f"Discord {channel} with patched Electron\n\n"
            "Extract the whole folder, then run ./launch.sh. You can move the folder.\n"
            "First launch downloads patched Electron from GitHub and Discord modules directly from Discord. Later package upgrades reuse the verified Electron cache.\n"
            "Discord and patched Electron update automatically after testing. Your settings and installed Vencord or Equicord are preserved.\n"
            "OpenAsar is included. Find its settings in User Settings > DPE Settings.\n"
            "Use Launch presets and flags to inspect or edit launch options. If flags prevent startup, close Discord and run ./launch.sh --ignore-flags.\n"
            "Requires x86-64-v3, Linux desktop libraries, Python 3.11 or newer, Brotli, GnuPG (gpg and gpgv), PipeWire and PulseAudio tools.\n"
            f"Settings: ~/.config/discord-{channel}-patched-electron.conf\n"
            f"Profile: ~/.config/{profile_name(channel)}\n"
            "See https://github.com/discord-patched-electron/discord-patched-electron/blob/main/docs/install.md\n"
        )
    else:
        (output / "README.txt").write_text(
            f"Discord {channel} local test build ({'compiled runtime' if capacity else 'BUNDLED BASELINE ONLY'})\n\n"
            f"Run: {entry}\n\nUses a separate {name}-local profile. Keep this folder at its current path.\n"
            "DPE_APP_AUDIO=0 disables the app-audio adapter; DPE_CAMERA_FAST_PROBE=0 disables the webcam patch.\n"
            "Native Wayland follows your session automatically. Pass --ozone-platform=x11 to test X11.\n"
        )
    print(entry)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--discord", choices=enabled_discord_channels(), default="canary")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--artifact", type=Path, help="Verified fetch_reference.py output directory"
    )
    source.add_argument(
        "--bundled-baseline",
        action="store_true",
        help="Packaging test only; not the custom runtime",
    )
    parser.add_argument(
        "--cache", type=Path, required=True, help="Channel-specific locked client archive cache"
    )
    parser.add_argument("--clients", type=Path, default=ROOT / "config/clients.lock.json")
    parser.add_argument("--portable", action="store_true", help="Build a relocatable release tree")
    args = parser.parse_args()
    build(
        args.output,
        args.discord,
        args.artifact,
        args.cache.resolve(),
        args.clients,
        portable=args.portable,
    )


if __name__ == "__main__":
    main()
