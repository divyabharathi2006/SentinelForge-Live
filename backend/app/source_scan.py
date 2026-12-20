"""Bounded local source checks that return finding metadata, never code snippets."""
import re
from pathlib import PurePosixPath


SOURCE_EXTENSIONS = frozenset({
    '.c', '.cc', '.cpp', '.cs', '.cjs', '.css', '.dart', '.erl', '.ex', '.exs',
    '.go', '.h', '.hpp', '.hs', '.htm', '.html', '.java', '.js', '.jsx', '.kt',
    '.kts', '.lua', '.m', '.mm', '.mjs', '.php', '.pl', '.py', '.r', '.rb',
    '.rs', '.scala', '.sh', '.sql', '.swift', '.ts', '.tsx', '.vue', '.svelte', '.pyw',
})
_MAX_FINDINGS = 2000
CONFIG_FILE_NAMES = {'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'}

_RULES = (
    {
        'rule_id': 'SRC001',
        'severity': 'high',
        'title': 'Possible hard-coded credential',
        'message': 'A credential-like setting is assigned a string literal. The value is not included in this finding.',
        'recommendation': 'Read secrets from a protected environment or secret manager and rotate exposed credentials.',
        'pattern': re.compile(
            r"""\b(?:api[_-]?key|client[_-]?secret|access[_-]?token|password|passwd|secret)\b\s*[:=]\s*(['"])([^'"\r\n]{8,})\1""",
            re.IGNORECASE,
        ),
    },
    {
        'rule_id': 'SRC002',
        'severity': 'high',
        'title': 'Dynamic code execution',
        'message': 'eval, exec, or Function constructs can execute code supplied at runtime.',
        'recommendation': 'Avoid evaluating runtime strings; use a constrained parser or explicit operation mapping.',
        'pattern': re.compile(r'\b(?:eval|exec)\s*\(|\bnew\s+Function\s*\(', re.IGNORECASE),
    },
    {
        'rule_id': 'SRC003',
        'severity': 'high',
        'title': 'Unsafe deserialization',
        'message': 'Unsafe deserialization can execute code or instantiate attacker-controlled objects.',
        'recommendation': 'Use a safe data-only format and reject untrusted serialized objects.',
        'pattern': re.compile(r'\b(?:pickle\.loads?|marshal\.loads?|unserialize)\s*\(', re.IGNORECASE),
    },
    {
        'rule_id': 'SRC004',
        'severity': 'high',
        'title': 'Unsafe YAML loader',
        'message': 'yaml.load may construct arbitrary objects depending on the loader and library version.',
        'recommendation': 'Use yaml.safe_load or an explicitly safe loader for untrusted YAML.',
        'pattern': re.compile(r'\byaml\.load\s*\(', re.IGNORECASE),
    },
    {
        'rule_id': 'SRC005',
        'severity': 'high',
        'title': 'Shell execution with shell mode enabled',
        'message': 'A subprocess call enables shell parsing, which can turn untrusted input into command execution.',
        'recommendation': 'Pass an argument array with shell mode disabled and validate each argument.',
        'pattern': re.compile(r'\bsubprocess\.(?:run|call|Popen|check_output)\s*\([^)\n]*\bshell\s*=\s*True\b', re.IGNORECASE),
    },
    {
        'rule_id': 'SRC006',
        'severity': 'high',
        'title': 'Potential unsafe HTML injection',
        'message': 'Direct HTML insertion can permit cross-site scripting when content is not safely encoded.',
        'recommendation': 'Prefer text rendering or sanitize untrusted HTML with a maintained allowlist sanitizer.',
        'pattern': re.compile(
            r'\bdangerouslySetInnerHTML\b|\.\s*innerHTML\s*=|'
            r'\bon[a-z]+\s*=\s*[\'"]|\b(?:href|src)\s*=\s*[\'"]?\s*javascript\s*:',
            re.IGNORECASE,
        ),
    },
    {
        'rule_id': 'SRC007',
        'severity': 'high',
        'title': 'TLS certificate verification disabled',
        'message': 'Disabling certificate verification permits man-in-the-middle connections.',
        'recommendation': 'Keep certificate validation enabled and configure the trusted certificate chain instead.',
        'pattern': re.compile(
            r'\bverify\s*=\s*False\b|\brejectUnauthorized\s*:\s*false\b|'
            r'\bInsecureSkipVerify\s*:\s*true\b|\bCERT_NONE\b',
            re.IGNORECASE,
        ),
    },
    {
        'rule_id': 'SRC008',
        'severity': 'medium',
        'title': 'Weak cryptographic hash',
        'message': 'MD5 and SHA-1 are unsuitable for security-sensitive integrity or password storage.',
        'recommendation': 'Use a modern cryptographic hash for integrity, or a dedicated password-hashing algorithm.',
        'pattern': re.compile(
            r'\bhashlib\.(?:md5|sha1)\s*\(|\bcreateHash\s*\(\s*[\'"](?:md5|sha1)[\'"]|'
            r'\bMessageDigest\.getInstance\s*\(\s*[\'"]SHA-?1[\'"]',
            re.IGNORECASE,
        ),
    },
)

