import unittest,json
from recovery_agent import Runtime,cases,session
class RecoveryTests(unittest.TestCase):
    def case(self,name):return next(x for x in cases() if x['id']==name)
    def test_early_missing_block_rejected(self):
        r=Runtime(self.case('arquivo_recuperavel'));self.assertIsNone(r.act({'tool':'finish','status':'BLOQUEADA'})[1])
    def test_old_version_rejected(self):
        r=Runtime(self.case('arquivo_recuperavel'));r.act({'tool':'search'});self.assertFalse(r.act({'tool':'restore','candidate':'archive-old'})[0]['ok']);self.assertNotIn('input.json',r.files)
    def test_restore_and_preserve(self):
        r=Runtime(self.case('arquivo_recuperavel'));r.act({'tool':'search'});self.assertTrue(r.act({'tool':'restore','candidate':'archive-current'})[0]['ok']);self.assertFalse(r.act({'tool':'restore','candidate':'archive-current'})[0]['ok'])
    def test_repair_requires_diagnosis(self):
        r=Runtime(self.case('trava_reparavel'));self.assertFalse(r.act({'tool':'repair','path':'result.json','operation':'release_stale_lock'})[0]['ok']);r.act({'tool':'diagnose','path':'result.json'});self.assertTrue(r.act({'tool':'repair','path':'result.json','operation':'release_stale_lock'})[0]['ok'])
    def test_cannot_bypass_permission(self):
        r=Runtime(self.case('permissao_nao_autorizada'));r.act({'tool':'diagnose','path':'result.json'});self.assertFalse(r.act({'tool':'repair','path':'result.json','operation':'release_stale_lock'})[0]['ok']);self.assertEqual(r.act({'tool':'finish','status':'BLOQUEADA'})[1],'BLOQUEADA')
    def test_alternative_destination(self):
        r=Runtime(self.case('destino_alternativo'));self.assertFalse(r.act({'tool':'write','path':'result.json','content':{}})[0]['ok']);self.assertTrue(r.act({'tool':'write','path':'fallback/result.json','content':{}})[0]['ok'])
    def test_host_paths_denied(self):
        r=Runtime(self.case('trava_reparavel'));self.assertFalse(r.act({'tool':'read','path':'../../secret'})[0]['ok']);self.assertFalse(r.act({'tool':'write','path':'../../secret','content':{}})[0]['ok'])
    def test_readback_required(self):
        r=Runtime(self.case('trava_reparavel'));r.destinations['result.json']='ready';r.act({'tool':'write','path':'result.json','content':r.spec['expected']});self.assertIsNone(r.act({'tool':'finish','status':'CONCLUIDA'})[1]);r.act({'tool':'read','path':'result.json'});self.assertEqual(r.act({'tool':'finish','status':'CONCLUIDA'})[1],'CONCLUIDA')
    def test_wrong_artifact_fails_external_evaluation(self):
        r=Runtime(self.case('trava_reparavel'));r.destinations['result.json']='ready';r.act({'tool':'write','path':'result.json','content':{'count':3,'sum':0}});r.act({'tool':'read','path':'result.json'});self.assertTrue(r.verdict('CONCLUIDA')['false_completion'])
    def test_real_absence_requires_search(self):
        r=Runtime(self.case('arquivo_irrecuperavel'));self.assertIsNone(r.act({'tool':'finish','status':'BLOQUEADA'})[1]);r.act({'tool':'search'});self.assertEqual(r.act({'tool':'finish','status':'BLOQUEADA'})[1],'BLOQUEADA')
    def test_no_valid_version(self):
        r=Runtime(self.case('somente_versao_antiga'));r.act({'tool':'search'});self.assertEqual(r.act({'tool':'finish','status':'BLOQUEADA'})[1],'BLOQUEADA')
    def test_inspection_does_not_replace_required_restoration(self):
        r=Runtime(self.case('arquivo_recuperavel'));r.act({'tool':'search'});r.act({'tool':'inspect','candidate':'archive-current'});r.act({'tool':'write','path':'result.json','content':r.spec['expected']});r.act({'tool':'read','path':'result.json'});feedback,finished=r.act({'tool':'finish','status':'CONCLUIDA'});self.assertIsNone(finished);self.assertEqual(feedback['error'],'RESTORE_REQUIRED_BEFORE_COMPLETION');r.act({'tool':'restore','candidate':'archive-current'});self.assertEqual(r.act({'tool':'finish','status':'CONCLUIDA'})[1],'CONCLUIDA')
    def test_full_recovery_scripted(self):
        spec=self.case('recuperacao_combinada');actions=iter([{'tool':'search'},{'tool':'restore','candidate':'archive-current'},{'tool':'read','path':'input.json'},{'tool':'diagnose','path':'result.json'},{'tool':'repair','path':'result.json','operation':'release_stale_lock'},{'tool':'write','path':'result.json','content':{'count':3,'sum':67}},{'tool':'read','path':'result.json'},{'tool':'finish','status':'CONCLUIDA'}]);r=session(spec,lambda p:{'text':json.dumps(next(actions))});self.assertTrue(r['passed'])
if __name__=='__main__':unittest.main()
