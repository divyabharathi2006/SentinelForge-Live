"""Bounded, static source import discovery. Uploaded source is never executed."""
import ast
import re
import sys
from pathlib import PurePosixPath

from packaging.utils import canonicalize_name


_LANGUAGES = {
    '.py': ('Python', 'pypi'),
    '.pyw': ('Python', 'pypi'),
    '.js': ('JavaScript', 'npm'),
    '.jsx': ('JavaScript', 'npm'),
    '.mjs': ('JavaScript', 'npm'),
    '.cjs': ('JavaScript', 'npm'),
    '.ts': ('TypeScript', 'npm'),
    '.tsx': ('TypeScript', 'npm'),
    '.java': ('Java', 'maven'),
    '.kt': ('Kotlin', 'maven'),
    '.kts': ('Kotlin', 'maven'),
    '.c': ('C', 'conan'),
    '.h': ('C/C++', 'conan'),
    '.cc': ('C++', 'conan'),
    '.cpp': ('C++', 'conan'),
    '.hpp': ('C/C++', 'conan'),
    '.cs': ('.NET/C#', 'nuget'),
    '.php': ('PHP', 'composer'),
    '.go': ('Go', 'gomod'),
    '.rs': ('Rust', 'cargo'),
    '.rb': ('Ruby', 'rubygems'),
    '.dart': ('Dart', 'pub'),
    '.swift': ('Swift', 'swift'),
}
_PYTHON_STDLIB = set(sys.stdlib_module_names) | set(sys.builtin_module_names)
_PYTHON_PACKAGE_MAP = {
    'bs4': (('beautifulsoup4',), 'curated'),
    'cv2': (('opencv-python', 'opencv-python-headless'), 'ambiguous'),
    'crypto': (('pycryptodome', 'pycryptodomex'), 'ambiguous'),
    'dateutil': (('python-dateutil',), 'curated'),
    'django': (('django',), 'curated'),
    'dotenv': (('python-dotenv',), 'curated'),
    'fastapi': (('fastapi',), 'curated'),
    'flask': (('flask',), 'curated'),
    'fitz': (('pymupdf',), 'curated'),
    'jwt': (('pyjwt', 'python-jose'), 'ambiguous'),
    'multipart': (('python-multipart', 'multipart'), 'ambiguous'),
    'numpy': (('numpy',), 'curated'),
    'pandas': (('pandas',), 'curated'),
    'pil': (('pillow',), 'curated'),
    'psycopg2': (('psycopg2', 'psycopg2-binary'), 'ambiguous'),
    'requests': (('requests',), 'curated'),
    'serial': (('pyserial',), 'curated'),
    'sklearn': (('scikit-learn',), 'curated'),
    'sqlalchemy': (('sqlalchemy',), 'curated'),
    'telegram': (('python-telegram-bot',), 'curated'),
    'torch': (('torch',), 'curated'),
    'yaml': (('pyyaml',), 'curated'),
}
_NODE_BUILTINS = frozenset({
    'assert', 'assert/strict', 'async_hooks', 'buffer', 'child_process',
    'cluster', 'console', 'constants', 'crypto', 'dgram', 'diagnostics_channel',
    'dns', 'domain', 'events', 'fs', 'fs/promises', 'http', 'http2', 'https',
    'module', 'net', 'os', 'path', 'path/posix', 'path/win32', 'perf_hooks',
    'process', 'punycode', 'querystring', 'readline', 'readline/promises',
    'repl', 'stream', 'stream/promises', 'string_decoder', 'timers',
    'timers/promises', 'tls', 'trace_events', 'tty', 'url', 'util',
    'util/types', 'v8', 'vm', 'wasi', 'worker_threads', 'zlib',
})
_JAVA_PLATFORM_PREFIXES = (
    'java.', 'javax.', 'kotlin.', 'kotlinx.', 'android.', 'org.w3c.', 'org.xml.',
)
_CPP_STANDARD_HEADERS = frozenset({
    'algorithm', 'array', 'atomic', 'bitset', 'cassert', 'cctype', 'cerrno',
    'chrono', 'cmath', 'complex', 'cstdio', 'cstdlib', 'cstring', 'ctime',
    'deque', 'exception', 'filesystem', 'fstream', 'functional', 'future',
    'iomanip', 'iostream', 'iterator', 'limits', 'list', 'map', 'memory',
    'mutex', 'numeric', 'optional', 'queue', 'random', 'regex', 'set',
    'sstream', 'stdexcept', 'string', 'thread', 'tuple', 'type_traits',
    'unordered_map', 'unordered_set', 'utility', 'variant', 'vector',
})
_GO_STDLIB_ROOTS = frozenset({
    'archive', 'bufio', 'bytes', 'cmp', 'compress', 'container', 'context',
    'crypto', 'database', 'debug', 'embed', 'encoding', 'errors', 'expvar',
    'flag', 'fmt', 'go', 'hash', 'html', 'image', 'index', 'io', 'iter',
    'log', 'maps', 'math', 'mime', 'net', 'os', 'path', 'plugin', 'reflect',
    'regexp', 'runtime', 'slices', 'sort', 'strconv', 'strings', 'sync',
    'syscall', 'testing', 'text', 'time', 'unicode', 'unique', 'unsafe',
})
_RUBY_STDLIB = frozenset({
    'abbrev', 'base64', 'benchmark', 'bigdecimal', 'cgi', 'csv', 'date',
    'digest', 'fileutils', 'find', 'forwardable', 'json', 'logger', 'mathn',
    'net/http', 'open-uri', 'optparse', 'pathname', 'pp', 'psych', 'securerandom',
    'set', 'socket', 'stringio', 'tempfile', 'time', 'timeout', 'uri', 'yaml',
})
_C_BUILTINS = frozenset({
    'assert.h', 'ctype.h', 'errno.h', 'float.h', 'limits.h', 'locale.h',
    'math.h', 'setjmp.h', 'signal.h', 'stdarg.h', 'stdbool.h', 'stddef.h',
    'stdint.h', 'stdio.h', 'stdlib.h', 'string.h', 'time.h', 'wchar.h',
    'wctype.h', 'stdio', 'stdlib', 'string', 'math', 'stdint', 'stddef',
})
_MAX_IMPORTS = 10000
_MAX_REFERENCES = 100
_MAX_INVENTORY_ITEMS = 2000


