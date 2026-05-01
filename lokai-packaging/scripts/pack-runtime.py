#!/usr/bin/env python3
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path


RUNTIMES = {
    "linux-x64-cpu": {
        "package": "llama-runtime-linux-x64-cpu",
        "platform": "linux",
        "arch": "x64",
        "backend": "cpu",
    },
    "linux-x64-vulkan": {
        "package": "llama-runtime-linux-x64-vulkan",
        "platform": "linux",
        "arch": "x64",
        "backend": "vulkan",
    },
    "linux-x64-rocm-gfx1100": {
        "package": "llama-runtime-linux-x64-rocm-gfx1100",
        "platform": "linux",
        "arch": "x64",
        "backend": "rocm",
        "gpu_target": "gfx1100",
    },
    "linux-x64-rocm-gfx1030": {
        "package": "llama-runtime-linux-x64-rocm-gfx1030",
        "platform": "linux",
        "arch": "x64",
        "backend": "rocm",
        "gpu_target": "gfx1030",
    },
    "linux-x64-rocm-gfx1101": {
        "package": "llama-runtime-linux-x64-rocm-gfx1101",
        "platform": "linux",
        "arch": "x64",
        "backend": "rocm",
        "gpu_target": "gfx1101",
    },
    "linux-x64-cuda": {
        "package": "llama-runtime-linux-x64-cuda",
        "platform": "linux",
        "arch": "x64",
        "backend": "cuda",
    },
    "windows-x64-cpu": {
        "package": "llama-runtime-windows-x64-cpu",
        "platform": "windows",
        "arch": "x64",
        "backend": "cpu",
    },
    "windows-x64-vulkan": {
        "package": "llama-runtime-windows-x64-vulkan",
        "platform": "windows",
        "arch": "x64",
        "backend": "vulkan",
    },
    "windows-x64-cuda": {
        "package": "llama-runtime-windows-x64-cuda",
        "platform": "windows",
        "arch": "x64",
        "backend": "cuda",
    },
}


def run_git(args: list[str], cwd: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip() or None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest_id(runtime: dict[str, str]) -> str:
    parts = ["lokai", "llama", "runtime", runtime["platform"], runtime["arch"], runtime["backend"]]
    gpu_target = runtime.get("gpu_target")
    if gpu_target:
        parts.append(gpu_target)
    return ".".join(parts)


def is_runtime_file(path: Path, include_tests: bool) -> bool:
    name = path.name
    if include_tests:
        return True
    if name in {"lokai-llama-runner", "llama-server", "llama-cli", "llama-bench", "llama-gguf-split"}:
        return True
    if name.endswith((".so", ".dll", ".dylib")) or ".so." in name:
        return True
    if name.startswith("test-"):
        return False
    if name == "export-graph-ops":
        return False
    return False


def copy_bin(bin_dir: Path, package_root: Path, include_tests: bool) -> list[dict[str, object]]:
    package_bin = package_root / "bin"
    package_bin.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, object]] = []

    for src in sorted(p for p in bin_dir.rglob("*") if p.is_file()):
        if not is_runtime_file(src, include_tests):
            continue
        rel = src.relative_to(bin_dir)
        dst = package_bin / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        package_rel = Path("bin") / rel
        files.append(
            {
                "path": package_rel.as_posix(),
                "size": dst.stat().st_size,
                "sha256": sha256(dst),
            }
        )

    return files


def copy_runner(repo_root: Path, package_root: Path) -> dict[str, object] | None:
    runner_src = repo_root / "lokai-packaging" / "scripts" / "lokai-llama-runner"
    if not runner_src.exists():
        return None
    runner_dst = package_root / "bin" / "lokai-llama-runner"
    runner_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runner_src, runner_dst)
    runner_dst.chmod(runner_dst.stat().st_mode | 0o755)
    return {
        "path": "bin/lokai-llama-runner",
        "size": runner_dst.stat().st_size,
        "sha256": sha256(runner_dst),
    }


