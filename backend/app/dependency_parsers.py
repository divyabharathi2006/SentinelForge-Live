"""Static, bounded parsers for dependency declarations and lock metadata."""
import ast
import configparser
import json
import posixpath
import re
import shlex
import tomllib
from pathlib import PurePosixPath
from urllib.parse import unquote

import yaml
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from . import engine


_REQUIREMENTS = re.compile(r'requirements(?:[-_.][a-z0-9_.-]+)?\.txt$', re.IGNORECASE)
_PYTHON_LOCKS = {'poetry.lock', 'uv.lock', 'pylock.toml', 'pipfile.lock'}
_LOCK_NAMES = {
    'package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml',
    'gradle.lockfile', 'packages.lock.json', 'project.assets.json',
    'composer.lock', 'gemfile.lock', 'gems.locked', 'cargo.lock',
    'pubspec.lock', 'package.resolved', 'podfile.lock', 'cartfile.resolved',
    'poetry.lock', 'uv.lock', 'pylock.toml', 'pipfile.lock', 'conan.lock',
}
_MANIFEST_ECOSYSTEMS = {
    'package.json': 'npm',
    'package-lock.json': 'npm',
    'npm-shrinkwrap.json': 'npm',
    'yarn.lock': 'npm',
    'pnpm-lock.yaml': 'npm',
    'pom.xml': 'maven',
    'build.gradle': 'gradle',
    'build.gradle.kts': 'gradle',
    'gradle.lockfile': 'gradle',
    'packages.lock.json': 'nuget',
    'project.assets.json': 'nuget',
    'composer.json': 'composer',
    'composer.lock': 'composer',
    'gemfile': 'rubygems',
    'gemfile.lock': 'rubygems',
    'gems.locked': 'rubygems',
    'cargo.toml': 'cargo',
    'cargo.lock': 'cargo',
    'go.mod': 'gomod',
    'go.sum': 'gomod',
    'pubspec.yaml': 'pub',
    'pubspec.lock': 'pub',
    'package.resolved': 'swift',
    'package.swift': 'swift',
    'podfile.lock': 'swift',
    'cartfile.resolved': 'swift',
    'conanfile.txt': 'conan',
    'conanfile.py': 'conan',
    'conan.lock': 'conan',
    'vcpkg.json': 'vcpkg',
    'vcpkg-configuration.json': 'vcpkg',
    'setup.py': 'pypi',
    'setup.cfg': 'pypi',
    'pipfile': 'pypi',
    'environment.yml': 'pypi',
    'environment.yaml': 'pypi',
    'pyproject.toml': 'pypi',
    'requirements.txt': 'pypi',
    'pylock.toml': 'pypi',
    'poetry.lock': 'pypi',
    'uv.lock': 'pypi',
    'pipfile.lock': 'pypi',
    'mix.exs': 'hex',
    'mix.lock': 'hex',
}
_PURL_ECOSYSTEMS = {
    'pypi': 'pypi',
    'npm': 'npm',
    'maven': 'maven',
    'nuget': 'nuget',
    'composer': 'composer',
    'gem': 'rubygems',
    'cargo': 'cargo',
    'golang': 'gomod',
    'pub': 'pub',
    'swift': 'swift',
    'hex': 'hex',
}


def ecosystem_for(path):
    name = PurePosixPath(str(path).replace('\\', '/')).name.lower()
    if _REQUIREMENTS.fullmatch(name):
        return 'pypi'
    if name.endswith(('.csproj', '.props')):
        return 'nuget'
    if name.endswith(('.bom.json', '.cdx.json', '.spdx.json', '.spdx')):
        return 'sbom'
    return _MANIFEST_ECOSYSTEMS.get(name)


def is_dependency_file(path):
    return ecosystem_for(path) is not None


def is_lockfile(path):
    name = PurePosixPath(str(path).replace('\\', '/')).name.lower()
    return name in _LOCK_NAMES or name.endswith(('.bom.json', '.cdx.json', '.spdx.json', '.spdx'))


