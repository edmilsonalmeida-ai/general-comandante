# LAB-only installation. Default is to inspect, not change the host.
[CmdletBinding()]
param(
    [ValidateSet('Inspect','Install','BeforeRestart','AfterRestart','EnableModels','SubmitModels','ApproveModels','Status','Uninstall')]
    [string] $Action = 'Inspect',
    [switch] $AllowApprovedModels,
    [ValidatePattern('^GENERAL-LOCAL-L4-[0-9]{3}$')]
    [string] $RequestId = 'GENERAL-LOCAL-L4-701',
    [ValidatePattern('^[a-f0-9]{64}$')]
    [string] $Digest
)
$ErrorActionPreference = 'Stop'
$taskName = 'General-LAB-P0-Worker-v1'
$profileRoot = Join-Path $env:LOCALAPPDATA 'GENERAL\general-eng-001'
$source = Split-Path -Parent $PSScriptRoot
$state = Join-Path $profileRoot 'worker-v1'
$workerCode = Join-Path $state 'program'
$db = Join-Path $state 'mailbox.sqlite3'
$baseline = Join-Path $state 'reboot-probe.json'
$expected = '06dae711aeb62d1cf50e164bf10e84f3a99619a80d1c1bfeea2d914d800d0da0'
$l4 = Join-Path $profileRoot 'general_supertest_l4_06dae71.py'
$python = (Get-Command python.exe -CommandType Application).Source
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
function BootStamp {
    (Get-CimInstance -ClassName Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString('o')
}
function P0([string] $Verb, [string[]] $Arguments = @()) {
    Push-Location -LiteralPath $workerCode
    try {
        $output = & $python -E -B -s -m general_executor.local_mailbox $db $Verb @Arguments
        if ($LASTEXITCODE -ne 0) { throw "general_mailbox_$Verb failed: $LASTEXITCODE" }
        $output
    } finally { Pop-Location }
}
function Assert-NoReparse([string] $Path) {
    if (((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw 'Unexpected junction or symlink in worker data.'
    }
}
function New-Request([string] $Id, [string] $Operation) {
    $temp = Join-Path $state "$Id-request.json"
    [ordered]@{id=$Id; origin='general'; operation=$Operation; scope='LAB'} |
        ConvertTo-Json -Compress | Set-Content -LiteralPath $temp -Encoding ASCII
    P0 -Verb 'submit' -Arguments @($temp) | Out-Null
    P0 -Verb 'status' -Arguments @($Id) | ConvertFrom-Json
}
if ($Action -eq 'Inspect') {
    $t = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    $hashOK = (Test-Path -LiteralPath $l4 -PathType Leaf) -and ((Get-FileHash -LiteralPath $l4 -Algorithm SHA256).Hash -ieq $expected)
    [ordered]@{action='inspect'; worker_task_present=($null -ne $t); verified_l4=$hashOK; boot=BootStamp} | ConvertTo-Json -Compress
    return
}
if ($Action -eq 'Install') {
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        throw 'Worker task already exists. Inspect it or uninstall it deliberately before reinstalling.'
    }
    Assert-NoReparse $profileRoot
    if (-not (Test-Path -LiteralPath $l4 -PathType Leaf) -or (Get-FileHash -LiteralPath $l4 -Algorithm SHA256).Hash -ine $expected) {
        throw 'The previously verified local L4 file is missing or does not match its pinned SHA-256.'
    }
    $stateExists = Test-Path -LiteralPath $state
    if ($stateExists) { Assert-NoReparse $state }
    else { New-Item -Path $state -ItemType Directory | Out-Null }
    # Protect the approval database from other local non-administrative users.
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $acl.SetOwner($identity.User)
    foreach ($sid in @($identity.User, [Security.Principal.SecurityIdentifier]'S-1-5-18', [Security.Principal.SecurityIdentifier]'S-1-5-32-544')) {
        $rule = New-Object Security.AccessControl.FileSystemAccessRule($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $state -AclObject $acl
    $dest = Join-Path $workerCode 'general_executor'
    New-Item -Path $dest -Force -ItemType Directory | Out-Null
    Assert-NoReparse $workerCode
    Assert-NoReparse $dest
    foreach ($module in @('shared_request.py','local_mailbox.py','windows_worker.py')) {
        $target = Join-Path $dest $module
        if (Test-Path -LiteralPath $target) { Assert-NoReparse $target }
        Copy-Item -LiteralPath (Join-Path $source "general_executor\$module") -Destination $target -Force
    }
    $arguments = '-E -B -s -m general_executor.windows_worker "' + $db + '"'
    if ($AllowApprovedModels) { $arguments += ' --allow-approved-models' }
    $taskAction = New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory $workerCode
    $taskTrigger = New-ScheduledTaskTrigger -AtLogOn -User $identity.Name
    $principal = New-ScheduledTaskPrincipal -UserId $identity.Name -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $taskName -Action $taskAction -Trigger $taskTrigger -Settings $settings -Principal $principal -Description 'General LAB: same Windows profile, local approval only.' | Out-Null
    Start-ScheduledTask -TaskName $taskName
    [ordered]@{action='installed'; models_enabled=[bool]$AllowApprovedModels; autostart='at_logon_same_windows_user'; boot=BootStamp} | ConvertTo-Json -Compress
    return
}
if ($Action -eq 'Uninstall') {
    Stop-ScheduledTask -TaskName $taskName
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    'Tarefa removida. Bancos, aprovacoes e recibos preservados.'
    return
}
Assert-NoReparse $state
Assert-NoReparse $workerCode
if ($Action -eq 'EnableModels') {
    $t = Get-ScheduledTask -TaskName $taskName
    if ($t.Actions.Count -ne 1 -or $t.Actions[0].Execute -ine $python -or $t.Actions[0].WorkingDirectory -ine $workerCode) {
        throw 'Task does not match the dedicated General worker.'
    }
    $standard = '-E -B -s -m general_executor.windows_worker "' + $db + '"'
    if ($t.Actions[0].Arguments -ceq ($standard + ' --allow-approved-models')) { 'MODELS_ALREADY_ENABLED'; return }
    if ($t.Actions[0].Arguments -cne $standard) { throw 'Unexpected task arguments.' }
    $newAction = New-ScheduledTaskAction -Execute $python -Argument ($standard + ' --allow-approved-models') -WorkingDirectory $workerCode
    Stop-ScheduledTask -TaskName $taskName
    Set-ScheduledTask -TaskName $taskName -Action $newAction | Out-Null
    Start-ScheduledTask -TaskName $taskName
    'MODELS_ENABLED_ONLY_FOR_LOCALLY_APPROVED_SYNTHETIC_REQUESTS'
    return
}
if ($Action -eq 'Status') { P0 -Verb 'status' -Arguments @($RequestId); return }
if ($Action -eq 'SubmitModels') {
    New-Request $RequestId 'synthetic_l4_models_v1' | ConvertTo-Json -Depth 6 -Compress
    return
}
if ($Action -eq 'ApproveModels') {
    if (-not $Digest) { throw 'Approval requires the exact digest returned by SubmitModels.' }
    # Never use this action for the no-cost restart probe or a different operation.
    $probe = P0 -Verb 'status' -Arguments @($RequestId) | ConvertFrom-Json
    if ($null -eq $probe -or $probe.state -ne 'PENDING_APPROVAL' -or $probe.request_sha256 -cne $Digest) {
        throw 'Pending approval and digest did not match.'
    }
    $fixedRequest = [ordered]@{id=$RequestId; operation='synthetic_l4_models_v1'; origin='general'; scope='LAB'} | ConvertTo-Json -Compress
    $hasher = [Security.Cryptography.SHA256]::Create()
    try { $fixedDigest = -join ($hasher.ComputeHash([Text.Encoding]::ASCII.GetBytes($fixedRequest)) | ForEach-Object { $_.ToString('x2') }) }
    finally { $hasher.Dispose() }
    if ($Digest -cne $fixedDigest) { throw 'This request does not identify the fixed synthetic operation.' }
    P0 -Verb 'approve' -Arguments @($RequestId,$Digest)
    return
}
if ($Action -eq 'BeforeRestart') {
    # Record a request left pending on purpose. Starting the worker does not
    # approve it before or after reboot. Never reboot from this script.
    if (Test-Path -LiteralPath $baseline) { throw 'A restart probe already exists; do not overwrite its pre-boot proof.' }
    $id = 'GENERAL-LOCAL-L4-{0:000}' -f (Get-Random -Minimum 200 -Maximum 700)
    $existing = P0 -Verb 'status' -Arguments @($id) | ConvertFrom-Json
    if ($null -ne $existing) { throw 'Probe id already exists. Rerun BeforeRestart to select a fresh id.' }
    $probe = New-Request $id 'synthetic_roundtrip'
    if ($probe.state -ne 'PENDING_APPROVAL') { throw 'Probe should not be approved before restart.' }
    $proof = [ordered]@{id=$id; digest=$probe.request_sha256; boot=BootStamp; provider_calls=0}
    $proof | ConvertTo-Json -Compress | Set-Content -LiteralPath $baseline -Encoding ASCII
    $proof | ConvertTo-Json -Compress
    return
}
if ($Action -eq 'AfterRestart') {
    if (-not (Test-Path -LiteralPath $baseline -PathType Leaf)) { throw 'Run BeforeRestart to preserve a pre-boot proof first.' }
    if ((Get-Item -LiteralPath $baseline).Length -gt 4096) { throw 'Invalid probe record.' }
    $p = Get-Content -LiteralPath $baseline -Raw | ConvertFrom-Json
    $boot = BootStamp
    if ($boot -eq $p.boot) { throw 'Windows has not rebooted since this exact request was persisted.' }
    if ($p.id -notmatch '^GENERAL-LOCAL-L4-[0-9]{3}$' -or $p.digest -notmatch '^[a-f0-9]{64}$') { throw 'Probe fields invalid.' }
    # Do not start the worker manually: this check is meant to prove auto-start.
    if ((Get-ScheduledTask -TaskName $taskName).State -ne 'Running') { throw 'Worker did not start automatically. Sign in to the original Windows account and check Task Scheduler.' }
    $heartbeat = Get-Content -LiteralPath (Join-Path $state 'worker-heartbeat.json') -Raw | ConvertFrom-Json
    $age = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - [int64]$heartbeat.checked_epoch
    if ($age -lt 0 -or $age -gt 10) { throw 'No fresh worker heartbeat.' }
    if ($heartbeat.models_enabled -ne $false) { throw 'The restart probe requires the zero-inference worker mode.' }
    $s = P0 -Verb 'status' -Arguments @($p.id) | ConvertFrom-Json
    if ($s.request_sha256 -cne $p.digest -or $s.state -notin @('PENDING_APPROVAL','APPROVED','COMPLETED')) { throw 'Pre-boot request was not recovered.' }
    if ($s.state -eq 'PENDING_APPROVAL') { P0 -Verb 'approve' -Arguments @($p.id,$p.digest) | Out-Null }
    for ($j=0; $j -lt 15; $j++) {
        $s = P0 -Verb 'status' -Arguments @($p.id) | ConvertFrom-Json
        if ($s.state -eq 'COMPLETED') { break }
        Start-Sleep -Seconds 1
    }
    if ($s.state -ne 'COMPLETED' -or $s.receipt.result -ne 'LOCAL_DIAGNOSTIC_OK' -or $s.receipt.provider_calls -ne 0) { throw 'Expected zero-inference worker receipt not received.' }
    $replay = New-Request $p.id 'synthetic_roundtrip'
    if ($replay.state -ne 'COMPLETED' -or $replay.request_sha256 -cne $p.digest -or ($replay.receipt | ConvertTo-Json -Compress) -cne ($s.receipt | ConvertTo-Json -Compress)) {
        throw 'Replay did not recover the same receipt.'
    }
    [ordered]@{result='WINDOWS_REBOOT_LAB_PROBE_OK'; previous_boot=$p.boot; current_boot=$boot; autostart=$true; persistent_request=$p.id; same_receipt_on_replay=$true; provider_calls=0} | ConvertTo-Json -Compress
}
