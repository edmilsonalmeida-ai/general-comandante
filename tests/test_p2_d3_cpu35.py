"""Local guard tests for a separately gated, disposable CPU probe."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from experimentos.general35.d3_transfer_candidate.runtime import probe as p


class CapacityTests(unittest.TestCase):
    def test_no_local_execution_or_access(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(p,'download') as download, \
                patch.object(p,'checked') as cmd, patch('builtins.print'), self.assertRaises(SystemExit):
            p.main()
        download.assert_not_called()
        cmd.assert_not_called()

    def test_hosted_pull_request_only(self):
        path = Path(__file__).resolve().parents[1]/'.github/workflows/general35-d3-cpu-check.yml'
        source = path.read_text()
        for needle in ('runs-on: ubuntu-24.04','github.event.repository.private == false',
                       "github.head_ref == 'lab/d3-cpu-ensaio35'", 'persist-credentials: false',
                       'github.event.pull_request.head.repo.full_name', "github.run_attempt == '1'"):
            self.assertIn(needle,source)
        for needle in ('secrets.', 'self-hosted', 'pull_request_target', 'workflow_dispatch',
                       'upload-artifact', 'cache@', 'environment:'):
            self.assertNotIn(needle,source)

    def test_pinned_inputs_and_isolation(self):
        self.assertEqual(p.MODEL_SIZE,1834426016)
        self.assertEqual([p.sha256(p.prompt(case).encode()).hexdigest() for case in p.EXAMPLES],[
            '1131cd44e2282685f6578ebf8787dd65376d9a188d1fff526e0daefaaad43a87',
            '0ccefdedb096d78490ee176142949acbf9cee6d4877250fa6e674568701ec5cb'])
        self.assertEqual(p.sha256(p.pack(p.ARGS)).hexdigest(),
                         'ab291662b4bbaf6abe45e7fe1ba07ed593376ee8e9f2086a6a792faf2b83b7a9')
        self.assertNotIn('latest',p.BUILD_URL)
        for v in (p.MODEL_SHA,p.BUILD_SHA):
            self.assertRegex(v,'^[a-f0-9]{64}$')
        with self.assertRaises(ValueError):
            p.download('https://example.invalid/',p.MODEL_SHA,None,p.MODEL_SIZE)
        for url in ('http://github.com/a','https://github.com.example.org/a','https://user@github.com/',
                    'https://us.aws.cdn.hf.co.example.com/', 'https://arbitrary.xethub.hf.co/'):
            with self.assertRaises(ValueError):
                p.Redirects().redirect_request(None,None,302,None,None,url)
        args = p.command('/dummy','image',p.prompt(p.EXAMPLES[0]))
        for value in ('--network=none','--user=65534:65534','--read-only','--cap-drop=ALL',
                      '--security-opt=no-new-privileges','--memory=2304m','--memory-swap=2304m'):
            self.assertIn(value,args)
        self.assertEqual(args.count('--mount'),1)
        self.assertNotIn('docker.sock',str(args))
        self.assertNotIn('85146',str(args))

    def test_controls_separate_format_and_performance(self):
        for ex in p.EXAMPLES:
            pop,cap,_,key = ex
            minimum = -(-pop//cap)
            fake = dict(decisoes=list(key),justificativa='Texto fictício para o teste dos campos.',
                        minimo=minimum,deficit=pop-(minimum-1)*cap)
            ok = p.grade(ex,p.pack(fake)+b' [end of text]\n\n')
            self.assertEqual(ok,dict(correct_concepts=4,minimum_correct=True,deficit_correct=True,
                                     justification_reviewed=False))
            wrong = p.grade(ex,p.pack(dict(fake,deficit=0,decisoes=['periodo']*4)))
            self.assertFalse(wrong['deficit_correct'])
            self.assertLess(wrong['correct_concepts'],4)
            self.assertNotIn(str(list(key)),p.prompt(ex))
            for raw in (b'{}',p.pack(dict(fake,minimo=True)),p.pack(dict(fake,extra=True)),
                        b'{"minimo": 1,'+p.pack(fake)[1:],b'not JSON'):
                with self.assertRaises(ValueError):
                    p.grade(ex,raw)

    def test_invalid_answer_remains_unscored_and_variants_separate(self):
        for value,category in (('ok','length'),('umaexplicacaodemasiadamentecurta','words')):
            self.assertEqual(p.failure_category(p.pack(dict(justificativa=value))),
                             'explanation_'+category)
        bad = dict(variant='original',case=1,valid_json_contract=False)
        good = dict(variant='original',case=2,valid_json_contract=True,minimum_correct=True,
                    deficit_correct=True,correct_concepts=3)
        other = dict(good,variant='explicit')
        result = p.summary([bad,good,other],'original')
        self.assertEqual([result[k] for k in ('attempts','schema_valid','unscored','concepts',
                                               'scored_concepts','arithmetic')],[2,1,1,3,4,1])
        self.assertFalse(result['approved_for_actors'])
        with self.assertRaises(ValueError):
            p.summary([good,other],'explicit')
        for case in p.EXAMPLES:
            self.assertNotEqual(p.prompt(case),p.prose_first(case))
            self.assertNotIn(str(list(case[-1])),p.prose_first(case))

    def test_prose_first_keeps_choices_and_reserves_distinct_questions(self):
        self.assertEqual(p.FIRST_ARGS[:-1],p.ARGS[:-1])
        self.assertEqual(p.FIRST_GRAMMAR.splitlines()[1:],p.GRAMMAR.splitlines()[1:])
        self.assertLess(p.FIRST_GRAMMAR.index('justificativa'),p.FIRST_GRAMMAR.index('decisoes'))
        self.assertEqual(len({p.prose_first(c) for c in p.EXAMPLES+p.HOLDOUT}),4)
        self.assertEqual(len({m[2] for m in p.MODELS}),2)
        for c in p.EXAMPLES+p.HOLDOUT:
            altered = (*c[:3],('sustentada',)*4)
            self.assertEqual(p.prose_first(c),p.prose_first(altered))
            self.assertEqual(len(c[-1]),4)
            self.assertTrue(all(x in p.CODES for x in c[-1]))
            self.assertNotIn('85146',p.prose_first(c))

    def test_template_controls_and_prefix_only(self):
        self.assertEqual(len(p.TEMPLATE_CONTROLS),2)
        for case,minimum,deficit in zip(p.TEMPLATE_CONTROLS,(15,16),(99,1)):
            prompt,args=p.diagnostic_input(case,'q3','template_control')
            changed,other=p.diagnostic_input(case,'q3','template_nonthink')
            self.assertEqual(changed,prompt+p.NONTHINK)
            self.assertEqual(args,other)
            self.assertEqual(args,p.DIAGNOSTIC_ARGS)
            self.assertEqual(args[:-5],p.FIRST_ARGS)
            self.assertNotIn(str(list(case[-1])),prompt)
            fake=dict(decisoes=list(case[-1]),justificativa='Texto fictício para o teste dos campos.',minimo=minimum,deficit=deficit)
            self.assertTrue(p.grade(case,p.pack(fake))['deficit_correct'])
        with self.assertRaises(ValueError):
            p.diagnostic_input(p.EXAMPLES[0],'q3','template_control')
        with self.assertRaises(ValueError):
            p.diagnostic_input(p.TEMPLATE_CONTROLS[0],'q25','template_control')

    def test_prompt_tokens_fail_closed(self):
        example=b"llama_completion: number of tokens in prompt = 2\n 1 -> 'a'\n 2 -> 'b'\n"
        self.assertEqual(p.prompt_tokens(example),(2,p.sha256(p.pack([1,2])).hexdigest()))
        for bad in (b'',example.replace(b'llama_completion:',b'main:'),b"0.00.003.421 I llama_completion: number of tokens in prompt = 2\n0.00.003.422 I 1 -> 'a'\n0.00.003.423 I 2 -> 'b'\n",example+example,example.replace(b"2 ->",b"9999999 ->"),example.replace(b"= 2",b"= 3")):
            with self.assertRaises(ValueError):
                p.prompt_tokens(bad)