def _record(name, constraint, file, version=None, basis=None, marker=None, extras=()):
    evidence_source = 'lockfile' if basis == 'lockfile' else 'manifest' if basis in (None, 'declared') else str(basis)
    return {
        'name': str(name),
        'constraint': str(constraint or 'any version'),
        'file': file,
        'version': str(version) if version is not None else None,
        'exact_version': str(version) if version is not None else None,
        'basis': basis,
        'evidence_source': evidence_source,
        'resolution_status': (
            'Resolved from lockfile' if version is not None and basis == 'lockfile'
            else 'Exact version declared; installation unconfirmed' if version is not None
            else 'Version unresolved'
        ),
        'marker': marker,
        'extras': list(extras),
    }


def _pep508_record(raw, file):
    requirement = Requirement(raw)
    specifier = requirement.specifier
    version = None
    exact = [item for item in specifier if item.operator in ('==', '===') and '*' not in item.version]
    if len(exact) == 1:
        try:
            candidate = Version(exact[0].version)
            if specifier.contains(candidate, prereleases=True):
                version = str(candidate)
        except InvalidVersion:
            pass
    return _record(
        canonicalize_name(requirement.name),
        str(specifier) or ('direct URL' if requirement.url else 'any version'),
        file,
        version,
        'declared' if version else None,
        str(requirement.marker) if requirement.marker else None,
        sorted(requirement.extras),
    )


def _clean_requirement_line(line):
    line = line.strip()
    if not line or line.startswith('#'):
        return ''
    line = re.sub(r'\s+--hash(?:=|\s+)[^\s]+', '', line)
    return re.split(r'\s+#', line, maxsplit=1)[0].strip()


def _logical_lines(content):
    pending = ''
    for physical in content.splitlines():
        line = physical.rstrip()
        if line.endswith('\\'):
            pending += line[:-1] + ' '
            continue
        yield pending + line
        pending = ''
    if pending.strip():
        yield pending


def _resolve_reference(parent, reference):
    reference = reference.strip().strip('"\'').replace('\\', '/')
    if not reference or reference.startswith('/') or re.match(r'^[A-Za-z]:', reference):
        raise ValueError('Nested requirement path must be relative to the uploaded project.')
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(parent), reference))
    if resolved == '..' or resolved.startswith('../'):
        raise ValueError('Nested requirement path escapes the uploaded project.')
    return resolved


def _parse_requirements(path, content, file_map, visited, depth=0, constraint_only=False):
    if depth > 12:
        raise ValueError('Nested requirements exceeded the maximum depth of 12.')
    if path in visited:
        return [], [f'Nested requirements cycle detected at {path}.']
    visited = {*visited, path}
    records = []
    warnings = []
    constraint_notice_added = False
    for raw in _logical_lines(content):
        line = _clean_requirement_line(raw)
        if not line:
            continue
        try:
            tokens = shlex.split(line, comments=False, posix=True)
        except ValueError:
            tokens = line.split()
        if not tokens:
            continue
        option = tokens[0]
        if option in ('-r', '--requirement', '-c', '--constraint') or option.startswith(('-r', '-c', '--requirement=', '--constraint=')):
            is_constraint = option in ('-c', '--constraint') or option.startswith(('-c', '--constraint='))
            reference = tokens[1] if option in ('-r', '--requirement', '-c', '--constraint') and len(tokens) > 1 else option.partition('=')[2] or option[2:]
            try:
                child = _resolve_reference(path, reference)
            except ValueError as error:
                warnings.append(str(error))
                continue
            child_entry = file_map.get(child.casefold())
            if child_entry is None:
                warnings.append(f'Nested requirements file {child} was not included in the upload.')
                continue
            child_path, child_content = child_entry
            nested, nested_warnings = _parse_requirements(
                child_path, child_content, file_map, visited, depth + 1,
                constraint_only or is_constraint,
            )
            records.extend(nested)
            warnings.extend(nested_warnings)
            continue
        if option.startswith('-'):
            if option.startswith(('-e', '--editable')):
                egg = re.search(r'[&#]egg=([A-Za-z0-9_.-]+)', line)
                if egg:
                    records.append(_record(canonicalize_name(egg.group(1)), 'editable/VCS reference', path))
                else:
                    warnings.append(f'An editable requirement in {path} could not be identified without executing setup code.')
            continue
        try:
            if constraint_only:
                if not constraint_notice_added:
                    warnings.append(f'Entries from constraints file {path} are not treated as installed dependencies.')
                    constraint_notice_added = True
            else:
                records.append(_pep508_record(line, path))
        except InvalidRequirement:
            warnings.append(f'A requirement entry in {path} could not be parsed.')
    return records, warnings


