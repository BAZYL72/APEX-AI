"""Real Tk integration tests. These require a display and are never silently skipped."""
import time
import tkinter as tk
import numpy as np
import pytest
from apexline.gui.app import RacingApp
from apexline.gui.models import RunRequest,LABELS
from apexline.gui.results_loader import ResultsLoader


def pump(app,predicate,timeout=20):
    end=time.perf_counter()+timeout
    timed_out=[]
    def check():
        if predicate():
            app.root.quit()
        elif time.perf_counter()>end:
            timed_out.append(True)
            app.root.quit()
        else:
            app.root.after(5,check)
    app.root.after(0,check)
    app.root.mainloop()
    assert not timed_out,'GUI operation timed out: '+app.status.get()
    app.root.update_idletasks()


@pytest.fixture
def app(monkeypatch,phase3_runs):
    errors=[]
    monkeypatch.setattr('apexline.gui.app.messagebox.showerror',lambda *a,**kw:errors.append(a))
    root=tk.Tk()
    application=RacingApp(root)
    application.test_errors=errors
    root.update()
    pump(application,lambda:application.refresh_id is None and not application.busy)
    yield application
    try:
        exists=root.winfo_exists()
    except tk.TclError:
        exists=False  # The close-during-work test intentionally destroys the interpreter.
    if exists:
        application.close()
        until=time.perf_counter()+10
        while application.worker and time.perf_counter()<until:
            try: root.update()
            except tk.TclError: break
            time.sleep(.005)


def select(app,method='Centreline',source='Run new optimization',track='spielberg',budget=12):
    app.vars['track'].set(track)
    app.vars['method'].set(method)
    app.vars['source'].set(source)
    app.vars['budget'].set(str(budget))
    pump(app,lambda:app.refresh_id is None and not app.busy)


def test_layout_and_centreline_complete_pause_restart(app):
    app.root.geometry('1366x768'); app.root.update()
    for button in app.buttons.values():
        assert button.winfo_rooty()+button.winfo_height()<=app.root.winfo_rooty()+app.root.winfo_height()
    assert app.plots.notebook.index('end')==5
    assert not app.buttons['play'].instate(['disabled'])
    app.vars['speed'].set('20')
    app.play()
    pump(app,lambda:app.animator.elapsed>1)
    app.pause()
    paused=app.animator.elapsed
    positions={key:car.get_xy().copy() for key,car in app.plots.cars.items()}
    for _ in range(4): app.root.update()
    assert app.animator.elapsed==paused
    for key,value in positions.items(): np.testing.assert_array_equal(value,app.plots.cars[key].get_xy())
    app.pause()
    pump(app,lambda:app.animator.state=='finished',timeout=10)
    result=app.results['centreline']
    assert app.animator.elapsed==result.row['best_lap_time']
    assert app.lap_rows.set('centreline','status')=='Finished'
    assert app.frame_id is None
    app.restart()
    assert app.animator.elapsed==0
    app.stop_playback()
    assert app.animator.state=='stopped'
    assert not app.test_errors


@pytest.mark.parametrize('method',['genetic','hill_climbing','annealing'])
def test_each_optimizer_runs_and_plays(app,method):
    select(app,LABELS[method])
    assert app.buttons['play'].instate(['disabled'])
    app.run()
    original=app.worker
    app.run()
    assert app.worker is original
    assert app.buttons['run'].instate(['disabled'])
    pump(app,lambda:not app.busy)
    assert app.results[method].row['evaluations']==12
    assert app.results[method].trajectory
    assert method in app.plots.convergence_lines
    assert len(app.plots.speed.ax.lines)>=2
    app.play()
    assert app.animator.state=='playing' and method in app.plots.cars
    from apexline.gui.lap_animator import format_time
    clock=[0.]
    app.stop_playback()
    app.animator.clock=lambda:clock[0]
    app.play(); clock[0]=1000
    app.cancel_frame(); app.frame()
    assert app.timer.get()==format_time(app.results[method].trajectory.total_time)
    app.stop_playback()
    assert not app.test_errors


def test_saved_four_car_comparison_and_export(app,tmp_path,monkeypatch):
    select(app,'Compare All','Load saved result')
    app.compare()
    pump(app,lambda:not app.busy)
    assert set(app.results)=={'centreline','genetic','hill_climbing','annealing'}
    assert len(app.plots.cars)==4
    assert 'Fastest valid algorithm' in app.summary.get()
    times={r.method:r.trajectory.total_time for r in app.results.values()}
    clock=[0.]
    app.animator.clock=lambda:clock[0]
    app.animator.set_speed(1)
    app.play(); clock[0]=min(times.values())+.00001
    app.cancel_frame(); app.frame()
    assert any(app.lap_rows.set(k,'status')=='Finished' for k in times)
    assert any(app.lap_rows.set(k,'status')!='Finished' for k in times)
    clock[0]=max(times.values())+1
    app.cancel_frame(); app.frame()
    assert app.animator.state=='finished'
    app.plots.visibility['genetic'].set(False); app.plots.toggle()
    assert not app.plots.overlay_lines['genetic'].get_visible()
    import apexline.gui.app as module
    from apexline.gui.results_loader import save_results
    monkeypatch.setattr(module,'save_results',lambda results:save_results(results,tmp_path))
    app.save(); pump(app,lambda:not app.busy)
    assert (app.last_export/'manifest.json').exists()
    loader=ResultsLoader(tmp_path/'empty',tmp_path)
    assert loader.load(loader.discover('spielberg','genetic',seed=0)[0]).trajectory
    assert not app.test_errors


