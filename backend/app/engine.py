"""Read-only advisory matching for explicitly submitted, pinned dependency inventories."""
import re, time, json
import httpx

MAX_PACKAGES = 500
NPM = re.compile(r'(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+')
VERSION = re.compile(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?(?:\+[A-Za-z0-9.-]+)?')
NPM_DUPLICATE_PREFIX = '\x00npm\x00'

ECOSYSTEMS = {
    'pypi': 'PyPI',
    'npm': 'npm',
    'maven': 'Maven',
    'gradle': 'Maven',
    'nuget': 'NuGet',
    'composer': 'Packagist',
    'rubygems': 'RubyGems',
    'cargo': 'crates.io',
    'gomod': 'Go',
    'pub': 'Pub',
    'swift': 'SwiftURL',
    'hex': 'Hex',
}

def detect(filename):
    name=(filename or '').lower()
    if name.endswith(('requirements.txt','pylock.toml','poetry.lock','pipfile.lock','uv.lock','pyproject.toml')) or re.fullmatch(r'requirements[-_.][a-z0-9_.-]+\.txt',name): return 'pypi'
    if name in ('package.json','package-lock.json','npm-shrinkwrap.json'): return 'npm'
    if name in ('pom.xml',): return 'maven'
    if name in ('build.gradle','build.gradle.kts','gradle.lockfile'): return 'gradle'
    if name.endswith(('.csproj','.props')) or name in ('packages.lock.json','project.assets.json'): return 'nuget'
    if name in ('composer.json','composer.lock'): return 'composer'
    if name in ('gemfile.lock','gems.locked'): return 'rubygems'
    if name in ('cargo.lock',): return 'cargo'
    if name in ('go.mod','go.sum'): return 'gomod'
    if name in ('pubspec.lock',): return 'pub'
    if name in ('package.resolved','podfile.lock','cartfile.resolved'): return 'swift'
    if name in ('mix.lock',): return 'hex'
    if name.endswith(('.bom.json','.cdx.json','.spdx.json','.spdx')): return 'sbom'
    return 'unknown'

def package_name(kind,name):
    if name.startswith(NPM_DUPLICATE_PREFIX):
        return name.split('\x00',3)[2]
    return name

def add_npm_package(items,name,version):
    if name not in items:
        items[name]=version
    elif items[name]!=version:
        items[f'{NPM_DUPLICATE_PREFIX}{name}\x00{version}']=version

def parse_adapted(kind, content):
    kind=(kind or 'auto').lower()
    items={}
    if kind in ('pypi','python'):
        if re.search(r'(?m)^\s*(?:\[\[package\]\]|\[(?:project|tool\.poetry)|packages\s*=)',content):
            import tomllib
            data=tomllib.loads(content)
            packages=data.get('package') or data.get('packages')
            if isinstance(packages,list):
                for package in packages:
                    name,version=package.get('name'),package.get('version')
                    source=package.get('source') or {}
                    if name and version and not source.get('editable') and not source.get('virtual'):
                        items[re.sub(r'[-_.]+','-',str(name)).lower()]=str(version)
                if items: return items
            project=data.get('project',{})
            deps=project.get('dependencies',[])
            if deps:
                from packaging.requirements import Requirement
                for raw in deps:
                    req=Requirement(raw)
                    versions=re.findall(r'==([^,]+)',str(req.specifier))
                    if len(versions)!=1 or str(req.specifier).strip()!=f'=={versions[0]}':
                        raise ValueError('pyproject.toml ranges need a resolved lockfile for advisory checks.')
                    items[re.sub(r'[-_.]+','-',req.name).lower()]=versions[0]
                return items
            poetry=data.get('tool',{}).get('poetry',{})
            groups=[poetry.get('dependencies',{}),poetry.get('dev-dependencies',{})]
            groups.extend(group.get('dependencies',{}) for group in poetry.get('group',{}).values())
            for group in groups:
                if not isinstance(group,dict): continue
                for name,version in group.items():
                    if name.lower()=='python': continue
                    value=version.get('version') if isinstance(version,dict) else version
                    if isinstance(value,str) and re.fullmatch(r'=?=?\s*\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?',value):
                        items[re.sub(r'[-_.]+','-',name).lower()]=value.lstrip('=').strip()
                    else:
                        raise ValueError('pyproject.toml contains unresolved version ranges; upload its lockfile for advisory checks.')
            if items: return items
            raise ValueError('No resolved Python package versions were found in this TOML file.')
        if content.lstrip().startswith('{'):
            data=json.loads(content)
            for section in ('default','develop'):
                for name,entry in data.get(section,{}).items():
                    version=entry.get('version') if isinstance(entry,dict) else None
                    match=re.fullmatch(r'==([0-9][A-Za-z0-9.!+_-]*)',version or '')
                    if match: items[re.sub(r'[-_.]+','-',name).lower()]=match.group(1)
                    else: raise ValueError('Pipfile.lock contains an unresolved package version.')
            return items
        from packaging.requirements import InvalidRequirement, Requirement
        from packaging.utils import canonicalize_name
        from packaging.version import InvalidVersion, Version
        for raw in content.splitlines():
            line=raw.strip()
            if not line or line.startswith(('#','-r ','--requirement ','-c ','--constraint ','--')): continue
            line=re.sub(r'\s+--hash(?:=|\s+)[^\s]+','',line)
            line=re.split(r'\s+#',line,maxsplit=1)[0].strip()
            if not line: continue
            try:
                requirement=Requirement(line)
            except InvalidRequirement as error:
                raise ValueError('requirements.txt contains an invalid dependency declaration.') from error
            specifiers=list(requirement.specifier)
            exact=[specifier for specifier in specifiers
                   if specifier.operator=='==' and '*' not in specifier.version]
            if len(specifiers)!=1 or len(exact)!=1:
                continue
            try:
                version=str(Version(exact[0].version))
            except InvalidVersion:
                continue
            items[canonicalize_name(requirement.name)]=version
        return items
    if kind in ('npm','javascript','typescript'):
        obj=json.loads(content)
        if not isinstance(obj,dict): raise ValueError('Expected package JSON')
        is_lock=isinstance(obj.get('packages'),dict) or 'lockfileVersion' in obj
        if isinstance(obj.get('packages'),dict):
            for path,data in obj['packages'].items():
                if path and isinstance(data,dict) and data.get('version'):
                    name=path.rsplit('node_modules/',1)[-1]
                    add_npm_package(items,name,str(data['version']))
        elif is_lock and isinstance(obj.get('dependencies'),dict):
            def walk_lock(dependencies):
                for package_name,entry in dependencies.items():
                    if not isinstance(entry,dict): continue
                    if entry.get('version'): add_npm_package(items,package_name,str(entry['version']))
                    nested=entry.get('dependencies')
                    if isinstance(nested,dict): walk_lock(nested)
            walk_lock(obj['dependencies'])
        elif not is_lock:
            for section in ('dependencies','devDependencies','optionalDependencies','peerDependencies'):
                group=obj.get(section,{})
                if isinstance(group,dict): items.update({str(k):str(v) for k,v in group.items()})
        return items
    if kind=='maven':
        import xml.etree.ElementTree as ET
        root=ET.fromstring(content)
        ns={'m':'http://maven.apache.org/POM/4.0.0'} if root.tag.startswith('{') else {}
        deps=root.findall('.//m:dependency' if ns else './/dependency',ns)
        for dep in deps:
            def field(tag):
                el=dep.find('m:'+tag if ns else tag,ns)
                return el.text.strip() if el is not None and el.text else ''
            group,artifact,version=field('groupId'),field('artifactId'),field('version')
            if group and artifact and version and not re.search(r'[${}]',version):
                items[f'{group}:{artifact}']=version
        return items
    if kind=='gradle':
        for line in content.splitlines():
            m=re.search(r"""(?:implementation|api|compileOnly|runtimeOnly|testImplementation)\s*(?:\(\s*)?['"]([^:'"]+):([^:'"]+):([^:'" )]+)['"]""",line)
            if m and not re.search(r'[${}]',m.group(3)): items[f'{m.group(1)}:{m.group(2)}']=m.group(3)
        return items
    if kind=='nuget':
        if content.lstrip().startswith('<'):
            import xml.etree.ElementTree as ET
            root=ET.fromstring(content)
            for node in root.iter():
                if node.tag.rsplit('}',1)[-1]!='PackageReference': continue
                name=node.attrib.get('Include') or node.attrib.get('Update')
                version=node.attrib.get('Version')
                if version is None:
                    version_node=next((child for child in node if child.tag.rsplit('}',1)[-1]=='Version'),None)
                    version=version_node.text if version_node is not None else None
                if name and version and re.fullmatch(r'[0-9][A-Za-z0-9.+-]*',version.strip()):
                    items[name]=version.strip()
            return items
        obj=json.loads(content)
        if isinstance(obj.get('libraries'),dict):
            for name in obj['libraries']: items[name.split('/')[0]]=name.split('/')[-1]
        if isinstance(obj.get('dependencies'),dict):
            for target in obj['dependencies'].values():
                if not isinstance(target,dict): continue
                for name,data in target.items():
                    version=data.get('resolved') if isinstance(data,dict) else None
                    if version: items[str(name)]=str(version)
        return items
    if kind=='composer':
        obj=json.loads(content)
        if 'packages' in obj:
            for p in obj['packages']:
                if p.get('name') and p.get('version'): items[p['name']]=p['version'].lstrip('v')
        else:
            for section in ('require','require-dev'):
                for name,version in obj.get(section,{}).items():
                    if name=='php' or name.startswith(('ext-','lib-')):
                        continue
                    if isinstance(version,str) and re.fullmatch(r'v?[0-9][A-Za-z0-9.+-]*',version):
                        items[name]=version.lstrip('v')
                    else:
                        raise ValueError(f'{name} has an unresolved Composer version range; upload composer.lock.')
        return items
    if kind=='rubygems':
        for line in content.splitlines():
            m=re.match(r'\s{4}([A-Za-z0-9_.-]+)\s+\(([^ )]+)',line)
            if m: items[m.group(1)]=m.group(2)
        return items
    if kind=='cargo':
        for block in re.split(r'\[\[package\]\]',content)[1:]:
            name=re.search(r'^name\s*=\s*"([^"]+)"',block,re.M)
            version=re.search(r'^version\s*=\s*"([^"]+)"',block,re.M)
            if name and version: items[name.group(1)]=version.group(1)
        return items
    if kind=='gomod':
        for line in content.splitlines():
            m=re.match(r'\s*(?:require\s+)?([^\s]+)\s+(v[0-9][^\s]*)',line)
            if m and not m.group(1).startswith('module'): items[m.group(1)]=m.group(2)
        return items
    if kind=='pub':
        import yaml
        obj=yaml.safe_load(content) or {}
        packages=obj.get('packages',{})
        if isinstance(packages,dict):
            for name,data in packages.items():
                if isinstance(data,dict) and data.get('version'): items[name]=str(data['version'])
        return items
    if kind=='hex':
        for match in re.finditer(r'"([^"]+)"\s*=>\s*\{:hex,\s*:[\w]+,\s*"([^"]+)"',content):
            items[match.group(1)]=match.group(2)
        return items
    if kind=='swift':
        if content.lstrip().startswith('{'):
            obj=json.loads(content)
            for pin in obj.get('pins',[]):
                name=pin.get('identity') or pin.get('package')
                version=pin.get('state',{}).get('version') or pin.get('version')
                if name and version: items[str(name)]=str(version)
            return items
        for line in content.splitlines():
            m=re.match(r'github\s+"([^"]+)"\s+"([^"]+)"',line.strip())
            if m: items[m.group(1)]=m.group(2).lstrip('v')
        if content.lstrip().startswith('PODS:'):
            for line in content.splitlines():
                m=re.match(r'\s*-\s+([A-Za-z0-9_.-]+)(?:\s+\(([^)]+)\))?',line)
                if m and m.group(2): items[m.group(1)]=m.group(2)
        return items
    if kind=='sbom':
        obj=json.loads(content)
        components=obj.get('components',[]) or obj.get('packages',[])
        for component in components:
            name=component.get('name')
            version=component.get('version')
            if name and not version:
                raise ValueError(f'SBOM component {name} has no version; it cannot be checked accurately.')
            if name and version: items[str(name)]=str(version)
        return items
    raise ValueError('Unsupported ecosystem or package format')

def inventory(kind, content):
    kind=(kind or '').lower()
    items = {}
    if kind in ('pypi','python','npm','javascript','typescript','maven','gradle','nuget','composer','rubygems','cargo','gomod','pub','swift','hex','sbom'):
        items=parse_adapted(kind,content)
    elif kind == 'auto':
        raise ValueError('Automatic mode requires a filename; submit a manifest or upload.')
    else:
        raise ValueError('Unsupported ecosystem')
    if kind in ('pypi','python'):
        if len(items) > MAX_PACKAGES:
            raise ValueError(f'Limit this inventory to {MAX_PACKAGES} distinct packages.')
        return items
    if kind == 'npm':
        obj = json.loads(content)
        if not isinstance(obj,dict): raise ValueError('Expected package.json object')
        if isinstance(obj.get('packages'),dict) or 'lockfileVersion' in obj:
            for name,version in items.items():
                actual_name=package_name(kind,name)
                if not NPM.fullmatch(actual_name) or not VERSION.fullmatch(version):
                    raise ValueError(f'Lockfile entry for {actual_name} has no supported resolved npm version.')
            if not items:
                raise ValueError('No dependencies with resolved versions were found in this file.')
            if len(items) > MAX_PACKAGES:
                raise ValueError(f'Limit this inventory to {MAX_PACKAGES} distinct packages.')
            return items
        for section in ('dependencies','devDependencies','optionalDependencies','peerDependencies'):
            group = obj.get(section,{})
            if not isinstance(group,dict): raise ValueError('Invalid dependency section')
            for name,version in group.items():
                if not isinstance(version,str) or not NPM.fullmatch(name):
                    raise ValueError('package.json contains an unsupported npm dependency entry.')
                if not VERSION.fullmatch(version):
                    raise ValueError('package.json uses version ranges, not installed versions. Select the project folder or include package-lock.json / npm-shrinkwrap.json to check resolved versions automatically.')
                if name in items and items[name]!=version: raise ValueError('Conflicting versions: '+name)
                items[name] = version
    if not items:
        raise ValueError('No dependencies with resolved versions were found in this file.')
    if len(items) > MAX_PACKAGES:
        raise ValueError(f'Limit this inventory to {MAX_PACKAGES} distinct packages.')
    return items

def osv(client,kind,name,version):
    ecosystem=ECOSYSTEMS.get(kind,kind)
    payload={'package':{'ecosystem':ecosystem,'name':name},'version':version}
    found={}; seen=set()
    for _ in range(5):
        r=client.post('https://api.osv.dev/v1/query',json=payload); r.raise_for_status(); data=r.json()
        if not isinstance(data,dict) or not isinstance(data.get('vulns',[]),list): raise ValueError('Invalid advisory response')
        for v in data.get('vulns',[]):
            if v.get('withdrawn'): continue
            ident=v['id']; severity=v.get('database_specific',{}).get('severity','unknown')
            found[ident]={'id':ident,'severity':str(severity).lower(),'source':'OSV','url':'https://osv.dev/vulnerability/'+ident}
        token=data.get('next_page_token')
        if not token: return list(found.values())
        if token in seen: raise ValueError('Advisory pagination repeated')
        seen.add(token); payload['page_token']=token
    raise ValueError('Advisory pagination limit reached; result incomplete')

def audit_batch(client,kind,entries,emit):
    rows=[]
    ecosystem=ECOSYSTEMS.get(kind,kind)
    for offset in range(0,len(entries),100):
        batch=entries[offset:offset+100]
        for name,version in batch:
            emit('Advisory',f'Checking {name} {version} against OSV.')
        try:
            response=client.post('https://api.osv.dev/v1/querybatch',json={'queries':[
                {'package':{'ecosystem':ecosystem,'name':name},'version':version}
                for name,version in batch
            ]})
            response.raise_for_status()
            results=response.json().get('results')
            if not isinstance(results,list) or len(results)!=len(batch):
                raise ValueError('Invalid batch advisory response')
        except httpx.HTTPError:
            results=[{'_unavailable':True} for _ in batch]
        except (ValueError,TypeError,AttributeError):
            results=[None for _ in batch]
        for (name,version),result in zip(batch,results):
            try:
                if result and result.get('_unavailable'):
                    raise ValueError('Batch advisory source unavailable')
                vulns=result.get('vulns',[]) if isinstance(result,dict) else None
                if vulns is None or not isinstance(vulns,list):
                    matches=osv(client,kind,name,version)
                elif vulns or result.get('next_page_token'):
                    matches=osv(client,kind,name,version)
                    if not matches:
                        raise ValueError('Batch match could not be verified by the detailed advisory query')
                else:
                    matches=[]
                state='matched' if matches else 'no_known_match'
                rows.append({'name':name,'version':version,'state':state,'advisories':matches})
                emit('Advisory',f'{name}: {len(matches)} advisory matches.')
            except (httpx.HTTPError,ValueError,KeyError,TypeError):
                rows.append({'name':name,'version':version,'state':'unavailable','advisories':[]})
                emit('Advisory',f'{name}: source unavailable or incomplete; not counted as clean.')
    return rows

def audit(kind, packages, emit):
    started=time.monotonic(); rows=[]
    entries=[(package_name(kind,name),version) for name,version in packages.items()]
    emit('Intake',f'Accepted {len(packages)} explicitly supplied package pins.')
    with httpx.Client(timeout=12,follow_redirects=False) as client:
        if len(entries)>50:
            rows=audit_batch(client,kind,entries,emit)
        else:
            for name,version in entries:
                emit('Advisory',f'Checking {name} {version} against OSV.')
                try:
                    matches=osv(client,kind,name,version)
                    rows.append({'name':name,'version':version,'state':'matched' if matches else 'no_known_match','advisories':matches})
                    emit('Advisory',f'{name}: {len(matches)} advisory matches.')
                except (httpx.HTTPError,ValueError,KeyError,TypeError):
                    rows.append({'name':name,'version':version,'state':'unavailable','advisories':[]})
                    emit('Advisory',f'{name}: source unavailable or incomplete; not counted as clean.')
    emit('Review','Inventory check finished. Advisory matches do not establish exploitability.')
    return {'packages':rows,'elapsed_ms':round((time.monotonic()-started)*1000),'checked':sum(r['state']!='unavailable' for r in rows),'matched':sum(r['state']=='matched' for r in rows),'unavailable':sum(r['state']=='unavailable' for r in rows)}
