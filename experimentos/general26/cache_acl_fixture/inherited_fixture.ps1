# INACTIVE disposable fixture. Never run on GENERAL-LAB-WINDOWS.
$ErrorActionPreference='Stop'
Set-StrictMode -Version 2.0
if ($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or $env:RUNNER_ARCH -ne 'X64' -or $env:GITHUB_REPOSITORY -ne 'edmilsonalmeida-ai/general-comandante' -or !$env:RUNNER_TEMP){throw 'FIXTURE_ONLY'}
Add-Type @'
using System;using System.Runtime.InteropServices;
public static class E26InheritedFixtureNative {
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
   if(!IsValidSecurityDescriptor(sd)||!GetSecurityDescriptorControl(sd,out control,out revision)||revision!=1||control!=0x8404||!GetSecurityDescriptorDacl(sd,out present,out acl,out defaulted)||!present||defaulted||acl==IntPtr.Zero||!IsValidAcl(acl)) throw new InvalidOperationException("FIXTURE_SD_INVALID");
   uint rc=SetSecurityInfo(h,1,0x20000004u,IntPtr.Zero,IntPtr.Zero,acl,IntPtr.Zero);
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
# Synthetic trustee only, never read a real untrusted principal or root.
$offender='S-1-5-21-1-2-3-9999'
function Plan([byte[]]$original){
 $sd=Raw $original
 Need (([int]$sd.ControlFlags -eq 0x8404) -and $sd.Owner -and $sd.Group -and ($trusted -contains $sd.Owner.Value) -and $sd.DiscretionaryAcl -and $sd.DiscretionaryAcl.Count -eq 6) 'ACL_SHAPE'
 $index=-1;$inherited=0;$child=0;$inheritOnly=0
 for($i=0;$i -lt $sd.DiscretionaryAcl.Count;$i++){
  $ace=$sd.DiscretionaryAcl[$i];$flags=[int]$ace.AceFlags
  Need ($ace.GetType() -eq [Security.AccessControl.CommonAce] -and !$ace.IsCallback -and [int]$ace.AceType -eq 0 -and ($flags -band (-bnot 0x1f)) -eq 0) 'ACE_SHAPE'
  if($flags -band 0x10){$inherited++}
  if($flags -band 3){$child++}
  if($flags -band 8){$inheritOnly++}
  $mask=Mask $ace
  if(($trusted -notcontains $ace.SecurityIdentifier.Value) -and (($mask -band $allowed) -ne $mask)){
   # Even one inherited/inheritable/unknown offender is a hard STOP.
   Need ($index -eq -1 -and $ace.SecurityIdentifier.Value -ceq $offender -and $flags -eq 0) 'OFFENDER_NOT_EXPLICIT_LEAF'
   $index=$i
  }
 }
 Need ($inherited -eq 5 -and $child -eq 5 -and $inheritOnly -eq 1 -and $index -ge 0) 'SHAPE_COUNTS'
 $old=Mask $sd.DiscretionaryAcl[$index];$new=[uint32]($old -band $allowed)
 Need ($new -ne 0 -and $new -ne $old -and ($new -band $old) -eq $new) 'NONRESTRICTIVE'
 $sd.DiscretionaryAcl[$index].AccessMask=[BitConverter]::ToInt32([BitConverter]::GetBytes($new),0)
 # The control flags, ACE order/count, SID, inheritance and all other masks remain exact.
 return ,(Bytes $sd)
}
function ExpectRefusal([byte[]]$raw,[string]$code){
 $actual=''
 try{[void](Plan $raw)}catch{$actual=$_.Exception.Message}
 Need ($actual -ceq $code) 'NEGATIVE_FAILED'
}
$stage='FIXTURE_SETUP'
$fixture=Join-Path $env:RUNNER_TEMP ('e26-inherited-fixture-'+[Guid]::NewGuid().ToString('N'))
Need (!(Test-Path -LiteralPath $fixture)) 'FIXTURE_COLLISION'
[void](New-Item -ItemType Directory -Path $fixture)
$parent=Join-Path $fixture 'parent';$root=Join-Path $parent 'root'
[void](New-Item -ItemType Directory -Path $parent)
$h=[IntPtr]::Zero
try {
 # Seed ONLY the synthetic parent, before any descendants exist.
 $origParent=Raw (Current $parent)
 Need ($trusted -contains $origParent.Owner.Value) 'PARENT_OWNER'
 $prefix='O:'+$origParent.Owner.Value+'G:'+$origParent.Group.Value
 $grants='D:P(A;OICI;FA;;;'+$me+')(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x00000001;;;BU)(A;OI;0x00000001;;;WD)'
 $seed=Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($prefix+$grants))
 $sec=New-Object Security.AccessControl.DirectorySecurity
 $sec.SetSecurityDescriptorBinaryForm($seed,[Security.AccessControl.AccessControlSections]::Access)
 Set-Acl -LiteralPath $parent -AclObject $sec
 [void](New-Item -ItemType Directory -Path $root)
 # One explicit, effective-only synthetic offender, added before baseline snapshot.
 $rootAcl=Get-Acl -LiteralPath $root
 $sid=[Security.Principal.SecurityIdentifier]::new($offender)
 $rule=[Security.AccessControl.FileSystemAccessRule]::new($sid,[Security.AccessControl.FileSystemRights]0x0012019f,[Security.AccessControl.InheritanceFlags]::None,[Security.AccessControl.PropagationFlags]::None,[Security.AccessControl.AccessControlType]::Allow)
 $rootAcl.AddAccessRule($rule)
 Set-Acl -LiteralPath $root -AclObject $rootAcl
 $stage='BASELINE'
 $ancestorBefore=Current $fixture;$parentBefore=Current $parent
 $child=Join-Path $root 'before';$nested=Join-Path $child 'nested';$sample=Join-Path $nested 'sample.txt'
 [void](New-Item -ItemType Directory -Path $child)
 [void](New-Item -ItemType Directory -Path $nested)
 [IO.File]::WriteAllText($sample,'synthetic')
 $childBefore=Current $child;$nestedBefore=Current $nested;$sampleBefore=Current $sample
 $h=[E26InheritedFixtureNative]::Hold($root)
 $before=[E26InheritedFixtureNative]::ReadHeld($h)
 Need (EqualBytes (Bytes (Raw $before)) (Bytes (Raw (Current $root)))) 'HELD_DRIFT'
 $after=Plan $before
 # Prove non-compatible protected and inherited offenders fail without writes.
 $bad=Raw $before
 $bad.SetFlags($bad.ControlFlags -bor [Security.AccessControl.ControlFlags]::DiscretionaryAclProtected)
 ExpectRefusal (Bytes $bad) 'ACL_SHAPE'
 $bad=Raw $before
 for($i=0;$i -lt $bad.DiscretionaryAcl.Count;$i++){
  $a=$bad.DiscretionaryAcl[$i]
  if(([int]$a.AceFlags -band 0x10) -and ($trusted -notcontains $a.SecurityIdentifier.Value)){
   $a.AccessMask=[int]0x0012019f;break
  }
 }
 ExpectRefusal (Bytes $bad) 'OFFENDER_NOT_EXPLICIT_LEAF'
 $stage='DELTA_WRITE'
 $deltaAttempted=$true;$failure=$null;$afterChild=$null
 try{
  [E26InheritedFixtureNative]::WriteDacl($h,$after)
  $stage='DELTA_READBACK'
  Need (EqualBytes (Bytes (Raw ([E26InheritedFixtureNative]::ReadHeld($h)))) (Bytes (Raw $after))) 'DELTA_NOT_EXACT'
  Need ((EqualBytes (Current $fixture) $ancestorBefore) -and (EqualBytes (Current $parent) $parentBefore) -and (EqualBytes (Current $child) $childBefore) -and (EqualBytes (Current $nested) $nestedBefore) -and (EqualBytes (Current $sample) $sampleBefore)) 'EXISTING_CHANGED'
  $stage='NEW_CHILD_DURING_DELTA'
  $afterChild=Join-Path $root 'during'
  [void](New-Item -ItemType Directory -Path $afterChild)
  Need (EqualBytes (Current $afterChild) $childBefore) 'FUTURE_INHERITANCE_CHANGED'
 } catch{$failure=$true}
 # Exactly one rollback attempt even if delta effect uncertain; disposable fixture only.
 $stage='ROLLBACK'
 [E26InheritedFixtureNative]::WriteDacl($h,$before)
 Need (EqualBytes ([E26InheritedFixtureNative]::ReadHeld($h)) $before) 'ROLLBACK_BINARY_MISMATCH'
 Need ((EqualBytes (Current $fixture) $ancestorBefore) -and (EqualBytes (Current $parent) $parentBefore) -and (EqualBytes (Current $child) $childBefore) -and (EqualBytes (Current $nested) $nestedBefore) -and (EqualBytes (Current $sample) $sampleBefore)) 'ROLLBACK_OTHER_CHANGED'
 Need (!$failure -and $afterChild -and (EqualBytes (Current $afterChild) $childBefore)) 'DELTA_PROOF_FAILED'
 $stage='NEW_CHILD_AFTER_ROLLBACK'
 $recovered=Join-Path $root 'after'
 [void](New-Item -ItemType Directory -Path $recovered)
 Need (EqualBytes (Current $recovered) $childBefore) 'ROLLBACK_INHERITANCE_CHANGED'
 Need (EqualBytes ([E26InheritedFixtureNative]::ReadHeld($h)) $before) 'FINAL_ROOT_CHANGED'
 $stage='COMPLETE'
 'E26_INHERITED_EXPLICIT_LEAF_RESTRICTIVE_ROLLBACK_UNCHANGED'
} catch {
 # Bounded stage only; no path, SID, mask or native exception output.
 Write-Output ('E26_INHERITED_FIXTURE_STOP stage='+$stage)
 exit 2
} finally {
 if ($h -ne [IntPtr]::Zero){[E26InheritedFixtureNative]::Release($h)}
 # Preserve all disposable objects on any uncertainty; hosted VM disposal only.
}
