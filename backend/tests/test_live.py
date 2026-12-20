import io,json,sqlite3,stat,time,zipfile
import httpx, pytest
from fastapi import HTTPException
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from app import engine,store,main,ai_service,intel,auth,source_scan,package_metadata

KEY='local-test-key-with-24-characters'
HEAD={'X-Workspace-Key':KEY}

def test_pins():
    assert engine.detect('requirements-dev.txt')=='pypi'
    assert engine.inventory('pypi','Example_Pkg==1.2.3')=={'example-pkg':'1.2.3'}
    assert engine.inventory('pypi','example>=1.2')=={}
    with pytest.raises(ValueError): engine.inventory('npm','{"dependencies":{"example":"^1.2.3"}}')
    assert engine.inventory('npm','{"dependencies":{"example":"1.2.3"}}')=={'example':'1.2.3'}
    assert engine.inventory('npm','{"name":"my-app","version":"1.0.0","dependencies":{"example":"1.2.3"}}')=={'example':'1.2.3'}
    lock='{"name":"app","version":"1.0.0","lockfileVersion":3,"packages":{"":{"name":"app","version":"1.0.0"},"node_modules/example":{"version":"1.2.3"}}}'
    assert engine.inventory('npm',lock)=={'example':'1.2.3'}
    with pytest.raises(ValueError,match='No dependencies with resolved versions'):
        engine.inventory('npm','{"lockfileVersion":3,"packages":{}}')
    many_packages={'lockfileVersion':3,'packages':{
        f'node_modules/package-{index}':{'version':'1.0.0'} for index in range(66)
    }}
    assert len(engine.inventory('npm',json.dumps(many_packages)))==66
    assert engine.inventory('gradle',"implementation 'org.example:library:1.2.3'")=={'org.example:library':'1.2.3'}
    assert engine.inventory('pypi','[[package]]\nname = "requests"\nversion = "2.32.0"\n')=={'requests':'2.32.0'}
    assert engine.inventory('pub','packages:\n  analyzer:\n    version: "6.4.1"\n')=={'analyzer':'6.4.1'}
    with pytest.raises(ValueError,match='project folder or include package-lock.json'):
        engine.inventory('npm','{"dependencies":{"example":"^1.2.3"}}')
    assert main.shadowed_manifests(['backend/requirements.txt','backend/uv.lock'])=={'backend/requirements.txt'}
    assert not main.shadowed_manifests(['backend/requirements.txt','frontend/uv.lock'])

def test_source_checks_return_metadata_without_source_snippets():
    source='''# password = "commented-secret-value"
password = "private-token-literal"
subprocess.run(user_input, shell=True)
'''
    result=source_scan.scan_files([('project/main.py',source),('project/notes.txt','eval(input())')])
    assert result['scanned_files']==1
    assert [(finding['rule_id'],finding['line']) for finding in result['findings']]==[
        ('SRC001',2),('SRC005',3),
    ]
    assert all('private-token-literal' not in json.dumps(finding) for finding in result['findings'])
    sanitized=store.sanitize_result({
        'source_scanned_files':1,
        'source_findings':result['findings'],
        'packages':[],
    })
    serialized=json.dumps(sanitized)
    assert 'private-token-literal' not in serialized
    assert 'project/main.py' in serialized and 'recommendation' in serialized

def test_project_paths_normalize_windows_and_linux_separators_and_reject_traversal():
    assert main.safe_project_path(r'Traveler-Guard\backend\app.py')=='Traveler-Guard/backend/app.py'
    assert main.safe_project_path('Traveler-Guard/backend/app.py')=='Traveler-Guard/backend/app.py'
    with pytest.raises(HTTPException):
        main.safe_project_path(r'..\outside.py')
    with pytest.raises(HTTPException):
        main.safe_project_path('C:\\outside.py')

def test_partial_report_persists_counts_and_status_but_not_project_inventory():
    stages=[
        {'name':f'Stage {index}','status':'Completed','detail':'private detail'}
        for index in range(14)
    ]
    persisted=store.sanitize_result({
        'status':'Partially assessed',
        'checked':1,
        'matched':0,
        'unavailable':0,
        'potential_matches':0,
        'unresolved_count':1,
        'parse_failures':1,
        'warnings':['private warning with source contents'],
        'stages':stages,
        'discovery':{
            'total_uploaded_files':3,'recognized_files':2,'manifest_files':1,
            'lockfiles':0,'source_files':1,'config_files':0,'skipped_files':1,
            'languages':{'Python':1},
        },
        'resolved_dependencies':[{'name':'private-package','version':'1.0.0','file':'private/path'}],
        'unresolved_dependencies':[{
            'name':'private-package','constraint':'private constraint','file':'private/path',
        }],
        'packages':[],
    })
    serialized=json.dumps(persisted)
    assert persisted['status']=='Partially assessed'
    assert persisted['unresolved_count']==1 and persisted['parse_failures']==1
    assert len(persisted['stages'])==14
    assert persisted['stages'][-1]=={'name':'Stage 13','status':'Completed'}
    assert persisted['discovery']['recognized_files']==2
    assert 'private-package' not in serialized
    assert 'private/path' not in serialized
    assert 'private constraint' not in serialized
    assert 'private warning' not in serialized

