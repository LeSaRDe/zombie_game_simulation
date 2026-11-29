"""Read-only suite/source-pin/coverage audit."""
import argparse,json
from .suite import audit,catalog
from .run_acceptance import verify_sources,verify_evidence

def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence');a=p.parse_args()
    if a.evidence:print(json.dumps({'verified_evidence_files':verify_evidence(a.evidence)}))
    else:print(json.dumps({**audit(catalog()),'verified_source_files':verify_sources()},indent=2))
if __name__=='__main__':main()
