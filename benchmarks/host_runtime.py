#!/usr/bin/env python3
"""Runtime/deployment benchmark host script: static Nginx vs original Laravel+PHP-FPM."""
import base64, json, os, re, subprocess, time, shutil, sys
from pathlib import Path
ROOT = Path('/root/work')
BASE = Path('/var/www/baseline')
IN = Path('/root/in')
RESULTS = {}


def sh(cmd, cwd=None, timeout=3600, check=True):
    p = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f'cmd failed {cmd}: {p.stderr[-2000:]}')
    return p


def setup():
    print('installing packages...', flush=True)
    sh('apt-get update -qq')
    sh('DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nginx postgresql php8.5-fpm php8.5-cli php8.5-pgsql php8.5-xml php8.5-gmp php8.5-mbstring php8.5-curl php8.5-zip php8.5-intl php8.5-bcmath wrk apache2-utils')
    sh('chmod 755 /root; mkdir -p /var/www')
    sh('chmod -R a+rX /root/work/artic/public /root/work/artic-agent/public', check=False)
    if not (BASE / 'laravel').exists():
        BASE.mkdir(parents=True, exist_ok=True)
        sh(f'mkdir -p {BASE}/laravel && tar xzf {IN}/baseline-laravel.tar.gz -C {BASE}/laravel')
    lar = BASE / 'laravel'
    if not (lar / 'frontend/icons/logo--outline--92.svg').exists():
        sh(f'tar xzf {IN}/frontend-icons.tar.gz -C {lar}')
    sh('chmod -R 755 /var/www/baseline; chmod -R 777 /var/www/baseline/laravel/storage /var/www/baseline/laravel/bootstrap/cache')
    print('postgres setup...', flush=True)
    sh("su - postgres -c \"psql -tc \\\"SELECT 1 FROM pg_roles WHERE rolname='artic'\\\" | grep -q 1 || psql -c \\\"CREATE USER artic WITH PASSWORD 'artic';\\\"\"")
    sh("su - postgres -c \"psql -tc \\\"SELECT 1 FROM pg_database WHERE datname='artic'\\\" | grep -q 1 || psql -c \\\"CREATE DATABASE artic OWNER artic;\\\"\"")
    sh('pg_ctlcluster 16 main start || pg_ctlcluster 18 main start || service postgresql start', check=False)
    time.sleep(2)
    envtext = '''APP_NAME='AIC'
APP_ENV='local'
APP_KEY='__APP_KEY__'
APP_DEBUG=false
APP_LOG_LEVEL='debug'
APP_URL='http://www.artic.edu'
ADMIN_APP_URL='http://www.artic.edu'
ADMIN_APP_STRICT=true
ALLOWED_DOMAINS='www.artic.edu,127.0.0.1,localhost'
KIOSK_DOMAIN='kiosk.localhost'
TWILL_DEV_MODE=false
LOG_LEVEL='error'
LOG_CHANNEL='stderr'
DB_CONNECTION='pgsql'
DB_HOST='127.0.0.1'
DB_PORT='5432'
DB_DATABASE='artic'
DB_USERNAME='artic'
DB_PASSWORD='artic'
TOURS_DB_CONNECTION='pgsql'
TOURS_DB_HOST='127.0.0.1'
TOURS_DB_PORT='5432'
TOURS_DB_DATABASE='artic'
TOURS_DB_USERNAME='artic'
TOURS_DB_PASSWORD='artic'
CACHE_STORE='file'
CACHE_DRIVER='file'
SESSION_DRIVER='file'
QUEUE_CONNECTION='sync'
BROADCAST_DRIVER='log'
MAIL_DRIVER='log'
API_BASE_URI='http://127.0.0.1:18082'
API_PUBLIC_URI='http://127.0.0.1:18082'
API_CACHE_ENABLED=true
API_CACHE_TTL=3600
API_LOGGER=false
SENTRY_LARAVEL_DSN=
SENTRY_ENABLE_LOGS=false
RECAPTCHA_KEY=
RECAPTCHA_SECRET=
HTTPAUTH_USER=
HTTPAUTH_PASS=
DAMS_BASE_URL='http://127.0.0.1:18082/iiif/'
DISABLE_EXTRA_SCRIPTS=false
USE_COMPILED_REVASSETS=true
DISABLE_CAPTCHA=true
SHOW_DEFAULT_RELATED_ITEMS=false
'''
    app_key = 'base64:' + base64.b64encode(os.urandom(32)).decode()
    (lar / '.env').write_text(envtext.replace('__APP_KEY__', app_key))
    sh('php artisan config:clear && php artisan cache:clear && php artisan route:clear', cwd=lar, check=False)
    r = sh('php artisan migrate:fresh --force', cwd=lar, timeout=1800, check=False)
    if r.returncode != 0:
        print('migrate failed', r.stdout[-3000:], r.stderr[-3000:], flush=True)
        raise SystemExit(1)
    sh('php artisan db:seed --class=PagesTableSeeder --force && php artisan db:seed --class=HoursTableSeeder --force', cwd=lar, timeout=300)
    r = sh('psql "postgresql://artic:artic@127.0.0.1:5432/artic" -q -f /root/in/exhibitions.sql', cwd=lar, timeout=600, check=False)
    if r.returncode != 0:
        print('exhibitions sql failed', r.stderr[-1000:], flush=True)
    shutil.copy2(IN / 'api_adapter.py', BASE / 'api_adapter.py')
    sh("pkill -f 'api_adapter.py' || true", check=False)
    sh(f'cd {BASE} && ARTIC_DATA_DIR=/root/data/artic-api-data nohup python3 api_adapter.py --port 18082 > {BASE}/api-adapter.log 2>&1 < /dev/null & echo $! > {BASE}/api-adapter.pid')
    print('waiting adapter...', flush=True)
    for _ in range(180):
        r = sh("curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18082/api/v1/artworks/11", check=False)
        if r.stdout.strip() == '200':
            break
        time.sleep(2)
    else:
        raise RuntimeError('adapter not ready')
    sock = '/run/php/php8.5-fpm.sock'
    # ensure php-fpm listens on tcp 9000 (robust across socket path conventions)
    pool = sh("ls /etc/php/*/fpm/pool.d/www.conf | head -1", check=False).stdout.strip()
    if pool:
        ver = pool.split('/')[3]
        sh(f"sed -i 's#^listen = .*#listen = 127.0.0.1:9000#' {pool}")
        sh(f'systemctl restart php{ver}-fpm || service php{ver}-fpm restart')
    time.sleep(2)
    nginx = '''worker_processes auto;
pid /run/nginx.pid;
events { worker_connections 4096; multi_accept on; }
http {
  include /etc/nginx/mime.types;
  default_type application/octet-stream;
  sendfile on; tcp_nopush on; keepalive_timeout 65; server_tokens off;
  gzip on; gzip_comp_level 5; gzip_min_length 256; gzip_proxied any;
  gzip_types text/plain text/css text/javascript application/javascript application/json application/xml image/svg+xml;
  access_log off; error_log /var/log/nginx/error.log warn;
  server { listen 8080 default_server; root /root/work/artic/public; index index.html;
    location / { try_files $uri $uri.html $uri/ =404; }
    location /assets/ { expires 1y; add_header Cache-Control "public, immutable"; }
  }
  server { listen 8081; root /root/work/artic-agent/public; index index.html;
    location / { try_files $uri $uri.html $uri/ =404; }
    location /assets/ { expires 1y; add_header Cache-Control "public, immutable"; }
  }
  server { listen 8082; root /var/www/baseline/laravel/public; index index.php;
    location / { try_files $uri $uri/ /index.php?$query_string; }
    location ~ \\.php$ {
      include snippets/fastcgi-php.conf;
      fastcgi_pass 127.0.0.1:9000;
      fastcgi_param HTTP_HOST www.artic.edu;
      fastcgi_param SERVER_NAME www.artic.edu;
      fastcgi_read_timeout 120;
    }
    location /dist/ { expires 1y; add_header Cache-Control "public, immutable"; }
  }
}
'''
    Path('/etc/nginx/nginx.conf').write_text(nginx)
    sh('systemctl stop nginx || service nginx stop', check=False)
    sh('nginx -t && (systemctl restart nginx || service nginx restart)')
    time.sleep(2)
    for u in ['http://127.0.0.1:8080/artworks/27992/a-sunday-on-la-grande-jatte-1884',
              'http://127.0.0.1:8081/artworks/27992/a-sunday-on-la-grande-jatte-1884',
              'http://127.0.0.1:8082/artworks/27992/a-sunday-on-la-grande-jatte-1884',
              'http://127.0.0.1:8082/artists/40482/paul-cezanne']:
        r = sh(f"curl -s -m 90 -o /dev/null -w '%{{http_code}} %{{time_total}} %{{size_download}}' '{u}'", check=False)
        print('check', u, r.stdout, r.stderr[:300], flush=True)
        if not r.stdout.startswith('200'):
            print('WARN status', u, r.stdout, flush=True)


