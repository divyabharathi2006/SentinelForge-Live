import asyncio, hashlib, logging, os, secrets, uuid, time, re, stat
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Header, Depends, Request, Response, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import httpx, psutil
from . import store, intel, engine, auth, website, ai_service, source_scan, source_imports, package_metadata, dependency_parsers

pool=ThreadPoolExecutor(max_workers=2)
slots=__import__('threading').BoundedSemaphore(4)
live_reports={}
live_reports_lock=Lock()
LIVE_REPORT_LIMIT=8
_BUILD_FILES=('main.py','engine.py','dependency_parsers.py')
_BUILD_DIGEST=hashlib.sha256(b''.join(
    (Path(__file__).with_name(filename)).read_bytes() for filename in _BUILD_FILES
)).hexdigest()[:12]
@asynccontextmanager
async def lifespan(app):
    if os.getenv('SENTINEL_ENV','').lower() in ('development','dev','local'):
        logging.getLogger('uvicorn.error').info('SentinelForge backend build_id=%s',_BUILD_DIGEST)
    store.init()
    app.state.admin_bootstrap = auth.bootstrap_admin()
    yield
app=FastAPI(title='SentinelForge Live',version='1.0.0',lifespan=lifespan)
origins=['http://localhost:3000','http://127.0.0.1:3000']
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','DELETE'],allow_headers=['Content-Type','X-Review-Token','X-Workspace-Key','X-CSRF-Token'],allow_credentials=True)

def workspace(request:Request,x_workspace_key:str=Header(default='')):
    session_token=request.cookies.get('sentinelforge_session')
    user=auth.session_user(session_token)
    if user:
        return user
    key=os.getenv('SENTINEL_WORKSPACE_KEY','')
    if len(key)<24: raise HTTPException(503,'Set SENTINEL_WORKSPACE_KEY to at least 24 characters on the backend.')
    if not isinstance(x_workspace_key,str) or not secrets.compare_digest(key.encode(),x_workspace_key.encode()):
        raise HTTPException(401,'Authentication required')

class Submission(BaseModel):
    kind:str
    content:str=Field(min_length=1,max_length=30000)
    authorized:bool
class Advisory(BaseModel): identifier:str=Field(max_length=64)
class LoginRequest(BaseModel):
    username:str=Field(min_length=1,max_length=64)
    password:str=Field(min_length=1,max_length=256)
class PasswordChange(BaseModel):
    current_password:str=Field(min_length=1,max_length=256)
    new_password:str=Field(min_length=12,max_length=256)
class WebsiteRequest(BaseModel):
    url:str=Field(min_length=8,max_length=2048)
    authorized:bool
class NewUser(BaseModel):
    username:str=Field(min_length=3,max_length=32,pattern=r'^[A-Za-z0-9_.-]+$')
    password:str=Field(min_length=12,max_length=256)
    role:str=Field(default='Developer')
class AIProviderConfig(BaseModel):
    provider:str
    model:str=Field(min_length=1,max_length=120)
    api_key:str=Field(default='',max_length=4096)
class AIQuestion(BaseModel):
    question:str=Field(min_length=1,max_length=5000)
    authorized_to_share:bool
class VisualEffectsConfig(BaseModel):
    beach_sand_enabled:bool|None=None
    vessels_enabled:bool|None=None
    day_night_mode:str|None=None
    rain_mode:str|None=None
    clouds_birds_enabled:bool|None=None

_ALLOWED_DAY_NIGHT={'auto','morning','day','sunset','night'}
_ALLOWED_RAIN={'sometimes','on','off'}

def _visual_effects_state():
    day_night=store.get_setting('day_night_mode','auto').lower()
    if day_night not in _ALLOWED_DAY_NIGHT:
        day_night='auto'
    rain=store.get_setting('rain_mode','sometimes').lower()
    if rain not in _ALLOWED_RAIN:
        rain='sometimes'
    return {
        'beach_sand_enabled':store.get_setting('beach_sand_enabled','true').lower()=='true',
        'vessels_enabled':store.get_setting('vessels_enabled','true').lower()=='true',
        'day_night_mode':day_night,
        'rain_mode':rain,
        'clouds_birds_enabled':store.get_setting('clouds_birds_enabled','true').lower()=='true',
    }

def parsed(kind,content):
    if kind.lower() in ('pypi','python'):
        report=dependency_parsers.parse_file('requirements.txt',content.encode())
        resolved,unresolved,warnings=dependency_parsers.resolve_priorities([report])
        grouped={}
        for dependency in resolved:
            grouped.setdefault(dependency['name'],set()).add(dependency['version'])
        conflicting={name for name,versions in grouped.items() if len(versions)>1}
        conflicted=[
            {**dependency,'status':'Version unresolved',
             'reason':'Conflicting exact declarations do not identify one resolved package version.'}
            for dependency in resolved if dependency['name'] in conflicting
        ]
        resolved=[dependency for dependency in resolved if dependency['name'] not in conflicting]
        unresolved=[{**dependency,'status':'Version unresolved'} for dependency in unresolved]+conflicted
        if len(resolved)+len(unresolved)>engine.MAX_PACKAGES:
            raise HTTPException(413,f'Limit this inventory to {engine.MAX_PACKAGES} distinct dependencies.')
        return {
            'pins':{dependency['name']:dependency['version'] for dependency in resolved},
            'resolved_dependencies':resolved,
            'unresolved_dependencies':unresolved,
            'warnings':warnings,
            'parse_status':report['status'],
            'dependency_reports':[{
                'file':report['file'],
                'ecosystem':report['ecosystem'],
                'status':report['status'],
                'resolved_count':len(resolved),
                'unresolved_count':len(unresolved),
                'warnings':report['warnings'],
                'error':report.get('error'),
            }],
        }
    try: return engine.inventory(kind,content)
    except (ValueError,TypeError) as e: raise HTTPException(400,str(e))

def get_job(rid,token):
    r=store.authorized(rid,token)
    if not r: raise HTTPException(404,'Job unavailable')
    with live_reports_lock:
        entry=live_reports.get(rid)
        if entry and time.time()-entry[0]<1800:
            r['result']=entry[1]
        elif entry:
            live_reports.pop(rid,None)
    return r

def remember_live_report(rid,result):
    with live_reports_lock:
        live_reports[rid]=(time.time(),result)
        while len(live_reports)>LIVE_REPORT_LIMIT:
            live_reports.pop(next(iter(live_reports)))

