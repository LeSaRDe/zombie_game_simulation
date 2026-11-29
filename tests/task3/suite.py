"""Frozen product acceptance catalog and scope validation."""
import hashlib,json,re
from pathlib import Path
from .spec import models,numerics,procedures,evaluation
from .assertions import OPERATORS,POSTCHECKS
ROOT=Path(__file__).resolve().parents[2]
PROFILES={'cpu-core','cpu-training','integration','browser','scale','optional-mid-resume'}
GROUPS={'SPEC','OBS','ACT','NET','TIME','COLLECT','OPT','TRAIN','TUNE','EVAL','EMERGE','ARTIFACT','SERVE','RESOURCE'}

def catalog():return sum((module.cases() for module in [models,numerics,procedures,evaluation]),[])

def audit(cases=None):
    cases=catalog() if cases is None else cases
    if not cases:raise ValueError('empty suite')
    ids=set()
    for c in cases:
        if c['id'] in ids:raise ValueError('duplicate case id '+c['id'])
        ids.add(c['id'])
        if not re.fullmatch(r'T3-[A-Z]+-\d{3}(\.[A-Za-z0-9_.-]+)?',c['id']):raise ValueError('invalid id '+c['id'])
        if not c['requirements'] or any(x not in GROUPS for x in c['requirements']):raise ValueError('unknown requirement')
        if not c['checks'] and not c['postchecks']:raise ValueError('missing assertions')
        if c['profile'] not in PROFILES:raise ValueError('unknown profile')
        if any(x['op'] not in OPERATORS for x in c['checks']):raise ValueError('unknown assertion')
        if any(x not in POSTCHECKS for x in c['postchecks']):raise ValueError('unknown postcheck')
        digest=hashlib.sha256(json.dumps(c['request'],sort_keys=True,allow_nan=False).encode()).hexdigest()
        if digest!=c['fixture_sha256']:raise ValueError('fixture drift')
        json.dumps(c,allow_nan=False)
    expected=set(re.findall(r'^\| (T3-[A-Z]+-\d{3}) \|',(ROOT/'prompts/task_3_test_case_matrix.md').read_text(),re.M))
    product={x for x in expected if '-HARNESS-' not in x}
    actual={x['family'] for x in cases}
    if actual!=product:raise ValueError('family coverage mismatch '+repr({'missing':sorted(product-actual),'unexpected':sorted(actual-product)}))
    return {'product_cases':len(cases),'product_families':len(actual),'harness_families':len(expected-product),'matrix_families':len(expected),
      'profiles':{p:sum(x['profile']==p for x in cases) for p in sorted(PROFILES)}}

def select_cases(cases,profiles=None,ids=None):
    profiles=set(profiles or ['cpu-core'])
    if 'all' in profiles:profiles=PROFILES.copy()
    if profiles-PROFILES:raise ValueError('unknown profile')
    out=[c for c in cases if c['profile'] in profiles and (not ids or any(c['id']==i or c['family']==i for i in ids))]
    if not out:raise ValueError('empty selection')
    return out

if __name__=='__main__':print(json.dumps(audit(),indent=2))