def test_new_compare_budget_seed_and_track_switch(app):
    select(app,'Compare All',budget=8)
    app.compare(); pump(app,lambda:not app.busy)
    assert len(app.results)==4
    for method in ('genetic','hill_climbing','annealing'):
        row=app.results[method].row
        assert row['evaluations']==row['budget']==8 and row['seed']==0
    select(app,'Centreline',track='monza')
    assert set(app.results)=={'centreline'}
    assert app.results['centreline'].row['track']=='monza'
    assert app.animator.elapsed==0
    app.play(); assert app.animator.state=='playing'
    app.stop_playback()
    assert not app.test_errors


def test_invalid_inputs_and_cancellation(app):
    select(app,'Genetic Algorithm',budget=10000)
    app.vars['seed'].set('-1')
    pump(app,lambda:app.refresh_id is None and not app.busy)
    app.run()
    assert app.test_errors and 'Seed' in app.last_error
    app.vars['seed'].set('0')
    pump(app,lambda:app.refresh_id is None and not app.busy)
    app.run()
    pump(app,lambda:'genetic' in app.plots.convergence_lines)
    worker=app.worker
    app.stop_playback()
    assert not worker.stop_event.is_set()
    app.cancel(); pump(app,lambda:not app.busy)
    assert app.results['genetic'].row['status']=='cancelled'
    assert app.results['genetic'].row['evaluations']<10000


def test_close_during_active_task(app):
    select(app,'Simulated Annealing',budget=100000)
    app.run()
    worker=app.worker
    app.close()
    end=time.perf_counter()+10
    while worker.alive and time.perf_counter()<end:
        app.root.update(); time.sleep(.005)
    assert not worker.alive and worker.stop_event.is_set()


def test_interrupted_comparison_has_no_final_winner(app):
    select(app,'Compare All',budget=10000)
    app.run()
    pump(app,lambda:bool(app.plots.convergence_lines))
    app.cancel()
    pump(app,lambda:not app.busy)
    assert 'incomplete' in app.summary.get()
    assert 'Fastest valid algorithm' not in app.summary.get()


def test_algorithm_selection_loads_history_and_enables_actions(app):
    for method in ('genetic','hill_climbing','annealing'):
        select(app,LABELS[method],source='Load saved result')
        assert app.results[method].trajectory is not None
        assert not app.buttons['run'].instate(['disabled'])
        assert not app.buttons['play'].instate(['disabled'])
        assert len(app.plots.convergence_lines[method].get_xdata())==12
        app.plots.notebook.select(2)
        app.root.update_idletasks()
        assert app.plots.convergence_lines[method].get_visible()
    app.vars['seed'].set('4')
    pump(app,lambda:app.refresh_id is None and not app.busy)
    assert app.buttons['play'].instate(['disabled'])
    assert not app.buttons['run'].instate(['disabled'])
    assert 'no matching saved run' in app.status.get().lower()
    app.vars['seed'].set('0')
    pump(app,lambda:app.refresh_id is None and not app.busy)
    # Explicit Run works directly from saved-result browsing.
    app.vars['budget'].set('8')
    pump(app,lambda:app.refresh_id is None and not app.busy)
    app.run()
    pump(app,lambda:not app.busy)
    assert app.vars['source'].get()=='Run new optimization'
    assert app.results['annealing'].row['evaluations']==8


@pytest.mark.parametrize('kwargs',[{'budget':0},{'seed':-1},{'n_control_points':2},{'track':'missing'},{'method':'unknown'},{'constraint_mode':'bad'}])
def test_request_validation(kwargs):
    with pytest.raises(ValueError): RunRequest(**kwargs)


def test_empty_results_start_cleanly(tmp_path):
    loader=ResultsLoader(tmp_path/'raw',tmp_path/'gui')
    assert loader.discover('spielberg','genetic')==[]
    with pytest.raises(ValueError,match='No valid saved'):
        loader.comparison_choices(RunRequest(method='all'))