def require_admin(request:Request):
    user=auth.session_user(request.cookies.get('sentinelforge_session'))
    if not user:
        raise HTTPException(401,'Authentication required')
    if user['role'] not in ('Super Administrator','Administrator'):
        raise HTTPException(403,'Administrator role required')
    return user

def run_job(rid,kind,submission):
    try:
        structured=isinstance(submission,dict) and 'pins' in submission
        pins=submission['pins'] if structured else submission
        audit_kind='pypi' if kind.lower()=='python' else kind
        report=engine.audit(audit_kind,pins,lambda a,m:store.event(rid,a,m))
        if structured:
            for package in report['packages']:
                package['ecosystem']='pypi'
                package['version_basis']='declared'
                if package['state']=='matched':
                    package['state']='potential_match'
            unresolved=submission['unresolved_dependencies']
            warnings=submission['warnings']
            if report['unavailable']:
                warnings=warnings+[
                    {'file':'requirements.txt',
                     'message':'One or more advisory lookups were unavailable; affected dependencies were not marked clean.'}
                ]
            parse_status=submission['parse_status']
            if parse_status=='Failed':
                dependency_status='Failed'
            elif unresolved:
                dependency_status='Version unresolved'
            else:
                dependency_status=parse_status
            advisory_status=(
                'Advisory service unavailable' if report['unavailable']
                else 'Completed' if pins
                else 'Version unresolved' if unresolved
                else 'Skipped'
            )
            status=(
                'Partially assessed' if parse_status=='Failed' or unresolved or report['unavailable']
                else 'Completed with warnings' if warnings or parse_status=='Completed with warnings'
                else 'Completed'
            )
            report.update({
                'status':status,
                'resolved_dependencies':submission['resolved_dependencies'],
                'unresolved_dependencies':unresolved,
                'unresolved_count':len(unresolved),
                'parse_failures':int(parse_status=='Failed'),
                'dependency_reports':submission['dependency_reports'],
                'warnings':warnings,
                'stages':[
                    {'name':'Dependency parsing','status':dependency_status,
                     'detail':f"{len(submission['resolved_dependencies'])} exact declarations; {len(unresolved)} unresolved dependencies."},
                    {'name':'Dependency advisory matching','status':advisory_status,
                     'detail':f"{report['checked']} exact versions checked; {report['unavailable']} lookups unavailable. Exact declarations are potential matches, not proof of installation."},
                    {'name':'Report generation','status':'Completed',
                     'detail':'Assessment report generated without executing uploaded code.'},
                ],
            })
            remember_live_report(rid,report)
        store.finish(rid,'audit_complete',report)
    except Exception:
        store.event(rid,'System','Job failed unexpectedly; no successful result recorded.'); store.finish(rid,'failed',{})
    finally: slots.release()

def audit_project_group(ecosystem,basis,items,emit):
    by_name={}
    for item in items:
        by_name.setdefault(item['name'],{})[item['version']]=item
    pins={}
    metadata={}
    for name,versions in by_name.items():
        for version,item in versions.items():
            key=name if len(versions)==1 else f'{engine.NPM_DUPLICATE_PREFIX}{name}\x00{version}'
            pins[key]=version
            metadata[(name,version)]=item
    try:
        audit=engine.audit(ecosystem,pins,emit)
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        audit={'packages':[
            {'name':item['name'],'version':item['version'],'state':'unavailable','advisories':[]}
            for item in items
        ],'checked':0,'matched':0,'unavailable':len(items)}
    for package in audit['packages']:
        item=metadata.get((package['name'],package['version']),{})
        package['ecosystem']=ecosystem
        package['version_basis']=basis
        package['source_file']=item.get('file')
        if package['state']=='matched' and basis!='lockfile':
            package['state']='potential_match'
    return audit

