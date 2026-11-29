param(
    [string]$Python = ".venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    $buildArgs = @("--noconfirm", "--windowed", "--onedir", "--name", "TokenFoundry",
        "--icon", "tokenfoundry/icon.ico", "--add-data", "tokenfoundry/icon.ico:tokenfoundry",
        "--exclude-module", "_hashlib", "--exclude-module", "_ssl",
        "launch.py")
    & $Python -m PyInstaller @buildArgs
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }

    $bundle = "dist/TokenFoundry"
    Copy-Item -LiteralPath "LICENSE", "THIRD_PARTY_NOTICES.md" -Destination $bundle
    $pythonLicense = & $Python -c "import sys; from pathlib import Path; print(Path(sys.base_prefix) / 'LICENSE.txt')"
    if (Test-Path -LiteralPath $pythonLicense) {
        Copy-Item -LiteralPath $pythonLicense -Destination "$bundle/CPython-LICENSE.txt"
    }
    if (Test-Path -LiteralPath "release/licenses") {
        Copy-Item -LiteralPath "release/licenses" -Destination $bundle -Recurse -Force
    }
    New-Item -ItemType Directory -Path "release" -Force | Out-Null
    Compress-Archive -LiteralPath $bundle -DestinationPath "release/TokenFoundry-Windows-x64.zip" -Force
} finally {
    Pop-Location
}
