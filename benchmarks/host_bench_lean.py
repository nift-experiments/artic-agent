#!/usr/bin/env python3
import json, os, re, shutil, subprocess, time, sys, signal
from pathlib import Path
ROOT=Path('/root/work'); IN=Path('/root/in'); DATA=Path('/root/data/artic-api-data')
ROOT.mkdir(parents=True,exist_ok=True)

def run(cmd,cwd=None,timeout=None,env=None):
    t0=time.monotonic()
    p=subprocess.run(cmd,cwd=cwd,shell=isinstance(cmd,str),capture_output=True,text=True,timeout=timeout,env=env)
    return {'seconds':round(time.monotonic()-t0,3),'rc':p.returncode,'stdout':p.stdout[-3000:],'stderr':p.stderr[-3000:]}

def timed(cmd,cwd,timeout=None,env=None):
    tf='/tmp/gt.time'
    if os.path.exists(tf): os.unlink(tf)
    t0=time.monotonic()
    p=subprocess.Popen(['/usr/bin/time','-v','-o',tf]+cmd,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env,start_new_session=True)
    try:
        out,err=p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try: os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except ProcessLookupError: pass
        p.communicate()
        raise
    r={'seconds':round(time.monotonic()-t0,3),'rc':p.returncode,'stdout':out[-3000:],'stderr':err[-3000:]}
    rss=None; wall=None
    if os.path.exists(tf):
        t=open(tf).read(); m=re.search(r'Maximum resident set size \(kbytes\): (\d+)',t)
        if m: rss=round(int(m.group(1))/1024,1)
        m=re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([\d:.]+)',t)
        if m:
            parts=[float(x) for x in m.group(1).split(':')]; wall=parts[-1]+(parts[-2]*60 if len(parts)>1 else 0)+(parts[-3]*3600 if len(parts)>2 else 0)
    r['peak_rss_mb']=rss; r['gnu_elapsed_s']=wall; return r

def setup():
    if not DATA.exists():
        subprocess.run(['mkdir','-p','/root/data'],check=True); subprocess.run(['tar','xjf',str(IN/'artic-api-data.tar.bz2'),'-C','/root/data'],check=True)
    for name,arc in [('artic','artic-src.tar.gz'),('artic-agent','artic-agent-src.tar.gz')]:
        d=ROOT/name
        if not (d/'scripts/prepare.py').exists():
            d.mkdir(parents=True,exist_ok=True); subprocess.run(['tar','xzf',str(IN/arc),'-C',str(d)],check=True)
        (d/'.data').mkdir(exist_ok=True); link=d/'.data'/'artic-api-data'
        if not link.exists(): os.symlink(DATA,link)
    if not (ROOT/'assets-artic').exists():
        shutil.copytree(ROOT/'artic'/'public/assets',ROOT/'assets-artic')
    if not (ROOT/'assets-artic-agent').exists():
        shutil.copytree(ROOT/'artic-agent'/'public/assets',ROOT/'assets-artic-agent')
    if not Path('/usr/local/bin/nift').exists():
        shutil.copy2(IN/'nift','/usr/local/bin/nift'); os.chmod('/usr/local/bin/nift',0o755)

def _rm(path):
    subprocess.run(['bash','-lc',f'rm -rf {str(path)!r}'],check=True)

def clean_pages(d):
    _rm(d/'public'); _rm(d/'.nift/public')
    (d/'public').mkdir(parents=True,exist_ok=True)
    shutil.copytree(ROOT/f'assets-{d.name}',d/'public/assets')
    for p in (d/'.nift').glob('*.lock'): p.unlink(missing_ok=True)

def clean_full(d):
    _rm(d/'generated'); _rm(d/'content'); _rm(d/'public'); _rm(d/'.nift/public')
    for q in (d/'.nift').glob('*.json'):
        if q.name!='config.json': q.unlink(missing_ok=True)
    (d/'public').mkdir(parents=True,exist_ok=True)
    shutil.copytree(ROOT/f'assets-{d.name}',d/'public/assets')
    for p in (d/'.nift').glob('*.lock'): p.unlink(missing_ok=True)

def parse_report(d): return json.loads((d/'generated/build-report.json').read_text())