def run_project_audit(rid,entries,discovery,metadata_authorized=False):
    started=time.monotonic()
    packages=[]
    checked=matched=potential_matches=unavailable=0
    source_report={'scanned_files':0,'findings':[],'findings_truncated':False}
    import_report={'scanned_files':0,'unsupported_files':0,'imports':[],'warnings':[],'truncated':False}
    config_report={'scanned_files':0,'findings':[]}
    package_inventory=[]
    inventory_summary={}
    technologies=[]
    metadata_summary={'lookups':0,'unavailable':0,'skipped':0}
    dependency_reports=[]
    resolved=[]
    unresolved=[]
    unsupported_dependencies=[]
    warnings=[]
    parse_failures=0
    unsupported_count=0
    deferred=[]
    resolved_for_advisories=[]
    unsupported_unresolved=False
    advisory_unavailable=False
    try:
        store.event(rid,'Inventory',f'Discovered {discovery["recognized_files"]} supported project file(s).')
        file_map={
            path.casefold():(path,raw.decode('utf-8-sig','replace'))
            for path,raw in entries
        }
        manifest_entries=[(path,raw) for path,raw in entries if dependency_parsers.is_dependency_file(path)]
        store.event(rid,'Parsing','Parsing dependency declarations and lock metadata.')
        for path,raw in manifest_entries:
            dependency_reports.append(dependency_parsers.parse_file(path,raw,file_map))
        resolved,unresolved,parser_warnings=dependency_parsers.resolve_priorities(dependency_reports)
        unsupported_dependencies=[
            {
                **dependency,
                'status':'Unsupported format',
                'reason':f"No verified OSV ecosystem mapping is configured for {dependency['ecosystem']}.",
            }
            for dependency in resolved
            if dependency['ecosystem'] not in engine.ECOSYSTEMS or dependency['ecosystem']=='sbom'
        ]
        for dependency in unresolved:
            if dependency['ecosystem'] not in engine.ECOSYSTEMS or dependency['ecosystem']=='sbom':
                dependency['status']='Unsupported format'
                dependency['reason']=f"No verified OSV ecosystem mapping is configured for {dependency['ecosystem']}."
                unsupported_unresolved=True
            else:
                dependency['status']='Version unresolved'
        supported_resolved=[
            dependency for dependency in resolved
            if dependency['ecosystem'] in engine.ECOSYSTEMS and dependency['ecosystem']!='sbom'
        ]
        resolved_for_advisories=supported_resolved[:engine.MAX_PACKAGES]
        deferred=supported_resolved[engine.MAX_PACKAGES:]
        warnings.extend(parser_warnings)
        if deferred:
            warnings.append(
                f'Live advisory lookup limit reached: {len(deferred)} additional resolved dependencies were not queried.'
            )
        parse_failures=sum(1 for item in dependency_reports if item['status']=='Failed')
        unsupported_count=sum(
            1 for item in dependency_reports
            if item['status'] in ('Failed','Version unresolved','Unsupported format')
        )
        if not manifest_entries:
            warnings.append('No dependency manifest detected. All project files (source, HTML/CDN, Vue/Svelte, CSS, Dockerfiles, and shell scripts) were analyzed to discover packages.')
        warnings.extend(discovery.get('skipped_reasons',[]))

        source_entries=[(path,raw) for path,raw in entries if source_scan.is_source_file(path)]
        config_entries=[(path,raw) for path,raw in entries if source_scan.is_config_file(path)]
        store.event(rid,'Source','Scanning supported source files locally.')
        source_report=source_scan.scan_files(source_entries)
        store.event(rid,'Imports','Discovering source imports and embedded package references without executing project code.')
        embedded_report={'scanned_files':0,'imports':[],'warnings':[]}
        try:
            import_report=source_imports.analyze_files(source_entries)
        except Exception as error:
            import_report['warnings'].append(
                f'Static import discovery could not complete ({type(error).__name__}); source security checks continued.'
            )
        try:
            embedded_report=source_imports.discover_embedded_dependencies(entries)
        except Exception as error:
            warnings.append(
                f'Embedded package discovery could not complete ({type(error).__name__}); source checks continued.'
            )
        all_imports=(import_report['imports']+embedded_report['imports'])[:source_imports._MAX_IMPORTS]
        try:
            package_inventory,inventory_summary=source_imports.build_package_inventory(
                all_imports,resolved,unresolved+unsupported_dependencies,
            )
            technologies=source_imports.detect_technologies(
                all_imports,resolved,unresolved,
            )
        except Exception as error:
            warnings.append(
                f'Package evidence merging could not complete ({type(error).__name__}); source and dependency checks continued.'
            )
        warnings.extend(import_report['warnings'])
        warnings.extend(embedded_report['warnings'])
        if import_report['truncated']:
            warnings.append('Static import discovery reached its record limit; additional imports may not be shown.')
        if inventory_summary.get('inventory_truncated_records'):
            warnings.append(
                f"{inventory_summary['inventory_truncated_records']} package inventory record(s) exceeded the display limit and are not shown."
            )
        metadata_stage_status='Skipped'
        if package_inventory:
            store.event(rid,'Metadata','Checking package metadata consent and registry availability.')
            metadata_summary=package_metadata.enrich_packages(package_inventory,metadata_authorized)
            metadata_stage_status='Completed' if metadata_authorized else 'Skipped'
            if metadata_summary['unavailable']:
                metadata_stage_status='Completed with warnings'
                warnings.append(
                    f"{metadata_summary['unavailable']} official registry metadata lookup(s) were unavailable."
                )
            if metadata_authorized and metadata_summary['skipped']:
                warnings.append(
                    f"{metadata_summary['skipped']} package metadata lookup(s) were deferred by the per-assessment limit."
                )
        store.event(rid,'Configuration','Reviewing supported configuration files locally.')
        config_report=source_scan.scan_configuration_files(config_entries)

        audit_groups={}
        for dependency in resolved_for_advisories:
            ecosystem=dependency['ecosystem']
            audit_groups.setdefault((ecosystem,dependency.get('basis') or 'declared'),[]).append(dependency)

        for (ecosystem,basis),items in audit_groups.items():
            store.event(rid,'Advisory','Checking resolved dependency versions against OSV.')
            audit=audit_project_group(ecosystem,basis,items,
                                     lambda agent,message:store.event(rid,agent,message))
            packages.extend(audit['packages'])
            checked+=audit['checked']
            unavailable+=audit['unavailable']
            matched+=sum(1 for item in audit['packages'] if item['state']=='matched')
            potential_matches+=sum(1 for item in audit['packages'] if item['state']=='potential_match')
            advisory_unavailable=advisory_unavailable or audit['unavailable']>0

        dependency_status='Completed'
        if parse_failures:
            dependency_status='Partially assessed'
        elif unsupported_dependencies or unsupported_unresolved:
            dependency_status='Unsupported format'
        elif unresolved:
            dependency_status='Version unresolved'
        elif not manifest_entries:
            dependency_status='Completed with warnings'
        advisory_status='Completed'
        if advisory_unavailable:
            advisory_status='Advisory service unavailable'
        elif unsupported_dependencies or unsupported_unresolved:
            advisory_status='Unsupported format'
        elif deferred:
            advisory_status='Partially assessed'
        elif not resolved:
            advisory_status='Version unresolved' if unresolved else 'Completed with warnings'
        source_status='Completed' if source_report['scanned_files'] else 'Completed with warnings'
        config_status='Completed' if config_report['scanned_files'] else 'Completed with warnings'
        warnings.extend(
            f"{item['file']}: {item['reason']}" for item in unsupported_dependencies
        )
        if advisory_unavailable:
            warnings.append('One or more advisory lookups were unavailable; affected dependencies were not marked clean.')
        if not source_report['scanned_files']:
            warnings.append('No supported source files were detected in this upload.')
        if source_report['findings_truncated']:
            warnings.append('The source finding limit was reached; some additional matches may not be shown.')
        if inventory_summary:
            discovery.update(inventory_summary)
            discovery['source_import_files']=import_report['scanned_files']
            discovery['discovered_imports']=inventory_summary['discovered_imports']
            discovery['unique_external_candidates']=inventory_summary['unique_external_candidates']
            discovery['detected_technologies']=len(technologies)
        import_status='Completed' if source_entries else 'Completed with warnings'
        if import_report['warnings'] or import_report['unsupported_files']:
            import_status='Partially assessed' if import_report['unsupported_files'] else 'Completed with warnings'
        merge_status='Completed' if package_inventory or not source_entries else 'Completed with warnings'
        if not package_inventory and source_entries:
            warnings.append('No source import inventory could be produced from the supported parsers.')
        metadata_detail=(
            f"{metadata_summary['lookups']} official registry lookups; "
            f"{metadata_summary['unavailable']} unavailable; package names sent only with explicit consent."
            if metadata_authorized
            else 'Skipped by default. Package names remain local unless the user explicitly authorizes registry lookups.'
        )
        stages=[
            {'name':'Upload validation','status':'Completed','detail':'Upload size, file-count, path, and archive checks passed.'},
            {'name':'Recursive discovery','status':'Completed with warnings' if discovery['skipped_files'] else 'Completed',
             'detail':f"{discovery['recognized_files']} supported files discovered; {discovery['skipped_files']} files skipped."},
            {'name':'Language identification','status':'Completed',
             'detail':f"{len(discovery.get('languages',{}))} source languages identified from file extensions."},
            {'name':'Static source parsing','status':import_status,
             'detail':f"{import_report['scanned_files']} source file(s) and {embedded_report['scanned_files']} web/config file(s) parsed; {len(all_imports)} package/import references found; {import_report['unsupported_files']} files have no language import parser."},
            {'name':'Local module resolution','status':'Completed',
             'detail':f"{inventory_summary.get('local_project_modules',0)} local modules and {inventory_summary.get('standard_library_modules',0)} standard-library modules identified."},
            {'name':'Package distribution mapping','status':'Completed with warnings' if inventory_summary.get('unresolved_imports') or any(item['kind']=='ambiguous_distribution_mapping' for item in package_inventory) else 'Completed',
             'detail':f"{inventory_summary.get('unique_external_candidates',0)} external candidates; {inventory_summary.get('confirmed_package_identities',0)} identities supported by a manifest or curated mapping."},
            {'name':'Dependency manifest discovery','status':'Completed' if manifest_entries else 'Completed with warnings',
             'detail':f'{len(manifest_entries)} dependency files detected.' if manifest_entries else 'No dependency manifest detected.'},
            {'name':'Dependency parsing','status':dependency_status,
             'detail':f'{len(resolved)} exact declarations; {len(unresolved)+len(unsupported_dependencies)+len(deferred)} unresolved, unsupported, or deferred dependencies.'},
            {'name':'Dependency evidence merging','status':merge_status,
             'detail':f"{inventory_summary.get('imported_but_undeclared',0)} imported but undeclared candidates; {inventory_summary.get('declared_not_observed',0)} declared packages without a static direct-import match; {inventory_summary.get('inventory_truncated_records',0)} inventory records not displayed. Declared packages without direct-import evidence are not assumed unused."},
            {'name':'Package metadata retrieval','status':metadata_stage_status,
             'detail':metadata_detail},
            {'name':'Local source inspection','status':source_status,
             'detail':f"{source_report['scanned_files']} source files checked; {len(source_report['findings'])} findings."},
            {'name':'Dependency advisory matching','status':advisory_status,
             'detail':f'{checked} resolved versions checked against OSV; {unavailable} lookups unavailable; {len(deferred)} deferred by the per-assessment limit.'},
            {'name':'Configuration review','status':config_status,
             'detail':f"{config_report['scanned_files']} configuration files checked; {len(config_report['findings'])} findings."},
            {'name':'Report generation','status':'Completed','detail':'Assessment report generated without executing uploaded code.'},
        ]
        if parse_failures or unresolved or unsupported_dependencies or deferred or advisory_unavailable:
            assessment_status='Partially assessed'
        elif warnings or not manifest_entries:
            assessment_status='Completed with warnings'
        else:
            assessment_status='Completed'
        report={
            'status':assessment_status,
            'packages':packages,
            'checked':checked,
            'matched':matched,
            'potential_matches':potential_matches,
            'unavailable':unavailable,
            'elapsed_ms':round((time.monotonic()-started)*1000),
            'discovery':discovery,
            'source_imports':all_imports,
            'package_inventory':package_inventory,
            'package_inventory_summary':inventory_summary,
            'technologies':technologies,
            'package_metadata':metadata_summary,
            'dependency_reports':[{
                'file':item['file'],'ecosystem':item['ecosystem'],'status':item['status'],
                'resolved_count':len(item['resolved']),'unresolved_count':len(item['unresolved']),
                'warnings':item['warnings'],'error':item.get('error'),
            } for item in dependency_reports],
            'resolved_dependencies':resolved,
            'unresolved_dependencies':unresolved+unsupported_dependencies+[
                {**item,'status':'Partially assessed','reason':'The 500-package live advisory limit was reached; this resolved version was not queried.'}
                for item in deferred
            ],
            'source_scanned_files':source_report['scanned_files'],
            'source_findings':source_report['findings'],
            'source_findings_truncated':source_report['findings_truncated'],
            'configuration_scanned_files':config_report['scanned_files'],
            'configuration_findings':config_report['findings'],
            'stages':stages,
            'warnings':warnings,
            'parse_failures':parse_failures,
            'unsupported_count':unsupported_count,
            'unresolved_count':len(unresolved)+len(unsupported_dependencies)+len(deferred),
        }
        remember_live_report(rid,report)
        store.event(rid,'Report','Generating privacy-safe assessment result.')
        store.event(rid,'Review','Automatic project assessment completed.')
        store.finish(rid,'audit_complete',report)
    except Exception:
        store.event(rid,'System','Automatic project assessment failed; no successful result recorded.')
        report={
            'status':'Failed','packages':packages,'checked':checked,'matched':matched,
            'potential_matches':potential_matches,'unavailable':unavailable,
            'error':'An unexpected assessment stage failed; completed stage results are partial.',
            'discovery':discovery,'source_scanned_files':source_report['scanned_files'],
            'source_imports':all_imports,
            'package_inventory':package_inventory,
            'package_inventory_summary':inventory_summary,
            'technologies':technologies,
            'package_metadata':metadata_summary,
            'source_findings':source_report['findings'],
            'source_findings_truncated':source_report['findings_truncated'],
            'configuration_scanned_files':config_report['scanned_files'],
            'configuration_findings':config_report['findings'],
            'dependency_reports':[{
                'file':item['file'],'ecosystem':item['ecosystem'],'status':item['status'],
                'resolved_count':len(item['resolved']),'unresolved_count':len(item['unresolved']),
                'warnings':item['warnings'],'error':item.get('error'),
            } for item in dependency_reports],
            'resolved_dependencies':resolved,
            'unresolved_dependencies':unresolved+unsupported_dependencies+[
                {**item,'status':'Partially assessed','reason':'The 500-package live advisory limit was reached; this resolved version was not queried.'}
                for item in deferred
            ],
            'stages':[{'name':'Report generation','status':'Failed','detail':'An unexpected processing error occurred.'}],
            'warnings':warnings,'parse_failures':parse_failures,
            'unsupported_count':unsupported_count,
            'unresolved_count':len(unresolved)+len(unsupported_dependencies)+len(deferred),
        }
        remember_live_report(rid,report)
        store.finish(rid,'failed',report)
    finally:
        slots.release()

