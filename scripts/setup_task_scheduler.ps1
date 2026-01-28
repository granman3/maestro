# Personal Assistant - Windows Task Scheduler Setup Script
#
# This script sets up a scheduled task for the morning brief on Windows.
# Run this script in PowerShell (as Administrator) to configure automatic daily execution at 7:00 AM.
#
# Usage:
#   Right-click PowerShell -> Run as Administrator
#   .\scripts\setup_task_scheduler.ps1

param(
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

# Get paths
$ScriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectPath = Split-Path -Parent $ScriptPath
$TaskName = "ProjectPersonal Assistant_MorningBrief"

Write-Host "=============================================="
Write-Host "Personal Assistant - Task Scheduler Setup"
Write-Host "=============================================="
Write-Host ""
Write-Host "Project Directory: $ProjectPath"
Write-Host ""

# Check for admin rights
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    Write-Host "Warning: This script should be run as Administrator for best results." -ForegroundColor Yellow
    Write-Host "The task will run as the current user." -ForegroundColor Yellow
    Write-Host ""
}

# Uninstall if requested
if ($Uninstall) {
    Write-Host "Removing existing task..."
    
    $existingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($existingTask) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Task '$TaskName' has been removed." -ForegroundColor Green
    } else {
        Write-Host "Task '$TaskName' not found." -ForegroundColor Yellow
    }
    
    exit 0
}

# Find Python
$pythonPath = $null
$pythonPaths = @(
    "python",
    "python3",
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "C:\Python311\python.exe",
    "C:\Python312\python.exe"
)

foreach ($path in $pythonPaths) {
    try {
        $version = & $path --version 2>&1
        if ($version -match "Python 3") {
            $pythonPath = $path
            if ($pythonPath -eq "python" -or $pythonPath -eq "python3") {
                $pythonPath = (Get-Command $path).Source
            }
            break
        }
    } catch {
        continue
    }
}

if (-not $pythonPath) {
    Write-Host "Error: Python 3 not found. Please install Python 3.11+" -ForegroundColor Red
    exit 1
}

Write-Host "Python Path: $pythonPath"
Write-Host ""

# Check for existing task
$existingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue

if ($existingTask) {
    Write-Host "An existing task was found." -ForegroundColor Yellow
    $response = Read-Host "Do you want to replace it? (y/n)"
    
    if ($response -notmatch "^[Yy]$") {
        Write-Host "Cancelled. No changes made."
        exit 0
    }
    
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

# Create the action
$actionArgs = "-c `"cd '$ProjectPath'; & '$pythonPath' -m src.main`""
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden $actionArgs" `
    -WorkingDirectory $ProjectPath

# Create the trigger (7:00 AM daily)
$trigger = New-ScheduledTaskTrigger -Daily -At 7:00AM

# Create the principal (run whether logged in or not, if admin)
if ($isAdmin) {
    $principal = New-ScheduledTaskPrincipal `
        -UserId $env:USERNAME `
        -LogonType S4U `
        -RunLevel Limited
} else {
    $principal = New-ScheduledTaskPrincipal `
        -UserId $env:USERNAME `
        -LogonType Interactive `
        -RunLevel Limited
}

# Create settings
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

# Register the task
try {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $action `
        -Trigger $trigger `
        -Principal $principal `
        -Settings $settings `
        -Description "Personal Assistant Morning Brief - Runs daily at 7:00 AM"
    
    Write-Host ""
    Write-Host "Task created successfully!" -ForegroundColor Green
    Write-Host ""
    Write-Host "The morning brief will run at 7:00 AM every day."
    Write-Host ""
    Write-Host "To manage this task:"
    Write-Host "  - Open Task Scheduler (taskschd.msc)"
    Write-Host "  - Look for '$TaskName'"
    Write-Host ""
    Write-Host "To run manually: schtasks /run /tn '$TaskName'"
    Write-Host "To remove: .\setup_task_scheduler.ps1 -Uninstall"
    Write-Host ""
    
} catch {
    Write-Host "Error creating task: $_" -ForegroundColor Red
    exit 1
}

# Create log directory
$logPath = Join-Path $ProjectPath "data"
if (-not (Test-Path $logPath)) {
    New-Item -ItemType Directory -Path $logPath -Force | Out-Null
}

Write-Host "=============================================="
Write-Host "Setup complete!" -ForegroundColor Green