def sample_procs():
    out = sh('ps -eo pid,rss,comm,args --no-headers', check=False).stdout
    tots = {'nginx': 0, 'php-fpm': 0, 'api_adapter': 0, 'postgres': 0}
    for line in out.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) < 3:
            continue
        rss = int(parts[1]) if parts[1].isdigit() else 0
        comm = parts[2]
        args = parts[3] if len(parts) > 3 else ''
        if comm == 'nginx': tots['nginx'] += rss
        elif 'fpm' in comm or 'php-fpm' in args: tots['php-fpm'] += rss
        elif comm == 'python3' and 'api_adapter' in args: tots['api_adapter'] += rss
        elif comm == 'postgres': tots['postgres'] += rss
    return {k: round(v / 1024, 1) for k, v in tots.items()}


def cpu_snapshot():
    out = sh('ps -eo pid,comm,args --no-headers', check=False).stdout
    groups = {'nginx': 0, 'php-fpm': 0, 'api_adapter': 0, 'postgres': 0}
    pids = {k: [] for k in groups}
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 2:
            continue
        pid, comm = parts[0], parts[1]
        args = parts[2] if len(parts) > 2 else ''
        grp = None
        if comm == 'nginx': grp = 'nginx'
        elif 'fpm' in comm or 'php-fpm' in args: grp = 'php-fpm'
        elif comm == 'python3' and 'api_adapter' in args: grp = 'api_adapter'
        elif comm == 'postgres': grp = 'postgres'
        if grp:
            pids[grp].append(pid)
    for grp, ps in pids.items():
        for pid in ps:
            try:
                txt = Path(f'/proc/{pid}/stat').read_text().replace(') ', ') ').split()
                # fields after comm; utime=14, stime=15 1-indexed in original => indexes 13/14 after comm stable
                groups[grp] += int(txt[13]) + int(txt[14])
            except Exception:
                pass
    return groups


