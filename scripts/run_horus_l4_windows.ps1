# GENERAL/HORUS L4 — exclusivo do GENERAL, somente dados sinteticos.
# Pode ser executado manualmente no Windows sem depender do GitHub Actions.
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$expected = Join-Path $repoRoot 'tests\test_horus_supertest_l4.py'
if (-not (Test-Path -LiteralPath $expected -PathType Leaf)) {
  throw 'NO-GO: arquivo de testes nao encontrado no repositório GENERAL'
}
if ($repoRoot -match '(?i)coordia') {
  throw 'NO-GO: diretorio de trabalho pertence ao CoorDIA'
}
if ($env:RUNNER_NAME -and $env:RUNNER_NAME -ne 'GENERAL-LAB-WINDOWS') {
  throw 'NO-GO: runner diferente do GENERAL-LAB-WINDOWS'
}
$env:PYTHONDONTWRITEBYTECODE='1'
$py = Get-Command py -ErrorAction SilentlyContinue
$python = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
  & py -3 -m unittest discover -s (Join-Path $repoRoot 'tests') -p 'test_horus_supertest_l4.py' -v
} elseif ($python) {
  & python -m unittest discover -s (Join-Path $repoRoot 'tests') -p 'test_horus_supertest_l4.py' -v
} else {
  throw 'NO-GO: Python nao encontrado; instalar Python 3'
}
if ($LASTEXITCODE -ne 0) { throw "NO-GO: testes falharam, codigo=$LASTEXITCODE" }
Write-Output 'PASS_LAB_WINDOWS: suite sintetica concluida; OPERATIONAL_GO=false'