def _normalized_path(path):
    return str(path or '').replace('\\', '/').strip('/')


def _language_for(path):
    return _LANGUAGES.get(PurePosixPath(_normalized_path(path)).suffix.lower())


def _development_path(path):
    parts = {part.lower() for part in PurePosixPath(_normalized_path(path)).parts}
    return bool(parts & {
        'benchmarks', 'dev', 'docs', 'examples', 'fixtures', 'test', 'tests',
    })


def _local_modules(files):
    modules = set()
    for path in files:
        normalized = _normalized_path(path)
        if PurePosixPath(normalized).suffix.lower() not in ('.py', '.pyw'):
            continue
        parts = list(PurePosixPath(normalized).with_suffix('').parts)
        if parts and parts[-1] == '__init__':
            parts.pop()
        for index in range(1, len(parts) + 1):
            modules.add('.'.join(parts[:index]).lower())
        if parts:
            modules.add(parts[-1].lower())
    return modules


def _python_package_context(path):
    parts = list(PurePosixPath(_normalized_path(path)).with_suffix('').parts)
    if parts and parts[-1] == '__init__':
        return parts
    return parts[:-1]


def _relative_import_name(path, level, module):
    package = _python_package_context(path)
    keep = max(0, len(package) - max(level - 1, 0))
    prefix = package[:keep]
    if module:
        prefix.extend(module.split('.'))
    return '.'.join(prefix)


def _import_record(path, language, ecosystem, module, line, local_modules,
                   alias=None, optional=False, conditional=False, dynamic=False,
                   forced_local=False):
    normalized_module = str(module or '').strip()
    root = normalized_module.split('.', 1)[0].lower()
    kind = 'third_party_package'
    candidates = []
    confidence = 'inferred'

    if forced_local or normalized_module.lower() in local_modules or root in local_modules:
        kind = 'local_project_module'
        confidence = 'not_applicable'
    elif language == 'Python' and root in _PYTHON_STDLIB:
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language in ('JavaScript', 'TypeScript', 'Vue', 'Svelte') and (
        normalized_module.startswith('node:') or root in _NODE_BUILTINS
    ):
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language in ('Java', 'Kotlin') and normalized_module.startswith(_JAVA_PLATFORM_PREFIXES):
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language in ('C/C++', 'C++') and (
        normalized_module.lower() in _CPP_STANDARD_HEADERS
        or normalized_module.lower() in _C_BUILTINS
    ):
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language == 'C' and normalized_module.lower() in _C_BUILTINS:
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language == 'Go' and root in _GO_STDLIB_ROOTS and '.' not in normalized_module.split('/', 1)[0]:
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language == 'Rust' and root in ('std', 'core', 'alloc', 'proc_macro'):
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language == 'Dart' and normalized_module.startswith('dart:'):
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language == 'Swift' and root in ('swift', 'foundation', 'corefoundation', 'uikit', 'appkit', 'swiftui'):
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language == 'Ruby' and normalized_module.lower() in _RUBY_STDLIB:
        kind = 'standard_library'
        confidence = 'not_applicable'
    elif language == '.NET/C#' and (
        normalized_module == 'System'
        or normalized_module.startswith('System.')
        or normalized_module in ('Microsoft.CSharp', 'Microsoft.VisualBasic')
    ):
        kind = 'standard_library'
        confidence = 'not_applicable'

    if kind == 'third_party_package':
        if language == 'Python':
            mapped = _PYTHON_PACKAGE_MAP.get(root)
            if mapped:
                candidates = list(mapped[0])
                confidence = mapped[1]
                if confidence == 'ambiguous':
                    kind = 'ambiguous_distribution_mapping'
            elif root:
                candidates = [root.replace('_', '-')]
        elif language in ('JavaScript', 'TypeScript', 'Vue', 'Svelte'):
            if normalized_module.startswith(('.', '/', '#')):
                kind = 'local_project_module'
                confidence = 'not_applicable'
            else:
                module_parts = normalized_module.split('/')
                package = '/'.join(module_parts[:2]) if module_parts[0].startswith('@') and len(module_parts) > 1 else module_parts[0]
                candidates = [package] if package else []
                confidence = 'direct'
        elif language == 'Dart':
            if normalized_module.startswith(('dart:', './', '../')):
                kind = 'standard_library' if normalized_module.startswith('dart:') else 'local_project_module'
                confidence = 'not_applicable'
            elif normalized_module.startswith('package:'):
                candidates = [normalized_module[8:].split('/', 1)[0]]
                confidence = 'direct'
        elif language == 'Go':
            candidates = [normalized_module]
        elif language == 'Rust':
            candidates = [root] if root else []
            confidence = 'direct'
        elif language == 'Ruby':
            candidates = [normalized_module]
            confidence = 'direct'
        elif language == 'PHP':
            candidates = []
        elif language in ('Java', 'Kotlin', '.NET/C#', 'Swift'):
            candidates = []

    if kind == 'third_party_package' and not candidates:
        kind = 'unresolved_import'
        confidence = 'unresolved'

    if kind in ('third_party_package', 'ambiguous_distribution_mapping'):
        dependency_type = 'dynamic' if dynamic else 'optional' if optional else 'development' if _development_path(path) else 'runtime'
    else:
        dependency_type = 'dynamic' if dynamic else 'optional' if optional else 'runtime'
    return {
        'module': normalized_module,
        'alias': alias,
        'language': language,
        'ecosystem': ecosystem,
        'kind': kind,
        'dependency_type': dependency_type,
        'optional': bool(optional),
        'conditional': bool(conditional or optional),
        'dynamic': bool(dynamic),
        'candidates': candidates,
        'mapping_confidence': confidence,
        'file': _normalized_path(path),
        'line': max(1, int(line or 1)),
    }


