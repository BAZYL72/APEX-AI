"""Raw-time ranking, with invalid solutions explicitly excluded."""
from apexline.gui.models import LABELS
import numpy as np


def live_comparison(results,samples,methods=None):
    """Gap to the leader at equivalent normalized lap distance, in seconds.

    Before anyone finishes, the furthest-progressed valid car leads. After a
    finish, the fastest completed valid car leads. Finished gaps are lap-time
    differences; missing/invalid cars never enter the calculation.
    """
    by_method={r.method:r for r in results}
    valid={m:s for m,s in samples.items() if m in by_method and by_method[m].row['valid'] and by_method[m].trajectory}
    finished=[m for m,s in valid.items() if s.finished]
    leader=(min(finished,key=lambda m:by_method[m].trajectory.total_time) if finished else
            max(valid,key=lambda m:valid[m].progress) if valid else None)
    ranks={r.method:i+1 for i,r in enumerate(rank_results(results))} if valid and all(s.finished for s in valid.values()) else {}
    rows={}
    for method in methods or by_method:
        result=by_method.get(method)
        sample=valid.get(method)
        if result is None:
            rows[method]={'status':'Not loaded','time':None,'gap':None,'rank':None}
        elif not result.row['valid'] or result.trajectory is None:
            rows[method]={'status':'Invalid','time':None,'gap':None,'rank':None}
        elif sample is not None:
            reference=by_method[leader].trajectory
            reference_time=float(np.interp(sample.progress/100*reference.length,reference.distances,reference.times))
            rows[method]={'status':'Finished' if sample.finished else 'Running',
                          'time':sample.elapsed,'gap':max(0.,sample.elapsed-reference_time),'rank':ranks.get(method)}
        else:
            rows[method]={'status':'Ready','time':0.,'gap':None,'rank':None}
    return rows


def rank_results(results):
    valid=[r for r in results if r.row['valid'] and r.trajectory is not None]
    return sorted(valid,key=lambda r:r.row['best_lap_time'])


def comparison_summary(results):
    ranked=rank_results(results)
    algorithms=[r for r in ranked if r.method!='centreline']
    if not ranked:
        return 'No valid racing lines available.'
    if not algorithms:
        return f'Centreline: {ranked[0].row["best_lap_time"]:.6f} s simulated lap.'
    best=algorithms[0]
    advantage=best.row['centreline_time']-best.row['best_lap_time']
    spread=ranked[-1].row['best_lap_time']-ranked[0].row['best_lap_time']
    return (f'Fastest valid algorithm: {LABELS[best.method]} | {best.row["best_lap_time"]:.6f} s | '
            f'Advantage over centreline: {advantage:+.6f} s | Valid-lap spread: {spread:.6f} s')
