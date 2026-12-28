<#
.SYNOPSIS
    Lanzador PowerShell para Agent Toolkit Installer (ATI).
.DESCRIPTION
    Facilita la configuración inicial para usuarios noveles en Windows.
    Sin argumentos abre el asistente interactivo guiado (`ati wizard`).
    Con argumentos los reenvía directamente a `python -m ati`.
.EXAMPLE
    .\scripts\ati.ps1
    .\scripts\ati.ps1 detect
    .\scripts\ati.ps1 install --profile starter --dry-run
#>
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$AtiArgs = @()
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

    $HasArgs = ($null -ne $AtiArgs) -and (@($AtiArgs).Count -gt 0)
    if ($PythonExe -eq 'py') {
        if (-not $HasArgs) {
            & py -3 -m ati web
        } else {
            & py -3 -m ati @AtiArgs
        }
    } else {
        if (-not $HasArgs) {
            & python -m ati web
        } else {
            & python -m ati @AtiArgs
        }
    }
    exit $LASTEXITCODE
}
finally {
    $env:PYTHONPATH = $PrevPythonPath
}
