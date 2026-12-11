"""Run the unchanged acceptance workloads against an identified, fresh local Nestly DB.

No hosted mode. No existing DB overwrites. Fixture tokens stay outside Git.
"""
import argparse,csv,hashlib,json,os,re,secrets,socket,subprocess,sys,threading,time
from pathlib import Path
from urllib.request import urlopen
import psutil,psycopg
from psycopg import sql

WORKLOADS=(('foundation','locustfile.py',100,20,60,10),('marketplace','marketplace_locust.py',500,50,90,10),('checkout','checkout_locust.py',100,10,90,20))
BACKEND=Path(__file__).resolve().parents[1]

def local_configuration(environment,database):
    if environment.get('CI')!='true' or environment.get('NESTLY_TEST_SEED')!='1':raise ValueError('Explicit isolated synthetic opt-in is required')
    if environment.get('POSTGRES_HOST') not in ('127.0.0.1','localhost','::1'):raise ValueError('Only a loopback database is allowed')
    if not environment.get('POSTGRES_PORT') or not environment.get('POSTGRES_USER'):raise ValueError('Explicit local database port/user required')
    if not re.fullmatch(r'nestly_perf_[a-z0-9_]{1,40}',database):raise ValueError('A new nestly_perf_ database name is required')
    return dict(host=environment['POSTGRES_HOST'],port=int(environment['POSTGRES_PORT']),user=environment['POSTGRES_USER'],password=environment.get('POSTGRES_PASSWORD',''),dbname='postgres')

def verify_identity(value,nonce,source):
    if value.get('nonce')!=nonce or value.get('source_digest')!=source or not isinstance(value.get('pid'),int):raise RuntimeError('Wrong benchmark server identity')

def source_digest():
    digest=hashlib.sha256()
    for path in sorted([*BACKEND.rglob('*.py'),BACKEND/'requirements.txt']):
        if '__pycache__' in path.parts:continue
        digest.update(path.relative_to(BACKEND).as_posix().encode());digest.update(path.read_bytes())
    return digest.hexdigest()

def stop_tree(process):
    # psutil retains process creation identity; never enumerate/kill by a broad name.
    try:
        parent=psutil.Process(process.pid);children=parent.children(recursive=True)
    except psutil.NoSuchProcess:return
    parent.terminate()
    for child in children:
        try:child.terminate()
        except psutil.NoSuchProcess:pass
    gone,alive=psutil.wait_procs([parent,*children],timeout=10)
    for child in alive:
        try:child.kill()
        except psutil.NoSuchProcess:pass
    _,alive=psutil.wait_procs(alive,timeout=10)
    if alive:raise RuntimeError('Benchmark process cleanup incomplete')
    process.wait(timeout=5)

