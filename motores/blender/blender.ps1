param(
  [ValidateSet('prueba','render','ensamblar')][string]$Accion='prueba',
  [ValidatePattern('^[a-z0-9][a-z0-9-]*$')][string]$Proyecto='mi-historia',
  [ValidatePattern('^[a-zA-Z0-9_-]+$')][string]$Escena='demo',
  [switch]$GuardarOptix
)
$ErrorActionPreference='Stop'
$repoRoot=(Resolve-Path "$PSScriptRoot\..\..").Path
$base=Join-Path $repoRoot "proyectos\$Proyecto"
$frames=Join-Path $base "temporales\$Escena"
$exe=$env:BLENDER_EXE
if (!$exe) {
  $exe=Get-ChildItem "$env:ProgramFiles\Blender Foundation\Blender *\blender.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
  if (!$exe) { $exe='blender.exe' }
}
if ($Accion -ne "ensamblar" -and !(Test-Path -LiteralPath $exe)) { $exe=(Get-Command blender.exe).Source }
New-Item -Path $frames -ItemType Directory -Force | Out-Null
switch ($Accion) {
  'prueba' {
    $opts=@()
    if ($GuardarOptix) { $opts+='--guardar' }
    & $exe -b --python-exit-code 1 -P "$PSScriptRoot\prueba_gpu.py" -- $frames @opts
  }
  'render' {
    & $exe -b "$base\$Escena.blend" -o "$frames\####" -F PNG -a
  }
  'ensamblar' {
    New-Item -Path "$base\video-local" -ItemType Directory -Force | Out-Null
    docker run --rm --network none --mount "type=bind,source=$base,target=/p" --entrypoint ffmpeg hiko-reels-studio:local -v error -y -framerate 24 -i "/p/temporales/$Escena/%04d.png" -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart -an "/p/video-local/$Escena.mp4"
  }
}
if ($LASTEXITCODE -ne 0) { throw "Falló Blender/FFmpeg ($LASTEXITCODE)" }