def monitor_start():
    code = '''import time,json,subprocess
samples=[]
def snap():
    out=subprocess.check_output("ps -eo rss,comm,args --no-headers",shell=True,text=True)
    t={'nginx':0,'php-fpm':0,'api_adapter':0,'postgres':0}
    for line in out.splitlines():
        p=line.strip().split(None,2)
        if len(p)<2: continue
        rss=int(p[0]); comm=p[1]; args=p[2] if len(p)>2 else ''
        if comm=='nginx': t['nginx']+=rss
        elif 'fpm' in comm or 'php-fpm' in args: t['php-fpm']+=rss
        elif comm=='python3' and 'api_adapter' in args: t['api_adapter']+=rss
        elif comm=='postgres': t['postgres']+=rss
    return {k:round(v/1024,1) for k,v in t.items()}
for i in range(600):
    samples.append(snap())
    if i%5==0:
        json.dump(samples,open('/root/work/rss-samples.json','w'))
    time.sleep(0.2)
json.dump(samples,open('/root/work/rss-samples.json','w'))
'''
    Path('/root/work/rssmon.py').write_text(code)
    sh("pkill -f rssmon.py || true; rm -f /root/work/rss-samples.json; nohup python3 /root/work/rssmon.py >/dev/null 2>&1 < /dev/null & echo started", check=False)


