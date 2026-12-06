"""Read-only Phase 3 adapter and independent, uniquely named GUI exports."""
from datetime import datetime,timezone
from io import BytesIO
import json
from pathlib import Path
from uuid import uuid4
import numpy as np
import pandas as pd
from apexline.configuration import load_config
from apexline.data_loader import ROOT
from experiments.experiment_config import read_experiment_config,validate_snapshot,file_hash,digest
from experiments.experiment_runner import ExperimentRunner,atomic_json,atomic_bytes,same_number
from apexline.gui.models import build_result,LABELS


def check_compatibility(spec):
    validate_snapshot(spec['snapshot'])
    if spec['snapshot']['vehicle']!=load_config('vehicle') or spec['snapshot']['penalty_weight']!=load_config('fitness')['penalty_weight']:
        raise ValueError('Saved simulator settings differ from the current configuration. Run a new optimization.')


class ResultsLoader:
    def __init__(self,raw_root=None,gui_root=None):
        self.raw_root=Path(raw_root) if raw_root else ROOT/'results/raw'
        self.gui_root=Path(gui_root) if gui_root else ROOT/'results/gui'
        self.warnings=[]

    def discover(self,track,method,n=24,mode='penalty',seed=None):
        self.warnings=[]
        choices=[]
        for path in sorted((self.raw_root/'runs').glob('*.json')):
            try:
                record=json.loads(path.read_text(encoding='utf-8'))
                spec,row=record['spec'],record['row']
                if spec['track']==track and spec['method']==method and spec['n_control_points']==n and spec['constraint_mode']==mode and (seed is None or spec['seed']==seed):
                    choices.append({'kind':'phase3','path':str(path),'spec':spec,'row':row})
            except (ValueError,KeyError,OSError) as exc:
                self.warnings.append(f'{path.name}: {exc}')
        for path in sorted(self.gui_root.glob('*/manifest.json')):
            try:
                manifest=json.loads(path.read_text(encoding='utf-8'))
                for item in manifest['results']:
                    spec=item['spec']
                    if spec['track']==track and spec['method']==method and spec['n_control_points']==n and spec['constraint_mode']==mode and (seed is None or spec['seed']==seed):
                        choices.append({'kind':'gui','path':str(path),'spec':spec,'row':item['row'],'item':item})
            except (ValueError,KeyError,OSError) as exc:
                self.warnings.append(f'{path}: {exc}')
        # Summary numbers alone are deliberately insufficient to animate a lap.
        csv=self.raw_root/'main_comparison.csv'
        if csv.exists():
            try:
                summary=pd.read_csv(csv)
                missing=sum(not (self.raw_root/'runs'/f'{run_id}.json').exists() for run_id in summary['run_id'])
                if missing:
                    self.warnings.append(f'{missing} summary rows lack reconstructable run records; run new optimization.')
            except (ValueError,KeyError,OSError) as exc:
                self.warnings.append(f'Cannot read saved summary: {exc}')
        return sorted(choices,key=lambda c:(not c['row']['valid'],c['spec'].get('experiment')!='main_comparison',c['spec']['seed'],c['row'].get('best_lap_time') or float('inf')))

    @staticmethod
    def label(choice):
        spec,row=choice['spec'],choice['row']
        lap=f'{row["best_lap_time"]:.6f} s' if row['valid'] else 'INVALID'
        return (f'{choice["kind"]} | seed {spec["seed"]} | {spec["budget"]} eval | '
                f'{spec["constraint_mode"]} | {spec.get("variant","baseline")} | {lap}')

    def load(self,choice):
        spec=choice['spec']
        check_compatibility(spec)
        if choice['kind']=='phase3':
            config=read_experiment_config(ROOT/'configs/experiments.yaml')
            config.update(output_dir=str(self.raw_root.resolve()),frozen_config=None)
            runner=ExperimentRunner(config)
            row=runner.read_completed(spec)
            if spec['config_hash']!=digest({'snapshot':spec['snapshot'],'algorithm_config':spec['algorithm_config']}):
                raise ValueError('Saved configuration fingerprint is inconsistent.')
            if spec['run_id']!=digest({k:v for k,v in spec.items() if k!='run_id'}):
                raise ValueError('Saved run identity is inconsistent.')
            _,hp,gp=runner.paths(spec)
            with np.load(gp,allow_pickle=False) as stored:
                genes=stored['genes'].copy()
            with np.load(hp,allow_pickle=False) as stored:
                history=np.column_stack((stored['evaluations'],stored['best_so_far']))
        else:
            item=choice['item']
            directory=Path(choice['path']).parent.resolve()
            artifact=(directory/item['artifact']).resolve()
            if artifact.parent!=directory or file_hash(artifact)!=item['sha256']:
                raise ValueError('GUI artifact path or checksum is inconsistent.')
            row=item['row']
            with np.load(artifact,allow_pickle=False) as stored:
                if stored['spec_hash'].item()!=digest(spec):
                    raise ValueError('GUI artifact metadata is inconsistent.')
                genes=stored['genes'].copy()
                history=np.column_stack((stored['evaluations'],stored['best_so_far']))
        result=build_result(spec,genes,history,row['evaluations'],row['runtime_s'],row['status'])
        if not result.row['valid'] or not row['valid']:
            raise ValueError('This saved solution is invalid and cannot be animated. Run a new optimization.')
        for key in ('best_lap_time','best_value','path_length_m','improvement_pct'):
            if not same_number(result.row[key],row[key]):
                raise ValueError(f'Saved {key} failed independent reconstruction.')
        return result

    def comparison_choices(self,request):
        selected=[]
        for method in request.methods:
            choices=self.discover(request.track,method,request.n_control_points,request.constraint_mode,request.seed)
            choices=[c for c in choices if c['kind']=='phase3' and c['spec'].get('experiment')=='main_comparison' and c['spec'].get('variant')=='baseline' and c['row']['valid']]
            if not choices:
                raise ValueError(f'No valid saved main-comparison result for {LABELS[method]}, seed {request.seed}. Choose another seed or Run new optimization.')
            selected.append(choices[0])
        if len({c['spec']['budget'] for c in selected})>1 or len({digest(c['spec']['snapshot']) for c in selected})>1:
            raise ValueError('Saved comparison settings/budgets differ; run a new matched comparison.')
        return selected


def save_results(results,output_root=None):
    if not results:
        raise ValueError('No results to save.')
    root=Path(output_root) if output_root else ROOT/'results/gui'
    directory=root/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')+'_'+results[0].row['track']+'_'+uuid4().hex[:8])
    directory.mkdir(parents=True,exist_ok=False)
    records=[]
    for index,result in enumerate(results):
        buffer=BytesIO()
        arrays={'genes':result.genes,'evaluations':result.history[:,0],'best_so_far':result.history[:,1],
                'spec_hash':digest(result.spec),'x':result.path.x,'y':result.path.y,'ds':result.path.ds,'closed':result.path.closed}
        if result.trajectory:
            arrays.update(speeds_m_s=result.trajectory.speeds,cumulative_time_s=result.trajectory.times)
        np.savez_compressed(buffer,**arrays)
        name=f'{index}_{result.method}_seed{result.row["seed"]}.npz'
        atomic_bytes(directory/name,buffer.getvalue())
        records.append({'spec':result.spec,'row':result.row,'artifact':name,'sha256':file_hash(directory/name)})
    atomic_bytes(directory/'results.csv',pd.DataFrame([r.row for r in results]).to_csv(index=False).encode())
    atomic_json(directory/'manifest.json',{'schema':1,'created_utc':datetime.now(timezone.utc).isoformat(),'results':records})
    return directory
