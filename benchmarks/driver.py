#!/usr/bin/env python3
import json, os, re, subprocess, sys, time, base64, urllib.request, urllib.error
from pathlib import Path
BASE=Path(__file__).resolve().parent; STATE=BASE/'state'; STATE.mkdir(exist_ok=True)
TOKEN_FILE=Path.home()/'.bashrc'; TYPE='g6-standard-4'; REGION='us-east'; IMAGE='linode/ubuntu26.04'; PRICE=0.072; BUDGET=10.0; TTL=8
NAME='bench'
def token():
    if os.environ.get('LINODE_CLI_TOKEN'):
        return os.environ['LINODE_CLI_TOKEN'].strip()
    lines=[l for l in TOKEN_FILE.read_text().splitlines() if re.match(r'\s*(?:export\s+)?LINODE_CLI_TOKEN=',l)]
    if not lines:
        raise SystemExit('LINODE_CLI_TOKEN is not set and was not found in ~/.bashrc')
    v=lines[0].split('=',1)[1].strip().strip('"').strip("'")
    return v
def api(method,path,body=None):
    data=json.dumps(body).encode() if body is not None else None
    req=urllib.request.Request('https://api.linode.com/v4'+path,method=method,data=data,headers={'Authorization':'Bearer '+token(),'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=60) as r:
            raw=r.read(); return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw=e.read()
        try: p=json.loads(raw) if raw else {}
        except Exception: p={'raw':raw[:300].decode(errors='replace')}
        return e.code,p
def sf(n): return STATE/f'{n}.json'
def load(n): return json.loads(sf(n).read_text())
def save(n,d): sf(n).write_text(json.dumps(d,indent=2))
def ensure_key():
    key=STATE/'id_ed25519'
    if not key.exists():
        subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(key),'-C','nift-artic'],check=True)
    return key
def create(name=NAME):
    if sf(name).exists(): print('exists',load(name)['id']); return
    key=ensure_key(); pub=key.with_suffix('.pub').read_text().strip()
    hk_path=STATE/f'hostkey-{name}'
    if not hk_path.exists(): subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(hk_path),'-C',f'nift-artic-{name}'],check=True)
    hk=hk_path.read_text(); hp=hk_path.with_suffix('.pub').read_text().strip()
    ud=f'''#cloud-config
ssh_deletekeys: true
ssh_genkeytypes: []
ssh_keys:
  ed25519_private: |
{chr(10).join('    '+l for l in hk.splitlines())}
  ed25519_public: {hp}
disable_root: false
ssh_pwauth: false
users:
  - name: root
    ssh_authorized_keys:
      - {pub}
write_files:
  - path: /etc/ssh/sshd_config.d/10-campaign.conf
    content: |
      Port 22
      PasswordAuthentication no
      PermitRootLogin prohibit-password
runcmd:
  - systemctl disable --now ssh.socket || true
  - systemctl enable ssh.service
  - systemctl restart ssh.service
'''
    pw=base64.urlsafe_b64encode(os.urandom(30)).decode().rstrip('=')+'Aa1!'
    now=time.time(); expires=int(now+TTL*3600)
    body={'type':TYPE,'region':REGION,'image':IMAGE,'label':f'nift-artic-{name}','tags':['nift-artic',f'ttl-{expires}'],'root_pass':pw,'booted':True,'metadata':{'user_data':base64.b64encode(ud.encode()).decode()}}
    code,resp=api('POST','/linode/instances',body)
    if code!=200: raise SystemExit(f'create failed {code}: {resp}')
    ip=next(x for x in resp['ipv4'] if ':' not in x)
    st={'id':resp['id'],'label':resp['label'],'ip':ip,'created':now,'expires':expires,'key':str(key),'known_hosts':str(STATE/f'known_{name}'),'port':22,'status':'created'}
    Path(st['known_hosts']).write_text(f'[{ip}]:22 {hp}\n')
    save(name,st); print(json.dumps({'id':resp['id'],'ip':ip,'label':resp['label']}))
def ssh_opts(st):
    return ['-i',st['key'],'-o',f"UserKnownHostsFile={st['known_hosts']}",'-o','StrictHostKeyChecking=accept-new','-o','BatchMode=yes','-o','ConnectTimeout=15','-o','ServerAliveInterval=30','-p',str(st.get('port',22))]
def ssh(name,args,timeout=3600,check=True):
    st=load(name)
    if isinstance(args,str): args=[args]
    cmd=['ssh',*ssh_opts(st),f"root@{st['ip']}",*args]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout)
    if check and p.returncode!=0: raise RuntimeError(f'ssh failed rc={p.returncode}\nSTDOUT:{p.stdout[-2000:]}\nSTDERR:{p.stderr[-2000:]}')
    return p
def scp(name,local,remote,timeout=3600):
    st=load(name)
    cmd=['scp','-i',st['key'],'-o',f"UserKnownHostsFile={st['known_hosts']}",'-o','StrictHostKeyChecking=accept-new','-o','BatchMode=yes','-P',str(st.get('port',22)),str(local),f"root@{st['ip']}:{remote}"]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout)
    if p.returncode!=0: raise RuntimeError(f'scp failed: {p.stderr[-1000:]}')
def wait(name=NAME,timeout=600):
    st=load(name); end=time.time()+timeout; last=''
    while time.time()<end:
        try:
            p=ssh(name,['true'],timeout=15,check=False)
            if p.returncode==0: print('ssh ready',st['ip']); return
            last=p.stderr[-200:]
        except Exception as e:
            last=str(e)[-200:]
        time.sleep(5)
    raise RuntimeError('wait timeout '+last)
def delete(name=NAME):
    st=load(name); code,_=api('DELETE',f"/linode/instances/{st['id']}")
    for _ in range(36):
        c,_=api('GET',f"/linode/instances/{st['id']}")
        if c==404:
            st['deleted']=time.time(); st['status']='deleted'; save(name,st); print(name,st['id'],'deleted HTTP404'); return
        time.sleep(5)
    raise RuntimeError('not deleted')
def listall():
    c,d=api('GET','/linode/instances?page_size=500'); print(c,[(i['id'],i['label'],i['status']) for i in d.get('data',[])])
if __name__=='__main__':
    ap=__import__('argparse').ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('--name',default=NAME); a=ap.parse_args()
    if a.cmd=='create': create(a.name)
    elif a.cmd=='wait': wait(a.name)
    elif a.cmd=='delete': delete(a.name)
    elif a.cmd=='list': listall()
    elif a.cmd=='ssh':
        p=ssh(a.name,['bash','-lc',sys.stdin.read()] if False else ['true']); print(p.stdout)