def rss_peak():
    try:
        s = json.loads(Path('/root/work/rss-samples.json').read_text())
    except Exception:
        return {}
    if not s:
        return {}
    return {k: max(x[k] for x in s) for k in s[0]}


def wrk_run(name, url, duration=10, threads=2, conns=20):
    cpu0 = cpu_snapshot(); t0 = time.monotonic()
    r = sh(f"wrk -t{threads} -c{conns} -d{duration}s --latency '{url}'", timeout=duration + 90, check=False)
    wall = time.monotonic() - t0
    cpu1 = cpu_snapshot()
    txt = r.stdout

    def num(pat):
        m = re.search(pat, txt)
        return m.group(1) if m else None

    def ms(pat):
        m = re.search(pat, txt)
        if not m:
            return None
        try:
            val = float(m.group(1))
        except Exception:
            return None
        unit = m.group(2) if m.lastindex and m.lastindex >= 2 else 'ms'
        return val * 1000 if unit == 's' else val

    cpu_delta = {k: round((cpu1[k] - cpu0[k]) / 100 / wall * 100, 1) for k in cpu0}
    return {'name': name, 'url': url, 'threads': threads, 'connections': conns, 'duration_s': duration,
            'requests_per_sec': float(num(r'Requests/sec:\s+([\d.]+)')) if num(r'Requests/sec:\s+([\d.]+)') else None,
            'transfer_per_sec': num(r'Transfer/sec:\s+([\d.]+\w+)'),
            'latency_avg_ms': ms(r'Latency\s+([\d.]+)(ms|s)'),
            'latency_p50_ms': ms(r'50%\s+([\d.]+)(ms|s)'),
            'latency_p90_ms': ms(r'90%\s+([\d.]+)(ms|s)'),
            'latency_p99_ms': ms(r'99%\s+([\d.]+)(ms|s)'),
            'latency_max_ms': ms(r'max\s+([\d.]+)(ms|s)'),
            'cpu_percent_by_group': cpu_delta, 'raw_tail': txt[-500:], 'rc': r.returncode}


