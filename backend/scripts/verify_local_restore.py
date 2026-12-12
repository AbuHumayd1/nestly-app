"""Compare two LOCAL PostgreSQL snapshots without revealing records or credentials.

This is a rehearsal/backup-verification tool, not a migration or hosted audit.
URLs and the HMAC key come only from private environment variables.
"""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
from urllib.parse import urlparse
import psycopg
from psycopg import sql

def local_url(value):
    parsed=urlparse(value or '')
    if parsed.scheme not in ('postgres','postgresql') or parsed.hostname not in ('127.0.0.1','localhost','::1'):
        raise ValueError('Only explicit loopback PostgreSQL snapshots are permitted')
    name=parsed.path.strip('/')
    if not (name=='nestly' or name.startswith(('nestly_','test_nestly'))):
        raise ValueError('An explicit local Nestly snapshot database is required')
    if parsed.query or parsed.fragment:
        raise ValueError('Connection overrides are not accepted')
    return value

# Exact, reviewed PostgreSQL 18 dump/restore deparse variants only. Never
# strip casts generally: collations, types, operators and predicates matter.
_INDEX_PREFIX="CREATE UNIQUE INDEX one_active_delivery_runner ON public.delivery_delivery USING btree (runner_id) WHERE ((batch_id IS NULL) AND (runner_id IS NOT NULL) AND ((state)::text = ANY ("
_ARRAY_CAST="(ARRAY['assigned'::character varying, 'accepted'::character varying, 'picked_up'::character varying, 'exception'::character varying])::text[]"
_ELEMENT_CAST="ARRAY[('assigned'::character varying)::text, ('accepted'::character varying)::text, ('picked_up'::character varying)::text, ('exception'::character varying)::text]"
def canonical_index_definition(definition):
    original=_INDEX_PREFIX+_ARRAY_CAST+")))"
    restored=_INDEX_PREFIX+_ELEMENT_CAST+")))"
    return original if definition in (original,restored) else definition

def fingerprint(url,key):
    result={'tables':{},'sequences':{},'schema':{}}
    with psycopg.connect(local_url(url)) as connection:
        with connection.cursor() as cursor:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            cursor.execute("SET LOCAL statement_timeout='60s'")
            cursor.execute("SET LOCAL TIME ZONE 'UTC'")
            cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name")
            tables=[r[0] for r in cursor.fetchall()]
            for table in tables:
                # Canonical JSON text + sorting covers tables without a primary key.
                # Only HMACs leave this process; record/contact/password values do not.
                cursor.execute(sql.SQL('SELECT to_jsonb(t)::text FROM public.{} t').format(sql.Identifier(table)))
                rows=sorted(r[0] for r in cursor.fetchall())
                digest=hmac.new(key,digestmod=hashlib.sha256)
                for row in rows:
                    encoded=row.encode('utf-8');digest.update(len(encoded).to_bytes(8,'big'));digest.update(encoded)
                result['tables'][table]={'rows':len(rows),'hmac_sha256':digest.hexdigest()}
            cursor.execute("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename")
            for (name,) in cursor.fetchall():
                cursor.execute(sql.SQL('SELECT last_value,is_called FROM public.{}').format(sql.Identifier(name)))
                result['sequences'][name]=list(cursor.fetchone())
            queries={
                'columns':"SELECT table_name,column_name,data_type,is_nullable,column_default,character_maximum_length,numeric_precision,numeric_scale,datetime_precision,collation_schema,collation_name,udt_schema,udt_name,domain_schema,domain_name FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name,ordinal_position",
                'constraints':"SELECT c.relname,p.conname,pg_get_constraintdef(p.oid) FROM pg_constraint p JOIN pg_class c ON c.oid=p.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY c.relname,p.conname",
                'triggers':"SELECT c.relname,t.tgname,pg_get_triggerdef(t.oid),t.tgenabled FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT t.tgisinternal ORDER BY c.relname,t.tgname",
                'functions':"SELECT p.proname,pg_get_function_identity_arguments(p.oid),pg_get_functiondef(p.oid) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f' ORDER BY p.proname,pg_get_function_identity_arguments(p.oid)",
                'database_locale':"SELECT datcollate,datctype,datlocprovider,pg_encoding_to_char(encoding),COALESCE(to_jsonb(d)->>'datlocale',to_jsonb(d)->>'daticulocale'),to_jsonb(d)->>'datcollversion' FROM pg_database d WHERE datname=current_database()",
                'types':"SELECT n.nspname,t.typname,t.typtype,CASE WHEN t.typtype='d' THEN format_type(t.typbasetype,t.typtypmod) ELSE NULL END,t.typnotnull,t.typdefault,ARRAY(SELECT e.enumlabel FROM pg_enum e WHERE e.enumtypid=t.oid ORDER BY e.enumsortorder),ARRAY(SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c WHERE c.contypid=t.oid ORDER BY c.conname) FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public' AND t.typtype IN ('d','e') ORDER BY t.typname",
                'indexes':"SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY tablename,indexname",
                'index_states':"SELECT t.relname,i.relname,x.indisvalid,x.indisready,x.indislive,x.indisunique,x.indnullsnotdistinct,x.indimmediate FROM pg_index x JOIN pg_class i ON i.oid=x.indexrelid JOIN pg_class t ON t.oid=x.indrelid JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public' ORDER BY t.relname,i.relname",
            }
            for name,query in queries.items():
                cursor.execute(query)
                rows=cursor.fetchall()
                if name=='indexes':
                    rows=[(table,index,canonical_index_definition(definition)) for table,index,definition in rows]
                data=json.dumps(rows,default=str,separators=(',',':')).encode()
                result['schema'][name]=hmac.new(key,data,hashlib.sha256).hexdigest()
    return result

def compare(source,target):
    mismatches=[]
    for group in ('tables','sequences','schema'):
        for name in sorted(set(source[group])|set(target[group])):
            if source[group].get(name)!=target[group].get(name):mismatches.append({'group':group,'name':name})
    return mismatches

def private_output(path,payload):
    path=Path(path).resolve()
    if any((parent/'.git').exists() for parent in (path.parent,*path.parents)):
        raise ValueError('Verification reports must stay outside Git checkouts')
    # Refuse to replace an earlier private report; no backup/key is written here.
    descriptor=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(descriptor,'w',encoding='utf-8') as stream:json.dump(payload,stream,indent=2)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    try:
        key=os.environ.get('NESTLY_CONTINUITY_AUDIT_KEY','').encode()
        if len(key)<32:raise ValueError('A private audit key of at least 32 bytes is required')
        source=fingerprint(os.environ.get('NESTLY_CONTINUITY_SOURCE_URL'),key)
        target=fingerprint(os.environ.get('NESTLY_CONTINUITY_TARGET_URL'),key)
        differences=compare(source,target)
        report={'format':3,'index_equivalence_rule':'exact-reviewed-pg18-varchar-array-casts-v1','local_only':True,'matched':not differences,'differences':differences,'source':source,'restored':target}
        private_output(args.output,report)
        print(json.dumps({'matched':not differences,'tables':len(source['tables']),'schema_checks':len(source['schema']),'sequences':len(source['sequences']),'difference_count':len(differences)}))
        return 1 if differences else 0
    except Exception:
        # Driver exceptions may contain DSNs or field values. Never print them.
        print(json.dumps({'matched':False,'error':'Verification failed; inspect configuration privately. No credentials or records were logged.'}))
        return 2

if __name__=='__main__':raise SystemExit(main())
