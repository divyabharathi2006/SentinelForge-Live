import httpx
import pytest

from app import package_metadata, source_imports


def test_python_imports_classify_stdlib_local_optional_and_curated_packages():
    report = source_imports.analyze_files([
        ('src/__init__.py', ''),
        (
            'src/app.py',
            'import os\n'
            'import requests as http\n'
            'from . import helpers\n'
            'try:\n'
            '    import yaml\n'
            'except ImportError:\n'
            '    pass\n'
            'from importlib import import_module\n'
            'import_module("PIL.Image")\n',
        ),
        ('src/helpers.py', ''),
    ])
    imports = {(item['module'], item['kind']): item for item in report['imports']}
    assert ('os', 'standard_library') in imports
    assert ('src.helpers', 'local_project_module') in imports
    assert ('requests', 'third_party_package') in imports
    assert imports[('requests', 'third_party_package')]['candidates'] == ['requests']
    assert imports[('yaml', 'third_party_package')]['optional'] is True
    assert imports[('PIL.Image', 'third_party_package')]['candidates'] == ['pillow']
    assert imports[('PIL.Image', 'third_party_package')]['dynamic'] is True


def test_javascript_imports_distinguish_node_builtins_local_and_dynamic_packages():
    report = source_imports.analyze_files([
        (
            'web/src/main.ts',
            "import React from 'react';\n"
            "import { helper } from './helper';\n"
            "const fs = require('node:fs');\n"
            "import('lodash');\n",
        ),
    ])
    by_module = {item['module']: item for item in report['imports']}
    assert by_module['react']['candidates'] == ['react']
    assert by_module['./helper']['kind'] == 'local_project_module'
    assert by_module['node:fs']['kind'] == 'standard_library'
    assert by_module['lodash']['dynamic'] is True


def test_mixed_language_imports_are_extracted_without_execution():
    report = source_imports.analyze_files([
        ('src/Main.java', 'import java.util.List;\nimport org.example.Client;\n'),
        ('src/main.go', 'import (\n"fmt"\n"github.com/acme/client"\n)\n'),
        ('src/main.rs', 'use serde::Serialize;\n'),
        ('src/main.cpp', '#include <iostream>\n#include "local.hpp"\n'),
    ])
    assert report['scanned_files'] == 4
    assert any(item['module'] == 'java.util.List' and item['kind'] == 'standard_library' for item in report['imports'])
    assert any(item['module'] == 'org.example.Client' and item['kind'] == 'unresolved_import' for item in report['imports'])
    assert any(item['module'] == 'fmt' and item['kind'] == 'standard_library' for item in report['imports'])
    assert any(item['module'] == 'github.com/acme/client' for item in report['imports'])
    assert any(item['module'] == 'serde' and item['candidates'] == ['serde'] for item in report['imports'])
    assert any(item['module'] == 'iostream' and item['kind'] == 'standard_library' for item in report['imports'])
    assert any(item['module'] == 'local.hpp' and item['kind'] == 'local_project_module' for item in report['imports'])
    go_imports = [item for item in report['imports'] if item['ecosystem'] == 'gomod']
    inventory, _ = source_imports.build_package_inventory(
        go_imports,
        [{
            'name': 'github.com/acme/client',
            'ecosystem': 'gomod',
            'version': 'v1.2.3',
            'basis': 'lockfile',
            'file': 'go.sum',
        }],
        [],
    )
    go_package = next(
        item for item in inventory
        if item['ecosystem'] == 'gomod' and item['name'] == 'github.com/acme/client'
    )
    assert go_package['name'] == 'github.com/acme/client'
    assert go_package['version'] == 'v1.2.3'
    assert go_package['imported'] is True


def test_malformed_python_file_does_not_stop_other_imports_and_reports_unsupported_sources():
    report = source_imports.analyze_files([
        ('src/broken.py', 'import (\n'),
        ('src/valid.py', 'import requests\n'),
        ('src/site.html', '<p>not an import parser</p>'),
    ])
    assert report['scanned_files'] == 2
    assert report['unsupported_files'] == 1
    assert any('broken.py' in warning for warning in report['warnings'])
    assert any('no import parser' in warning for warning in report['warnings'])
    assert any(item['module'] == 'requests' for item in report['imports'])


def test_inventory_merges_lockfile_and_source_evidence_without_inventing_versions():
    imports = source_imports.analyze_files([
        ('app.py', 'import requests\nimport flask\n'),
    ])['imports']
    inventory, summary = source_imports.build_package_inventory(
        imports,
        [{
            'name': 'requests',
            'ecosystem': 'pypi',
            'version': '2.32.0',
            'basis': 'lockfile',
            'file': 'uv.lock',
            'constraint': '==2.32.0',
        }],
        [{
            'name': 'unused-lib',
            'ecosystem': 'pypi',
            'constraint': '>=1',
            'file': 'requirements.txt',
            'status': 'Version unresolved',
        }],
    )
    packages = {item['name']: item for item in inventory if item['ecosystem'] == 'pypi'}
    assert packages['requests']['version'] == '2.32.0'
    assert packages['requests']['version_evidence'] == 'Lockfile-resolved version'
    assert packages['flask']['classification'] == 'Imported but undeclared candidate'
    assert packages['unused-lib']['version'] is None
    assert packages['unused-lib']['classification'] == 'Declared; no direct import observed'
    assert summary['imported_but_undeclared'] == 1
    assert summary['declared_not_observed'] == 1