def test_source_checks_cover_tls_hashes_and_html_injection_without_flagging_safe_yaml():
    python_source='''yaml.load(data, Loader=yaml.SafeLoader)
requests.get(url, verify=False)
hashlib.md5(data)
'''
    javascript_source='element.innerHTML = value;\n'
    html_source='<img src=javascript:alert(1)>\n'
    result=source_scan.scan_files([
        ('src/client.py',python_source),
        ('src/view.jsx',javascript_source),
        ('src/index.html',html_source),
    ])
    assert [finding['rule_id'] for finding in result['findings']]==['SRC007','SRC008','SRC006','SRC006']

def test_configuration_review_reports_docker_and_workflow_risks():
    result=source_scan.scan_configuration_files([
        ('Dockerfile','FROM example/image:latest\nUSER root\n'),
        ('.github/workflows/build.yml','permissions: write-all\n'),
        ('docs/config.yml','privileged: true\n'),
    ])
    assert result['scanned_files']==2
    assert {(finding['rule_id'],finding['file']) for finding in result['findings']}=={
        ('CFG003','Dockerfile'),
        ('CFG004','Dockerfile'),
        ('CFG005','.github/workflows/build.yml'),
    }

def test_npm_lockfile_preserves_multiple_versions_of_a_package(monkeypatch):
    lock=json.dumps({'lockfileVersion':3,'packages':{
        'node_modules/example':{'version':'1.0.0'},
        'node_modules/parent/node_modules/example':{'version':'2.0.0'},
    }})
    inventory=engine.inventory('npm',lock)
    checked=[]
    monkeypatch.setattr(engine,'osv',lambda client,kind,name,version:
                        checked.append((name,version)) or [])
    report=engine.audit('npm',inventory,lambda *args:None)
    assert sorted(checked)==[('example','1.0.0'),('example','2.0.0')]
    assert len(report['packages'])==2

def test_transport_pagination():
    def handler(req):
        data=json.loads(req.content)
        assert data['package']['name']=='example'
        return httpx.Response(200,json={'vulns':[{'id':'TEST-2'}]} if 'page_token' in data else {'vulns':[{'id':'TEST-1'}],'next_page_token':'next'})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert len(engine.osv(c,'pypi','example','1.0'))==2

def test_large_assessments_use_osv_batch_api(monkeypatch):
    requests=[]
    client_constructor=httpx.Client
    def handler(request):
        requests.append(request)
        queries=json.loads(request.content)['queries']
        return httpx.Response(200,json={'results':[{'vulns':[]} for _ in queries]})
    monkeypatch.setattr(engine.httpx,'Client',lambda **options:
                        client_constructor(transport=httpx.MockTransport(handler),**options))
    packages={f'package-{index}':'1.0.0' for index in range(66)}
    report=engine.audit('npm',packages,lambda *args:None)
    assert report['checked']==66 and report['matched']==0
    assert len(requests)==1 and requests[0].url.path=='/v1/querybatch'

def test_batch_matches_are_verified_with_full_advisory_records(monkeypatch):
    client_constructor=httpx.Client
    def handler(request):
        if request.url.path.endswith('/querybatch'):
            queries=json.loads(request.content)['queries']
            return httpx.Response(200,json={'results':[
                {'vulns':[{'id':'TEST-CVE'}]} if index==0 else {'vulns':[]}
                for index,_ in enumerate(queries)
            ]})
        return httpx.Response(200,json={'vulns':[{
            'id':'TEST-CVE','database_specific':{'severity':'high'},
        }]})
    monkeypatch.setattr(engine.httpx,'Client',lambda **options:
                        client_constructor(transport=httpx.MockTransport(handler),**options))
    packages={f'package-{index}':'1.0.0' for index in range(51)}
    report=engine.audit('npm',packages,lambda *args:None)
    assert report['matched']==1
    assert report['packages'][0]['advisories'][0]['severity']=='high'

