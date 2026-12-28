param(
  [Parameter(Mandatory,Position=0)][ValidateSet('audit','clean','archive')][string]$Action,
  [Parameter(Mandatory,Position=1)][string]$Project,
  [Parameter(ValueFromRemainingArguments=$true)][string[]]$Options
)
$ErrorActionPreference='Stop'
$python=$env:HIKO_PYTHON
if (!$python) {
  $python=(Get-Command py -ErrorAction SilentlyContinue).Source
  if (!$python -and $env:ProgramFiles) {
    $python=Get-ChildItem -Path "$env:ProgramFiles\Blender Foundation\Blender *\*\python\bin\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
  }
  if (!$python) { $python='python' }
}
& $python -B "$PSScriptRoot/herramientas/studio.py" $Action $Project @Options
if ($LASTEXITCODE) { throw "Studio terminó con código $LASTEXITCODE" }