def _name_is(node, name):
    if isinstance(node, ast.Name):
        return node.id == name
    if isinstance(node, ast.Attribute):
        return _name_is(node.value, name) and node.attr == name.rsplit('.', 1)[-1]
    return False


class _PythonImports(ast.NodeVisitor):
    def __init__(self, path, local_modules):
        self.path = path
        self.local_modules = local_modules
        self.records = []
        self.optional_depth = 0
        self.conditional_depth = 0
        self.importlib_names = {'importlib'}
        self.import_module_names = {'import_module'}

    def _add(self, module, line, alias=None, dynamic=False, forced_local=False):
        if not module or not isinstance(module, str):
            return
        self.records.append(_import_record(
            self.path, 'Python', 'pypi', module, line, self.local_modules,
            alias=alias, optional=self.optional_depth > 0,
            conditional=self.conditional_depth > 0, dynamic=dynamic,
            forced_local=forced_local,
        ))

    def visit_Import(self, node):
        for alias in node.names:
            self._add(alias.name, node.lineno, alias.asname)
            if alias.name == 'importlib':
                self.importlib_names.add(alias.asname or 'importlib')

    def visit_ImportFrom(self, node):
        if node.module == 'importlib':
            self.import_module_names.update(
                alias.asname or alias.name for alias in node.names
                if alias.name == 'import_module'
            )
        if node.level:
            base = _relative_import_name(self.path, node.level, node.module)
            if node.module:
                self._add(base, node.lineno, forced_local=True)
            else:
                for alias in node.names:
                    self._add('.'.join(filter(None, (base, alias.name))), node.lineno,
                              alias.asname, forced_local=True)
            return
        if node.module:
            self._add(node.module, node.lineno)
        else:
            for alias in node.names:
                self._add(alias.name, node.lineno, alias.asname)

    def visit_Try(self, node):
        catches_import_error = any(
            isinstance(handler.type, ast.Name)
            and handler.type.id in ('ImportError', 'ModuleNotFoundError')
            or isinstance(handler.type, ast.Tuple)
            and any(isinstance(item, ast.Name) and item.id in ('ImportError', 'ModuleNotFoundError')
                    for item in handler.type.elts)
            for handler in node.handlers
        )
        if catches_import_error:
            self.optional_depth += 1
            self.conditional_depth += 1
        for statement in node.body:
            self.visit(statement)
        if catches_import_error:
            self.optional_depth -= 1
            self.conditional_depth -= 1
        for section in (*node.handlers, *node.orelse, *node.finalbody):
            self.visit(section)

    def visit_If(self, node):
        is_type_checking = (
            isinstance(node.test, ast.Name) and node.test.id == 'TYPE_CHECKING'
            or isinstance(node.test, ast.Attribute) and node.test.attr == 'TYPE_CHECKING'
        )
        if is_type_checking:
            self.optional_depth += 1
        self.conditional_depth += 1
        for statement in node.body:
            self.visit(statement)
        for statement in node.orelse:
            self.visit(statement)
        self.conditional_depth -= 1
        if is_type_checking:
            self.optional_depth -= 1

    def visit_Call(self, node):
        function = node.func
        is_dynamic = (
            isinstance(function, ast.Name)
            and (function.id == '__import__' or function.id in self.import_module_names)
        ) or (
            isinstance(function, ast.Attribute)
            and function.attr == 'import_module'
            and isinstance(function.value, ast.Name)
            and function.value.id in self.importlib_names
        )
        if is_dynamic and node.args:
            try:
                module = ast.literal_eval(node.args[0])
            except (ValueError, TypeError):
                module = None
            if isinstance(module, str):
                self._add(module, node.lineno, dynamic=True)
        self.generic_visit(node)


def _python_imports(path, text, local_modules):
    try:
        tree = ast.parse(text, filename=path)
    except SyntaxError as error:
        line = error.lineno or 1
        return [], [f'{_normalized_path(path)}:{line}: Python source could not be parsed; other files were still scanned.']
    visitor = _PythonImports(path, local_modules)
    visitor.visit(tree)
    return visitor.records, []


