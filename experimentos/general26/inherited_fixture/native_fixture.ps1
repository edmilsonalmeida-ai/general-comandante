$ErrorActionPreference='Stop'
Set-StrictMode -Version 2.0
if ($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or !$env:RUNNER_TEMP){throw 'FIXTURE_ONLY'}
Add-Type @'
using System;using System.Runtime.InteropServices;
public static class E26InheritedNative {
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
  IntPtr h=CreateFileW(path,0x00060000u,3u,IntPtr.Zero,3u,0x02200000u,IntPtr.Zero);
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
   if(!IsValidSecurityDescriptor(sd)||!GetSecurityDescriptorControl(sd,out control,out revision)||revision!=1||(control!=0x8004&&control!=0x8404)||!GetSecurityDescriptorDacl(sd,out present,out acl,out defaulted)||!present||defaulted||acl==IntPtr.Zero||!IsValidAcl(acl)) throw new InvalidOperationException("FIXTURE_SD_INVALID");
   uint rc=SetSecurityInfo(h,1,4u,IntPtr.Zero,IntPtr.Zero,acl,IntPtr.Zero);
   if(rc!=0)throw new InvalidOperationException("FIXTURE_SET_SECURITY_REFUSED");
  } finally {pin.Free();}
 }
}
'@
function Need($ok,[string]$code){if(!$ok){throw $code}}
function Bytes($sd){$b=New-Object byte[] $sd.BinaryLength;$sd.GetBinaryForm($b,0);return ,$b}
function Raw([byte[]]$b){return [System.Security.AccessControl.RawSecurityDescriptor]::new($b,0)}
function Current([string]$p){return ,((Get-Acl -LiteralPath $p).GetSecurityDescriptorBinaryForm())}
function EqualBytes([byte[]]$a,[byte[]]$b){return [Convert]::ToBase64String($a) -ceq [Convert]::ToBase64String($b)}
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class E26Effective {
 [StructLayout(LayoutKind.Sequential)] struct Luid {public uint Low;public int High;}
 [StructLayout(LayoutKind.Sequential)] struct Request {public uint Desired;public IntPtr Self,Types;public uint Count;public IntPtr Args;}
 [StructLayout(LayoutKind.Sequential)] struct Reply {public uint Count;public IntPtr Granted,Sacl,Error;}
 [DllImport("authz.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool AuthzInitializeResourceManager(uint flags,IntPtr access,IntPtr compute,IntPtr free,string name,out IntPtr rm);
 [DllImport("authz.dll",SetLastError=true)] static extern bool AuthzInitializeContextFromSid(uint flags,byte[] sid,IntPtr rm,IntPtr expiration,Luid id,IntPtr args,out IntPtr ctx);
 [DllImport("authz.dll",SetLastError=true)] static extern bool AuthzInitializeContextFromToken(uint flags,IntPtr token,IntPtr rm,IntPtr expiration,Luid id,IntPtr args,out IntPtr ctx);
 [DllImport("authz.dll",SetLastError=true)] static extern bool AuthzAccessCheck(uint flags,IntPtr ctx,ref Request request,IntPtr audit,byte[] descriptor,IntPtr optional,uint count,ref Reply reply,IntPtr results);
 [DllImport("authz.dll")] static extern bool AuthzFreeContext(IntPtr ctx);
 [DllImport("authz.dll")] static extern bool AuthzFreeResourceManager(IntPtr rm);
 public static bool Check(byte[] sd,byte[] sid,IntPtr token,uint desired) {
  IntPtr rm=IntPtr.Zero,ctx=IntPtr.Zero,g=IntPtr.Zero,e=IntPtr.Zero;
  try {
   if(!AuthzInitializeResourceManager(1,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,"E26 synthetic",out rm))throw new Exception("AUTHZ_RM");
   bool ok=token==IntPtr.Zero?AuthzInitializeContextFromSid(2,sid,rm,IntPtr.Zero,new Luid(),IntPtr.Zero,out ctx):AuthzInitializeContextFromToken(0,token,rm,IntPtr.Zero,new Luid(),IntPtr.Zero,out ctx);
   if(!ok)throw new Exception("AUTHZ_CONTEXT");
   g=Marshal.AllocHGlobal(4);e=Marshal.AllocHGlobal(4);
   Marshal.WriteInt32(g,0);Marshal.WriteInt32(e,-1);
   Request request=new Request{Desired=desired};
   Reply reply=new Reply{Count=1,Granted=g,Error=e};
   if(!AuthzAccessCheck(0,ctx,ref request,IntPtr.Zero,sd,IntPtr.Zero,0,ref reply,IntPtr.Zero))throw new Exception("AUTHZ_API_FAILURE");
   int err=Marshal.ReadInt32(e);
   if(err!=0&&err!=5)throw new Exception("AUTHZ_RESULT_FAILURE");
   return err==0 && (((uint)Marshal.ReadInt32(g)&desired)==desired);
  } finally {
   if(g!=IntPtr.Zero)Marshal.FreeHGlobal(g);if(e!=IntPtr.Zero)Marshal.FreeHGlobal(e);
   if(ctx!=IntPtr.Zero)AuthzFreeContext(ctx);if(rm!=IntPtr.Zero)AuthzFreeResourceManager(rm);
  }
 }
}
'@
function CheckFixtureAccess([byte[]]$sd,[bool]$writeExpected){
 $sidBytes=New-Object byte[] $sid.BinaryLength
 $sid.GetBinaryForm($sidBytes,0)
 $identity=[Security.Principal.WindowsIdentity]::GetCurrent()
 try {
  Need (([E26Effective]::Check($sd,$sidBytes,[IntPtr]::Zero,2)) -eq $writeExpected) 'SYNTHETIC_WRITE_ACCESS_MISMATCH'
  Need ([E26Effective]::Check($sd,$sidBytes,[IntPtr]::Zero,1)) 'SYNTHETIC_READ_LOST'
  Need ([E26Effective]::Check($sd,$null,$identity.Token,0x00060003)) 'OPERATOR_ACCESS_LOST'
 } finally {$identity.Dispose()}
}
$fixture=Join-Path $env:RUNNER_TEMP ('e26-inherited-synthetic-'+[Guid]::NewGuid().ToString('N'))
Need (!(Test-Path -LiteralPath $fixture)) 'FIXTURE_COLLISION'
[void](New-Item -ItemType Directory -Path $fixture)
$h=[IntPtr]::Zero
try {
 $parent=Join-Path $fixture 'parent'
 [void](New-Item -ItemType Directory -Path $parent)
 $me=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
 $synthetic='S-1-5-21-1000000001-1000000002-1000000003-42424'
 Need ($me -ne $synthetic) 'FIXTURE_IDENTITY'
 $sid=[Security.Principal.SecurityIdentifier]::new($synthetic)
 $original=Raw (Current $parent)
 $sddl='O:'+$original.Owner.Value+'G:'+$original.Group.Value+'D:P(A;OICI;FA;;;'+$me+')(A;OICI;FA;;;SY)(A;OICI;0x0012019f;;;'+$synthetic+')'
 $sec=New-Object Security.AccessControl.DirectorySecurity
 $sec.SetSecurityDescriptorBinaryForm((Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($sddl))),[Security.AccessControl.AccessControlSections]::Access)
 Set-Acl -LiteralPath $parent -AclObject $sec
 $parentBefore=Current $parent
 $root=Join-Path $parent 'root'
 $child=Join-Path $root 'child'
 [void](New-Item -ItemType Directory -Path $root)
 [void](New-Item -ItemType Directory -Path $child)
 $nested=Join-Path $child 'nested'
 [void](New-Item -ItemType Directory -Path $nested)
 $sample=Join-Path $child 'sample.txt'
 [IO.File]::WriteAllText($sample,'synthetic')
 $childBefore=Current $child;$nestedBefore=Current $nested;$sampleBefore=Current $sample
 $h=[E26InheritedNative]::Hold($root)
 $before=[E26InheritedNative]::ReadHeld($h)
 CheckFixtureAccess $before $true
 $raw=Raw $before
 Need (([int]$raw.ControlFlags -in @(0x8004,0x8404)) -and $raw.DiscretionaryAcl.Count -gt 0) 'INHERITED_SHAPE_REQUIRED'
 $count=0
 foreach($ace in $raw.DiscretionaryAcl){
  Need ($ace.GetType() -eq [Security.AccessControl.CommonAce] -and !$ace.IsCallback -and [int]$ace.AceType -eq 0 -and $ace.IsInherited) 'UNEXPECTED_FIXTURE_ACE'
  if($ace.SecurityIdentifier.Value -eq $synthetic){Need (($ace.AccessMask -band 2) -eq 2) 'FIXTURE_GRANT_MISSING';$count++}
 }
 Need ($count -eq 1) 'FIXTURE_GRANT_CARDINALITY'
 # Preserve all inherited entries exactly; add only a non-inheritable deny to a
 # fabricated trustee on this synthetic directory. Never operate on host ACL.
 $plan=Raw $before
 $deny=[Security.AccessControl.CommonAce]::new([Security.AccessControl.AceFlags]::None,[Security.AccessControl.AceQualifier]::AccessDenied,2,$sid,$false,$null)
 $plan.DiscretionaryAcl.InsertAce(0,$deny)
 $planned=Bytes $plan
 $attempted=$false
 try {
  $attempted=$true
  [E26InheritedNative]::WriteDacl($h,$planned)
  $observed=[E26InheritedNative]::ReadHeld($h)
  Need (EqualBytes (Bytes (Raw $observed)) $planned) 'INHERITED_DELTA_MISMATCH'
  CheckFixtureAccess $observed $false
  Write-Output 'E26_AUTHZ_RESTRICTION_MATCH'
  Need ((EqualBytes (Current $parent) $parentBefore) -and (EqualBytes (Current $child) $childBefore) -and (EqualBytes (Current $nested) $nestedBefore) -and (EqualBytes (Current $sample) $sampleBefore)) 'EXISTING_DESCENDANT_CHANGED'
  $newChild=Join-Path $root 'new-child'
  [void](New-Item -ItemType Directory -Path $newChild)
  Need (EqualBytes (Current $newChild) $childBefore) 'NEW_CHILD_INHERITANCE_CHANGED'
  Remove-Item -LiteralPath $newChild -Force
  Write-Output 'E26_INHERITED_DELTA_NATIVE_MATCH'
 } finally {
  if($attempted){
   [E26InheritedNative]::WriteDacl($h,$before)
   Need (EqualBytes ([E26InheritedNative]::ReadHeld($h)) $before) 'INHERITED_ROLLBACK_BINARY_MISMATCH'
   CheckFixtureAccess ([E26InheritedNative]::ReadHeld($h)) $true
   Write-Output 'E26_AUTHZ_RESTORED_MATCH'
   Need ((EqualBytes (Current $parent) $parentBefore) -and (EqualBytes (Current $child) $childBefore) -and (EqualBytes (Current $nested) $nestedBefore) -and (EqualBytes (Current $sample) $sampleBefore)) 'ROLLBACK_DESCENDANT_CHANGED'
   $restoredChild=Join-Path $root 'restored-child'
   [void](New-Item -ItemType Directory -Path $restoredChild)
   Need (EqualBytes (Current $restoredChild) $childBefore) 'ROLLBACK_NEW_CHILD_CHANGED'
   Write-Output 'E26_INHERITED_ROLLBACK_BINARY_MATCH'
  }
 }
 Write-Output 'E26_INHERITED_SYNTHETIC_PASS native_delta=true rollback=true descendants=3 new_child=true host_eligible=false synthetic_authz_verified=true real_target_token=false'
} finally {
 if($h -ne [IntPtr]::Zero){[E26InheritedNative]::Release($h)}
 Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
