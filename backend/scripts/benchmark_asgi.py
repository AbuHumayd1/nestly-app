"""Identified local-only ASGI adapter. Never configure this as a hosted entrypoint."""
import json,os
if os.getenv('CI')!='true' or os.getenv('NESTLY_TEST_SEED')!='1' or os.getenv('POSTGRES_HOST') not in ('127.0.0.1','localhost','::1'):
    raise RuntimeError('Benchmark adapter is restricted to explicit local synthetic runs')
nonce=os.environ['NESTLY_BENCHMARK_NONCE']
source=os.environ['NESTLY_BENCHMARK_SOURCE_DIGEST']
from config.asgi import application as django_application
async def application(scope,receive,send):
    if scope['type']=='http' and scope['path']=='/__nestly_local_benchmark__/':
        body=json.dumps({'nonce':nonce,'source_digest':source,'pid':os.getpid()}).encode()
        await send({'type':'http.response.start','status':200,'headers':[(b'content-type',b'application/json'),(b'cache-control',b'no-store')]})
        await send({'type':'http.response.body','body':body});return
    return await django_application(scope,receive,send)