@app.get('/auth/bootstrap')
def auth_bootstrap():
    return auth.bootstrap_admin()

@app.post('/auth/login')
def auth_login(body:LoginRequest,request:Request,response:Response):
    try:
        result=auth.login(body.username,body.password,request.client.host if request.client else 'unknown')
    except PermissionError as e:
        raise HTTPException(429 if 'many' in str(e) else 401,str(e))
    csrf=secrets.token_urlsafe(32)
    response.set_cookie('sentinelforge_session',result['token'],httponly=True,samesite='strict',secure=False,max_age=auth.SESSION_IDLE_TIMEOUT_SECONDS,path='/')
    response.set_cookie('sentinelforge_csrf',csrf,httponly=False,samesite='strict',secure=False,max_age=auth.SESSION_IDLE_TIMEOUT_SECONDS,path='/')
    return {'user':result['user'],'csrf_token':csrf}

@app.get('/auth/me')
def auth_me(request:Request,response:Response):
    token=request.cookies.get('sentinelforge_session')
    user=auth.refresh_session(token)
    if not user: raise HTTPException(401,'Authentication required')
    response.set_cookie('sentinelforge_session',token,httponly=True,samesite='strict',secure=False,max_age=auth.SESSION_IDLE_TIMEOUT_SECONDS,path='/')
    csrf=request.cookies.get('sentinelforge_csrf')
    if csrf:
        response.set_cookie('sentinelforge_csrf',csrf,httponly=False,samesite='strict',secure=False,max_age=auth.SESSION_IDLE_TIMEOUT_SECONDS,path='/')
    return {'user':user}

