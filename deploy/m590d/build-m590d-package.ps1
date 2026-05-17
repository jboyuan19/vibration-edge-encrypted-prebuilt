param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Resolve-Path (Join-Path $ScriptDir "..\..")
$SourceDir = $ScriptDir  # docker-compose.yaml, .env, config/, data/
$OutputDir = Join-Path $ScriptDir "output"

$ImageName = "vibration-edge"
$ImageTag = "m590d"
$FullTag = "${ImageName}:${ImageTag}"

$TarFile = Join-Path $OutputDir "vibration-edge-m590d-image.tar"
$ZipFile = Join-Path $OutputDir "vibration-edge-m590d-compose.zip"
$StageDir = Join-Path $OutputDir "compose-package"

function Assert-Exists([string]$Path, [string]$Label) {
    if (-not (Test-Path $Path)) {
        throw "$Label not found: $Path"
    }
}

function Remove-IfExists([string]$Path) {
    if (Test-Path $Path) {
        Remove-Item -Path $Path -Recurse -Force
    }
}

function Clear-OutputIfExists([string]$Path, [string]$Label) {
    if (Test-Path $Path) {
        Write-Host "  Removing existing ${Label}: $Path" -ForegroundColor Yellow
        Remove-IfExists $Path
    }
}

function Assert-DockerReady {
    Write-Host "[1/4] Checking Docker..." -ForegroundColor Cyan
    docker info --format "{{.ServerVersion}}" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Docker daemon is not ready. Start Docker Desktop and retry."
    }
    Write-Host "  Docker is ready." -ForegroundColor Green
}

function New-ComposePackage {
    Write-Host "[4/4] Creating compose zip package..." -ForegroundColor Cyan

    Clear-OutputIfExists $StageDir "staging directory"
    New-Item -ItemType Directory -Path $StageDir -Force | Out-Null

    Copy-Item (Join-Path $SourceDir "docker-compose.yaml") (Join-Path $StageDir "docker-compose.yml")
    Copy-Item (Join-Path $SourceDir ".env") (Join-Path $StageDir ".env")
    Copy-Item (Join-Path $SourceDir "config") (Join-Path $StageDir "config") -Recurse -Force
    Copy-Item (Join-Path $SourceDir "data") (Join-Path $StageDir "data") -Recurse -Force

    Clear-OutputIfExists $ZipFile "compose package"
    Push-Location $StageDir
    try {
        Compress-Archive -Path @("docker-compose.yml", ".env", "config", "data") -DestinationPath $ZipFile -Force
    }
    finally {
        Pop-Location
    }
    Remove-IfExists $StageDir

    Write-Host "  Created compose package: $ZipFile" -ForegroundColor Green
}

# -------------------------------------------------------------------
# Main
# -------------------------------------------------------------------
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Vibration-Edge M590D Package Builder" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

Assert-Exists $SourceDir "Source directory"
Assert-Exists (Join-Path $SourceDir "docker-compose.yaml") "docker-compose.yaml"
Assert-Exists (Join-Path $SourceDir ".env") ".env"
Assert-Exists (Join-Path $ProjectRoot "Dockerfile") "Project Dockerfile"
Assert-Exists (Join-Path $ProjectRoot "requirements.txt") "requirements.txt"
Assert-Exists (Join-Path $ProjectRoot "src") "src/ directory"

New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null

if ($Force) {
    Write-Host "  -Force specified; existing outputs will be replaced." -ForegroundColor DarkGray
}

Write-Host "Cleaning previous outputs..." -ForegroundColor Cyan
Clear-OutputIfExists $TarFile "image tar"
Clear-OutputIfExists $ZipFile "compose package"
Clear-OutputIfExists $StageDir "staging directory"

Assert-DockerReady

# -------------------------------------------------------------------
# [2/4] Build vibration-edge image
# -------------------------------------------------------------------
Write-Host "[2/4] Building vibration-edge image ($FullTag)..." -ForegroundColor Cyan
docker build -t $FullTag $ProjectRoot
if ($LASTEXITCODE -ne 0) {
    throw "docker build failed with exit code $LASTEXITCODE"
}
Write-Host "  Built image: $FullTag" -ForegroundColor Green

# -------------------------------------------------------------------
# [3/4] Save image to tar
# -------------------------------------------------------------------
Write-Host "[3/4] Saving image to tar..." -ForegroundColor Cyan
docker save -o $TarFile $FullTag
if ($LASTEXITCODE -ne 0) {
    throw "docker save failed with exit code $LASTEXITCODE"
}
$TarSizeMb = [math]::Round((Get-Item $TarFile).Length / 1MB, 2)
Write-Host "  Saved image: $TarFile ($TarSizeMb MB)" -ForegroundColor Green

New-ComposePackage

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Build Complete" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Image tar  : $TarFile ($TarSizeMb MB)" -ForegroundColor White
Write-Host "  Compose zip: $ZipFile" -ForegroundColor White
Write-Host ""
Write-Host "Deploy on M590D (Smart Engineer -> Plugin Development -> Docker Compose):" -ForegroundColor Cyan
Write-Host "  1. Upload $ZipFile as the compose package" -ForegroundColor White
Write-Host "  2. Upload $TarFile as the image file" -ForegroundColor White
Write-Host "  3. Project name: vibration-edge" -ForegroundColor White
Write-Host "  4. Verify: curl http://<m590d-ip>:9001/health" -ForegroundColor White
Write-Host ""
Write-Host "NOTE: MQTT_BROKER=172.17.0.1 (宿主机 docker0 网桥)." -ForegroundColor DarkGray
Write-Host "      如果 EAE Broker 在其他地址，修改 .env 后重新运行本脚本。" -ForegroundColor DarkGray
Write-Host ""
