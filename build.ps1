$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m PyInstaller --noconfirm --windowed --onedir --name FrameFlow --icon app.ico --add-data "assets:assets" --hidden-import PySide6.QtSvg main.py
if ($LASTEXITCODE) { throw "Build failed" }
Copy-Item LICENSE,licenses -Destination dist/FrameFlow -Recurse -Force
Compress-Archive -Path dist/FrameFlow -DestinationPath dist/FrameFlow-Windows-x64.zip -Force
