$ErrorActionPreference='Stop'
Set-StrictMode -Version 2.0
if ($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows'){throw 'FIXTURE_ONLY'}
function Need($ok,[string]$code){if(!$ok){throw $code}}
function Bytes($sd){$b=New-Object byte[] $sd.BinaryLength;$sd.GetBinaryForm($b,0);return ,$b}
function Raw([byte[]]$b){return [System.Security.AccessControl.RawSecurityDescriptor]::new($b,0)}
function SidBytes([string]$v){$s=[Security.Principal.SecurityIdentifier]::new($v);$b=New-Object byte[] $s.BinaryLength;$s.GetBinaryForm($b,0);return ,$b}
function EqualBytes([byte[]]$a,[byte[]]$b){return [Convert]::ToBase64String($a) -ceq [Convert]::ToBase64String($b)}
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class E26CombinedAuthz {
 [StructLayout(LayoutKind.Sequential)] struct Luid {public uint Low;public int High;}
 [StructLayout(LayoutKind.Sequential)] struct Request {public uint Desired;public IntPtr Self,Types;public uint Count;public IntPtr Args;}
 [StructLayout(LayoutKind.Sequential)] struct Reply {public uint Count;public IntPtr Granted,Sacl,Error;}
 [DllImport("authz.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool AuthzInitializeResourceManager(uint flags,IntPtr access,IntPtr compute,IntPtr free,string name,out IntPtr rm);
 [DllImport("authz.dll",SetLastError=true)] static extern bool AuthzInitializeContextFromSid(uint flags,byte[] sid,IntPtr rm,IntPtr expiration,Luid id,IntPtr args,out IntPtr ctx);
 [DllImport("authz.dll",SetLastError=true)] static extern bool AuthzInitializeContextFromToken(uint flags,IntPtr token,IntPtr rm,IntPtr expiration,Luid id,IntPtr args,out IntPtr ctx);
 [DllImport("authz.dll",SetLastError=true)] static extern bool AuthzAccessCheck(uint flags,IntPtr ctx,ref Request request,IntPtr audit,byte[] descriptor,IntPtr optional,uint count,ref Reply reply,IntPtr results);
 [StructLayout(LayoutKind.Sequential)] struct SidAttrs {public IntPtr Sid; public uint Attributes;}
 [DllImport("authz.dll",SetLastError=true)] static extern bool AuthzAddSidsToContext(IntPtr ctx,ref SidAttrs sids,uint count,IntPtr restricted,uint restrictedCount,out IntPtr result);
 [DllImport("authz.dll")] static extern bool AuthzFreeContext(IntPtr ctx);
 [DllImport("authz.dll")] static extern bool AuthzFreeResourceManager(IntPtr rm);
 public static bool Check(byte[] sd,byte[] sid,IntPtr token,byte[] group,uint desired) {
  IntPtr rm=IntPtr.Zero,ctx=IntPtr.Zero,g=IntPtr.Zero,e=IntPtr.Zero,extended=IntPtr.Zero;
  GCHandle pin=default(GCHandle);
  try {
   if(!AuthzInitializeResourceManager(1,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,"E26 synthetic",out rm))throw new Exception("AUTHZ_RM");
   bool ok=token==IntPtr.Zero?AuthzInitializeContextFromSid(2,sid,rm,IntPtr.Zero,new Luid(),IntPtr.Zero,out ctx):AuthzInitializeContextFromToken(0,token,rm,IntPtr.Zero,new Luid(),IntPtr.Zero,out ctx);
   if(!ok)throw new Exception("AUTHZ_CONTEXT");
   if(group!=null){
    pin=GCHandle.Alloc(group,GCHandleType.Pinned);
    SidAttrs attrs=new SidAttrs{Sid=pin.AddrOfPinnedObject(),Attributes=7};
    if(!AuthzAddSidsToContext(ctx,ref attrs,1,IntPtr.Zero,0,out extended))throw new Exception("AUTHZ_GROUP");
   }
   g=Marshal.AllocHGlobal(4);e=Marshal.AllocHGlobal(4);
   Marshal.WriteInt32(g,0);Marshal.WriteInt32(e,-1);
   Request request=new Request{Desired=desired};
   Reply reply=new Reply{Count=1,Granted=g,Error=e};
   if(!AuthzAccessCheck(0,extended==IntPtr.Zero?ctx:extended,ref request,IntPtr.Zero,sd,IntPtr.Zero,0,ref reply,IntPtr.Zero))throw new Exception("AUTHZ_API_FAILURE");
   int err=Marshal.ReadInt32(e);
   if(err!=0&&err!=5)throw new Exception("AUTHZ_RESULT_FAILURE");
   return err==0 && (((uint)Marshal.ReadInt32(g)&desired)==desired);
  } finally {
   if(g!=IntPtr.Zero)Marshal.FreeHGlobal(g);if(e!=IntPtr.Zero)Marshal.FreeHGlobal(e);
   if(extended!=IntPtr.Zero)AuthzFreeContext(extended);if(pin.IsAllocated)pin.Free();
   if(ctx!=IntPtr.Zero)AuthzFreeContext(ctx);if(rm!=IntPtr.Zero)AuthzFreeResourceManager(rm);
  }
 }
}
'@

# Entirely in-memory descriptors. No paths, ACL setters, group membership
# changes, account creation, provider or access to the real runner.
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
try {
 $me=$identity.User.Value
 $group='S-1-5-21-1000000001-1000000002-1000000003-42421'
 $target='S-1-5-21-1000000001-1000000002-1000000003-42422'
 $observer='S-1-5-21-1000000001-1000000002-1000000003-42423'
 $groupBytes=SidBytes $group;$targetBytes=SidBytes $target;$observerBytes=SidBytes $observer
 Need ($me -notin @($group,$target,$observer)) 'IDENTITY_COLLISION'
 $allowed=[uint32]0x001200a9
 $old=[uint32]0x001201bf
 # Root models the exact categories (not the private real descriptors):
 # explicit propagating, inherited effective leaf, inherited inherit-only.
 # The two descendant descriptors model each inherited route independently.
 $prefix='O:'+$me+'G:SYD:AI'
 $trusted='(A;OICI;FA;;;'+$me+')(A;OICI;FA;;;SY)'
 $obs='(A;OICI;0x001200a9;;;'+$observer+')'
 $root=$prefix+$trusted+$obs+'(A;OICI;0x001201bf;;;'+$target+')(A;ID;0x001201bf;;;'+$group+')(A;OICIIOID;0x001201bf;;;'+$group+')'
 $dir=$prefix+$trusted+$obs+'(A;OICIID;0x001201bf;;;'+$target+')(A;OICIID;0x001201bf;;;'+$group+')'
 $file=$prefix+$trusted+$obs+'(A;ID;0x001201bf;;;'+$target+')(A;ID;0x001201bf;;;'+$group+')'
 function Reduced([byte[]]$before){
  $sd=Raw $before;$n=0
  foreach($a in $sd.DiscretionaryAcl){
   Need ($a.GetType() -eq [Security.AccessControl.CommonAce] -and !$a.IsCallback -and [int]$a.AceType -eq 0) 'UNSUPPORTED_ACE'
   if($a.SecurityIdentifier.Value -in @($target,$group)){
    $mask=[uint32]$a.AccessMask
    Need ($mask -eq $old) 'BASELINE_MASK'
    $new=$mask -band $allowed
    Need ($new -ne 0 -and $new -ne $mask -and ($new -band $mask) -eq $new) 'NOT_SUBSET'
    $a.AccessMask=[int]$new;$n++
   }
  }
  Need ($n -ge 2) 'TARGET_MISSING'
  return ,(Bytes $sd)
 }
 function Effective([byte[]]$sd,[byte[]]$sid,[IntPtr]$token,[byte[]]$member){
  [uint32]$rights=0
  for($i=0;$i -le 20;$i++){
   [uint32]$bit=1 -shl $i
   if([E26CombinedAuthz]::Check($sd,$sid,$token,$member,$bit)){$rights=$rights -bor $bit}
  }
  return $rights
 }
 $count=0
 foreach($spec in @($root,$dir,$file)){
  $before=Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($spec))
  $saved=[Convert]::ToBase64String($before)
  $after=Reduced $before
  $oldSd=Raw $before;$newSd=Raw $after
  Need ($oldSd.ControlFlags -eq $newSd.ControlFlags -and $oldSd.DiscretionaryAcl.Count -eq $newSd.DiscretionaryAcl.Count) 'SHAPE_CHANGED'
  for($i=0;$i -lt $oldSd.DiscretionaryAcl.Count;$i++){
   $a=$oldSd.DiscretionaryAcl[$i];$b=$newSd.DiscretionaryAcl[$i]
   Need ($a.SecurityIdentifier.Value -ceq $b.SecurityIdentifier.Value -and $a.AceFlags -eq $b.AceFlags -and $a.AceType -eq $b.AceType -and ($b.AccessMask -band $a.AccessMask) -eq $b.AccessMask) 'ACE_CHANGED'
  }
  # Distinct synthetic group member: observer has read but no direct write.
  $groupBefore=Effective $before $observerBytes ([IntPtr]::Zero) $groupBytes
  $groupAfter=Effective $after $observerBytes ([IntPtr]::Zero) $groupBytes
  Need (($groupBefore -band 6) -eq 6 -and ($groupAfter -band 6) -eq 0 -and ($groupAfter -band 1) -eq 1 -and ($groupAfter -band $groupBefore) -eq $groupAfter) 'GROUP_RESTRICTION'
  $targetBefore=Effective $before $targetBytes ([IntPtr]::Zero) $groupBytes
  $targetAfter=Effective $after $targetBytes ([IntPtr]::Zero) $groupBytes
  Need (($targetBefore -band 6) -eq 6 -and ($targetAfter -band 6) -eq 0 -and ($targetAfter -band 1) -eq 1 -and ($targetAfter -band $targetBefore) -eq $targetAfter) 'COMBINED_RESTRICTION'
  # Same group, real fixture operator token, existing direct full grant.
  $opBefore=Effective $before $null $identity.Token $groupBytes
  $opAfter=Effective $after $null $identity.Token $groupBytes
  Need ($opBefore -eq $opAfter -and ($opAfter -band 0x00060007) -eq 0x00060007) 'OPERATOR_DEPENDENCY'
  $unrelatedBefore=Effective $before $observerBytes ([IntPtr]::Zero) $null
  $unrelatedAfter=Effective $after $observerBytes ([IntPtr]::Zero) $null
  Need ($unrelatedBefore -eq $unrelatedAfter) 'UNRELATED_RIGHTS'
  # Negative: operator whose rights rely solely on the excessive group.
  # The group-only result loses creation, so it must be refused as an operator.
  Need (($groupBefore -band 6) -eq 6 -and ($groupAfter -band 6) -ne 6) 'GROUP_DEPENDENCY_NEGATIVE'
  Need ([Convert]::ToBase64String($before) -ceq $saved) 'BASELINE_MUTATION'
  $count++
 }
 Need ($count -eq 3) 'CASE_COUNT'
 Write-Output 'E26_COMBINED_AUTHZ_MEMORY_PASS objects=3 group_overlap=true dependent_operator_refused=true native_propagation=false host_eligible=false repair_authorized=false'
} finally {$identity.Dispose()}
