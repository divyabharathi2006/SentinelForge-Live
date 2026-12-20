import json, os, sqlite3, time, hashlib, secrets
from pathlib import Path, PurePosixPath

def db():
    path=Path(os.getenv('SENTINEL_DB',str(Path(__file__).resolve().parents[1]/'data'/'jobs.sqlite3')))
    path.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path,timeout=10); c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA secure_delete=ON'); return c

def sanitize_result(result):
    if not isinstance(result,dict): return None
    vulnerabilities=[]
    for package in result.get('packages',[]):
        if not isinstance(package,dict) or package.get('state') not in ('matched','potential_match'): continue
        advisories=[]
        for advisory in package.get('advisories',[]):
            if not isinstance(advisory,dict): continue
            advisories.append({key:advisory[key] for key in ('id','severity','source','url') if key in advisory})
        if advisories:
            vulnerabilities.append({
                key:package[key] for key in ('name','version','ecosystem','version_basis') if key in package
            } | {'state':package['state'],'advisories':advisories})
    def safe_findings(key):
        source_findings=[]
        raw_findings=result.get(key)
        if not isinstance(raw_findings,list): return source_findings
        allowed_severities={'critical','high','medium','low','info'}
        for finding in raw_findings[:2000]:
            if not isinstance(finding,dict): continue
            path=finding.get('file')
            if not isinstance(path,str): continue
            normalized=path.replace('\\','/')
            relative=PurePosixPath(normalized)
            line=finding.get('line')
            if (not normalized or normalized.startswith('/') or (len(normalized)>1 and normalized[1]==':')
                    or relative.is_absolute() or '..' in relative.parts
                    or not isinstance(line,int) or isinstance(line,bool) or line<1):
                continue
            severity=str(finding.get('severity','')).lower()
            if severity not in allowed_severities: continue
            source_findings.append({
                'rule_id':str(finding.get('rule_id',''))[:32],
                'severity':severity,
                'title':str(finding.get('title',''))[:160],
                'message':str(finding.get('message',''))[:500],
                'recommendation':str(finding.get('recommendation',''))[:500],
                'file':str(relative)[:500],
                'line':line,
                'category':str(finding.get('category','source'))[:32],
            })
        return source_findings
    source_findings=safe_findings('source_findings')
    configuration_findings=safe_findings('configuration_findings')
    unsupported=result.get('unsupported_files')
    scanned_files=result.get('source_scanned_files',0)
    if not isinstance(scanned_files,int) or isinstance(scanned_files,bool): scanned_files=0
    summary={
        'packages':vulnerabilities,
        'checked':result.get('checked',0),
        'matched':result.get('matched',len(vulnerabilities)),
        'unavailable':result.get('unavailable',0),
        'elapsed_ms':result.get('elapsed_ms',0),
        'unsupported_count':len(unsupported) if isinstance(unsupported,list) else result.get('unsupported_count',0),
        'potential_matches':result.get('potential_matches',0),
        'unresolved_count':result.get('unresolved_count',0),
        'parse_failures':result.get('parse_failures',0),
        'source_scanned_files':min(max(scanned_files,0),500),
        'source_findings':source_findings,
        'configuration_scanned_files':min(max(result.get('configuration_scanned_files',0),0),500)
            if isinstance(result.get('configuration_scanned_files',0),int) and not isinstance(result.get('configuration_scanned_files',0),bool) else 0,
        'configuration_findings':configuration_findings,
        'status':result.get('status','Completed with warnings'),
        'warning_count':len(result.get('warnings',[])) if isinstance(result.get('warnings'),list) else 0,
    }
    if isinstance(result.get('stages'),list):
        summary['stages']=[
            {'name':str(stage.get('name',''))[:80],'status':str(stage.get('status',''))[:40]}
            for stage in result['stages'] if isinstance(stage,dict)
        ][:20]
    discovery=result.get('discovery')
    if isinstance(discovery,dict):
        summary['discovery']={
            key:discovery[key] for key in (
                'total_uploaded_files','archive_entries','recognized_files',
                'manifest_files','lockfiles','source_files','config_files','skipped_files',
                'source_import_files','discovered_imports','unique_import_modules',
                'inventory_records','inventory_displayed_records','inventory_truncated_records',
                'unique_external_candidates','confirmed_package_identities',
                'standard_library_modules','local_project_modules','unresolved_imports',
                'imported_but_undeclared','declared_not_observed','resolved_versions',
                'unresolved_versions','detected_technologies',
            ) if isinstance(discovery.get(key),int) and not isinstance(discovery.get(key),bool)
        }
    inventory_summary=result.get('package_inventory_summary')
    if isinstance(inventory_summary,dict):
        summary['package_inventory_summary']={
            key:value for key,value in inventory_summary.items()
            if isinstance(value,int) and not isinstance(value,bool)
        }
    if result.get('source_findings_truncated'): summary['source_findings_truncated']=True
    if result.get('error'): summary['error']='Assessment failed'
    return summary

