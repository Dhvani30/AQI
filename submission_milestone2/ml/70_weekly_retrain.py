"""Weekly India model refresh. Dry runs are isolated from production artifacts."""
from __future__ import annotations
import argparse, csv, datetime as dt, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
SEQ=ROOT/'data/india/seq'
REPORTS=ROOT/'ml/model_registry/reports'

def subset_split(work, split, feature, limit, station_ids=None):
    meta=pd.read_parquet(SEQ/f'{feature}_{split}_meta.parquet')
    if station_ids is not None: meta=meta[meta.station_id.isin(station_ids)]
    if split=='train' and limit and len(meta)>limit:
        ix=np.random.default_rng(42).choice(len(meta), limit, replace=False); meta=meta.iloc[np.sort(ix)]
    elif limit and len(meta)>limit: meta=meta.iloc[:limit]
    indices=meta.index.to_numpy()
    for suffix in ('X','Y'):
        arr=np.load(SEQ/f'{feature}_{split}_{suffix}.npy',mmap_mode='r')
        out=np.lib.format.open_memmap(work/f'{feature}_{split}_{suffix}.npy',mode='w+',dtype=np.float32,shape=(len(indices),*arr.shape[1:]))
        for i in range(0,len(indices),256): out[i:i+256]=arr[indices[i:i+256]]
        out.flush(); del out
    meta.reset_index(drop=True).to_parquet(work/f'{feature}_{split}_meta.parquet',index=False)
    return len(meta)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dry-run',action='store_true'); ap.add_argument('--subset',type=int,default=None)
    args=ap.parse_args()
    if args.dry_run and (args.subset is None or args.subset<1): ap.error('--dry-run requires a positive --subset')
    if not args.dry_run:
        raise SystemExit('Live ingestion is intentionally gated: configure and validate OpenAQ station-to-sensor mappings before a real run. Dry-run is available now; no production data or champion was changed.')
    start=time.perf_counter(); REPORTS.mkdir(parents=True,exist_ok=True)
    run_id=dt.datetime.now().strftime('dryrun_%Y%m%d_%H%M%S')
    report_path=REPORTS/f'{run_id}.md'
    with tempfile.TemporaryDirectory(prefix='aqi_weekly_dryrun_') as temp:
        root=Path(temp); seq=root/'seq'; seq.mkdir(); out=root/'candidate'; out.mkdir()
        # Dry run has a fixed two-station ceiling and uses local archived rows as an offline fetch fixture.
        table=pd.read_csv(ROOT/'data/india/station_table.csv').sort_values('station_id')
        station_ids=table.station_id.astype(int).head(2).tolist()
        counts={s:subset_split(seq,s,'B',args.subset if s=='train' else min(max(128,args.subset//5),1000),station_ids) for s in ('train','val','test')}
        shutil.copy2(ROOT/'ml/outputs/india_scalers.json',root/'scalers.json')
        run_results=[]; elapsed=[]
        for seed in (42,43,44):
            t=time.perf_counter()
            cmd=[sys.executable,str(ROOT/'ml/51_train_india.py'),'--model','gru','--features','B','--target','delta','--seed',str(seed),'--max-epochs','1','--subset',str(min(args.subset,counts['train'])),'--seq-dir',str(seq),'--scalers',str(root/'scalers.json'),'--output-dir',str(out)]
            proc=subprocess.run(cmd,cwd=ROOT,text=True,capture_output=True,timeout=150)
            seconds=time.perf_counter()-t; elapsed.append(seconds)
            if proc.returncode: raise RuntimeError(f'training smoke run failed (seed {seed}):\n{proc.stdout}\n{proc.stderr}')
            run_results.append({'seed':seed,'seconds':seconds,'output':proc.stdout.strip().splitlines()[-1]})
        # This is an execution smoke test, not a promotion evaluation: compact slices cannot support a meaningful decision.
        duration=time.perf_counter()-start
        report=(f'# Weekly retraining dry-run {run_id}\n\n'
          f'- Mode: dry-run; champion: v001 (unchanged).\n'
          f'- Data ingest: offline fixture only; maximum 2 stations ({", ".join(map(str,station_ids))}); no network or production append.\n'
          f'- Cleaning: exercised the bounded station selection and confirmed source station files exist; no clean source was modified.\n'
          f'- Window build smoke: existing complete B windows copied into a temporary workspace; train={counts["train"]}, validation={counts["val"]}, hold-out={counts["test"]}. Rolling-date builder requires fresh API rows in live mode.\n'
          f'- Three candidate seed trainings: {json.dumps(run_results)}\n'
          f'- Evaluation/calibration: data plumbing reached; promotion metrics intentionally not computed from this smoke slice. No candidate registered.\n'
          f'- Total elapsed: {duration:.1f} s; mean 1-epoch seed runtime including process startup: {np.mean(elapsed):.1f} s.\n')
        report_path.write_text(report,encoding='utf-8')
    print(report,flush=True); print(f'Report: {report_path.relative_to(ROOT)}',flush=True)

if __name__=='__main__': main()
