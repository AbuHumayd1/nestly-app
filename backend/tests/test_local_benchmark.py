import json,os,subprocess,sys,time
import psutil,pytest
from scripts.benchmark_local import local_configuration,verify_identity,stop_tree

@pytest.mark.parametrize('host',['remote.example','',None,'127.0.0.1.example'])
def test_benchmark_rejects_remote_or_ambiguous_database(host):
    with pytest.raises(ValueError):local_configuration({'CI':'true','NESTLY_TEST_SEED':'1','POSTGRES_HOST':host,'POSTGRES_PORT':'55439','POSTGRES_USER':'nestly'},'nestly_perf_test')

@pytest.mark.parametrize('name',['nestly','postgres','other_project','nestly_perf_x;DROP DATABASE x'])
def test_benchmark_never_adopts_existing_application_database(name):
    with pytest.raises(ValueError):local_configuration({'CI':'true','NESTLY_TEST_SEED':'1','POSTGRES_HOST':'127.0.0.1','POSTGRES_PORT':'55439','POSTGRES_USER':'nestly'},name)

def test_benchmark_requires_synthetic_opt_in_and_explicit_port():
    for env in [{},{'CI':'true','NESTLY_TEST_SEED':'1','POSTGRES_HOST':'127.0.0.1','POSTGRES_USER':'nestly'}]:
        with pytest.raises(ValueError):local_configuration(env,'nestly_perf_safe')

def test_stale_server_identity_is_never_accepted():
    verify_identity({'nonce':'new','source_digest':'source','pid':123},'new','source')
    for data in [{'nonce':'old','source_digest':'source','pid':123},{'nonce':'new','source_digest':'wrong','pid':123},{'nonce':'new','source_digest':'source'}]:
        with pytest.raises(RuntimeError):verify_identity(data,'new','source')

def test_benchmark_cleanup_stops_descendant_server_not_only_parent(tmp_path):
    marker=tmp_path/'child.pid'
    code="import subprocess,sys,time,pathlib; child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);pathlib.Path(sys.argv[1]).write_text(str(child.pid));time.sleep(60)"
    parent=subprocess.Popen([sys.executable,'-c',code,str(marker)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        for _ in range(100):
            if marker.exists():break
            time.sleep(.05)
        assert marker.exists();child=psutil.Process(int(marker.read_text()))
        stop_tree(parent)
        assert parent.poll() is not None
        assert not child.is_running() or child.status()==psutil.STATUS_ZOMBIE
    finally:
        if parent.poll() is None:stop_tree(parent)
