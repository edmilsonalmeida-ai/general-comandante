import os, unittest
from unittest.mock import patch
import recovery_agent,builder_training
class NoSpendTests(unittest.TestCase):
 def test_recovery_blocks_before_network(self):
  with patch.dict(os.environ,{'GENERAL_ALLOW_API_SPEND':'0','DEEPSEEK_API_KEY':'dummy'},clear=False),patch('urllib.request.urlopen') as network:
   with self.assertRaisesRegex(SystemExit,'API_SPEND_DISABLED_BY_USER_POLICY'):recovery_agent.main()
   network.assert_not_called()
 def test_builder_blocks_before_network(self):
  with patch.dict(os.environ,{'GENERAL_ALLOW_API_SPEND':'0','DEEPSEEK_API_KEY':'dummy'},clear=False),patch('urllib.request.urlopen') as network:
   with self.assertRaisesRegex(SystemExit,'API_SPEND_DISABLED_BY_USER_POLICY'):builder_training.main()
   network.assert_not_called()
if __name__=='__main__':unittest.main()
