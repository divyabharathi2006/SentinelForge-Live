import json

from app import dependency_parsers


def test_requirements_support_pep508_constraints_extras_markers_comments_and_nested_files():
    files = {
        'Traveler-Guard/backend/requirements-ai.txt': (
            'Traveler-Guard/backend/requirements-ai.txt',
            '-r common.txt\n'
            'web-framework[standard]>=0.115,<1; python_version >= "3.10" # application\n'
            'pinned==2.3.4\n'
            '\n'
            '# comment only\n',
        ),
        'traveler-guard/backend/common.txt': (
            'Traveler-Guard/backend/common.txt',
            'httpx~=0.27.0\n'
            'legacy!=1.0\n'
            'optional; sys_platform == "win32"\n',
        ),
    }
    report = dependency_parsers.parse_file(
        'Traveler-Guard/backend/requirements-ai.txt',
        files['Traveler-Guard/backend/requirements-ai.txt'][1].encode(),
        files,
    )
    resolved, unresolved, _ = dependency_parsers.resolve_priorities([report])
    assert report['status'] == 'Version unresolved'
    assert [(item['name'], item['version']) for item in resolved] == [('pinned', '2.3.4')]
    declarations = {item['name']: item for item in unresolved}
    assert {'web-framework', 'httpx', 'legacy', 'optional'} == set(declarations)
    assert declarations['web-framework']['constraint'] == '<1,>=0.115'
    assert declarations['web-framework']['extras'] == ['standard']
    assert declarations['web-framework']['marker'] == 'python_version >= "3.10"'
    assert declarations['httpx']['constraint'] == '~=0.27.0'
    assert declarations['legacy']['constraint'] == '!=1.0'

def test_dependency_records_distinguish_exact_declarations_from_lockfile_resolutions():
    declarations=dependency_parsers.parse_file(
        'requirements.txt',
        b'locked-looking==1.2.3\nrange>=1.0,<2\n',
    )
    lock=dependency_parsers.parse_file(
        'uv.lock',
        b'[[package]]\nname = "resolved-package"\nversion = "4.5.6"\n',
    )
    assert declarations['resolved'][0]['exact_version']=='1.2.3'
    assert declarations['resolved'][0]['evidence_source']=='manifest'
    assert declarations['resolved'][0]['resolution_status']=='Exact version declared; installation unconfirmed'
    assert declarations['unresolved'][0]['exact_version'] is None
    assert declarations['unresolved'][0]['resolution_status']=='Version unresolved'
    assert lock['resolved'][0]['exact_version']=='4.5.6'
    assert lock['resolved'][0]['evidence_source']=='lockfile'
    assert lock['resolved'][0]['resolution_status']=='Resolved from lockfile'


def test_nested_requirements_detect_cycles_and_missing_files():
    files = {
        'backend/requirements.txt': ('backend/requirements.txt', '-r nested.txt\n'),
        'backend/nested.txt': ('backend/nested.txt', '-r requirements.txt\n'),
    }
    report = dependency_parsers.parse_file(
        'backend/requirements.txt', b'-r nested.txt\n', files,
    )
    assert report['status'] == 'Completed with warnings'
    assert any('cycle detected' in warning for warning in report['warnings'])
    missing = dependency_parsers.parse_file(
        'backend/requirements.txt', b'-r missing.txt\n', files,
    )
    assert any('was not included' in warning for warning in missing['warnings'])

def test_constraint_file_versions_do_not_claim_to_be_installed_dependencies():
    file_map = {
        'requirements.txt': ('requirements.txt', '-c constraints.txt\nweb>=1\n'),
        'constraints.txt': ('constraints.txt', 'web==2.0.0\ntransitive==3.0.0\n'),
    }
    report = dependency_parsers.parse_file(
        'requirements.txt', b'-c constraints.txt\nweb>=1\n', file_map,
    )
    resolved, unresolved, _ = dependency_parsers.resolve_priorities([report])
    assert resolved == []
    assert [(item['name'], item['constraint']) for item in unresolved] == [('web', '>=1')]
    assert any('not treated as installed dependencies' in warning for warning in report['warnings'])


def test_python_lockfile_versions_take_precedence_over_declared_constraints():
    requirements = dependency_parsers.parse_file(
        'backend/requirements-ai.txt', b'fastapi>=0.115,<1\nother>=2\n',
    )
    lock = dependency_parsers.parse_file(
        'backend/uv.lock',
        b'[[package]]\nname = "fastapi"\nversion = "0.115.8"\n',
    )
    resolved, unresolved, _ = dependency_parsers.resolve_priorities([requirements, lock])
    assert [(item['name'], item['version'], item['basis']) for item in resolved] == [
        ('fastapi', '0.115.8', 'lockfile'),
    ]
    assert [item['name'] for item in unresolved] == ['other']


