"""Fetch package-pinned or manually approved Discord modules, never the host runtime."""

from __future__ import annotations

import argparse
import concurrent.futures
import fcntl
import hashlib
import http.client
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import runtime
from support import (
    checksum,
    download,
    object_value,
    progress,
    read_object,
    replace_damaged,
    write_json,
)

REQUIRED = {"discord_desktop_core", "discord_voice", "discord_krisp", "discord_utils"}
PACKAGE_ROOT = Path(__file__).resolve().parents[2]
FAILURES = (
    OSError,
    ValueError,
    KeyError,
    TypeError,
    subprocess.SubprocessError,
    tarfile.TarError,
    http.client.HTTPException,
)


def prerequisites():
    if not shutil.which("brotli"):
        raise ValueError("Brotli is missing. Install it with your package manager, then try again.")
    for name in ("capstone", "elftools"):
        try:
            importlib.import_module(name)
        except (ImportError, OSError) as error:
            raise ValueError(
                "This installation is missing its bundled update libraries. Extract or reinstall the complete package, then launch again."
            ) from error


def compatibility_key() -> str:
    files = [
        "scripts/client_native.py",
        "scripts/native_elf.py",
        "scripts/common.py",
        "scripts/patch_app_audio.py",
        "scripts/native_client_2444.py",
        "scripts/native_client_2472.py",
        "scripts/native_client_2483.py",
        "scripts/native_client_2484.py",
        "scripts/native_client_2510.py",
        "scripts/native_client_2531.py",
        "scripts/native_client_2532.py",
        "scripts/patch_pulse_audio.py",
        "scripts/patch_pulse_reconnect.py",
        "scripts/patch_vaapi_hrd.py",
        "scripts/patch_capture_dimensions.py",
        "scripts/patch_capture_chroma.py",
        "scripts/patch_presentation_clock.py",
        "scripts/patch_video_pacing.py",
        "scripts/patch_decoder_eagain.py",
        "integration/video/shaders/chroma-420.spv",
        "integration/video/transport.cjs",
        "scripts/patch_krisp.py",
        "scripts/camera_scope.py",
        "scripts/capture_scope.py",
        "scripts/capture_scale_scope.py",
        "scripts/capture_upstream_scope.py",
        "scripts/capture_sync_scope.py",
        "scripts/capture_picker_scope.py",
        "scripts/capture_direct_scope.py",
        "scripts/encoder_scope.py",
        "integration/video/capture.cjs",
        "integration/video/dpe-native-identity.cjs",
        "integration/camera/dpe-native-identity.cjs",
        "integration/video/capture-scale.cjs",
        "integration/video/capture-upstream.cjs",
        "integration/video/capture-sync.cjs",
        "integration/video/capture-picker.cjs",
        "integration/video/capture-backends.cjs",
        "integration/video/encoder.cjs",
        "integration/video/settings.cjs",
        "packaging/upstream/krisp-patcher.py",
        "integration/updater/client.py",
        "integration/updater/support.py",
        "integration/updater/download_transfer.py",
        "integration/updater/patches.cjs",
    ]
    files += [
        str(path.relative_to(PACKAGE_ROOT))
        for directory in ("audio", "discord-ui")
        for path in sorted((PACKAGE_ROOT / "integration" / directory).iterdir())
        if path.is_file()
    ]
    return identity({name: checksum(PACKAGE_ROOT / name) for name in files})


