$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m PyInstaller --noconfirm --windowed --onedir --name FileOrder --icon app.ico --add-data "assets:assets" --hidden-import PySide6.QtSvg main.py
if ($LASTEXITCODE) { throw "Build failed" }
Copy-Item LICENSE,licenses -Destination dist/FileOrder -Recurse -Force
Compress-Archive -Path dist/FileOrder -DestinationPath dist/FileOrder-Windows-x64.zip -Force
