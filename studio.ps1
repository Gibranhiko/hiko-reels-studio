# Ejecutar desde cualquier carpeta. Los proyectos son locales al repositorio.
$ErrorActionPreference='Stop'
$python=$env:HIKO_PYTHON
if (!$python) {
  $venv=Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
  if (Test-Path -LiteralPath $venv) { $python=$venv }
  if (!$python) { $python=(Get-Command py -ErrorAction SilentlyContinue).Source }
  if (!$python -and $env:ProgramFiles) {
    $python=Get-ChildItem -Path "$env:ProgramFiles\Blender Foundation\Blender *\*\python\bin\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
  }
  if (!$python) { $python='python' }
}
$oldPath=$env:Path
$oldPythonPath=$env:PYTHONPATH
$oldModel=$env:STUDIO_WHISPER_MODEL
try {
  $local=Join-Path $PSScriptRoot '.local'
  $settings=Join-Path $PSScriptRoot 'studio.local.json'
  if (Test-Path -LiteralPath $settings) {
    $config=Get-Content -LiteralPath $settings -Raw | ConvertFrom-Json
    if ($config.runtime) { $local=$config.runtime }
    if ($config.python -and !$env:HIKO_PYTHON) { $python=$config.python }
    if ($config.tools) { $env:Path=$config.tools+[IO.Path]::PathSeparator+$env:Path }
  }
  if (Test-Path -LiteralPath "$local/tools") { $env:Path="$local/tools"+[IO.Path]::PathSeparator+$env:Path }
  if ($env:ProgramFiles -and !(Get-Command blender -ErrorAction SilentlyContinue)) {
    $blender=Get-ChildItem -Path "$env:ProgramFiles\Blender Foundation\Blender *\blender.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if ($blender) { $env:Path+=[IO.Path]::PathSeparator+$blender.DirectoryName }
  }
  if (Test-Path -LiteralPath "$local/packages") { $env:PYTHONPATH="$local/packages"+[IO.Path]::PathSeparator+$oldPythonPath }
  if (!$oldModel -and (Test-Path -LiteralPath "$local/models/tiny/model.bin")) { $env:STUDIO_WHISPER_MODEL="$local/models/tiny" }
  & $python -B -X utf8 "$PSScriptRoot/herramientas/cli.py" @args
  if ($LASTEXITCODE) { throw "Studio terminó con código $LASTEXITCODE" }
} finally {
  $env:Path=$oldPath
  $env:PYTHONPATH=$oldPythonPath
  $env:STUDIO_WHISPER_MODEL=$oldModel
}
