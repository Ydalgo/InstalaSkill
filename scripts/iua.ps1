<#
.SYNOPSIS
    Lanzador PowerShell para iua (InstalaSkill).
.DESCRIPTION
    Sin argumentos abre la interfaz web autoalojada local (127.0.0.1:8765).
    Con argumentos ejecuta la CLI orientada a vibecoding.
.EXAMPLE
    .\scripts\iua.ps1
    .\scripts\iua.ps1 detect
    .\scripts\iua.ps1 sync
    .\scripts\iua.ps1 install --profile starter --dry-run
#>
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$IuaArgs = @()
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot

function Find-PythonExecutable {
    foreach ($candidate in @('python', 'py')) {
        $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($null -ne $cmd) {
            return $candidate
        }
    }
    return $null
}

$PythonExe = Find-PythonExecutable
if ($null -eq $PythonExe) {
    Write-Error 'No se encontró Python 3.10+ en PATH. Instálalo desde https://www.python.org/downloads/ y vuelve a intentarlo.'
    exit 1
}

$PrevPythonPath = $env:PYTHONPATH
try {
    if ([string]::IsNullOrWhiteSpace($PrevPythonPath)) {
        $env:PYTHONPATH = $RepoRoot
    } else {
        $env:PYTHONPATH = "$RepoRoot$([System.IO.Path]::PathSeparator)$PrevPythonPath"
    }

    $HasArgs = ($null -ne $IuaArgs) -and (@($IuaArgs).Count -gt 0)
    if ($PythonExe -eq 'py') {
        if (-not $HasArgs) {
            & py -3 -m ati web
        } else {
            & py -3 -m ati @IuaArgs
        }
    } else {
        if (-not $HasArgs) {
            & python -m ati web
        } else {
            & python -m ati @IuaArgs
        }
    }
    exit $LASTEXITCODE
}
finally {
    $env:PYTHONPATH = $PrevPythonPath
}