def main():
    setup()
    log=Path('/root/work-core.log').read_text() if Path('/root/work-core.log').exists() else ''
    faithful_pipeline=[]
    for m in re.finditer(r'artic pipeline (\d+) 0 ([\d.]+) ([\d.]+)',log):
        faithful_pipeline.append({'run':int(m.group(1)),'seconds':float(m.group(2)),'peak_rss_mb':float(m.group(3))})
    machine={'cpu':subprocess.check_output(['bash','-lc','lscpu | grep "Model name" | sed "s/.*: *//"'],text=True).strip(),
             'vcpus':os.cpu_count(),'kernel':os.uname().release,'os':subprocess.check_output(['bash','-lc','. /etc/os-release; echo $PRETTY_NAME'],text=True).strip(),
             'mem_kb':int(re.search(r'MemTotal:\s+(\d+)',Path('/proc/meminfo').read_text()).group(1)),
             'nift_sha256':subprocess.check_output(['sha256sum','/root/work/nift'],text=True).split()[0],
             'nift_version':subprocess.check_output(['/root/work/nift','--version'],text=True).strip(),
             'type':'Linode g6-standard-4 4 vCPU / 8 GiB','region':'us-east'}
    results={'machine':machine,'timestamp':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
             'implementations':{},'notes':{'pipeline_samples':'faithful n=5 from interrupted core script log; agent n=3 serialized cold pipeline runs','stage_samples':'prepare n=2, Nift full n=3, search index n=3 per implementation','scaling':'Nift page-generation scaling over full prepared corpus with tracked subsets (preprocessing measured separately); total routes = non-artwork + N artwork pages','incremental':'measured on 10k-artwork subset where Nift incremental metadata scan completes; full-size incremental peak scan measured separately with timeout and reported honestly'}}
    if faithful_pipeline:
        results['implementations']['artic']={'full_pipeline_runs':faithful_pipeline}
    for name in ['artic','artic-agent']:
        d=ROOT/name; print('===',name,flush=True)
        res=results['implementations'].setdefault(name,{'full_pipeline_runs':[]})
        env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')}
        # agent full pipeline 3 runs; faithful already 5; also one detailed pipeline each for stage report
        if name=='artic-agent':
            for i in range(3):
                clean_full(d)
                r=timed([sys.executable,'scripts/build.py'],d,timeout=1800,env=env)
                rep=parse_report(d) if r['rc']==0 else {}
                res['full_pipeline_runs'].append({'run':i+1,'wall_s':r['gnu_elapsed_s'],'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc'],'report':rep})
                print(name,'pipeline',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        else:
            # detailed stage run remains; generate full baseline prepared state
            clean_full(d); r=timed([sys.executable,'scripts/build.py'],d,timeout=1800,env=env)
            res['detailed_pipeline_reference']={'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'report':parse_report(d)}
            print(name,'detailed pipeline',r['rc'],r['seconds'],flush=True)
        # ensure full outputs for Nift full runs
        if not (d/'public/index.html').exists():
            clean_full(d); run([sys.executable,'scripts/build.py'],d,timeout=1800,env=env)
        # prepare isolated 2 runs
        res['prepare_runs']=[]
        for i in range(2):
            r=timed([sys.executable,'scripts/prepare.py','--force'],d,timeout=900,env=env)
            res['prepare_runs'].append({'run':i+1,'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
            print(name,'prepare',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        # Nift full isolated 3 runs
        res['nift_full_runs']=[]
        if not (d/'public/index.html').exists():
            run([sys.executable,'scripts/build.py'],d,timeout=1800,env=env)
        for i in range(3):
            r=timed(['nift','build','--all'],d,timeout=900,env=env)
            res['nift_full_runs'].append({'run':i+1,'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
            print(name,'nift full',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        # search index 3 runs
        res['search_index_runs']=[]
        for i in range(3):
            r=timed([sys.executable,'scripts/build_search_index.py'],d,timeout=300,env=env)
            srep=json.loads((d/'generated/search-index-report.json').read_text()) if r['rc']==0 else {}
            res['search_index_runs'].append({'run':i+1,'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc'],'records':srep.get('records'),'bytes':srep.get('bytes')})
            print(name,'search',i+1,r['rc'],r['seconds'],r['peak_rss_mb'],flush=True)
        # scaling by tracked subsets
        routes=[json.loads(l) for l in (d/'generated/routes.jsonl').read_text().splitlines() if l.strip()]
        nonart=[r for r in routes if r['family']!='artworks']
        art=[r for r in routes if r['family']=='artworks']
        orig_tracked=(d/'.nift/tracked.json').read_text()
        tracked_entries=json.loads(orig_tracked)['tracked']
        by_name={e['name']:e for e in tracked_entries}
        res['scaling']=[]
        for n in [1000,10000,50000,100000,None]:
            clean_pages(d)
            selected=nonart+(art[:n] if n else art)
            entries=[by_name[r['name']] for r in selected if r['name'] in by_name]
            (d/'.nift/tracked.json').write_text(json.dumps({'tracked':entries},ensure_ascii=False,separators=(',',':')))
            br=timed(['nift','build','--all'],d,timeout=1800,env=env)
            html_count=int(sh_bytes:=subprocess.check_output(['bash','-lc',f'find {d}/public -name "*.html" | wc -l'],text=True).strip())
            out_bytes=int(subprocess.check_output(['du','-sb',str(d/'public')]).split()[0])
            rec={'artwork_limit':n or 'full','routes':len(selected),'html_files':html_count,'nift_build_all':{'seconds':br['seconds'],'peak_rss_mb':br['peak_rss_mb'],'rc':br['rc']},'output_bytes':out_bytes}
            res['scaling'].append(rec)
            print(name,'scale',n,len(selected),br['seconds'],br['peak_rss_mb'],html_count,flush=True)
        # restore full tracked and full build for incremental baseline
        (d/'.nift/tracked.json').write_text(orig_tracked)
        clean_pages(d)
        br=timed(['nift','build','--all'],d,timeout=1800,env=env)
        print(name,'restore full built',br['rc'],br['seconds'],flush=True)
        # incremental scenarios on 10k-artwork subset (size 36385 routes)
        selected10=nonart+art[:10000]
        entries10=[by_name[r['name']] for r in selected10 if r['name'] in by_name]
        (d/'.nift/tracked.json').write_text(json.dumps({'tracked':entries10},ensure_ascii=False,separators=(',',':')))
        clean_pages(d)
        base=timed(['nift','build','--all'],d,timeout=1200,env=env)
        inc={'subset_routes':len(selected10),'baseline_build':{'seconds':base['seconds'],'peak_rss_mb':base['peak_rss_mb']},'noop':[],'single_update':[],'batch10_update':[],'shared_template':[]}
        for i in range(2):
            r=timed(['nift','build'],d,timeout=600,env=env); inc['noop'].append({'run':i+1,'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
        print(name,'inc noop done',flush=True)
        # single update: modify context for artwork 11
        ctx_rel=next((p for p in (d/'generated/data/routes/artworks/11').glob('*.json')),None)
        if ctx_rel:
            orig=ctx_rel.read_text()
            for i in range(2):
                data=json.loads(orig); data['date_display']='1878 (incremental test '+str(i)+')'
                ctx_rel.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
                r=timed(['nift','build'],d,timeout=600,env=env); inc['single_update'].append({'run':i+1,'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
            ctx_rel.write_text(orig)
            timed(['nift','build'],d,timeout=600,env=env)
        print(name,'inc single done',flush=True)
        # batch 10 artworks contexts
        ctxs=list((d/'generated/data/routes/artworks').glob('*/*.json'))[:10]
        origs={p:p.read_text() for p in ctxs}
        for i in range(2):
            for j,p in enumerate(ctxs):
                data=json.loads(origs[p]); data['date_display']=f'1878 (batch {i}-{j})'; p.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
            r=timed(['nift','build'],d,timeout=600,env=env); inc['batch10_update'].append({'run':i+1,'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
        for p,o in origs.items(): p.write_text(o)
        timed(['nift','build'],d,timeout=600,env=env)
        print(name,'inc batch done',flush=True)
        # shared template edit: append comment to partial used by all (keep valid)
        tpl=d/'templates/partials/head.html' if name=='artic' else d/'templates/partials/head.html'
        torig=tpl.read_text(); tpl.write_text(torig+'\n<!-- incremental bench edit -->\n')
        for i in range(2):
            r=timed(['nift','build'],d,timeout=1200,env=env); inc['shared_template'].append({'run':i+1,'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc']})
        tpl.write_text(torig)
        timed(['nift','build'],d,timeout=1200,env=env)
        res['incremental_10k']=inc
        print(name,'incremental done',flush=True)
        # restore full build for host runtime benchmark
        (d/'.nift/tracked.json').write_text(orig_tracked)
        clean_pages(d)
        timed(['nift','build','--all'],d,timeout=1800,env=env)
        results['implementations'][name]=res
        (ROOT/'bench-results.json').write_text(json.dumps(results,indent=2)+'\n')
    # full-size incremental no-op probe with timeout 300s each (document Nift metadata bottleneck)
    probes={}
    for name in ['artic','artic-agent']:
        d=ROOT/name; env={**os.environ,'ARTIC_DATA_DIR':str(d/'.data')}
        try:
            r=timed(['nift','build'],d,timeout=300,env=env)
            probes[name]={'seconds':r['seconds'],'peak_rss_mb':r['peak_rss_mb'],'rc':r['rc'],'timeout':False}
        except subprocess.TimeoutExpired:
            probes[name]={'seconds':300,'timeout':True}
        print(name,'full incremental probe',probes[name],flush=True)
    results['full_size_incremental_probe']=probes
    (ROOT/'bench-results.json').write_text(json.dumps(results,indent=2)+'\n')
    print('LEAN DONE',flush=True)
if __name__=='__main__': main()
