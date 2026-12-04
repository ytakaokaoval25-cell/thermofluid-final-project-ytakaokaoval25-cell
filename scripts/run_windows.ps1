# Long high-Ra run on the Windows PC (Ra = 1e9, 512x256). See docs/long_runs.md.
# Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\run_windows.ps1
# Stopped or rebooted? Run the same command again: it continues from the last checkpoint.
# (ASCII only: Windows PowerShell 5 garbles UTF-8 comments.)
$env:JULIA_NUM_THREADS = "4"
$env:HC_OUTPUT = "output/windows"
$env:HC_NAME = "ra1e9_512x256"
$env:HC_RA = "1e9"
$env:HC_NX = "512"
$env:HC_NZ = "256"
$env:HC_RIDGE_HEIGHT = "0"
$env:HC_STOP_TIME = "7900"
$env:HC_SAVE_INTERVAL = "20"
$env:HC_DIFFUSIVE_CFL = "0.2"
$env:HC_CHECKPOINT = "20"
New-Item -ItemType Directory -Force output/windows | Out-Null
julia +1.10 --project=. scripts/run_horizontal_convection.jl 2>&1 | Tee-Object -Append -FilePath output/windows/ra1e9_512x256.log
