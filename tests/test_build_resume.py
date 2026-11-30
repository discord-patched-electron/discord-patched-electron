"""Verify hook recovery cannot reset a repository outside the build workspace."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_reference import (
    baseline_toolchain,
    build_config,
    build_inputs,
    chromium_sync_revision,
    enable_compiler_cache,
    reference_inputs,
    reset_patch_repositories,
    reuse_completed,
    verify_source,
)
from common import ROOT, digest, read_json, run, sha256, write_json


class BuildRecovery(unittest.TestCase):
    def test_resumed_chromium_sync_resolves_only_the_requested_tag(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            remote = root / "remote"
            old_commit = self.repo(remote)
            source = root / "checkout"
            source.mkdir()
            chromium = source / "src"
            self.git(source, "clone", "--no-tags", remote.as_uri(), str(chromium))
            (remote / "fixture").write_text("new Chromium\n")
            self.git(remote, "commit", "-am", "new Chromium")
            commit = self.git(remote, "rev-parse", "HEAD")
            tag = "160.0.8168.0"
            self.git(remote, "tag", "-am", "Chromium release", tag)
            self.git(remote, "tag", "unrelated")
            key = f"url.{remote.as_uri()}.insteadOf"
            environment = {
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": key,
                "GIT_CONFIG_VALUE_0": "https://chromium.googlesource.com/chromium/src.git",
            }

            def getdep_or_git(*args, **kwargs):
                if args[0] == "gclient":
                    return subprocess.CompletedProcess(args, 0, stdout=tag + "\n")
                return run(*args, **kwargs)

            expected = ["--revision", f"src@{commit}"]
            with (
                patch.dict(os.environ, environment),
                patch("build_reference.run", side_effect=getdep_or_git),
            ):
                self.assertEqual(chromium_sync_revision(source), expected)
                remote.rename(root / "offline")
                self.assertEqual(chromium_sync_revision(source), expected)
            self.assertEqual(self.git(chromium, "tag", "--list"), tag)
            self.assertEqual(self.git(chromium, "rev-parse", "HEAD"), old_commit)

    def test_cached_source_rejects_both_staged_and_unstaged_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "source"
            head = self.repo(repo)
            report = {"upstream_commit": head, "tree": self.git(repo, "write-tree")}
            verify_source(repo, report)
            (repo / "fixture").write_text("unrecorded edit\n")
            with self.assertRaisesRegex(ValueError, "unrecorded edits"):
                verify_source(repo, report)
            self.git(repo, "add", "fixture")
            with self.assertRaisesRegex(ValueError, "differs from its assembly report"):
                verify_source(repo, report)

    def git(self, repo, *args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                *args,
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()

    def repo(self, path):
        path.mkdir()
        self.git(path, "init", "--quiet")
        (path / "fixture").write_text("base\n")
        self.git(path, "add", "fixture")
        self.git(path, "commit", "--quiet", "-m", "base")
        return self.git(path, "rev-parse", "HEAD")

    def test_recovery_returns_to_pre_patch_commit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "dependency"
            base = self.repo(repo)
            (repo / "fixture").write_text("patch\n")
            self.git(repo, "commit", "--quiet", "-am", "dependency patch")
            (repo / "fixture").write_text("interrupted hook\n")
            reset_patch_repositories(root, {"dependency": base})
            self.assertEqual((repo / "fixture").read_text(), "base\n")
            self.assertEqual(self.git(repo, "rev-parse", "HEAD"), base)

    def test_interrupted_am_recovers_without_a_machine_git_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "dependency"
            base = self.repo(repo)
            (repo / "fixture").write_text("patched\n")
            self.git(repo, "commit", "-am", "patch")
            mail = self.git(repo, "format-patch", "-1", "--stdout")
            self.git(repo, "reset", "--hard", base)
            (repo / "fixture").write_text("conflicting\n")
            self.git(repo, "commit", "-am", "conflict")
            patch_file = root / "change.patch"
            patch_file.write_text(mail + "\n")
            with self.assertRaises(subprocess.CalledProcessError):
                self.git(repo, "am", str(patch_file))
            state = repo / ".git/rebase-apply"
            self.assertTrue(state.is_dir())
            retained = repo / "retained.o"
            retained.write_bytes(b"compiled object")
            # Hosted runners have no committer identity. Git requires one even
            # to abort; never let the developer's global config hide that case.
            environment = {
                key: value
                for key, value in os.environ.items()
                if not key.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))
            }
            environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            with patch.dict(os.environ, environment, clear=True):
                reset_patch_repositories(root, {"dependency": base})
            self.assertFalse(state.exists())
            self.assertEqual(self.git(repo, "rev-parse", "HEAD"), base)
            self.assertEqual((repo / "fixture").read_text(), "base\n")
            self.assertEqual(retained.read_bytes(), b"compiled object")

    def test_recovery_refuses_symlink_outside_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "build"
            workspace.mkdir()
            outside = root / "outside"
            base = self.repo(outside)
            (outside / "fixture").write_text("must stay\n")
            (workspace / "dependency").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                reset_patch_repositories(workspace, {"dependency": base})
            self.assertEqual((outside / "fixture").read_text(), "must stay\n")


class CompletedBuild(unittest.TestCase):
    def test_baseline_flags_precede_target_flags_without_changing_rust_linker(self):
        template = "\n".join(
            [
                "declare_args() { canonical_option = true }",
                'template("single_gcc_toolchain") {',
                "$cc {{cflags}} {{cflags_c}}${extra_cppflags}${extra_cflags}",
                "$cxx {{cflags}} {{cflags_cc}}${extra_cppflags}${extra_cxxflags}",
                "$cxx {{cflags}} {{cflags_cc}}${extra_cppflags}${extra_cxxflags} -emit-module",
                "$asm {{asmflags}}${extra_asmflags}",
                '-Clinker="${invoker.cxx}"',
                "}",
                'template("clang_toolchain") { single_gcc_toolchain(target_name) {} }',
            ]
        )
        adapted = baseline_toolchain(template)
        self.assertIn("$cxx ${extra_cppflags} {{cflags}} {{cflags_cc}}", adapted)
        self.assertIn("$asm ${extra_asmflags} {{asmflags}}", adapted)
        self.assertIn('-Clinker="${invoker.cxx}"', adapted)
        self.assertNotIn("declare_args", adapted)
        self.assertIn("dpe_single_gcc_toolchain(target_name)", adapted)
        with self.assertRaisesRegex(ValueError, "template changed"):
            baseline_toolchain(template.replace("{{cflags_c}}", "{{changed}}"))

    def test_cache_wrapper_does_not_invalidate_existing_reference_objects(self):
        with tempfile.TemporaryDirectory() as temp:
            args = Path(temp) / "args.gn"
            self.assertTrue(enable_compiler_cache("reference", args))
            args.write_text("is_debug = false\n")
            self.assertFalse(enable_compiler_cache("reference", args))
            self.assertTrue(enable_compiler_cache("stable", args))
            args.write_text('cc_wrapper = "/path/to/sccache"\n')
            self.assertTrue(enable_compiler_cache("reference", args))

    def test_reuse_requires_matching_identity_archive_and_success(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "cache"
            output = Path(temp) / "output"
            output.mkdir()
            archive = work / "checkout/src/out/Release/dist.zip"
            archive.parent.mkdir(parents=True)
            archive.write_bytes(b"fixture archive")
            report = {
                "build_key": "key",
                "archive_sha256": sha256(archive),
                "source": {
                    "target": "stable",
                    "source_assembled": True,
                    "dependencies_patched": True,
                    "compiled": True,
                },
            }
            write_json(work / "completed.json", report)
            with patch("build_reference.run", side_effect=AssertionError("must not start a build")):
                self.assertTrue(reuse_completed(work, output, "key"))
            self.assertEqual((output / "runtime-dist.zip").read_bytes(), archive.read_bytes())
            self.assertTrue(read_json(output / "capacity.json")["reused_completed_artifact"])
            self.assertFalse(reuse_completed(work, output, "changed"))
            report["source"]["compiled"] = False
            write_json(work / "completed.json", report)
            self.assertFalse(reuse_completed(work, output, "key"))
            report["source"]["compiled"] = True
            write_json(work / "completed.json", report)
            archive.write_bytes(b"damaged")
            self.assertFalse(reuse_completed(work, output, "key"))

    def test_reference_workspace_stays_reusable_and_candidates_use_v3(self):
        sources = read_json(ROOT / "config/sources.lock.json")
        reference = build_config("reference")
        self.assertEqual(
            digest(reference_inputs(sources["fork"], reference)),
            "be92ed7160913c8b53ae06e6003e6de864d292f1199af9420a8c6dd22ec72aa4",
        )
        keys = set()
        for target in ("prerelease",):
            config = build_config(target)
            self.assertEqual(config["cpu_baseline"], "x86-64-v3")
            _, inputs, key = build_inputs(target, sources, config)
            self.assertNotEqual(inputs["config"], reference)
            keys.add(key)
        self.assertEqual(len(keys), 1)


if __name__ == "__main__":
    unittest.main()
