$ErrorActionPreference='Stop'
Set-StrictMode -Version 2.0
if ($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or !$env:RUNNER_TEMP){throw 'FIXTURE_ONLY'}
Add-Type @'
using System;using System.Runtime.InteropServices;
public static class E26FixtureNative {
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern IntPtr CreateFileW(string name,uint access,uint share,IntPtr sa,uint creation,uint flags,IntPtr template);
 [DllImport("kernel32.dll",ExactSpelling=true,SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool CloseHandle(IntPtr h);
 [StructLayout(LayoutKind.Sequential)] struct AttrTag { public uint Attributes; public uint ReparseTag; }
 [DllImport("kernel32.dll",ExactSpelling=true,SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool GetFileInformationByHandleEx(IntPtr h,int cls,out AttrTag value,uint size);
 [DllImport("advapi32.dll",ExactSpelling=true,SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool IsValidSecurityDescriptor(IntPtr sd);
 [DllImport("advapi32.dll",ExactSpelling=true,SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool GetSecurityDescriptorControl(IntPtr sd,out ushort control,out uint revision);
 [DllImport("advapi32.dll",ExactSpelling=true,SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool GetSecurityDescriptorDacl(IntPtr sd,[MarshalAs(UnmanagedType.Bool)] out bool present,out IntPtr dacl,[MarshalAs(UnmanagedType.Bool)] out bool defaulted);
 [DllImport("advapi32.dll",ExactSpelling=true,SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool IsValidAcl(IntPtr acl);
 [DllImport("advapi32.dll",ExactSpelling=true)] static extern uint SetSecurityInfo(IntPtr h,int type,uint info,IntPtr owner,IntPtr group,IntPtr dacl,IntPtr sacl);
 [DllImport("advapi32.dll",ExactSpelling=true)] static extern uint GetSecurityInfo(IntPtr h,int type,uint info,IntPtr owner,IntPtr group,IntPtr dacl,IntPtr sacl,out IntPtr sd);
 [DllImport("advapi32.dll",ExactSpelling=true)] static extern uint GetSecurityDescriptorLength(IntPtr sd);
 [DllImport("kernel32.dll",ExactSpelling=true)] static extern IntPtr LocalFree(IntPtr p);
 public static byte[] ReadHeld(IntPtr h) {
  IntPtr sd; uint rc=GetSecurityInfo(h,1,7,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,out sd);
  if(rc!=0||sd==IntPtr.Zero){if(sd!=IntPtr.Zero)LocalFree(sd);throw new InvalidOperationException("FIXTURE_HELD_READ_REFUSED");}
  try{uint n=GetSecurityDescriptorLength(sd);if(n<20||n>65536)throw new InvalidOperationException("FIXTURE_HELD_SD_SIZE");byte[] b=new byte[n];Marshal.Copy(sd,b,0,(int)n);return b;}finally{LocalFree(sd);}
 }
 public static IntPtr Hold(string path) {
  IntPtr h=CreateFileW(path,0x02000000u,3u,IntPtr.Zero,3u,0x02200000u,IntPtr.Zero);
  if(h==IntPtr.Zero||h==new IntPtr(-1)) throw new InvalidOperationException("FIXTURE_HOLD_REFUSED");
  AttrTag a;
  if(!GetFileInformationByHandleEx(h,9,out a,(uint)Marshal.SizeOf(typeof(AttrTag)))||(a.Attributes&0x10u)==0||(a.Attributes&0x400u)!=0||a.ReparseTag!=0){CloseHandle(h);throw new InvalidOperationException("FIXTURE_ROOT_TYPE");}
  return h;
 }
 public static void Release(IntPtr h){if(!CloseHandle(h))throw new InvalidOperationException("FIXTURE_CLOSE_REFUSED");}
 public static void WriteDacl(IntPtr h,byte[] bytes) {
  if(h==IntPtr.Zero||h==new IntPtr(-1)||bytes==null||bytes.Length<20||bytes.Length>65536)throw new InvalidOperationException("FIXTURE_SD_INVALID");
  GCHandle pin=GCHandle.Alloc(bytes,GCHandleType.Pinned);
  try { IntPtr sd=pin.AddrOfPinnedObject(),acl; bool present,defaulted; ushort control; uint revision;
   if(!IsValidSecurityDescriptor(sd)||!GetSecurityDescriptorControl(sd,out control,out revision)||revision!=1||(control!=0x9004&&control!=0x9404)||!GetSecurityDescriptorDacl(sd,out present,out acl,out defaulted)||!present||defaulted||acl==IntPtr.Zero||!IsValidAcl(acl)) throw new InvalidOperationException("FIXTURE_SD_INVALID");
   uint rc=SetSecurityInfo(h,1,0x80000004u,IntPtr.Zero,IntPtr.Zero,acl,IntPtr.Zero);
   if(rc!=0)throw new InvalidOperationException("FIXTURE_SET_SECURITY_REFUSED");
  } finally {pin.Free();}
 }
}
'@
function Need($ok,[string]$code){if(!$ok){throw $code}}
function Bytes($sd){$b=New-Object byte[] $sd.BinaryLength;$sd.GetBinaryForm($b,0);return ,$b}
function Current([string]$p){return ,((Get-Acl -LiteralPath $p).GetSecurityDescriptorBinaryForm())}
function EqualBytes([byte[]]$a,[byte[]]$b){return [Convert]::ToBase64String($a) -ceq [Convert]::ToBase64String($b)}
function Raw([byte[]]$b){return [System.Security.AccessControl.RawSecurityDescriptor]::new($b,0)}
function Mask($ace){return [BitConverter]::ToUInt32([BitConverter]::GetBytes([int]$ace.AccessMask),0)}
$allowed=[Convert]::ToUInt32('A01200A9',16)
$me=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$trusted=@($me,'S-1-5-18','S-1-5-32-544')
function Plan([byte[]]$original){
 $sd=Raw $original
 Need (([int]$sd.ControlFlags -in @(0x9004,0x9404)) -and $sd.Owner -and $sd.Group -and ($trusted -contains $sd.Owner.Value) -and $sd.DiscretionaryAcl -and $sd.DiscretionaryAcl.Count -gt 0) 'ACL_SHAPE'
 $index=-1
 for($i=0;$i -lt $sd.DiscretionaryAcl.Count;$i++){
  $ace=$sd.DiscretionaryAcl[$i]
  Need ($ace.GetType() -eq [Security.AccessControl.CommonAce] -and !$ace.IsCallback -and [int]$ace.AceFlags -eq 0 -and ([int]$ace.AceType -in @(0,1))) 'ACE_SHAPE'
  if([int]$ace.AceType -eq 0 -and $trusted -notcontains $ace.SecurityIdentifier.Value){
   $mask=Mask $ace;$new=[uint32]($mask -band $allowed)
   if($new -ne $mask){Need ($index -eq -1) 'MULTIPLE_OFFENDERS';$index=$i}
  }
 }
 Need ($index -ge 0) 'NO_EXACT_OFFENDER'
 $old=Mask $sd.DiscretionaryAcl[$index];$new=[uint32]($old -band $allowed)
 Need (($new -band $old) -eq $new -and $new -ne $old) 'NONRESTRICTIVE'
 if($new -eq 0){$sd.DiscretionaryAcl.RemoveAce($index)}else{$sd.DiscretionaryAcl[$index].AccessMask=[BitConverter]::ToInt32([BitConverter]::GetBytes($new),0)}
 return ,(Bytes $sd)
}
function ExpectRefusal([byte[]]$bytes,[string]$reason){
 $actual=''
 try { [void](Plan $bytes) } catch { $actual=$_.Exception.Message }
 Need ($actual -ceq $reason) 'NEGATIVE_FAILED'
}
$fixture=Join-Path $env:RUNNER_TEMP ('e26-disposable-acl-'+[Guid]::NewGuid().ToString('N'))
Need (!(Test-Path -LiteralPath $fixture)) 'FIXTURE_COLLISION'
[void](New-Item -ItemType Directory -Path $fixture)
$root=Join-Path $fixture 'root';$child=Join-Path $root 'child'
[void](New-Item -ItemType Directory -Path $root)
$h=[IntPtr]::Zero
function WriteFixture([byte[]]$bytes){[E26FixtureNative]::WriteDacl($h,$bytes)}
try {
 $initial=Raw (Current $root)
 Need ($trusted -contains $initial.Owner.Value) 'FIXTURE_OWNER'
 # Keep actual current owner/group; force only synthetic root DACL. No inheritable grants.
 $prefix='O:'+$initial.Owner.Value+'G:'+$initial.Group.Value
 $grants='D:P(A;;FA;;;'+$me+')(A;;FA;;;SY)'
 $baseline=Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($prefix+$grants+'(A;;0x0012019f;;;BU)'))
 $inherit=Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($prefix+$grants+'(A;OICI;0x0012019f;;;BU)'))
 ExpectRefusal $inherit 'ACE_SHAPE'
 $multi=Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($prefix+$grants+'(A;;0x0012019f;;;BU)(A;;0x0012019f;;;WD)'))
 ExpectRefusal $multi 'MULTIPLE_OFFENDERS'
 $good=Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($prefix+$grants+'(A;;0x00000001;;;BU)'))
 ExpectRefusal $good 'NO_EXACT_OFFENDER'
 $noinherit=Raw $baseline
 $noinherit.DiscretionaryAcl[2].AceFlags=[Security.AccessControl.AceFlags]::Inherited
 ExpectRefusal (Bytes $noinherit) 'ACE_SHAPE'
 $zero=Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($prefix+$grants+'(A;;0x00000002;;;BU)'))
 $removed=Raw (Plan $zero)
 Need ($removed.DiscretionaryAcl.Count -eq 2) 'ZERO_ACE_NOT_REMOVED'
 # Seed only disposable root, BEFORE any descendant exists.
 $sec=New-Object Security.AccessControl.DirectorySecurity
 $sec.SetSecurityDescriptorBinaryForm($baseline,[Security.AccessControl.AccessControlSections]::Access)
 Set-Acl -LiteralPath $root -AclObject $sec
 $before=Current $root
 $a=Raw $before;$b=Raw $baseline
 Write-Output ('E26_FIXTURE_CONTROL_FLAGS='+([int]$a.ControlFlags).ToString('X4'))
 Need ([int]$a.ControlFlags -in @(0x9004,0x9404)) 'BASELINE_CONTROL_UNSUPPORTED'
 Need ($a.Owner.Value -ceq $b.Owner.Value -and $a.Group.Value -ceq $b.Group.Value -and $a.DiscretionaryAcl.Count -eq $b.DiscretionaryAcl.Count -and $a.DiscretionaryAcl.Revision -eq $b.DiscretionaryAcl.Revision) 'BASELINE_SHAPE'
 function Signature($d){ $rows=@();foreach($ace in $d.DiscretionaryAcl){Need ($ace.GetType() -eq [Security.AccessControl.CommonAce] -and !$ace.IsCallback -and [int]$ace.AceType -eq 0 -and [int]$ace.AceFlags -eq 0) 'BASELINE_ACE';$rows+=($ace.SecurityIdentifier.Value+':'+(Mask $ace).ToString())};return ($rows|Sort-Object) -join '|'}
 Need ((Signature $a) -ceq (Signature $b)) 'BASELINE_ACE_MISMATCH'
 [void](New-Item -ItemType Directory -Path $child)
 $nested=Join-Path $child 'nested';[void](New-Item -ItemType Directory -Path $nested)
 $sample=Join-Path $child 'sample.txt';[IO.File]::WriteAllText($sample,'synthetic')
 $childBefore=Current $child;$nestedOriginal=Current $nested;$fileOriginal=Current $sample
 Need (EqualBytes (Current $root) $before) 'BASELINE_DRIFT'
 $h=[E26FixtureNative]::Hold($root)
 $heldBefore=([E26FixtureNative]::ReadHeld($h))
 Need (EqualBytes (Bytes (Raw $heldBefore)) (Bytes (Raw $before))) 'HELD_BASELINE_DRIFT'
 $before=$heldBefore
 $after=Plan $before
 $afterRaw=Raw $after;$beforeRaw=Raw $before
 Need ([int]$afterRaw.ControlFlags -eq [int]$beforeRaw.ControlFlags) 'PLAN_CONTROL_CHANGED'
 $stage='NATIVE_WRITE'
 try {
  WriteFixture $after
  $stage='DELTA'
  Need (EqualBytes (Bytes (Raw ([E26FixtureNative]::ReadHeld($h)))) (Bytes (Raw $after))) 'DELTA_NOT_EXACT'
  $stage='CHILD'
  Need ((EqualBytes (Current $child) $childBefore) -and (EqualBytes (Current $nested) $nestedOriginal) -and (EqualBytes (Current $sample) $fileOriginal)) 'CHILD_CHANGED'
  $stage='EXPECTED_ROLLBACK'
  throw 'FIXTURE_ROLLBACK'
 } catch {
  $expected=$_.Exception.Message -ceq 'FIXTURE_ROLLBACK'
  Write-Output ('E26_FIXTURE_PRE_ROLLBACK_STAGE='+$stage)
  WriteFixture $before
  Need (EqualBytes ([E26FixtureNative]::ReadHeld($h)) $before) 'ROLLBACK_ROOT_MISMATCH'
  Need ((EqualBytes (Current $child) $childBefore) -and (EqualBytes (Current $nested) $nestedOriginal) -and (EqualBytes (Current $sample) $fileOriginal)) 'ROLLBACK_CHILD_MISMATCH'
  Need $expected 'FIXTURE_POSTCHECK_FAILED'
 }
 'E26_FIXTURE_RESTRICTIVE_DELTA_ROLLBACK_CHILD_UNCHANGED negatives=4 removal=1'
} finally {
 if ($h -ne [IntPtr]::Zero) { [E26FixtureNative]::Release($h) }
 Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
