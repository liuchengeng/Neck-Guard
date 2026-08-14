[CmdletBinding()]
param(
    [switch]$SkipDesktopPublish
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$python = if (Test-Path $venvPython) { $venvPython } else { "python" }
$pyInstallerWorkPath = Join-Path ([Environment]::GetFolderPath("LocalApplicationData")) "NeckGuard\build"

function Assert-DesktopChild {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$DesktopPath
    )

    $fullPath = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    $fullDesktop = [System.IO.Path]::GetFullPath($DesktopPath).TrimEnd('\')
    if ([System.IO.Path]::GetDirectoryName($fullPath) -ne $fullDesktop) {
        throw "Refusing to publish outside a direct child of the desktop: $fullPath"
    }
}

function Get-CleanGitRevision {
    param(
        [string]$ExpectedRevision
    )

    $gitStatus = & git -C $projectRoot status --porcelain
    if ($LASTEXITCODE -ne 0) {
        throw "Unable to inspect Git status before desktop publication."
    }
    if ($gitStatus) {
        throw "Commit or discard project changes before publishing a desktop version."
    }

    $currentRevision = (& git -C $projectRoot rev-parse --short HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $currentRevision) {
        throw "Unable to resolve the Git revision for desktop publication."
    }
    if ($ExpectedRevision -and $currentRevision -ne $ExpectedRevision) {
        throw "Git HEAD changed during packaging. Rebuild before publishing."
    }
    return $currentRevision
}

function Publish-DesktopBuild {
    param(
        [Parameter(Mandatory = $true)][string]$SourceDirectory,
        [Parameter(Mandatory = $true)][string]$Revision
    )

    $desktopPath = [Environment]::GetFolderPath("Desktop")
    $publishDirectory = Join-Path $desktopPath "NeckGuard"
    $stagingDirectory = Join-Path $desktopPath "NeckGuard.publish-$([Guid]::NewGuid().ToString('N'))"
    $backupDirectory = Join-Path $desktopPath "NeckGuard.previous-$([Guid]::NewGuid().ToString('N'))"
    $shortcutPath = Join-Path $desktopPath "NeckGuard.lnk"
    $shortcutBackupPath = Join-Path $desktopPath "NeckGuard.shortcut-$([Guid]::NewGuid().ToString('N')).lnk"

    Assert-DesktopChild -Path $publishDirectory -DesktopPath $desktopPath
    Assert-DesktopChild -Path $stagingDirectory -DesktopPath $desktopPath
    Assert-DesktopChild -Path $backupDirectory -DesktopPath $desktopPath
    Assert-DesktopChild -Path $shortcutBackupPath -DesktopPath $desktopPath

    if ((Test-Path -LiteralPath $publishDirectory) -and
        -not (Test-Path -LiteralPath (Join-Path $publishDirectory "release.txt"))) {
        throw "Desktop\NeckGuard already exists but is not a managed NeckGuard release. Move it before publishing."
    }

    $runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    $startupCommand = Get-ItemPropertyValue -Path $runKey -Name "NeckGuard" -ErrorAction SilentlyContinue
    $shortcutExisted = Test-Path -LiteralPath $shortcutPath
    $backupCreated = $false
    $publishedDirectoryCreated = $false
    $startedProcess = $null
    try {
        Copy-Item -LiteralPath $SourceDirectory -Destination $stagingDirectory -Recurse
        $stagedExecutable = Join-Path $stagingDirectory "NeckGuard.exe"
        if (-not (Test-Path -LiteralPath $stagedExecutable)) {
            throw "Packaged executable was not found at $stagedExecutable"
        }

        $releaseInfo = @(
            "revision=$Revision"
            "published_utc=$([DateTime]::UtcNow.ToString('o'))"
        )
        Set-Content -LiteralPath (Join-Path $stagingDirectory "release.txt") -Value $releaseInfo -Encoding utf8

        if ($shortcutExisted) {
            Copy-Item -LiteralPath $shortcutPath -Destination $shortcutBackupPath
        }
        if (Test-Path -LiteralPath $publishDirectory) {
            Move-Item -LiteralPath $publishDirectory -Destination $backupDirectory
            $backupCreated = $true
        }
        Move-Item -LiteralPath $stagingDirectory -Destination $publishDirectory
        $publishedDirectoryCreated = $true

        $desktopExecutable = Join-Path $publishDirectory "NeckGuard.exe"
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($shortcutPath)
        $shortcut.TargetPath = $desktopExecutable
        $shortcut.WorkingDirectory = $publishDirectory
        $shortcut.IconLocation = "$desktopExecutable,0"
        $shortcut.Save()

        $savedShortcut = $shell.CreateShortcut($shortcutPath)
        if ($savedShortcut.TargetPath -ne $desktopExecutable) {
            throw "Desktop shortcut does not target the published executable."
        }

        if ($null -ne $startupCommand) {
            $expectedStartupCommand = '"' + $desktopExecutable + '"'
            Set-ItemProperty -Path $runKey -Name "NeckGuard" -Value $expectedStartupCommand
            $savedStartupCommand = Get-ItemPropertyValue -Path $runKey -Name "NeckGuard"
            if ($savedStartupCommand -ne $expectedStartupCommand) {
                throw "Windows startup entry does not target the published executable."
            }
        }

        $startedProcess = Start-Process `
            -FilePath $desktopExecutable `
            -WorkingDirectory $publishDirectory `
            -PassThru
        Start-Sleep -Seconds 5
        $startedProcess.Refresh()
        if ($startedProcess.HasExited) {
            throw "Published executable exited during launch verification."
        }
        if ([System.IO.Path]::GetFullPath($startedProcess.Path) -ne [System.IO.Path]::GetFullPath($desktopExecutable)) {
            throw "Launch verification started an unexpected executable."
        }

    }
    catch {
        $publishFailure = $_.Exception.Message
        $rollbackErrors = New-Object System.Collections.Generic.List[string]

        try {
            if ($null -ne $startedProcess -and -not $startedProcess.HasExited) {
                Stop-Process -Id $startedProcess.Id -Force
                if (-not $startedProcess.WaitForExit(5000)) {
                    throw "Process $($startedProcess.Id) did not exit within five seconds."
                }
            }
        }
        catch {
            $rollbackErrors.Add("process: $($_.Exception.Message)")
        }

        try {
            if ($null -ne $startupCommand) {
                Set-ItemProperty -Path $runKey -Name "NeckGuard" -Value $startupCommand
            }
        }
        catch {
            $rollbackErrors.Add("startup entry: $($_.Exception.Message)")
        }

        try {
            if ($shortcutExisted) {
                if (-not (Test-Path -LiteralPath $shortcutBackupPath)) {
                    throw "Shortcut backup is missing at $shortcutBackupPath"
                }
                if (Test-Path -LiteralPath $shortcutPath) {
                    Remove-Item -LiteralPath $shortcutPath -Force
                }
                Move-Item -LiteralPath $shortcutBackupPath -Destination $shortcutPath
            }
            elseif (Test-Path -LiteralPath $shortcutPath) {
                Remove-Item -LiteralPath $shortcutPath -Force
            }
        }
        catch {
            $rollbackErrors.Add("shortcut: $($_.Exception.Message)")
        }

        try {
            if (Test-Path -LiteralPath $stagingDirectory) {
                Remove-Item -LiteralPath $stagingDirectory -Recurse -Force
            }
        }
        catch {
            $rollbackErrors.Add("staging directory: $($_.Exception.Message)")
        }

        try {
            if ($publishedDirectoryCreated -and (Test-Path -LiteralPath $publishDirectory)) {
                Remove-Item -LiteralPath $publishDirectory -Recurse -Force
            }
        }
        catch {
            $rollbackErrors.Add("new desktop package: $($_.Exception.Message)")
        }

        try {
            if ($backupCreated -and -not (Test-Path -LiteralPath $publishDirectory)) {
                Move-Item -LiteralPath $backupDirectory -Destination $publishDirectory
            }
        }
        catch {
            $rollbackErrors.Add("previous desktop package: $($_.Exception.Message)")
        }

        $retainedRecoveryPaths = @($backupDirectory, $shortcutBackupPath) |
            Where-Object { Test-Path -LiteralPath $_ }
        $failureMessage = "Desktop publication failed: $publishFailure"
        if ($rollbackErrors.Count -gt 0) {
            $failureMessage += " Rollback errors: $($rollbackErrors -join '; ')."
        }
        if ($retainedRecoveryPaths.Count -gt 0) {
            $failureMessage += " Retained recovery paths: $($retainedRecoveryPaths -join ', ')."
        }
        throw $failureMessage
    }

    if ($backupCreated -and (Test-Path -LiteralPath $backupDirectory)) {
        try {
            Remove-Item -LiteralPath $backupDirectory -Recurse -Force
        }
        catch {
            Write-Warning "Published successfully, but the previous package backup remains at $backupDirectory"
        }
    }
    if (Test-Path -LiteralPath $shortcutBackupPath) {
        try {
            Remove-Item -LiteralPath $shortcutBackupPath -Force
        }
        catch {
            Write-Warning "Published successfully, but the shortcut backup remains at $shortcutBackupPath"
        }
    }

    Write-Host "Published and started NeckGuard $Revision from $publishDirectory"
}

$revision = $null
if (-not $SkipDesktopPublish) {
    $revision = Get-CleanGitRevision
    $runningProcesses = Get-Process -Name "NeckGuard" -ErrorAction SilentlyContinue
    if ($runningProcesses) {
        throw "Close the running NeckGuard application before publishing a desktop version."
    }
}

Push-Location $projectRoot
try {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        throw "Dependency installation failed with exit code $LASTEXITCODE."
    }
    & $python -m PyInstaller `
        -y `
        --clean `
        --workpath "$pyInstallerWorkPath" `
        --noconsole `
        --onedir `
        --name NeckGuard `
        --hidden-import "mediapipe.tasks" `
        --hidden-import "mediapipe.tasks.python" `
        --collect-submodules "mediapipe.tasks" `
        --collect-binaries "mediapipe" `
        --collect-data "mediapipe" `
        --add-data "$projectRoot\utils\config\face_landmarker.task;models" `
        --add-data "$projectRoot\utils\config\pose_landmarker_lite.task;models" `
        app.py
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }

    if (-not $SkipDesktopPublish) {
        Get-CleanGitRevision -ExpectedRevision $revision | Out-Null
        Publish-DesktopBuild -SourceDirectory (Join-Path $projectRoot "dist\NeckGuard") -Revision $revision
    }
}
finally {
    Pop-Location
}
