param([string[]]$Pages = @('table.jsp'))
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot
$tomcatRoot = if ($env:TOMCAT_ROOT) { $env:TOMCAT_ROOT } else { 'C:\Program Files\Apache Software Foundation\Tomcat 8.5' }
$dependencyRoot = Join-Path (Split-Path $projectRoot) 'Tomcat_webapps_app\wormexp\WEB-INF\lib'
$libRoot = Join-Path $projectRoot 'lib'
foreach ($artifact in @('ant','ant-launcher')) {
    $filename = "$artifact-1.10.15.jar"
    $destination = Join-Path $libRoot $filename
    if (!(Test-Path -LiteralPath $destination)) {
        Invoke-WebRequest -Uri "https://repo.maven.apache.org/maven2/org/apache/ant/$artifact/1.10.15/$filename" -OutFile $destination
    }
}
$webLib = Join-Path $projectRoot 'webapp\WEB-INF\lib'
New-Item -ItemType Directory -Force -Path $webLib | Out-Null
foreach ($filename in @('struts.jar','javax.servlet.jsp.jstl.jar','jstl-impl.jar')) {
    Copy-Item -LiteralPath (Join-Path $dependencyRoot $filename) -Destination (Join-Path $webLib $filename)
}
$classpath = "$libRoot\*;$tomcatRoot\lib\*;$tomcatRoot\bin\tomcat-juli.jar;$projectRoot\build\classes;$webLib\*"
& java -cp $classpath org.apache.jasper.JspC -die1 -uriroot "$projectRoot\webapp" -d "$projectRoot\build\jsp" $Pages
if ($LASTEXITCODE -ne 0) { throw 'JSP translation failed.' }
$generatedSources = @($Pages | ForEach-Object { Join-Path "$projectRoot\build\jsp\org\apache\jsp" ($_.Replace('-','_002d').Replace('.jsp','_jsp.java')) })
& javac --release 11 -encoding UTF-8 -cp $classpath -d "$projectRoot\build\jsp" $generatedSources
if ($LASTEXITCODE -ne 0) { throw 'JSP compilation failed.' }
foreach ($config in @('web.xml','struts-config.xml')) {
    [xml]$document = Get-Content -LiteralPath (Join-Path $projectRoot "webapp\WEB-INF\$config") -Raw
    if ($document.DocumentElement -eq $null) { throw "Invalid configuration: $config" }
}
