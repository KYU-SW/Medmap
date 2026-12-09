$ErrorActionPreference = 'Stop'
$medmapRoot = Split-Path -Parent $PSScriptRoot
$medmapApi = Join-Path $medmapRoot 'apps\api'
$medmapRuntimePython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$medmapVenvPython = Join-Path $medmapApi '.venv\Scripts\python.exe'
$medmapCache = Join-Path $medmapRoot 'local-cache'
$medmapModels = Join-Path $medmapRoot 'apps\web\public\models'

New-Item -ItemType Directory -Force -Path $medmapCache | Out-Null
$env:PIP_CACHE_DIR = Join-Path $medmapCache 'pip'
$env:HF_HOME = Join-Path $medmapCache 'huggingface'
$env:MEDMAP_CACHE_DIR = $medmapCache

if (-not (Test-Path -LiteralPath $medmapVenvPython)) {
    # Codex's Python when there is one, else Python 3.12/3.11/3.13 from the py launcher (a teammate's PC, 2026-12-10).
    if (Test-Path -LiteralPath $medmapRuntimePython) {
        & $medmapRuntimePython -m venv (Join-Path $medmapApi '.venv')
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        $made = $false
        $ErrorActionPreference = 'Continue'  # a missing version writes to stderr
        foreach ($version in '3.12', '3.11', '3.13') {
            & py "-$version" -m venv (Join-Path $medmapApi '.venv') 2>$null
            if ($LASTEXITCODE -eq 0) { $made = $true; break }
        }
        $ErrorActionPreference = 'Stop'
        if (-not $made) { throw 'Python 3.11-3.13 is needed. Install Python 3.12 from python.org and run this again.' }
    } else {
        throw 'Python 3.11-3.13 is needed. Install Python 3.12 from python.org and run this again.'
    }
}

& $medmapVenvPython -m pip install --upgrade pip
& $medmapVenvPython -m pip install -e "$medmapApi[dev]"

# The visit talk's speech finder and voice model (not in Git): sherpa-onnx's public release files, checked by SHA-256.
New-Item -ItemType Directory -Force -Path $medmapModels | Out-Null
$models = @(
    @{ Name = 'vad.onnx'; Hash = '9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6';
       Url = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx' },
    @{ Name = 'voice.onnx'; Hash = 'f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498';
       Url = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx' }
)
foreach ($model in $models) {
    $path = Join-Path $medmapModels $model.Name
    if (Test-Path -LiteralPath $path) { continue }
    Write-Host "Downloading $($model.Name) ..."
    $part = "$path.part"
    Invoke-WebRequest -Uri $model.Url -OutFile $part -UseBasicParsing
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $part).Hash.ToLower() -ne $model.Hash) {
        Remove-Item -LiteralPath $part -Force
        throw "$($model.Name) did not match its SHA-256. Try again later."
    }
    Move-Item -LiteralPath $part -Destination $path
}

# With an NVIDIA graphics card: the Korean Qwen3-ASR for the finished sentences (run_api.ps1 turns it on when
# installed; the model, about 4.4 GB, downloads the first time it is used). Without one the server stays on whisper.
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    $ErrorActionPreference = 'Continue'  # the failed import writes to stderr
    & $medmapVenvPython -c "import qwen_asr" 2>$null
    $hasQwen = $LASTEXITCODE -eq 0
    $ErrorActionPreference = 'Stop'
    if (-not $hasQwen) {
        Write-Host 'NVIDIA GPU found: installing the accurate speech model (several GB) ...'
        & $medmapVenvPython -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128
        & $medmapVenvPython -m pip install -e "$medmapApi[dev,accurate]"
    }
} else {
    Write-Host 'No NVIDIA GPU: the server writes speech on the CPU (slower, less accurate visit talk).' -ForegroundColor Yellow
}

Write-Host 'MedMap API environment installed.' -ForegroundColor Green
Write-Host "Python environment: $(Join-Path $medmapApi '.venv')"
Write-Host "Project cache: $medmapCache"