def _pipfile_records(data, path):
    records = []
    for section in ('packages', 'dev-packages'):
        for name, declaration in data.get(section, {}).items():
            if isinstance(declaration, str):
                spec = declaration if declaration.startswith(('==', '!=', '<', '>', '~')) else f'=={declaration}' if declaration not in ('*', '') else ''
                raw = f'{name}{spec}'
            elif isinstance(declaration, dict):
                version = declaration.get('version', '')
                spec = version if version.startswith(('==', '!=', '<', '>', '~')) else f'=={version}' if version and version != '*' else ''
                extras = declaration.get('extras', [])
                raw = f'{name}[{",".join(extras)}]{spec}'
                marker = declaration.get('markers')
                if marker:
                    raw += f'; {marker}'
            else:
                records.append(_record(name, 'unsupported Pipfile declaration', path))
                continue
            try:
                records.append(_pep508_record(raw, path))
            except InvalidRequirement:
                records.append(_record(name, str(declaration), path))
    return records


def _python_records(path, text, file_map):
    name = PurePosixPath(path).name.lower()
    warnings = []
    if _REQUIREMENTS.fullmatch(name):
        return _parse_requirements(path, text, file_map, set())
    if name in _PYTHON_LOCKS:
        if name == 'pipfile.lock':
            data = json.loads(text)
            records = []
            for section in ('default', 'develop'):
                for package, detail in data.get(section, {}).items():
                    version = detail.get('version') if isinstance(detail, dict) else None
                    if version and version.startswith('=='):
                        records.append(_record(canonicalize_name(package), version, path, version[2:], 'lockfile'))
                    else:
                        records.append(_record(canonicalize_name(package), version or 'version missing', path))
            return records, warnings
        data = tomllib.loads(text)
        packages = data.get('package') or data.get('packages') or []
        records = []
        if isinstance(packages, list):
            for package in packages:
                if not isinstance(package, dict) or not package.get('name'):
                    continue
                version = package.get('version')
                if version:
                    records.append(_record(canonicalize_name(package['name']), version, path, version, 'lockfile'))
                else:
                    records.append(_record(canonicalize_name(package['name']), 'version missing', path))
        return records, warnings
    if name == 'setup.py':
        tree = ast.parse(text, filename=path)
        records = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != 'setup':
                continue
            for keyword in node.keywords:
                if keyword.arg not in ('install_requires', 'extras_require'):
                    continue
                try:
                    static_value = ast.literal_eval(keyword.value)
                except (ValueError, TypeError):
                    warnings.append('setup.py contains dynamic dependency declarations; they were not executed or inferred.')
                    continue
                values = []
                if isinstance(static_value, list):
                    values = static_value
                elif isinstance(static_value, dict):
                    values = [entry for group in static_value.values() if isinstance(group, list) for entry in group]
                for raw in values:
                    if isinstance(raw, str):
                        try:
                            records.append(_pep508_record(raw, path))
                        except InvalidRequirement:
                            warnings.append('A static setup.py requirement could not be parsed.')
        return records, warnings
    if name == 'setup.cfg':
        config = configparser.ConfigParser(interpolation=None)
        config.read_string(text)
        values = config.get('options', 'install_requires', fallback='')
        for group in config.sections():
            if group.startswith('options.extras_require'):
                values += '\n' + '\n'.join(value for _, value in config.items(group))
        records, nested_warnings = _parse_requirements(path, values, file_map, set())
        return records, warnings + nested_warnings
    if name in ('environment.yml', 'environment.yaml'):
        data = yaml.safe_load(text) or {}
        records = []
        for dependency in data.get('dependencies', []) if isinstance(data, dict) else []:
            if isinstance(dependency, dict):
                for pip_entry in dependency.get('pip', []):
                    try:
                        records.append(_pep508_record(str(pip_entry), path))
                    except InvalidRequirement:
                        warnings.append('An environment.yml pip requirement could not be parsed.')
            elif isinstance(dependency, str):
                if dependency.split('=', 1)[0].strip().lower() in ('pip', 'python'):
                    continue
                match = re.fullmatch(r'([A-Za-z0-9_.-]+)=([^=]+)(?:=.*)?', dependency)
                if match:
                    record = _record(
                        match.group(1), f'conda={match.group(2)}', path,
                        match.group(2), 'declared',
                    )
                else:
                    record = _record(dependency, 'conda version not specified', path)
                record['ecosystem'] = 'conda'
                records.append(record)
        warnings.append('Conda dependencies are identified but are not queried against PyPI advisories.')
        return records, warnings
    if name == 'go.sum':
        records = []
        for line in text.splitlines():
            parts = line.split()
            if len(parts) < 2:
                continue
            package, version = parts[0], parts[1].removesuffix('/go.mod')
            if re.fullmatch(r'v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?', version):
                records.append(_record(package, version, path, version, 'declared'))
        return records, ['go.sum contains checksum metadata, not a complete selected dependency graph; matches are potential until verified against a lock/build list.']
    if name == 'pipfile':
        return _pipfile_records(tomllib.loads(text), path), warnings
    data = tomllib.loads(text)
    records = []
    project = data.get('project', {})
    for raw in project.get('dependencies', []):
        try:
            records.append(_pep508_record(raw, path))
        except InvalidRequirement:
            warnings.append('A pyproject.toml dependency could not be parsed.')
    for group in project.get('optional-dependencies', {}).values():
        for raw in group:
            try:
                records.append(_pep508_record(raw, path))
            except InvalidRequirement:
                warnings.append('A pyproject.toml optional dependency could not be parsed.')
    poetry = data.get('tool', {}).get('poetry', {})
    groups = [poetry.get('dependencies', {}), poetry.get('dev-dependencies', {})]
    groups.extend(group.get('dependencies', {}) for group in poetry.get('group', {}).values())
    for group in groups:
        if not isinstance(group, dict):
            continue
        for package, declaration in group.items():
            if package.lower() == 'python':
                continue
            version = declaration.get('version', '') if isinstance(declaration, dict) else str(declaration)
            if version in ('*', ''):
                records.append(_record(package, version or 'any version', path))
                continue
            try:
                records.append(_pep508_record(f'{package}{version}', path))
            except InvalidRequirement:
                records.append(_record(package, version, path))
    return records, warnings


