"""Read-only release schema/data audit; no row payloads or secrets are printed."""
import sys,json,os
from pathlib import Path
sys.path.insert(0,'/app')
import importlib.util
parity = Path(os.environ['DC_RELEASE_PARITY_FILE']) if 'DC_RELEASE_PARITY_FILE' in os.environ else Path(__file__).with_name('release_parity.py')
if not parity.is_file():
 raise RuntimeError('Reviewed release parity helper missing')
spec = importlib.util.spec_from_file_location('reviewed_release_parity', parity)
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)
rp.ROOT = Path('/app')  # The uploaded helper still audits the image's actual API/SQL.
from canonical_schema import canonical_hash
original=json.dumps;definitions=[]
def capture(obj,*args,**kwargs):
 if isinstance(obj,list) and len(obj)==8:definitions.append(obj)
 return original(obj,*args,**kwargs)
rp.json.dumps=capture
try:out=rp.snapshot('--data' in sys.argv)
finally:rp.json.dumps=original
assert len(definitions)==1
out['schema_definitions']=json.loads(json.dumps(definitions[0],default=str))
out['canonical_schema_hash']=canonical_hash(out['schema_definitions'])
Path(sys.argv[1]).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if '--reference' in sys.argv:
 before=json.loads(Path(sys.argv[sys.argv.index('--reference')+1]).read_text())
 keys=['app','migration_files','applied','canonical_schema_hash']
 assert all(out[k]==before[k] for k in keys),'Release source/schema drift'

print('Audited',len(out['app']),'API files,',len(out['applied']),'migrations',flush=True)
