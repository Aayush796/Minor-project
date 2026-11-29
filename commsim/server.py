from .generator import generate, DEFAULT
from .graph import Graph
from .traffic import generate_demands
from .routing import RoutingConfig
from .simulation import baseline, simulate
from .incidents import resolve
from .recorder import digest, replay, write_json
from .ai.predict import predict_scenario
from copy import deepcopy
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import argparse
import errno
import urllib.request
import json
import mimetypes
import re
import secrets
import shutil
import tempfile
import threading
import uuid
import webbrowser
from .generator import generate, DEFAULT
from .graph import Graph
from .traffic import generate_demands
from .routing import RoutingConfig
from .simulation import baseline, simulate
from .incidents import resolve
from .recorder import digest, replay, write_json

ROOT = Path(__file__).resolve().parents[1]
ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')


def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value) or value in ('constructor', 'prototype', '__proto__'):
        raise ValueError('Use an ID with 1–64 letters, numbers, underscores or hyphens, starting with a letter or number.')
    return value


def validate_project(project):
    p = deepcopy(project)
    n = p['network']
    if not 1 <= len(n['nodes']) <= 80 or len(n['links']) > 400:
        raise ValueError('Use 1–80 nodes and at most 400 links in the interactive app.')
    for kind in ('nodes', 'links'):
        for item in n[kind]:
            identifier(item['id'])
    graph = Graph(n)
    demands = p.get('demands', [])
    if len(demands) > 1200 or len(p.get('incidents', [])) > 100:
        raise ValueError('Use at most 1200 demands and 100 incidents per interactive run.')
    seen = set()
    for d in demands:
        identifier(d['id'])
        if d['id'] in seen or d['source'] not in graph.nodes or d['target'] not in graph.nodes or d['source'] == d['target']:
            raise ValueError('Traffic demands need unique IDs and two distinct existing endpoints.')
        seen.add(d['id'])
        from .graph import positive
        positive(d['amount'], 'traffic amount', True)
        if type(d['priority']) is not int or not 0 <= d['priority'] <= 10:
            raise ValueError('Traffic priority must be an integer from 0 to 10.')
    cfg = RoutingConfig(**p.get('routing', {}))
    if cfg.headroom > 3 or cfg.max_paths > 12 or cfg.split_chunks > 32:
        raise ValueError('Maximum headroom is 3, paths 12 and split chunks 32 in the app.')
    resolve(graph, p.get('incidents', []), p.get('seed', 44))
    return p, graph, cfg


class Application:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.runs = self.root/'work/app_runs'
        self.runs.mkdir(parents=True, exist_ok=True)

    def dispatch(self, action, data):
        if action == 'generate':
            cfg = data.get('config', DEFAULT)
            if len(cfg['levels']) > 8 or sum(r[1] for r in cfg['levels']) > 80:
                raise ValueError('Choose at most 8 levels and 80 total nodes.')
            return {'network': generate(int(data.get('seed', 42)), cfg)}
        if action == 'validate':
            p,g,_ = validate_project(data['project'])
            return {'connected': g.connected(), 'project': p}
        if action in ('traffic', 'baseline', 'simulate'):
            p,g,cfg = validate_project(data['project'])
            if action == 'traffic':
                demands = generate_demands(g, int(data.get('seed', 43)), float(data.get('scale', .65)))
                if len(demands)>1200:
                    raise ValueError('Too many demands for interactive mode; use a smaller graph or the batch CLI.')
                return {'demands': demands}
            base = baseline(p['network'], p.get('demands', []), cfg)
            if action == 'baseline':
                return {'base': base, 'connected': g.connected()}
            horizon, delay = float(p.get('horizon',12)), float(p.get('overload_delay',.5))
            if not 0 < horizon <= 10000 or not .000001 <= delay <= 10000:
                raise ValueError('Use a positive horizon up to 10000 hours and overload delay of at least 0.000001 hours.')
            run_id = uuid.uuid4().hex
            folder = self.runs/run_id
            _, path = simulate(base,p.get('incidents',[]),folder,'scenario',int(p.get('seed',44)),horizon,delay)
            replay(folder,'scenario')
            write_json(folder/'project.json',p)
            return self.bundle(folder,'scenario') | {'run_id':run_id}
        if action == 'predict':
            graph_id = identifier(data['graph_id'])
            scenario_id = identifier(data['scenario_id'])

            model_path = self.root / 'dataset' / 'cascade_model.joblib'
            data_root = self.root / 'dataset'

            if not model_path.exists():
                raise FileNotFoundError(
                    f'AI model not found: {model_path}'
                )

            return predict_scenario(
                data_root,
                graph_id,
                scenario_id,
                model_path,
            )
        if action == 'save':
            run_id = identifier(data['run_id'])
            folder = self.runs/run_id
            if not folder.is_dir():
                raise ValueError('Run this scenario before saving it.')
            base = json.loads((folder/'base_graph.json').read_text())
            graph_id = 'manual_'+digest(base)[:20]
            scenario_id = 'scenario_'+run_id[:12]
            target = self.root/'dataset'/graph_id
            target.mkdir(parents=True,exist_ok=True)
            base_file = target/'base_graph.json'
            if base_file.exists():
                if digest(json.loads(base_file.read_text())) != digest(base):
                    raise ValueError('Base hash conflict.')
            else:
                shutil.copyfile(folder/'base_graph.json',base_file)
            destination=target/scenario_id
            if not destination.exists():
                shutil.copytree(folder/'scenario',destination)
                editor=json.loads((folder/'project.json').read_text())
                write_json(destination/'editor.json',{'positions':editor.get('positions',{}),'name':editor.get('name','Untitled network')})
            replay(target,scenario_id)
            return {'graph_id':graph_id,'scenario_id':scenario_id,'path':str(destination)}
        if action == 'library':
            rows=[]
            for base_path in sorted((self.root/'dataset').glob('*/base_graph.json')):
                for manifest_path in sorted(base_path.parent.glob('*/manifest.json')):
                    manifest=json.loads(manifest_path.read_text())
                    if manifest.get('complete'):
                        rows.append({'graph_id':base_path.parent.name,'scenario_id':manifest_path.parent.name,'events':manifest['event_count']})
            return {'scenarios':rows}
        if action == 'load':
            graph_id,scenario_id=identifier(data['graph_id']),identifier(data['scenario_id'])
            root=self.root/'dataset'/graph_id
            bundle=self.bundle(root,scenario_id)
            base=bundle['base'];m=bundle['manifest']
            incidents=[{k:v for k,v in i.items() if k in ('id','cause','kind','target','time','severity','duration') and v is not None} for i in m['resolved_incidents']]
            editor_file=root/scenario_id/'editor.json'
            editor=json.loads(editor_file.read_text()) if editor_file.exists() else {}
            bundle['project']={'name':editor.get('name',graph_id),'network':base['network'],'demands':base['demands'],'routing':base['routing_config'],'incidents':incidents,'positions':editor.get('positions',{}),'seed':m['seed'],'horizon':m['horizon'],'overload_delay':m['overload_delay']}
            return bundle
        raise ValueError('Unknown action.')

    @staticmethod
    def bundle(folder,scenario):
        replay(folder,scenario)
        return {'base':json.loads((folder/'base_graph.json').read_text()),'events':[json.loads(s) for s in (folder/scenario/'events.jsonl').read_text().splitlines()], 'manifest':json.loads((folder/scenario/'manifest.json').read_text()),'checkpoints':[json.loads(s) for s in (folder/scenario/'checkpoints.jsonl').read_text().splitlines()]}


