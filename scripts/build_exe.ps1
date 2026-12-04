<#
.SYNOPSIS
    Build the Windows executable with the populated database included.

.DESCRIPTION
    Steps (the script stops at the first error):
      a) check that it runs from the project root
      b) run the tests
      c) finalize the database (checkpoint, integrity check, VACUUM)
      d) delete the test folder $HOME\.financial_platform (user copy of the database)
      e) build with app.spec  (or, with -Smoke, build and run scripts/db_smoke.py twice)
      f) print path and size of what was produced in dist\

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
    powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1 -Smoke
#>
param(
    [switch]$Smoke  # build the small test executable instead of the real application
)

$ErrorActionPreference = "Stop"

function Write-Step([string]$Text) {
    Write-Host ""
    Write-Host "==> $Text" -ForegroundColor Cyan
}

function Stop-Build([string]$Text) {
    Write-Host "BUILD STOPPED: $Text" -ForegroundColor Red
    exit 1
}

function Invoke-Native([string]$Description, [string]$Exe, [string[]]$Arguments) {
    # Run an external program and stop if its exit code is not 0.
    # ErrorActionPreference is relaxed so that normal stderr output (pytest, PyInstaller
    # logs) is not treated as a PowerShell error.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $Exe @Arguments
    $code = $LASTEXITCODE
    $ErrorActionPreference = $previous
    if ($code -ne 0) { Stop-Build "$Description failed (exit code $code)" }
}

# a) project root ---------------------------------------------------------------
Write-Step "a) Checking the current folder is the project root"
foreach ($required in @("manage.py", "src\data", "tests", "seed")) {
    if (-not (Test-Path $required)) {
        Stop-Build "'$required' not found in $(Get-Location). Run the script from the project root."
    }
}
Write-Host "OK: $(Get-Location)"

# b) tests ----------------------------------------------------------------------
Write-Step "b) Running the tests"
Invoke-Native "Tests" "python" @("-m", "pytest", "tests", "-q")

# c) database -------------------------------------------------------------------
Write-Step "c) Finalizing the database (checkpoint, integrity check, VACUUM)"
Invoke-Native "Database finalize" "python" @("manage.py", "finalize")

# d) user copy of the database --------------------------------------------------
$userFolder = Join-Path $HOME ".financial_platform"
Write-Step "d) Removing the test folder $userFolder"
if (Test-Path $userFolder) {
    Get-ChildItem $userFolder -Recurse -File | ForEach-Object { Write-Host "deleting $($_.FullName)" }
    Remove-Item $userFolder -Recurse -Force -Confirm:$false
} else {
    Write-Host "nothing to delete"
}

# e) build ----------------------------------------------------------------------
if ($Smoke) {
    Write-Step "e) Building the TEST executable from scripts\db_smoke.py"
    Invoke-Native "PyInstaller (smoke)" "python" @("-m", "PyInstaller", "--noconfirm", "--onefile",
        "--add-data", "data/platform.db;data", "--add-data", "seed;seed", "scripts/db_smoke.py")
    $exe = Join-Path "dist" "db_smoke.exe"
    Write-Step "e) First run: the database must be copied to $userFolder"
    Invoke-Native "First run of db_smoke.exe" $exe @()
    Write-Step "e) Second run: the copied database must be reused"
    Invoke-Native "Second run of db_smoke.exe" $exe @()
} else {
    Write-Step "e) Building the application with app.spec"
    if (-not (Test-Path "app.spec")) { Stop-Build "app.spec not found." }
    # a real spec has an Analysis(...) call outside comments
    $code = Get-Content "app.spec" | Where-Object { $_ -notmatch '^\s*#' }
    if (-not ($code -match 'Analysis\s*\(')) {
        Stop-Build ("app.spec is still a placeholder (only comments, no Analysis(...)). " +
            "Complete it first; meanwhile you can test the pipeline with -Smoke.")
    }
    Invoke-Native "PyInstaller (app.spec)" "python" @("-m", "PyInstaller", "--noconfirm", "app.spec")
}

# f) result ---------------------------------------------------------------------
Write-Step "f) Produced in dist\"
if (-not (Test-Path "dist")) { Stop-Build "dist\ folder not found." }
Get-ChildItem "dist" | ForEach-Object {
    $bytes = if ($_.PSIsContainer) {
        (Get-ChildItem $_.FullName -Recurse -File | Measure-Object Length -Sum).Sum
    } else { $_.Length }
    Write-Host ("{0}  {1:N1} MB" -f $_.FullName, ($bytes / 1MB))
}
Write-Host ""
Write-Host "BUILD COMPLETED" -ForegroundColor Green