@app.post('/auth/activity')
def auth_activity(request:Request,response:Response):
    token=request.cookies.get('sentinelforge_session')
    user=auth.refresh_session(token)
    if not user: raise HTTPException(401,'Session expired. Sign in again.')
    response.set_cookie('sentinelforge_session',token,httponly=True,samesite='strict',secure=False,max_age=auth.SESSION_IDLE_TIMEOUT_SECONDS,path='/')
    csrf=request.cookies.get('sentinelforge_csrf')
    if csrf:
        response.set_cookie('sentinelforge_csrf',csrf,httponly=False,samesite='strict',secure=False,max_age=auth.SESSION_IDLE_TIMEOUT_SECONDS,path='/')
    return {'status':'active','idle_timeout_seconds':auth.SESSION_IDLE_TIMEOUT_SECONDS}

@app.post('/auth/logout')
def auth_logout(request:Request,response:Response):
    auth.logout(request.cookies.get('sentinelforge_session'))
    response.delete_cookie('sentinelforge_session',path='/')
    response.delete_cookie('sentinelforge_csrf',path='/')
    return {'status':'logged_out'}

@app.post('/auth/password')
def auth_password(body:PasswordChange,request:Request):
    token=request.cookies.get('sentinelforge_session')
    try:
        auth.change_password(token,body.current_password,body.new_password)
    except PermissionError as e:
        raise HTTPException(403,str(e))
    except ValueError as e:
        raise HTTPException(400,str(e))
    return {'status':'password_changed','user':auth.session_user(token)}

@app.get('/health')
def health():
    fx=_visual_effects_state()
    return {
        'status':'ok',
        'mode':'SentinelForge X live dependency advisory review',
        'vector_store_configured':bool(os.getenv('DATABASE_URL')),
        'beach_sand_enabled':fx['beach_sand_enabled'],
        'visual_effects':fx,
    }

@app.get('/admin/overview')
def admin_overview(request:Request):
    require_admin(request)
    p=psutil.Process()
    return {
        **store.admin_overview(auth.SESSION_IDLE_TIMEOUT_SECONDS),
        'visual_effects':_visual_effects_state(),
        'system':{
            'api':'online',
            'vector_store_configured':bool(os.getenv('DATABASE_URL')),
            'rss_bytes':p.memory_info().rss,
            'cpu_seconds':sum(p.cpu_times()[:2]),
        },
    }

@app.post('/admin/visual-effects')
def update_admin_visual_effects(body:VisualEffectsConfig,request:Request):
    user=require_admin(request)
    changes=[]
    if body.beach_sand_enabled is not None:
        store.set_setting('beach_sand_enabled','true' if body.beach_sand_enabled else 'false')
        changes.append(f"beach_sand={'on' if body.beach_sand_enabled else 'off'}")
    if body.vessels_enabled is not None:
        store.set_setting('vessels_enabled','true' if body.vessels_enabled else 'false')
        changes.append(f"vessels={'on' if body.vessels_enabled else 'off'}")
    if body.clouds_birds_enabled is not None:
        store.set_setting('clouds_birds_enabled','true' if body.clouds_birds_enabled else 'false')
        changes.append(f"clouds_birds={'on' if body.clouds_birds_enabled else 'off'}")
    if body.day_night_mode is not None:
        mode=body.day_night_mode.strip().lower()
        if mode not in _ALLOWED_DAY_NIGHT:
            raise HTTPException(400,'Invalid day_night_mode. Use auto, morning, day, sunset, or night.')
        store.set_setting('day_night_mode',mode)
        changes.append(f'day_night={mode}')
    if body.rain_mode is not None:
        rain=body.rain_mode.strip().lower()
        if rain not in _ALLOWED_RAIN:
            raise HTTPException(400,'Invalid rain_mode. Use sometimes, on, or off.')
        store.set_setting('rain_mode',rain)
        changes.append(f'rain={rain}')
    if changes:
        store.audit(user['username'],'visual_effects_updated',', '.join(changes))
    return _visual_effects_state()

@app.get('/admin/ai-config')
def get_admin_ai_config(request:Request):
    require_admin(request)
    return ai_service.public_config()

@app.post('/admin/ai-config')
def save_admin_ai_config(body:AIProviderConfig,request:Request):
    user=require_admin(request)
    try:
        result=ai_service.configure(body.provider,body.model,body.api_key)
    except ValueError as e:
        raise HTTPException(400,str(e))
    except RuntimeError as e:
        raise HTTPException(503,str(e))
    store.audit(user['username'],'ai_provider_configured',f"Configured {body.provider} model {body.model}; API key encrypted")
    return result

@app.delete('/admin/ai-config')
def delete_admin_ai_config(request:Request):
    user=require_admin(request)
    ai_service.remove()
    store.audit(user['username'],'ai_provider_removed','AI provider configuration removed')
    return {'configured':False}

@app.post('/admin/ai-config/test')
def test_admin_ai_config(request:Request):
    require_admin(request)
    try:
        answer=ai_service.completion('Connectivity test. Respond with the word OK.',test=True)
    except LookupError as e:
        raise HTTPException(404,str(e))
    except RuntimeError as e:
        raise HTTPException(502,str(e))
    return {'connected':True,'provider':answer['provider'],'model':answer['model'],'response':answer['answer']}