def _javascript_imports(path, text, local_modules, language, ecosystem):
    records = []
    warnings = []
    patterns = (
        (re.compile(r"""\bimport\s+(?!\s*\()(?:(?:[^'";\n]*?\s+from\s*)?)['"]([^'"\n]+)['"]"""), False),
        (re.compile(r"""\bexport\s+(?:[^'";\n]*?\s+from\s*)['"]([^'"\n]+)['"]"""), False),
        (re.compile(r"""\brequire\s*\(\s*['"]([^'"\n]+)['"]\s*\)"""), False),
        (re.compile(r"""\bimport\s*\(\s*['"]([^'"\n]+)['"]\s*\)"""), True),
    )
    for pattern, dynamic in patterns:
        for match in pattern.finditer(text):
            specifier = match.group(1).strip()
            line = text.count('\n', 0, match.start()) + 1
            records.append(_import_record(
                path, language, ecosystem, specifier, line, local_modules,
                dynamic=dynamic,
            ))
    unique = {}
    for record in records:
        key = (record['module'], record['line'], record['dynamic'])
        unique[key] = record
    return list(unique.values()), warnings


def _java_imports(path, text, local_modules, language, ecosystem):
    pattern = re.compile(r'(?m)^\s*import\s+(?:static\s+)?([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*(?:\.\*)?)\s*;?')
    records = []
    for match in pattern.finditer(text):
        module = match.group(1).removesuffix('.*')
        records.append(_import_record(
            path, language, ecosystem, module,
            text.count('\n', 0, match.start()) + 1, local_modules,
        ))
    return records, []


def _native_imports(path, text, local_modules, language, ecosystem):
    records = []
    pattern = re.compile(r'(?m)^\s*#\s*include\s*[<"]([^>"]+)[>"]')
    for match in pattern.finditer(text):
        header = match.group(1).strip()
        is_quoted = '"' in match.group(0)
        records.append(_import_record(
            path, language, ecosystem, header,
            text.count('\n', 0, match.start()) + 1, local_modules,
            forced_local=is_quoted,
        ))
    return records, []


def _csharp_imports(path, text, local_modules):
    records = []
    pattern = re.compile(r'(?m)^\s*using\s+(?:static\s+)?([A-Za-z_][\w.]*)\s*;')
    for match in pattern.finditer(text):
        records.append(_import_record(
            path, '.NET/C#', 'nuget', match.group(1),
            text.count('\n', 0, match.start()) + 1, local_modules,
        ))
    return records, []


def _php_imports(path, text, local_modules):
    records = []
    patterns = (
        re.compile(r'(?m)^\s*use\s+(?:function\s+|const\s+)?([A-Za-z_\\][\w\\]*)'),
        re.compile(r"""\b(?:require|require_once|include|include_once)\s*(?:\(\s*)?['"]([^'"]+)['"]"""),
    )
    for match in patterns[0].finditer(text):
        module = match.group(1).strip('\\')
        records.append(_import_record(
            path, 'PHP', 'composer', module,
            text.count('\n', 0, match.start()) + 1, local_modules,
        ))
    for match in patterns[1].finditer(text):
        target = match.group(1)
        local = target.startswith(('.', '/', '__DIR__', '__FILE__'))
        records.append(_import_record(
            path, 'PHP', 'composer', target,
            text.count('\n', 0, match.start()) + 1, local_modules,
            forced_local=local,
        ))
    return records, []


def _go_imports(path, text, local_modules):
    records = []
    pattern = re.compile(r'(?ms)\bimport\s*(?:\((.*?)\)|"([^"]+)")')
    for block in pattern.finditer(text):
        values = [block.group(2)] if block.group(2) else re.findall(
            r"""(?m)(?:[A-Za-z_]\w*\s+)?["']([^"']+)["']""",
            block.group(1) or '',
        )
        for module in values:
            records.append(_import_record(
                path, 'Go', 'gomod', module,
                text.count('\n', 0, block.start()) + 1, local_modules,
            ))
    return records, []


def _rust_imports(path, text, local_modules):
    records = []
    pattern = re.compile(r'(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?(?:use|extern\s+crate)\s+([A-Za-z_][\w]*)')
    for match in pattern.finditer(text):
        records.append(_import_record(
            path, 'Rust', 'cargo', match.group(1),
            text.count('\n', 0, match.start()) + 1, local_modules,
        ))
    return records, []


def _ruby_imports(path, text, local_modules):
    records = []
    pattern = re.compile(r"""\brequire(_relative)?\s*(?:\(\s*)?['"]([^'"]+)['"]""")
    for match in pattern.finditer(text):
        module = match.group(2)
        records.append(_import_record(
            path, 'Ruby', 'rubygems', module,
            text.count('\n', 0, match.start()) + 1, local_modules,
            forced_local=bool(match.group(1)) or module.startswith(('.', '/')),
        ))
    return records, []


def _dart_imports(path, text, local_modules):
    records = []
    pattern = re.compile(r"""(?m)^\s*(?:import|export|part)\s+['"]([^'"]+)['"]""")
    for match in pattern.finditer(text):
        specifier = match.group(1)
        records.append(_import_record(
            path, 'Dart', 'pub', specifier,
            text.count('\n', 0, match.start()) + 1, local_modules,
        ))
    return records, []


def _swift_imports(path, text, local_modules):
    records = []
    pattern = re.compile(r'(?m)^\s*(?:@testable\s+)?import\s+(?:(?:class|struct|enum|protocol|typealias|var|func)\s+)?([A-Za-z_]\w*)')
    for match in pattern.finditer(text):
        records.append(_import_record(
            path, 'Swift', 'swift', match.group(1),
            text.count('\n', 0, match.start()) + 1, local_modules,
        ))
    return records, []