def identity(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def fetch(url: str, target: Path, expected: str, limit: int = 512 * 1024 * 1024):
    name = url.split("/")[-3]
    download(url, target, limit=limit, label=name, expected_sha256=expected)


def normalize(manifest: dict, channel: str) -> dict:
    manifest = object_value(manifest, "Discord manifest")
    if manifest.get("channel", channel) != channel:
        raise ValueError("Discord manifest belongs to another channel")
    host = object_value(manifest["full"], "Discord host")["host_version"]
    if (
        not isinstance(host, list)
        or len(host) != 3
        or any(type(x) is not int or x < 0 for x in host)
    ):
        raise ValueError("Invalid Discord host version")
    version = ".".join(map(str, host))
    modules = {}
    for name, item in object_value(manifest["modules"], "Discord modules").items():
        if not re.fullmatch(r"discord_[a-z0-9_]+", name):
            raise ValueError("Invalid Discord module name")
        item = object_value(object_value(item, name)["full"], name + " source")
        revision = item["module_version"]
        url = f"https://{channel}.dl2.discordapp.net/distro/app/{channel}/linux/x64/{version}/{name}/{revision}/full.distro"
        if (
            type(revision) is not int
            or revision < 0
            or item["host_version"] != host
            or item["url"] != url
            or not re.fullmatch(r"[a-f0-9]{64}", item["package_sha256"])
        ):
            raise ValueError(f"Invalid Discord module source: {name}")
        modules[name] = {"url": url, "sha256": item["package_sha256"], "version": revision}
    if not (REQUIRED | set(manifest.get("required_modules", []))).issubset(modules):
        raise ValueError("Discord manifest is missing required modules")
    # Discard full.url and host deltas. No code path can fetch the stock runtime.
    return {"channel": channel, "version": version, "modules": modules}


def pins(state: dict) -> dict:
    return {name: state[name] for name in ("channel", "version", "modules")}


def downgrade(candidate: dict, previous: dict) -> bool:
    if candidate["version"] != previous["version"]:
        return tuple(map(int, candidate["version"].split("."))) < tuple(
            map(int, previous["version"].split("."))
        )
    return any(
        source["version"] < previous["modules"][name]["version"]
        for name, source in candidate["modules"].items()
        if name in previous["modules"]
    )


def approved_sources(root: Path, channel: str, *, offline: bool, previous: Path | None) -> list:
    """Authorize exact package pins and retain signed, manually approved releases.

    A manually installed test package can bootstrap only its pinned candidate.
    Legacy caches do not confer approval; offline and Quickstart use this gate too.
    """
    baseline = normalize(read_object(PACKAGE_ROOT / "client-update.json"), channel)
    policy = read_object(PACKAGE_ROOT / "runtime-update.json")
    if policy["channel"] != channel:
        raise ValueError("Update policy belongs to another Discord channel")
    baseline.update(approval="package", approved_version=policy.get("release_version") or "")
    sources = [baseline]
    if os.environ.get("DPE_CLIENT_PINNED") == "1":
        return sources
    key = PACKAGE_ROOT / "integration/updater/release-signing-key.asc"
    approvals = root / "approvals"

    def source(directory, *, fetch=False):
        manifest = runtime.approved_release(directory, policy, key, fetch=fetch)
        if "client" not in manifest:
            raise ValueError("Release has no approved Discord module pins")
        state = normalize(manifest["client"], channel)
        if state["version"] != manifest["client_version"]:
            raise ValueError("Approved Discord module pins differ from the release version")
        digest = checksum(directory / "release.json")
        state.update(approval=digest, approved_version=manifest["version"])
        return state

    def cached(digest):
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Invalid cached release approval")
        state = source(approvals / digest)
        if state["approval"] != digest:
            raise ValueError("Cached approval differs from its signed manifest")
        sources.append(state)

    # Keep the current approved client available if the next approved update
    # fails. A boolean marker or an old downloaded generation is not authority.
    if previous:
        proof = read_object(previous / "client.json").get("approval")
        if proof and proof != "package":
            try:
                cached(proof)
            except FAILURES as error:
                print(f"Current client approval unavailable: {error}", file=sys.stderr)
    pointer = approvals / "current.json"
    try:
        if pointer.exists():
            cached(json.loads(pointer.read_text()))
    except FAILURES as error:
        print(f"Cached client approval unavailable: {error}", file=sys.stderr)
    if offline:
        return sources
    try:
        approvals.mkdir(parents=True, exist_ok=True)
        checked = approvals / "last-check.json"
        if runtime.recently_checked(checked):
            return sources
        write_json(checked, time.time())
        with tempfile.TemporaryDirectory(prefix="approval-", dir=approvals) as temporary:
            directory = Path(temporary)
            incoming = source(directory, fetch=True)
            destination = approvals / incoming["approval"]
            # Preserve the signed evidence so cached launches can verify it too.
            staged = directory / "verified"
            staged.mkdir()
            for name in (
                "github.json",
                "approval.json",
                "release.json",
                "SHA256SUMS",
                "SHA256SUMS.sig",
            ):
                shutil.copy2(directory / name, staged / name)
            if destination.exists():
                try:
                    cached(incoming["approval"])
                except FAILURES:
                    replace_damaged(staged, destination)
            else:
                staged.rename(destination)
            write_json(pointer, incoming["approval"])
            sources.append(incoming)
    except FAILURES as error:
        print(
            f"Approved client update unavailable; retaining pinned modules: {error}",
            file=sys.stderr,
        )
    return sources


class ArchiveStream:
    """Bound all decompressed bytes, including tar metadata and trailing data."""

    def __init__(self, stream, limit: int):
        self.stream = stream
        self.remaining = limit

    def read(self, size: int):
        data = self.stream.read(min(size, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise ValueError("Discord module exceeds extracted size limit")
        return data


def archive_path(root: Path, relative: PurePosixPath) -> Path:
    """Follow links without ever leaving root, even temporarily before re-entry."""
    pending = deque(relative.parts)
    resolved = []
    followed = 0
    while pending:
        part = pending.popleft()
        if part == "..":
            if not resolved:
                raise ValueError(f"Unsafe Discord archive link: {relative}")
            resolved.pop()
            continue
        target = root.joinpath(*resolved, part)
        if target.is_symlink():
            followed += 1
            link = PurePosixPath(target.readlink())
            if link.is_absolute() or followed > 40:
                raise ValueError(f"Unsafe Discord archive link: {relative}")
            pending.extendleft(reversed(link.parts))
        else:
            resolved.append(part)
    return root.joinpath(*resolved)


def extract_module(archive: Path, destination: Path, *, limit: int = 2 * 1024 * 1024 * 1024):
    """Extract files/ with internal relative symlinks; reject traversal and devices."""
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            ["brotli", "--decompress", "--stdout", str(archive)],
            stdout=subprocess.PIPE,
            stderr=errors,
        )
        total = 0
        root = destination.resolve()
        links = []
        stream = ArchiveStream(process.stdout, limit)
        try:
            with tarfile.open(fileobj=stream, mode="r|") as bundle:
                for count, member in enumerate(bundle, start=1):
                    if count > 100000:
                        raise ValueError("Too many Discord archive entries")
                    if member.name == "delta_manifest.json":
                        continue
                    name = PurePosixPath(member.name)
                    if name.parts == ("files",) and member.isdir():
                        continue
                    if (
                        len(name.parts) < 2
                        or name.parts[0] != "files"
                        or ".." in name.parts
                        or not (member.isfile() or member.isdir() or member.issym())
                    ):
                        raise ValueError(f"Unsafe Discord archive entry: {member.name}")
                    # Check parents before writing through any previously extracted
                    # alias. Resolving only the final path can hide a root escape
                    # followed by re-entry through the temporary staging name.
                    parent = archive_path(root, PurePosixPath(*name.parts[1:-1]))
                    target = parent / name.name
                    if target.is_symlink():
                        raise ValueError(f"Unsafe Discord archive path: {member.name}")
                    if member.issym():
                        if PurePosixPath(member.linkname).is_absolute():
                            raise ValueError(f"Unsafe Discord archive link: {member.name}")
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.symlink_to(member.linkname)
                        links.append(target.relative_to(root))
                        continue
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    total += member.size
                    if total > limit:
                        raise ValueError("Discord module exceeds extracted size limit")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with bundle.extractfile(member) as source, target.open("xb") as output:
                        shutil.copyfileobj(source, output)
                    target.chmod(0o700 if member.mode & 0o111 else 0o600)
            # Forward links may acquire new meaning as later aliases are added.
            # Validate the complete graph before the caller can publish it.
            for link in links:
                archive_path(root, PurePosixPath(link))
            while stream.read(1024 * 1024):
                pass
            if process.wait(timeout=60):
                raise ValueError("Unable to decompress Discord module")
        finally:
            process.stdout.close()
            if process.poll() is None:
                process.kill()
                process.wait()


def module_path(cache: Path, name: str, source: dict, compatibility: str) -> Path:
    return cache / (name + "-" + source["sha256"] + "-" + compatibility)


def module_files(directory: Path) -> dict:
    return {
        item.relative_to(directory).as_posix(): (
            {"link": str(item.readlink())} if item.is_symlink() else {"sha256": checksum(item)}
        )
        for item in sorted(directory.rglob("*"))
        if item.name != ".complete" and (item.is_file() or item.is_symlink())
    }


def module_complete(directory: Path, source: dict) -> bool:
    try:
        marker = (directory / ".complete").read_text()
        if not (directory / "index.js").is_file():
            return False
        # Retain offline access to complete clients prepared by earlier packages.
        if marker == source["sha256"]:
            return True
        info = object_value(json.loads(marker), "Module integrity record")
        return info["sha256"] == source["sha256"] and info["files"] == module_files(directory)
    except FAILURES:
        return False


def install_module(
    cache: Path, name: str, source: dict, compatibility: str, executable: Path | Callable[[], Path]
) -> Path:
    destination = module_path(cache, name, source, compatibility)
    if module_complete(destination, source):
        return destination
    print("Downloading " + name, file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="module-", dir=cache) as temporary:
        archive = Path(temporary) / "module.br"
        fetch(source["url"], archive, source["sha256"])
        progress("install", name)
        extracted = Path(temporary) / "files"
        extracted.mkdir()
        extract_module(archive, extracted)
        if not (extracted / "index.js").is_file():
            raise ValueError(f"Discord module has no entry point: {name}")
        if name == "discord_desktop_core":
            # Electron's Node mode reads ASARs without opening a window. Validate
            # our in-memory transforms before making this generation current.
            subprocess.run(
                [
                    str(executable() if callable(executable) else executable),
                    str(PACKAGE_ROOT / "integration/updater/patches.cjs"),
                    str(extracted),
                ],
                env={
                    **os.environ,
                    "ELECTRON_RUN_AS_NODE": "1",
                    "LD_PRELOAD": "",
                    "NODE_OPTIONS": "",
                },
                check=True,
                timeout=30,
                stdout=sys.stderr,
            )
        if name in ("discord_voice", "discord_krisp"):
            subprocess.run(
                [
                    sys.executable,
                    str(PACKAGE_ROOT / "scripts/client_native.py"),
                    str(extracted),
                    name,
                ],
                check=True,
                timeout=120,
                stdout=sys.stderr,
            )
        write_json(
            extracted / ".complete", {"sha256": source["sha256"], "files": module_files(extracted)}
        )
        replace_damaged(extracted, destination)
    return destination


def validate_host(root: Path, channel: str, selected: str) -> Path:
    if not isinstance(selected, str) or not re.fullmatch(r"[a-f0-9]{64}", selected):
        raise ValueError("Invalid current Discord generation")
    host = root / "generations" / selected
    state = read_object(host / "client.json")
    if state["channel"] != channel or identity(state) != selected:
        raise ValueError("Discord generation identity mismatch")
    info = read_object(host / "resources/build_info.json")
    if (
        info.get("releaseChannel") != channel
        or info.get("version") != state["version"]
        or not REQUIRED.issubset(state["modules"])
    ):
        raise ValueError("Incomplete Discord generation metadata")
    for name, source in object_value(state["modules"], "Cached Discord modules").items():
        module = module_path(root / "cache", name, source, state["compatibility"])
        if (
            not module_complete(module, source)
            or (host / "modules" / name).resolve() != module.resolve()
        ):
            raise ValueError(f"Incomplete Discord module: {name}")
    return host


def current_host(root: Path, channel: str) -> Path | None:
    pointer = root / "current.json"
    return (
        validate_host(root, channel, json.loads(pointer.read_text())) if pointer.exists() else None
    )


def ensure_client(
    root: Path,
    channel: str,
    *,
    offline: bool = False,
    executable: Path | Callable[[], Path] | None = None,
    require_current_cache: bool = False,
) -> Path:
    if channel not in ("stable", "ptb", "canary"):
        raise ValueError("Unknown Discord channel")
    root = root.resolve()
    executable = executable or Path(
        os.environ.get("DPE_RUNTIME_EXECUTABLE", str(PACKAGE_ROOT / "runtime/electron"))
    )
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / ".update.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            previous = current_host(root, channel)
        except FAILURES as error:
            print(
                f"Discord cache unavailable; checking for a complete client: {error}",
                file=sys.stderr,
            )
            previous = None
        sources = approved_sources(root, channel, offline=offline, previous=previous)
        previous_state = read_object(previous / "client.json") if previous else None
        if previous and not any(pins(previous_state) == pins(source) for source in sources):
            print("Cached Discord client has no matching package pins or approval", file=sys.stderr)
            previous = None
        if offline:
            if previous is not None and not require_current_cache:
                return previous
            # A failed publication or application rollback can leave the pointer
            # absent or unusable while the exact authorized generation survives.
            # Derive candidates from verified sources, never from directory names.
            compatibility = compatibility_key()
            if previous is not None and previous_state["compatibility"] == compatibility:
                return previous
            for source in sorted(sources, key=lambda item: item["approved_version"], reverse=True):
                generation = identity({**source, "compatibility": compatibility})
                try:
                    cached = validate_host(root, channel, generation)
                except FAILURES:
                    continue
                write_json(root / "current.json", generation)
                return cached
            raise ValueError(
                "First launch requires an internet connection; reconnect to repair an incomplete or unapproved cached client"
            )
        try:
            state = sources[0]
            for source in sources[1:]:
                if (
                    not downgrade(source, state)
                    and source["approved_version"] >= state["approved_version"]
                ):
                    state = source
            state = {**state}
            state["compatibility"] = compatibility_key()
            generation = identity(state)
            if previous and previous.name == generation:
                return previous
            if previous:
                old = read_object(previous / "client.json")
                if downgrade(state, old):
                    raise ValueError("Refusing an approved Discord client downgrade")
            cache = root / "cache"
            cache.mkdir(exist_ok=True)
            # Voice and Krisp are the largest downloads and have extra patch
            # steps. Start them while the other workers install small modules.
            modules = sorted(
                state["modules"].items(),
                key=lambda item: item[0] not in ("discord_voice", "discord_krisp"),
            )
            pending = [
                (name, source)
                for name, source in modules
                if not module_complete(
                    module_path(cache, name, source, state["compatibility"]), source
                )
            ]
            if pending:
                prerequisites()
            progress("batch", "Discord modules", total=len(pending))

            def install(item):
                result = install_module(cache, *item, state["compatibility"], executable)
                progress("installed", item[0])
                return result

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(install, pending))
            generations = root / "generations"
            generations.mkdir(exist_ok=True)
            destination = generations / generation
            try:
                validate_host(root, channel, generation)
            except FAILURES:
                with tempfile.TemporaryDirectory(
                    prefix="generation-", dir=generations
                ) as temporary:
                    staged = Path(temporary) / "client"
                    (staged / "modules").mkdir(parents=True)
                    for name, source in state["modules"].items():
                        (staged / "modules" / name).symlink_to(
                            module_path(cache, name, source, state["compatibility"])
                        )
                    (staged / "resources").mkdir()
                    write_json(
                        staged / "resources/build_info.json",
                        {
                            "releaseChannel": channel,
                            "version": state["version"],
                            "newUpdater": True,
                        },
                    )
                    write_json(staged / "client.json", state)
                    replace_damaged(staged, destination)
            validate_host(root, channel, generation)
            write_json(root / "current.json", generation)
            return destination
        except FAILURES as error:
            if previous is None:
                raise
            print(
                f"Discord update failed; using the previous complete client: {error}",
                file=sys.stderr,
            )
            return previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("channel", choices=("stable", "ptb", "canary"))
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    print(ensure_client(args.root.resolve(), args.channel, offline=args.offline))


if __name__ == "__main__":
    try:
        main()
    except FAILURES as error:
        print(f"Unable to prepare Discord: {error}", file=sys.stderr)
        raise SystemExit(1) from error