def _npm_records(path, text):
    basename = PurePosixPath(path).name.lower()
    if basename == 'package.json':
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError('Expected package.json object.')
        records = []
        for section in ('dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'):
            group = data.get(section, {})
            if group is None:
                continue
            if not isinstance(group, dict):
                raise ValueError(f'Invalid {section} section in package.json.')
            for name, declaration in group.items():
                version = str(declaration).strip()
                exact = re.fullmatch(r'(?:=\s*)?v?(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)', version)
                records.append(_record(name, version, path, exact.group(1) if exact else None, 'declared' if exact else None))
        return records, []
    if basename == 'yarn.lock':
        records = []
        current_names = []
        version = None
        for line in text.splitlines() + ['']:
            if line and not line[0].isspace() and not line.startswith('#'):
                if current_names and version:
                    for package in current_names:
                        records.append(_record(package, version, path, version, 'lockfile'))
                header = line.rstrip(':').strip().strip('"')
                current_names = []
                for selector in re.split(r',\s*(?=(?:[^"]*"[^"]*")*[^"]*$)', header):
                    selector = selector.strip().strip('"')
                    package = selector.split('@npm:', 1)[0] if '@npm:' in selector else selector.rsplit('@', 1)[0]
                    if package and package != selector and not package.startswith('@@'):
                        current_names.append(package)
                version = None
            elif line.strip().startswith('version '):
                version = line.split(None, 1)[1].strip().strip('"\'')
        if current_names and version:
            for package in current_names:
                records.append(_record(package, version, path, version, 'lockfile'))
        return records, []
    data = yaml.safe_load(text) or {}
    records = []
    packages = data.get('packages') or {}
    if not isinstance(packages, dict):
        raise ValueError('pnpm-lock.yaml packages must be a mapping.')
    for key in packages:
        selector = str(key).lstrip('/')
        if selector.startswith('@'):
            package, separator, version = selector.rpartition('@')
        else:
            package, separator, version = selector.partition('@')
        if separator and package and version:
            version = re.match(r'\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?', version)
            if version:
                records.append(_record(package, version.group(0), path, version.group(0), 'lockfile'))
    return records, []