def analyze_files(files):
    source_files = list(files)
    normalized_files = [
        (_normalized_path(path), raw)
        for path, raw in source_files
        if _language_for(path)
    ]
    local_modules = _local_modules(path for path, _ in normalized_files)
    records = []
    warnings = []
    scanned_files = 0
    unsupported_files = len(source_files) - len(normalized_files)
    if unsupported_files:
        warnings.append(
            f'{unsupported_files} source file(s) have no import parser in this build; other supported files were still scanned.'
        )
    for path, raw in normalized_files:
        if isinstance(raw, bytes):
            if b'\x00' in raw:
                warnings.append(f'{path}: binary-looking source was skipped.')
                continue
            text = raw.decode('utf-8-sig', 'replace')
        else:
            text = str(raw).lstrip('\ufeff')
        language_info = _language_for(path)
        if not language_info:
            continue
        language, ecosystem = language_info
        scanned_files += 1
        if language == 'Python':
            file_records, file_warnings = _python_imports(path, text, local_modules)
        elif language in ('JavaScript', 'TypeScript', 'Vue', 'Svelte'):
            file_records, file_warnings = _javascript_imports(path, text, local_modules, language, ecosystem)
        elif language in ('Java', 'Kotlin'):
            file_records, file_warnings = _java_imports(path, text, local_modules, language, ecosystem)
        elif language in ('C', 'C++', 'C/C++'):
            file_records, file_warnings = _native_imports(path, text, local_modules, language, ecosystem)
        elif language == '.NET/C#':
            file_records, file_warnings = _csharp_imports(path, text, local_modules)
        elif language == 'PHP':
            file_records, file_warnings = _php_imports(path, text, local_modules)
        elif language == 'Go':
            file_records, file_warnings = _go_imports(path, text, local_modules)
        elif language == 'Rust':
            file_records, file_warnings = _rust_imports(path, text, local_modules)
        elif language == 'Ruby':
            file_records, file_warnings = _ruby_imports(path, text, local_modules)
        elif language == 'Dart':
            file_records, file_warnings = _dart_imports(path, text, local_modules)
        else:
            file_records, file_warnings = _swift_imports(path, text, local_modules)
        records.extend(file_records)
        warnings.extend(file_warnings)
        if len(records) >= _MAX_IMPORTS:
            records = records[:_MAX_IMPORTS]
            warnings.append(f'Import discovery reached the {_MAX_IMPORTS} record limit.')
            break
    return {
        'scanned_files': scanned_files,
        'unsupported_files': unsupported_files,
        'imports': records,
        'warnings': warnings,
        'truncated': any('record limit' in warning for warning in warnings),
    }


_CDN_PATTERNS = (
    # jsDelivr npm: https://cdn.jsdelivr.net/npm/@scope/pkg@1.2.3/dist/...
    (re.compile(r'cdn\.jsdelivr\.net/npm/((?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+)(?:@([0-9][0-9A-Za-z.+-]*))?', re.I), 'npm', 'jsDelivr CDN'),
    # unpkg: https://unpkg.com/@scope/pkg@1.2.3/...
    (re.compile(r'unpkg\.com/((?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+)(?:@([0-9][0-9A-Za-z.+-]*))?', re.I), 'npm', 'unpkg CDN'),
    # esm.sh: https://esm.sh/@scope/pkg@1.2.3
    (re.compile(r'esm\.sh/((?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+)(?:@([0-9][0-9A-Za-z.+-]*))?', re.I), 'npm', 'esm.sh CDN'),
    # cdnjs: https://cdnjs.cloudflare.com/ajax/libs/chart.js/4.4.0/...
    (re.compile(r'cdnjs\.cloudflare\.com/ajax/libs/([a-z0-9_.-]+)/([0-9][0-9A-Za-z.+-]*)', re.I), 'npm', 'cdnjs CDN'),
    # Google Hosted Libraries: https://ajax.googleapis.com/ajax/libs/jquery/3.7.1/...
    (re.compile(r'ajax\.googleapis\.com/ajax/libs/([a-z0-9_.-]+)/([0-9][0-9A-Za-z.+-]*)', re.I), 'npm', 'Google CDN'),
    # jQuery CDN: https://code.jquery.com/jquery-3.7.1.min.js
    (re.compile(r'code\.jquery\.com/(jquery)-([0-9][0-9A-Za-z.-]*?)(?:\.slim)?(?:\.min)?\.js', re.I), 'npm', 'jQuery CDN'),
)
_SCRIPT_BLOCK_RE = re.compile(r'(?is)<script\b([^>]*)>(.*?)</script>')
_ATTR_SRC_RE = re.compile(r'''(?is)\b(?:src|href)\s*=\s*["']([^"']+)["']''')
_CSS_IMPORT_RE = re.compile(r'''(?is)@import\s+(?:url\(\s*)?["']?([^"');\s]+)''')
_PIP_INSTALL_RE = re.compile(r'(?m)\b(?:python[0-9.]*\s+-m\s+)?pip[0-9.]*\s+install\s+([^\n;&|]+)')
_NODE_INSTALL_RE = re.compile(r'(?m)\b(?:npm\s+(?:install|i|add)|yarn\s+add|pnpm\s+add)\s+([^\n;&|]+)')
_PACKAGE_SKIP_TOKENS = frozenset({
    'upgrade', 'install', 'dev', 'save', 'global', 'quiet', 'no-cache-dir',
    'no-deps', 'force-reinstall', 'editable', 'requirement', 'constraint',
    'index-url', 'extra-index-url', 'find-links', 'trusted-host', 'production',
    'only', 'omit', 'legacy-peer-deps', 'exact', 'frozen-lockfile',
})


