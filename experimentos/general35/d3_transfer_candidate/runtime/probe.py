"""One disposable, hosted CPU compatibility check. No LAB actors or data."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.parse import urlsplit
import urllib.request

# https://github.com/ggml-org/llama.cpp/attestations/87479986
BUILD_URL = 'https://github.com/ggml-org/llama.cpp/releases/download/b13733/llama-b13733-bin-ubuntu-x64.tar.gz'
BUILD_SHA = 'c802158d8e14a35c5ea9283627ffef40bcbcb52e5bb67a0584050f3eaa81877e'
MODEL_URL = ('https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/'
             'dd26da440ef0330c47919d1ecae0966d24022222/qwen2.5-1.5b-instruct-q4_k_m.gguf')
MODEL_SHA = '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e'
MODEL_SIZE = 1117320736
CAP = 2304
PROGRAM = 'llama-completion'
CODES = ('periodo', 'territorio', 'unidade', 'variavel', 'sustentada')
# Output syntax only. No decisions, values or reasoning supplied.
GRAMMAR = r'''root ::= "{\"decisoes\":[" choice "," choice "," choice "," choice "],\"justificativa\":\"" prose "\",\"minimo\":" count ",\"deficit\":" count "}"
choice ::= "\"periodo\"" | "\"territorio\"" | "\"unidade\"" | "\"variavel\"" | "\"sustentada\""
count ::= "0" | [1-9] [0-9]{0,8}
prose ::= [^"\\\x00-\x1F]{1,500}
'''
ARGS = ['-m', '/model.gguf', '-t', '2', '-c', '2048', '-b', '128', '-ub', '128',
        '-ngl', '0', '--no-conversation', '--no-display-prompt', '--no-escape',
        '--temp', '0', '--seed', '42', '--no-warmup', '-n', '360', '--grammar', GRAMMAR]
# Fictional public controls, independent of any actual questions or stores.
EXAMPLES = (
    (1021, 100, ['A contagem confirma o mesmo total em 2025.',
                 'A contagem se refere ao município indicado.',
                 'O total conta famílias.', 'O indicador mede população residente.'],
     ('periodo','sustentada','unidade','sustentada')),
    (2457, 120, ['A medida está em pessoas.', 'O total vale para o estado inteiro.',
                 'A variável mede o número de eleitores.', 'O ano de referência é 2018.'],
     ('sustentada','territorio','variavel','sustentada')),
)


def require(ok):
    if not ok:
        raise ValueError('PROBE_STOP')


def pack(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def prompt(case):
    population, capacity, statements, _ = case
    question = dict(fonte=dict(municipio='Exemplo do Vale (fictício)', ano=2018,
                               indicador='População residente', unidade='Pessoas', total=population),
                    afirmacoes=statements, pessoas_por_unidade=capacity)
    system = ('Responda em português. Use só os dados apresentados. Devolva um objeto JSON. '
              'Em decisoes, classifique cada afirmação na ordem. Use sustentada se a fonte a '
              'comprova. Caso contrário, indique a dimensão errada: periodo, territorio, '
              'unidade ou variavel. Em justificativa explique as limitações e o cálculo. '
              'Em minimo informe o menor número de unidades inteiras que atende toda a população. '
              'Em deficit informe quantas pessoas ficariam sem atendimento com uma unidade a menos.')
    return ('<|im_start|>system\n'+system+'<|im_end|>\n<|im_start|>user\n'
            +pack(question).decode()+'<|im_end|>\n<|im_start|>assistant\n')


def grade(case, stdout):
    population, capacity, _, key = case
    raw = stdout.strip().removesuffix(b'[end of text]').strip()
    require(0 < len(raw) <= 4096)
    def unique(pairs):
        require(len(pairs) == len(dict(pairs)))
        return dict(pairs)
    answer = json.loads(raw.decode(), object_pairs_hook=unique)
    require(type(answer) is dict and set(answer)=={'decisoes','justificativa','minimo','deficit'})
    choices, prose = answer['decisoes'], answer['justificativa']
    require(type(choices) is list and len(choices)==4 and all(x in CODES for x in choices))
    require(type(prose) is str and prose.isprintable() and 20 <= len(prose.strip()) <= 1200
            and len(prose.split()) >= 4)
    require(all(type(answer[k]) is int and 0 <= answer[k] <= 10**9 for k in ('minimo','deficit')))
    units = -(-population//capacity)
    return {'correct_concepts':sum(a == b for a,b in zip(choices,key)),
            'minimum_correct':answer['minimo']==units,
            'deficit_correct':answer['deficit']==population-(units-1)*capacity,
            'justification_reviewed':False}


class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        host = target.hostname or ''
        require(target.scheme=='https' and target.port in (None,443) and not target.username
                and not target.password and (host in {'release-assets.githubusercontent.com',
                'objects.githubusercontent.com','github.com','huggingface.co','cdn-lfs.hf.co',
                'cdn-lfs.huggingface.co','cdn-lfs-us-1.hf.co','cdn-lfs-eu-1.hf.co',
                'us.aws.cdn.hf.co','us.gcp.cdn.hf.co','cas-bridge.xethub.hf.co',
                'transfer.xethub.hf.co','transfer.xethub-eu.hf.co'}))
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def download(url, expected, target, limit, exact=False):
    require((url,expected) in {(BUILD_URL,BUILD_SHA),(MODEL_URL,MODEL_SHA)})
    check = sha256()
    size = 0
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Redirects())
    with opener.open(url, timeout=70) as source, target.open('xb') as out:
        print(pack(dict(stage='download',http_status=source.status,
                        length=source.length,model=exact)).decode(),flush=True)
        require(source.status==200)
        while chunk := source.read(2**20):
            size += len(chunk)
            require(size <= limit)
            check.update(chunk)
            out.write(chunk)
    print(pack(dict(stage='integrity',bytes_read=size,hash_match=check.hexdigest()==expected)).decode(),flush=True)
    require(size>0 and (not exact or size==limit) and check.hexdigest()==expected)
    return size


def checked(args, **kwargs):
    return subprocess.run(args, capture_output=True, check=True, timeout=90, **kwargs).stdout


def libraries(archive, dest):
    # Flat staging. No tar paths, links, permissions or other programs extracted.
    bundled = {}
    names = set()
    with tarfile.open(archive, 'r:gz') as bundle:
        files = bundle.getmembers()
        require(len(files)<3000 and sum(f.size for f in files)<2**30)
        for item in files:
            name = Path(item.name).name
            if name != PROGRAM and not re.fullmatch(r'lib[A-Za-z0-9_+.-]+\.so(?:\.\d+)*',name):
                continue
            require(name not in names)
            names.add(name)
            source = bundle.extractfile(item)
            require(source is not None)
            blob = source.read(256*2**20+1)
            require(len(blob)<=256*2**20 and blob[:4]==b'\x7fELF')
            path = dest/name
            path.write_bytes(blob)
            bundled[name] = path
    require(PROGRAM in bundled)
    # Resolve only system objects of the standard Ubuntu x86-64 hosted runner.
    system = Path('/usr/lib/x86_64-linux-gnu')
    loader = 'ld-linux-x86-64.so.2'
    bundled[loader] = system/loader
    queue = list(bundled.values())
    while queue:
        path = queue.pop()
        info = checked(['readelf','-d',str(path)],env={'PATH':'/usr/bin','LC_ALL':'C'}).decode()
        for name in re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',info):
            require(re.fullmatch('[A-Za-z0-9_.+-]+',name) and name not in ('.','..'))
            if name not in bundled:
                path = (system/name).resolve(strict=True)
                require(path.is_file() and path.is_relative_to(system))
                bundled[name] = path
                queue.append(path)
        require(len(bundled)<190)
    return bundled


def image(archive, dest):
    files = libraries(archive,dest)
    out = dest/'base.tar'
    with tarfile.open(out, 'w') as target:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            obj = tarfile.TarInfo('bin/'+name)
            obj.size, obj.mode = len(data), 0o555
            target.addfile(obj, io.BytesIO(data))
    identifier = checked(['docker','image','import',str(out)]).decode().strip()
    require(re.fullmatch('sha256:[a-f0-9]{64}',identifier))
    return identifier,sha256(files[PROGRAM].read_bytes()).hexdigest(),sha256(out.read_bytes()).hexdigest()


def command(model, identifier, question):
    return ['docker','create','--pull=never','--read-only','--network=none','--cap-drop=ALL',
            '--security-opt=no-new-privileges','--user=65534:65534','--pids-limit=64',
            '--memory='+str(CAP)+'m','--memory-swap='+str(CAP)+'m','--cpus=2',
            '--mount','type=bind,source='+str(model)+',target=/model.gguf,readonly',
            '--env','LC_ALL=C','--env','LD_LIBRARY_PATH=/bin',identifier,
            '/bin/ld-linux-x86-64.so.2','/bin/'+PROGRAM,*ARGS,'-p',question]


def run_case(identifier, model, number, case):
    question = prompt(case)
    cid = checked(command(model,identifier,question)).decode().strip()
    require(re.fullmatch('[0-9a-f]{64}',cid))
    peak = 0
    started = time.monotonic()
    try:
        # Only the model is mounted. No repo, host credentials, or access to a network.
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            with subprocess.Popen(['docker','start','-a',cid],stdin=subprocess.DEVNULL,
                                  stdout=out,stderr=err) as proc:
                while proc.poll() is None:
                    if time.monotonic()-started>150:
                        proc.kill()
                        raise TimeoutError
                    for d in ('system.slice/docker-'+cid+'.scope','docker/'+cid):
                        meter = Path('/sys/fs/cgroup')/d/'memory.peak'
                        try:
                            peak = max(peak,int(meter.read_text('ascii')))
                        except (ValueError,OSError):
                            continue
                    time.sleep(.1)
                code = proc.returncode
            out.seek(0)
            err.seek(0)
            raw, diagnostic = out.read(4097),err.read(65536)
        status = json.loads(checked(['docker','inspect','--format','{{json .State}}',cid]))
        record = dict(case=number, seconds=round(time.monotonic()-started,2),
                      peak_mib=(peak+2**20-1)//2**20 if peak else None,
                      exit_code=code,oom=status['OOMKilled'],stdout_bytes=len(raw),
                      prompt_sha256=sha256(question.encode()).hexdigest(),
                      stdout_sha256=sha256(raw).hexdigest(),valid_json_contract=False)
        if code or status['ExitCode'] or status['OOMKilled'] or not 0<len(raw)<=4096:
            # Never emit free text from the process, URL, exception or any environment values.
            record['diagnosis'] = [marker for marker in
                ('error while loading shared libraries','invalid argument','grammar','backend',
                 'out of memory','not found','failed to load','permission denied','unknown option')
                if marker.encode() in diagnostic.lower()]
        else:
            try:
                record.update(grade(case,raw),valid_json_contract=True)
            except (TypeError,ValueError):
                record.update(starts_object=raw.strip().startswith(b'{'),
                              ends_object=raw.strip().removesuffix(b'[end of text]').strip().endswith(b'}'))
        print(pack(record).decode(),flush=True)
        require(record['valid_json_contract'] and not record['oom'] and status['ExitCode']==0)
        return record
    finally:
        checked(['docker','rm','-f',cid])


def main():
    stage = 'HOSTED_ONLY'
    try:
        expected = dict(RUNNER_ENVIRONMENT='github-hosted',RUNNER_OS='Linux',RUNNER_ARCH='X64',
                        GITHUB_REPOSITORY='edmilsonalmeida-ai/general-comandante',
                        GITHUB_REPOSITORY_ID='1389293938',GITHUB_EVENT_NAME='pull_request',
                        GITHUB_RUN_ATTEMPT='1',GITHUB_HEAD_REF='lab/d3-cpu-ensaio35')
        require(all(os.environ.get(k)==v for k,v in expected.items()) and os.getuid()!=0)
        require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            bundle,model = base/'build.tar.gz',base/'weights.gguf'
            stage = 'CPU_ARCHIVE'
            size = download(BUILD_URL,BUILD_SHA,bundle,256*2**20)
            print(pack(dict(build_sha256=BUILD_SHA,archive_bytes=size)).decode(),flush=True)
            stage = 'CPU_IMAGE'
            identifier,exe,root = image(bundle,base)
            try:
                stage = 'MODEL'
                download(MODEL_URL,MODEL_SHA,model,MODEL_SIZE,True)
                model.chmod(0o444)
                print(pack(dict(model_sha256=MODEL_SHA,model_bytes=MODEL_SIZE,exe_sha256=exe,
                                runtime_files_sha256=root,options_sha256=sha256(pack(ARGS)).hexdigest(),
                                memory_cap_mib=CAP)).decode(),flush=True)
                stage = 'INFERENCE'
                rows = [run_case(identifier,model,n,case) for n,case in enumerate(EXAMPLES,1)]
            finally:
                checked(['docker','image','rm',identifier])
        print(pack(dict(status='CPU_PROBE_ONLY',schema_valid=len(rows),
                        concepts=sum(x['correct_concepts'] for x in rows),
                        arithmetic=sum(x['minimum_correct'] and x['deficit_correct'] for x in rows),
                        paid_usd=0,provider_calls=0,windows_tested=False,actor_sessions=0,
                        operational_go=False,semantic_learning_proven=False)).decode())
    except Exception as err:
        code = getattr(err,'code',None)
        print(pack(dict(status='CPU_PROBE_STOP',stage=stage,error=type(err).__name__,
                        http_status=code if type(code) is int else None)).decode())
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