_PLACEHOLDER_SECRETS = frozenset({
    'changeme', 'change-me', 'change_me', 'example', 'dummy', 'password',
    'placeholder', 'replace-me', 'replace_me', 'your_api_key', 'your-secret',
    '12345678',
})


def is_source_file(path):
    normalized = str(path or '').replace('\\', '/')
    return PurePosixPath(normalized).suffix.lower() in SOURCE_EXTENSIONS


def is_config_file(path):
    normalized = str(path or '').replace('\\', '/').lower()
    name = PurePosixPath(normalized).name
    return (name in CONFIG_FILE_NAMES or name in ('dockerfile', 'containerfile')
            or name.startswith(('dockerfile.', 'containerfile.'))
            or ('.github/workflows/' in f'/{normalized}/' and PurePosixPath(name).suffix in ('.yml', '.yaml')))


def _is_comment(line, suffix):
    stripped = line.lstrip()
    if suffix in ('.py', '.sh'):
        return stripped.startswith('#')
    if suffix == '.sql':
        return stripped.startswith('--') or stripped.startswith('/*') or stripped.startswith('*')
    if suffix in ('.html', '.vue', '.svelte'):
        return stripped.startswith('<!--')
    return stripped.startswith('//') or stripped.startswith('/*') or stripped.startswith('*')


def scan_files(files):
    findings = []
    scanned = 0
    seen = set()
    truncated = False
    for path, content in files:
        normalized = str(path or '').replace('\\', '/')
        if not is_source_file(normalized):
            continue
        if isinstance(content, bytes):
            if b'\x00' in content:
                continue
            text = content.decode('utf-8', 'replace')
        else:
            text = str(content)
        scanned += 1
        suffix = PurePosixPath(normalized).suffix.lower()
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip() or _is_comment(line, suffix):
                continue
            for rule in _RULES:
                match = rule['pattern'].search(line)
                if not match:
                    continue
                if rule['rule_id'] == 'SRC001':
                    value = match.group(2).strip().lower()
                    if value in _PLACEHOLDER_SECRETS or value.startswith(('your_', 'example_', 'test_', 'dummy_')):
                        continue
                if rule['rule_id'] == 'SRC004' and re.search(r'\b(?:SafeLoader|CSafeLoader)\b', line):
                    continue
                key = (normalized, line_number, rule['rule_id'])
                if key in seen:
                    continue
                seen.add(key)
                findings.append({
                    'rule_id': rule['rule_id'],
                    'severity': rule['severity'],
                    'title': rule['title'],
                    'message': rule['message'],
                    'recommendation': rule['recommendation'],
                    'file': normalized,
                    'line': line_number,
                    'category': 'source',
                })
                if len(findings) >= _MAX_FINDINGS:
                    truncated = True
                    break
            if truncated:
                break
        if truncated:
            break
    return {'scanned_files': scanned, 'findings': findings, 'findings_truncated': truncated}


def scan_configuration_files(files):
    findings = []
    scanned = 0
    rules = (
        ('CFG001', 'high', 'Privileged container enabled', re.compile(r'\bprivileged\s*:\s*true\b', re.IGNORECASE),
         'Disable privileged mode unless it is strictly required.'),
        ('CFG002', 'medium', 'Host networking enabled', re.compile(r'\bnetwork_mode\s*:\s*host\b', re.IGNORECASE),
         'Use an isolated container network where possible.'),
        ('CFG003', 'medium', 'Container runs as root', re.compile(r'^\s*USER\s+root\b', re.IGNORECASE),
         'Specify a non-root runtime user in the image.'),
        ('CFG004', 'medium', 'Unpinned container base image', re.compile(r'^\s*FROM\s+\S+:latest\b', re.IGNORECASE),
         'Pin a reviewed base image version or digest.'),
        ('CFG005', 'high', 'Workflow grants all permissions', re.compile(r'\bpermissions\s*:\s*write-all\b', re.IGNORECASE),
         'Grant only the workflow permissions required by each job.'),
    )
    for path, content in files:
        normalized = str(path or '').replace('\\', '/')
        if not is_config_file(normalized):
            continue
        if isinstance(content, bytes):
            if b'\x00' in content:
                continue
            text = content.decode('utf-8', 'replace')
        else:
            text = str(content)
        scanned += 1
        name = PurePosixPath(normalized).name.lower()
        for line_number, line in enumerate(text.splitlines(), start=1):
            for rule_id, severity, title, pattern, recommendation in rules:
                if rule_id in ('CFG003', 'CFG004') and not (name.startswith(('dockerfile', 'containerfile'))):
                    continue
                if rule_id == 'CFG005' and '.github/workflows/' not in f'/{normalized.lower()}/':
                    continue
                if pattern.search(line):
                    findings.append({
                        'rule_id': rule_id,
                        'severity': severity,
                        'title': title,
                        'message': 'A configuration setting may weaken deployment security.',
                        'recommendation': recommendation,
                        'file': normalized,
                        'line': line_number,
                        'category': 'configuration',
                    })
    return {'scanned_files': scanned, 'findings': findings}