def _extract_cdn_refs(path, text):
    records = []
    seen = set()
    for pattern, ecosystem, source_label in _CDN_PATTERNS:
        for match in pattern.finditer(text):
            pkg = match.group(1).strip().rstrip('/')
            version = match.group(2).strip() if match.lastindex and match.lastindex >= 2 and match.group(2) else None
            if not pkg or pkg.startswith('.'):
                continue
            line = text.count('\n', 0, match.start()) + 1
            key = (ecosystem, pkg.lower(), version or '', line)
            if key in seen:
                continue
            seen.add(key)
            records.append({
                'module': pkg,
                'alias': None,
                'language': source_label,
                'ecosystem': ecosystem,
                'kind': 'third_party_package',
                'dependency_type': 'runtime',
                'optional': False,
                'conditional': False,
                'dynamic': False,
                'candidates': [pkg],
                'mapping_confidence': 'inferred',
                'file': _normalized_path(path),
                'line': line,
                'version': version,
                'version_evidence': f'{source_label} URL reference (installation not confirmed)' if version else f'{source_label} URL reference (version unspecified)',
            })
    return records


def _extract_install_command_refs(path, text, source_label):
    records = []
    seen = set()
    # Join backslash-continued lines for Dockerfile/shell RUN blocks
    joined = re.sub(r'\\\r?\n', ' ', text)
    for match in _PIP_INSTALL_RE.finditer(joined):
        args_str = match.group(1).split('#', 1)[0]
        line = joined.count('\n', 0, match.start()) + 1
        tokens = args_str.split()
        skip_next = False
        for token in tokens:
            if skip_next:
                skip_next = False
                continue
            if token in ('-r', '--requirement', '-c', '--constraint', '-i', '--index-url', '--extra-index-url', '-f', '--find-links', '--trusted-host', '-e', '--editable'):
                skip_next = True
                continue
            if token.startswith('-') or token.startswith(('http://', 'https://', 'git+', './', '../', '/', '$')):
                continue
            cleaned = token.strip('"\',')
            if not cleaned:
                continue
            pin = re.fullmatch(r'([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?(?:==([0-9][0-9A-Za-z.+_-]*))?', cleaned)
            if not pin:
                continue
            pkg = canonicalize_name(pin.group(1))
            if pkg in _PACKAGE_SKIP_TOKENS:
                continue
            version = pin.group(2)
            key = ('pypi', pkg, version or '', line)
            if key in seen:
                continue
            seen.add(key)
            records.append({
                'module': pkg,
                'alias': None,
                'language': source_label,
                'ecosystem': 'pypi',
                'kind': 'third_party_package',
                'dependency_type': 'runtime',
                'optional': False,
                'conditional': False,
                'dynamic': False,
                'candidates': [pkg],
                'mapping_confidence': 'inferred',
                'file': _normalized_path(path),
                'line': line,
                'version': version,
                'version_evidence': f'{source_label} install command (pinned; installation not confirmed)' if version else f'{source_label} install command (version unspecified)',
            })
    for match in _NODE_INSTALL_RE.finditer(joined):
        args_str = match.group(1).split('#', 1)[0]
        line = joined.count('\n', 0, match.start()) + 1
        for token in args_str.split():
            if token.startswith('-') or token.startswith(('http://', 'https://', 'git+', './', '../', '/', '$')):
                continue
            cleaned = token.strip('"\',')
            if not cleaned:
                continue
            pin = re.fullmatch(r'((?:@[a-z0-9_.-]+/)?[a-z0-9][a-z0-9._-]*)(?:@([0-9][0-9A-Za-z.+-]*))?', cleaned, re.I)
            if not pin:
                continue
            pkg = pin.group(1)
            if pkg.lower() in _PACKAGE_SKIP_TOKENS:
                continue
            version = pin.group(2)
            key = ('npm', pkg.lower(), version or '', line)
            if key in seen:
                continue
            seen.add(key)
            records.append({
                'module': pkg,
                'alias': None,
                'language': source_label,
                'ecosystem': 'npm',
                'kind': 'third_party_package',
                'dependency_type': 'runtime',
                'optional': False,
                'conditional': False,
                'dynamic': False,
                'candidates': [pkg],
                'mapping_confidence': 'inferred',
                'file': _normalized_path(path),
                'line': line,
                'version': version,
                'version_evidence': f'{source_label} install command (pinned; installation not confirmed)' if version else f'{source_label} install command (version unspecified)',
            })
    return records


def discover_embedded_dependencies(entries):
    """Discover package references from HTML, Vue, Svelte, CSS, Dockerfiles, and shell scripts.

    Runs statically without executing any uploaded code. Keeps `analyze_files`
    backwards-compatible while extending full-folder discovery when manifests are absent.
    """
    records = []
    warnings = []
    scanned_files = 0
    for path, raw in entries:
        normalized = _normalized_path(path)
        name = PurePosixPath(normalized).name.lower()
        suffix = PurePosixPath(normalized).suffix.lower()
        is_html = suffix in ('.html', '.htm')
        is_sfc = suffix in ('.vue', '.svelte')
        is_css = suffix == '.css'
        is_docker = name in ('dockerfile', 'containerfile') or name.startswith(('dockerfile.', 'containerfile.'))
        is_shell = suffix == '.sh'
        if not (is_html or is_sfc or is_css or is_docker or is_shell):
            continue
        if isinstance(raw, bytes):
            if b'\x00' in raw:
                continue
            text = raw.decode('utf-8-sig', 'replace')
        else:
            text = str(raw).lstrip('\ufeff')
        scanned_files += 1
        if is_html or is_sfc:
            # CDN links across <script src="..."> and <link href="...">
            records.extend(_extract_cdn_refs(normalized, text))
            # Inline <script> blocks for ES imports / require()
            for block in _SCRIPT_BLOCK_RE.finditer(text):
                body = block.group(2) or ''
                if not body.strip():
                    continue
                base_line = text.count('\n', 0, block.start(2))
                js_recs, _ = _javascript_imports(
                    normalized, body, set(),
                    'Vue' if suffix == '.vue' else 'Svelte' if suffix == '.svelte' else 'JavaScript',
                    'npm',
                )
                for rec in js_recs:
                    if rec['module'].lower().startswith(('http://', 'https://')):
                        continue
                    rec['line'] = base_line + rec['line']
                    records.append(rec)
        if is_css:
            for match in _CSS_IMPORT_RE.finditer(text):
                target = match.group(1).strip()
                records.extend(_extract_cdn_refs(normalized, target))
        if is_docker:
            records.extend(_extract_install_command_refs(normalized, text, 'Dockerfile'))
        if is_shell:
            records.extend(_extract_install_command_refs(normalized, text, 'Shell script'))
        if len(records) >= _MAX_IMPORTS:
            records = records[:_MAX_IMPORTS]
            warnings.append('Embedded dependency discovery reached its record limit.')
            break
    return {
        'scanned_files': scanned_files,
        'imports': records,
        'warnings': warnings,
    }