def _xml_records(path, text, ecosystem):
    if re.search(r'<!DOCTYPE|<!ENTITY', text, re.IGNORECASE):
        raise ValueError('XML external or custom entities are not accepted.')
    import xml.etree.ElementTree as ET
    root = ET.fromstring(text)
    records = []
    if ecosystem == 'maven':
        for dependency in root.iter():
            if dependency.tag.rsplit('}', 1)[-1] != 'dependency':
                continue
            values = {}
            for child in dependency:
                values[child.tag.rsplit('}', 1)[-1]] = (child.text or '').strip()
            name = ':'.join(part for part in (values.get('groupId'), values.get('artifactId')) if part)
            if not name:
                continue
            version = values.get('version', '')
            exact = version and not re.search(r'[$\s{}]', version)
            records.append(_record(name, version or 'version inherited or missing', path, version if exact else None, 'declared' if exact else None))
    else:
        for node in root.iter():
            if node.tag.rsplit('}', 1)[-1] != 'PackageReference':
                continue
            name = node.attrib.get('Include') or node.attrib.get('Update')
            version = node.attrib.get('Version')
            if version is None:
                version_node = next((child for child in node if child.tag.rsplit('}', 1)[-1] == 'Version'), None)
                version = (version_node.text or '').strip() if version_node is not None else ''
            if name:
                exact = bool(version and re.fullmatch(r'v?[0-9][A-Za-z0-9.+-]*', version))
                records.append(_record(name, version or 'version missing', path, version if exact else None, 'declared' if exact else None))
    return records


