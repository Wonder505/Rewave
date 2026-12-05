param(
    [ValidateSet('cpu', 'cu128')]
    [string]$Backend = 'cpu',
    [switch]$WebView,
    # Rebuild the engine from scratch instead of updating it in place.
    [switch]$Repair
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$data = if ($env:REWAVE_DATA_DIR) { $env:REWAVE_DATA_DIR } else {
    Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Rewave\managed'
}
$downloads = Join-Path $data 'downloads'
$temp = Join-Path $data 'temp'
$models = Join-Path $data 'models'
$engines = Join-Path $data 'engines'
New-Item -ItemType Directory -Path $downloads,$temp,$models,$engines -Force | Out-Null
$scratch = Join-Path $temp ([Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch | Out-Null

$env:TEMP = $temp
$env:TMP = $temp
$env:UV_CACHE_DIR = Join-Path $data 'cache\uv'
$env:UV_NO_PROGRESS = '1'
$env:UV_LINK_MODE = 'copy'
$env:HF_HOME = Join-Path $data 'cache\huggingface'
$env:PYTHONDONTWRITEBYTECODE = '1'
foreach ($variable in @('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','CONDA_PREFIX')) {
    [Environment]::SetEnvironmentVariable($variable, $null, 'Process')
}

function Report-Step {
    param([int]$Step, [int]$Percent, [string]$State, [long]$Received = 0, [long]$Size = 0)
    [Console]::WriteLine("REWAVE_PROGRESS:$Step|$Percent|$State|$Received|$Size")
}

function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$(Split-Path -Leaf $Exe) exited with code $LASTEXITCODE." }
}

function Remove-GeneratedDirectory {
    param([string]$Directory, [string]$Parent)
    $entry = Get-Item -LiteralPath $Directory -ErrorAction SilentlyContinue
    if (-not $entry) { return }
    $boundary = (Get-Item -LiteralPath $Parent).FullName.TrimEnd('\') + '\'
    if (-not $entry.FullName.StartsWith($boundary, [StringComparison]::OrdinalIgnoreCase) -or
        $entry.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected directory: $Directory"
    }
    Remove-Item -LiteralPath $entry.FullName -Recurse -Force
}

function Get-InstalledTorch {
    param([string]$Python)
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { return $null }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $version = & $Python -I -B -c "import importlib.metadata as m; print(m.version('torch'))" 2>$null
        if ($LASTEXITCODE -eq 0) { return "$version".Trim() }
    } catch {
    } finally {
        $ErrorActionPreference = $previous
    }
    return $null
}

function Confirm-Asset {
    param([string]$Path, [long]$Size, [string]$Hash)
    $item = Get-Item -LiteralPath $Path -ErrorAction SilentlyContinue
    return $null -ne $item -and $item.Length -eq $Size -and
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -eq $Hash
}

function Receive-Asset {
    param([int]$Step, [string]$Url, [string]$Destination, [long]$Size, [string]$Hash)
    if (Confirm-Asset $Destination $Size $Hash) {
        Report-Step $Step 100 'cached' $Size $Size
        return
    }

    $partialPath = "$Destination.part"
    $partial = Get-Item -LiteralPath $partialPath -ErrorAction SilentlyContinue
    $offset = if ($partial) { $partial.Length } else { 0L }
    if ($offset -eq $Size -and (Confirm-Asset $partialPath $Size $Hash)) {
        Move-Item -LiteralPath $partialPath -Destination $Destination -Force
        Report-Step $Step 100 'cached' $Size $Size
        return
    }
    if ($offset -ge $Size) { $offset = 0L }

    Report-Step $Step ([int][math]::Floor(100.0 * $offset / $Size)) 'connect' $offset $Size
    $request = [Net.HttpWebRequest][Net.WebRequest]::Create($Url)
    $request.Timeout = 30000
    $request.ReadWriteTimeout = 45000
    $request.UserAgent = 'Rewave-Setup'
    if ($offset -gt 0) { $request.AddRange([long]$offset) }
    $response = $request.GetResponse()
    try {
        if ($response.StatusCode -eq [Net.HttpStatusCode]::PartialContent) {
            if ($response.Headers['Content-Range'] -notmatch "^bytes $offset-[0-9]+/$Size$") {
                throw 'The server returned an unexpected byte range.'
            }
        } else { $offset = 0L }

        if ($offset -gt 0) { [Console]::WriteLine("Resuming $(Split-Path -Leaf $Destination) at $offset bytes.") }
        $mode = if ($offset -gt 0) { [IO.FileMode]::Append } else { [IO.FileMode]::Create }
        $output = [IO.File]::Open($partialPath, $mode, [IO.FileAccess]::Write, [IO.FileShare]::Read)
        try {
            $inputStream = $response.GetResponseStream()
            $buffer = New-Object byte[] (1024 * 1024)
            $received = [long]$offset
            $lastPercent = [int][math]::Floor(100.0 * $received / $Size)
            Report-Step $Step $lastPercent 'download' $received $Size
            while (($count = $inputStream.Read($buffer, 0, $buffer.Length)) -gt 0) {
                $output.Write($buffer, 0, $count)
                $received += $count
                if ($received -gt $Size) { throw 'The download exceeded the expected size.' }
                $percent = [int][math]::Floor(100.0 * $received / $Size)
                if ($percent -ne $lastPercent) {
                    Report-Step $Step $percent 'download' $received $Size
                    $lastPercent = $percent
                }
            }
            if ($received -ne $Size) { throw "Incomplete download: $received of $Size bytes." }
        } finally { $output.Dispose() }
    } finally { $response.Dispose() }

    Report-Step $Step 100 'verify' $Size $Size
    if (-not (Confirm-Asset $partialPath $Size $Hash)) {
        Remove-Item -LiteralPath $partialPath -Force
        throw 'The downloaded file did not pass checksum verification.'
    }
    Move-Item -LiteralPath $partialPath -Destination $Destination -Force
}

try {
    if ($WebView) {
        Report-Step 0 -1 'download'
        $bootstrapper = Join-Path $scratch 'MicrosoftEdgeWebview2Setup.exe'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile $bootstrapper
        $signature = Get-AuthenticodeSignature -LiteralPath $bootstrapper
        if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation') {
            throw 'Microsoft WebView2 installer signature could not be verified.'
        }
        Report-Step 0 -1 'install'
        $process = Start-Process -FilePath $bootstrapper -ArgumentList '/silent','/install' -WindowStyle Hidden -Wait -PassThru
        if ($process.ExitCode -ne 0) { throw "WebView2 installer exited with code $($process.ExitCode)." }
        exit 0
    }

    # requirements.lock defines the engine: every package with its hashes, and
    # the PyTorch wheels. The ready marker names the lock it was built from,
    # so an update that changes the lock also updates installed engines.
    $lock = Join-Path $PSScriptRoot 'requirements.lock'
    $lockText = Get-Content -LiteralPath $lock -Raw
    if ($lockText -notmatch '(?m)^# rewave-torch: (\S+)\r?$') { throw 'requirements.lock does not name a PyTorch version.' }
    $torchVersion = $Matches[1]
    if ($lockText -notmatch "(?m)^# rewave-torch-wheel: $Backend (\d+) ([0-9A-F]{64})\r?$") {
        throw "requirements.lock has no PyTorch wheel for $Backend."
    }
    $wheelSize = [long]$Matches[1]
    $wheelHash = $Matches[2]
    $lockHash = (Get-FileHash -LiteralPath $lock -Algorithm SHA256).Hash.Substring(0, 16).ToLowerInvariant()

    $engine = Join-Path $engines $Backend
    $python = Join-Path $engine 'Scripts\python.exe'
    $ready = Join-Path $engine 'ready'
    $readyVersion = "${lockHash}:$Backend"
    if ($Repair) { Remove-GeneratedDirectory $engine $engines }
    $engineReady = (Test-Path -LiteralPath $python -PathType Leaf) -and
        (Test-Path -LiteralPath $ready -PathType Leaf) -and (Get-Content -LiteralPath $ready -Raw).Trim() -eq $readyVersion

    if (-not $engineReady) {
        $uvArchive = Join-Path $downloads 'uv-0.13.6-win-x64.zip'
        Receive-Asset 1 'https://github.com/astral-sh/uv/releases/download/0.13.6/uv-x86_64-pc-windows-msvc.zip' `
            $uvArchive 15239500 'A2A8820D5EEA32F08EF467EF3B7F66883A9B076D5737A2FC2FBB5F458D1BB50F'
        Report-Step 1 -1 'install'
        Expand-Archive -LiteralPath $uvArchive -DestinationPath $scratch
        $uv = Join-Path $scratch 'uv.exe'

        $pythonFolder = Join-Path $data 'python-3.11.18'
        $standalone = Join-Path $pythonFolder 'python.exe'
        $pythonArchive = Join-Path $downloads 'cpython-3.11.18-win-x64.tar.gz'
        if (-not (Test-Path -LiteralPath $standalone -PathType Leaf)) {
            Receive-Asset 2 'https://releases.astral.sh/github/python-build-standalone/releases/download/20261026/cpython-3.11.18%2B20261026-x86_64-pc-windows-msvc-install_only_stripped.tar.gz' `
                $pythonArchive 25128375 '67215A7BF1643E33D01B17EE3F1E91A8B0B39163746855EE02594BF0608F68B4'
            Report-Step 2 -1 'install'
            Invoke-Checked (Join-Path $env:SystemRoot 'System32\tar.exe') @('-xf',$pythonArchive,'-C',$scratch)
            Invoke-Checked (Join-Path $scratch 'python\python.exe') @('-I','--version')
            Remove-GeneratedDirectory $pythonFolder $data
            Move-Item -LiteralPath (Join-Path $scratch 'python') -Destination $pythonFolder
        } else { Report-Step 2 100 'cached' }

        Report-Step 3 -1 'install'
        if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
            Invoke-Checked $uv @('--no-config','--no-cache','venv','--python',$standalone,'--no-python-downloads','--clear',$engine)
        }
        Invoke-Checked $uv @('--no-config','--no-cache','pip','install','--python',$python,
            '--default-index','https://pypi.org/simple','--require-hashes','-r',$lock)
        Report-Step 3 100 'done'

        $wheelName = "torch-$torchVersion+$Backend-cp311-cp311-win_amd64.whl"
        $wheel = Join-Path $downloads $wheelName
        if ((Get-InstalledTorch $python) -eq "$torchVersion+$Backend") {
            # The lock changed but PyTorch did not: keep it, skip the download.
            Report-Step 4 100 'cached' $wheelSize $wheelSize
        } else {
            $wheelUrl = "https://download.pytorch.org/whl/$Backend/$($wheelName.Replace('+', '%2B'))"
            Receive-Asset 4 $wheelUrl $wheel $wheelSize $wheelHash
            Report-Step 5 -1 'install'
            # Dependencies come from the lock above, already hash-checked.
            Invoke-Checked $uv @('--no-config','--no-cache','pip','install','--python',$python,
                '--no-deps','--reinstall-package','torch',$wheel)
            $torchRoot = Join-Path $engine 'Lib\site-packages\torch'
            Remove-GeneratedDirectory (Join-Path $torchRoot 'include') $torchRoot
            foreach ($library in (Get-ChildItem -LiteralPath (Join-Path $torchRoot 'lib') -File -Filter '*.lib')) {
                Remove-Item -LiteralPath $library.FullName -Force
            }
        }

        Report-Step 5 -1 'install'
        Invoke-Checked $uv @('--no-config','--no-cache','pip','check','--python',$python)
        $gpuCheck = if ($Backend -eq 'cu128') {
            "assert torch.version.cuda == '12.8' and torch.cuda.is_available(); print(torch.cuda.get_device_name()); torch.ones(1,device='cuda').add_(1); torch.cuda.synchronize()"
        } else { 'assert torch.version.cuda is None' }
        Invoke-Checked $python @('-I','-B','-c',"import av, torch, soundfile, huggingface_hub; $gpuCheck")
        Set-Content -LiteralPath $ready -Value $readyVersion -Encoding ascii
        foreach ($asset in @($wheel, $uvArchive, $pythonArchive)) {
            if (Test-Path -LiteralPath $asset -PathType Leaf) { Remove-Item -LiteralPath $asset -Force }
        }
        Report-Step 5 100 'done'
    }

    Receive-Asset 6 'https://huggingface.co/JusperLee/Apollo/resolve/c68bd80fdd9c0d93d2f4a833cb154624f660a561/pytorch_model.bin' `
        (Join-Path $models 'apollo.bin') 66541845 '99D9AF7F1FF20E63C393035513A655392818D66B4D7FC23D658175C1F15E8D76'
    Report-Step 6 100 'done'
} finally {
    Remove-GeneratedDirectory $scratch $temp
}