def test_unavailable_not_clean(monkeypatch):
    def fail(*args): raise httpx.ConnectError('unavailable')
    monkeypatch.setattr(engine,'osv',fail)
    result=engine.audit('pypi',{'example':'1.0'},lambda *a:None)
    assert result['unavailable']==1 and result['checked']==0

def test_access_and_live_events(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3')); monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    def result(client,kind,name,version): return [{'id':'TEST-1'}] if version=='1.0' else []
    monkeypatch.setattr(engine,'osv',result)
    with TestClient(main.app) as c:
        body={'kind':'pypi','content':'example==1.0','authorized':True}
        assert c.post('/runs',json=body).status_code==401
        s=c.post('/runs',json=body,headers=HEAD).json(); path='/runs/'+s['id']; h={**HEAD,'X-Review-Token':s['review_token']}
        assert c.get(path,headers=HEAD).status_code==404
        assert c.get(path+'/patch',headers=h).status_code==410
        with c.websocket_connect('/ws/'+s['id']) as ws:
            ws.send_json({'key':KEY,'token':s['review_token']}); seen=[]
            while True:
                d=ws.receive_json()
                if d['type']=='complete': break
                seen.append(d)
            assert seen and d['job']['result']['matched']==1
        assert c.post(path+'/candidate',headers=h,json={'content':'example==2.0'}).status_code==410
        assert c.post(path+'/review',headers=h,json={'approved':True}).status_code==410
    with TestClient(main.app) as c: assert c.get(path,headers=h).json()['status']=='audit_complete'

def test_case_history_persists_only_vulnerability_findings(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    monkeypatch.setenv('ADMIN_INITIAL_PASSWORD','temporary-bootstrap-password')
    monkeypatch.setattr(engine,'audit',lambda kind,pins,emit:{
        'packages':[
            {'name':'clean-package','version':'1.0.0','state':'no_known_match','advisories':[]},
            {'name':'vulnerable-package','version':'2.0.0','state':'matched','ecosystem':'pypi',
             'source_file':'private/project/requirements.txt','advisories':[{
                 'id':'CVE-2025-1234','severity':'high','source':'OSV','url':'https://osv.dev/vulnerability/CVE-2025-1234',
                 'details':'not retained',
             }]},
        ],
        'checked':2,'matched':1,'unavailable':0,'elapsed_ms':9,
        'detected_files':[{'file':'private/project/requirements.txt','packages':2}],
    })
    with TestClient(main.app) as client:
        login=client.post('/auth/login',json={'username':'admindivya','password':'temporary-bootstrap-password'})
        assert login.status_code==200
        response=client.post('/runs',json={'kind':'pypi','content':'clean-package==1.0.0\nvulnerable-package==2.0.0','authorized':True})
        assert response.status_code==200
        session=response.json()
        with client.websocket_connect('/ws/'+session['id']) as ws:
            ws.send_json({'token':session['review_token']})
            while True:
                message=ws.receive_json()
                if message['type']=='complete': break
        cases=client.get('/cases')
        assert cases.status_code==200
        result=cases.json()[0]['result']
        assert result['checked']==2 and result['matched']==1
        assert [item['name'] for item in result['packages']]==['vulnerable-package']
        assert 'source_file' not in result['packages'][0]
        assert result['packages'][0]['advisories']==[{
            'id':'CVE-2025-1234','severity':'high','source':'OSV',
            'url':'https://osv.dev/vulnerability/CVE-2025-1234',
        }]
        with store.db() as connection:
            persisted=connection.execute('SELECT result FROM jobs WHERE id=?',(session['id'],)).fetchone()['result']
            messages=[row['message'] for row in connection.execute('SELECT message FROM events WHERE job=?',(session['id'],))]
        assert 'clean-package' not in persisted and 'private/project' not in persisted
        assert all('vulnerable-package' not in event for event in messages)
        client.cookies.clear()
        assert client.get('/cases',headers=HEAD).status_code==401

def test_existing_job_data_is_redacted_during_migration(tmp_path,monkeypatch):
    database=tmp_path/'legacy.sqlite3'
    with sqlite3.connect(database) as connection:
        connection.execute('''CREATE TABLE jobs(
            id TEXT PRIMARY KEY,token_hash TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,
            created REAL NOT NULL,result TEXT,candidate TEXT,decision TEXT)''')
        connection.execute('''CREATE TABLE events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT,job TEXT NOT NULL,at REAL NOT NULL,
            agent TEXT NOT NULL,message TEXT NOT NULL)''')
        connection.execute('''INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)''',(
            'legacy','token','project','audit_complete',1,
            json.dumps({
                'checked':2,'matched':1,'unavailable':0,'elapsed_ms':5,
                'packages':[
                    {'name':'clean-package','version':'1.0.0','state':'no_known_match','advisories':[]},
                    {'name':'vulnerable-package','version':'2.0.0','state':'matched','ecosystem':'pypi',
                     'source_file':'private/project/requirements.txt','advisories':[{'id':'CVE-2025-1234','severity':'high'}]},
                ],
                'detected_files':[{'file':'private/project/requirements.txt','packages':2}],
                'unsupported_files':[{'file':'private/project/secrets.txt','reason':'private'}],
            }),
            json.dumps({'diff':'clean-package==1.0.0'}),
            'approved',
        ))
        connection.execute('INSERT INTO events(job,at,agent,message) VALUES(?,?,?,?)',
                           ('legacy',1,'Advisory','Checking vulnerable-package 2.0.0'))
    monkeypatch.setenv('SENTINEL_DB',str(database))
    store.init()
    with store.db() as connection:
        job=connection.execute('SELECT result,candidate FROM jobs WHERE id=?',('legacy',)).fetchone()
        events=connection.execute('SELECT COUNT(*) FROM events').fetchone()[0]
        columns={row['name'] for row in connection.execute('PRAGMA table_info(jobs)')}
    assert 'created_by' in columns
    assert job['candidate'] is None and events==0
    assert 'clean-package' not in job['result'] and 'private/project' not in job['result']
    assert json.loads(job['result'])['packages'][0]['name']=='vulnerable-package'

def test_password_change_keeps_session_authenticated(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('ADMIN_INITIAL_PASSWORD','temporary-bootstrap-password')
    with TestClient(main.app) as c:
        login=c.post('/auth/login',json={'username':'admindivya','password':'temporary-bootstrap-password'})
        assert login.status_code==200
        assert login.json()['user']['must_change_password'] is True
        assert c.get('/admin/overview').status_code==200
        changed=c.post('/auth/password',json={
            'current_password':'temporary-bootstrap-password',
            'new_password':'new-secure-password-2026',
        })
        assert changed.status_code==200
        assert changed.json()['user']['must_change_password'] is False
        assert c.get('/auth/me').status_code==200
        assert c.get('/resources').status_code==200

def test_existing_session_database_migrates_activity_timestamp(tmp_path,monkeypatch):
    database=tmp_path/'legacy.sqlite3'
    with sqlite3.connect(database) as connection:
        connection.execute('CREATE TABLE sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,ip TEXT NOT NULL,created REAL NOT NULL)')
        connection.execute('INSERT INTO sessions VALUES(?,?,?,?)',('legacy-token','user','local',time.time()))
    monkeypatch.setenv('SENTINEL_DB',str(database))
    store.init()
    with store.db() as connection:
        columns={row['name'] for row in connection.execute('PRAGMA table_info(sessions)')}
        session=connection.execute('SELECT created,last_activity FROM sessions WHERE token_hash=?',('legacy-token',)).fetchone()
    assert 'last_activity' in columns
    assert session['last_activity']==session['created']

def test_inactive_session_expires_and_activity_refreshes_timeout(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    monkeypatch.setenv('ADMIN_INITIAL_PASSWORD','temporary-bootstrap-password')
    with TestClient(main.app) as c:
        login=c.post('/auth/login',json={'username':'admindivya','password':'temporary-bootstrap-password'})
        assert login.status_code==200
        token=c.cookies.get('sentinelforge_session')
        assert f'Max-Age={auth.SESSION_IDLE_TIMEOUT_SECONDS}' in login.headers['set-cookie']
        assert c.post('/auth/activity').status_code==200
        with store.db() as connection:
            connection.execute('UPDATE sessions SET last_activity=? WHERE token_hash=?',
                               (time.time()-auth.SESSION_IDLE_TIMEOUT_SECONDS-1,store.digest(token)))
        assert c.post('/auth/activity').status_code==401
        assert c.get('/auth/me').status_code==401
        assert c.get('/resources').status_code==401
        assert store.admin_overview(auth.SESSION_IDLE_TIMEOUT_SECONDS)['counts']['active_sessions']==0

def test_upload_detects_and_runs_live_advisory_job(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    monkeypatch.setenv('ADMIN_INITIAL_PASSWORD','temporary-bootstrap-password')
    def audit(kind,pins,emit):
        emit('Advisory','Checking actual uploaded inventory')
        return {'packages':[{'name':'example','version':'1.0','state':'matched','advisories':[{'id':'TEST-CVE','severity':'high','source':'OSV','url':'https://osv.dev/'}]}],
                'checked':1,'matched':1,'unavailable':0,'elapsed_ms':7}
    monkeypatch.setattr(engine,'audit',audit)
    with TestClient(main.app) as c:
        login=c.post('/auth/login',json={'username':'admindivya','password':'temporary-bootstrap-password'})
        assert login.status_code==200
        response=c.post('/project/upload',files={'file':('requirements.txt','example==1.0','text/plain')})
        assert response.status_code==200
        session=response.json()
        assert session['detected'][0]['ecosystem']=='pypi'
        with c.websocket_connect('/ws/'+session['id']) as ws:
            ws.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=ws.receive_json()
                if message['type']=='complete':
                    break
        assert message['job']['result']['matched']==0
        assert message['job']['result']['potential_matches']==1
        assert message['job']['result']['packages'][0]['state']=='potential_match'
        assert message['job']['result']['packages'][0]['advisories'][0]['id']=='TEST-CVE'
        history=c.get('/cases')
        assert history.status_code==200 and history.json()[0]['result']['packages'][0]['name']=='example'

def test_project_upload_uses_lockfile_for_all_manifest_dependencies(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    monkeypatch.setattr(engine,'audit',lambda kind,pins,emit:{
        'packages':[{'name':name,'version':version,'state':'no_known_match','advisories':[]} for name,version in pins.items()],
        'checked':len(pins),'matched':0,'unavailable':0,'elapsed_ms':1,
    })
    manifest=json.dumps({'name':'demo','version':'1.0.0','dependencies':{'left-pad':'^1.3.0','lodash':'^4.17.0'}})
    lock_packages={
        '':{'name':'demo','version':'1.0.0'},
        'node_modules/left-pad':{'version':'1.3.0'},
        'node_modules/lodash':{'version':'4.17.21'},
    }
    lock_packages.update({
        f'node_modules/package-{index}':{'version':'1.0.0'} for index in range(64)
    })
    lock=json.dumps({
        'name':'demo','version':'1.0.0','lockfileVersion':3,
        'packages':lock_packages,
    })
    with TestClient(main.app) as c:
        response=c.post('/project/upload',headers=HEAD,files=[
            ('files',('project/package.json',manifest,'application/json')),
            ('files',('project/package-lock.json',lock,'application/json')),
            ('files',('backend/requirements.txt','fastapi>=0.115,<1\n','text/plain')),
        ])
        assert response.status_code==200
        session=response.json()
        assert session['discovery']['manifest_files']==3
        assert session['detected'][1]['ecosystem']=='npm'
        with c.websocket_connect('/ws/'+session['id']) as ws:
            ws.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=ws.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert result['checked']==66
    assert result['unresolved_count']==1
    assert result['unresolved_dependencies'][0]['name']=='fastapi'
    assert result['matched']==0

def test_source_only_project_without_package_manifest_runs_and_retains_only_findings(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    source='password = "private-token-literal"\nsubprocess.run(user_input, shell=True)\n'
    with TestClient(main.app) as c:
        response=c.post('/project/upload',headers=HEAD,files={
            'files':('RSA Lab/main.py',source,'text/x-python'),
        })
        assert response.status_code==200
        session=response.json()
        assert session['detected']==[] and session['source_files']==1
        with c.websocket_connect('/ws/'+session['id']) as ws:
            ws.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=ws.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert result['checked']==0 and result['source_scanned_files']==1
    assert [(item['rule_id'],item['line']) for item in result['source_findings']]==[
        ('SRC001',1),('SRC005',2),
    ]
    with store.db() as connection:
        persisted=connection.execute('SELECT result FROM jobs WHERE id=?',(session['id'],)).fetchone()['result']
    assert 'private-token-literal' not in persisted
    assert 'RSA Lab/main.py' in persisted
    assert 'source_findings' in json.loads(persisted)

def test_source_import_inventory_is_live_and_registry_metadata_is_explicitly_opt_in(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    lookups=[]
    def registry(client,name):
        lookups.append(name)
        return {'name':name,'status':'Metadata available','latest_version':'99.0.0','description':'Registry description'}
    monkeypatch.setitem(package_metadata._REGISTRIES,'pypi',registry)
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,data={'metadata_authorized':'true'},files={
            'files':('src/main.py','import requests\n','text/x-python'),
        })
        assert response.status_code==200
        session=response.json()
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    request_package=next(item for item in result['package_inventory'] if item['name']=='requests')
    assert lookups==['requests']
    assert request_package['version'] is None
    assert request_package['metadata']['latest_version']=='99.0.0'
    assert request_package['metadata_status']=='Metadata available'
    assert result['package_inventory_summary']['imported_but_undeclared']==1
    assert any(stage['name']=='Static source parsing' and stage['status']=='Completed' for stage in result['stages'])
    with store.db() as connection:
        persisted=connection.execute('SELECT result FROM jobs WHERE id=?',(session['id'],)).fetchone()['result']
    persisted_result=json.loads(persisted)
    assert 'package_inventory' not in persisted_result
    assert 'package_inventory_summary' in persisted_result
    assert 'requests' not in persisted

def test_unsupported_upload_returns_actionable_discovery_error(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,files={
            'file':('README.md','documentation only','text/markdown'),
        })
    assert response.status_code==422
    assert 'No supported files were detected' in response.json()['detail']
    assert 'source code' in response.json()['detail']

def test_unpinned_requirements_do_not_block_source_scan(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    with TestClient(main.app) as c:
        response=c.post('/project/upload',headers=HEAD,files=[
            ('files',('Traveler-Guard/backend/requirements-ai.txt','fastapi>=0.1,<1\n','text/plain')),
            ('files',('Traveler-Guard/backend/app.py','eval(user_input)\n','text/x-python')),
        ])
        assert response.status_code==200
        session=response.json()
        assert session['source_files']==1 and session['unsupported_files']==[]
        with c.websocket_connect('/ws/'+session['id']) as ws:
            ws.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=ws.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert result['unsupported_count']==1
    assert result['unresolved_count']==1
    assert result['status']=='Partially assessed'
    assert result['unresolved_dependencies'][0]['constraint']=='<1,>=0.1'
    assert result['source_findings'][0]['rule_id']=='SRC002'

def test_unpinned_python_upload_names_file_and_required_lockfile(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    with TestClient(main.app) as c:
        response=c.post('/project/upload',headers=HEAD,files={
            'file':('backend/requirements.txt','fastapi>=0.115,<1\n','text/plain'),
        })
        assert response.status_code==200
        session=response.json()
        with c.websocket_connect('/ws/'+session['id']) as ws:
            ws.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=ws.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert result['status']=='Partially assessed'
    assert result['checked']==0 and result['source_scanned_files']==0
    assert result['unresolved_dependencies'][0]['file']=='backend/requirements.txt'

def test_cryptzero_unpinned_inventory_api_and_project_upload_continue_independently(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    lookups=[]
    monkeypatch.setattr(engine,'osv',lambda *args:lookups.append(args) or [])
    project=tmp_path/'Cryptzero-test'
    project.mkdir()
    files={
        'requirements.txt':'flask\nrequests>=2.28\ncryptography\nnumpy\npython-dotenv\n',
        'run.py':(
            'import os\nimport requests\nfrom flask import Flask\n'
            'from cryptography.fernet import Fernet\nfrom dotenv import load_dotenv\n\n'
            'print("Dependency discovery test")\n'
        ),
        'main.py':'from utils import helper\n',
        'utils.py':'def helper():\n    return True\n',
    }
    for name,content in files.items():
        (project/name).write_text(content,encoding='utf-8')
    dependency_names={'flask','requests','cryptography','numpy','python-dotenv'}

    def complete(client,session):
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    return message['job']['result']

    with TestClient(main.app) as client:
        legacy=client.post('/runs',headers=HEAD,json={
            'kind':'pypi','content':files['requirements.txt'],'authorized':True,
        })
        assert legacy.status_code==200
        legacy_result=complete(client,legacy.json())
        assert legacy_result['status']=='Partially assessed'
        assert legacy_result['checked']==0 and legacy_result['packages']==[]
        assert {item['name'] for item in legacy_result['unresolved_dependencies']}==dependency_names
        assert not lookups

        upload=client.post('/project/upload',headers=HEAD,files=[
            ('files',(
                f'Cryptzero-test/{path.name}',
                path.read_bytes(),
                'text/plain' if path.name=='requirements.txt' else 'text/x-python',
            ))
            for path in project.iterdir()
        ])
        assert upload.status_code==200
        session=upload.json()
        assert session['source_files']==3
        result=complete(client,session)

    assert result['status']=='Partially assessed'
    assert result['source_scanned_files']==3 and result['checked']==0
    assert {item['name'] for item in result['unresolved_dependencies']}==dependency_names
    inventory={item['name']:item for item in result['package_inventory']}
    assert dependency_names <= inventory.keys()
    assert inventory['numpy']['declared'] is True
    assert inventory['numpy']['imported'] is False
    assert inventory['numpy']['version'] is None
    assert inventory['numpy']['version_evidence']=='Unknown version'
    assert any(item['module']=='os' and item['kind']=='standard_library'
               for item in result['source_imports'])
    assert {'requests','flask','cryptography','dotenv'} <= {
        item['module'].split('.',1)[0] for item in result['source_imports']
    }
    assert not lookups

def test_malformed_python_manifest_does_not_skip_valid_source_inspection(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,files=[
            ('files',('project/pyproject.toml','[project\nname = "broken"\n','text/plain')),
            ('files',('project/run.py','eval(user_input)\n','text/x-python')),
        ])
        assert response.status_code==200
        session=response.json()
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert result['status']=='Partially assessed'
    assert result['parse_failures']==1
    assert result['source_scanned_files']==1
    assert result['source_findings'][0]['rule_id']=='SRC002'
    assert result['dependency_reports'][0]['status']=='Failed'

def test_traveler_guard_nested_upload_continues_source_checks(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,files=[
            ('files',('Traveler-Guard/backend/requirements-ai.txt','fastapi>=0.1,<1\n','text/plain')),
            ('files',('Traveler-Guard/backend/src/app.py','eval(user_input)\n','text/x-python')),
            ('files',('Traveler-Guard/frontend/src/app.js','element.innerHTML = value;\n','text/javascript')),
        ])
        assert response.status_code==200
        session=response.json()
        assert session['discovery']['source_files']==2
        assert session['discovery']['languages']=={'JavaScript':1,'Python':1}
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert result['status']=='Partially assessed'
    assert result['unresolved_dependencies'][0]['file']=='Traveler-Guard/backend/requirements-ai.txt'
    assert result['source_scanned_files']==2
    assert {finding['rule_id'] for finding in result['source_findings']}=={'SRC002','SRC006'}

def test_zip_upload_scans_nested_sources_and_blocks_traversal_and_symlinks(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    archive_buffer=io.BytesIO()
    with zipfile.ZipFile(archive_buffer,'w') as archive:
        archive.writestr('repo/backend/requirements-ai.txt','fastapi>=0.1,<1\n')
        archive.writestr('repo/backend/src/app.py','eval(user_input)\n')
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,files={
            'file':('project.zip',archive_buffer.getvalue(),'application/zip'),
        })
        assert response.status_code==200
        session=response.json()
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    break
        traversal_buffer=io.BytesIO()
        with zipfile.ZipFile(traversal_buffer,'w') as archive:
            archive.writestr('../outside.py','print("not extracted")')
        traversal=client.post('/project/upload',headers=HEAD,files={
            'file':('malicious.zip',traversal_buffer.getvalue(),'application/zip'),
        })
        link_buffer=io.BytesIO()
        with zipfile.ZipFile(link_buffer,'w') as archive:
            link=zipfile.ZipInfo('repo/link.py')
            link.external_attr=(stat.S_IFLNK|0o777)<<16
            archive.writestr(link,'../outside.py')
        symlink=client.post('/project/upload',headers=HEAD,files={
            'file':('symlink.zip',link_buffer.getvalue(),'application/zip'),
        })
    assert traversal.status_code==400
    assert symlink.status_code==400
    assert message['job']['result']['source_findings'][0]['file']=='repo/backend/src/app.py'

def test_malformed_dependency_manifest_does_not_block_source_or_partial_result(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,files=[
            ('files',('frontend/package.json','{"dependencies":','application/json')),
            ('files',('backend/main.py','eval(user_input)\n','text/x-python')),
        ])
        assert response.status_code==200
        session=response.json()
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert result['status']=='Partially assessed'
    assert result['parse_failures']==1
    assert result['source_scanned_files']==1
    assert result['source_findings'][0]['rule_id']=='SRC002'
    assert result['dependency_reports'][0]['status']=='Failed'

def test_failed_osv_lookup_can_be_retried_without_reuploading_project(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    attempts=[]
    def audit(kind,pins,emit):
        attempts.append(1)
        if len(attempts)==1:
            return {'packages':[{'name':'example','version':'1.0.0','state':'unavailable','advisories':[]}],
                    'checked':0,'matched':0,'unavailable':1,'elapsed_ms':1}
        return {'packages':[{'name':'example','version':'1.0.0','state':'matched','advisories':[{
            'id':'TEST-CVE','severity':'high','source':'OSV','url':'https://osv.dev/',
        }]}],'checked':1,'matched':1,'unavailable':0,'elapsed_ms':1}
    monkeypatch.setattr(engine,'audit',audit)
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,files={
            'file':('package-lock.json',json.dumps({
                'lockfileVersion':3,
                'packages':{'node_modules/example':{'version':'1.0.0'}},
            }),'application/json'),
        })
        assert response.status_code==200
        session=response.json()
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    break
        retry=client.post(f"/runs/{session['id']}/retry-advisories",
                          headers={**HEAD,'X-Review-Token':session['review_token']})
    assert retry.status_code==200
    assert retry.json()['result']['unavailable']==0
    assert retry.json()['result']['matched']==1
    assert retry.json()['result']['packages'][0]['state']=='matched'
    assert attempts==[1,1]

def test_project_advisory_limit_is_explicit_and_never_treats_deferred_packages_as_clean(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    audit_sizes=[]
    def audit(kind,pins,emit):
        audit_sizes.append(len(pins))
        return {
            'packages':[{'name':name,'version':version,'state':'no_known_match','advisories':[]}
                        for name,version in pins.items()],
            'checked':len(pins),'matched':0,'unavailable':0,'elapsed_ms':1,
        }
    monkeypatch.setattr(engine,'audit',audit)
    package_json=json.dumps({
        'dependencies':{f'package-{index}':'1.0.0' for index in range(engine.MAX_PACKAGES+1)},
    })
    with TestClient(main.app) as client:
        response=client.post('/project/upload',headers=HEAD,files={
            'file':('package.json',package_json,'application/json'),
        })
        assert response.status_code==200
        session=response.json()
        with client.websocket_connect('/ws/'+session['id']) as websocket:
            websocket.send_json({'key':KEY,'token':session['review_token']})
            while True:
                message=websocket.receive_json()
                if message['type']=='complete':
                    break
    result=message['job']['result']
    assert audit_sizes==[engine.MAX_PACKAGES]
    assert result['checked']==engine.MAX_PACKAGES
    assert result['unresolved_count']==1
    assert result['unresolved_dependencies'][0]['status']=='Partially assessed'
    assert 'not queried' in result['unresolved_dependencies'][0]['reason']

def test_admin_user_creation_and_encrypted_provider_config(tmp_path,monkeypatch):
    monkeypatch.setenv('SENTINEL_DB',str(tmp_path/'jobs.sqlite3'))
    monkeypatch.setenv('ADMIN_INITIAL_PASSWORD','temporary-bootstrap-password')
    monkeypatch.setenv('AI_CREDENTIALS_KEY',Fernet.generate_key().decode())
    monkeypatch.setattr(engine,'osv',lambda client,kind,name,version:[])
    with TestClient(main.app) as c:
        assert c.post('/auth/login',json={'username':'admindivya','password':'temporary-bootstrap-password'}).status_code==200
        created=c.post('/admin/users',json={'username':'newdeveloper','password':'temporary-user-password','role':'Developer'})
        assert created.status_code==200
        assert created.json()['must_change_password'] is True
        configured=c.post('/admin/ai-config',json={'provider':'OpenAI','model':'gpt-4o-mini','api_key':'test-secret-api-key'})
        assert configured.status_code==200
        stored=store.get_ai_config()
        assert 'test-secret-api-key' not in stored['encrypted_key']
        assert c.get('/admin/ai-config').json()=={'configured':True,'provider':'OpenAI','model':'gpt-4o-mini','updated':stored['updated']}
        c.post('/auth/logout',json={})
        login=c.post('/auth/login',json={'username':'newdeveloper','password':'temporary-user-password'})
        assert login.status_code==200
        assert c.get('/resources').status_code==200
        assert c.get('/admin/overview').status_code==403
        job=c.post('/runs',json={'kind':'pypi','content':'example==1.0','authorized':True})
        assert job.status_code==200
        with c.websocket_connect('/ws/'+job.json()['id']) as ws:
            ws.send_json({'token':job.json()['review_token']})
            while True:
                message=ws.receive_json()
                if message['type']=='complete':
                    break
        assert message['job']['result']['checked']==1

def test_cve_keyword_discovery_returns_source_results(monkeypatch):
    monkeypatch.setenv('SENTINEL_WORKSPACE_KEY',KEY)
    expected={'source':'NVD','total_results':1,'results':[{'id':'CVE-2025-1234','summary':'Test finding'}]}
    monkeypatch.setattr(intel,'discover',lambda query:expected)
    with TestClient(main.app) as c:
        response=c.get('/advisories/discover?q=openssl',headers=HEAD)
    assert response.status_code==200
    assert response.json()['results'][0]['id']=='CVE-2025-1234'
