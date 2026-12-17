#!/usr/bin/env python3
import json, os, re, shutil, subprocess, time, sys
from pathlib import Path
ROOT=Path('/root/work'); IN=Path('/root/in'); DATA=Path('/root/data/artic-api-data')
ROOT.mkdir(parents=True,exist_ok=True)

def run(cmd, cwd=None, timeout=None, env=None):
    t0=time.monotonic(); p=subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd,str), capture_output=True, text=True, timeout=timeout, env=env)
    return {'seconds':round(time.monotonic()-t0,3),'rc':p.returncode,'stdout':p.stdout[-4000:],'stderr':p.stderr[-4000:]}

def timed(cmd, cwd, timeout=None, env=None):
    tf='/tmp/gt.time'
    if os.path.exists(tf): os.unlink(tf)
    full=['/usr/bin/time','-v','-o',tf]+cmd
    r=run(full,cwd=cwd,timeout=timeout,env=env)
    rss=None; wall=None
    if os.path.exists(tf):
        t=open(tf).read()
        m=re.search(r'Maximum resident set size \(kbytes\): (\d+)',t)
        if m: rss=round(int(m.group(1))/1024,1)
        m=re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([\d:.]+)',t)
        if m:
            parts=[float(x) for x in m.group(1).split(':')]
            wall=parts[-1]+(parts[-2]*60 if len(parts)>1 else 0)+(parts[-3]*3600 if len(parts)>2 else 0)
    r['peak_rss_mb']=rss; r['gnu_elapsed_s']=wall
    return r

def setup():
    if not DATA.exists():
        print('extracting dataset...', flush=True)
        subprocess.run(['mkdir','-p','/root/data'],check=True)
        subprocess.run(['tar','xjf',str(IN/'artic-api-data.tar.bz2'),'-C','/root/data'],check=True)
    for name,arc in [('artic','artic-src.tar.gz'),('artic-agent','artic-agent-src.tar.gz')]:
        d=ROOT/name
        if d.exists(): shutil.rmtree(d)
        d.mkdir(parents=True)
        subprocess.run(['tar','xzf',str(IN/arc),'-C',str(d)],check=True)
        (d/'.data').mkdir(exist_ok=True)
        link=d/'.data'/'artic-api-data'
        if not link.exists(): os.symlink(DATA,link)
    nift=ROOT/'nift'; shutil.copy2(IN/'nift',nift); os.chmod(nift,0o755)
    Path('/usr/local/bin/nift').write_bytes(nift.read_bytes()); os.chmod('/usr/local/bin/nift',0o755)
    # backups of assets
    for name in ['artic','artic-agent']:
        src=ROOT/name/'public/assets'; dst=ROOT/f'assets-{name}'
        if not dst.exists(): shutil.copytree(src,dst)
    print('setup done', flush=True)

def clean_project(name, full_clean=True):
    d=ROOT/name
    if full_clean:
        for rel in ['generated','content','.nift/public']:
            p=d/rel
            if p.exists(): shutil.rmtree(p)
        for pat in ['*.json']:
            for q in (d/'.nift').glob(pat):
                if q.name not in ('config.json',): q.unlink()
        # remove public generated but restore assets
        pub=d/'public'
        if pub.exists(): shutil.rmtree(pub)
        shutil.copytree(ROOT/f'assets-{name}', pub/'assets')
    else:
        for rel in ['.nift/public']:
            p=d/rel
            if p.exists(): shutil.rmtree(p)
        pub=d/'public'
        # delete generated html/search/_redirects but preserve assets
        for p in pub.rglob('*'):
            if p.is_file() and p.parent==pub and p.name!='assets':
                p.unlink()
            elif p.is_file() and 'assets' not in p.parts:
                p.unlink()
        sd=pub/'search-data'
        if sd.exists(): shutil.rmtree(sd)
    for p in (d/'.nift').glob('*.lock'):
        p.unlink(missing_ok=True)

def parse_report(d): return json.loads((d/'generated/build-report.json').read_text())