def make_handler(app, token):
    class Handler(BaseHTTPRequestHandler):
        def send(self,status,body,content_type='application/json'):
            raw=json.dumps(body,allow_nan=False).encode() if content_type=='application/json' else body
            self.send_response(status)
            self.send_header('Content-Type',content_type)
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'")
            self.end_headers();self.wfile.write(raw)

        def local(self):
            return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')

        def do_GET(self):
            if not self.local():return self.send(403,{'error':'Local requests only.'})
            if self.path == '/health':
                return self.send(200,{'application':'Network Studio','root':str(app.root)})
            files={'/':'index.html','/app.css':'app.css','/app.js':'app.js','/model.mjs':'model.mjs'}
            name=files.get(self.path.split('?')[0])
            if not name:return self.send(404,{'error':'Not found.'})
            path=app.root/'app'/name
            raw=path.read_bytes()
            if name=='index.html':raw=raw.replace(b'__TOKEN__',token.encode())
            return self.send(200,raw, 'text/javascript' if name.endswith(('.js','.mjs')) else mimetypes.guess_type(name)[0] or 'text/plain')

        def do_POST(self):
            if not self.local() or self.headers.get('X-App-Token') != token:
                return self.send(403,{'error':'Reload the app to reconnect.'})
            if self.headers.get('Content-Type','').split(';')[0] != 'application/json':
                return self.send(415,{'error':'JSON input required.'})
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=2000000:raise ValueError('Request is empty or exceeds 2 MB.')
                payload=json.loads(self.rfile.read(length))
                result=app.dispatch(self.path.removeprefix('/api/'),payload)
                self.send(200,result)
            except (ValueError,TypeError,KeyError,OSError,OverflowError) as e:
                self.send(400,{'error':str(e)})

        def log_message(self,*args):pass
    return Handler


def main():
    parser=argparse.ArgumentParser(description='Open the local graph editor and simulator.')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    try:
        server=HTTPServer(('127.0.0.1',args.port),make_handler(Application(),secrets.token_urlsafe(32)))
    except OSError as error:
        if error.errno == errno.EADDRINUSE:
            url=f'http://127.0.0.1:{args.port}/'
            try:
                with urllib.request.urlopen(url+'health',timeout=2) as response:
                    running=json.load(response)
                if running.get('application')=='Network Studio' and running.get('root')==str(ROOT):
                    print(f'Network Studio is already running at {url}')
                    if not args.no_browser:webbrowser.open(url)
                    return
            except (OSError,ValueError):pass
            parser.exit(1,f'Port {args.port} is in use. Close that server, or run with --port 8766.\n')
        raise
    url=f'http://127.0.0.1:{server.server_port}/'
    print(f'Network Studio is running at {url}',flush=True)
    print('Keep this window open. Press Ctrl+C to stop.',flush=True)
    if not args.no_browser:threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__=='__main__':main()