def write_zip(src_dir: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in src_dir.rglob("*") if p.is_file()):
            archive.write(path, path.relative_to(src_dir).as_posix())


def write_checksums(package_root: Path, files: list[dict[str, object]]) -> dict[str, object]:
    checksum_path = package_root / "checksums.sha256"
    lines = [f"{entry['sha256']}  {entry['path']}" for entry in sorted(files, key=lambda item: str(item["path"]))]
    checksum_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "path": "checksums.sha256",
        "size": checksum_path.stat().st_size,
        "sha256": sha256(checksum_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Pack a built llama.cpp runtime as .lokpkg")
    parser.add_argument("runtime", choices=sorted(RUNTIMES))
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--output-dir", default=Path("dist/lokai-runtimes"), type=Path)
    parser.add_argument("--version", default=None)
    parser.add_argument("--build-dir", default=None)
    parser.add_argument("--repo-root", default=Path.cwd(), type=Path)
    parser.add_argument("--include-tests", action="store_true")
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    bin_dir = args.bin_dir.resolve()
    if not bin_dir.is_dir():
        raise SystemExit(f"bin directory does not exist: {bin_dir}")

    runtime = RUNTIMES[args.runtime]
    package_name = runtime["package"]
    output = (args.output_dir / f"{package_name}.lokpkg").resolve()
    revision = run_git(["rev-parse", "HEAD"], repo_root)
    version = args.version or run_git(["describe", "--tags", "--always", "--dirty"], repo_root) or "local"

    with tempfile.TemporaryDirectory(prefix="lokpkg-") as tmp:
        root = Path(tmp)
        files = copy_bin(bin_dir, root, args.include_tests)
        runner_entry = copy_runner(repo_root, root)
        if runner_entry:
            files.append(runner_entry)

        license_src = repo_root / "LICENSE"
        if license_src.exists():
            license_dst = root / "licenses" / "llama.cpp-LICENSE"
            license_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(license_src, license_dst)
            files.append(
                {
                    "path": "licenses/llama.cpp-LICENSE",
                    "size": license_dst.stat().st_size,
                    "sha256": sha256(license_dst),
                }
            )

        hashes = {entry["path"]: entry["sha256"] for entry in files}
        manifest = {
            "schema": 1,
            "format": "lokpkg.runtime.v1",
            "id": manifest_id(runtime),
            "package": package_name,
            "name": f"LokAI llama.cpp Runtime - {runtime['platform']} {runtime['arch']} {runtime['backend']}"
            + (f" {runtime['gpu_target']}" if runtime.get("gpu_target") else ""),
            "runtime": "llama.cpp",
            "version": version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "upstream": {
                "repo": "ggml-org/llama.cpp",
                "revision": revision,
                "dirty": bool(run_git(["status", "--porcelain"], repo_root)),
            },
            "platform": {
                "os": runtime["platform"],
                "arch": "x86_64" if runtime["arch"] == "x64" else runtime["arch"],
                "backend": runtime["backend"],
                "gpu_targets": [runtime["gpu_target"]] if runtime.get("gpu_target") else [],
            },
            "binaries": {
                "server": "bin/llama-server",
                "cli": "bin/llama-cli",
                "bench": "bin/llama-bench",
                "gguf_split": "bin/llama-gguf-split",
                "runner": "bin/lokai-llama-runner" if runner_entry else None,
            },
            "network_policy": {
                "external_egress": False,
                "default_bind": "127.0.0.1",
                "forbidden_args": [
                    "-hf",
                    "-hfr",
                    "--hf-repo",
                    "--hf-file",
                    "--model-url",
                    "--model-endpoint",
                    "--models-dir",
                    "--models-preset",
                ],
            },
            "layout": {
                "bin": "bin",
                "licenses": "licenses",
            },
            "build": {
                "build_dir": args.build_dir,
                "include_tests": args.include_tests,
                "curl": "off",
                "openssl": "off",
            },
            "hashes": hashes,
            "files": files,
        }

        (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        files.append(write_checksums(root, files))
        write_zip(root, output)

    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
