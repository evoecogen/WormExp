param(
    [string]$LocalWebapp = 'C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp'
)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$overlay = (Resolve-Path -LiteralPath (Join-Path $project 'build\release\webapp-overlay')).Path
$live = (Resolve-Path -LiteralPath $LocalWebapp).Path
$stage = Join-Path $project ('build\share\WormExp_v3_WS298_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
$webapp = Join-Path $stage 'wormexp-webapp\wormexp'
$backend = Join-Path $stage 'enrichment-server'
$pcoa = Join-Path $stage 'pcoa-service'
$requiredWebInf = @(
    'applicationContext.xml',
    'datasets\.keep',
    'struts-config_1_2.dtd',
    'tiles-defs.xml',
    'validation.xml',
    'validator-rules.xml',
    'tags\test.tag',
    'tmp\.keep'
)
foreach ($name in $requiredWebInf) {
    $requiredPath = Join-Path $overlay ('WEB-INF\' + $name)
    if (!(Test-Path -LiteralPath $requiredPath -PathType Leaf)) {
        throw "Missing required Tomcat startup file: $requiredPath"
    }
}

function Copy-Tree([string]$source, [string]$destination) {
    New-Item -ItemType Directory -Force -Path $destination | Out-Null
    & robocopy $source $destination /E /NFL /NDL /NJH /NJS /NP
    if ($LASTEXITCODE -ge 8) { throw "Could not copy $source to $destination (robocopy exit $LASTEXITCODE)." }
}

New-Item -ItemType Directory -Force -Path $webapp,$backend,$pcoa | Out-Null
Copy-Tree $overlay $webapp
foreach ($name in @('css','img','logo','swf','themes','META-INF')) {
    $source = Join-Path $live $name
    if (Test-Path -LiteralPath $source -PathType Container) {
        Copy-Tree $source (Join-Path $webapp $name)
    }
}
foreach ($name in @('favicon.ico','logo.gif','ribbon-gray.png')) {
    $source = Join-Path $live $name
    if (Test-Path -LiteralPath $source -PathType Leaf) {
        Copy-Item -LiteralPath $source -Destination (Join-Path $webapp $name) -Force
    }
}

$libraries = Join-Path $webapp 'WEB-INF\lib'
New-Item -ItemType Directory -Force -Path $libraries | Out-Null
foreach ($jar in Get-ChildItem -LiteralPath (Join-Path $live 'WEB-INF\lib') -Filter '*.jar' -File) {
    if ($jar.Name -eq 'test.jar' -or $jar.Name -match '-sources\.jar$|-javadoc\.jar$') { continue }
    Copy-Item -LiteralPath $jar.FullName -Destination (Join-Path $libraries $jar.Name) -Force
}
Copy-Item -LiteralPath (Join-Path $project 'build\wormexp-backend.jar') -Destination (Join-Path $libraries 'test.jar') -Force
$classResources = Join-Path $webapp 'WEB-INF\classes'
foreach ($name in @('ApplicationResources.properties','log4j.properties','Wormfmt.properties')) {
    Copy-Item -LiteralPath (Join-Path $live ('WEB-INF\classes\' + $name)) -Destination (Join-Path $classResources $name) -Force
}
Copy-Item -LiteralPath (Join-Path $project 'c_elegans.WS298.geneIDs.txt') -Destination (Join-Path $webapp 'WEB-INF\data\c_elegans.WS298.geneIDs.txt') -Force
foreach ($file in @(
    (Join-Path $webapp 'WEB-INF\data\runtime-data-paths.txt'),
    (Join-Path $classResources 'com\demo\struts\actions\AmdAction.class'),
    (Join-Path $classResources 'com\demo\struts\actions\SendEmail.class')
)) {
    if (Test-Path -LiteralPath $file -PathType Leaf) { Remove-Item -LiteralPath $file -Force }
}

foreach ($name in @('dat.properties','all_genesets.ws298.txt','c_elegans.WS298.geneIDs.txt','references_ws298.txt','commons-math3-3.6.1.jar')) {
    Copy-Item -LiteralPath (Join-Path $project $name) -Destination (Join-Path $backend $name) -Force
}
Copy-Item -LiteralPath (Join-Path $project 'build\wormexp-backend.jar') -Destination (Join-Path $backend 'test.jar') -Force
Copy-Tree (Join-Path $project 'data') (Join-Path $backend 'data')
foreach ($name in @('pcoa_core.py','pcoa_service.py')) {
    Copy-Item -LiteralPath (Join-Path $project ('pcoa\' + $name)) -Destination (Join-Path $pcoa $name) -Force
}
Copy-Item -LiteralPath (Join-Path $project 'deployment\requirements.txt') -Destination (Join-Path $pcoa 'requirements.txt') -Force
Copy-Item -LiteralPath (Join-Path $project 'deployment\ADMIN_HANDOFF.md') -Destination (Join-Path $stage 'ADMIN_HANDOFF.md') -Force

$manifest = Get-ChildItem -LiteralPath $stage -Recurse -File | ForEach-Object {
    $stream = [System.IO.File]::OpenRead('\\?\' + $_.FullName)
    try {
        $algorithm = [System.Security.Cryptography.SHA256]::Create()
        try { $digest = [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '') }
        finally { $algorithm.Dispose() }
    } finally { $stream.Dispose() }
    [pscustomobject]@{
        Path = $_.FullName.Substring($stage.Length + 1).Replace('\','/')
        Bytes = $_.Length
        SHA256 = $digest
    }
}
$manifest | Export-Csv -LiteralPath (Join-Path $stage 'MANIFEST.csv') -NoTypeInformation -Encoding UTF8
Write-Output "Shareable release folder: $stage"
Write-Output "Files: $($manifest.Count)"
Write-Output "Bytes: $(($manifest | Measure-Object -Property Bytes -Sum).Sum)"
