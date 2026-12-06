import numpy as np
import pytest
from apexline.track import Path,geometry
from apexline.gui.lap_animator import LapTrajectory,LapAnimator
from apexline.baselines import load_processed_track
from apexline.vehicle import VehicleModel


def trajectory(closed=True,speeds=None):
    x=np.array([0.,10.,10.,0.]); y=np.array([0.,0.,10.,10.])
    ds,s=geometry(x,y,closed)
    path=Path(x,y,ds,s,np.zeros(4),np.zeros(4),closed)
    v=np.array([2.,8.,4.,1.] if speeds is None else speeds)
    sums=v+np.roll(v,-1) if closed else v[:-1]+v[1:]
    return LapTrajectory(path,v,float(np.sum(2*ds/sums)))


class Clock:
    now=0.
    def __call__(self): return self.now


@pytest.mark.parametrize('closed',[True,False])
def test_endpoints_mid_segment_and_timing(closed):
    lap=trajectory(closed)
    assert (lap.sample(0).x,lap.sample(0).y)==(0,0)
    first=lap.sample(lap.times[1]/2)
    assert first.x==pytest.approx(5) and first.y==0
    assert first.speed_kmh==pytest.approx(18)
    end=lap.sample(lap.total_time+10)
    assert (end.x,end.y)==((0,0) if closed else (0,10))
    assert end.progress==100 and end.finished and end.elapsed==lap.total_time
    assert end.distance==lap.length
    assert abs(lap.segment_times.sum()-lap.total_time)<1e-6
    if closed:
        closing=lap.sample((lap.times[-2]+lap.total_time)/2)
        assert closing.x==0 and closing.y==pytest.approx(5)


def test_variable_speed_half_time_not_half_distance():
    lap=trajectory()
    assert lap.sample(lap.total_time/2).distance!=pytest.approx(lap.length/2)
    fast=lap.sample(2).distance-lap.sample(1).distance
    slow=lap.sample(9).distance-lap.sample(8).distance
    assert fast>slow
    with pytest.raises(ValueError): lap.sample(float('nan'))


@pytest.mark.parametrize('rate',[1,2,5,10,20])
def test_clock_pause_resume_restart_and_exact_finish(rate):
    clock=Clock(); lap=trajectory()
    animator=LapAnimator({'a':lap},rate,clock)
    animator.play(); clock.now=.1
    assert animator.tick()['a'].elapsed==pytest.approx(.1*rate)
    animator.pause(); paused=animator.elapsed
    clock.now=100
    assert animator.tick()['a'].elapsed==paused
    animator.play(); clock.now=100.2
    assert animator.tick()['a'].elapsed==pytest.approx(paused+.2*rate)
    animator.set_speed(1); clock.now=100.3
    assert animator.tick()['a'].elapsed==pytest.approx(paused+.2*rate+.1)
    clock.now=1000
    assert animator.tick()['a'].elapsed==lap.total_time
    assert animator.state=='finished'
    animator.restart()
    assert animator.elapsed==0 and animator.state=='ready'
    animator.play(); clock.now+=.1
    assert animator.tick()['a'].elapsed==pytest.approx(.1)
    animator.stop()
    assert animator.elapsed==0 and animator.state=='stopped'


def test_irregular_frames_do_not_drift():
    clock=Clock(); lap=trajectory()
    animator=LapAnimator({'a':lap},5,clock)
    animator.play()
    for now in (.03,.11,.12,.19,.41,1.0):
        clock.now=now
        animator.tick()
    assert animator.elapsed==pytest.approx(5,abs=1e-12)
    with pytest.raises(ValueError): animator.set_speed(0)
    with pytest.raises(ValueError): LapAnimator({})


@pytest.mark.parametrize('name',['spielberg','monza'])
def test_real_vehicle_timing(name):
    vehicle=VehicleModel(); track=load_processed_track(name,vehicle)
    path=track.path_from_offsets(np.zeros(24))
    lap=LapTrajectory.from_vehicle(path,vehicle)
    assert abs(lap.segment_times.sum()-vehicle.lap_time(path))<1e-6
    assert np.ptp(lap.speeds)>10


def test_malformed_profile_and_inconsistent_time():
    lap=trajectory()
    x=lap.points[:,0]; y=lap.points[:,1]
    ds,s=geometry(x,y,True)
    path=Path(x,y,ds,s,np.zeros(4),np.zeros(4))
    for speeds,time in [(np.ones(3),10),(np.full(4,np.nan),10),(np.zeros(4),10),(np.ones(4),1)]:
        with pytest.raises(ValueError): LapTrajectory(path,speeds,time)
