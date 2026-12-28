$ErrorActionPreference='Stop'
Set-StrictMode -Version 2.0
if ($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows'){throw 'FIXTURE_ONLY'}
function Need($ok,[string]$code){if(!$ok){throw $code}}
function Bytes($sd){$b=New-Object byte[] $sd.BinaryLength;$sd.GetBinaryForm($b,0);return ,$b}
function Raw([byte[]]$b){return [System.Security.AccessControl.RawSecurityDescriptor]::new($b,0)}
function SidBytes([string]$v){$s=[Security.Principal.SecurityIdentifier]::new($v);$b=New-Object byte[] $s.BinaryLength;$s.GetBinaryForm($b,0);return ,$b}
function EqualBytes([byte[]]$a,[byte[]]$b){return [Convert]::ToBase64String($a) -ceq [Convert]::ToBase64String($b)}
Add-Type @'
using System;using System.Runtime.InteropServices;
public static class E26CombinedNative {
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
   if(!IsValidSecurityDescriptor(sd)||!GetSecurityDescriptorControl(sd,out control,out revision)||revision!=1||(control!=0x8004&&control!=0x8404&&control!=0x9004&&control!=0x9404)||!GetSecurityDescriptorDacl(sd,out present,out acl,out defaulted)||!present||defaulted||acl==IntPtr.Zero||!IsValidAcl(acl)) throw new InvalidOperationException("FIXTURE_SD_INVALID");
   uint rc=SetSecurityInfo(h,1,4u,IntPtr.Zero,IntPtr.Zero,acl,IntPtr.Zero);
   if(rc!=0)throw new InvalidOperationException("FIXTURE_SET_SECURITY_REFUSED");
  } finally {pin.Free();}
 }
}
'@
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


