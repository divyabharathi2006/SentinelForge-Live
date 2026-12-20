"""Opt-in, bounded lookups against official package registries."""
import json
import re
from urllib.parse import quote

import httpx


MAX_LOOKUPS = 25
MAX_RESPONSE_BYTES = 1_000_000
_TIMEOUT = httpx.Timeout(2.5, connect=1.5)
_SAFE_SEGMENT = re.compile(r'^[A-Za-z0-9_.@+/-]{1,240}$')


def _result(name, status, **values):
    return {
        'name': name,
        'status': status,
        'source': 'official package registry',
        **values,
    }


def _json(client, url, *, params=None):
    with client.stream('GET', url, params=params) as response:
        if response.status_code == 404:
            return None
        response.raise_for_status()
        content_length = response.headers.get('content-length')
        if content_length and int(content_length) > MAX_RESPONSE_BYTES:
            raise ValueError('Registry metadata response exceeds the size limit.')
        body = bytearray()
        for chunk in response.iter_bytes():
            body.extend(chunk)
            if len(body) > MAX_RESPONSE_BYTES:
                raise ValueError('Registry metadata response exceeds the size limit.')
    value = json.loads(body)
    if not isinstance(value, dict):
        raise ValueError('Registry returned an unexpected metadata format.')
    return value


def _pypi(client, name):
    data = _json(client, f'https://pypi.org/pypi/{quote(name, safe="")}/json')
    if not data:
        return None
    info = data.get('info') or {}
    releases = data.get('releases') or {}
    urls = info.get('project_urls') or {}
    release_dates = [
        file.get('upload_time_iso_8601')
        for files in releases.values() if isinstance(files, list)
        for file in files if isinstance(file, dict) and file.get('upload_time_iso_8601')
    ]
    return _result(
        info.get('name') or name,
        'Metadata available',
        latest_version=info.get('version'),
        description=str(info.get('summary') or '')[:600],
        license=str(info.get('license') or '')[:160] or None,
        documentation=urls.get('Documentation') or urls.get('Docs'),
        repository=urls.get('Source') or urls.get('Repository') or urls.get('Homepage'),
        runtime_compatibility=str(info.get('requires_python') or '')[:160] or None,
        declared_dependency_count=len(info.get('requires_dist') or []),
        release_count=len(releases),
        last_published=max(release_dates) if release_dates else None,
        maintenance='deprecated' if info.get('yanked') else 'not reported as deprecated',
    )


def _npm(client, name):
    data = _json(client, f'https://registry.npmjs.org/{quote(name, safe="@")}')
    if not data:
        return None
    latest = (data.get('dist-tags') or {}).get('latest')
    version = (data.get('versions') or {}).get(latest, {}) if latest else {}
    repository = data.get('repository')
    if isinstance(repository, dict):
        repository = repository.get('url')
    return _result(
        data.get('name') or name,
        'Metadata available',
        latest_version=latest,
        description=str(data.get('description') or '')[:600],
        license=str(version.get('license') or data.get('license') or '')[:160] or None,
        documentation=data.get('homepage'),
        repository=repository,
        runtime_compatibility=str(version.get('engines', {}).get('node') or '')[:160] or None,
        declared_dependency_count=len(version.get('dependencies') or {}),
        release_count=len(data.get('versions') or {}),
        last_published=(data.get('time') or {}).get('modified'),
        maintenance='not reported as deprecated',
    )


def _maven(client, name):
    if ':' not in name:
        return None
    group, artifact = name.split(':', 1)
    if not group or not artifact:
        return None
    data = _json(client, 'https://search.maven.org/solrsearch/select', params={
        'q': f'g:{group} AND a:{artifact}',
        'rows': 1,
        'wt': 'json',
    })
    documents = ((data or {}).get('response') or {}).get('docs') or []
    if not documents:
        return None
    match = documents[0]
    return _result(
        f'{match.get("g", group)}:{match.get("a", artifact)}',
        'Metadata available',
        latest_version=match.get('latestVersion'),
        description=None,
        license=None,
        documentation=None,
        repository=f'https://central.sonatype.com/artifact/{quote(group, safe="")}/{quote(artifact, safe="")}',
        runtime_compatibility=None,
        declared_dependency_count=None,
        release_count=match.get('versionCount'),
        last_published=None,
        maintenance='publication status not available from this search response',
    )


