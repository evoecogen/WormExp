$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot
$releaseRoot = Join-Path $projectRoot 'build\release'
$webOverlay = Join-Path $releaseRoot 'webapp-overlay'
$webInf = Join-Path $webOverlay 'WEB-INF'
$backend = Join-Path $releaseRoot 'backend'
$pythonRelease = Join-Path $releaseRoot 'pcoa'
function Copy-ReleaseTree([string]$sourceDirectory, [string]$destinationDirectory) {
    New-Item -ItemType Directory -Force -Path $destinationDirectory | Out-Null
    foreach ($item in Get-ChildItem -LiteralPath $sourceDirectory) {
        $target = Join-Path $destinationDirectory $item.Name
        if ($item.PSIsContainer) { Copy-ReleaseTree $item.FullName $target }
        else { Copy-Item -LiteralPath $item.FullName -Destination $target -Force }
    }
}
New-Item -ItemType Directory -Force -Path $webInf,"$webInf\lib","$webInf\classes",$backend | Out-Null
New-Item -ItemType Directory -Force -Path $pythonRelease | Out-Null
foreach ($module in @('pcoa_core.py','pcoa_service.py')) {
    Copy-Item -LiteralPath (Join-Path "$projectRoot\pcoa" $module) -Destination (Join-Path $pythonRelease $module) -Force
}
foreach ($name in @('applicationContext.xml','datasets\.keep','struts-config_1_2.dtd','tiles-defs.xml','validation.xml','validator-rules.xml','tags\test.tag','tmp\.keep')) {
    $requiredPath = Join-Path $projectRoot ('webapp\WEB-INF\' + $name)
    if (!(Test-Path -LiteralPath $requiredPath -PathType Leaf)) {
        throw "Missing required Tomcat startup file: $requiredPath"
    }
}
Get-ChildItem -LiteralPath "$projectRoot\webapp" -File | Copy-Item -Destination $webOverlay
foreach ($directory in @('assets','js')) {
    $source = Join-Path "$projectRoot\webapp" $directory
    if (Test-Path -LiteralPath $source) { Copy-ReleaseTree $source (Join-Path $webOverlay $directory) }
}
foreach ($item in Get-ChildItem -LiteralPath "$projectRoot\webapp\WEB-INF" | Where-Object Name -NE 'lib') {
    $target = Join-Path $webInf $item.Name
    if ($item.PSIsContainer) { Copy-ReleaseTree $item.FullName $target }
    else { Copy-Item -LiteralPath $item.FullName -Destination $target -Force }
}
foreach ($package in @('com\demo','com\AMD')) {
    $destination = Join-Path "$webInf\classes" $package
    Copy-ReleaseTree (Join-Path "$projectRoot\build\classes" $package) $destination
}
Copy-Item -LiteralPath "$projectRoot\build\wormexp-backend.jar" -Destination "$webInf\lib\test.jar"
Copy-Item -LiteralPath "$projectRoot\build\wormexp-backend.jar" -Destination "$backend\test.jar"
Copy-Item -LiteralPath "$projectRoot\dat.properties" -Destination $backend
Copy-ReleaseTree "$projectRoot\data" "$backend\data"
Get-ChildItem -LiteralPath $releaseRoot -Recurse -File | ForEach-Object {
    $hash = Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256
    [pscustomobject]@{Path=$_.FullName;SHA256=$hash.Hash}
} | Export-Csv -LiteralPath "$projectRoot\build\release-manifest.csv" -NoTypeInformation -Encoding UTF8
Write-Output "Prepared release overlay: $releaseRoot"