def _declaration_records(path, text, ecosystem):
    basename = PurePosixPath(path).name.lower()
    if basename in ('package-lock.json', 'npm-shrinkwrap.json'):
        try:
            values = engine.inventory('npm', text)
        except ValueError as error:
            if 'No dependencies with resolved versions were found' in str(error):
                return [], []
            raise
        return [_record(engine.package_name('npm', name), version, path, version, 'lockfile') for name, version in values.items()], []
    if ecosystem == 'npm' and basename in ('yarn.lock', 'pnpm-lock.yaml', 'package.json'):
        return _npm_records(path, text)
    if basename == 'gradle.lockfile':
        records = []
        for line in text.splitlines():
            match = re.match(r'^\s*([^:\s]+):([^:\s]+):([^=\s]+)(?:=.*)?$', line)
            if match:
                name = f'{match.group(1)}:{match.group(2)}'
                records.append(_record(name, match.group(3), path, match.group(3), 'lockfile'))
        return records, []
    if ecosystem == 'nuget' and basename in ('packages.lock.json', 'project.assets.json'):
        data = json.loads(text)
        records = []
        if basename == 'packages.lock.json':
            for target in data.get('dependencies', {}).values():
                if not isinstance(target, dict):
                    continue
                for package, detail in target.items():
                    if not isinstance(detail, dict):
                        continue
                    version = detail.get('resolved')
                    if version:
                        records.append(_record(package, version, path, version, 'lockfile'))
        else:
            for library, detail in data.get('libraries', {}).items():
                if not isinstance(library, str) or '/' not in library:
                    continue
                if isinstance(detail, dict) and detail.get('type') not in (None, 'package'):
                    continue
                package, version = library.rsplit('/', 1)
                if package and version:
                    records.append(_record(package, version, path, version, 'lockfile'))
        return records, []
    if ecosystem == 'maven' or ecosystem == 'nuget':
        return _xml_records(path, text, ecosystem), []
    if ecosystem == 'pypi':
        return _python_records(path, text, {} )
    if ecosystem in ('conan', 'vcpkg'):
        return _parse_c_cpp(path, text, ecosystem)
    if ecosystem == 'cargo' and basename == 'cargo.toml':
        data = tomllib.loads(text)
        records = []
        for section in ('dependencies', 'dev-dependencies', 'build-dependencies'):
            for name, value in data.get(section, {}).items():
                version = value.get('version', '') if isinstance(value, dict) else str(value)
                exact = bool(version and re.fullmatch(r'v?\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?', version))
                records.append(_record(name, version or 'any version', path, version if exact else None, 'declared' if exact else None))
        return records, []
    if ecosystem == 'composer' and basename == 'composer.json':
        data = json.loads(text)
        records = []
        for section in ('require', 'require-dev'):
            for name, constraint in data.get(section, {}).items():
                if name == 'php' or name.startswith(('ext-', 'lib-')):
                    continue
                exact = bool(re.fullmatch(r'v?\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?', str(constraint)))
                records.append(_record(name, constraint, path, constraint.lstrip('v') if exact else None, 'declared' if exact else None))
        return records, []
    if ecosystem == 'rubygems' and basename == 'gemfile':
        records = []
        for line in text.splitlines():
            match = re.search(r"""\bgem\s+['"]([^'"]+)['"](?:\s*,\s*['"]([^'"]+)['"])?""", line)
            if match:
                constraint = match.group(2) or 'any version'
                exact = bool(re.fullmatch(r'=?\s*\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?', constraint))
                records.append(_record(match.group(1), constraint, path, constraint.lstrip('=').strip() if exact else None, 'declared' if exact else None))
        return records, []
    if ecosystem == 'pub' and basename == 'pubspec.yaml':
        data = yaml.safe_load(text) or {}
        records = []
        for section in ('dependencies', 'dev_dependencies'):
            for name, value in data.get(section, {}).items():
                if isinstance(value, str):
                    constraint = value
                elif isinstance(value, dict):
                    constraint = value.get('version', 'path/git dependency')
                else:
                    constraint = 'unsupported declaration'
                exact = bool(re.fullmatch(r'=?\s*\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?', constraint))
                records.append(_record(name, constraint, path, constraint.lstrip('=').strip() if exact else None, 'declared' if exact else None))
        return records, []
    if ecosystem == 'swift' and basename == 'package.swift':
        records = []
        for match in re.finditer(r'\.package\s*\(\s*url:\s*["\']([^"\']+)["\']\s*,\s*from:\s*["\']([^"\']+)["\']', text):
            package = PurePosixPath(match.group(1).split('#', 1)[0]).stem.removesuffix('.git')
            records.append(_record(package, f'from {match.group(2)}', path))
        return records, []
    try:
        values = engine.inventory(ecosystem, text)
        basis = 'lockfile' if is_lockfile(path) else 'declared'
        return [_record(name, version, path, version, basis) for name, version in values.items()], []
    except (ValueError, TypeError, json.JSONDecodeError):
        adapted = engine.parse_adapted(ecosystem, text)
        records = []
        for name, constraint in adapted.items():
            version = str(constraint)
            exact = bool(re.fullmatch(r'v?\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?', version))
            records.append(_record(name, version, path, version if exact else None, 'declared' if exact else None))
        return records, []