@app.post('/admin/users')
def create_admin_user(body:NewUser,request:Request):
    administrator=require_admin(request)
    if body.role not in ('Security Analyst','Developer','Viewer'):
        raise HTTPException(400,'New accounts can only be Security Analyst, Developer, or Viewer.')
    try:
        user_id=store.create_user(body.username,auth.hasher.hash(body.password),body.role,True)
    except Exception as e:
        import sqlite3
        if isinstance(e,sqlite3.IntegrityError):
            raise HTTPException(409,'That username is already in use.')
        raise
    store.audit(administrator['username'],'user_created',f"Created {body.role} account {body.username.lower()}")
    return {'id':user_id,'username':body.username.lower(),'role':body.role,'must_change_password':True}

@app.post('/ai/chat')
def ai_chat(body:AIQuestion,request:Request):
    user=auth.session_user(request.cookies.get('sentinelforge_session'))
    if not user:
        raise HTTPException(401,'Authentication required')
    if not body.authorized_to_share:
        raise HTTPException(400,'Confirm that you authorize sending this question to the configured AI provider.')
    try:
        return ai_service.completion(body.question)
    except LookupError as e:
        raise HTTPException(503,str(e))
    except RuntimeError as e:
        raise HTTPException(502,str(e))

@app.post('/website/assess',dependencies=[Depends(workspace)])
def website_assess(body:WebsiteRequest):
    try:
        return website.assess(body.url,body.authorized)
    except ValueError as e:
        raise HTTPException(400,str(e))
    except httpx.HTTPError:
        raise HTTPException(502,'Website source unavailable')

PROJECT_MANIFESTS={
    'requirements.txt','pylock.toml','poetry.lock','pipfile.lock','uv.lock','pyproject.toml',
    'package.json','package-lock.json','npm-shrinkwrap.json',
    'pom.xml','build.gradle','build.gradle.kts','gradle.lockfile','packages.lock.json',
    'project.assets.json','composer.json','composer.lock','gemfile','gemfile.lock',
    'gems.locked','cargo.toml','cargo.lock','go.mod','go.sum','pubspec.yaml',
    'pubspec.lock','package.resolved','podfile.lock','cartfile.resolved','mix.exs','mix.lock',
}
IGNORED_PROJECT_DIRS={'.git','.next','.tox','.venv','__pycache__','.cache','.mypy_cache','.pytest_cache','.ruff_cache','build','dist','node_modules','obj','pods','site-packages','target','vendor','venv'}
LOCKFILE_PAIRS={
    'package.json':{'package-lock.json','npm-shrinkwrap.json'},
    'pyproject.toml':{'poetry.lock','uv.lock','pylock.toml'},
    'composer.json':{'composer.lock'},
    'cargo.toml':{'cargo.lock'},
}
MAX_UPLOAD_BYTES=5*1024*1024
MAX_ARCHIVE_ENTRIES=500
MAX_ARCHIVE_DEPTH=1

def safe_project_path(filename):
    normalized=(filename or '').replace('\\','/')
    if normalized.startswith('/') or re.match(r'^[A-Za-z]:',normalized) or '..' in normalized.split('/'):
        raise HTTPException(400,'Uploaded file path is invalid.')
    return '/'.join(part for part in normalized.split('/') if part not in ('','.'))

def ignored_project_path(path):
    return bool(set(path.lower().split('/')) & IGNORED_PROJECT_DIRS)

def known_project_manifest(path):
    name=path.rsplit('/',1)[-1].lower()
    return dependency_parsers.is_dependency_file(path) or name in PROJECT_MANIFESTS

def shadowed_manifests(paths):
    available={path.lower() for path in paths}
    shadowed=set()
    for path in available:
        name=path.rsplit('/',1)[-1]
        parent=path.rsplit('/',1)[0] if '/' in path else ''
        for manifest,lockfiles in LOCKFILE_PAIRS.items():
            if name==manifest:
                if any((parent+'/'+lockfile if parent else lockfile) in available for lockfile in lockfiles):
                    shadowed.add(path)
        if name=='requirements.txt' or re.fullmatch(r'requirements[-_.][a-z0-9_.-]+\.txt',name):
            python_locks={'uv.lock','poetry.lock','pipfile.lock','pylock.toml'}
            if any((parent+'/'+lockfile if parent else lockfile) in available for lockfile in python_locks):
                shadowed.add(path)
    return shadowed

