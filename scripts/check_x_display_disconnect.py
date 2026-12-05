"""Exercise the Discord input watcher's X11 fallback on a disposable X server."""

import argparse
import os
import shutil
import signal
import subprocess
import tempfile
import time
from contextlib import suppress
from pathlib import Path


def check(runtime: Path, module: Path, x_server: str):
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        # Electron resolves resources relative to its own executable.
        binary = directory / "electron"
        shutil.copy2(runtime, binary)
        for item in runtime.resolve().parent.iterdir():
            if item.name not in ("electron", "resources"):
                (directory / item.name).symlink_to(item)
        resources = directory / "resources"
        resources.mkdir()
        fixture = Path(__file__).resolve().parents[1] / "tests/x-display-disconnect"
        shutil.copytree(fixture, resources / "app")
        display_number = directory / "display"
        log = directory / "client.log"
        server_command = [x_server]
        if x_server == "Xwayland":
            server_command.extend(["-rootless", "-noreset", "-shm"])
        with (
            display_number.open("w") as out,
            subprocess.Popen(
                [*server_command, "-displayfd", str(out.fileno()), "-nolisten", "tcp"],
                pass_fds=(out.fileno(),),
            ) as server,
        ):
            try:
                wait_for(display_number, "\n", server)
                environment = {
                    **os.environ,
                    "DISPLAY": ":" + display_number.read_text().strip(),
                    "DBUS_SESSION_BUS_ADDRESS": f"unix:path={directory}/no-bus",
                    "XDG_SESSION_TYPE": "wayland",
                    "DPE_TEST_UTILS": str(module.resolve(strict=True)),
                }
                environment.pop("ELECTRON_RUN_AS_NODE", None)
                with (
                    log.open("w") as output,
                    subprocess.Popen(
                        [
                            binary,
                            "--ozone-platform=wayland",
                            f"--user-data-dir={directory}/profile",
                        ],
                        env=environment,
                        stdin=subprocess.PIPE,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    ) as client,
                ):
                    try:
                        wait_for(log, "watchers ready", client)
                        server.terminate()
                        server.wait(timeout=5)
                        wait_for(log, "X display connection lost", client, count=2)
                        client.communicate(b"query\n", timeout=5)
                        if (
                            client.returncode
                            or "idle query returned bigint bigint" not in log.read_text()
                        ):
                            raise RuntimeError(
                                f"Client exited with {client.returncode}: {log.read_text()}"
                            )
                    finally:
                        with suppress(ProcessLookupError):
                            os.killpg(client.pid, signal.SIGKILL)
            finally:
                if server.poll() is None:
                    server.kill()


def wait_for(path, marker, process, *, count=1):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if path.read_text().count(marker) >= count:
            return
        if process.poll() is not None:
            break
        time.sleep(0.05)
    raise RuntimeError(f"Missing {marker!r} in {path.name}: {path.read_text()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--utils", type=Path, required=True)
    parser.add_argument("--x-server", choices=("Xvfb", "Xwayland"), default="Xvfb")
    args = parser.parse_args()
    check(args.runtime, args.utils, args.x_server)
    print("Input watcher survived X server shutdown, answered a native query and exited cleanly.")
