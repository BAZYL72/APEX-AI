import threading
import pytest
from apexline.gui.worker import BackgroundWorker,optimization_task
from apexline.gui.models import RunRequest


def finish(worker):
    worker.start(); worker.thread.join(15)
    assert not worker.alive
    return worker.drain()


@pytest.mark.parametrize('method',['genetic','hill_climbing','annealing'])
def test_actual_optimizer_progress_and_fresh_runs(method):
    request=RunRequest(method=method,budget=10)
    traces=[]
    for _ in range(2):
        events=finish(BackgroundWorker(optimization_task(request)))
        assert not any(k=='error' for k,_ in events)
        assert any(k=='progress' for k,_ in events)
        result=[p for k,p in events if k=='result' and p.method==method][0]
        assert result.row['evaluations']==10 and result.row['valid']
        traces.append(result.history.tolist())
    assert traces[0]==traces[1]


def test_thread_identity_bounded_progress_and_error():
    main=threading.get_ident(); ids=[]
    def task(stop,emit):
        ids.append(threading.get_ident())
        for i in range(1000): emit('progress',i)
        raise ValueError('deliberate test error')
    worker=BackgroundWorker(task)
    events=finish(worker)
    assert ids[0]!=main
    assert [v for k,v in events if k=='progress']==[999]
    assert ('error','deliberate test error') in events
    assert events[-1][0]=='done'


def test_cancel_retains_best_so_far():
    original=optimization_task(RunRequest(method='genetic',budget=500))
    def task(stop,emit):
        def intercept(kind,payload):
            emit(kind,payload)
            if kind=='progress': stop.set()
        original(stop,intercept)
    events=finish(BackgroundWorker(task))
    result=[p for k,p in events if k=='result' and p.method=='genetic'][0]
    assert result.row['valid'] and result.row['status']=='cancelled'
    assert 0<result.row['evaluations']<500
    assert len(result.history)==result.row['evaluations']


def test_pre_cancel_and_duplicate_start():
    worker=BackgroundWorker(optimization_task(RunRequest(method='genetic',budget=10)))
    worker.cancel()
    assert not any(k=='result' for k,_ in finish(worker))
    with pytest.raises(RuntimeError): worker.start()
