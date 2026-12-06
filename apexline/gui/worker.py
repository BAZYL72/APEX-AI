"""Bounded, coalesced thread communication. This module never imports Tk."""
import logging
import queue
import threading
import time
import numpy as np
from experiments.experiment_config import METHODS,current_snapshot
from experiments.experiment_runner import objects_for
from apexline.gui.models import build_result,centreline


class BackgroundWorker:
    def __init__(self,task):
        self.task=task
        self.stop_event=threading.Event()
        self.events=queue.Queue(maxsize=16)
        self.progress=queue.Queue(maxsize=1)
        self.thread=threading.Thread(target=self._run,name='racing-line-worker',daemon=False)

    def start(self):
        self.thread.start()

    @property
    def alive(self):
        return self.thread.is_alive()

    def cancel(self):
        self.stop_event.set()

    def emit(self,kind,payload):
        if kind=='progress':
            try:
                self.progress.get_nowait()
            except queue.Empty:
                pass
            self.progress.put_nowait((kind,payload))
        else:
            self.events.put((kind,payload))

    def _run(self):
        try:
            self.task(self.stop_event,self.emit)
        except Exception as exc:
            logging.getLogger(__name__).exception('Background task failed')
            self.emit('error',str(exc))
        finally:
            self.emit('done',{'cancelled':self.stop_event.is_set()})

    def drain(self):
        messages=[]
        for channel in (self.progress,self.events):
            while True:
                try:
                    messages.append(channel.get_nowait())
                except queue.Empty:
                    break
        return messages


def optimization_task(request):
    def task(stop,emit):
        snapshot=current_snapshot()
        if stop.is_set():
            return
        emit('result',centreline(request,snapshot))
        for method in request.methods:
            if stop.is_set():
                break
            spec=request.spec(method,snapshot)
            _,_,fitness=objects_for(spec)
            started=time.perf_counter()
            last=[0.]
            optimiser=None
            def progress(evaluations,best):
                now=time.perf_counter()
                if now-last[0]>=.15 or evaluations==request.budget:
                    last[0]=now
                    history=np.asarray(optimiser.history,dtype=float)
                    stride=max(1,len(history)//1500)
                    emit('progress',{'method':method,'evaluations':evaluations,'budget':request.budget,
                         'best_value':best,'runtime_s':now-started,'history':history[::stride].copy()})
            optimiser=METHODS[method](fitness,request.n_control_points,request.budget,request.seed,
                                     progress_callback=progress,stop_event=stop,config=spec['algorithm_config'])
            genes,value=optimiser.optimise()
            runtime=time.perf_counter()-started
            if genes is not None:
                result=build_result(spec,genes,optimiser.history,fitness.evaluations,runtime,
                                    'cancelled' if stop.is_set() else 'completed')
                actual=result.row['best_value']
                if (float('inf') if actual is None else actual)!=value:
                    raise ValueError('Optimized genes do not reconstruct their objective.')
                emit('result',result)
    return task
