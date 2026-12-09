[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string] $GameRoot,
    [string] $OutputDirectory,
    [string] $PythonExe,
    [string] $BaselineReport
)

$ErrorActionPreference = 'Stop'
if (-not $OutputDirectory) {
    $stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
    $outputName = 'run-' + $stamp + '-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    $OutputDirectory = Join-Path (Join-Path $env:LOCALAPPDATA 'TamersDeskRuntimeValidation') $outputName
}

$pythonArgs = @()
if (-not $PythonExe) {
    $buildPython = Join-Path $PSScriptRoot '.buildenvScriptspython.exe'
    if (Test-Path -LiteralPath $buildPython -PathType Leaf) {
        $PythonExe = $buildPython
    } elseif (Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue) {
        $PythonExe = 'py.exe'
        $pythonArgs += '-3'
    } else {
        $PythonExe = 'python.exe'
    }
}

$pythonArgs += @('-B', '-m', 'companion.runtime_validator', '--game-root', $GameRoot,
                 '--output-directory', $OutputDirectory)
if ($BaselineReport) { $pythonArgs += @('--baseline-report', $BaselineReport) }

Push-Location -LiteralPath $PSScriptRoot
try {
    & $PythonExe @pythonArgs
    if ($LASTEXITCODE -ne 0) { throw "Runtime validator exited with code $LASTEXITCODE." }
} finally {
    Pop-Location
}