# Only a randomly named synthetic tree on standard disposable hosted Windows.
Need (![string]::IsNullOrWhiteSpace($env:RUNNER_TEMP)) 'TEMP_REQUIRED'
$fixture=Join-Path $env:RUNNER_TEMP ('e26-combined-native-'+[Guid]::NewGuid().ToString('N'))
Need (!(Test-Path -LiteralPath $fixture)) 'COLLISION'
[void](New-Item -ItemType Directory -Path $fixture)
$ph=[IntPtr]::Zero;$rh=[IntPtr]::Zero
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
try {
 $me=$identity.User.Value
 $group='S-1-5-21-1000000001-1000000002-1000000003-42421'
 $target='S-1-5-21-1000000001-1000000002-1000000003-42422'
 $observer='S-1-5-21-1000000001-1000000002-1000000003-42423'
 $groupBytes=SidBytes $group;$targetBytes=SidBytes $target;$observerBytes=SidBytes $observer
 Need ($me -notin @($group,$target,$observer)) 'IDENTITY_COLLISION'
 $allowed=[uint32]0x001200a9;$old=[uint32]0x001201bf
 function Current([string]$p){return ,((Get-Acl -LiteralPath $p).GetSecurityDescriptorBinaryForm())}
 function NewFixtureDirectory([string]$p){[void](New-Item -ItemType Directory -Path $p)}
 function NewFixtureFile([string]$p){[IO.File]::WriteAllText($p,'synthetic')}
 function Rights([byte[]]$sd,[byte[]]$sid,[IntPtr]$token,[byte[]]$member){
  [uint32]$r=0
  for($i=0;$i -le 20;$i++){[uint32]$bit=1 -shl $i;if([E26CombinedAuthz]::Check($sd,$sid,$token,$member,$bit)){$r=$r -bor $bit}}
  return $r
 }
 function Reduce([byte[]]$before,[string]$principal,[int]$expected){
  $sd=Raw $before;$n=0
  foreach($a in $sd.DiscretionaryAcl){
   Need ($a.GetType() -eq [Security.AccessControl.CommonAce] -and !$a.IsCallback -and [int]$a.AceType -eq 0) 'UNSUPPORTED_ACE'
   if($a.SecurityIdentifier.Value -ceq $principal){
    Need (!$a.IsInherited -and [uint32]$a.AccessMask -eq $old) 'NOT_EXPLICIT_ORIGIN'
    $a.AccessMask=[int]($old -band $allowed);$n++
   }
  }
  Need ($n -eq $expected) 'ORIGIN_COUNT'
  return ,(Bytes $sd)
 }
 $parent=Join-Path $fixture 'origin';$outside=Join-Path $fixture 'outside'
 NewFixtureDirectory $parent;NewFixtureDirectory $outside
 $outsideFile=Join-Path $outside 'untouched.txt';NewFixtureFile $outsideFile
 # Protected origin is synthetic only; downstream roots remain unprotected.
 $sd=Raw (Current $parent)
 $sddl='O:'+$sd.Owner.Value+'G:'+$sd.Group.Value+'D:P(A;OICI;FA;;;'+$me+')(A;OICI;FA;;;SY)(A;OICI;0x001200a9;;;'+$observer+')(A;OICINP;0x001201bf;;;'+$group+')(A;OIIO;0x001201bf;;;'+$group+')'
 $sec=New-Object Security.AccessControl.DirectorySecurity
 $sec.SetSecurityDescriptorBinaryForm((Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($sddl))),[Security.AccessControl.AccessControlSections]::Access)
 Set-Acl -LiteralPath $parent -AclObject $sec
 $root=Join-Path $parent 'root';$sibling=Join-Path $parent 'sibling'
 NewFixtureDirectory $root;NewFixtureDirectory $sibling
 $rootAcl=Get-Acl -LiteralPath $root
 $rule=[Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.SecurityIdentifier]::new($target),[Security.AccessControl.FileSystemRights]$old,[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit',[Security.AccessControl.PropagationFlags]::None,[Security.AccessControl.AccessControlType]::Allow)
 $rootAcl.AddAccessRule($rule);Set-Acl -LiteralPath $root -AclObject $rootAcl
 $child=Join-Path $root 'child';NewFixtureDirectory $child
 $nested=Join-Path $child 'nested';NewFixtureDirectory $nested
 $sample=Join-Path $child 'file.txt';NewFixtureFile $sample
 $siblingFile=Join-Path $sibling 'file.txt';NewFixtureFile $siblingFile
 $nodes=@($parent,$root,$child,$nested,$sample,$sibling,$siblingFile)
 $outsideNodes=@($fixture,$outside,$outsideFile)
 $before=@{};$outsideBefore=@{};$effective=@{}
 foreach($p in $nodes){
  $before[$p]=Current $p
  $effective[$p]=@{
   target=(Rights $before[$p] $targetBytes ([IntPtr]::Zero) $groupBytes)
   member=(Rights $before[$p] $observerBytes ([IntPtr]::Zero) $groupBytes)
   operator=(Rights $before[$p] $null $identity.Token $groupBytes)
   observer=(Rights $before[$p] $observerBytes ([IntPtr]::Zero) $null)
  }
 }
 foreach($p in $outsideNodes){$outsideBefore[$p]=Current $p}
 $ph=[E26CombinedNative]::Hold($parent);$rh=[E26CombinedNative]::Hold($root)
 $pb=[E26CombinedNative]::ReadHeld($ph);$rb=[E26CombinedNative]::ReadHeld($rh)
 $explicit=0;$inheritedLeaf=0;$inheritedOnly=0
 $shape=Raw $rb
 Need (([int]$shape.ControlFlags -band 0x1000) -eq 0) 'ROOT_NOT_INHERITED'
 foreach($ace in $shape.DiscretionaryAcl){
  if($ace.SecurityIdentifier.Value -ceq $target -and !$ace.IsInherited -and ([int]$ace.AceFlags -band 3)){$explicit++}
  if($ace.SecurityIdentifier.Value -ceq $group -and $ace.IsInherited){
   if(([int]$ace.AceFlags -band 8) -ne 0){$inheritedOnly++}
   elseif(([int]$ace.AceFlags -band 3) -eq 0){$inheritedLeaf++}
  }
 }
 Need ($explicit -eq 1 -and $inheritedLeaf -eq 1 -and $inheritedOnly -eq 1) 'THREE_ORIGIN_SHAPE'
 Need (($effective[$root].member -band 6) -eq 6) 'BASELINE_GROUP_RIGHTS'
 Need (($effective[$root].target -band 6) -eq 6) 'BASELINE_TARGET_RIGHTS'
 # Preflight in memory: the root operator must retain all required rights.
 # The dependent member is NOT a qualified operator.
 $parentPlan=Reduce $pb $group 2
 $rootPlan=Reduce $rb $target 1
 $opPlanned=Rights $rootPlan $null $identity.Token $groupBytes
 Need ($opPlanned -eq $effective[$root].operator) 'PREFLIGHT_OPERATOR'
 # Read-only counterfactual for EVERY known object, including sibling branch.
 # Do not treat a projected descriptor as evidence of actual propagation.
 function Project([byte[]]$bytes){
  $sd=Raw $bytes
  foreach($ace in $sd.DiscretionaryAcl){
   Need ($ace.GetType() -eq [Security.AccessControl.CommonAce] -and !$ace.IsCallback -and [int]$ace.AceType -eq 0) 'PROJECT_UNSUPPORTED_ACE'
   if($ace.SecurityIdentifier.Value -in @($group,$target)){
    Need ([uint32]$ace.AccessMask -eq $old) 'PROJECT_ORIGIN_MISMATCH'
    $ace.AccessMask=[int]($old -band $allowed)
   }
  }
  return ,(Bytes $sd)
 }
 function InventoryMatches($expected){
  $actual=@($parent)
  $items=@(Get-ChildItem -LiteralPath $parent -Force -Recurse)
  Need ($items.Count -le 32) 'INVENTORY_BOUND'
  foreach($item in $items){
   Need (!(($item.Attributes -band [IO.FileAttributes]::ReparsePoint))) 'INVENTORY_REPARSE'
   $actual+= $item.FullName
  }
  return (@($actual | Sort-Object) -join ';') -ceq (@($expected | Sort-Object) -join ';')
 }
 function RequireRoles($roles,$rightsByNode,$inventoryComplete){
  if(!$inventoryComplete -or @($rightsByNode.Keys).Count -ne $nodes.Count){return $false}
  if (@($roles).Count -ne 3 -or @($roles | Sort-Object -Unique).Count -ne 3){return $false}
  foreach($role in @('operator','runner','service')){
   if($role -notin $roles){return $false}
   foreach($p in $nodes){
    if(!$rightsByNode.ContainsKey($p) -or !$rightsByNode[$p].ContainsKey($role)){return $false}
    $q=$rightsByNode[$p][$role]
    if($q.before -ne $q.after -or ($q.after -band 0x00020001) -ne 0x00020001){return $false}
    if($p -in @($parent,$root,$child,$nested,$sibling) -and ($q.after -band 6) -ne 6){return $false}
   }
  }
  return $true
 }
 Need (InventoryMatches $nodes) 'PREFLIGHT_INVENTORY_DRIFT'
 Need (!(InventoryMatches @($nodes | Where-Object {$_ -ne $siblingFile}))) 'OMITTED_SIBLING_NOT_REFUSED'
 $predicted=@{};$projectedRights=@{};$dependent=@{}
 foreach($p in $nodes){
  $projected=Project $before[$p];$predicted[$p]=$projected
  $op=Rights $projected $null $identity.Token $groupBytes
  $ob=Rights $projected $observerBytes ([IntPtr]::Zero) $null
  $tr=Rights $projected $targetBytes ([IntPtr]::Zero) $groupBytes
  $gr=Rights $projected $observerBytes ([IntPtr]::Zero) $groupBytes
  Need ($op -eq $effective[$p].operator -and $ob -eq $effective[$p].observer) 'PREFLIGHT_RIGHTS_LOST'
  Need (($tr -band $effective[$p].target) -eq $tr -and ($gr -band $effective[$p].member) -eq $gr -and ($tr -band 6) -eq 0 -and ($gr -band 6) -eq 0) 'PREFLIGHT_EXCESS'
  # Role fixtures use the same disposable token deliberately; no claim of
  # three separate real principals or services. Negative substitutes group-only.
  $pair=@{before=$effective[$p].operator;after=$op}
  $projectedRights[$p]=@{operator=$pair;runner=$pair;service=$pair}
  $dependent[$p]=@{operator=$pair;runner=@{before=$effective[$p].member;after=$gr};service=$pair}
 }
 Need (RequireRoles @('operator','runner','service') $projectedRights $true) 'PREFLIGHT_ROLE_FIXTURE'
 Need (!(RequireRoles @('operator','runner') $projectedRights $true)) 'MISSING_SERVICE_NOT_REFUSED'
 Need (!(RequireRoles @('operator','runner','service') $dependent $true)) 'GROUP_DEPENDENT_NOT_REFUSED'
 Need (!(RequireRoles @('operator','runner','service') $projectedRights $false)) 'INCOMPLETE_INVENTORY_NOT_REFUSED'
 # No actual writes have occurred since baseline; fail closed if drift.
 foreach($p in $nodes){Need (EqualBytes (Current $p) $before[$p]) 'PREFLIGHT_BASELINE_DRIFT'}
 foreach($p in $outsideNodes){Need (EqualBytes (Current $p) $outsideBefore[$p]) 'PREFLIGHT_OUTSIDE_DRIFT'}
 Write-Output 'E26_COMBINED_PREFLIGHT_PASS objects=7 missing_service_refused=true group_dependency_refused=true omitted_sibling_refused=true inventory_refused=true roles_simulated=true'
 $touched=$false;$completed=$false
 try {
  $touched=$true
  [E26CombinedNative]::WriteDacl($ph,$parentPlan)
  # Inheritance is performed by Windows, not by manually rewriting descendants.
  $mid=[E26CombinedNative]::ReadHeld($rh)
  $rootPlan=Reduce $mid $target 1
  [E26CombinedNative]::WriteDacl($rh,$rootPlan)
  foreach($p in $nodes){
   $after=Current $p;$oldSd=Raw $before[$p];$newSd=Raw $after
   Need (EqualBytes (Bytes $newSd) $predicted[$p]) 'COUNTERFACTUAL_NATIVE_MISMATCH'
   Need ($oldSd.ControlFlags -eq $newSd.ControlFlags -and $oldSd.DiscretionaryAcl.Count -eq $newSd.DiscretionaryAcl.Count) 'SHAPE_CHANGED'
   for($i=0;$i -lt $oldSd.DiscretionaryAcl.Count;$i++){
    $x=$oldSd.DiscretionaryAcl[$i];$y=$newSd.DiscretionaryAcl[$i]
    Need ($x.SecurityIdentifier.Value -ceq $y.SecurityIdentifier.Value -and $x.AceFlags -eq $y.AceFlags -and $x.AceType -eq $y.AceType) 'ACE_STRUCTURE_CHANGED'
    if($x.SecurityIdentifier.Value -in @($group,$target)){
     Need (($y.AccessMask -band $x.AccessMask) -eq $y.AccessMask -and ($y.AccessMask -band $allowed) -eq $y.AccessMask) 'EXCESS_REMAINS'
    } else {Need ($x.AccessMask -eq $y.AccessMask) 'UNRELATED_MASK_CHANGED'}
   }
   $tr=Rights $after $targetBytes ([IntPtr]::Zero) $groupBytes
   $gr=Rights $after $observerBytes ([IntPtr]::Zero) $groupBytes
   $op=Rights $after $null $identity.Token $groupBytes
   $ob=Rights $after $observerBytes ([IntPtr]::Zero) $null
   Need (($tr -band $effective[$p].target) -eq $tr -and ($gr -band $effective[$p].member) -eq $gr) 'ACCESS_EXPANSION'
   Need (($tr -band 6) -eq 0 -and ($gr -band 6) -eq 0) 'WRITE_REMAINS'
   Need (($tr -band 1) -eq ($effective[$p].target -band 1) -and ($gr -band 1) -eq ($effective[$p].member -band 1)) 'READ_LOST'
   Need ($op -eq $effective[$p].operator -and $ob -eq $effective[$p].observer) 'OPERATOR_OR_OBSERVER_CHANGED'
  }
  foreach($p in $outsideNodes){Need (EqualBytes (Current $p) $outsideBefore[$p]) 'OUTSIDE_SCOPE_CHANGED'}
  $newChild=Join-Path $root 'new-child';NewFixtureDirectory $newChild
  $newFile=Join-Path $newChild 'new.txt';NewFixtureFile $newFile
  Need ([IO.File]::ReadAllText($newFile) -ceq 'synthetic') 'OPERATOR_IO'
  Need (EqualBytes (Current $newChild) (Current $child)) 'NEW_DIR_INHERITANCE'
  Need (EqualBytes (Current $newFile) (Current $sample)) 'NEW_FILE_INHERITANCE'
  Remove-Item -LiteralPath $newChild -Recurse -Force
  Write-Output 'E26_COMBINED_NATIVE_PROPAGATION_MATCH'
  $completed=$true
 } finally {
  if($touched){
   # Restore only original explicit sources; descendants must restore natively.
   [E26CombinedNative]::WriteDacl($ph,$pb)
   [E26CombinedNative]::WriteDacl($rh,$rb)
   Need (EqualBytes ([E26CombinedNative]::ReadHeld($ph)) $pb) 'ORIGIN_ROLLBACK'
   Need (EqualBytes ([E26CombinedNative]::ReadHeld($rh)) $rb) 'ROOT_ROLLBACK'
   foreach($p in $nodes){Need (EqualBytes (Current $p) $before[$p]) 'DESCENDANT_ROLLBACK'}
   foreach($p in $outsideNodes){Need (EqualBytes (Current $p) $outsideBefore[$p]) 'OUTSIDE_ROLLBACK'}
   $restored=Join-Path $root 'restored-child';NewFixtureDirectory $restored
   $restoredFile=Join-Path $restored 'file.txt';NewFixtureFile $restoredFile
   Need (EqualBytes (Current $restored) $before[$child]) 'RESTORED_DIR_INHERITANCE'
   Need (EqualBytes (Current $restoredFile) $before[$sample]) 'RESTORED_FILE_INHERITANCE'
   Write-Output 'E26_COMBINED_NATIVE_ROLLBACK_MATCH'
  }
 }
 Need $completed 'DELTA_NOT_COMPLETE'
 Write-Output 'E26_COMBINED_NATIVE_FIXTURE_PASS nodes=7 outside=3 real_ntfs=true group_simulated=true operator_io=true host_eligible=false repair_authorized=false'
} finally {
 if($rh -ne [IntPtr]::Zero){[E26CombinedNative]::Release($rh)}
 if($ph -ne [IntPtr]::Zero){[E26CombinedNative]::Release($ph)}
 $identity.Dispose()
 Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
