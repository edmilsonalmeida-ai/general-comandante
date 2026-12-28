$ErrorActionPreference='Stop'
Set-StrictMode -Version 2.0
if ($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or !$env:RUNNER_TEMP){throw 'FIXTURE_ONLY'}
function Need($ok,[string]$reason){if(!$ok){throw $reason}}
function Bytes($sd){$b=New-Object byte[] $sd.BinaryLength;$sd.GetBinaryForm($b,0);return ,$b}
function Raw([byte[]]$b){return [Security.AccessControl.RawSecurityDescriptor]::new($b,0)}
function EqualBytes([byte[]]$a,[byte[]]$b){return [Convert]::ToBase64String($a) -ceq [Convert]::ToBase64String($b)}
Add-Type @'
using System;using System.Runtime.InteropServices;
public static class E26OriginNative {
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
  IntPtr h=CreateFileW(path,0x00020000u,3u,IntPtr.Zero,3u,0x02200000u,IntPtr.Zero);
  if(h==IntPtr.Zero||h==new IntPtr(-1)) throw new InvalidOperationException("FIXTURE_HOLD_REFUSED");
  AttrTag a;
  if(!GetFileInformationByHandleEx(h,9,out a,(uint)Marshal.SizeOf(typeof(AttrTag)))||(a.Attributes&0x10u)==0||(a.Attributes&0x400u)!=0||a.ReparseTag!=0){CloseHandle(h);throw new InvalidOperationException("FIXTURE_ROOT_TYPE");}
  return h;
 }
 public static void Release(IntPtr h){if(!CloseHandle(h))throw new InvalidOperationException("FIXTURE_CLOSE_REFUSED");}
}
'@

