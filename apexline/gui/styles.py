"""Shared desktop palette and ttk styles."""
from tkinter import ttk

BG='#10151f'
PANEL='#182131'
TEXT='#edf2fa'
MUTED='#9faec3'
COLORS={'centreline':'#b9c5d8','genetic':'#49dfa3','hill_climbing':'#ffa657','annealing':'#61a8ff'}


def configure(root):
    root.configure(background=BG)
    style=ttk.Style(root)
    style.theme_use('clam')
    style.configure('.',background=BG,foreground=TEXT,font=('Segoe UI',10))
    style.configure('TFrame',background=BG)
    style.configure('Panel.TFrame',background=PANEL)
    style.configure('TLabel',background=BG,foreground=TEXT)
    style.configure('Muted.TLabel',foreground=MUTED)
    style.configure('Title.TLabel',font=('Segoe UI',20,'bold'))
    style.configure('Metric.TLabel',font=('Consolas',19,'bold'),foreground='#49dfa3')
    style.configure('TButton',background='#293850',padding=(10,6),borderwidth=0)
    style.map('TButton',background=[('active','#3d5577'),('disabled','#202938')],foreground=[('disabled','#677386')])
    style.configure('Accent.TButton',background='#12654e',foreground='white')
    style.map('Accent.TButton',background=[('active','#168368'),('disabled','#202938')])
    style.configure('TEntry',fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT)
    style.configure('TCombobox',fieldbackground=PANEL,background='#293850',foreground=TEXT,arrowcolor=TEXT)
    style.map('TCombobox',fieldbackground=[('readonly',PANEL),('disabled','#202938')],foreground=[('readonly',TEXT),('disabled','#677386')])
    root.option_add('*TCombobox*Listbox.background',PANEL)
    root.option_add('*TCombobox*Listbox.foreground',TEXT)
    style.configure('TNotebook',background=BG,borderwidth=0)
    style.configure('TNotebook.Tab',background='#202b3e',padding=(12,8))
    style.map('TNotebook.Tab',background=[('selected','#334762')])
    style.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=28,borderwidth=0)
    style.configure('Treeview.Heading',background='#293850',foreground=TEXT,padding=6)
    style.map('Treeview',background=[('selected','#355778')])
    style.configure('Horizontal.TProgressbar',background='#49dfa3',troughcolor=PANEL)
