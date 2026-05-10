$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$python = if (Test-Path $venvPython) { $venvPython } else { "python" }

Push-Location $projectRoot
try {
    & $python -m pip install -r requirements.txt
    & $python -m PyInstaller `
        -y `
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
}
finally {
    Pop-Location
}