def _parse_c_cpp(path, text, ecosystem):
    name = PurePosixPath(path).name.lower()
    records = []
    if name == 'conanfile.txt':
        section = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith('['):
                section = stripped.lower() == '[requires]'
                continue
            if section and stripped and not stripped.startswith('#'):
                package, separator, version = stripped.partition('/')
                records.append(_record(package, version if separator else 'version missing', path,
                                       version if separator and re.fullmatch(r'v?\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?', version) else None,
                                       'declared' if separator and re.fullmatch(r'v?\d+(?:\.\d+){1,3}(?:[-+._A-Za-z0-9]*)?', version) else None))
    elif name == 'conanfile.py':
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError:
            return [], ['conanfile.py could not be statically parsed; the recipe was not executed.']
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if not any(isinstance(target, ast.Name) and target.id == 'requires' for target in targets):
                continue
            try:
                static_value = ast.literal_eval(node.value)
            except (ValueError, TypeError):
                continue
            values = [static_value] if isinstance(static_value, str) else static_value if isinstance(static_value, (list, tuple)) else []
            for requirement in values:
                package, separator, version = str(requirement).partition('/')
                if package:
                    records.append(_record(package, version if separator else 'version missing', path))
    elif name == 'conan.lock':
        data = json.loads(text)
        graph = data.get('graph', {}).get('nodes', {})
        for node in graph.values() if isinstance(graph, dict) else []:
            reference = node.get('ref') if isinstance(node, dict) else None
            if reference:
                package, separator, version = str(reference).partition('/')
                if separator:
                    version = re.split(r'[@#]', version, maxsplit=1)[0]
                    records.append(_record(package, version, path, version, 'lockfile'))
    elif name in ('vcpkg.json', 'vcpkg-configuration.json'):
        data = json.loads(text)
        dependencies = data.get('dependencies', [])
        for dependency in dependencies:
            if isinstance(dependency, str):
                records.append(_record(dependency, 'baseline-resolved by vcpkg, advisory ecosystem unsupported', path))
            elif isinstance(dependency, dict) and dependency.get('name'):
                records.append(_record(dependency['name'], str(dependency.get('version>=')) if dependency.get('version>=') else 'baseline-resolved by vcpkg, advisory ecosystem unsupported', path))
    else:
        warnings = ['Conan Python recipes are parsed statically; arbitrary recipe code is never executed.']
        return records, warnings
    warnings = [f'{ecosystem} dependencies are discovered but have no verified OSV ecosystem mapping in this build.']
    return records, warnings


def _sbom_records(path, text):
    data = json.loads(text)
    components = data.get('components') or data.get('packages') or []
    records = []
    warnings = []
    if not isinstance(components, list):
        raise ValueError('SBOM components/packages must be a list.')
    for component in components:
        if not isinstance(component, dict):
            continue
        name = component.get('name')
        version = component.get('version') or component.get('versionInfo')
        if isinstance(version, str) and version.strip().upper() in ('NONE', 'NOASSERTION', 'UNKNOWN'):
            version = None
        ecosystem = None
        purl = component.get('purl')
        if not purl and isinstance(component.get('externalRefs'), list):
            external_ref = next((
                item for item in component['externalRefs']
                if isinstance(item, dict)
                and str(item.get('referenceLocator', '')).startswith('pkg:')
            ), None)
            purl = external_ref.get('referenceLocator') if external_ref else None
        if isinstance(purl, str) and purl.startswith('pkg:'):
            package_type, _, identity = purl[4:].partition('/')
            identity = identity.split('?', 1)[0].split('#', 1)[0]
            identity, separator, purl_version = identity.rpartition('@')
            if separator and not version:
                version = unquote(purl_version)
            ecosystem = _PURL_ECOSYSTEMS.get(package_type.lower())
            segments = [unquote(segment) for segment in identity.split('/') if segment]
            if segments:
                name = '/'.join(segments)
                if package_type.lower() == 'maven' and len(segments) > 1:
                    name = f'{segments[-2]}:{segments[-1]}'
                elif package_type.lower() == 'npm' and len(segments) > 1 and not segments[0].startswith('@'):
                    name = f'@{segments[-2]}/{segments[-1]}'
        if isinstance(version, str) and version.strip().upper() in ('NONE', 'NOASSERTION', 'UNKNOWN'):
            version = None
        if not isinstance(name, str) or not name:
            continue
        record = _record(name, version or 'version missing', path, version, 'lockfile' if version else None)
        if ecosystem:
            record['ecosystem'] = ecosystem
        elif not version:
            warnings.append(f'SBOM component {name} has no resolved version.')
        else:
            record['ecosystem'] = 'sbom'
            warnings.append(f'SBOM component {name} has no recognized package URL ecosystem.')
        records.append(record)
    return records, warnings