@app.post('/project/upload')
async def project_upload(file:UploadFile|None=File(default=None),files:list[UploadFile]|None=File(default=None),metadata_authorized:bool=Form(default=False),user:dict|None=Depends(workspace)):
    uploads=files or ([file] if file else [])
    if not uploads: raise HTTPException(422,'Select supported dependency files, source files, a project folder, or a ZIP archive.')
    if len(uploads)>MAX_ARCHIVE_ENTRIES: raise HTTPException(413,'Select no more than 500 project files.')
    uploads_with_paths=[]
    total_uploaded=0
    for upload in uploads:
        path=safe_project_path(upload.filename or '')
        if not path: continue
        is_zip=path.lower().endswith('.zip')
        per_file_limit=MAX_UPLOAD_BYTES if is_zip else 2*1024*1024
        if upload.size is not None and upload.size>per_file_limit:
            raise HTTPException(413,'A selected project file exceeds its upload size limit.')
        data=await upload.read(per_file_limit+1)
        if len(data)>per_file_limit: raise HTTPException(413,'A selected project file exceeds its upload size limit.')
        total_uploaded+=len(data)
        if total_uploaded>MAX_UPLOAD_BYTES: raise HTTPException(413,'Selected project files exceed 5 MiB total.')
        if source_scan.is_source_file(path) and len(data)>2*1024*1024:
            raise HTTPException(413,'A source file exceeds 2 MiB.')
        uploads_with_paths.append((path,data,is_zip))

    project_entries=[]
    skipped_files=0
    archive_entries=0
    uncompressed_total=0
    seen_paths=set()
    skipped_reasons=set()
    for path,data,is_zip in uploads_with_paths:
        if ignored_project_path(path):
            skipped_files+=1
            continue
        if is_zip:
            import io,zipfile
            try: archive=zipfile.ZipFile(io.BytesIO(data))
            except zipfile.BadZipFile: raise HTTPException(400,'Invalid ZIP archive')
            with archive:
                infos=archive.infolist()
                archive_entries+=len(infos)
                if archive_entries>MAX_ARCHIVE_ENTRIES: raise HTTPException(413,'Archives contain more than 500 entries.')
                for info in infos:
                    mode=(info.external_attr >> 16) & 0xFFFF
                    if stat.S_ISLNK(mode):
                        raise HTTPException(400,'ZIP symbolic links are not accepted.')
                    normalized=safe_project_path(info.filename)
                    if info.is_dir():
                        continue
                    if not normalized or ignored_project_path(normalized):
                        skipped_files+=1
                        continue
                    if normalized.lower().endswith('.zip') and MAX_ARCHIVE_DEPTH<=1:
                        skipped_files+=1
                        skipped_reasons.add('Nested archives are not unpacked; upload their project contents separately.')
                        continue
                    supported=(known_project_manifest(normalized) or source_scan.is_source_file(normalized)
                               or source_scan.is_config_file(normalized))
                    if not supported or info.file_size<1:
                        skipped_files+=1
                        continue
                    if info.file_size>2*1024*1024:
                        raise HTTPException(413,'A supported project file inside the archive exceeds 2 MiB.')
                    uncompressed_total+=info.file_size
                    if uncompressed_total>10*1024*1024:
                        raise HTTPException(413,'Selected archive content exceeds 10 MiB uncompressed.')
                    try:
                        with archive.open(info) as entry:
                            raw=entry.read(2*1024*1024+1)
                    except (RuntimeError,zipfile.BadZipFile,OSError):
                        raise HTTPException(400,'A ZIP entry could not be safely read.')
                    if len(raw)>2*1024*1024:
                        raise HTTPException(413,'A supported project file inside the archive exceeds 2 MiB.')
                    key=normalized.casefold()
                    if key in seen_paths:
                        raise HTTPException(400,'The upload contains duplicate project paths.')
                    seen_paths.add(key)
                    project_entries.append((normalized,raw))
        elif known_project_manifest(path) or source_scan.is_source_file(path) or source_scan.is_config_file(path):
            key=path.casefold()
            if key in seen_paths:
                raise HTTPException(400,'The upload contains duplicate project paths.')
            seen_paths.add(key)
            project_entries.append((path,data))
        else:
            skipped_files+=1

    if not project_entries:
        raise HTTPException(422,'No supported files were detected. Upload a project folder or ZIP containing source code, a dependency manifest, or a supported security configuration.')
    if skipped_files and not skipped_reasons:
        skipped_reasons.add('Generated directories and unsupported file types were skipped.')
    manifests=[(path,raw) for path,raw in project_entries if dependency_parsers.is_dependency_file(path)]
    source_code_files=[(path,raw) for path,raw in project_entries if source_scan.is_source_file(path)]
    config_files=[(path,raw) for path,raw in project_entries if source_scan.is_config_file(path)]
    languages={}
    language_by_extension={
        '.c':'C','.h':'C/C++','.cc':'C++','.cpp':'C++','.hpp':'C++','.cs':'.NET/C#',
        '.css':'CSS','.dart':'Dart','.ex':'Elixir','.exs':'Elixir','.erl':'Erlang',
        '.go':'Go','.hs':'Haskell','.html':'HTML','.htm':'HTML','.java':'Java',
        '.js':'JavaScript','.jsx':'JavaScript','.mjs':'JavaScript','.cjs':'JavaScript',
        '.kt':'Kotlin','.kts':'Kotlin','.lua':'Lua','.m':'Objective-C','.mm':'Objective-C++',
        '.php':'PHP','.pl':'Perl',        '.py':'Python','.pyw':'Python','.r':'R','.rb':'Ruby','.rs':'Rust',
        '.scala':'Scala','.sh':'Shell','.swift':'Swift','.ts':'TypeScript','.tsx':'TypeScript',
        '.vue':'Vue','.svelte':'Svelte','.sql':'SQL',
    }
    for path,_ in source_code_files:
        extension=__import__('pathlib').PurePosixPath(path).suffix.lower()
        language=language_by_extension.get(extension)
        if language:
            languages[language]=languages.get(language,0)+1
    lockfiles=sum(1 for path,_ in manifests if dependency_parsers.is_lockfile(path))
    discovery={
        'total_uploaded_files':len(uploads),
        'archive_entries':archive_entries,
        'recognized_files':len(project_entries),
        'manifest_files':len(manifests),
        'lockfiles':lockfiles,
        'source_files':len(source_code_files),
        'config_files':len(config_files),
        'skipped_files':skipped_files,
        'languages':languages,
        'skipped_reasons':sorted(skipped_reasons),
    }
    if not slots.acquire(False): raise HTTPException(429,'Local job queue is full')
    rid=uuid.uuid4().hex; token=secrets.token_urlsafe(32)
    try:
        store.create(rid,token,'project',user['id'] if user else None)
        pool.submit(run_project_audit,rid,project_entries,discovery,metadata_authorized)
    except Exception:
        slots.release()
        raise
    return {
        'id':rid,
        'review_token':token,
        'status':'running',
        'detected':[{'file':path,'ecosystem':dependency_parsers.ecosystem_for(path),'packages':None} for path,_ in manifests],
        'unsupported_files':[],
        'source_files':len(source_code_files),
        'discovery':discovery,
    }

