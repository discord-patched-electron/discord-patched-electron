"""Apply the current AUR resource/bootstrap fixes to an extracted Discord core.

Only operates on a staging tree, never a user's installed client or profile.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from asar_tool import command as asar_command
from channels import enabled_discord_channels
from common import ROOT, enabled_electron_channels, package_name, read_json, write_json
from desktop_identity import desktop_id


def replace(text: str, before: str, after: str, *, exact: int | None = 1) -> str:
    count = text.count(before)
    if (exact is not None and count != exact) or (exact is None and count == 0):
        raise ValueError(
            f"Unsupported bootstrap: expected {exact or 'at least one'} occurrence(s) of {before!r}; got {count}"
        )
    return text.replace(before, after)


def resource_path(package: str, install_root: Path | None, portable: bool) -> str:
    if portable:
        return '(process.env.DPE_APP_ROOT+"/resources")'
    return json.dumps(str((install_root or Path(f"/usr/lib/{package}")) / "resources"))


def patch_bundle(
    text: str, package: str, install_root: Path | None = None, *, portable: bool = False
) -> str:
    resource = resource_path(package, install_root, portable)
    text = replace(
        text,
        'userDataPath=path_1.default.join(userDataRoot,"discord"+("stable"===buildInfo.releaseChannel?"":buildInfo.releaseChannel))',
        'userDataPath=process.env.DPE_PROFILE_DIR??path_1.default.join(userDataRoot,"discord"+("stable"===buildInfo.releaseChannel?"":buildInfo.releaseChannel))',
    )
    text = replace(
        text,
        'resourcesPath=path_1.default.join(require.main.filename,"..",".."),',
        f"resourcesPath={resource},",
    )
    text = replace(text, "process.resourcesPath", resource, exact=None)
    if portable:
        # Override the exported build info, not the file on disk. This also
        # works for read-only installs and Equicord's user-owned bootstrap copy.
        text = replace(
            text,
            '"build_info.json")),disableUpdater:',
            '"build_info.json")),localModulesRoot:process.env.DPE_APP_ROOT+"/modules",disableUpdater:',
        )
    legacy_host_gate = 'skipHostUpdate=settings?.get("SKIP_HOST_UPDATE")||!hostUpdatable'
    if legacy_host_gate in text:
        # The legacy updater already skips module updates for localModulesRoot.
        text = replace(
            text,
            legacy_host_gate,
            "skipHostUpdate=locallyInstalledModules||"
            + legacy_host_gate.removeprefix("skipHostUpdate="),
        )
    else:
        # The native-only bootstrap registers package modules when its updater
        # is disabled. Upstream normally enables this mode only in development.
        native_update_gate = (
            'disableUpdater:buildInfo.disableUpdater||"development"===buildInfo.releaseChannel'
        )
        text = replace(
            text,
            native_update_gate,
            "disableUpdater:null!=buildInfo.localModulesRoot||"
            + native_update_gate.removeprefix("disableUpdater:"),
        )
        # Discord's workaround applies to Windows. Querying GPU info before
        # app readiness can initialize Chromium's GPU manager too early on Linux.
        text = replace(
            text,
            "setGPUFlags().then(app.whenReady)",
            '("win32"===process.platform?setGPUFlags():Promise.resolve()).then(app.whenReady)',
        )
    text = replace(text, "Exec=${exePath}", f"Exec=/usr/bin/{package}")
    return replace(
        text,
        "Icon=${iconPath}",
        "Icon=" + desktop_id(package.split("-")[1])
        if package.startswith("discord-")
        else f"Icon={package}",
    )


def prepare(
    core: Path,
    discord: str,
    electron: str,
    asar: str,
    *,
    install_root: Path | None = None,
    portable: bool = False,
) -> None:
    package = package_name(discord, electron)
    install_root = install_root or Path(f"/usr/lib/{package}")
    if not install_root.is_absolute():
        raise ValueError("Install root must be absolute")
    resources = core / "resources"
    archive = resources / "app.asar"
    info_path = resources / "build_info.json"
    info = read_json(info_path)
    if info["releaseChannel"] != discord:
        raise ValueError("Discord releaseChannel differs from selected package")
    with tempfile.TemporaryDirectory(prefix="app-", dir=core) as work:
        extracted = Path(work) / "app"
        subprocess.run(asar_command(asar, "extract", str(archive), str(extracted)), check=True)
        bundle = extracted / "bundle.js"
        bundle.write_text(
            patch_bundle(bundle.read_text(), package, install_root, portable=portable)
        )
        splash = extracted / "splashScreenPreload.js"
        splash_text = splash.read_text()
        if "process.resourcesPath" in splash_text:
            splash.write_text(
                replace(
                    splash_text,
                    "process.resourcesPath",
                    resource_path(package, install_root, portable),
                )
            )
        metadata = read_json(extracted / "package.json")
        metadata["desktopName"] = desktop_id(discord) + ".desktop"
        write_json(extracted / "package.json", metadata)
        result = Path(work) / "app.asar"
        subprocess.run(asar_command(asar, "pack", str(extracted), str(result)), check=True)
        result.replace(archive)
    info["newUpdater"] = False
    info["localModulesRoot"] = "modules" if portable else str(install_root / "modules")
    write_json(info_path, info)
    # Atomic writes are private by default; installed app data must be readable
    # after makepkg/nFPM gives it to root.
    info_path.chmod(0o644)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", type=Path)
    parser.add_argument("--discord", required=True, choices=enabled_discord_channels())
    parser.add_argument("--electron", required=True, choices=enabled_electron_channels())
    parser.add_argument("--asar", default=str(ROOT / "node_modules/.bin/asar"))
    args = parser.parse_args()
    prepare(args.core, args.discord, args.electron, args.asar)


if __name__ == "__main__":
    main()
