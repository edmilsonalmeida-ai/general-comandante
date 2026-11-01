"""Install official Codex CLI locally for GENERAL; never starts model inference."""
import json,os,re,shutil,subprocess,sys
from pathlib import Path

def run(command,timeout=30):
    env=dict(os.environ)
    for key in ['OPENAI_API_KEY','OPENAI_BASE_URL','CODEX_API_KEY','CODEX_ACCESS_TOKEN']:env.pop(key,None)
    return subprocess.run(command,env=env,capture_output=True,text=True,timeout=timeout)
def main():
    if os.name!='nt':raise SystemExit('WINDOWS_REQUIRED')
    node=shutil.which('node')
    if not node:raise SystemExit('NODE_MISSING')
    npm=Path(node).parent/'node_modules'/'npm'/'bin'/'npm-cli.js'
    if not npm.is_file():raise SystemExit('NPM_CLI_MISSING')
    root=Path(os.environ['LOCALAPPDATA'])/'GENERAL';tools=root/'tools'/'codex';wrapper=tools/'node_modules'/'@openai'/'codex'/'bin'/'codex.js'
    root.mkdir(parents=True,exist_ok=True)
    installed_now=False
    if not wrapper.is_file():
        version=run([node,str(npm),'view','@openai/codex','version'],60)
        value=version.stdout.strip()
        if version.returncode!=0 or not re.fullmatch(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?',value):raise SystemExit('OFFICIAL_PACKAGE_VERSION_UNAVAILABLE')
        result=run([node,str(npm),'install','--prefix',str(tools),'--no-audit','--no-fund','@openai/codex@'+value],240)
        if result.returncode!=0:raise SystemExit('CODEX_INSTALL_FAILED_NO_INFERENCE')
        installed_now=True
    if not wrapper.is_file():raise SystemExit('OFFICIAL_CODEX_WRAPPER_NOT_FOUND')
    command=[node,str(wrapper),'-c','forced_login_method="chatgpt"','-c','model_provider="openai"']
    version=run([node,str(wrapper),'--version'])
    status=run(command+['login','status'])
    output=(status.stdout+status.stderr).lower()
    authenticated=status.returncode==0 and 'chatgpt' in output
    # Never change global user config or export credentials. Restrict auth on each invocation.
    source=Path(__file__).resolve().parent
    for filename in ['resource_policy.py','resource_gateway.py','activate_codex.py']:
        origin=source/filename;destination=root/filename
        if origin.is_file() and origin.resolve()!=destination.resolve():shutil.copyfile(origin,destination)
    client_source=source.parents[1]/'scripts'/'general_deepseek.py'
    if client_source.is_file():shutil.copyfile(client_source,root/'general_deepseek.py')
    secret=os.environ.get('GENERAL_DEEPSEEK_API_KEY') or os.environ.get('DEEPSEEK_API_KEY')
    key_file=root/'deepseek_key.dpapi'
    if secret:
        sys.path.insert(0,str(root))
        from resource_gateway import protect
        encrypted=protect(secret.encode())
        if protect(encrypted,decrypt=True)!=secret.encode():raise SystemExit('DPAPI_CHECK_FAILED')
        key_file.write_bytes(encrypted)
    existing=json.loads((root/'resources.json').read_text(encoding='utf-8')) if (root/'resources.json').is_file() else {}
    ledger=Path(os.environ['RUNNER_TOOL_CACHE'])/'general-completion-research'/'ledger.jsonl' if os.environ.get('RUNNER_TOOL_CACHE') else Path(existing.get('ledger_path',str(root/'ledger.jsonl')))
    if not ledger.is_file():raise SystemExit('RECONCILE_RESEARCH_LEDGER_FIRST')
    launcher=root/'ATIVAR_CODEX_PLUS.cmd'
    args=subprocess.list2cmdline(command+['login'])
    check=subprocess.list2cmdline(command+['login','status'])
    launcher.write_text('@echo off\r\nset OPENAI_API_KEY=\r\nset OPENAI_BASE_URL=\r\nset CODEX_API_KEY=\r\nset CODEX_ACCESS_TOKEN=\r\n'+args+'\r\n'+check+'\r\n'+subprocess.list2cmdline([sys.executable,str(root/'activate_codex.py')])+'\r\npause\r\n',encoding='utf-8')
    configuration={'system':'GENERAL','codex_command':command,'codex_installed':True,'codex_authenticated_chatgpt':authenticated,'codex_ready':authenticated,'codex_role':'only_after_normal_agent_failure_or_evidenced_difficulty','allow_api_key_fallback':False,'auto_purchase':False,'deepseek_use_existing_credit':True,'deepseek_mission_cap_usd':.05,'deepseek_month_cap_usd':5.,'login_launcher':str(launcher),'inference_calls':0,'ledger_path':str(ledger),'deepseek_credentials_configured':key_file.is_file(),'gateway':str(root/'resource_gateway.py')}
    (root/'resources.json').write_text(json.dumps(configuration,ensure_ascii=False,indent=2),encoding='utf-8')
    receipt={'codex_installed':True,'installed_now':installed_now,'version':version.stdout.strip(),'auth_mode':'chatgpt' if authenticated else 'login_required','codex_ready':authenticated,'config_path':str(root/'resources.json'),'login_launcher':str(launcher),'inference_calls':0,'deepseek_credentials_configured':key_file.is_file(),'gateway_installed':(root/'resource_gateway.py').is_file()}
    print(json.dumps(receipt,ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
