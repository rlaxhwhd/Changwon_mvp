import copy,hashlib,json
OLD="((ARRAY['1101'::character varying, '1102'::character varying, '1201'::character varying, '1202'::character varying])::text[])"
NEW="(ARRAY[('1101'::character varying)::text, ('1102'::character varying)::text, ('1201'::character varying)::text, ('1202'::character varying)::text])"
def canonical_hash(definitions):
 d=copy.deepcopy(definitions)
 # A dropped column consumes attnum in a live DB. pg_restore compacts these holes;
 # retain every column name/type/default and relative order, ignore only holes.
 seen={}
 for row in d[1]:
  key=tuple(row[:2]);seen[key]=seen.get(key,0)+1;row[3]=seen[key]
 for row in d[4]:
  if row[:2]==['dc','academic_student_details']:row[2]=row[2].replace(OLD,NEW)
 for row in d[5]:
  if row[:3]==['dc','clear_confirmed_generation_undo','']:row[3]=row[3].replace('\r\n','\n')
 return hashlib.sha256(json.dumps(d,default=str,ensure_ascii=False).encode()).hexdigest()