def test_static_setup_py_pyproject_pipfile_and_environment_yaml_are_parsed():
    setup = dependency_parsers.parse_file(
        'setup.py',
        b'from setuptools import setup\nsetup(install_requires=["safe-lib>=1", "fixed-lib==2.0.0"])\n',
    )
    pyproject = dependency_parsers.parse_file(
        'pyproject.toml',
        b'[project]\ndependencies = ["alpha==1.2.3", "beta~=2.0"]\n'
        b'[project.optional-dependencies]\ntest = ["gamma>=3"]\n',
    )
    pipfile = dependency_parsers.parse_file(
        'Pipfile', b'[packages]\nrequests = "==2.32.0"\nflask = ">=3"\n',
    )
    setup_cfg = dependency_parsers.parse_file(
        'setup.cfg',
        b'[options]\ninstall_requires =\n    alpha>=1\n'
        b'[options.extras_require]\ntest =\n    pytest==8.0.0\n',
    )
    environment = dependency_parsers.parse_file(
        'environment.yml',
        b'name: test\ndependencies:\n  - python=3.11\n  - numpy=1.24\n'
        b'  - pip:\n      - starlette>=0.30\n',
    )
    assert [(item['name'], item['version']) for item in setup['resolved']] == [
        ('fixed-lib', '2.0.0'),
    ]
    assert [item['name'] for item in setup['unresolved']] == ['safe-lib']
    assert [item['name'] for item in pyproject['resolved']] == ['alpha']
    assert {item['name'] for item in pyproject['unresolved']} == {'beta', 'gamma'}
    assert [item['name'] for item in pipfile['resolved']] == ['requests']
    assert {item['name'] for item in pipfile['unresolved']} == {'flask'}
    assert {item['name'] for item in setup_cfg['resolved']} == {'pytest'}
    assert {item['name'] for item in setup_cfg['unresolved']} == {'alpha'}
    assert [item['name'] for item in environment['resolved']] == ['numpy']
    assert environment['resolved'][0]['ecosystem'] == 'conda'
    assert [item['name'] for item in environment['unresolved']] == ['starlette']


def test_python_setup_recipe_is_never_executed_and_malformed_manifests_are_reported():
    setup = dependency_parsers.parse_file(
        'setup.py',
        b'from setuptools import setup\nsetup(install_requires=load_dependencies())\n',
    )
    malformed = dependency_parsers.parse_file('pyproject.toml', b'[project\nname = "bad"\n')
    assert setup['status'] == 'Completed with warnings'
    assert 'dynamic dependency declarations' in setup['warnings'][0]
    assert malformed['status'] == 'Failed'
    assert 'error' in malformed


def test_ecosystem_lockfiles_and_manifest_discovery():
    lock = dependency_parsers.parse_file(
        'app/package-lock.json',
        json.dumps({
            'name': 'demo',
            'lockfileVersion': 3,
            'packages': {
                '': {'name': 'demo', 'version': '1.0.0'},
                'node_modules/example': {'version': '2.4.0'},
            },
        }).encode(),
    )
    dotnet = dependency_parsers.parse_file(
        'backend/packages.lock.json',
        b'{"dependencies":{"net8.0":{"Example":{"type":"Direct","requested":"1.0.0","resolved":"1.0.1"}}}}',
    )
    assert dependency_parsers.is_dependency_file('backend/requirements-ai.txt')
    assert dependency_parsers.is_dependency_file('frontend/yarn.lock')
    assert dependency_parsers.is_dependency_file('backend/packages.lock.json')
    assert [(item['name'], item['version'], item['basis']) for item in lock['resolved']] == [
        ('example', '2.4.0', 'lockfile'),
    ]
    assert [(item['name'], item['version']) for item in dotnet['resolved']] == [
        ('Example', '1.0.1'),
    ]


