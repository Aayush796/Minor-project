"""Integration checks for the connected app, using the real simulator."""
import json
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from http.server import HTTPServer
from commsim.server import Application, make_handler, validate_project
from commsim.recorder import replay
from test_core import diamond


def project():
    n,d=diamond(12)
    return {'name':'Manual diamond','network':n,'positions':{'HQ':[500,50]},'demands':d,'incidents':[dict(id='I1',cause='hardware',kind='nodes',target='A',time=1)],'seed':44,'horizon':3,'overload_delay':.5}


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.app=Application(self.temp.name)

    def test_manual_graph_through_save_and_reload(self):
        p=project()
        b=self.app.dispatch('baseline',{'project':p})
        self.assertAlmostEqual(b['base']['baseline']['nodes']['HQ']['load'],12)
        r=self.app.dispatch('simulate',{'project':p})
        self.assertEqual({e['details']['target'] for e in r['events'] if e['kind']=='overload_failure'},{'HB','BT'})
        saved=self.app.dispatch('save',{'run_id':r['run_id']})
        root=Path(self.temp.name)/'dataset'/saved['graph_id']
        state=replay(root,saved['scenario_id'])
        self.assertAlmostEqual(state['routes']['D']['dropped'],12)
        loaded=self.app.dispatch('load',saved)
        self.assertEqual(loaded['project']['positions'],p['positions'])
        self.assertEqual(loaded['base'],r['base'])
        self.assertEqual(len(self.app.dispatch('library',{})['scenarios']),1)
        self.assertEqual(self.app.dispatch('save',{'run_id':r['run_id']}),saved)

    def test_scenarios_share_one_base(self):
        p=project();first=self.app.dispatch('simulate',{'project':p});a=self.app.dispatch('save',{'run_id':first['run_id']})
        p['incidents']=[dict(id='P',cause='power_loss',kind='nodes',target='A',time=1,duration=.2)]
        second=self.app.dispatch('simulate',{'project':p});b=self.app.dispatch('save',{'run_id':second['run_id']})
        self.assertEqual(a['graph_id'],b['graph_id']);self.assertNotEqual(a['scenario_id'],b['scenario_id'])
        self.assertEqual(len(list((Path(self.temp.name)/'dataset').glob('*/base_graph.json'))),1)
        self.assertFalse(any(e['kind']=='overload_failure' for e in second['events']))

    def test_random_generation_and_traffic(self):
        n=self.app.dispatch('generate',{'seed':42})['network'];p=project();p['network']=n;p['demands']=[];p['incidents']=[]
        p['demands']=self.app.dispatch('traffic',{'project':p,'seed':43,'scale':.65})['demands']
        self.assertGreater(len(p['demands']),0)
        self.assertTrue(self.app.dispatch('baseline',{'project':p})['connected'])

    def test_bad_manual_inputs_fail_without_run(self):
        for mutate in [lambda p:p['network']['nodes'][0].update(capacity=-1),lambda p:p['demands'][0].update(target='missing'),lambda p:p['network']['nodes'][0].update(id='__proto__'),lambda p:p['incidents'][0].update(cause='maintenance')]:
            p=project();mutate(p)
            with self.assertRaises((ValueError,TypeError)):self.app.dispatch('simulate',{'project':p})
        self.assertFalse(list(self.app.runs.iterdir()))

    def test_path_traversal_rejected(self):
        for action,args in [('save',{'run_id':'../bad'}),('load',{'graph_id':'..','scenario_id':'x'})]:
            with self.assertRaises(ValueError):self.app.dispatch(action,args)

    def test_http_tokens_and_errors(self):
        server=HTTPServer(('127.0.0.1',0),make_handler(self.app,'test-token'))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            url=f'http://127.0.0.1:{server.server_port}/api/baseline'
            raw=json.dumps({'project':project()}).encode()
            missing=urllib.request.Request(url,raw,{'Content-Type':'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(missing)
            self.assertEqual(error.exception.code,403)
            req=urllib.request.Request(url,raw,{'Content-Type':'application/json','X-App-Token':'test-token'})
            with urllib.request.urlopen(req) as response:self.assertIn('base',json.load(response))
            bad=urllib.request.Request(url,b'{invalid',{'Content-Type':'application/json','X-App-Token':'test-token'})
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(bad)
            self.assertEqual(error.exception.code,400)
        finally:
            server.shutdown();server.server_close();thread.join()
