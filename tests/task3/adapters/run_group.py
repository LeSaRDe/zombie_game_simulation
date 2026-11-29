"""Convenient family-group filter over the ordinary immutable-evidence runner."""
import argparse
from tests.task3.suite import catalog
from tests.task3.run_acceptance import main as acceptance

def main():
    p=argparse.ArgumentParser();p.add_argument('--group',action='append',required=True);p.add_argument('--output',required=True);p.add_argument('--profile',action='append');a=p.parse_args()
    families=sorted({c['family'] for c in catalog() if c['family'].split('-')[1] in a.group})
    if not families:raise ValueError('empty group filter')
    args=['--adapter','tests.task3.adapters.production:create_adapter','--output',a.output]
    for family in families:args.extend(['--case',family])
    for profile in a.profile or ['cpu-core']:args.extend(['--profile',profile])
    return acceptance(args)
if __name__=='__main__':raise SystemExit(main())
