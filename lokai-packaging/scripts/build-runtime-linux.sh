#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: build-runtime-linux.sh <runtime> [--clean] [-- <extra cmake args>]

Runtimes:
  linux-x64-cpu
  linux-x64-vulkan
  linux-x64-rocm-gfx1030
  linux-x64-rocm-gfx1100
  linux-x64-rocm-gfx1101
  linux-x64-cuda
USAGE
}

runtime="${1:-}"
if [[ -z "$runtime" || "$runtime" == "-h" || "$runtime" == "--help" ]]; then
  usage
  exit 0
fi
shift

clean=0
extra_args=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --clean)
      clean=1
      shift
      ;;
    --)
      shift
      extra_args=("$@")
      break
      ;;
    *)
      extra_args+=("$1")
      shift
      ;;
  esac
done

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
build_dir="$repo_root/build/lokai/$runtime"
output_dir="$repo_root/dist/lokai-runtimes"

common_args=(
  -S "$repo_root"
  -B "$build_dir"
  -DCMAKE_BUILD_TYPE=Release
  -DCMAKE_INSTALL_RPATH='$ORIGIN'
  -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON
  -DGGML_BACKEND_DL=ON
  -DGGML_NATIVE=OFF
  -DGGML_CPU_ALL_VARIANTS=ON
  -DLLAMA_CURL=OFF
  -DLLAMA_OPENSSL=OFF
  -DLLAMA_BUILD_TESTS=OFF
  -DLLAMA_BUILD_EXAMPLES=OFF
)

case "$runtime" in
  linux-x64-cpu)
    backend_args=()
    ;;
  linux-x64-vulkan)
    backend_args=(-DGGML_VULKAN=ON)
    ;;
  linux-x64-rocm-gfx1030|linux-x64-rocm-gfx1100|linux-x64-rocm-gfx1101)
    gpu_target="${runtime##*-}"
    hip_compiler="${CMAKE_HIP_COMPILER:-}"
    if [[ -z "$hip_compiler" ]] && command -v hipconfig >/dev/null 2>&1; then
      hip_compiler="$(hipconfig -l)/clang"
    fi
    backend_args=(
      -DGGML_HIP=ON
      -DHIP_PLATFORM=amd
      -DGGML_HIP_ROCWMMA_FATTN=ON
      -DGPU_TARGETS="$gpu_target"
    )
    if [[ -n "$hip_compiler" ]]; then
      backend_args+=(-DCMAKE_HIP_COMPILER="$hip_compiler")
    fi
    ;;
  linux-x64-cuda)
    backend_args=(-DGGML_CUDA=ON)
    ;;
  *)
    echo "Unsupported Linux runtime: $runtime" >&2
    usage >&2
    exit 2
    ;;
esac

if [[ "$clean" == "1" ]]; then
  cmake -E rm -rf "$build_dir"
fi

cmake "${common_args[@]}" "${backend_args[@]}" "${extra_args[@]}"
cmake --build "$build_dir" --config Release -j "$(nproc)" \
  --target llama-server llama-cli llama-bench llama-gguf-split

python3 "$repo_root/lokai-packaging/scripts/pack-runtime.py" "$runtime" \
  --repo-root "$repo_root" \
  --bin-dir "$build_dir/bin" \
  --build-dir "$build_dir" \
  --output-dir "$output_dir"