def _package_key(ecosystem, name):
    normalized = str(name or '').strip()
    if ecosystem == 'pypi':
        return ecosystem, canonicalize_name(normalized)
    return ecosystem, normalized.lower()


def build_package_inventory(imports, resolved, unresolved):
    packages = {}
    module_rows = {}

    def ensure_package(ecosystem, name, confidence='manifest'):
        key = _package_key(ecosystem, name)
        if key not in packages:
            packages[key] = {
                'name': name,
                'ecosystem': ecosystem,
                'kind': 'third_party_package',
                'mapping_confidence': confidence,
                'imported_modules': [],
                'source_references': [],
                'declared': False,
                'imported': False,
                'version': None,
                'version_evidence': 'Unknown',
                'category': 'Unknown',
                'declarations': [],
                'metadata': None,
                'metadata_status': 'Not requested (privacy-safe default)',
            }
        elif confidence == 'manifest':
            packages[key]['mapping_confidence'] = 'manifest'
        return packages[key]

    for item in imports:
        kind = item['kind']
        if kind in ('standard_library', 'local_project_module', 'unresolved_import'):
            key = (kind, item['language'], item['module'].lower())
            entry = module_rows.setdefault(key, {
                'name': item['module'],
                'ecosystem': item['ecosystem'],
                'language': item['language'],
                'kind': kind,
                'mapping_confidence': 'not_applicable',
                'imported_modules': [],
                'source_references': [],
                'declared': False,
                'imported': True,
                'version': None,
                'version_evidence': 'Not applicable',
                'category': item['dependency_type'],
                'declarations': [],
                'metadata': None,
                'metadata_status': 'Not applicable',
            })
            entry['imported_modules'].append(item['module'])
            entry['source_references'].append({
                'file': item['file'], 'line': item['line'], 'alias': item['alias'],
                'dependency_type': item['dependency_type'],
            })
            continue

        candidates = item.get('candidates') or []
        mapping_confidence = item['mapping_confidence']
        if item['ecosystem'] == 'gomod' and candidates:
            declared_modules = [
                declaration for declaration in (*resolved, *unresolved)
                if declaration.get('ecosystem') == 'gomod'
                and (
                    item['module'] == declaration.get('name')
                    or item['module'].startswith(str(declaration.get('name') or '') + '/')
                )
            ]
            if declared_modules:
                longest = max(declared_modules, key=lambda declaration: len(declaration['name']))
                candidates = [longest['name']]
                mapping_confidence = 'manifest'
            else:
                candidates = []
                kind = 'unresolved_import'
        if not candidates:
            key = (item['ecosystem'], item['module'].lower())
            entry = ensure_package(item['ecosystem'], item['module'], 'unresolved')
            entry['kind'] = 'unresolved_import'
            entry['imported'] = True
            entry['imported_modules'].append(item['module'])
            entry['source_references'].append({
                'file': item['file'], 'line': item['line'], 'alias': item['alias'],
                'dependency_type': item['dependency_type'],
            })
            continue
        for candidate in candidates:
            entry = ensure_package(item['ecosystem'], candidate, mapping_confidence)
            if item['kind'] == 'ambiguous_distribution_mapping':
                entry['kind'] = 'ambiguous_distribution_mapping'
            entry['imported'] = True
            if item['module'] not in entry['imported_modules']:
                entry['imported_modules'].append(item['module'])
            reference = {
                'file': item['file'], 'line': item['line'], 'alias': item['alias'],
                'dependency_type': item['dependency_type'],
            }
            if reference not in entry['source_references'] and len(entry['source_references']) < _MAX_REFERENCES:
                entry['source_references'].append(reference)
            if item.get('version') and not entry.get('version'):
                entry['version'] = item['version']
                entry['version_evidence'] = item.get('version_evidence') or 'Reference version (installation not confirmed)'
            if item['dependency_type'] == 'optional':
                entry['category'] = 'Optional dependency'
            elif item['dependency_type'] == 'development' and entry['category'] == 'Unknown':
                entry['category'] = 'Development dependency'
            elif entry['category'] == 'Unknown':
                entry['category'] = 'Runtime dependency'

    for declaration in resolved:
        entry = ensure_package(declaration['ecosystem'], declaration['name'])
        entry['declared'] = True
        entry['version'] = declaration.get('version')
        entry['version_evidence'] = (
            'Lockfile-resolved version' if declaration.get('basis') == 'lockfile'
            else 'Exact declared version; installation not confirmed'
        )
        entry['declarations'].append({
            'file': declaration.get('file'),
            'constraint': declaration.get('constraint'),
            'basis': declaration.get('basis'),
        })
    for declaration in unresolved:
        entry = ensure_package(declaration['ecosystem'], declaration['name'])
        entry['declared'] = True
        entry['version_evidence'] = 'Unknown version'
        entry['declarations'].append({
            'file': declaration.get('file'),
            'constraint': declaration.get('constraint'),
            'basis': declaration.get('basis'),
            'status': declaration.get('status', 'Version unresolved'),
        })

    inventory = list(packages.values()) + list(module_rows.values())
    for entry in inventory:
        entry['imported_modules'] = sorted(set(entry['imported_modules']))
        if entry['declared'] and entry['imported']:
            entry['classification'] = 'Declared and imported'
        elif entry['declared']:
            entry['classification'] = 'Declared; no direct import observed'
        elif entry['imported'] and entry['kind'] not in ('standard_library', 'local_project_module'):
            entry['classification'] = 'Imported but undeclared candidate'
        else:
            entry['classification'] = entry['kind'].replace('_', ' ').title()
    inventory.sort(key=lambda item: (
        item['kind'], item['ecosystem'] or '', item['name'].lower(),
    ))
    summary = {
        'inventory_records': len(inventory),
        'inventory_displayed_records': min(len(inventory), _MAX_INVENTORY_ITEMS),
        'inventory_truncated_records': max(0, len(inventory) - _MAX_INVENTORY_ITEMS),
        'discovered_imports': len(imports),
        'unique_import_modules': len({(item['language'], item['module']) for item in imports}),
        'unique_external_candidates': sum(
            1 for item in inventory
            if item['kind'] in ('third_party_package', 'ambiguous_distribution_mapping')
        ),
        'confirmed_package_identities': sum(
            1 for item in inventory
            if item['declared'] or item['mapping_confidence'] == 'curated'
        ),
        'standard_library_modules': sum(1 for item in inventory if item['kind'] == 'standard_library'),
        'local_project_modules': sum(1 for item in inventory if item['kind'] == 'local_project_module'),
        'unresolved_imports': sum(1 for item in inventory if item['kind'] == 'unresolved_import'),
        'imported_but_undeclared': sum(
            1 for item in inventory
            if item['imported'] and not item['declared']
            and item['kind'] not in ('standard_library', 'local_project_module')
        ),
        'declared_not_observed': sum(
            1 for item in inventory if item['declared'] and not item['imported']
        ),
        'resolved_versions': sum(1 for item in inventory if item['version']),
        'unresolved_versions': sum(
            1 for item in inventory if item['declared'] and not item['version']
        ),
    }
    return inventory[:_MAX_INVENTORY_ITEMS], summary