def _nuget(client, name):
    data = _json(client, f'https://api.nuget.org/v3-flatcontainer/{quote(name.lower(), safe="")}/index.json')
    versions = data.get('versions') if data else None
    if not isinstance(versions, list) or not versions:
        return None
    return _result(
        name,
        'Metadata available',
        latest_version=versions[-1],
        description=None,
        license=None,
        documentation=f'https://www.nuget.org/packages/{quote(name, safe="")}',
        repository=None,
        runtime_compatibility=None,
        declared_dependency_count=None,
        release_count=len(versions),
        last_published=None,
        maintenance='publication status not available from the version index',
    )


def _composer(client, name):
    if '/' not in name:
        return None
    data = _json(client, f'https://repo.packagist.org/p2/{quote(name, safe="/")}.json')
    versions = ((data or {}).get('packages') or {}).get(name) or []
    if not versions:
        return None
    latest = versions[0]
    return _result(
        latest.get('name') or name,
        'Metadata available',
        latest_version=str(latest.get('version') or '').lstrip('v') or None,
        description=str(latest.get('description') or '')[:600],
        license=', '.join(latest.get('license') or [])[:160] or None,
        documentation=None,
        repository=(latest.get('source') or {}).get('url'),
        runtime_compatibility=None,
        declared_dependency_count=len(latest.get('require') or {}),
        release_count=len(versions),
        last_published=None,
        maintenance='not reported as deprecated',
    )


def _rubygems(client, name):
    data = _json(client, f'https://rubygems.org/api/v1/gems/{quote(name, safe="")}.json')
    if not data:
        return None
    dependencies = data.get('dependencies') or {}
    return _result(
        data.get('name') or name,
        'Metadata available',
        latest_version=data.get('version'),
        description=str(data.get('info') or '')[:600],
        license=', '.join(data.get('licenses') or [])[:160] or None,
        documentation=data.get('documentation_uri'),
        repository=data.get('source_code_uri') or data.get('homepage_uri'),
        runtime_compatibility=None,
        declared_dependency_count=len(dependencies.get('runtime') or []),
        release_count=None,
        last_published=None,
        maintenance='deprecated' if data.get('yanked') else 'not reported as deprecated',
    )


def _cargo(client, name):
    data = _json(client, f'https://crates.io/api/v1/crates/{quote(name, safe="")}')
    crate = (data or {}).get('crate') or {}
    if not crate:
        return None
    return _result(
        crate.get('name') or name,
        'Metadata available',
        latest_version=crate.get('newest_version') or crate.get('max_version'),
        description=str(crate.get('description') or '')[:600],
        license=str(crate.get('license') or '')[:160] or None,
        documentation=crate.get('documentation'),
        repository=crate.get('repository'),
        runtime_compatibility=None,
        declared_dependency_count=None,
        release_count=crate.get('versions'),
        last_published=crate.get('updated_at'),
        maintenance='not reported as deprecated',
    )


def _gomod(client, name):
    escaped = ''.join(f'!{char.lower()}' if char.isupper() else char for char in name)
    data = _json(client, f'https://proxy.golang.org/{quote(escaped, safe="/!@")}/@latest')
    if not data:
        return None
    return _result(
        name,
        'Metadata available',
        latest_version=data.get('Version'),
        description=None,
        license=None,
        documentation=None,
        repository=None,
        runtime_compatibility=None,
        declared_dependency_count=None,
        release_count=None,
        last_published=data.get('Time'),
        maintenance='metadata limited to the Go module version proxy',
    )


def _pub(client, name):
    data = _json(client, f'https://pub.dev/api/packages/{quote(name, safe="")}')
    latest = (data or {}).get('latest') or {}
    pubspec = latest.get('pubspec') or {}
    return _result(
        (data or {}).get('name') or name,
        'Metadata available',
        latest_version=(latest.get('version') if latest else None),
        description=str(pubspec.get('description') or '')[:600],
        license=str(pubspec.get('license') or '')[:160] or None,
        documentation=None,
        repository=pubspec.get('repository') or pubspec.get('homepage'),
        runtime_compatibility=str(pubspec.get('environment', {}).get('sdk') or '')[:160] or None,
        declared_dependency_count=len(pubspec.get('dependencies') or {}),
        release_count=len((data or {}).get('versions') or []),
        last_published=None,
        maintenance='discontinued' if data and data.get('isDiscontinued') else 'not reported as deprecated',
    )


