from types import SimpleNamespace
import numpy as np
from apexline.gui.comparison import rank_results,comparison_summary
from apexline.gui.lap_animator import LapAnimator,LapTrajectory
from apexline.track import Path,geometry


def make_lap(scale,speed):
    x=np.array([0,1,1,0.])*scale; y=np.array([0,0,1,1.])*scale
    ds,s=geometry(x,y,True)
    return LapTrajectory(Path(x,y,ds,s,np.zeros(4),np.zeros(4)),np.full(4,speed),float(ds.sum()/speed))


def test_four_cars_share_clock_and_finish_independently():
    now=[0.]
    laps={name:make_lap(scale,speed) for name,scale,speed in [('centreline',10,2),('genetic',9,3),('hill_climbing',11,4),('annealing',12,3)]}
    animator=LapAnimator(laps,1,lambda:now[0]); animator.play()
    now[0]=11
    samples=animator.tick()
    assert samples['hill_climbing'].finished
    assert not samples['genetic'].finished
    assert samples['hill_climbing'].elapsed==11
    assert samples['hill_climbing'].x==samples['hill_climbing'].y==0
    now[0]=13
    samples=animator.tick()
    assert samples['hill_climbing'].elapsed==11 and samples['genetic'].finished
    assert not samples['centreline'].finished and not samples['annealing'].finished
    now[0]=100
    assert all(s.finished for s in animator.tick().values())
    assert animator.elapsed==20 and animator.state=='finished'


def test_invalid_excluded_from_raw_ranking():
    def r(method,time,objective,valid):
        return SimpleNamespace(method=method,trajectory=object() if valid else None,row={'valid':valid,'best_lap_time':time,'best_value':objective,'centreline_time':20.})
    results=[r('centreline',20,20,True),r('genetic',18,30,True),r('hill_climbing',19,19,True),r('annealing',None,1,False)]
    assert [r.method for r in rank_results(results)]==['genetic','hill_climbing','centreline']
    assert 'Genetic Algorithm' in comparison_summary(results)
    assert '+2.000000' in comparison_summary(results)


def test_live_gaps_progress_finish_and_missing_results():
    from apexline.gui.comparison import live_comparison
    fast=make_lap(9,3)  # 12 s, different length from the 20 s centreline
    slow=make_lap(10,2)
    results=[SimpleNamespace(method=m,trajectory=t,row={'valid':True,'best_lap_time':t.total_time})
             for m,t in [('genetic',fast),('centreline',slow)]]
    results.append(SimpleNamespace(method='annealing',trajectory=None,row={'valid':False,'best_lap_time':None}))
    methods=['centreline','genetic','hill_climbing','annealing']
    rows=live_comparison(results,{'genetic':fast.sample(6),'centreline':slow.sample(6)},methods)
    assert rows['genetic']['gap']==0
    assert abs(rows['centreline']['gap']-2.4)<1e-9
    assert rows['hill_climbing']['status']=='Not loaded'
    assert rows['annealing']['status']=='Invalid'
    rows=live_comparison(results,{'genetic':fast.sample(15),'centreline':slow.sample(15)},methods)
    assert rows['genetic']['time']==12 and rows['genetic']['status']=='Finished'
    assert rows['centreline']['status']=='Running' and rows['centreline']['gap']==6
    rows=live_comparison(results,{'genetic':fast.sample(30),'centreline':slow.sample(30)},methods)
    assert rows['centreline']['gap']==8 and rows['centreline']['rank']==2
    assert rows['genetic']['rank']==1 and rows['annealing']['rank'] is None