def test_sbom_package_urls_resolve_to_supported_advisory_ecosystems():
    cyclone = dependency_parsers.parse_file(
        'build/bom.cdx.json',
        json.dumps({
            'bomFormat': 'CycloneDX',
            'components': [{
                'name': 'left-pad',
                'version': '1.2.3',
                'purl': 'pkg:npm/left-pad@1.2.3',
            }],
        }).encode(),
    )
    spdx = dependency_parsers.parse_file(
        'build/sbom.spdx.json',
        json.dumps({
            'spdxVersion': 'SPDX-2.3',
            'packages': [{
                'name': 'requests',
                'versionInfo': '2.31.0',
                'externalRefs': [{
                    'referenceType': 'purl',
                    'referenceLocator': 'pkg:pypi/requests@2.31.0',
                }],
            }],
        }).encode(),
    )
    resolved, unresolved, _ = dependency_parsers.resolve_priorities([cyclone, spdx])
    assert {(item['ecosystem'], item['name'], item['version'], item['basis']) for item in resolved} == {
        ('npm', 'left-pad', '1.2.3', 'lockfile'),
        ('pypi', 'requests', '2.31.0', 'lockfile'),
    }
    assert unresolved == []


def test_yarn_and_pnpm_lockfiles_preserve_scoped_package_names():
    yarn = dependency_parsers.parse_file(
        'frontend/yarn.lock',
        b'"@scope/ui@^2.0.0":\n  version "2.1.0"\n'
        b'lodash@^4.17.0:\n  version "4.17.21"\n',
    )
    pnpm = dependency_parsers.parse_file(
        'frontend/pnpm-lock.yaml',
        b'lockfileVersion: "9.0"\npackages:\n'
        b'  "@scope/ui@2.1.0":\n    resolution: {integrity: sha512-test}\n'
        b'  lodash@4.17.21:\n    resolution: {integrity: sha512-test}\n',
    )
    assert {(item['name'], item['version']) for item in yarn['resolved']} == {
        ('@scope/ui', '2.1.0'),
        ('lodash', '4.17.21'),
    }
    assert {(item['name'], item['version']) for item in pnpm['resolved']} == {
        ('@scope/ui', '2.1.0'),
        ('lodash', '4.17.21'),
    }


def test_duplicate_nested_requirement_names_resolve_case_insensitively():
    file_map = {
        'backend/requirements.txt': ('Backend/requirements.txt', '-r local.txt\n'),
        'backend/local.txt': ('backend/LOCAL.txt', 'demo==1.0.0\n'),
    }
    report = dependency_parsers.parse_file(
        'Backend/requirements.txt', b'-r local.txt\n', file_map,
    )
    assert report['resolved'][0]['name'] == 'demo'
    assert report['resolved'][0]['file'] == 'backend/LOCAL.txt'


def test_empty_package_json_and_utf8_bom_do_not_fail():
    empty_pkg = dependency_parsers.parse_file(
        'RSA Lab/package.json',
        b'{"name": "rsa-lab", "version": "1.0.0"}',
    )
    bom_pkg = dependency_parsers.parse_file(
        'RSA Lab/package.json',
        '\ufeff{"name": "rsa-lab", "dependencies": {"express": "^4.18.2", "lodash": "4.17.21"}}'.encode('utf-8'),
    )
    empty_lock = dependency_parsers.parse_file(
        'RSA Lab/package-lock.json',
        b'{"name": "rsa-lab", "lockfileVersion": 3, "packages": {"": {"name": "rsa-lab"}}}',
    )
    assert empty_pkg['status'] == 'Completed with warnings'
    assert empty_pkg['resolved'] == []
    assert empty_pkg['unresolved'] == []
    assert bom_pkg['status'] == 'Version unresolved'
    assert [(item['name'], item['version']) for item in bom_pkg['resolved']] == [('lodash', '4.17.21')]
    assert [(item['name'], item['constraint']) for item in bom_pkg['unresolved']] == [('express', '^4.18.2')]
    assert empty_lock['status'] == 'Completed with warnings'
    assert empty_lock['resolved'] == []


def test_root_lockfile_resolves_nested_monorepo_manifest():
    root_lock = dependency_parsers.parse_file(
        'RSA Lab/package-lock.json',
        json.dumps({
            'name': 'rsa-lab',
            'lockfileVersion': 3,
            'packages': {
                '': {'name': 'rsa-lab'},
                'node_modules/express': {'version': '4.18.3'},
            },
        }).encode(),
    )
    nested_manifest = dependency_parsers.parse_file(
        'RSA Lab/web/package.json',
        json.dumps({'dependencies': {'express': '^4.18.0', 'zod': '^3.22.0'}}).encode(),
    )
    resolved, unresolved, _ = dependency_parsers.resolve_priorities([nested_manifest, root_lock])
    assert [(item['name'], item['version'], item['basis']) for item in resolved] == [
        ('express', '4.18.3', 'lockfile'),
    ]
    assert [item['name'] for item in unresolved] == ['zod']
