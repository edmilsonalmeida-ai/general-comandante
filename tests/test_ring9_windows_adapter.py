"""Offline launcher shape and authority guards; never starts WSL or connects to a real DB."""
import unittest, json
from unittest.mock import patch
from pathlib import Path
from scripts import general35_ring9_windows as w
from scripts import general35_ring9_actor_cli as a
from core.colony_postgres_broker import canonical

class WindowsAdapterTests(unittest.TestCase):
    def test_local_windows_path(self):
        self.assertEqual(w.linux_path(r'C:\Users\User\LAB Temp'),' /mnt/c/Users/User/LAB Temp'.strip())
        for bad in (r'\\server\share\x',r'C:relative',r'C:\a\..\b','x'):
            with self.subTest(bad=bad),self.assertRaises(PermissionError):w.linux_path(bad)
    def test_every_process_uses_existing_non_root_account(self):
        x=w.WindowsRing.__new__(w.WindowsRing);x.exe='wsl.exe';x.actor='/mnt/c/operator/entry.py'
        for role in w.ROLES:
            command=x.command(role,'inventory')
            self.assertEqual(command[command.index('--user')+1],w.ACCOUNTS[role])
            self.assertEqual(command[command.index('--cd')+1],w.actor_home(role))
            self.assertNotIn('root',command)
            self.assertIn('--exec',command)
        with self.assertRaises(PermissionError):x.command('root','session')
        with self.assertRaises(PermissionError):x.command('general','shell')
    def test_inventory_rejects_unknown_fields_or_identity(self):
        record={'role':'general','actor':'new35-'+'a'*32,'public':'b'*64,'uid':101,'gid':101,'pid':123}
        raw=canonical(record)+b'\n';self.assertEqual(w.policy_inventory(raw,'general'),record)
        for q in ({**record,'secret':'denied'},{**record,'uid':0},{**record,'role':'vigia'},{**record,'pid':True}):
            with self.assertRaises(PermissionError):w.policy_inventory(canonical(q)+b'\n','general')
    def test_actor_denies_root_or_non_wsl_before_signer(self):
        with patch.object(a.os,'geteuid',return_value=0):
            with self.assertRaises(PermissionError):a.validate_user('general')
        with self.assertRaises(PermissionError):a.validate_user('root')
    def test_real_launch_guard(self):
        # No construction of a subprocess or host connection without protected environment.
        with patch.dict(w.os.environ,{'RING35_MODE':'PREFLIGHT_ONLY','PGHOST':'fixture','PGPASSWORD':'fixture'},clear=True),patch.object(w,'WindowsRing',side_effect=AssertionError('denied before launch')),patch.object(w,'connect_host',side_effect=AssertionError('denied before network')):
            self.assertEqual(w.launch(),1)
if __name__=='__main__':unittest.main()