def main():
    setup()
    machine={'cpu':subprocess.check_output(['bash','-lc','lscpu | grep "Model name" | sed "s/.*: *//"'],text=True).strip(),
             'vcpus':os.cpu_count(),'kernel':os.uname().release,'os':subprocess.check_output(['bash','-lc','. /etc/os-release; echo $PRETTY_NAME'],text=True).strip(),
             'mem_kb':int(re.search(r'MemTotal:\s+(\d+)',Path('/proc/meminfo').read_text()).group(1)),
             'nift_sha256':subprocess.check_output(['sha256sum','/root/work/nift'],text=True).split()[0],
             'nift_version':subprocess.check_output(['/root/work/nift','--version'],text=True).strip(),
             'type':'Linode g6-standard-4 4 vCPU / 8 GiB','region':'us-east'}
    results={'machine':machine,'implementations':{},'timestamp':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
    for name in ['artic','artic-agent']:
        d=ROOT/name; print('===',name,flush=True)
        res={'full_pipeline_runs':[],'prepare_runs':[],'nift_full_runs':[],'search_index_runs':[],'scaling':[]}
        # 5 full pipeline cold runs
        for i in range(5):
            clean_project(name,True)
            r=timed([sys.executable,'scripts/build.py'],d,timeout=1800,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
            rep=parse_report(d) if r['rc']==0 else {}
            res['full_pipeline_runs'].append({'run':i+1,'wall_s':r['gnu_elapsed_s'],'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc'],'report':rep})
            print(name,'pipeline',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        # 5 prepare isolated runs (force)
        for i in range(5):
            r=timed([sys.executable,'scripts/prepare.py','--force'],d,timeout=900,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
            res['prepare_runs'].append({'run':i+1,'wall_s':r['gnu_elapsed_s'],'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
            print(name,'prepare',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        # make sure outputs exist for full build runs
        if not (d/'public/index.html').exists():
            run([sys.executable,'scripts/build.py'],d,timeout=900,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
        for i in range(5):
            r=timed(['nift','build','--all'],d,timeout=900,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
            res['nift_full_runs'].append({'run':i+1,'wall_s':r['gnu_elapsed_s'],'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
            print(name,'nift full',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        for i in range(5):
            r=timed([sys.executable,'scripts/build_search_index.py'],d,timeout=300,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
            rep=json.loads((d/'generated/search-index-report.json').read_text()) if r['rc']==0 else {}
            res['search_index_runs'].append({'run':i+1,'wall_s':r['gnu_elapsed_s'],'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc'],'records':rep.get('records'),'bytes':rep.get('bytes')})
            print(name,'search',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        # scaling
        for n in [1000,10000,50000,100000,None]:
            clean_project(name,True)
            prep_cmd=[sys.executable,'scripts/prepare.py','--force']+(['--limit-artworks',str(n)] if n else [])
            pr=timed(prep_cmd,d,timeout=1200,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
            summary=json.loads((d/'investigation/route-inventory-summary.json').read_text()) if pr['rc']==0 else {}
            br=timed(['nift','build','--all'],d,timeout=1200,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
            sr=timed([sys.executable,'scripts/build_search_index.py'],d,timeout=600,env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')})
            srep=json.loads((d/'generated/search-index-report.json').read_text()) if sr['rc']==0 else {}
            out_bytes=int(subprocess.check_output(['du','-sb',str(d/'public')]).split()[0])
            rec={'artwork_limit': n or 'full','routes':summary.get('canonical_routes'),'prepare':{'seconds':pr['seconds'],'peak_rss_mb':pr['peak_rss_mb'],'rc':pr['rc']},
                 'nift_build_all':{'seconds':br['seconds'],'peak_rss_mb':br['peak_rss_mb'],'rc':br['rc']},
                 'search_index':{'seconds':sr['seconds'],'peak_rss_mb':sr['peak_rss_mb'],'rc':sr['rc'],'records':srep.get('records'),'bytes':srep.get('bytes')},
                 'output_bytes':out_bytes}
            res['scaling'].append(rec)
            print(name,'scale',n,rec['routes'],pr['seconds'],br['seconds'],br['peak_rss_mb'],flush=True)
        results['implementations'][name]=res
        (ROOT/'core-results.json').write_text(json.dumps(results,indent=2)+'\n')
    (ROOT/'core-results.json').write_text(json.dumps(results,indent=2)+'\n')
    print('ALL DONE',flush=True)
if __name__=='__main__': main()
