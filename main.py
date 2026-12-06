"""Launch the ApexLine Lab desktop application."""
def main():
    import logging
    from apexline.data_loader import ROOT
    directory=ROOT/'results/gui'
    directory.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=directory/'application.log',level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    try:
        import tkinter as tk
        from apexline.gui.app import RacingApp
        root=tk.Tk()
        RacingApp(root)
        root.mainloop()
    except ImportError as exc:
        raise SystemExit(f'Missing GUI dependency: {exc}. Launch with .venv/Scripts/python.exe main.py.') from exc


if __name__=='__main__':
    main()
