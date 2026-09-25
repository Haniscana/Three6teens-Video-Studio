Write-Host "Setting up John Video Pipeline..." -ForegroundColor Green

$directories = @(
    "assets/backgrounds",
    "assets/thumbnails",
    "outputs",
    "temp"
)

foreach ($dir in $directories) {
    if (!(Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}

Write-Host "Project structure created!" -ForegroundColor Green
Write-Host "Now run: pip install -e ." -ForegroundColor Yellow
Write-Host "Then use: john-video --topic 'First Antenatal Clinic Importance'" -ForegroundColor Cyan