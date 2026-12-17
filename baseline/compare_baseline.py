#!/usr/bin/env python3
"""Compare baseline Laravel export fixtures with a Nift migration's output/context."""
from __future__ import annotations
import argparse, html, json, re, urllib.parse
from collections import Counter
from pathlib import Path

TAG=re.compile(r'<[^>]+>'); WS=re.compile(r'\s+')
def text(s): return WS.sub(' ', html.unescape(TAG.sub(' ', s or ''))).strip()

def load_json(p):
    return json.loads(Path(p).read_text())

def expected_markers(root, route):
    name=route['name']; fam=route['family']
    ctxp=root/'generated/data/routes'/(name+'.json')
    raw=[]
    if fam in ('artworks','artists','galleries','departments','exhibitions'):
        # Load raw dataset record for independent expectations
        rid=name.split('/')[1]
        ep={'artworks':'artworks','artists':'agents','galleries':'galleries','departments':'category-terms','exhibitions':'exhibitions'}[fam]
        data_dir=Path(__file__).resolve().parents[1] / '.data' / 'artic-api-data' / 'json' / ep / (rid + '.json')
        if data_dir.exists():
            d=load_json(data_dir)
            if fam=='artworks':
                if d.get('title'): raw.append(('title',text(d['title'])))
                for k in ['main_reference_number','date_display','artist_display','place_of_origin','medium_display','dimensions','credit_line']:
                    if d.get(k): raw.append((k,text(str(d[k]))[:80]))
                if d.get('description'): raw.append(('description',text(d['description'])[:60]))
            elif fam=='artists':
                raw.append(('title',text(d.get('title') or '')))
            elif fam=='galleries':
                raw.append(('title',text(d.get('title') or '')))
            elif fam=='departments':
                raw.append(('title',text(d.get('title') or '')))
            elif fam=='exhibitions':
                raw.append(('title',text(d.get('title') or '')))
                if d.get('short_description'): raw.append(('short_description',text(d['short_description'])[:60]))
    if not raw and ctxp.exists():
        ctx=load_json(ctxp)
        if ctx.get('title'): raw.append(('title',text(ctx['title'])))
    return raw

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--manifest',required=True)
    ap.add_argument('--baseline-html',required=True)
    ap.add_argument('--migration-root',required=True)
    ap.add_argument('--out',required=True)
    args=ap.parse_args()
    man=load_json(args.manifest); root=Path(args.migration_root)
    bdir=Path(args.baseline_html)
    total=0; statuses=Counter(); title_match=0; canon_match=0; desc_match=0; marker_total=0; marker_missing_mig=0; marker_missing_base=0
    issues=[]
    per_family=Counter(); per_family_markers=Counter()
    for r in man['routes']:
        if r['status']!=200 or 'html_file' not in r: continue
        total+=1; per_family[r['family']]+=1
        bhtml=(bdir/r['html_file']).read_text(errors='ignore')
        mpath=root/'public'/(r['name']+'.html')
        mhtml=mpath.read_text(errors='ignore') if mpath.exists() else ''
        btext=text(bhtml); mtext=text(mhtml)
        btitle=text(r.get('title','')); mtitle_m=re.search(r'<title[^>]*>(.*?)</title>',mhtml,re.S|re.I); mtitle=text(mtitle_m.group(1)) if mtitle_m else ''
        mcan_m=re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']*)["\']',mhtml,re.I); mcan=mcan_m.group(1) if mcan_m else ''
        mdesc_m=re.search(r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']*)["\']',mhtml,re.I); mdesc=html.unescape(mdesc_m.group(1)) if mdesc_m else ''
        if btitle==mtitle: title_match+=1
        elif len(issues)<20: issues.append({'name':r['name'],'kind':'title','baseline':btitle[:120],'migration':mtitle[:120]})
        bcan_path=urllib.parse.unquote(urllib.parse.urlsplit(r.get('canonical','')).path).rstrip('/') or '/'
        mcan_path=urllib.parse.unquote(urllib.parse.urlsplit(mcan).path).rstrip('/') or '/'
        if bcan_path==mcan_path: canon_match+=1
        elif len(issues)<20: issues.append({'name':r['name'],'kind':'canonical','baseline':bcan_path,'migration':mcan_path})
        if r.get('description','')==mdesc: desc_match+=1
        elif len(issues)<20: issues.append({'name':r['name'],'kind':'description','baseline':r.get('description','')[:120],'migration':mdesc[:120]})
        marks=expected_markers(root,r)
        for k,v in marks:
            if not v: continue
            marker_total+=1; per_family_markers[r['family']]+=1
            # compare lowercased/whitespace-collapsed substring, tolerant of HTML breaks
            vv=WS.sub(' ',v).strip().lower()
            in_b=vv in btext.lower(); in_m=vv in mtext.lower()
            if not in_m:
                marker_missing_mig+=1
                if len(issues)<20: issues.append({'name':r['name'],'kind':'marker_missing_migration','marker':k,'value':v[:80]})
            if not in_b:
                marker_missing_base+=1
                if len(issues)<20: issues.append({'name':r['name'],'kind':'marker_missing_baseline','marker':k,'value':v[:80]})
    out={'baseline_pages_compared':total,'families':dict(per_family),'title_match':title_match,'canonical_path_match':canon_match,'description_match':desc_match,
         'markers_checked':marker_total,'marker_missing_migration':marker_missing_mig,'marker_missing_baseline':marker_missing_base,
         'markers_per_family':dict(per_family_markers),'examples':issues,
         'note':'Baseline fixtures are a stratified representative set rendered by the original Laravel application through the local dataset adapter. Image URLs are present only in the baseline (Nift migrations intentionally emit placeholders).'}
    Path(args.out).write_text(json.dumps(out,indent=2)+'\n'); print(json.dumps(out,indent=2))

if __name__=='__main__': main()