def parse_file(path, raw, file_map=None):
    ecosystem = ecosystem_for(path)
    if ecosystem is None:
        return None
    text = raw.decode('utf-8-sig', 'replace') if isinstance(raw, bytes) else str(raw).lstrip('\ufeff')
    report = {
        'file': path,
        'ecosystem': ecosystem,
        'lockfile': is_lockfile(path),
        'resolved': [],
        'unresolved': [],
        'warnings': [],
        'status': 'Completed',
    }
    try:
        if ecosystem == 'sbom':
            records, warnings = _sbom_records(path, text)
        elif ecosystem == 'pypi':
            records, warnings = _python_records(path, text, file_map or {})
        else:
            records, warnings = _declaration_records(path, text, ecosystem)
        report['warnings'].extend(warnings)
        if not records:
            report['warnings'].append('No dependency declarations were found in this file.')
        for item in records:
            if item['version'] is not None:
                report['resolved'].append(item)
            else:
                report['unresolved'].append(item)
        if report['unresolved']:
            report['status'] = 'Version unresolved'
    except (ValueError, TypeError, KeyError, AttributeError, tomllib.TOMLDecodeError, yaml.YAMLError, json.JSONDecodeError, configparser.Error, SyntaxError) as error:
        report['status'] = 'Failed'
        report['error'] = str(error)[:400]
    if report['warnings'] and report['status'] == 'Completed':
        report['status'] = 'Completed with warnings'
    return report


def _ancestor_dirs(parent):
    current = (parent or '').strip('/')
    dirs = []
    while True:
        dirs.append(current)
        if not current:
            break
        current = posixpath.dirname(current) if '/' in current else ''
    return dirs


def resolve_priorities(reports):
    lock_versions = {}
    for report in reports:
        if not report['lockfile']:
            continue
        parent = posixpath.dirname(report['file'].replace('\\', '/'))
        for dependency in report['resolved']:
            ecosystem = dependency.get('ecosystem') or report['ecosystem']
            key = (parent, ecosystem, canonicalize_name(dependency['name']))
            lock_versions.setdefault(key, set()).add(dependency['version'])

    def _has_lock_version(parent, ecosystem, name):
        canonical = canonicalize_name(name)
        return any((ancestor, ecosystem, canonical) in lock_versions for ancestor in _ancestor_dirs(parent))

    resolved = []
    unresolved = []
    warnings = []
    for report in reports:
        warnings.extend({'file': report['file'], 'message': warning} for warning in report['warnings'])
        if report.get('error'):
            warnings.append({'file': report['file'], 'message': f"Dependency parsing failed: {report['error']}"})
        parent = posixpath.dirname(report['file'].replace('\\', '/'))
        for dependency in report['resolved']:
            ecosystem = dependency.get('ecosystem') or report['ecosystem']
            if not report['lockfile'] and _has_lock_version(parent, ecosystem, dependency['name']):
                continue
            resolved.append({**dependency, 'ecosystem': ecosystem})
        for dependency in report['unresolved']:
            ecosystem = dependency.get('ecosystem') or report['ecosystem']
            if not report['lockfile'] and _has_lock_version(parent, ecosystem, dependency['name']):
                continue
            unresolved.append({**dependency, 'ecosystem': ecosystem})
    unique = {}
    for dependency in resolved:
        key = (dependency['ecosystem'], canonicalize_name(dependency['name']), dependency['version'], dependency['basis'])
        unique[key] = dependency
    resolved = list(unique.values())
    unresolved_unique = {}
    for dependency in unresolved:
        key = (dependency['ecosystem'], canonicalize_name(dependency['name']), dependency['constraint'], dependency['file'])
        unresolved_unique[key] = dependency
    return resolved, list(unresolved_unique.values()), warnings