def run(database,output):
    environment=os.environ.copy();configuration=local_configuration(environment,database)
    output=Path(output).resolve()
    if any((p/'.git').exists() for p in (output,*output.parents)):raise ValueError('Private benchmark output must be outside Git')
    output.mkdir(parents=True,exist_ok=False)
    work=output/'private-workload';work.mkdir(mode=0o700)
    for _,file,*_ in WORKLOADS:(work/file).write_bytes((BACKEND/file).read_bytes())
    environment.update(POSTGRES_DB=database,DJANGO_DEBUG='0',PYTHONPATH=str(BACKEND),NESTLY_BENCHMARK_NONCE=secrets.token_hex(24),NESTLY_BENCHMARK_SOURCE_DIGEST=source_digest())
    # This fails if the name exists. Never drop/recreate or target an existing DB.
    with psycopg.connect(**configuration,autocommit=True) as connection:connection.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    def command(args,log,cwd=work):
        with (output/log).open('w',encoding='utf8') as stream:
            return subprocess.run([sys.executable,*args],cwd=cwd,env=environment,stdout=stream,stderr=subprocess.STDOUT,creationflags=flags).returncode
    for args,log in [([str(BACKEND/'manage.py'),'migrate','--noinput'],'migrate.txt'),(['-m','scripts.seed_marketplace'],'seed-marketplace.txt'),(['-m','scripts.seed_checkout'],'seed-checkout.txt')]:
        if command(args,log):raise RuntimeError('Local fixture preparation failed; inspect private log')
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    origin=f'http://127.0.0.1:{port}';results=[];samples=[];done=threading.Event()
    def monitor():
        while not done.wait(1):samples.append({'available_bytes':psutil.virtual_memory().available,'cpu_percent':psutil.cpu_percent()})
    monitor_thread=threading.Thread(target=monitor,daemon=True);monitor_thread.start()
    with (output/'server.txt').open('w',encoding='utf8') as stream:
        server=subprocess.Popen([sys.executable,'-m','uvicorn','scripts.benchmark_asgi:application','--host','127.0.0.1','--port',str(port),'--workers','2','--timeout-keep-alive','30','--no-access-log'],cwd=BACKEND,env=environment,stdout=stream,stderr=subprocess.STDOUT,creationflags=flags)
        try:
            for attempt in range(60):
                if server.poll() is not None:raise RuntimeError('Local benchmark server exited')
                try:
                    identity=json.loads(urlopen(origin+'/__nestly_local_benchmark__/',timeout=2).read())
                    verify_identity(identity,environment['NESTLY_BENCHMARK_NONCE'],environment['NESTLY_BENCHMARK_SOURCE_DIGEST']);break
                except (OSError,ValueError):time.sleep(1)
            else:raise RuntimeError('Identified local server readiness failed')
            for name,file,users,rate,duration,stop in WORKLOADS:
                verify_identity(json.loads(urlopen(origin+'/__nestly_local_benchmark__/',timeout=2).read()),environment['NESTLY_BENCHMARK_NONCE'],environment['NESTLY_BENCHMARK_SOURCE_DIGEST'])
                prefix=str(output/name)
                code=command(['-m','locust','-f',file,'--headless','-u',str(users),'-r',str(rate),'-t',f'{duration}s','--host',origin,'--csv',prefix,'--exit-code-on-error','1','--stop-timeout',str(stop)],name+'.txt')
                gate=command([str(BACKEND/'scripts/check_load.py'),prefix+'_stats.csv'],name+'-gate.txt')
                with open(prefix+'_stats.csv',encoding='utf-8-sig',newline='') as handle:row=next(r for r in csv.DictReader(handle) if r['Name']=='Aggregated')
                results.append(dict(workload=name,users=users,duration_seconds=duration,requests=int(row['Request Count']),failures=int(row['Failure Count']),p95_ms=float(row['95%']),runner_exit=code,gate_exit=gate))
                (output/'progress.json').write_text(json.dumps(results,indent=2),encoding='utf8')
            integrity=command(['-m','scripts.check_checkout_integrity'],'checkout-integrity.txt')
            if source_digest()!=environment['NESTLY_BENCHMARK_SOURCE_DIGEST']:raise RuntimeError('Backend source changed during benchmark')
        finally:
            stop_tree(server);done.set();monitor_thread.join(timeout=3)
    report={'source_digest':environment['NESTLY_BENCHMARK_SOURCE_DIGEST'],'identified_server':True,'process_tree_stopped':True,'workloads':results,'integrity_exit':integrity,'minimum_available_ram':min((s['available_bytes'] for s in samples),default=None),'maximum_host_cpu_percent':max((s['cpu_percent'] for s in samples),default=None)}
    (output/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report))
    return int(integrity!=0 or any(r['gate_exit'] or r['runner_exit'] for r in results))

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',required=True);parser.add_argument('--output',required=True);args=parser.parse_args()
    try:return run(args.database,args.output)
    except Exception:
        print('Local benchmark failed; inspect private logs. No connection details are printed.');return 2
if __name__=='__main__':raise SystemExit(main())
