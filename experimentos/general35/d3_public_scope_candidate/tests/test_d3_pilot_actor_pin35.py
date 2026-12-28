"""Verify fixed actor module pins without keys, subprocess or network."""
import ast,hashlib,unittest
from pathlib import Path
class ActorPins(unittest.TestCase):
    def test_ten_exact_mapped_source_pins(self):
        candidate=Path(__file__).resolve().parents[1]
        root=candidate.parents[2]
        source=candidate/'scripts/general35_g4_pilot_actor_cli.py'
        tree=ast.parse(source.read_bytes())
        values={a.targets[0].id:ast.literal_eval(a.value) for a in tree.body if isinstance(a,ast.Assign)
                and len(a.targets)==1 and isinstance(a.targets[0],ast.Name)}
        self.assertEqual(values['ROLE'],'forrageiras')
        self.assertEqual(len(values['MODULES']),10)
        self.assertEqual(len({v[0] for v in values['MODULES']}),10)
        for name,rel,pin in values['MODULES']:
            self.assertEqual(rel,name.replace('.','/')+'.py')
            p=(candidate/rel if (candidate/rel).is_file() else root/rel)
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),pin)
        self.assertEqual(hashlib.sha256((root/'scripts/general35_ring9_actor_cli.py').read_bytes()).hexdigest(),values['ACTOR_PIN'])
if __name__=='__main__':unittest.main(verbosity=2)