Add-Type @'
using System;
using System.IO;
using System.Runtime.InteropServices;
public static class E26OriginQuery {
 [StructLayout(LayoutKind.Sequential)] struct Mapping { public uint Read,Write,Execute,All; }
 [StructLayout(LayoutKind.Sequential)] struct From { public int Gap; public IntPtr Name; }
 [DllImport("advapi32.dll",ExactSpelling=true,CharSet=CharSet.Unicode)] static extern uint GetInheritanceSourceW(string name,int type,uint info,[MarshalAs(UnmanagedType.Bool)]bool container,IntPtr classes,uint count,IntPtr acl,IntPtr funcs,ref Mapping mapping,IntPtr output);
 [DllImport("advapi32.dll",ExactSpelling=true)] static extern uint FreeInheritedFromArray(IntPtr array,ushort count,IntPtr funcs);
 [DllImport("advapi32.dll",ExactSpelling=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool GetSecurityDescriptorDacl(IntPtr sd,[MarshalAs(UnmanagedType.Bool)]out bool present,out IntPtr acl,[MarshalAs(UnmanagedType.Bool)]out bool defaulted);
 [DllImport("advapi32.dll",ExactSpelling=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool IsValidAcl(IntPtr acl);
 public sealed class Result { public int Gap; public string Kind; }
 static string Normal(string s) {return Path.GetFullPath(s).TrimEnd('\\');}
 public static Result[] Observe(string path,string allowedAncestor,byte[] sd,int count) {
  if(count<1||count>64||sd==null||sd.Length<20||sd.Length>65536)throw new Exception("BOUND");
  GCHandle pin=GCHandle.Alloc(sd,GCHandleType.Pinned);
  IntPtr buffer=IntPtr.Zero; bool populated=false;
  try {
   IntPtr acl;bool present,def;
   if(!GetSecurityDescriptorDacl(pin.AddrOfPinnedObject(),out present,out acl,out def)||!present||def||acl==IntPtr.Zero||!IsValidAcl(acl)||Marshal.ReadInt16(acl,4)!=count)throw new Exception("ACL");
   int stride=Marshal.SizeOf(typeof(From));buffer=Marshal.AllocHGlobal(stride*count);
   for(int i=0;i<stride*count;i++)Marshal.WriteByte(buffer,i,0);
   Mapping map=new Mapping{Read=0x120089,Write=0x120116,Execute=0x1200a0,All=0x1f01ff};
   uint rc=GetInheritanceSourceW(path,1,4,true,IntPtr.Zero,0,acl,IntPtr.Zero,ref map,buffer);
   if(rc!=0)throw new Exception("ORIGIN_API_REFUSED");
   populated=true;
   Result[] output=new Result[count];
   for(int i=0;i<count;i++){
    From x=(From)Marshal.PtrToStructure(IntPtr.Add(buffer,i*stride),typeof(From));
    string kind="UNKNOWN";
    if(x.Gap==0&&x.Name==IntPtr.Zero)kind="EXPLICIT";
    else if(x.Gap>0&&x.Name!=IntPtr.Zero){
     string s=Marshal.PtrToStringUni(x.Name);
     if(s!=null&&s.Length<=1024){
      string current=Normal(path);
      for(int j=0;j<x.Gap&&j<16;j++){current=Path.GetDirectoryName(current);if(String.IsNullOrEmpty(current))break;}
      if(x.Gap<=16&&!String.IsNullOrEmpty(current)&&String.Equals(Normal(s),Normal(current),StringComparison.OrdinalIgnoreCase)){
       kind=String.Equals(Normal(s),Normal(allowedAncestor),StringComparison.OrdinalIgnoreCase)?"APPROVED_ANCESTOR":"OUTSIDE_APPROVED_BOUNDARY";
      }
     }
    }
    output[i]=new Result{Gap=x.Gap,Kind=kind};
   }
   return output;
  } finally {
   if(populated&&FreeInheritedFromArray(buffer,(ushort)count,IntPtr.Zero)!=0){Marshal.FreeHGlobal(buffer);pin.Free();throw new Exception("ORIGIN_FREE_REFUSED");}
   if(buffer!=IntPtr.Zero)Marshal.FreeHGlobal(buffer);
   pin.Free();
  }
 }
}
'@
$fixture=Join-Path $env:RUNNER_TEMP ('e26-origin-boundary-'+[Guid]::NewGuid().ToString('N'))
Need (!(Test-Path -LiteralPath $fixture)) 'COLLISION'
[void](New-Item -ItemType Directory -Path $fixture)
$h=[IntPtr]::Zero;$p=[IntPtr]::Zero;$again=[IntPtr]::Zero
try {
 $parent=Join-Path $fixture 'ancestor'
 [void](New-Item -ItemType Directory -Path $parent)
 $identity=[Security.Principal.WindowsIdentity]::GetCurrent()
 try {$me=$identity.User.Value}finally{$identity.Dispose()}
 $group='S-1-5-21-1000000001-1000000002-1000000003-42421'
 $target='S-1-5-21-1000000001-1000000002-1000000003-42422'
 Need ($me -notin @($group,$target)) 'COLLISION'
 $base=Raw ((Get-Acl -LiteralPath $parent).GetSecurityDescriptorBinaryForm())
 $sddl='O:'+$base.Owner.Value+'G:'+$base.Group.Value+'D:P(A;OICI;FA;;;'+$me+')(A;OICI;FA;;;SY)(A;OICINP;0x001201bf;;;'+$group+')(A;OIIO;0x001201bf;;;'+$group+')'
 $sec=New-Object Security.AccessControl.DirectorySecurity
 $sec.SetSecurityDescriptorBinaryForm((Bytes ([Security.AccessControl.RawSecurityDescriptor]::new($sddl))),[Security.AccessControl.AccessControlSections]::Access)
 Set-Acl -LiteralPath $parent -AclObject $sec
 $root=Join-Path $parent 'runner'
 [void](New-Item -ItemType Directory -Path $root)
 $rootAcl=Get-Acl -LiteralPath $root
 $rule=[Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.SecurityIdentifier]::new($target),[Security.AccessControl.FileSystemRights]0x001201bf,[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit',[Security.AccessControl.PropagationFlags]::None,[Security.AccessControl.AccessControlType]::Allow)
 $rootAcl.AddAccessRule($rule);Set-Acl -LiteralPath $root -AclObject $rootAcl
 # Observation stage: READ_CONTROL only, held handles, no ACL writer.
 $h=[E26OriginNative]::Hold($root);$p=[E26OriginNative]::Hold($parent)
 $before=[E26OriginNative]::ReadHeld($h);$parentBefore=[E26OriginNative]::ReadHeld($p)
 $raw=Raw $before;$n=$raw.DiscretionaryAcl.Count
 $within=[E26OriginQuery]::Observe($root,$parent,$before,$n)
 $outside=[E26OriginQuery]::Observe($root,$root,$before,$n)
 Need ($within.Count -eq $n -and $outside.Count -eq $n) 'COUNT'
 $explicit=0;$inherited=0
 for($i=0;$i -lt $n;$i++){
  $ace=$raw.DiscretionaryAcl[$i]
  if($ace.SecurityIdentifier.Value -ceq $target){
   Need (!$ace.IsInherited -and $within[$i].Gap -eq 0 -and $within[$i].Kind -eq 'EXPLICIT') 'EXPLICIT_SOURCE'
   $explicit++
  }
  if($ace.SecurityIdentifier.Value -ceq $group){
   Need ($ace.IsInherited -and $within[$i].Gap -eq 1 -and $within[$i].Kind -eq 'APPROVED_ANCESTOR' -and $outside[$i].Kind -eq 'OUTSIDE_APPROVED_BOUNDARY') 'INHERITED_SOURCE'
   $inherited++
  }
 }
 Need ($explicit -eq 1 -and $inherited -eq 2) 'THREE_ORIGIN_SHAPE'
 $again=[E26OriginNative]::Hold($root)
 Need ((EqualBytes ([E26OriginNative]::ReadHeld($h)) $before) -and (EqualBytes ([E26OriginNative]::ReadHeld($again)) $before) -and (EqualBytes ([E26OriginNative]::ReadHeld($p)) $parentBefore)) 'OBSERVATION_DRIFT'
 Write-Output 'E26_ORIGIN_BOUNDARY_NATIVE_PASS explicit=1 inherited=2 outside_boundary_refused=true read_control_only=true descriptor_unchanged=true host_eligible=false repair_authorized=false'
} finally {
 if($again -ne [IntPtr]::Zero){[E26OriginNative]::Release($again)}
 if($h -ne [IntPtr]::Zero){[E26OriginNative]::Release($h)}
 if($p -ne [IntPtr]::Zero){[E26OriginNative]::Release($p)}
 Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
