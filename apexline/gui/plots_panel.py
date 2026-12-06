"""Embedded figures; track geometry is drawn once, car artists are blitted."""
import tkinter as tk
from tkinter import ttk
import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Polygon
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg,NavigationToolbar2Tk
from apexline.gui.styles import BG,TEXT,MUTED,COLORS
from apexline.gui.models import LABELS


class Chart:
    def __init__(self,parent):
        self.figure=Figure(figsize=(8,5),dpi=100,facecolor=BG)
        self.ax=self.figure.add_subplot(111)
        self.figure.subplots_adjust(left=.09,right=.97,bottom=.13,top=.92)
        self.canvas=FigureCanvasTkAgg(self.figure,master=parent)
        self.toolbar=NavigationToolbar2Tk(self.canvas,parent,pack_toolbar=False)
        self.toolbar.pack(side='bottom',fill='x')
        self.canvas.get_tk_widget().pack(fill='both',expand=True)
        self.style()

    def style(self):
        self.ax.set_facecolor(BG)
        self.ax.tick_params(colors=MUTED,labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_color('#36465c')
        self.ax.xaxis.label.set_color(MUTED)
        self.ax.yaxis.label.set_color(MUTED)
        self.ax.title.set_color(TEXT)
        self.ax.grid(alpha=.12,color=MUTED)

    def clear(self,title,xlabel='X (m)',ylabel='Y (m)'):
        self.ax.clear()
        self.ax.set(title=title,xlabel=xlabel,ylabel=ylabel)
        self.style()

    def legend(self):
        handles,_=self.ax.get_legend_handles_labels()
        if handles:
            self.ax.legend(facecolor=BG,edgecolor='#36465c',labelcolor=TEXT,fontsize=8,loc='best')


class PlotsPanel:
    def __init__(self,parent):
        self.notebook=ttk.Notebook(parent)
        self.notebook.pack(fill='both',expand=True)
        self.frames=[]
        for title in ('Track Animation','Racing Line Comparison','Convergence','Speed Profile','Results'):
            frame=ttk.Frame(self.notebook)
            self.notebook.add(frame,text=title)
            self.frames.append(frame)
        self.animation=Chart(self.frames[0])
        toggles=ttk.Frame(self.frames[1])
        toggles.pack(fill='x')
        self.visibility={}
        for method in COLORS:
            var=tk.BooleanVar(value=True)
            self.visibility[method]=var
            ttk.Checkbutton(toggles,text=LABELS[method],variable=var,command=self.toggle).pack(side='left',padx=6)
        self.overlay=Chart(self.frames[1])
        self.convergence=Chart(self.frames[2])
        speed_controls=ttk.Frame(self.frames[3])
        speed_controls.pack(fill='x')
        self.speed_visibility={}
        for method in COLORS:
            var=tk.BooleanVar(value=True)
            self.speed_visibility[method]=var
            ttk.Checkbutton(speed_controls,text=LABELS[method],variable=var,
                            command=self.toggle_speed).pack(side='left',padx=6)
        self.speed=Chart(self.frames[3])
        self.speed_lines={}
        self.speed_shading=[]
        self.overlay_lines={}
        self.convergence_lines={}
        self.cars={}
        self.background=None
        self.convergence_background=None
        self.animation.canvas.mpl_connect('draw_event',self.cache_background)
        self.convergence.canvas.mpl_connect('draw_event',self.cache_convergence)
        self.notebook.bind('<<NotebookTabChanged>>',self.tab_changed)
        self.reset()

    def tab_changed(self,event=None):
        charts={0:self.animation,1:self.overlay,2:self.convergence,3:self.speed}
        chart=charts.get(self.notebook.index('current'))
        if chart:
            chart.canvas.draw_idle()

    def reset(self):
        self.animation_lines={}
        self.last_samples={}
        self.speed_lines={}
        self.speed_shading=[]
        self.cars={}
        self.overlay_lines={}
        self.convergence_lines={}
        self.background=None
        self.convergence_background=None
        for chart,title in ((self.animation,'Select a track to prepare a simulated lap'),(self.overlay,'Validated racing lines'),
                            (self.convergence,'Optimization progress'),(self.speed,'Simulated speed profile')):
            chart.clear(title)
            chart.canvas.draw_idle()
        self.convergence.ax.set(xlabel='Fitness evaluations',ylabel='Best objective')
        self.convergence.ax.text(.5,.5,'No optimization history yet.\nSelect an algorithm to load a saved run,\nor press Run Optimization to calculate a new racing line.',
                                 ha='center',va='center',transform=self.convergence.ax.transAxes,color=MUTED,fontsize=11)

    @staticmethod
    def closed_xy(x,y,closed=True):
        return (np.r_[x,x[0]],np.r_[y,y[0]]) if closed else (x,y)

    def geometry(self,chart,track):
        chart.clear('')
        centre=np.column_stack((track.x,track.y))
        normals=np.column_stack((track.nx,track.ny))
        left,right=centre+track.w_left[:,None]*normals,centre-track.w_right[:,None]*normals
        if chart is self.animation:
            self.road,=chart.ax.plot(*self.closed_xy(track.x,track.y,track.closed),
                color='#536174',lw=10*72/chart.figure.dpi,solid_joinstyle='round',
                solid_capstyle='round',zorder=1)
        else:
            for edge in (left,right):
                chart.ax.plot(*self.closed_xy(*edge.T,track.closed),color='#a4b2c5',lw=.9,zorder=2)
        start_line=np.linspace(right[0],left[0],9)
        for i in range(8):
            chart.ax.plot(*start_line[i:i+2].T,color='white' if i%2 else '#e85664',lw=4,solid_capstyle='butt',zorder=8)
        chart.ax.annotate('START / FINISH',(track.x[0],track.y[0]),xytext=(14,16),textcoords='offset points',color=TEXT,fontsize=8,
                          arrowprops={'arrowstyle':'-','color':TEXT})
        chart.ax.set_aspect('equal',adjustable='datalim')
        chart.ax.margins(.08)

    def show_results(self,results):
        if not results:
            self.reset()
            return
        track=results[0].track
        self.last_samples={}
        self.animation_lines={}
        self.cars={}
        self.background=None
        self.overlay_lines={}
        self.geometry(self.animation,track)
        self.geometry(self.overlay,track)
        self.animation.ax.set_title(f'{results[0].row["track"].title()} | Simulated lap playback',color=TEXT)
        self.overlay.ax.set_title('Actual gene-derived racing lines',color=TEXT)
        self.speed.clear('Speed from the existing vehicle model','Distance along racing line (m)','Speed (km/h)')
        self.speed_lines={}
        self.speed_shading=[]
        for result in results:
            method=result.method
            if not result.row['valid']:
                continue
            color=COLORS[method]
            style='--' if method=='centreline' else '-'
            for chart in (self.animation,self.overlay):
                points=np.column_stack((result.path.x,result.path.y))
                line,=chart.ax.plot(*self.closed_xy(*points.T,result.path.closed),color=color,
                                    ls=style,lw=(1 if method=='centreline' else 2.5)*72/chart.figure.dpi,
                                    solid_joinstyle='round',solid_capstyle='round',label=LABELS[method],
                                    alpha=.6 if method=='centreline' else .9,zorder=3)
                if chart is self.overlay:
                    self.overlay_lines[method]=line
                else:
                    self.animation_lines[method]=line
            car=Polygon(np.zeros((3,2)),closed=True,facecolor=color,edgecolor='white',linewidth=1.2,animated=True,zorder=20)
            self.animation.ax.add_patch(car)
            self.cars[method]=car
            trajectory=result.trajectory
            speeds=trajectory.speeds
            distance=np.r_[result.path.s,trajectory.length] if result.path.closed else result.path.s
            profile=np.r_[speeds,speeds[0]] if result.path.closed else speeds
            self.speed_lines[method],=self.speed.ax.plot(distance,profile*3.6,color=color,lw=1.2,label=LABELS[method])
            if method=='centreline':
                delta=np.diff(profile)
                self.speed_shading.append(self.speed.ax.fill_between(distance,0,profile*3.6,where=np.r_[delta<-.1,False],color='#e85664',alpha=.12,label='Braking (centreline)'))
                self.speed_shading.append(self.speed.ax.fill_between(distance,0,profile*3.6,where=np.r_[delta>.1,False],color='#49dfa3',alpha=.06,label='Acceleration (centreline)'))
        for chart in (self.animation,self.overlay,self.speed):
            chart.legend()
            chart.canvas.draw_idle()
        self.toggle()
        self.toggle_speed()
        for result in results:
            if len(result.history):
                self.update_convergence(result.method,result.history,result.row['budget'])
        self.update_cars({r.method:r.trajectory.sample(0) for r in results if r.trajectory})

    def toggle(self):
        for method,line in self.overlay_lines.items():
            line.set_visible(self.visibility[method].get())
        self.overlay.canvas.draw_idle()

    def toggle_speed(self):
        for method,line in self.speed_lines.items():
            line.set_visible(self.speed_visibility[method].get())
        for shading in self.speed_shading:
            shading.set_visible(self.speed_visibility['centreline'].get())
        self.speed.canvas.draw_idle()

    def update_convergence(self,method,history,budget=None):
        history=np.asarray(history)
        if not len(history):
            return
        if not self.convergence_lines:
            self.convergence.clear('Best objective during optimization','Fitness evaluations','Best objective (s, including regularization)')
        redraw=method not in self.convergence_lines
        if redraw:
            self.convergence_lines[method],=self.convergence.ax.plot([],[],color=COLORS[method],label=LABELS[method],animated=True)
            self.convergence.legend()
        finite=np.isfinite(history[:,1])
        self.convergence_lines[method].set_data(history[finite,0],history[finite,1])
        if finite.any():
            ax=self.convergence.ax
            lo,hi=ax.get_ylim()
            xhi=max(1,budget or history[-1,0]*1.25)
            values=np.concatenate([line.get_ydata() for line in self.convergence_lines.values()])
            low,high=float(values.min()),float(values.max())
            if redraw or history[-1,0]>ax.get_xlim()[1] or low<lo or high>hi:
                pad=max(.1,abs(high)*.02)
                ax.set_xlim(0,xhi)
                ax.set_ylim(low-pad,high+pad)
                redraw=True
        # Fixed budget bounds plus cached axes avoid full tick/legend redraws
        # on every progress update. Expand bounds only when actually needed.
        if redraw:
            self.convergence_background=None
        if self.notebook.index('current')!=2:
            return
        if self.convergence_background is None:
            self.convergence.canvas.draw_idle()
        else:
            self.convergence.canvas.restore_region(self.convergence_background)
            for line in self.convergence_lines.values():
                self.convergence.ax.draw_artist(line)
            self.convergence.canvas.blit(self.convergence.ax.bbox)

    def cache_convergence(self,event):
        self.convergence_background=self.convergence.canvas.copy_from_bbox(self.convergence.ax.bbox)
        for line in self.convergence_lines.values():
            self.convergence.ax.draw_artist(line)

    def cache_background(self,event):
        self.background=self.animation.canvas.copy_from_bbox(self.animation.ax.bbox)
        self.position_cars()
        for car in self.cars.values():
            self.animation.ax.draw_artist(car)

    def update_cars(self,samples):
        self.last_samples=dict(samples)
        self.position_cars()
        canvas=self.animation.canvas
        if self.background is not None and self.notebook.index('current')==0:
            canvas.restore_region(self.background)
            for car in self.cars.values():
                self.animation.ax.draw_artist(car)
            canvas.blit(self.animation.ax.bbox)
        else:
            canvas.draw_idle()

    def position_cars(self):
        transform=self.animation.ax.transData
        inverse=transform.inverted()
        pixels=16*self.animation.figure.dpi/72
        for method,sample in self.last_samples.items():
            if method not in self.cars:
                continue
            point=np.array([sample.x,sample.y])
            heading=sample.heading
            direction=transform.transform(point+[np.cos(heading),np.sin(heading)])-transform.transform(point)
            angle=np.arctan2(direction[1],direction[0])
            c,s=np.cos(angle),np.sin(angle)
            local=np.array([[.6,0],[-.3,.33],[-.3,-.33]])*pixels
            self.cars[method].set_xy(inverse.transform(local@np.array([[c,s],[-s,c]])+transform.transform(point)))