def _hex(client, name):
    data = _json(client, f'https://hex.pm/api/packages/{quote(name, safe="")}')
    if not data:
        return None
    meta = data.get('meta') or {}
    return _result(
        data.get('name') or name,
        'Metadata available',
        latest_version=data.get('latest_version'),
        description=str(meta.get('description') or '')[:600],
        license=', '.join(meta.get('licenses') or [])[:160] or None,
        documentation=meta.get('links', {}).get('Documentation'),
        repository=meta.get('links', {}).get('GitHub'),
        runtime_compatibility=None,
        declared_dependency_count=None,
        release_count=len(data.get('releases') or []),
        last_published=None,
        maintenance='retired' if data.get('retirement') else 'not reported as deprecated',
    )


_REGISTRIES = {
    'pypi': _pypi,
    'npm': _npm,
    'maven': _maven,
    'nuget': _nuget,
    'composer': _composer,
    'rubygems': _rubygems,
    'cargo': _cargo,
    'gomod': _gomod,
    'pub': _pub,
    'hex': _hex,
}


def enrich_packages(packages, authorized):
    """Attach registry metadata only after explicit package-name sharing consent."""
    external = [
        package for package in packages
        if package.get('kind') in ('third_party_package', 'ambiguous_distribution_mapping')
    ]
    if not authorized:
        for package in external:
            package['metadata_status'] = 'Not requested; package names stay local'
        return {'lookups': 0, 'unavailable': 0, 'skipped': len(external)}

    pending = []
    for package in external:
        if package.get('kind') == 'ambiguous_distribution_mapping' and (
            package.get('mapping_confidence') == 'ambiguous'
            or not (package.get('declared') and package.get('mapping_confidence') == 'manifest')
        ):
            package['metadata_status'] = 'Ambiguous mapping; lookup skipped'
            continue
        if package.get('mapping_confidence') == 'unresolved':
            package['metadata_status'] = 'Unresolved identity; lookup skipped'
            continue
        if package.get('mapping_confidence') == 'inferred' and not package.get('declared'):
            package['metadata_status'] = 'Inferred identity; lookup skipped'
            continue
        registry = _REGISTRIES.get(package.get('ecosystem'))
        if registry is None:
            package['metadata_status'] = 'Registry lookup not supported'
            continue
        name = str(package.get('name') or '')
        safe_name = bool(_SAFE_SEGMENT.fullmatch(name)) or (
            package.get('ecosystem') == 'maven'
            and bool(re.fullmatch(r'[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+', name))
        )
        if not safe_name or '..' in name.split('/'):
            package['metadata_status'] = 'Invalid package identity; lookup skipped'
            continue
        pending.append((package, registry, name))

    lookups = 0
    unavailable = 0
    try:
        with httpx.Client(
            timeout=_TIMEOUT,
            follow_redirects=False,
            headers={'User-Agent': 'SentinelForgeX/1.0 package-metadata'},
        ) as client:
            for package, registry, name in pending[:MAX_LOOKUPS]:
                try:
                    metadata = registry(client, name)
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    package['metadata_status'] = 'Registry unavailable'
                    unavailable += 1
                    lookups += 1
                    continue
                lookups += 1
                if metadata is None:
                    package['metadata_status'] = 'Package not found in registry'
                else:
                    package['metadata'] = metadata
                    package['metadata_status'] = metadata['status']
    except (httpx.HTTPError, ValueError):
        for package, _, _ in pending[:MAX_LOOKUPS]:
            package['metadata_status'] = 'Registry unavailable'
        unavailable = min(len(pending), MAX_LOOKUPS)
        lookups = unavailable

    for package, _, _ in pending[MAX_LOOKUPS:]:
        package['metadata_status'] = 'Lookup limit reached'
    return {
        'lookups': lookups,
        'unavailable': unavailable,
        'skipped': max(0, len(pending) - MAX_LOOKUPS),
    }