def test_large_inventory_reports_display_truncation():
    imports = [{
        'kind': 'third_party_package',
        'ecosystem': 'pypi',
        'language': 'Python',
        'module': f'module_{index}',
        'candidates': [f'package-{index}'],
        'mapping_confidence': 'direct',
        'dependency_type': 'runtime',
        'file': 'app.py',
        'line': index + 1,
        'alias': None,
    } for index in range(source_imports._MAX_INVENTORY_ITEMS + 1)]
    inventory, summary = source_imports.build_package_inventory(imports, [], [])
    assert len(inventory) == source_imports._MAX_INVENTORY_ITEMS
    assert summary['inventory_records'] == source_imports._MAX_INVENTORY_ITEMS + 1
    assert summary['inventory_displayed_records'] == source_imports._MAX_INVENTORY_ITEMS
    assert summary['inventory_truncated_records'] == 1


def test_registry_metadata_requires_consent_and_never_becomes_installed_version(monkeypatch):
    calls = []

    def fake_registry(client, name):
        calls.append(name)
        return {
            'name': name,
            'status': 'Metadata available',
            'latest_version': '99.0.0',
            'description': 'Public package summary',
        }

    monkeypatch.setitem(package_metadata._REGISTRIES, 'pypi', fake_registry)
    package = {
        'name': 'requests',
        'ecosystem': 'pypi',
        'kind': 'third_party_package',
        'mapping_confidence': 'curated',
        'version': None,
        'metadata': None,
    }
    inferred = {
        'name': 'unknown-root',
        'ecosystem': 'pypi',
        'kind': 'third_party_package',
        'mapping_confidence': 'inferred',
        'version': None,
        'metadata': None,
    }
    summary = package_metadata.enrich_packages([package, inferred], authorized=False)
    assert calls == []
    assert summary == {'lookups': 0, 'unavailable': 0, 'skipped': 2}
    assert package['metadata'] is None

    summary = package_metadata.enrich_packages([package, inferred], authorized=True)
    assert calls == ['requests']
    assert summary == {'lookups': 1, 'unavailable': 0, 'skipped': 0}
    assert package['metadata']['latest_version'] == '99.0.0'
    assert package['version'] is None
    assert inferred['metadata_status'] == 'Inferred identity; lookup skipped'


def test_registry_failure_is_reported_without_claiming_a_package_version(monkeypatch):
    def unavailable(client, name):
        raise httpx.ConnectError('offline')

    monkeypatch.setitem(package_metadata._REGISTRIES, 'pypi', unavailable)
    package = {
        'name': 'requests',
        'ecosystem': 'pypi',
        'kind': 'third_party_package',
        'mapping_confidence': 'curated',
        'version': None,
        'metadata': None,
    }
    summary = package_metadata.enrich_packages([package], authorized=True)
    assert summary == {'lookups': 1, 'unavailable': 1, 'skipped': 0}
    assert package['metadata_status'] == 'Registry unavailable'
    assert package['version'] is None


def test_registry_response_size_is_bounded():
    body = b'{"metadata":"' + b'x' * (package_metadata.MAX_RESPONSE_BYTES + 1) + b'"}'
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    with httpx.Client(transport=transport) as client:
        with pytest.raises(ValueError, match='exceeds the size limit'):
            package_metadata._json(client, 'https://pypi.org/pypi/example/json')


def test_embedded_package_discovery_finds_packages_without_manifest():
    embedded = source_imports.discover_embedded_dependencies([
        (
            'index.html',
            '<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.min.js"></script>\n'
            '<script src="https://cdnjs.cloudflare.com/ajax/libs/chart.js/4.4.1/chart.umd.min.js"></script>\n'
            '<script type="module">\n'
            'import dayjs from "dayjs";\n'
            'import { createApp } from "https://unpkg.com/vue@3.4.0/dist/vue.esm-browser.js";\n'
            '</script>\n',
        ),
        (
            'src/App.vue',
            '<template><div /></template>\n<script setup>\nimport axios from "axios";\n</script>\n',
        ),
        (
            'styles/site.css',
            '@import url("https://unpkg.com/normalize.css@8.0.1/normalize.css");\n',
        ),
        (
            'Dockerfile',
            'FROM python:3.12\nRUN pip install --no-cache-dir fastapi==0.115.0 uvicorn\nRUN npm install express@4.18.2\n',
        ),
    ])
    found = {(item['ecosystem'], item['module'], item.get('version')) for item in embedded['imports']}
    assert ('npm', 'bootstrap', '5.3.3') in found
    assert ('npm', 'chart.js', '4.4.1') in found
    assert ('npm', 'vue', '3.4.0') in found
    assert ('npm', 'dayjs', None) in found
    assert ('npm', 'axios', None) in found
    assert ('npm', 'normalize.css', '8.0.1') in found
    assert ('pypi', 'fastapi', '0.115.0') in found
    assert ('pypi', 'uvicorn', None) in found
    assert ('npm', 'express', '4.18.2') in found
    assert not any(item['module'].startswith(('http://', 'https://')) for item in embedded['imports'])

    inventory, summary = source_imports.build_package_inventory(embedded['imports'], [], [])
    by_name = {item['name']: item for item in inventory}
    assert by_name['bootstrap']['version'] == '5.3.3'
    assert 'CDN' in by_name['bootstrap']['version_evidence']
    assert by_name['fastapi']['version'] == '0.115.0'
    assert 'Dockerfile' in by_name['fastapi']['version_evidence']
    assert summary['unique_external_candidates'] >= 9