@app.post('/runs/{rid}/retry-advisories',dependencies=[Depends(workspace)])
def retry_project_advisories(rid:str,x_review_token:str=Header(default='')):
    job=get_job(rid,x_review_token)
    if job['kind']!='project' or job['status']!='audit_complete':
        raise HTTPException(409,'Only a completed project assessment can retry advisory lookups.')
    report=job.get('result') or {}
    pending=report.get('packages',[])
    pending=[item for item in pending if isinstance(item,dict) and item.get('state')=='unavailable']
    if not pending:
        raise HTTPException(409,'This assessment has no failed advisory lookups to retry.')
    if not isinstance(report.get('resolved_dependencies'),list):
        raise HTTPException(410,'Temporary dependency details have expired. Re-upload the project to retry its advisory checks.')
    pending_keys={
        (item.get('ecosystem'),item.get('name'),item.get('version'),item.get('version_basis'))
        for item in pending
    }
    retry_items=[
        item for item in report['resolved_dependencies']
        if (item.get('ecosystem'),item.get('name'),item.get('version'),item.get('basis')) in pending_keys
    ]
    if not retry_items:
        raise HTTPException(410,'Temporary dependency details are unavailable. Re-upload the project to retry its advisory checks.')
    if not slots.acquire(False):
        raise HTTPException(429,'Local job queue is full')
    try:
        groups={}
        for item in retry_items:
            groups.setdefault((item['ecosystem'],item.get('basis') or 'declared'),[]).append(item)
        retried=[]
        for (ecosystem,basis),items in groups.items():
            audit=audit_project_group(ecosystem,basis,items,
                                      lambda agent,message:store.event(rid,agent,message))
            retried.extend(audit['packages'])
        replaced_keys={
            (item.get('ecosystem'),item.get('name'),item.get('version'),item.get('version_basis'))
            for item in retried
        }
        report['packages']=[
            item for item in report['packages']
            if (item.get('ecosystem'),item.get('name'),item.get('version'),item.get('version_basis')) not in replaced_keys
        ]+retried
        report['checked']=sum(item.get('state')!='unavailable' for item in report['packages'])
        report['matched']=sum(item.get('state')=='matched' for item in report['packages'])
        report['potential_matches']=sum(item.get('state')=='potential_match' for item in report['packages'])
        report['unavailable']=sum(item.get('state')=='unavailable' for item in report['packages'])
        report['warnings']=[
            warning for warning in report.get('warnings',[])
            if not (isinstance(warning,str) and warning.startswith('One or more advisory lookups were unavailable;'))
        ]
        if report['unavailable']:
            report['warnings'].append('One or more advisory lookups were unavailable; affected dependencies were not marked clean.')
        advisory_stage=next((stage for stage in report.get('stages',[])
                             if stage.get('name')=='Dependency advisory matching'),None)
        if advisory_stage:
            advisory_stage['status']='Advisory service unavailable' if report['unavailable'] else 'Completed'
            advisory_stage['detail']=(
                f"{report['checked']} resolved versions checked against OSV; "
                f"{report['unavailable']} lookups unavailable; {len(report.get('unresolved_dependencies',[]))} unresolved or deferred."
            )
        if report['unavailable'] or report.get('unresolved_count') or report.get('parse_failures') or report.get('unsupported_count'):
            report['status']='Partially assessed'
        elif report['warnings']:
            report['status']='Completed with warnings'
        else:
            report['status']='Completed'
        remember_live_report(rid,report)
        store.finish(rid,'audit_complete',report)
        return {'status':report['status'],'result':report}
    finally:
        slots.release()

@app.get('/resources',dependencies=[Depends(workspace)])
def resources():
    p=psutil.Process(); return {'rss_bytes':p.memory_info().rss,'cpu_seconds':sum(p.cpu_times()[:2]),'at':__import__('time').time()}
@app.post('/runs')
def start(body:Submission,user:dict|None=Depends(workspace)):
    if not body.authorized: raise HTTPException(400,'Confirm authorization to review this inventory')
    submission=parsed(body.kind,body.content)
    if not slots.acquire(False): raise HTTPException(429,'Local job queue is full')
    rid=uuid.uuid4().hex; token=secrets.token_urlsafe(32)
    try:
        store.create(rid,token,body.kind,user['id'] if user else None); pool.submit(run_job,rid,body.kind,submission)
    except Exception:
        slots.release(); raise
    return {'id':rid,'review_token':token}
@app.get('/runs/{rid}',dependencies=[Depends(workspace)])
def detail(rid:str,x_review_token:str=Header(default='')): return get_job(rid,x_review_token)
@app.get('/cases')
def case_history(user:dict|None=Depends(workspace)):
    if not user: raise HTTPException(401,'Sign in to view your assessment history')
    return store.case_history(user['id'])
@app.post('/runs/{rid}/candidate',dependencies=[Depends(workspace)])
def propose(rid:str): raise HTTPException(410,'Candidate inventory comparisons are disabled so clean project inventories are not retained.')
@app.post('/runs/{rid}/review',dependencies=[Depends(workspace)])
def review(rid:str): raise HTTPException(410,'Candidate review is disabled because project inventories are not retained.')
@app.get('/runs/{rid}/patch',dependencies=[Depends(workspace)])
def patch(rid:str): raise HTTPException(410,'Patch export is unavailable because project inventories are not retained.')
@app.websocket('/ws/{rid}')
async def stream(ws:WebSocket,rid:str,after:int=0):
    if ws.headers.get('origin') not in (*origins,None): await ws.close(code=1008); return
    await ws.accept()
    try:
        payload=await asyncio.wait_for(ws.receive_json(),5)
        cookie_header=ws.headers.get('cookie','')
        cookie_token=''
        for part in cookie_header.split(';'):
            name,value=(part.strip().split('=',1)+[''])[:2]
            if name=='sentinelforge_session': cookie_token=value
        if not auth.session_user(cookie_token):
            workspace_key=payload.get('key','')
            key=os.getenv('SENTINEL_WORKSPACE_KEY','')
            if len(key)<24 or not secrets.compare_digest(key.encode(),workspace_key.encode()):
                raise HTTPException(401,'Authentication required')
        token=payload.get('token',''); get_job(rid,token)
        cursor=max(0,after)
        while True:
            # Read durable events as they occur, without artificial delays between records.
            for e in store.events(rid,cursor):
                await ws.send_json({'type':'event',**e}); cursor=e['seq']
            r=get_job(rid,token)
            if r['status'] not in ('running','checking_candidate'):
                for e in store.events(rid,cursor):
                    await ws.send_json({'type':'event',**e}); cursor=e['seq']
                await ws.send_json({'type':'complete','job':r}); await ws.close(); return
            await asyncio.sleep(.25)
    except (WebSocketDisconnect,HTTPException,asyncio.TimeoutError,ValueError,TypeError,AttributeError):
        try: await ws.close(code=1008)
        except RuntimeError: pass
@app.post('/advisories',dependencies=[Depends(workspace)])
def advisory(body:Advisory):
    try:
        item=intel.lookup(body.identifier)
    except ValueError as e: raise HTTPException(400,str(e))
    except LookupError: raise HTTPException(404,'Advisory not found')
    except httpx.HTTPError: raise HTTPException(502,'Advisory source unavailable')
    if os.getenv('DATABASE_URL'):
        try: intel.save(item)
        except Exception: raise HTTPException(503,'Advisory retrieved but vector storage failed')
    return item
@app.get('/advisories/discover',dependencies=[Depends(workspace)])
def advisory_discover(q:str=Query(min_length=3,max_length=120)):
    try:
        return intel.discover(q)
    except ValueError as e:
        raise HTTPException(400,str(e))
    except LookupError:
        return {'source':'NVD','total_results':0,'results':[]}
    except httpx.HTTPError:
        raise HTTPException(502,'NVD advisory search is unavailable; results were not inferred.')
@app.get('/advisories/search',dependencies=[Depends(workspace)])
def search(q:str):
    if not os.getenv('DATABASE_URL'): raise HTTPException(503,'Configure optional vector database')
    if not 1<=len(q)<=300: raise HTTPException(400,'Query must be 1–300 characters')
    try: return intel.search(q)
    except Exception: raise HTTPException(503,'Vector store unavailable')
