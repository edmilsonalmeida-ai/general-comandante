import unittest,hashlib,types
from pathlib import Path
from unittest.mock import patch
from scripts import general35_retention_carry_windows as w
from core.ring9_runtime import ROLES
from core.colony_postgres_broker import canonical
class TestCarryNativeReadiness(unittest.TestCase):
    def test_all_new_cli_inventory_fixed_role_and_distinct_process(self):
        channel=w.WindowsCarryRing.__new__(w.WindowsCarryRing)
        channel.ready={r:{'role':r,'actor':'new35-'+format(i+1,'032x'),'public':format(i+1,'064x'),'uid':100+i,'gid':200+i} for i,r in enumerate(ROLES)}
        channel.pids=set(range(10,19));channel.env={};channel.exe='wsl.exe';channel.app='/mnt/c/public';channel.carry_actor=channel.app+'/scripts/general35_retention_carry_actor_cli.py'
        called=[]
        def run(cmd,**kwargs):
            role=cmd[-2];called.append(role)
            self.assertEqual(cmd[-3],'d2-inventory');self.assertIn(channel.carry_actor,cmd)
            self.assertEqual(cmd[cmd.index('--user')+1],w.ACCOUNTS[role]);self.assertEqual(kwargs['input'],b'')
            return types.SimpleNamespace(stdout=canonical({**channel.ready[role],'pid':1000+ROLES.index(role)})+b'\n',stderr=b'')
        with patch.object(w.subprocess,'run',side_effect=run):
            self.assertEqual(channel.d2_inventory(),channel.ready);self.assertEqual(called,list(ROLES))
            with self.assertRaises(PermissionError):channel.d2_inventory()
        self.assertEqual(hashlib.sha256((Path(__file__).resolve().parents[1]/'scripts/general35_retention_carry_actor_cli.py').read_bytes()).hexdigest(),w.CARRY_CLI_PIN)