def main():
    setup()
    urls = {
        'artwork': '/artworks/27992/a-sunday-on-la-grande-jatte-1884',
        'artist': '/artists/40482/paul-cezanne',
        'gallery': '/galleries/2/east-garden-at-columbus-drive',
        'exhibition': '/exhibitions/10025/radical-clay-contemporary-women-artists-from-japan',
        'home': '/', 'collection': '/collection',
    }
    cold = {}
    for label, port in [('faithful_static', 8080), ('agent_static', 8081), ('laravel', 8082)]:
        if label == 'laravel':
            sh('systemctl restart php8.5-fpm || true', check=False)
            sh('php artisan cache:clear', cwd=BASE / 'laravel', check=False)
            time.sleep(1)
        vals = []
        for i in range(3):
            r = sh(f"curl -s -m 120 -o /dev/null -w '%{{http_code}} %{{time_total}} %{{size_download}}' 'http://127.0.0.1:{port}{urls['artwork']}'", check=False)
            vals.append(r.stdout.strip())
        cold[label] = vals
    RESULTS['cold_start_curl'] = cold
    for key in ['artwork', 'artist', 'gallery', 'exhibition']:
        sh(f"curl -s -m 90 -o /dev/null 'http://127.0.0.1:8082{urls[key]}'", check=False)
    monitor_start()
    load = {}
    tests = []
    for label, port in [('faithful_static', 8080), ('agent_static', 8081), ('laravel', 8082)]:
        paths = ['artwork', 'artist', 'gallery', 'exhibition'] if label == 'laravel' else ['artwork', 'artist', 'gallery', 'exhibition', 'home', 'collection']
        for key in paths:
            tests.append((label, port, key))
    for label, port, key in tests:
        r = wrk_run(f'{label}:{key}', f'http://127.0.0.1:{port}{urls[key]}', duration=10, threads=2, conns=20)
        load[f'{label}:{key}'] = r
        print('wrk', label, key, r['requests_per_sec'], r['latency_p99_ms'], flush=True)
    for label, port in [('faithful_static', 8080), ('agent_static', 8081), ('laravel', 8082)]:
        r = wrk_run(f'{label}:artwork-c100', f'http://127.0.0.1:{port}{urls["artwork"]}', duration=10, threads=4, conns=100)
        load[f'{label}:artwork-c100'] = r
        print('wrk c100', label, r['requests_per_sec'], r['latency_p99_ms'], flush=True)
    # uncached Laravel
    sh("sed -i 's/^API_CACHE_ENABLED=.*/API_CACHE_ENABLED=false/' /var/www/baseline/laravel/.env && cd /var/www/baseline/laravel && php artisan config:clear && php artisan cache:clear", check=False)
    sh('systemctl restart php8.5-fpm || true', check=False)
    time.sleep(2)
    for key in ['artwork', 'artist', 'gallery', 'exhibition']:
        sh(f"curl -s -m 90 -o /dev/null 'http://127.0.0.1:8082{urls[key]}'", check=False)
    for key in ['artwork', 'artist', 'gallery', 'exhibition']:
        r = wrk_run(f'laravel_uncached:{key}', f'http://127.0.0.1:8082{urls[key]}', duration=10, threads=2, conns=20)
        load[f'laravel_uncached:{key}'] = r
        print('wrk uncached', key, r['requests_per_sec'], r['latency_p99_ms'], flush=True)
    time.sleep(1)
    RESULTS['load'] = load
    RESULTS['process_rss_peak_mb'] = rss_peak()
    RESULTS['process_rss_idle_mb'] = sample_procs()
    RESULTS['footprint'] = {}
    for label, path in [('faithful_static', '/root/work/artic'), ('agent_static', '/root/work/artic-agent'), ('baseline_laravel', '/var/www/baseline/laravel')]:
        p = Path(path)
        def du(pth):
            r = sh(f'du -sb "{pth}" 2>/dev/null | cut -f1', check=False)
            try:
                return int(r.stdout.strip())
            except Exception:
                return None
        info = {'total_bytes': du(p)}
        if label == 'baseline_laravel':
            info['vendor_bytes'] = du(p / 'vendor'); info['public_bytes'] = du(p / 'public')
            info['db_size_bytes'] = int(sh("psql 'postgresql://artic:artic@127.0.0.1:5432/artic' -tAc \"SELECT pg_database_size('artic')\"", check=False).stdout.strip() or 0)
            info['runtime_requirements'] = ['nginx', 'php-fpm 8.5 + extensions (pgsql, xml, gmp, mbstring, curl, zip, intl, bcmath)', 'PostgreSQL', 'local dataset adapter (or production API)', 'API file cache']
        else:
            info['public_bytes'] = du(p / 'public'); info['assets_bytes'] = du(p / 'public/assets')
            info['runtime_requirements'] = ['nginx static only (no PHP, no database, no Node)']
        RESULTS['footprint'][label] = info
    RESULTS['deployment'] = {'nift_binary_bytes': Path('/root/work/nift').stat().st_size,
        'python_version': sh('python3 --version').stdout.strip(), 'php_version': sh('php -v | head -1').stdout.strip(),
        'nginx_version': sh('nginx -v 2>&1').stdout.strip(),
        'static_servers': 2, 'laravel_processes': 'nginx + php-fpm pool + PostgreSQL + API adapter'}
    Path('/root/work/runtime-results.json').write_text(json.dumps(RESULTS, indent=2) + '\n')
    print('RUNTIME DONE', flush=True)


if __name__ == '__main__':
    main()