def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, token_hash TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL, result TEXT, candidate TEXT, decision TEXT, created_by TEXT);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL REFERENCES jobs(id), at REAL NOT NULL, agent TEXT NOT NULL, message TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, must_change_password INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), ip TEXT NOT NULL, created REAL NOT NULL, last_activity REAL NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, username TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS ai_provider_config(id INTEGER PRIMARY KEY CHECK(id=1), provider TEXT NOT NULL, model TEXT NOT NULL, encrypted_key TEXT NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS application_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);''')
        session_columns={row['name'] for row in c.execute('PRAGMA table_info(sessions)')}
        if 'last_activity' not in session_columns:
            c.execute('ALTER TABLE sessions ADD COLUMN last_activity REAL NOT NULL DEFAULT 0')
        job_columns={row['name'] for row in c.execute('PRAGMA table_info(jobs)')}
        if 'created_by' not in job_columns:
            c.execute('ALTER TABLE jobs ADD COLUMN created_by TEXT')
        c.execute('UPDATE sessions SET last_activity=created WHERE last_activity=0')
        c.execute("UPDATE jobs SET status='interrupted' WHERE status IN ('running','checking_candidate')")
        c.execute("UPDATE jobs SET status='audit_complete',decision=NULL WHERE status IN ('awaiting_review','candidate_not_verified','approved_for_export','rejected')")
        for row in c.execute('SELECT id,result FROM jobs WHERE result IS NOT NULL').fetchall():
            try: sanitized=json.dumps(sanitize_result(json.loads(row['result'])))
            except (TypeError,ValueError,json.JSONDecodeError): sanitized=None
            c.execute('UPDATE jobs SET result=?,candidate=NULL WHERE id=?',(sanitized,row['id']))
        c.execute('UPDATE jobs SET candidate=NULL WHERE candidate IS NOT NULL')
        c.execute('DELETE FROM events')

def digest(token): return hashlib.sha256(token.encode()).hexdigest()

def create(rid,token,kind,created_by=None):
    with db() as c: c.execute('INSERT INTO jobs(id,token_hash,kind,status,created,created_by) VALUES(?,?,?,?,?,?)',(rid,digest(token),kind,'running',time.time(),created_by))

def authorized(rid,token):
    with db() as c: row=c.execute('SELECT * FROM jobs WHERE id=?',(rid,)).fetchone()
    if not row or not token or not secrets.compare_digest(row['token_hash'],digest(token)): return None
    d=dict(row); d.pop('token_hash'); d.pop('created_by',None); d['result']=json.loads(d['result']) if d['result'] else None; d['candidate']=json.loads(d['candidate']) if d['candidate'] else None
    return d

def event(rid,agent,message):
    safe_messages={
        'Intake':('Intake','Dependency inventory accepted.'),
        'Inventory':('Inventory','Supported dependency files discovered.'),
        'Parsing':('Dependency parsing','Manifest and lockfile parsing started.'),
        'Source':('Local source inspection','Local source inspection started.'),
        'Configuration':('Configuration review','Configuration review started.'),
        'Imports':('Import discovery','Static source import discovery started.'),
        'Metadata':('Package metadata','Checking opt-in official registry metadata.'),
        'Report':('Report generation','Assessment report generated.'),
        'Advisory':('Advisory','Checking advisory source.' if message.startswith('Checking') else 'Advisory source checked.'),
        'Review':('Review','Assessment completed.'),
        'System':('System','Assessment status updated.'),
    }
    safe_agent,safe_message=safe_messages.get(agent,('Assessment','Assessment progress updated.'))
    with db() as c:
        exists=c.execute('SELECT 1 FROM events WHERE job=? AND agent=? AND message=? LIMIT 1',
                         (rid,safe_agent,safe_message)).fetchone()
        if not exists:
            c.execute('INSERT INTO events(job,at,agent,message) VALUES(?,?,?,?)',
                      (rid,time.time(),safe_agent,safe_message))

def events(rid,after=0):
    with db() as c: return [dict(r) for r in c.execute('SELECT seq,at,agent,message FROM events WHERE job=? AND seq>? ORDER BY seq',(rid,after))]

def finish(rid,status,result):
    with db() as c: c.execute('UPDATE jobs SET status=?,result=? WHERE id=?',(status,json.dumps(sanitize_result(result)),rid))

def case_history(user_id,limit=100):
    with db() as c:
        rows=c.execute('''SELECT id,kind,status,created,result FROM jobs
                          WHERE created_by=? ORDER BY created DESC LIMIT ?''',(user_id,limit)).fetchall()
    return [{
        'id':row['id'],'kind':row['kind'],'status':row['status'],'created':row['created'],
        'result':json.loads(row['result']) if row['result'] else None,
    } for row in rows]

def create_user(username,password_hash,role='Viewer',must_change_password=False):
    with db() as c:
        rid=secrets.token_hex(16)
        c.execute('INSERT INTO users(id,username,password_hash,role,active,must_change_password,created) VALUES(?,?,?,?,?,?,?)',
                  (rid,username.lower(),password_hash,role,1,1 if must_change_password else 0,time.time()))
        return rid

def get_user_by_username(username):
    with db() as c:
        row=c.execute('SELECT * FROM users WHERE username=?',(username.lower(),)).fetchone()
        return dict(row) if row else None

def create_session(token,user_id,ip):
    now=time.time()
    with db() as c:
        c.execute('INSERT INTO sessions(token_hash,user_id,ip,created,last_activity) VALUES(?,?,?,?,?)',
                  (digest(token),user_id,ip,now,now))

def get_session_user(token,ttl):
    with db() as c:
        row=c.execute('''SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id
                         WHERE s.token_hash=? AND s.last_activity>? AND u.active=1''',
                      (digest(token),time.time()-ttl)).fetchone()
        return dict(row) if row else None

def touch_session(token,ttl):
    now=time.time()
    with db() as c:
        updated=c.execute('''UPDATE sessions SET last_activity=?
                             WHERE token_hash=? AND last_activity>?
                             AND EXISTS (SELECT 1 FROM users WHERE users.id=sessions.user_id AND users.active=1)''',
                          (now,digest(token),now-ttl))
        return updated.rowcount==1

def revoke_session(token):
    with db() as c:
        c.execute('DELETE FROM sessions WHERE token_hash=?',(digest(token),))

def revoke_user_sessions(user_id,except_token=None):
    with db() as c:
        if except_token:
            c.execute('DELETE FROM sessions WHERE user_id=? AND token_hash!=?',(user_id,digest(except_token)))
        else:
            c.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))

def update_password(user_id,password_hash,must_change):
    with db() as c:
        c.execute('UPDATE users SET password_hash=?,must_change_password=? WHERE id=?',
                  (password_hash,1 if must_change else 0,user_id))

def audit(username,action,detail):
    with db() as c:
        c.execute('INSERT INTO audit_log(at,username,action,detail) VALUES(?,?,?,?)',
                  (time.time(),username.lower(),action,detail))

def admin_overview(session_ttl):
    with db() as c:
        counts={
            'users':c.execute('SELECT COUNT(*) FROM users').fetchone()[0],
            'active_users':c.execute('SELECT COUNT(*) FROM users WHERE active=1').fetchone()[0],
            'active_sessions':c.execute('SELECT COUNT(*) FROM sessions WHERE last_activity>?',(time.time()-session_ttl,)).fetchone()[0],
            'assessments':c.execute('SELECT COUNT(*) FROM jobs').fetchone()[0],
            'active_jobs':c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('running','checking_candidate')").fetchone()[0],
            'audit_events':c.execute('SELECT COUNT(*) FROM audit_log').fetchone()[0],
        }
        recent=[dict(row) for row in c.execute(
            'SELECT at,username,action,detail FROM audit_log ORDER BY id DESC LIMIT 10'
        ).fetchall()]
        users=[dict(row) for row in c.execute(
            'SELECT username,role,active,must_change_password,created FROM users ORDER BY created'
        ).fetchall()]
        return {'counts':counts,'recent_activity':recent,'users':users}

def save_ai_config(provider,model,encrypted_key):
    with db() as c:
        c.execute('''INSERT INTO ai_provider_config(id,provider,model,encrypted_key,updated) VALUES(1,?,?,?,?)
                     ON CONFLICT(id) DO UPDATE SET provider=excluded.provider,model=excluded.model,
                     encrypted_key=excluded.encrypted_key,updated=excluded.updated''',
                  (provider,model,encrypted_key,time.time()))

def get_ai_config():
    with db() as c:
        row=c.execute('SELECT provider,model,encrypted_key,updated FROM ai_provider_config WHERE id=1').fetchone()
        return dict(row) if row else None

def clear_ai_config():
    with db() as c:
        c.execute('DELETE FROM ai_provider_config WHERE id=1')

def get_setting(key,default=None):
    with db() as c:
        row=c.execute('SELECT value FROM application_settings WHERE key=?',(str(key),)).fetchone()
        return row['value'] if row else default

def set_setting(key,value):
    with db() as c:
        c.execute('''INSERT INTO application_settings(key,value) VALUES(?,?)
                     ON CONFLICT(key) DO UPDATE SET value=excluded.value''',
                  (str(key),str(value)))

def list_users():
    with db() as c:
        return [dict(row) for row in c.execute(
            'SELECT id,username,role,active,must_change_password,created FROM users ORDER BY created'
        ).fetchall()]
