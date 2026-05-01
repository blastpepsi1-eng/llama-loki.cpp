param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet("windows-x64-cpu", "windows-x64-vulkan", "windows-x64-cuda")]
    [string] $Runtime,

    [switch] $Clean,

    [string[]] $CMakeArgs = @()
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$BuildDir = Join-Path $RepoRoot "build\lokai\$Runtime"
$OutputDir = Join-Path $RepoRoot "dist\lokai-runtimes"

$CommonArgs = @(
    "-S", $RepoRoot,
    "-B", $BuildDir,
    "-G", "Ninja Multi-Config",
    "-DGGML_BACKEND_DL=ON",
    "-DGGML_NATIVE=OFF",
    "-DLLAMA_BUILD_BORINGSSL=ON"
)

switch ($Runtime) {
    "windows-x64-cpu" {
        $BackendArgs = @(
            "-DGGML_CPU_ALL_VARIANTS=ON",
            "-DGGML_OPENMP=ON"
        )
    }
    "windows-x64-vulkan" {
        $BackendArgs = @(
            "-DGGML_CPU=OFF",
            "-DGGML_VULKAN=ON"
        )
    }
    "windows-x64-cuda" {
        $BackendArgs = @(
            "-DGGML_CPU=OFF",
            "-DGGML_CUDA=ON",
            "-DGGML_CUDA_CUB_3DOT2=ON"
        )
    }
}

if ($Clean) {
    cmake -E rm -rf $BuildDir
}

cmake @CommonArgs @BackendArgs @CMakeArgs
cmake --build $BuildDir --config Release

$BinDir = Join-Path $BuildDir "bin\Release"
$Python = (Get-Command py -ErrorAction SilentlyContinue)
if ($Python) {
    py -3 "$RepoRoot\lokai-packaging\scripts\pack-runtime.py" $Runtime `
        --repo-root $RepoRoot `
        --bin-dir $BinDir `
        --build-dir $BuildDir `
        --output-dir $OutputDir
} else {
    python "$RepoRoot\lokai-packaging\scripts\pack-runtime.py" $Runtime `
        --repo-root $RepoRoot `
        --bin-dir $BinDir `
        --build-dir $BuildDir `
        --output-dir $OutputDir
}
