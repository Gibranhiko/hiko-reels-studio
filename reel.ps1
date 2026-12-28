param(
  [ValidateSet('perfil','auditar','costos','proxy','muestras','transcripcion','subtitulos','build','nuevo','test','check','render','clean','tts','fal-submit','fal-poll')][string]$Accion='check',
  [string]$Proyecto='mi-historia',
  [string]$Escena='',
  [ValidatePattern('^[a-z0-9][a-z0-9-]*$')][string]$Perfil='presentador',
  [string]$Archivo='',
  [string]$Srt='',
  [switch]$Approve
)
$ErrorActionPreference='Stop'
$reelsRoot=$PSScriptRoot
if ($Proyecto -notmatch '^[a-z0-9][a-z0-9-]*$') { throw 'Nombre de proyecto inválido' }
if ($Accion -in @('perfil','auditar','costos','proxy','muestras','transcripcion','subtitulos')) {
  $projectPath=Join-Path $reelsRoot "proyectos/$Proyecto"
  $opts=@('run','--rm','--network','none','-e','PYTHONDONTWRITEBYTECODE=1','--mount',"type=bind,source=$reelsRoot/herramientas,target=/reels/herramientas,readonly",'--mount',"type=bind,source=$reelsRoot/perfiles,target=/reels/perfiles,readonly")
  if ($Accion -ne 'perfil') {
    if (!(Test-Path -LiteralPath $projectPath -PathType Container)) { throw 'Falta el proyecto' }
    $opts+=@('--mount',"type=bind,source=$projectPath,target=/proyecto")
  }
  $opts+=@('--entrypoint','python','hiko-reels-studio:local','/reels/herramientas/estudio.py',$Accion,'/proyecto','--perfil',$Perfil)
  if ($Archivo) { $opts+=@('--archivo',$Archivo.Replace('\','/')) }
  if ($Srt) { $opts+=@('--srt',$Srt.Replace('\','/')) }
  & docker @opts
} elseif ($Accion -eq 'build') {
  docker build -t hiko-reels-studio:local $reelsRoot
} elseif ($Accion -eq 'nuevo') {
  $projectPath=Join-Path $reelsRoot "proyectos/$Proyecto"
  if (Test-Path -LiteralPath $projectPath) { throw 'El proyecto ya existe; no se sobrescribió' }
  foreach ($folder in @('guion','imagenes','audio','video-ia','portada','registros')) {
    New-Item -ItemType Directory -Path (Join-Path $projectPath $folder) -Force | Out-Null
  }
  Copy-Item -LiteralPath (Join-Path $reelsRoot 'plantillas/proyecto.json') -Destination (Join-Path $projectPath 'proyecto.json')
  Copy-Item -LiteralPath (Join-Path $reelsRoot 'plantillas/direccion.json') -Destination (Join-Path $projectPath 'guion/direccion.json')
  Write-Output "Proyecto creado: $projectPath"
  return
} elseif ($Accion -eq 'test') {
  docker run --rm --network none --mount "type=bind,source=$reelsRoot,target=/reels" --entrypoint python hiko-reels-studio:local -m unittest discover -s /reels/herramientas -p 'test*.py'
} else {
  $dockerArgs=@('run','--rm','--mount',"type=bind,source=$reelsRoot/herramientas,target=/reels/herramientas,readonly",'--mount',"type=bind,source=$reelsRoot/biblioteca,target=/reels/biblioteca,readonly",'--mount',"type=bind,source=$reelsRoot/proyectos/$Proyecto,target=/reels/proyectos/$Proyecto",'-e','PYTHONDONTWRITEBYTECODE=1','-e','PYTHONUNBUFFERED=1')
  if ($Accion -in @('tts','fal-submit','fal-poll')) {
    $envPath=if($env:HIKO_ENV_FILE){$env:HIKO_ENV_FILE}else{Join-Path $reelsRoot '.env'}
    if ($env:HIKO_ENV_FILE -and !(Test-Path -LiteralPath $envPath -PathType Leaf)) { throw 'HIKO_ENV_FILE no existe' }
    if (Test-Path -LiteralPath $envPath) { $dockerArgs+=@('--env-file',$envPath) }
    foreach ($keyName in @('ELEVENLABS_API_KEY','FAL_KEY')) {
      if ([Environment]::GetEnvironmentVariable($keyName)) { $dockerArgs+=@('-e',$keyName) }
    }
  } else { $dockerArgs+=@('--network','none') }
  $dockerArgs+=@('hiko-reels-studio:local',$Accion,"/reels/proyectos/$Proyecto/proyecto.json")
  if ($Escena) { $dockerArgs+=@('--scene',$Escena) }
  if ($Approve) { $dockerArgs+='--approve' }
  & docker @dockerArgs
}
if ($LASTEXITCODE -ne 0) { throw "El proceso terminó con código $LASTEXITCODE" }
