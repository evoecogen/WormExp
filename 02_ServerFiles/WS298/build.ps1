param([switch]$Test)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$dependencyRoot = Join-Path (Split-Path $projectRoot) 'Tomcat_webapps_app\wormexp\WEB-INF\lib'
$libRoot = Join-Path $projectRoot 'lib'
$classesRoot = Join-Path $projectRoot 'build\classes'
$testClassesRoot = Join-Path $projectRoot 'build\test-classes'
if (Test-Path -LiteralPath $classesRoot) {
    $resolvedClasses = (Resolve-Path -LiteralPath $classesRoot).Path
    if (!$resolvedClasses.StartsWith($projectRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid build output path.' }
    Remove-Item -LiteralPath $resolvedClasses -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $libRoot,$classesRoot | Out-Null
$dependencies = @('struts.jar','commons-lang.jar','commons-beanutils.jar','commons-logging.jar','commons-email-1.1.jar','mail.jar','log4j-1.2.15.jar')
foreach ($name in $dependencies) {
    $destination = Join-Path $libRoot $name
    if (!(Test-Path -LiteralPath $destination)) { Copy-Item -LiteralPath (Join-Path $dependencyRoot $name) -Destination $destination }
}
$mathJar = Join-Path $libRoot 'commons-math3-3.6.1.jar'
if (!(Test-Path -LiteralPath $mathJar)) { Copy-Item -LiteralPath (Join-Path $projectRoot 'commons-math3-3.6.1.jar') -Destination $mathJar }
$servletJar = Join-Path $libRoot 'servlet-api.jar'
if (!(Test-Path -LiteralPath $servletJar)) {
    $tomcatRoot = if ($env:TOMCAT_ROOT) { $env:TOMCAT_ROOT } else { 'C:\Program Files\Apache Software Foundation\Tomcat 8.5' }
    Copy-Item -LiteralPath (Join-Path $tomcatRoot 'lib\servlet-api.jar') -Destination $servletJar
}
$sources = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'src') -Recurse -Filter '*.java' | Where-Object Name -NE 'pAdjustMethod$Pair.java' | ForEach-Object FullName)
& javac --release 11 -encoding UTF-8 -cp "$libRoot\*" -d $classesRoot $sources
if ($LASTEXITCODE -ne 0) { throw 'Java compilation failed.' }
$jarExecutable = Join-Path (Split-Path (Get-Command javac -ErrorAction Stop).Source) 'jar.exe'
if (!(Test-Path -LiteralPath $jarExecutable)) {
    $jdkRoot = if ($env:JAVA_HOME) { $env:JAVA_HOME } else { 'C:\Program Files\Java\jdk-17' }
    $jarExecutable = Join-Path $jdkRoot 'bin\jar.exe'
}
& $jarExecutable --create --file (Join-Path $projectRoot 'build\wormexp-backend.jar') -C $classesRoot com/dem
if ($LASTEXITCODE -ne 0) { throw 'JAR creation failed.' }
if ($Test) {
    New-Item -ItemType Directory -Force -Path $testClassesRoot | Out-Null
    $testSources = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'tests\java') -Recurse -Filter '*.java' | ForEach-Object FullName)
    & javac --release 11 -encoding UTF-8 -cp "$classesRoot;$libRoot\*" -d $testClassesRoot $testSources
    if ($LASTEXITCODE -ne 0) { throw 'Java test compilation failed.' }
    & java -ea -cp "$testClassesRoot;$classesRoot;$libRoot\*" com.dem.test.BackendRegressionTests $projectRoot
    if ($LASTEXITCODE -ne 0) { throw 'Backend regression tests failed.' }
    & java -ea -Xmx32m -cp "$testClassesRoot;$classesRoot;$libRoot\*" com.dem.test.ProxyRegressionTests
    if ($LASTEXITCODE -ne 0) { throw 'PCoA proxy streaming regression tests failed.' }
}
