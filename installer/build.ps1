param(
    [string]$InnoCompiler,
    # Defaults to STUDIO_VERSION in look2hear/studio_state.py, the one place the version lives.
    [string]$Version,
    [string]$OutputDir,
    # The demo recording ships only when its rights are confirmed: see THIRD_PARTY_NOTICES.md.
    [switch]$IncludeDemo
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
if (-not $Version) {
    $state = Get-Content -LiteralPath (Join-Path $project 'look2hear\studio_state.py') -Raw
    if ($state -notmatch 'STUDIO_VERSION = "([0-9.]+)"') { throw 'STUDIO_VERSION not found in look2hear/studio_state.py.' }
    $Version = $Matches[1]
}
if (-not $InnoCompiler) {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($command) { $InnoCompiler = $command.Source }
    else {
        $candidates = foreach ($folder in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs'))) {
            foreach ($edition in @('Inno Setup 7', 'Inno Setup 6')) {
                Join-Path $folder "$edition\ISCC.exe"
            }
        }
        $InnoCompiler = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
}
if (-not $InnoCompiler -or -not (Test-Path -LiteralPath $InnoCompiler -PathType Leaf)) {
    throw 'Inno Setup 6 or 7 is required. Pass -InnoCompiler with the path to ISCC.exe.'
}

$dist = if ($OutputDir) { $OutputDir } else { Join-Path $project 'dist' }
$stage = Join-Path ([IO.Path]::GetTempPath()) ('rewave-package-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dist,$stage -Force | Out-Null
try {
    dotnet publish (Join-Path $project 'desktop\Rewave.Desktop.csproj') -c Release -o $stage "-p:Version=$Version"
    if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }

    foreach ($file in @('LICENSE', 'THIRD_PARTY_NOTICES.md', 'app.py', 'inference.py', 'requirements.txt', 'requirements.lock', 'app.cmd')) {
        Copy-Item -LiteralPath (Join-Path $project $file) -Destination $stage
    }
    Copy-Item -LiteralPath (Join-Path $project 'desktop\prepare-runtime.ps1') -Destination $stage
    $folders = @('ui', 'look2hear')
    if ($IncludeDemo) { $folders += 'asserts' }
    foreach ($folder in $folders) {
        $target = Join-Path $stage $folder
        $source = Join-Path $project $folder
        foreach ($file in (Get-ChildItem -LiteralPath $source -Recurse -File)) {
            if ($file.Extension -in '.py', '.js', '.css', '.html', '.wav', '.ico', '.svg' -and $file.FullName -notmatch '\\__pycache__\\') {
                $destination = Join-Path $target $file.FullName.Substring($source.Length + 1)
                New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
                Copy-Item -LiteralPath $file.FullName -Destination $destination
            }
        }
    }
    & $InnoCompiler "/DPayloadDir=$stage" "/DOutputPath=$dist" "/DReleaseVersion=$Version" (Join-Path $PSScriptRoot 'Rewave.iss')
    if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed.' }
    Get-Item -LiteralPath (Join-Path $dist 'Rewave-Setup.exe') | Select-Object FullName, Length
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}