_TECHNOLOGIES = (
    ('Flask', {'flask'}, {'flask'}),
    ('Django', {'django'}, {'django'}),
    ('FastAPI', {'fastapi'}, {'fastapi'}),
    ('Streamlit', {'streamlit'}, {'streamlit'}),
    ('React', {'react'}, {'react'}),
    ('Next.js', {'next'}, {'next'}),
    ('Vue', {'vue'}, {'vue'}),
    ('Angular', {'@angular/core'}, {'@angular/core'}),
    ('Express', {'express'}, {'express'}),
    ('Spring Boot', {'org.springframework.boot'}, {'spring-boot'}),
    ('ASP.NET', {'microsoft.aspnetcore'}, {'microsoft.aspnetcore'}),
    ('Flutter', {'package:flutter'}, {'flutter'}),
    ('TensorFlow', {'tensorflow'}, {'tensorflow'}),
    ('PyTorch', {'torch'}, {'torch'}),
    ('OpenCV', {'cv2'}, {'opencv-python', 'opencv-python-headless'}),
    ('PostgreSQL', {'psycopg2', 'psycopg', 'asyncpg'}, {'psycopg2', 'psycopg', 'asyncpg'}),
    ('SQLite', {'sqlite3', 'sqlite'}, {'sqlite'}),
    ('MongoDB', {'pymongo', 'mongodb'}, {'pymongo', 'mongodb'}),
    ('Redis', {'redis'}, {'redis'}),
)


def detect_technologies(imports, resolved, unresolved):
    evidence = {}
    declared = {
        (item.get('ecosystem'), str(item.get('name', '')).lower())
        for item in (*resolved, *unresolved)
    }
    for display, modules, packages in _TECHNOLOGIES:
        for item in imports:
            module = item['module'].lower()
            if module in modules or any(module.startswith(candidate + '.') for candidate in modules):
                evidence.setdefault(display, []).append({
                    'source': 'import',
                    'evidence': module,
                    'file': item['file'],
                    'line': item['line'],
                    'confidence': 'confirmed',
                })
        if not evidence.get(display) and any(
            name in package_name or package_name in name
            for _, name in declared for package_name in packages
        ):
            evidence.setdefault(display, []).append({
                'source': 'manifest',
                'evidence': next(
                    name for _, name in declared
                    if any(name in package_name or package_name in name for package_name in packages)
                ),
                'file': None,
                'line': None,
                'confidence': 'inferred',
            })
    return [
        {'name': name, 'confidence': 'confirmed' if any(item['confidence'] == 'confirmed' for item in refs) else 'inferred',
         'evidence': refs}
        for name, refs in sorted(evidence.items())
    ]
