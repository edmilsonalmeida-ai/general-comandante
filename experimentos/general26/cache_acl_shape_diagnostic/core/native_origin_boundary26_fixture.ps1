$ErrorActionPreference='Stop'
Set-StrictMode -Version 2.0
if ($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or !$env:RUNNER_TEMP){throw 'FIXTURE_ONLY'}
$fixture=Join-Path $env:RUNNER_TEMP ('e26-origin-ctypes-'+[Guid]::NewGuid().ToString('N'))
if(Test-Path -LiteralPath $fixture){throw 'COLLISION'}
[void](New-Item -ItemType Directory -Path $fixture)
try {
 $parent=Join-Path $fixture 'ancestor'
 [void](New-Item -ItemType Directory -Path $parent)
 $id=[Security.Principal.WindowsIdentity]::GetCurrent()
 try {$me=$id.User.Value}finally{$id.Dispose()}
 $group='S-1-5-21-1000000001-1000000002-1000000003-42421'
 $target='S-1-5-21-1000000001-1000000002-1000000003-42422'
 if($me -in @($group,$target,'S-1-5-18','S-1-5-32-544')){throw 'FIXTURE_TOKEN'}
 $base=[Security.AccessControl.RawSecurityDescriptor]::new((Get-Acl -LiteralPath $parent).GetSecurityDescriptorBinaryForm(),0)
 $sddl='O:'+$base.Owner.Value+'G:'+$base.Group.Value+'D:P(A;OICI;FA;;;'+$me+')(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICINP;0x001201bf;;;'+$group+')(A;OIIO;0x001201bf;;;'+$group+')'
 $sd=[Security.AccessControl.RawSecurityDescriptor]::new($sddl)
 $bytes=New-Object byte[] $sd.BinaryLength;$sd.GetBinaryForm($bytes,0)
 $sec=New-Object Security.AccessControl.DirectorySecurity
 $sec.SetSecurityDescriptorBinaryForm($bytes,[Security.AccessControl.AccessControlSections]::Access)
 Set-Acl -LiteralPath $parent -AclObject $sec
 $root=Join-Path $parent 'runner'
 [void](New-Item -ItemType Directory -Path $root)
 $rootAcl=Get-Acl -LiteralPath $root
 $rule=[Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.SecurityIdentifier]::new($target),[Security.AccessControl.FileSystemRights]0x001201bf,[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit',[Security.AccessControl.PropagationFlags]::None,[Security.AccessControl.AccessControlType]::Allow)
 $rootAcl.AddAccessRule($rule);Set-Acl -LiteralPath $root -AclObject $rootAcl
 & python.exe -B (Join-Path $PSScriptRoot 'native_origin_boundary26_fixture.py') $parent $root $env:GITHUB_WORKSPACE
 if($LASTEXITCODE -ne 0){throw 'NATIVE_FIXTURE_FAILED'}
} finally {Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue}