def test_patch_speed_toggles_road_and_live_panel(app):
    select(app,'Compare All','Load saved result')
    assert len(app.plots.speed_lines)==4
    original=dict(app.plots.speed_lines)
    for method,line in original.items():
        app.plots.speed_visibility[method].set(False)
        app.plots.toggle_speed()
        assert not line.get_visible()
        app.plots.speed_visibility[method].set(True)
        app.plots.toggle_speed()
        assert line.get_visible() and app.plots.speed_lines[method] is line
    app.plots.speed_visibility['centreline'].set(False)
    app.plots.toggle_speed()
    assert all(not artist.get_visible() for artist in app.plots.speed_shading)
    track=app.results['centreline'].track
    np.testing.assert_array_equal(app.plots.road.get_xdata(),np.r_[track.x,track.x[0]])
    assert app.plots.animation.ax.get_aspect()==1
    assert app.plots.road.get_zorder()<min(car.get_zorder() for car in app.plots.cars.values())
    clock=[0.]; app.animator.clock=lambda:clock[0]
    app.animator.set_speed(1); app.play()
    clock[0]=40; app.cancel_frame(); app.frame()
    assert any(float(app.lap_rows.set(m,'gap'))>0 for m in app.results)
    clock[0]=200; app.cancel_frame(); app.frame()
    assert all(app.lap_rows.set(m,'status')=='Finished' for m in app.results)
    fastest=min(app.results,key=lambda m:app.results[m].row['best_lap_time'])
    assert int(app.lap_rows.set(fastest,'rank'))==1
    assert not app.test_errors


def test_patch_numeric_typing_does_not_reload_per_character(app,monkeypatch):
    calls=[]
    monkeypatch.setattr(app.plots,'reset',lambda:calls.append('plots'))
    monkeypatch.setattr(app,'refresh',lambda:calls.append('refresh'))
    for value in ('','3','35','350','3500'):
        app.vars['budget'].set(value)
        app.root.update_idletasks()
    assert calls==[] and app.refresh_id is None
    for key in ('seed','n'):
        for value in ('','3','35'):
            app.vars[key].set(value)
            app.root.update_idletasks()
        assert calls==[]
    pump(app,lambda:app.refresh_id is None)
    assert calls==['plots','refresh']


def test_patch_single_speed_curve_toggle(app):
    assert set(app.plots.speed_lines)=={'centreline'}
    line=app.plots.speed_lines['centreline']
    app.plots.speed_visibility['centreline'].set(False)
    app.plots.toggle_speed()
    assert not line.get_visible()
    app.plots.speed_visibility['centreline'].set(True)
    app.plots.toggle_speed()
    assert line.get_visible()


def test_clean_road_both_tracks_switching_and_playback(app):
    from pathlib import Path
    for track,method in (('spielberg','Centreline'),('monza','Centreline'),
                         ('spielberg','Compare All'),('monza','Compare All')):
        select(app,method,'Load saved result',track=track)
        assert not hasattr(app.plots,'visual_width')
        animator=app.animator
        road=app.plots.road
        dpi=app.plots.animation.figure.dpi
        assert road.get_linewidth()*dpi/72==pytest.approx(10)
        assert road.get_solid_joinstyle()==road.get_solid_capstyle()=='round'
        times={m:r.trajectory.total_time for m,r in app.results.items()}
        evaluations={m:r.row['evaluations'] for m,r in app.results.items()}
        samples={m:r.trajectory.sample(30) for m,r in app.results.items()}
        app.plots.update_cars(samples)
        for m,result in app.results.items():
            line=app.plots.animation_lines[m]
            np.testing.assert_array_equal(line.get_xdata(),np.r_[result.path.x,result.path.x[0]])
            np.testing.assert_array_equal(line.get_ydata(),np.r_[result.path.y,result.path.y[0]])
            assert line.get_linewidth()*dpi/72==pytest.approx(1 if m=='centreline' else 2.5)
            np.testing.assert_allclose(app.plots.cars[m].get_xy()[:3].mean(axis=0),
                                       [samples[m].x,samples[m].y],atol=1e-8)
            assert result.trajectory.total_time==times[m] and result.row['evaluations']==evaluations[m]
        # Marker screen size stays fixed through zoom and full redraw.
        car=app.plots.cars['centreline']
        before=app.plots.animation.ax.transData.transform(car.get_xy())
        ax=app.plots.animation.ax
        lo,hi=ax.get_xlim(); ax.set_xlim(lo,(lo+hi)/2)
        app.plots.animation.canvas.draw()
        after=ax.transData.transform(car.get_xy())
        np.testing.assert_allclose(np.linalg.norm(before[0]-before[1]),np.linalg.norm(after[0]-after[1]),rtol=1e-6)
        ax.set_xlim(lo,hi); app.plots.animation.canvas.draw()
        assert app.plots.road is road and app.animator is animator and not app.busy
        folder=Path('results/clean_road_validation'); folder.mkdir(parents=True,exist_ok=True)
        for marker in app.plots.cars.values(): marker.set_animated(False)
        app.plots.animation.figure.savefig(folder/f'{track}_{method.replace(" ","_")}.png')
        for marker in app.plots.cars.values(): marker.set_animated(True)
        app.plots.animation.canvas.draw()
    assert not app.test_errors
