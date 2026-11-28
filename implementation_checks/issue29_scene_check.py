"""Compare compact scene reads with the complete-history oracle on retained runs."""
from pathlib import Path
import argparse
import hashlib
import json
import statistics
import time

from zombie_sim.storage import History,canonical
from zombie_sim.visualization import VisualizationService


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--times',nargs='+',default=['0','1','5','10','20','40'])
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    # Refuse live WAL input: the evidence must be one closed, immutable ledger.
    wal=Path(str(args.history)+'-wal')
    if wal.exists() and wal.stat().st_size:raise RuntimeError('Use a closed history or private SQLite backup')
    history=History(args.history,read_only=True)
    viz=VisualizationService();results=[]
    try:
        frontier=history.revision
        for at in args.times:
            timing={'full':[],'scene':[]};expected=None
            for repeat in range(3):
                for kind in (('full','scene') if repeat%2==0 else ('scene','full')):
                    start=time.perf_counter()
                    state=viz.project_state(history.state_at(at,frontier),at) if kind=='full' else viz.scene_state(history,at,frontier)
                    bundle=viz.view_bundle(state)
                    encoded=canonical(bundle).encode()
                    timing[kind].append(time.perf_counter()-start)
                    if expected is None:expected=encoded
                    assert encoded==expected,(at,kind,'scene differs from complete-history oracle')
            results.append({'time':at,'revision':bundle['revision'],'bytes':len(expected),'sha256':hashlib.sha256(expected).hexdigest(),
                            'seconds':timing,'medians':{k:statistics.median(v) for k,v in timing.items()},'equal':True})
        assert history.revision==frontier
    finally:history.close()
    report={'history':str(args.history),'frontier':frontier,'results':results,'status':'PASS',
            'scope':'Read-only exact scene equality; shared-host timings, not whole-engine performance'}
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
