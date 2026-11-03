#!/usr/bin/env python3
"""Run the real upstream SwarmRuntime with a project preset and local-only tools."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.vibe_lab import CACHE,DEFAULT,Lab,read,sha,write


def local_model():
    import httpx
    r=httpx.get('http://127.0.0.1:11434/api/tags',timeout=10,trust_env=False);r.raise_for_status()
    for model in r.json()['models']:
        if model['name']=='qwen2.5:7b':return model
    raise ValueError('Required local qwen2.5:7b is unavailable; no cloud fallback')


def isolated_environment(directory):
    allowed=('PATH','HOME','USER','LOGNAME','TMPDIR','LANG','LC_ALL','SYSTEMROOT')
    env={k:os.environ[k] for k in allowed if k in os.environ}
    env.update(VIBE_TRADING_HOME=str(directory/'runtime'),LANGCHAIN_PROVIDER='ollama',
               LANGCHAIN_MODEL_NAME='qwen2.5:7b',OLLAMA_BASE_URL='http://127.0.0.1:11434',
               OPENAI_API_KEY='ollama-local-placeholder',LANGCHAIN_USE_RESPONSES_API='false',
               LANGCHAIN_MAX_TOKENS='800',LANGCHAIN_TEMPERATURE='0',TIMEOUT_SECONDS='90',MAX_RETRIES='0',
               LANGCHAIN_TRACING_V2='false',LANGSMITH_TRACING='false',DO_NOT_TRACK='1',
               VIBE_TRADING_DISABLE_HTTP_PROXY='true',SWARM_HEARTBEAT_INTERVAL_S='10')
    return env


def execute(a):
    # Upstream hardcodes global dotenv/preset locations. Scope those lookup
    # lists to this invocation; leave the installed package and user files intact.
    import src.providers.llm as provider
    provider._ENV_CANDIDATES=[]
    import src.swarm.presets as presets
    presets.USER_PRESETS_DIR=ROOT/'deploy/vibe_trading/presets'
    from src.config.schema import AgentConfig,MCPServerConfig
    from src.swarm import SwarmRuntime,SwarmStore
    from src.swarm.grounding import extract_symbols_from_user_vars
    import src.swarm.worker as worker
    lock=read(ROOT/'vendor/vibe-trading.lock.json')
    agent_root=Path(worker.__file__).resolve().parents[2]
    verified={}
    for file,h in lock['files'].items():
        if file.startswith('agent/'):
            local=agent_root/file[len('agent/'):]
            if sha(local.read_bytes())!=h:raise ValueError('Installed upstream source differs: '+file)
            verified[file]=h
    lab=Lab(a.directory,a.cache);frozen=lab.check()
    model=local_model()
    if model['digest']!=frozen['model']['digest']:raise ValueError('Local LLM weights changed')
    config=AgentConfig(mcp_servers={'quant':MCPServerConfig(
        command=sys.executable,args=[str(ROOT/'scripts/vibe_quant_mcp.py'),'--directory',str(a.directory),'--cache',str(a.cache)],
        enabled_tools=['get_evidence','submit_policy','run_backtest'],tool_timeout=90,init_timeout=30)})
    variables={'objective':'ทุนจำลอง 10 ล้านบาท กำไร 250000 บาททุกเดือน ขาดทุนจากจุดสูงสุดไม่เกิน 1 ล้านบาท'}
    if extract_symbols_from_user_vars(variables):raise ValueError('Automatic current-market grounding must stay inactive')
    inspection=presets.inspect_preset('quant_kronos_lab')
    write(a.directory/'route.json',inspection)
    store=SwarmStore(a.directory/'swarm')
    runtime=SwarmRuntime(store,max_workers=1,agent_config=config)
    started=time.monotonic()
    def event(e):
        if e.type in ('worker_started','tool_call','task_completed','task_failed','run_completed','run_failed'):
            print(json.dumps(dict(event=e.type,agent=e.agent_id,task=e.task_id),ensure_ascii=False),flush=True)
    run=runtime.start_run('quant_kronos_lab',variables,live_callback=event,include_shell_tools=False)
    while True:
        current=store.load_run(run.id)
        if current.status.value in ('completed','failed','cancelled'):break
        if time.monotonic()-started>1000:
            runtime.cancel_run(run.id)
            raise TimeoutError('Research run exceeded the declared wall-time limit')
        time.sleep(1)
    result=dict(run_id=run.id,status=current.status.value,seconds=time.monotonic()-started,
                package_version=importlib.metadata.version('vibe-trading-ai'),source_revision=lock['revision'],verified_upstream_files=verified,
                model=frozen['model'],provider='ollama-local',max_workers=1,live_orders=False,
                total_input_tokens=current.total_input_tokens,total_output_tokens=current.total_output_tokens,
                tasks=[dict(id=t.id,agent=t.agent_id,status=t.status.value,iterations=t.worker_iterations,error=t.error) for t in current.tasks])
    write(a.directory/'runtime-validation.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)
    if current.status.value!='completed' or not (a.directory/'run-card.json').exists():raise SystemExit(1)
    lab.validate()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',choices=('prepare','run','validate'),required=True)
    p.add_argument('--directory',type=Path,default=DEFAULT)
    p.add_argument('--cache',type=Path,default=CACHE)
    p.add_argument('--isolated-child',action='store_true',help=argparse.SUPPRESS)
    a=p.parse_args();a.directory=a.directory.resolve();a.cache=a.cache.resolve()
    lab=Lab(a.directory,a.cache)
    if a.phase=='prepare':
        model=local_model();f=lab.prepare(model['digest'])
        print(json.dumps(dict(frozen_at=f['created_at'],model=f['model']),ensure_ascii=False))
    elif a.phase=='validate':print(json.dumps(lab.validate(),indent=2))
    elif not a.isolated_child:
        if (a.directory/'runtime-validation.json').exists():raise ValueError('Keep completed or failed run evidence; use a new directory')
        command=[sys.executable,str(Path(__file__).resolve()),'--phase','run','--directory',str(a.directory),'--cache',str(a.cache),'--isolated-child']
        raise SystemExit(subprocess.call(command,env=isolated_environment(a.directory),cwd=ROOT))
    else:execute(a)


if __name__=='__main__':main()
