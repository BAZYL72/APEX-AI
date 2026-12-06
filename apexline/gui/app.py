"""Tk desktop controller. All Tk/Matplotlib work stays on the main thread."""
import logging
import time
import tkinter as tk
from tkinter import ttk,messagebox
from apexline.gui import styles
from apexline.gui.models import RunRequest,LABELS,available_tracks,centreline
from apexline.gui.lap_animator import LapAnimator,format_time
from apexline.gui.worker import BackgroundWorker,optimization_task
from apexline.gui.results_loader import ResultsLoader,save_results
from apexline.gui.comparison import comparison_summary,rank_results,live_comparison
from apexline.gui.plots_panel import PlotsPanel


class RacingApp:
    def __init__(self,root):
        self.root=root
        root.title('ApexLine Lab | Racing-line optimisation')
        root.geometry('1366x768')
        root.minsize(1100,700)
        styles.configure(root)
        self.worker=None
        self.animator=None
        self.results={}
        self.choices=[]
        self.frame_id=None
        self.poll_id=None
        self.refresh_id=None
        self.closing=False
        self.frame_costs=[]
        self.frame_intervals=[]
        self.last_frame=None
        self.last_export=None
        self.last_error=None
        self.busy_stage=''
        self.pending_notice=None
        self.vars={key:tk.StringVar(value=value) for key,value in {
            'track':'spielberg' if 'spielberg' in available_tracks() else next(iter(available_tracks()),''),
            'method':'Centreline','source':'Load saved result','budget':'3000','seed':'0','n':'24',
            'mode':'penalty','speed':'5','saved':''}.items()}
        self.status=tk.StringVar(value='Preparing simulator...')
        self.timer=tk.StringVar(value='00:00.000')
        self.telemetry=tk.StringVar(value='0.0 km/h  |  0.0%  |  0.0 m')
        self.summary=tk.StringVar(value='Load or calculate a valid racing line to compare simulated lap times.')
        self._layout()
        for key in ('track','method','source','n','mode','seed'):
            self.vars[key].trace_add('write',self.selection_changed)
        self.vars['speed'].trace_add('write',self.speed_changed)
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.report_callback_exception=self.callback_error
        self.refresh_id=root.after(100,self.refresh)

    def _layout(self):
        header=ttk.Frame(self.root,padding=(18,10))
        header.pack(fill='x')
        ttk.Label(header,text='APEXLINE LAB',style='Title.TLabel').pack(side='left')
        ttk.Label(header,text='Point-mass physics  |  Simulated times, not telemetry',style='Muted.TLabel').pack(side='right')
        body=ttk.Frame(self.root,padding=(14,0,14,8))
        body.pack(fill='both',expand=True)
        body.columnconfigure(1,weight=1)
        body.rowconfigure(0,weight=1)
        controls=ttk.Frame(body,width=310,padding=(0,0,14,0))
        controls.grid(row=0,column=0,sticky='ns')
        controls.columnconfigure(0,weight=1)
        controls.columnconfigure(1,weight=1)
        self.inputs=[]
        def field(label,key,row,values=None,col=0,span=2):
            frame=ttk.Frame(controls)
            frame.grid(row=row,column=col,columnspan=span,sticky='ew',pady=(0,6),padx=(0,4))
            ttk.Label(frame,text=label,style='Muted.TLabel').pack(anchor='w')
            widget=(ttk.Combobox(frame,textvariable=self.vars[key],values=values,state='readonly',width=27 if span==2 else 12)
                    if values is not None else ttk.Entry(frame,textvariable=self.vars[key],width=12))
            widget.pack(fill='x')
            self.inputs.append((key,widget,values is not None))
            return widget
        field('TRACK','track',0,available_tracks())
        field('ALGORITHM / VIEW','method',1,list(LABELS.values()))
        field('RESULT SOURCE','source',2,['Load saved result','Run new optimization'])
        self.saved_combo=field('SAVED RUN (seed / budget / mode / time)','saved',3,[])
        field('NEW RUN BUDGET','budget',4,col=0,span=1)
        field('SEED / SAVED FILTER','seed',4,col=1,span=1)
        field('CONTROL POINTS','n',5,col=0,span=1)
        field('CONSTRAINT MODE','mode',5,['reject','penalty','repair'],col=1,span=1)
        field('PLAYBACK MULTIPLIER','speed',6,['1','2','5','10','20'])
        self.buttons={}
        actions=[('run','Run Optimization',self.run),('load','Load Saved Result',self.load),
                 ('play','Play Lap',self.play),('pause','Pause / Resume',self.pause),
                 ('restart','Restart Lap',self.restart),('stop','Stop Playback',self.stop_playback),
                 ('compare','Compare All',self.compare),('cancel','Stop Optimization',self.cancel),
                 ('save','Save Results',self.save)]
        for i,(key,label,command) in enumerate(actions):
            button=ttk.Button(controls,text=label,command=command,style='Accent.TButton' if key in ('play','run') else 'TButton')
            button.grid(row=7+i//2,column=i%2,columnspan=2 if key=='save' else 1,sticky='ew',padx=(0,4),pady=3)
            self.buttons[key]=button
        self.progress=ttk.Progressbar(controls,mode='determinate',maximum=100)
        self.progress.grid(row=12,column=0,columnspan=2,sticky='ew',pady=8)
        ttk.Label(controls,text='SIMULATED LAP TIME',style='Muted.TLabel').grid(row=13,column=0,columnspan=2,sticky='w')
        ttk.Label(controls,textvariable=self.timer,style='Metric.TLabel').grid(row=14,column=0,columnspan=2,sticky='w')
        ttk.Label(controls,textvariable=self.telemetry,wraplength=290).grid(row=15,column=0,columnspan=2,sticky='w')
        main=ttk.Frame(body)
        main.grid(row=0,column=1,sticky='nsew')
        self.plots=PlotsPanel(main)
        result_frame=self.plots.frames[4]
        ttk.Label(result_frame,text='VALIDATED SIMULATION RESULTS',style='Title.TLabel').pack(anchor='w',padx=12,pady=12)
        ttk.Label(result_frame,textvariable=self.summary,wraplength=850).pack(anchor='w',padx=12,pady=(0,12))
        columns=('method','track','seed','budget','evaluations','mode','lap','objective','improvement','valid','runtime','length','status')
        frame=ttk.Frame(result_frame)
        frame.pack(fill='both',expand=True,padx=10,pady=10)
        frame.rowconfigure(0,weight=1)
        frame.columnconfigure(0,weight=1)
        self.table=ttk.Treeview(frame,columns=columns,show='headings')
        titles=('Algorithm','Track','Seed','Budget','Evaluations','Mode','Simulated lap (s)','Objective','Improvement %','Valid','Compute (s)','Length (m)','Status')
        for column,title in zip(columns,titles):
            self.table.heading(column,text=title)
            self.table.column(column,width=150 if column=='method' else 110,minwidth=70,stretch=False)
        self.table.grid(row=0,column=0,sticky='nsew')
        scroll=ttk.Scrollbar(frame,orient='horizontal',command=self.table.xview)
        scroll.grid(row=1,column=0,sticky='ew')
        self.table.configure(xscrollcommand=scroll.set)
        self.lap_rows=ttk.Treeview(self.plots.frames[0],columns=('method','status','time','gap','rank'),show='headings',height=4)
        # Pack above the existing canvas rather than below its toolbar.
        self.lap_rows.pack(side='bottom',fill='x',before=self.plots.animation.toolbar)
        for column,title in zip(('method','status','time','gap','rank'),('Method','Status','Elapsed / final (s)','Gap to leader (s)','Final rank')):
            self.lap_rows.heading(column,text=title)
            self.lap_rows.column(column,width=210 if column=='method' else 120,anchor='w')
        ttk.Label(self.plots.frames[0],text='Gap: time behind the leader at equivalent lap progress; at finish, final lap-time difference.',
                  style='Muted.TLabel').pack(side='bottom',fill='x',before=self.lap_rows)
        self.lap_rows.tag_configure('fastest',foreground='#49dfa3')
        ttk.Label(self.root,textvariable=self.status,wraplength=1300,padding=(16,7),style='Muted.TLabel').pack(fill='x')
        self.update_buttons()

    def request(self):
        try:
            method=next(key for key,label in LABELS.items() if label==self.vars['method'].get())
            return RunRequest(self.vars['track'].get(),method,int(self.vars['budget'].get()),int(self.vars['seed'].get()),
                              int(self.vars['n'].get()),self.vars['mode'].get())
        except (ValueError,StopIteration) as exc:
            raise ValueError(f'Check the selections and enter whole numbers for budget, seed and control points. {exc}') from exc

    @property
    def busy(self):
        return self.worker is not None

    def selection_changed(self,*args):
        if self.closing or self.busy:
            return
        # Text editing only replaces a scheduled callback. No plot teardown,
        # result discovery or physics work occurs inside a variable trace.
        if self.refresh_id:
            self.root.after_cancel(self.refresh_id)
        self.refresh_id=self.root.after(450,self.apply_selection)

    def apply_selection(self):
        if self.refresh_id:
            self.root.after_cancel(self.refresh_id)
        self.refresh_id=None
        if self.closing or self.busy:
            return
        self.stop_playback()
        self.results={}
        self.animator=None
        self.choices=[]
        self.vars['saved'].set('')
        self.summary.set('Load or calculate results for the current settings.')
        self.table.delete(*self.table.get_children())
        self.lap_rows.delete(*self.lap_rows.get_children())
        self.plots.reset()
        self.update_buttons()
        self.refresh()

    def refresh(self):
        self.refresh_id=None
        if self.busy or self.closing:
            return
        try:
            request=self.request()
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.last_error=None
        source=self.vars['source'].get()
        def task(stop,emit):
            if stop.is_set():
                return
            emit('result',centreline(request))
            loader=ResultsLoader()
            choices=loader.discover(request.track,request.method,request.n_control_points,request.constraint_mode,request.seed) if request.method not in ('centreline','all') else []
            emit('choices',(choices,loader.warnings))
            if source=='Load saved result' and request.method!='centreline' and not stop.is_set():
                try:
                    selected=loader.comparison_choices(request) if request.method=='all' else choices[:1]
                    if not selected:
                        emit('notice','No matching saved run. Press Run Optimization to calculate this algorithm, or change the saved seed/settings.')
                    for choice in selected:
                        if stop.is_set():
                            break
                        emit('result',loader.load(choice))
                except (ValueError,OSError,KeyError) as exc:
                    emit('notice',f'Saved run unavailable: {exc} Press Run Optimization to calculate a new result.')
        self.start_task(task,'Preparing track and saved choices')

    def start_task(self,task,stage):
        if self.busy:
            return False
        if self.refresh_id:
            self.root.after_cancel(self.refresh_id)
            self.refresh_id=None
        self.stop_playback()
        self.busy_stage=stage
        self.pending_notice=None
        self.status.set(stage)
        self.worker=BackgroundWorker(task)
        self.worker.start()
        self.update_buttons()
        self.poll_id=self.root.after(75,self.poll)
        return True

    def poll(self):
        self.poll_id=None
        if not self.worker:
            return
        for kind,payload in self.worker.drain():
            if self.closing:
                continue
            if kind=='result':
                self.results[payload.method]=payload
                self.show_results()
            elif kind=='progress':
                self.progress['value']=100*payload['evaluations']/payload['budget']
                self.status.set(f'{self.vars["track"].get().title()} | {LABELS[payload["method"]]} | Optimizing '
                    f'{payload["evaluations"]}/{payload["budget"]} | Best objective {payload["best_value"]:.6f} | Compute {payload["runtime_s"]:.1f} s')
                self.plots.update_convergence(payload['method'],payload['history'],payload['budget'])
            elif kind=='choices':
                self.choices,warnings=payload
                self.saved_combo['values']=[ResultsLoader.label(c) for c in self.choices]
                if self.choices:
                    self.saved_combo.current(0)
                if warnings:
                    self.status.set('; '.join(warnings[:2]))
            elif kind=='error':
                self.error(payload)
            elif kind=='notice':
                self.pending_notice=payload
                self.status.set(payload)
            elif kind=='saved':
                self.last_export=payload
                self.status.set(f'Saved reproducible session: {payload}')
            elif kind=='done':
                if self.pending_notice:
                    self.status.set(self.pending_notice)
                elif self.last_error is None and self.busy_stage!='Saving results':
                    runs=[r.row for r in self.results.values() if r.method!='centreline']
                    totals=f' | Evaluations {sum(r["evaluations"] for r in runs)}/{sum(r["budget"] for r in runs)} | Compute {sum(r["runtime_s"] for r in runs):.2f} s'
                    ready=('Completed with invalid solutions; excluded from playback/ranking. Change mode or seed and run again.'
                           if any(not r['valid'] for r in runs) else 'Ready. Select Play Lap.')
                    self.status.set(f'{self.vars["track"].get().title()} | {self.vars["method"].get()} | '
                                    +('Cancelled; available best-so-far results retained.' if payload['cancelled'] else ready)+totals)
        if self.worker.alive:
            self.poll_id=self.root.after(75,self.poll)
        elif not self.worker.events.empty() or not self.worker.progress.empty():
            self.poll_id=self.root.after(1,self.poll)
        else:
            self.worker=None
            if self.closing:
                self.root.destroy()
            else:
                complete=all(method in self.results and self.results[method].row['status']=='completed' for method in ('genetic','hill_climbing','annealing'))
                if self.vars['method'].get()=='Compare All' and not complete:
                    self.summary.set('Comparison incomplete; completed/partial results are shown without a final winner.')
                else:
                    self.summary.set(comparison_summary(list(self.results.values())))
                    ranked=rank_results(list(self.results.values()))
                    if ranked and len(ranked)>1:
                        fastest=ranked[0].method
                        self.lap_rows.item(fastest,tags=('fastest',))
                        self.lap_rows.set(fastest,'method',LABELS[fastest]+' * FASTEST VALID')
                self.update_buttons()

    def show_results(self):
        values=list(self.results.values())
        self.plots.show_results(values)
        trajectories={r.method:r.trajectory for r in values if r.trajectory}
        self.animator=LapAnimator(trajectories,int(self.vars['speed'].get())) if trajectories else None
        self.table.delete(*self.table.get_children())
        self.lap_rows.delete(*self.lap_rows.get_children())
        def fmt(value):
            return 'Unavailable' if value is None else f'{value:.6f}'
        for result in values:
            r=result.row
            self.table.insert('','end',iid=result.method,values=(LABELS[result.method],r['track'],r['seed'],r['budget'],r['evaluations'],r['constraint_mode'],
                fmt(r['best_lap_time']),fmt(r['best_value']),fmt(r['improvement_pct']),'Yes' if r['valid'] else 'INVALID',f'{r["runtime_s"]:.3f}',f'{r["path_length_m"]:.3f}',r['status']))
        methods=list(styles.COLORS) if self.vars['method'].get()=='Compare All' else list(self.results)
        for method in methods:
            self.lap_rows.insert('','end',iid=method,values=(LABELS[method],'Not loaded','--','--','--'))
        self.update_live_table()
        self.summary.set('Comparison in progress; ranking available after all requested results are verified.' if self.busy else comparison_summary(values))
        self.update_buttons()

    def run(self):
        if self.busy:
            return
        try:
            # The explicit Run action always means a new optimization, even if
            # the user was browsing saved results immediately beforehand.
            self.vars['source'].set('Run new optimization')
            request=self.request()
            self.last_error=None
            self.results={}
            self.animator=None
            self.plots.reset()
            self.progress['value']=0
            self.start_task(optimization_task(request),'Running optimization')
        except Exception as exc:
            self.error(str(exc))

    def load(self):
        if self.busy:
            return
        if self.refresh_id:
            self.apply_selection()
            return
        try:
            request=self.request()
            loader=ResultsLoader()
            if request.method=='all':
                choices=None
            else:
                index=self.saved_combo.current()
                if index<0 or index>=len(self.choices):
                    raise ValueError('No saved result selected. Choose Run new optimization or adjust seed/control points/mode.')
                choices=[self.choices[index]]
            def task(stop,emit):
                selected=loader.comparison_choices(request) if choices is None else choices
                emit('result',centreline(request))
                for choice in selected:
                    if stop.is_set():
                        break
                    emit('result',loader.load(choice))
            self.last_error=None
            self.results={}
            self.animator=None
            self.plots.reset()
            self.start_task(task,'Validating saved genes and simulated trajectories')
        except Exception as exc:
            self.error(str(exc))

    def compare(self):
        if self.busy:
            return
        self.vars['method'].set('Compare All')
        if self.vars['source'].get()=='Load saved result':
            self.apply_selection()
        else:
            self.run()

    def update_buttons(self):
        busy=self.busy
        method=self.vars['method'].get()
        saved=self.vars['source'].get()=='Load saved result'
        selected=next((key for key,label in LABELS.items() if label==method),'centreline')
        available=(all(key in self.results for key in ('centreline','genetic','hill_climbing','annealing')) if selected=='all'
                   else selected in self.results and self.results[selected].trajectory is not None)
        ready=self.animator is not None and not busy and available
        playing=ready and self.animator.state=='playing'
        states={'run':not busy and method!='Centreline',
                'load':not busy and saved and (bool(self.choices) or method=='Compare All'),
                'play':ready and not playing,'pause':ready and self.animator.state in ('playing','paused'),
                'restart':ready,'stop':ready,'compare':not busy,'cancel':busy,
                'save':not busy and bool(self.results)}
        for key,button in self.buttons.items():
            button.state(['!disabled'] if states[key] else ['disabled'])
        for key,widget,combo in self.inputs:
            disabled=(busy and key!='speed') or (key=='budget' and saved) or (key=='saved' and (not saved or not self.choices))
            widget.configure(state='disabled' if disabled else ('readonly' if combo else 'normal'))

    def play(self):
        if self.refresh_id and not self.busy:
            self.apply_selection()
            return
        if self.animator and not self.busy:
            self.animator.play()
            self.last_frame=None
            self.plots.notebook.select(0)
            self.status.set(f'{self.vars["track"].get().title()} | {self.vars["method"].get()} | Playing simulated laps at {self.vars["speed"].get()}x')
            self.frame()
            self.update_buttons()

    def frame(self):
        self.frame_id=None
        if not self.animator or self.closing:
            return
        started=time.perf_counter()
        if self.last_frame is not None:
            self.frame_intervals.append(started-self.last_frame)
            self.frame_intervals=self.frame_intervals[-1800:]
        self.last_frame=started
        samples=self.animator.tick()
        self.plots.update_cars(samples)
        selected=next((k for k,v in LABELS.items() if v==self.vars['method'].get()),'centreline')
        focus=samples.get(selected,samples.get('centreline',next(iter(samples.values()))))
        self.timer.set(format_time(self.animator.elapsed if selected=='all' else focus.elapsed))
        self.telemetry.set(f'{focus.speed_kmh:.1f} km/h | {focus.progress:.1f}% | {focus.distance:.1f} m')
        self.update_live_table(samples)
        self.frame_costs.append(time.perf_counter()-started)
        self.frame_costs=self.frame_costs[-1800:]
        if self.animator.state=='playing':
            # Include rendering cost in the frame period rather than adding it
            # to a fixed delay. The simulated clock still uses perf_counter.
            delay=max(1,round(1000/45-(time.perf_counter()-started)*1000))
            self.frame_id=self.root.after(delay,self.frame)
        else:
            self.update_buttons()
            if self.animator.state=='finished':
                self.status.set('Lap playback complete. Exact simulated completion times are shown for each car.')

    def update_live_table(self,samples=None):
        if samples is None:
            samples={r.method:r.trajectory.sample(0) for r in self.results.values() if r.trajectory}
        rows=live_comparison(list(self.results.values()),samples,self.lap_rows.get_children())
        for method,row in rows.items():
            status=row['status']
            if status=='Running' and self.animator and self.animator.state!='playing':
                status='Paused' if self.animator.state=='paused' else 'Ready'
            self.lap_rows.set(method,'status',status)
            self.lap_rows.set(method,'time','--' if row['time'] is None else f'{row["time"]:.3f}')
            self.lap_rows.set(method,'gap','--' if row['gap'] is None else f'+{row["gap"]:.3f}')
            self.lap_rows.set(method,'rank',row['rank'] or '--')

    def pause(self):
        if not self.animator:
            return
        if self.animator.state=='playing':
            self.animator.pause()
            self.cancel_frame()
            self.frame()
            self.status.set('Playback paused. Simulated time and car positions are frozen.')
        elif self.animator.state=='paused':
            self.play()

    def cancel_frame(self):
        if self.frame_id:
            self.root.after_cancel(self.frame_id)
            self.frame_id=None

    def restart(self):
        self.cancel_frame()
        if self.animator:
            self.animator.restart()
            self.frame()

    def stop_playback(self):
        self.cancel_frame()
        if self.animator:
            self.animator.stop()
            self.frame()
        self.timer.set('00:00.000')
        self.telemetry.set('0.0 km/h | 0.0% | 0.0 m')

    def speed_changed(self,*args):
        try:
            if self.animator:
                self.animator.set_speed(int(self.vars['speed'].get()))
        except ValueError as exc:
            self.error(str(exc))

    def cancel(self):
        if self.worker:
            self.worker.cancel()
            self.status.set('Cancellation requested; retaining the available best-so-far solution.')

    def save(self):
        if self.busy or not self.results:
            return
        values=list(self.results.values())
        def task(stop,emit):
            if not stop.is_set():
                emit('saved',save_results(values))
        self.start_task(task,'Saving results')

    def error(self,message):
        self.last_error=message
        self.status.set(message)
        logging.getLogger(__name__).error(message)
        messagebox.showerror('ApexLine Lab',message,parent=self.root)

    def callback_error(self,kind,value,traceback):
        logging.getLogger(__name__).error('GUI callback error',exc_info=(kind,value,traceback))
        self.error(f'Unable to complete that action: {value}')

    def close(self):
        self.closing=True
        self.cancel_frame()
        if self.refresh_id:
            self.root.after_cancel(self.refresh_id)
            self.refresh_id=None
        if self.worker:
            self.worker.cancel()
            self.status.set('Closing safely after the current computation returns...')
            if self.poll_id is None:
                self.poll_id=self.root.after(50,self.poll)
        else:
            self.root.destroy()
