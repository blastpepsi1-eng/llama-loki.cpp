# Lokai llama runtime packages

This folder builds `.lokpkg` runtime archives for Lokai's llama.cpp integration.
The package format is intentionally simple:

- `.lokpkg` is a ZIP archive.
- `manifest.json` lives at the archive root.
- `checksums.sha256` lives at the archive root.
- `bin/` contains `llama-server`, `llama-cli`, `llama-bench`,
  `llama-gguf-split`, `lokai-llama-runner`, and required shared libraries.
- `licenses/` contains the upstream llama.cpp license.

The first package set is:

- `llama-runtime-linux-x64-cpu.lokpkg`
- `llama-runtime-linux-x64-vulkan.lokpkg`
- `llama-runtime-linux-x64-rocm-gfx1030.lokpkg`
- `llama-runtime-linux-x64-rocm-gfx1100.lokpkg`
- `llama-runtime-linux-x64-rocm-gfx1101.lokpkg`
- `llama-runtime-linux-x64-cuda.lokpkg`
- `llama-runtime-windows-x64-cpu.lokpkg`
- `llama-runtime-windows-x64-vulkan.lokpkg`
- `llama-runtime-windows-x64-cuda.lokpkg`

## Build on Linux

From the llama.cpp checkout:

```sh
./lokai-packaging/scripts/build-runtime-linux.sh linux-x64-cpu
./lokai-packaging/scripts/build-runtime-linux.sh linux-x64-vulkan
./lokai-packaging/scripts/build-runtime-linux.sh linux-x64-rocm-gfx1030
./lokai-packaging/scripts/build-runtime-linux.sh linux-x64-rocm-gfx1100
./lokai-packaging/scripts/build-runtime-linux.sh linux-x64-rocm-gfx1101
./lokai-packaging/scripts/build-runtime-linux.sh linux-x64-cuda
```

Outputs are written to `dist/lokai-runtimes/`.

## Build on Windows

From a Visual Studio developer shell or a shell with CMake and Ninja available:

```powershell
.\lokai-packaging\windows\build-runtime-windows.ps1 windows-x64-cpu
.\lokai-packaging\windows\build-runtime-windows.ps1 windows-x64-vulkan
.\lokai-packaging\windows\build-runtime-windows.ps1 windows-x64-cuda
```

Outputs are written to `dist\lokai-runtimes\`.

## Backend prerequisites

CPU builds need a normal C++ build toolchain.

Vulkan builds need Vulkan SDK headers, `glslc`, `glslangValidator`, and
SPIR-V headers available to CMake. On Ubuntu, the missing header package is
usually `spirv-headers`; the failure looks like:

```text
fatal error: spirv/unified1/spirv.hpp: No such file or directory
```

CUDA builds need CUDA Toolkit available to CMake. If `nvcc` is not on `PATH`,
set `CUDAToolkit_ROOT` to the CUDA install directory. Windows CUDA packages
include the llama.cpp CUDA backend files from `build/bin/Release`; CUDA runtime
DLL bundling can be added once the manager's redistribution policy is fixed.

ROCm builds need ROCm HIP SDK available and use one GPU target per package:

```sh
-DGGML_HIP=ON -DGPU_TARGETS=gfx1100 -DHIP_PLATFORM=amd
```

## Package manifest

Each archive includes a generated `manifest.json` with package id, platform,
backend, architecture, source git revision, build directory, network policy,
runtime binary map, file list, and SHA-256 digests for each file.

Runtime packages are built with `LLAMA_CURL=OFF` and `LLAMA_OPENSSL=OFF` and include a
`lokai-llama-runner` wrapper. The wrapper requires a local `--model` file,
injects `--host 127.0.0.1` when no host is supplied, and rejects download/router
arguments such as `--hf-repo`, `--hf-file`, `--model-url`, `--models-dir`, and
`--models-preset`.
