'use client';

import { useEffect, useRef, useState } from 'react';
import dynamic from 'next/dynamic';
import BrandMark from './components/BrandMark';
import NavIcon from './components/NavIcon';
import FormattedText from './components/FormattedText';
import SummerBackdrop from './components/SummerBackdrop';
import {
  buildCsvReport,
  buildMarkdownReport,
  collectReportData,
  triggerDownload,
} from './components/reportExport';

const MotionPage = dynamic(() => import('./components/MotionPage'), { ssr: false });
const LottieLoader = dynamic(() => import('./components/VisualEffects').then((module) => module.LottieLoader), { ssr: false });
const ScanProgress = dynamic(() => import('./components/VisualEffects').then((module) => module.ScanProgress), { ssr: false });
const AnimatedValue = dynamic(() => import('./components/VisualEffects').then((module) => module.AnimatedValue), { ssr: false });
const SmoothScroll = dynamic(() => import('./components/VisualEffects').then((module) => module.SmoothScroll), { ssr: false });
const MatterFindingField = dynamic(() => import('./components/VisualEffects').then((module) => module.MatterFindingField), { ssr: false });
const PixiCaseTimeline = dynamic(() => import('./components/VisualEffects').then((module) => module.PixiCaseTimeline), { ssr: false });

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
const SESSION_IDLE_TIMEOUT_MS = 15 * 60 * 1000;
const PROJECT_FILES = new Set([
  'requirements.txt', 'pylock.toml', 'poetry.lock', 'pipfile', 'pipfile.lock', 'uv.lock', 'pyproject.toml',
  'setup.py', 'setup.cfg', 'environment.yml', 'environment.yaml',
  'package.json', 'package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml',
  'pom.xml', 'build.gradle', 'build.gradle.kts', 'gradle.lockfile', 'packages.lock.json',
  'project.assets.json', 'composer.json', 'composer.lock', 'gemfile', 'gemfile.lock', 'gems.locked',
  'cargo.toml', 'cargo.lock', 'go.mod', 'go.sum', 'pubspec.yaml', 'pubspec.lock',
  'package.resolved', 'podfile.lock', 'cartfile.resolved', 'mix.exs', 'mix.lock',
  'conanfile.txt', 'conanfile.py', 'conan.lock', 'vcpkg.json', 'vcpkg-configuration.json',
  'dockerfile', 'containerfile', 'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml',
]);
const SOURCE_EXTENSIONS = new Set([
  'c', 'cc', 'cpp', 'cs', 'cjs', 'css', 'dart', 'erl', 'ex', 'exs', 'go', 'h', 'hpp',
  'hs', 'htm', 'html', 'java', 'js', 'jsx', 'kt', 'kts', 'lua', 'm', 'mm', 'mjs', 'sql',
  'php', 'pl', 'py', 'pyw', 'r', 'rb', 'rs', 'scala', 'sh', 'swift', 'ts', 'tsx', 'vue', 'svelte',
]);
const IGNORED_PROJECT_DIRS = new Set(['.git', '.next', '.tox', '.venv', '__pycache__', '.cache', '.mypy_cache', '.pytest_cache', '.ruff_cache', 'build', 'dist', 'node_modules', 'obj', 'pods', 'site-packages', 'target', 'vendor', 'venv']);

function isSupportedProjectFile(name) {
  const normalized = name.toLowerCase();
  return PROJECT_FILES.has(normalized)
    || SOURCE_EXTENSIONS.has(normalized.split('.').pop())
    || /^requirements[-_.][a-z0-9_.-]+\.txt$/.test(normalized)
    || normalized.endsWith('.zip')
    || normalized.endsWith('.csproj')
    || normalized.endsWith('.props')
    || normalized.endsWith('.bom.json')
    || normalized.endsWith('.cdx.json')
    || normalized.endsWith('.spdx.json')
    || normalized.endsWith('.spdx')
    || normalized === 'package.swift'
    || normalized.startsWith('dockerfile.')
    || normalized.startsWith('containerfile.');
}

const NAV_GROUPS = [
  {
    label: 'WORKSPACE',
    items: [['Overview', 'overview'], ['New assessment', 'assessment'], ['Assessment history', 'history'], ['Project inventory', 'inventory']],
  },
  {
    label: 'INTELLIGENCE',
    items: [['Website security', 'website'], ['Vulnerability explorer', 'vulnerabilities'], ['CVE intelligence', 'intel'], ['Remediation', 'remediation'], ['AI assistant', 'assistant']],
  },
  {
    label: 'ACCOUNT',
    items: [['Reports', 'reports'], ['Notifications', 'notifications'], ['System settings', 'settings'], ['Admin panel', 'admin'], ['User profile', 'profile']],
  },
];
const NAV = NAV_GROUPS.flatMap((group) => group.items);
const WORKSPACE_VIEWS = {
  remediation: {
    description: 'Automated remediation plans are not generated in this build. Assessment results include affected package versions and links to source advisories.',
    action: 'View assessment results',
    target: 'assessment',
  },
};

export default function Page() {
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginForm, setLoginForm] = useState({ username: '', password: '' });
  const [showPassword, setShowPassword] = useState(false);
  const [authError, setAuthError] = useState('');
  const [active, setActive] = useState('overview');
  const [health, setHealth] = useState(null);
  const [resources, setResources] = useState(null);
  const [job, setJob] = useState(null);
  const [reviewToken, setReviewToken] = useState('');
  const [events, setEvents] = useState([]);
  const [caseHistory, setCaseHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [identifier, setIdentifier] = useState('');
  const [advisory, setAdvisory] = useState(null);
  const [cveQuery, setCVEQuery] = useState('');
  const [cveSearch, setCVESearch] = useState(null);
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [websiteAuthorized, setWebsiteAuthorized] = useState(false);
  const [websiteResult, setWebsiteResult] = useState(null);
  const [uploadResult, setUploadResult] = useState(null);
  const [uploadDiscovery, setUploadDiscovery] = useState(null);
  const [uploadSourceCount, setUploadSourceCount] = useState(0);
  const [metadataAuthorized, setMetadataAuthorized] = useState(false);
  const [inventorySearch, setInventorySearch] = useState('');
  const [inventoryFilter, setInventoryFilter] = useState('all');
  const [adminOverview, setAdminOverview] = useState(null);
  const [adminLoading, setAdminLoading] = useState(false);
  const [adminAI, setAdminAI] = useState({ configured: false });
  const [aiForm, setAIForm] = useState({ provider: 'OpenAI', model: 'gpt-4o-mini', api_key: '' });
  const [accountForm, setAccountForm] = useState({ username: '', password: '', role: 'Developer' });
  const [adminNotice, setAdminNotice] = useState('');
  const [aiNotice, setAINotice] = useState('');
  const [aiAuthorized, setAIAuthorized] = useState(false);
  const [chat, setChat] = useState([]);
  const [chatInput, setChatInput] = useState('');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [mobileViewport, setMobileViewport] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandQuery, setCommandQuery] = useState('');
  const [commandIndex, setCommandIndex] = useState(0);
  const [theme, setTheme] = useState('system');
  const [themeReady, setThemeReady] = useState(false);
  const [summerEffect, setSummerEffect] = useState(true);
  const [visualEffects, setVisualEffects] = useState({
    beach_sand_enabled: true,
    vessels_enabled: true,
    day_night_mode: 'auto',
    rain_mode: 'sometimes',
    clouds_birds_enabled: true,
  });
  const [visualNotice, setVisualNotice] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [vulnFilter, setVulnFilter] = useState('all');
  const [vulnSearch, setVulnSearch] = useState('');
  const [historyFilter, setHistoryFilter] = useState('all');
  const [reportScope, setReportScope] = useState('history');
  const [selectedReportCase, setSelectedReportCase] = useState('');
  const [reportNotice, setReportNotice] = useState('');
  const [alertFilter, setAlertFilter] = useState('all');
  const [settingsNotice, setSettingsNotice] = useState('');
  const [resultTab, setResultTab] = useState('summary');
  const [aiExplanation, setAIExplanation] = useState(null);
  const [aiExplaining, setAIExplaining] = useState(false);
  const [aiExplainCopied, setAIExplainCopied] = useState(false);
  const socket = useRef(null);
  const cursor = useRef(0);
  const generation = useRef(0);
  const log = useRef(null);
  const commandInput = useRef(null);
  const searchTrigger = useRef(null);
  const commandWasOpen = useRef(false);
  const commandNavigated = useRef(false);

  async function api(path, options = {}) {
    const response = await fetch(API + path, {
      ...options,
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...(options.body ? { body: JSON.stringify(options.body) } : {}),
    });
    if (!response.ok) {
      let message = 'HTTP ' + response.status;
      try {
        const data = await response.json();
        message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || message);
      } catch {}
      if (response.status === 401 && path !== '/auth/login') {
        setUser(null);
        setAuthError('Your session expired. Sign in again to continue.');
      }
      throw new Error(message);
    }
    return response;
  }

  useEffect(() => {
    fetch(API + '/auth/me', { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => setUser(data?.user || null))
      .catch(() => setUser(null))
      .finally(() => setAuthLoading(false));
    fetch(API + '/health')
      .then((r) => r.json())
      .then((data) => {
        setHealth(data);
        if (data?.visual_effects) {
          setVisualEffects((prev) => ({ ...prev, ...data.visual_effects }));
        } else if (typeof data?.beach_sand_enabled === 'boolean') {
          setVisualEffects((prev) => ({ ...prev, beach_sand_enabled: data.beach_sand_enabled }));
        }
      })
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    try {
      const savedTheme = window.localStorage.getItem('sentinelforge-theme');
      if (['system', 'light', 'dark', 'contrast'].includes(savedTheme)) setTheme(savedTheme);
      const savedSummer = window.localStorage.getItem('sentinelforge-summer');
      if (savedSummer === 'false') setSummerEffect(false);
    } catch {
      setError('Theme preference storage is unavailable; using the system theme.');
    }
    setThemeReady(true);
  }, []);

  useEffect(() => {
    if (!themeReady) return;
    try {
      window.localStorage.setItem('sentinelforge-theme', theme);
      window.localStorage.setItem('sentinelforge-summer', String(summerEffect));
    } catch {
      setError('Theme preference could not be saved in browser storage.');
    }
  }, [theme, summerEffect, themeReady]);

  useEffect(() => {
    const breakpoint = window.matchMedia('(max-width: 980px)');
    const updateViewport = () => {
      setMobileViewport(breakpoint.matches);
      if (breakpoint.matches) {
        setSidebarCollapsed(false);
      } else {
        setMobileNavOpen(false);
      }
    };
    updateViewport();
    breakpoint.addEventListener('change', updateViewport);
    return () => breakpoint.removeEventListener('change', updateViewport);
  }, []);

  useEffect(() => {
    function handleWorkspaceKeys(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setCommandQuery('');
        setCommandOpen((open) => !open);
      } else if (event.key === 'Escape') {
        setCommandOpen(false);
        setMobileNavOpen(false);
      }
    }
    window.addEventListener('keydown', handleWorkspaceKeys);
    return () => window.removeEventListener('keydown', handleWorkspaceKeys);
  }, []);

  useEffect(() => {
    if (commandOpen) {
      commandNavigated.current = false;
      setCommandIndex(0);
      commandInput.current?.focus();
      commandWasOpen.current = true;
    } else if (commandWasOpen.current) {
      commandWasOpen.current = false;
      const shouldFocusMain = commandNavigated.current;
      commandNavigated.current = false;
      const frame = window.requestAnimationFrame(() => {
        if (shouldFocusMain) {
          document.getElementById('main-content')?.focus();
        } else {
          searchTrigger.current?.focus();
        }
      });
      return () => window.cancelAnimationFrame(frame);
    }
  }, [commandOpen]);

  useEffect(() => {
    if (!user) return;
    let lastInteraction = Date.now();
    let lastServerActivity = lastInteraction;
    let signedOut = false;

    function expireSession(message) {
      if (signedOut) return;
      signedOut = true;
      socket.current?.close();
      generation.current += 1;
      fetch(API + '/auth/logout', { method: 'POST', credentials: 'include' }).catch(() => {});
      setUser(null);
      setAuthError(message);
    }

    function checkIdleTimeout() {
      if (Date.now() - lastInteraction >= SESSION_IDLE_TIMEOUT_MS) {
        expireSession('You were signed out after 15 minutes of inactivity.');
      }
    }

    function recordInteraction() {
      checkIdleTimeout();
      if (signedOut) return;
      const now = Date.now();
      lastInteraction = now;
      if (now - lastServerActivity < 30_000) return;
      lastServerActivity = now;
      fetch(API + '/auth/activity', { method: 'POST', credentials: 'include' })
        .then((response) => {
          if (signedOut) return;
          if (response.status === 401) {
            expireSession('Your session expired. Sign in again to continue.');
          } else if (!response.ok) {
            setError('Session activity could not be refreshed. Check your connection.');
          }
        })
        .catch(() => {
          if (!signedOut) setError('Session activity could not be refreshed. Check your connection.');
        });
    }

    function onVisibilityChange() {
      if (document.visibilityState === 'visible') recordInteraction();
    }

    const activityEvents = ['pointerdown', 'keydown', 'touchstart', 'wheel'];
    activityEvents.forEach((event) => window.addEventListener(event, recordInteraction, { passive: true }));
    document.addEventListener('visibilitychange', onVisibilityChange);
    const timer = window.setInterval(checkIdleTimeout, 1000);
    return () => {
      activityEvents.forEach((event) => window.removeEventListener(event, recordInteraction));
      document.removeEventListener('visibilitychange', onVisibilityChange);
      window.clearInterval(timer);
    };
  }, [user]);

  useEffect(() => {
    if (!user) {
      setResources(null);
      return;
    }
    let active = true;
    async function poll() {
      try {
        const r = await fetch(API + '/resources', { credentials: 'include' });
        if (active) setResources(r.ok ? await r.json() : null);
      } catch {
        if (active) setResources(null);
      }
    }
    poll();
    const timer = setInterval(poll, 3000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user]);

  useEffect(() => {
    if (active !== 'admin' || !user || !['Super Administrator', 'Administrator'].includes(user.role)) return;
    let current = true;
    setAdminLoading(true);
    Promise.all([api('/admin/overview'), api('/admin/ai-config')])
      .then(async ([overviewResponse, configResponse]) => [await overviewResponse.json(), await configResponse.json()])
      .then(([overview, config]) => {
        if (current) {
          setAdminOverview(overview);
          setAdminAI(config);
          if (overview?.visual_effects) {
            setVisualEffects((prev) => ({ ...prev, ...overview.visual_effects }));
          }
        }
      })
      .catch((e) => { if (current) setError(e.message); })
      .finally(() => { if (current) setAdminLoading(false); });
    return () => { current = false; };
  }, [active, user]);

  useEffect(() => {
    if (!user || historyLoaded) return;
    let current = true;
    setHistoryLoading(true);
    api('/cases')
      .then(async (response) => response.json())
      .then((cases) => {
        if (current) {
          setCaseHistory(cases);
          setHistoryLoaded(true);
        }
      })
      .catch((e) => { if (current) setError(e.message); })
      .finally(() => { if (current) setHistoryLoading(false); });
    return () => { current = false; };
  }, [historyLoaded, user]);

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [events]);

  async function login(event) {
    event.preventDefault();
    setAuthError('');
    setBusy(true);
    try {
      const data = await (await api('/auth/login', { method: 'POST', body: loginForm })).json();
      setCaseHistory([]);
      setHistoryLoaded(false);
      setJob(null);
      setEvents([]);
      setUser(data.user);
      if (data.user.must_change_password) setActive('profile');
    } catch (e) {
      setAuthError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    try {
      await api('/auth/logout', { method: 'POST', body: {} });
    } catch {}
    socket.current?.close();
    generation.current += 1;
    setCaseHistory([]);
    setHistoryLoaded(false);
    setJob(null);
    setEvents([]);
    setUploadResult(null);
    setUploadDiscovery(null);
    setReviewToken('');
    setAIAuthorized(false);
    setAIExplanation(null);
    setResultTab('summary');
    setUser(null);
    setAuthError('');
  }

  function connect(session) {
    const id = ++generation.current;
    socket.current?.close();
    const ws = new WebSocket(API.replace(/^http/, 'ws') + '/ws/' + session.id + '?after=' + cursor.current);
    socket.current = ws;
    let completed = false;
    ws.onopen = () => ws.send(JSON.stringify({ token: session.review_token }));
    ws.onmessage = (e) => {
      if (id !== generation.current) return;
      const data = JSON.parse(e.data);
      if (data.type === 'event') {
        cursor.current = Math.max(cursor.current, data.seq);
        setEvents((previous) => [...previous, data]);
      } else if (data.type === 'complete') {
        completed = true;
        setJob(data.job);
        setHistoryLoaded(false);
        setBusy(false);
      }
    };
    ws.onclose = () => {
      if (id === generation.current && !completed) setBusy(false);
    };
  }

  async function submitWebsite(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setWebsiteResult(null);
    try {
      setWebsiteResult(await (await api('/website/assess', { method: 'POST', body: { url: websiteUrl, authorized: websiteAuthorized } })).json());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function uploadProjectFiles(files, explicitPaths = null) {
    const rawEntries = explicitPaths
      ? explicitPaths
      : Array.from(files || []).map((file) => ({
          file,
          path: (file.webkitRelativePath || file.name).replaceAll('\\', '/'),
        }));
    const selectedFiles = rawEntries.filter(({ file, path }) => {
      const name = file.name.toLowerCase();
      const normalizedPath = path.toLowerCase();
      if (normalizedPath.split('/').some((part) => IGNORED_PROJECT_DIRS.has(part))) return false;
      return isSupportedProjectFile(name)
        || (/(^|\/)\.github\/workflows\//.test(normalizedPath) && /\.(yml|yaml)$/.test(normalizedPath));
    });
    if (!selectedFiles.length) {
      const checkedFiles = rawEntries.length ? `Checked ${rawEntries.length} selected files. ` : '';
      setError(`${checkedFiles}No supported dependency or source file was found. Select a project folder/ZIP or supported lockfile, SBOM, or source file. A package.json is not required; local checks support common Python, JavaScript/TypeScript, Java, C#, Go, PHP, Ruby, Rust, Swift, Kotlin, Scala, C/C++, Dart, Lua, Perl, Elixir, Erlang, Haskell, HTML, CSS, SQL, and shell files. Generated folders such as node_modules and .venv are skipped.`);
      return;
    }
    if (selectedFiles.length > 500) {
      setError('Select a project with no more than 500 supported project files.');
      return;
    }
    setBusy(true);
    setError('');
    setUploadResult(null);
    setUploadSourceCount(0);
    setUploadDiscovery(null);
    setJob(null);
    setAIExplanation(null);
    setResultTab('summary');
    setReviewToken('');
    setEvents([]);
    let connected = false;
    try {
      const form = new FormData();
      selectedFiles.forEach(({ file, path }) => form.append('files', file, path));
      form.append('metadata_authorized', String(metadataAuthorized));
      setMetadataAuthorized(false);
      const r = await fetch(API + '/project/upload', { method: 'POST', credentials: 'include', body: form });
      if (!r.ok) {
        const detail = (await r.json()).detail || 'Upload failed';
        if (r.status === 401) {
          setUser(null);
          setAuthError('Your session expired. Sign in again to continue.');
        }
        throw new Error(detail);
      }
      const session = await r.json();
      setUploadResult(session.detected);
      setUploadSourceCount(session.source_files || 0);
      setUploadDiscovery(session.discovery || null);
      setReviewToken(session.review_token);
      setEvents([]);
      cursor.current = 0;
      setBusy(true);
      connect(session);
      connected = true;
    } catch (e) {
      setError(e.message);
    } finally {
      if (!connected) setBusy(false);
    }
  }

  async function uploadProject(event) {
    const selected = Array.from(event.target.files || []);
    event.target.value = '';
    await uploadProjectFiles(selected);
  }

  function readDirectoryEntries(entry, prefix, collected, depth = 0) {
    return new Promise((resolve) => {
      if (depth > 16 || collected.length >= 600) {
        resolve();
        return;
      }
      if (entry.isFile) {
        entry.file((file) => {
          collected.push({ file, path: `${prefix}${file.name}` });
          resolve();
        }, () => resolve());
        return;
      }
      if (entry.isDirectory) {
        if (IGNORED_PROJECT_DIRS.has(entry.name.toLowerCase())) {
          resolve();
          return;
        }
        const reader = entry.createReader();
        const readBatch = () => {
          reader.readEntries(async (batch) => {
            if (!batch.length || collected.length >= 600) {
              resolve();
              return;
            }
            for (const child of batch) {
              if (collected.length >= 600) break;
              await readDirectoryEntries(child, `${prefix}${entry.name}/`, collected, depth + 1);
            }
            readBatch();
          }, () => resolve());
        };
        readBatch();
        return;
      }
      resolve();
    });
  }

  async function dropProjectFiles(event) {
    event.preventDefault();
    setIsDragging(false);
    if (busy) return;
    const items = Array.from(event.dataTransfer?.items || []);
    const entries = items
      .map((item) => (typeof item.webkitGetAsEntry === 'function' ? item.webkitGetAsEntry() : null))
      .filter(Boolean);
    if (entries.some((entry) => entry.isDirectory)) {
      const collected = [];
      for (const entry of entries) {
        await readDirectoryEntries(entry, '', collected, 0);
      }
      await uploadProjectFiles(null, collected);
      return;
    }
    await uploadProjectFiles(event.dataTransfer.files);
  }

  function themeIconName(mode) {
    if (mode === 'light') return 'sun';
    if (mode === 'dark') return 'moon';
    if (mode === 'contrast') return 'contrast';
    return 'system';
  }

  function stageTone(status = '') {
    const normalized = String(status).toLowerCase();
    if (['failed', 'error', 'unavailable'].some((word) => normalized.includes(word))) return 'is-error';
    if (['partial', 'limited', 'warning', 'skipped', 'deferred', 'unresolved'].some((word) => normalized.includes(word))) return 'is-warn';
    return '';
  }

  async function retryAdvisories() {
    if (!job?.id || !reviewToken) return;
    setBusy(true);
    setError('');
    try {
      const response = await api(`/runs/${job.id}/retry-advisories`, {
        method: 'POST',
        headers: { 'X-Review-Token': reviewToken },
      });
      const data = await response.json();
      setJob((current) => current ? { ...current, result: data.result } : current);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function fetchAdvisory(event) {
    event.preventDefault();
    setBusy(true);
    setAdvisory(null);
    try {
      setAdvisory(await (await api('/advisories', { method: 'POST', body: { identifier } })).json());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function discoverAdvisories(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setCVESearch(null);
    try {
      const response = await api('/advisories/discover?q=' + encodeURIComponent(cveQuery));
      setCVESearch(await response.json());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function selectDiscovered(identifierValue) {
    setBusy(true);
    setError('');
    try {
      setAdvisory(await (await api('/advisories', { method: 'POST', body: { identifier: identifierValue } })).json());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function sendChat(event) {
    event.preventDefault();
    if (!chatInput.trim()) return;
    const question = chatInput.trim();
    setChat((items) => [...items, { role: 'user', text: question }]);
    setChatInput('');
    setBusy(true);
    try {
      const response = await api('/ai/chat', { method: 'POST', body: { question, authorized_to_share: aiAuthorized } });
      const answer = await response.json();
      setChat((items) => [...items, { role: 'assistant', text: answer.answer, source: `${answer.provider} · ${answer.model}` }]);
    } catch (e) {
      setChat((items) => [...items, { role: 'assistant', text: e.message }]);
    } finally {
      setBusy(false);
    }
  }

  async function explainAssessment() {
    if (!job?.result || !aiAuthorized) return;
    const report = job.result;
    const clip = (value, limit = 80) => String(value || '').slice(0, limit);
    const invSummary = report.package_inventory_summary || {};
    const evidence = {
      assessment_status: report.status,
      completed_checks: report.checked || 0,
      confirmed_matches: report.matched || 0,
      potential_matches: report.potential_matches || 0,
      unavailable_lookups: report.unavailable || 0,
      unresolved_count: report.unresolved_count || 0,
      source_files_scanned: report.source_scanned_files || 0,
      source_finding_total: report.source_findings?.length || 0,
      configuration_finding_total: report.configuration_findings?.length || 0,
      discovered_external_packages: invSummary.unique_external_candidates || 0,
      imported_but_undeclared: invSummary.imported_but_undeclared || 0,
      advisory_findings: (report.packages || [])
        .filter((item) => ['matched', 'potential_match'].includes(item.state))
        .slice(0, 5)
        .map((item) => ({
          package: clip(item.name, 60),
          version: clip(item.version, 36),
          ecosystem: clip(item.ecosystem, 20),
          version_basis: item.version_basis,
          state: item.state,
          advisories: (item.advisories || []).slice(0, 3)
            .map(({ id, severity, source }) => ({
              id: clip(id, 48), severity: clip(severity, 20), source: clip(source, 24),
            })),
        })),
      source_findings: (report.source_findings || []).slice(0, 4)
        .map(({ rule_id, severity, title, message, recommendation }) => ({
          rule_id: clip(rule_id, 28), severity: clip(severity, 20), title: clip(title, 64),
          message: clip(message, 100), recommendation: clip(recommendation, 100),
        })),
      configuration_findings: (report.configuration_findings || []).slice(0, 4)
        .map(({ rule_id, severity, title, message, recommendation }) => ({
          rule_id: clip(rule_id, 28), severity: clip(severity, 20), title: clip(title, 64),
          message: clip(message, 100), recommendation: clip(recommendation, 100),
        })),
      unresolved_declarations: (report.unresolved_dependencies || []).slice(0, 4)
        .map(({ name, ecosystem, constraint, status }) => ({
          name: clip(name, 60), ecosystem: clip(ecosystem, 20), constraint: clip(constraint, 40),
          status: clip(status, 32),
        })),
    };
    const instructions = [
      'Using ONLY the verified assessment summary JSON below, write a clear, easy-to-read defensive security explanation using these exact Markdown headings:',
      '## Overall Verdict: Risky vs. Harmless',
      'State clearly whether the observed evidence indicates risk (e.g., confirmed/high findings), caution (potential, heuristic, or unresolved items), or no known issues observed in the checked scope. Never claim a project is 100% harmless or guaranteed safe.',
      '## Loopholes & Weaknesses Found',
      'Summarize confirmed lockfile matches, potential declared-version matches, local source findings, and configuration issues in plain English, explaining what could go wrong defensively.',
      '## Backdrops & Blind Spots (Not Fully Verified)',
      'Explain clearly what was NOT verified: unavailable OSV lookups, unresolved/undeclared packages, unparsed formats, heuristic false positives/negatives, and lack of runtime/dynamic testing.',
      '## What To Fix First',
      'Give a short prioritized checklist of safe defensive next steps (no exploit instructions, no invented package versions or CVEs).',
      'Keep it concise, honest, and easy for a developer to scan quickly.',
    ].join('\n');
    const serialized = JSON.stringify(evidence);
    const maxEvidenceLen = Math.max(200, 4900 - instructions.length - 1);
    const question = `${instructions}\n${serialized.slice(0, maxEvidenceLen)}`;
    setBusy(true);
    setAIExplaining(true);
    setAIExplainCopied(false);
    setError('');
    try {
      const response = await api('/ai/chat', {
        method: 'POST',
        body: { question, authorized_to_share: true },
      });
      const answer = await response.json();
      const source = `${answer.provider} · ${answer.model} · generated explanation, not a verified finding`;
      setAIExplanation({ text: answer.answer, source });
      setResultTab('summary');
      setChat((items) => [...items, {
        role: 'assistant',
        text: answer.answer,
        source,
      }]);
    } catch (e) {
      setError(e.message);
    } finally {
      setAIExplaining(false);
      setBusy(false);
    }
  }

  async function updateVisualEffects(patch, noticeLabel) {
    setVisualNotice('');
    setError('');
    try {
      const response = await api('/admin/visual-effects', {
        method: 'POST',
        body: patch,
      });
      const data = await response.json();
      setVisualEffects((prev) => ({ ...prev, ...data }));
      setVisualNotice(noticeLabel || 'Visual scene updated globally.');
      try {
        const overviewRes = await api('/admin/overview');
        setAdminOverview(await overviewRes.json());
      } catch {}
    } catch (e) {
      setVisualNotice(e.message);
    }
  }

  async function refreshAdmin() {
    if (!user || !['Super Administrator', 'Administrator'].includes(user.role)) return;
    setAdminLoading(true);
    setError('');
    try {
      const [overviewResponse, configResponse] = await Promise.all([api('/admin/overview'), api('/admin/ai-config')]);
      const [overview, config] = await Promise.all([overviewResponse.json(), configResponse.json()]);
      setAdminOverview(overview);
      setAdminAI(config);
      if (overview?.visual_effects) {
        setVisualEffects((prev) => ({ ...prev, ...overview.visual_effects }));
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setAdminLoading(false);
    }
  }

  async function createAccount(event) {
    event.preventDefault();
    setAdminNotice('');
    try {
      await api('/admin/users', { method: 'POST', body: accountForm });
      setAccountForm({ username: '', password: '', role: 'Developer' });
      setAdminNotice('Account created. Share its temporary password securely; the user must change it at first sign-in.');
      const response = await api('/admin/overview');
      setAdminOverview(await response.json());
    } catch (e) {
      setError(e.message);
    }
  }

  async function saveAIConfig(event) {
    event.preventDefault();
    setAINotice('');
    try {
      const config = await (await api('/admin/ai-config', { method: 'POST', body: aiForm })).json();
      setAdminAI(config);
      setAIForm((form) => ({ ...form, api_key: '' }));
      setAINotice('Provider saved with its API key encrypted at rest.');
    } catch (e) {
      setAINotice(e.message);
    }
  }

  async function testAIConfig() {
    setAINotice('');
    try {
      const result = await (await api('/admin/ai-config/test', { method: 'POST', body: {} })).json();
      setAINotice(`Connection successful: ${result.provider} · ${result.model}`);
    } catch (e) {
      setAINotice(e.message);
    }
  }

  async function removeAIConfig() {
    try {
      const config = await (await api('/admin/ai-config', { method: 'DELETE' })).json();
      setAdminAI(config);
      setAINotice('AI provider configuration removed.');
    } catch (e) {
      setAINotice(e.message);
    }
  }

  async function changePassword(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError('');
    try {
      const data = await (await api('/auth/password', { method: 'POST', body: { current_password: form.get('current'), new_password: form.get('next') } })).json();
      setUser(data.user);
      event.currentTarget.reset();
      setActive('overview');
    } catch (e) {
      setError(e.message);
    }
  }

  function toggleTheme() {
    setTheme((current) => current === 'system'
      ? 'light'
      : current === 'light'
        ? 'dark'
        : current === 'dark'
          ? 'contrast'
          : 'system');
  }

  function toggleNavigation() {
    if (window.matchMedia('(max-width: 980px)').matches) {
      setMobileNavOpen((open) => !open);
    } else {
      setSidebarCollapsed((collapsed) => !collapsed);
    }
  }

  if (authLoading) {
    return <div className="auth-screen" data-theme={theme}><div className="auth-card auth-loading-card"><LottieLoader label="Loading SentinelForge X" />Loading SentinelForge X</div></div>;
  }

  if (!user) {
    return (
      <div className="auth-screen" data-theme={theme}>
        <SummerBackdrop
          showSky={summerEffect}
          beachSand={visualEffects.beach_sand_enabled}
          vessels={visualEffects.vessels_enabled}
          dayNightMode={visualEffects.day_night_mode}
          rainMode={visualEffects.rain_mode}
          cloudsBirds={visualEffects.clouds_birds_enabled}
        />
        <div className="auth-backdrop" />
        <div className="auth-layout">
          <section className="auth-intro" aria-labelledby="auth-hero-title">
            <div className="auth-brand">
              <div className="logo" aria-hidden="true"><BrandMark /></div>
              <div><strong>SENTINELFORGE <span>X</span></strong><small>INTELLIGENCE BEYOND DETECTION</small></div>
            </div>
            <div className="eyebrow">DEPENDENCY SECURITY WORKSPACE</div>
            <h1 id="auth-hero-title">Know what ships with your <span>software.</span></h1>
            <p className="auth-intro-copy">Review resolved dependencies and local source checks, with a clear boundary around what SentinelForge reads and retains.</p>
            <ul className="auth-feature-list">
              <li><span className="auth-feature-mark" aria-hidden="true">01</span><span><b>Automatic discovery</b><small>Find supported dependency files and source code in project folders.</small></span></li>
              <li><span className="auth-feature-mark" aria-hidden="true">02</span><span><b>Evidence, not guesses</b><small>Match resolved packages and run bounded local source checks.</small></span></li>
              <li><span className="auth-feature-mark" aria-hidden="true">03</span><span><b>Case-focused history</b><small>Source content and clean inventories are not retained; findings are.</small></span></li>
            </ul>
            <div className="auth-trust-line"><NavIcon name="shield" size={14} className="nav-icon" /> Defensive review · Authorized projects only</div>
          </section>
          <section className="auth-card" aria-labelledby="login-title">
            <div className="auth-brand auth-form-brand">
              <div className="logo" aria-hidden="true"><BrandMark /></div>
              <div><strong>SENTINELFORGE <span>X</span></strong><small>SECURE OPERATIONS</small></div>
            </div>
            <div className="auth-card-tools">
              <div className="eyebrow">SECURE OPERATIONS PORTAL</div>
              <button type="button" className="secondary auth-theme-toggle" onClick={toggleTheme} aria-label={`Appearance: ${theme}. Activate to change appearance.`} title="Cycle system, light, dark, and high-contrast appearances">
                <NavIcon name={themeIconName(theme)} size={14} className="nav-icon" />
                <span>{theme === 'contrast' ? 'High contrast' : theme}</span>
              </button>
            </div>
            <h2 id="login-title">Welcome back.</h2>
            <p className="muted">Sign in to your SentinelForge X workspace.</p>
            <form className="stack auth-form" onSubmit={login}>
              <label>Username<input value={loginForm.username} onChange={(e) => setLoginForm({ ...loginForm, username: e.target.value })} autoComplete="username" placeholder="Enter your username" required /></label>
              <label>Password
                <div className="password-field">
                  <input type={showPassword ? 'text' : 'password'} value={loginForm.password} onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })} autoComplete="current-password" placeholder="Enter your password" required />
                  <button type="button" className="secondary" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword((value) => !value)}>
                    <NavIcon name={showPassword ? 'eyeOff' : 'eye'} size={15} className="nav-icon" />
                    <span>{showPassword ? 'Hide' : 'Show'}</span>
                  </button>
                </div>
              </label>
              {authError && <p className="error" role="alert">{authError}</p>}
              <button type="submit" disabled={busy}>
                <NavIcon name="lock" size={15} className="nav-icon" />
                <span>{busy ? 'Signing in...' : 'Sign in securely'}</span>
              </button>
            </form>
            <p className="auth-session-note"><NavIcon name="clock" size={14} className="nav-icon" /> Sessions end after 15 minutes of inactivity.</p>
          </section>
        </div>
      </div>
    );
  }

  const result = job?.result;
  const reportReady = result && typeof result.checked === 'number' && !result.error;
  const workspaceView = WORKSPACE_VIEWS[active];
  const packageFindings = (result?.packages || []).filter((item) =>
    ['matched', 'potential_match', 'unavailable'].includes(item.state));
  const packageInventory = result?.package_inventory || [];
  const normalizedInventorySearch = inventorySearch.trim().toLowerCase();
  const filteredPackageInventory = packageInventory.filter((item) => {
    const matchesFilter = inventoryFilter === 'all'
      || (inventoryFilter === 'packages' && ['third_party_package', 'ambiguous_distribution_mapping'].includes(item.kind))
      || (inventoryFilter === 'standard' && item.kind === 'standard_library')
      || (inventoryFilter === 'local' && item.kind === 'local_project_module')
      || (inventoryFilter === 'unresolved' && (item.kind === 'unresolved_import' || (item.declared && !item.version)));
    const searchable = [
      item.name, item.ecosystem, item.kind, item.classification, item.mapping_confidence,
      ...(item.imported_modules || []),
      ...(item.declarations || []).flatMap((declaration) => [declaration.file, declaration.constraint, declaration.status]),
      ...(item.source_references || []).map((reference) => reference.file),
    ].filter(Boolean).join(' ').toLowerCase();
    return matchesFilter && (!normalizedInventorySearch || searchable.includes(normalizedInventorySearch));
  });
  const inventorySummary = result?.package_inventory_summary || {};
  const caseFindings = caseHistory.flatMap((assessment) => (assessment.result?.packages || []).flatMap((packageFinding) =>
    (packageFinding.advisories || []).map((advisory) => ({ assessment, packageFinding, advisory }))));
  const sourceCaseFindings = caseHistory.flatMap((assessment) => [
    ...(assessment.result?.source_findings || []),
    ...(assessment.result?.configuration_findings || []),
  ].map((finding) => ({ assessment, finding })));
  const normalizeSeverityBucket = (raw = '') => {
    const value = String(raw).toLowerCase();
    if (['critical', 'high'].includes(value)) return 'high';
    if (value === 'medium') return 'medium';
    if (value === 'low') return 'low';
    return 'unknown';
  };
  const allSeverityBuckets = [
    ...caseFindings.map(({ advisory: item }) => normalizeSeverityBucket(item.severity)),
    ...sourceCaseFindings.map(({ finding }) => normalizeSeverityBucket(finding.severity)),
  ];
  const vulnCounts = {
    all: allSeverityBuckets.length,
    high: allSeverityBuckets.filter((b) => b === 'high').length,
    medium: allSeverityBuckets.filter((b) => b === 'medium').length,
    low: allSeverityBuckets.filter((b) => b === 'low').length,
    unknown: allSeverityBuckets.filter((b) => b === 'unknown').length,
  };
  const normalizedVulnSearch = vulnSearch.trim().toLowerCase();
  const filteredCaseFindings = caseFindings.filter(({ assessment, packageFinding, advisory: item }) => {
    const bucket = normalizeSeverityBucket(item.severity);
    const matchesSeverity = vulnFilter === 'all' || bucket === vulnFilter;
    const text = `${item.id} ${packageFinding.name} ${packageFinding.ecosystem} ${item.source} ${assessment.id}`.toLowerCase();
    return matchesSeverity && (!normalizedVulnSearch || text.includes(normalizedVulnSearch));
  });
  const filteredSourceFindings = sourceCaseFindings.filter(({ assessment, finding }) => {
    const bucket = normalizeSeverityBucket(finding.severity);
    const matchesSeverity = vulnFilter === 'all' || bucket === vulnFilter;
    const text = `${finding.rule_id} ${finding.title} ${finding.file} ${finding.message} ${assessment.id}`.toLowerCase();
    return matchesSeverity && (!normalizedVulnSearch || text.includes(normalizedVulnSearch));
  });
  const filteredCaseHistory = caseHistory.filter((assessment) => {
    const status = String(assessment.status || '').toLowerCase();
    if (historyFilter === 'completed') return status === 'completed';
    if (historyFilter === 'warning') return status !== 'completed';
    return true;
  });
  const liveNotifications = [
    ...(user?.must_change_password ? [{
      id: 'pwd-reset',
      category: 'alert',
      tone: 'warn',
      icon: 'lock',
      title: 'Bootstrap password change required',
      detail: 'Update your initial administrator password before continuing normal operations.',
      time: 'Action needed',
      actionLabel: 'Open profile',
      target: 'profile',
    }] : []),
    ...(!health ? [{
      id: 'backend-offline',
      category: 'alert',
      tone: 'high',
      icon: 'alert',
      title: 'Backend health check unavailable',
      detail: 'The dashboard could not reach the local SentinelForge API on port 8000.',
      time: 'Live status',
      actionLabel: 'Overview',
      target: 'overview',
    }] : []),
    ...(result?.unavailable > 0 ? [{
      id: 'osv-unavailable',
      category: 'alert',
      tone: 'warn',
      icon: 'history',
      title: `${result.unavailable} advisory lookup(s) unavailable`,
      detail: 'Unreachable dependencies were not marked clean. Retry from the assessment view while the live report is cached.',
      time: 'Current run',
      actionLabel: 'Review run',
      target: 'assessment',
    }] : []),
    ...caseFindings.slice(0, 8).map(({ assessment, packageFinding, advisory: item }, idx) => ({
      id: `dep-${assessment.id}-${item.id}-${idx}`,
      category: 'finding',
      tone: ['critical', 'high'].includes(String(item.severity || '').toLowerCase()) ? 'high' : 'warn',
      icon: 'vulnerabilities',
      title: `${item.id} · ${packageFinding.name} ${packageFinding.version}`,
      detail: `${packageFinding.ecosystem} · ${item.severity || 'unknown'} severity match in case ${assessment.id.slice(0, 8)}.`,
      time: new Date(assessment.created * 1000).toLocaleDateString(),
      actionLabel: 'Explore',
      target: 'vulnerabilities',
    })),
    ...sourceCaseFindings.slice(0, 6).map(({ assessment, finding }, idx) => ({
      id: `src-${assessment.id}-${finding.rule_id}-${idx}`,
      category: 'finding',
      tone: ['critical', 'high'].includes(String(finding.severity || '').toLowerCase()) ? 'high' : 'info',
      icon: 'alert',
      title: `${finding.title} (${finding.rule_id})`,
      detail: `${finding.file}:${finding.line} · ${finding.severity} heuristic finding in case ${assessment.id.slice(0, 8)}.`,
      time: new Date(assessment.created * 1000).toLocaleDateString(),
      actionLabel: 'Explore',
      target: 'vulnerabilities',
    })),
    ...events.slice(-8).reverse().map((item) => ({
      id: `evt-${item.seq}`,
      category: 'event',
      tone: 'info',
      icon: 'activity',
      title: `[${item.agent}] Live workflow event`,
      detail: item.message,
      time: new Date(item.at * 1000).toLocaleTimeString(),
      actionLabel: 'Overview',
      target: 'overview',
    })),
  ];
  const notificationBadgeCount = liveNotifications.filter((item) => item.category === 'alert' || item.tone === 'high').length;
  const filteredNotifications = liveNotifications.filter((item) => alertFilter === 'all' || item.category === alertFilter);
  const effectiveReportScope = reportScope === 'current' && !result ? 'history' : reportScope;
  const generatedReport = collectReportData({
    scope: effectiveReportScope,
    activeJob: job,
    caseHistory,
    selectedCaseId: selectedReportCase || caseHistory[0]?.id || '',
  });
  const markdownPreview = buildMarkdownReport(generatedReport);
  const reportTotalFindings = generatedReport.summary.severity_counts.critical
    + generatedReport.summary.severity_counts.high
    + generatedReport.summary.severity_counts.medium
    + generatedReport.summary.severity_counts.low
    + generatedReport.summary.severity_counts.unknown;
  const reportHighTotal = generatedReport.summary.severity_counts.critical + generatedReport.summary.severity_counts.high;
  const reportStamp = new Date().toISOString().slice(0, 10);

  async function copyMarkdownBrief() {
    try {
      await navigator.clipboard.writeText(markdownPreview);
      setReportNotice('Markdown brief copied to clipboard.');
    } catch {
      setReportNotice('Clipboard permission unavailable; use Download Markdown instead.');
    }
  }

  function resetLocalPreferences() {
    setTheme('system');
    setSummerEffect(true);
    setSidebarCollapsed(false);
    try {
      window.localStorage.removeItem('sentinelforge-theme');
      window.localStorage.removeItem('sentinelforge-summer');
      setSettingsNotice('Local appearance and layout preferences reset to defaults.');
    } catch {
      setSettingsNotice('Preferences reset for this session.');
    }
  }
  const activeNavigation = NAV.find((item) => item[1] === active);
  const activeGroup = NAV_GROUPS.find((group) => group.items.some((item) => item[1] === active));
  const normalizedCommandQuery = commandQuery.trim().toLowerCase();
  const matchingPages = NAV.filter(([label, id]) => `${label} ${id}`.toLowerCase().includes(normalizedCommandQuery));
  const matchingCases = caseHistory.filter((assessment) => {
    const searchable = [
      assessment.id,
      assessment.kind,
      assessment.status,
      ...(assessment.result?.packages || []).flatMap((finding) => [
        finding.name,
        finding.ecosystem,
        ...(finding.advisories || []).map((item) => `${item.id} ${item.severity}`),
      ]),
      ...(assessment.result?.source_findings || []).flatMap((finding) => [
        finding.rule_id,
        finding.title,
        finding.file,
      ]),
    ].join(' ').toLowerCase();
    return searchable.includes(normalizedCommandQuery);
  }).slice(0, 5);

  return (
    <div className={`shell${sidebarCollapsed ? ' sidebar-collapsed' : ''}${mobileNavOpen ? ' mobile-nav-open' : ''}`} data-theme={theme}>
      <SummerBackdrop
        showSky={summerEffect}
        beachSand={visualEffects.beach_sand_enabled}
        vessels={visualEffects.vessels_enabled}
        dayNightMode={visualEffects.day_night_mode}
        rainMode={visualEffects.rain_mode}
        cloudsBirds={visualEffects.clouds_birds_enabled}
      />
      <SmoothScroll />
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <aside aria-label="Workspace navigation">
        <div className="brand"><div className="logo" aria-hidden="true"><BrandMark /></div><div>SENTINEL<span>FORGE</span><small>INTELLIGENCE BEYOND DETECTION</small></div></div>
        <nav id="workspace-navigation" aria-label="Main navigation">
          {NAV_GROUPS.map((group) => <div className="nav-group" key={group.label}>
            <span className="nav-group-label">{group.label}</span>
            {group.items.map(([label, id]) => (
              <button type="button" key={id} title={sidebarCollapsed ? label : undefined} aria-label={label} className={active === id ? 'nav-active' : ''} aria-current={active === id ? 'page' : undefined} onClick={() => { setError(''); setMobileNavOpen(false); setActive(id); }}>
                <NavIcon name={id} size={16} className="nav-icon" />
                <span className="nav-text">{label}</span>
                {id === 'notifications' && notificationBadgeCount > 0 && (
                  <span className="nav-badge" aria-label={`${notificationBadgeCount} active alert${notificationBadgeCount === 1 ? '' : 's'}`}>{notificationBadgeCount}</span>
                )}
              </button>
            ))}
          </div>)}
        </nav>
        <div className="sidefoot">
          <div className="user-avatar" aria-hidden="true">{user.username.slice(0, 2).toUpperCase()}</div>
          <div className="user-meta"><strong>{user.username}</strong><small>{user.role}</small></div>
          <button type="button" className="secondary signout-button" onClick={logout} aria-label="Sign out" title="Sign out">
            <NavIcon name="logout" size={15} className="nav-icon" />
          </button>
        </div>
      </aside>

      <main id="main-content" tabIndex="-1">
        <div className="workspace-toolbar">
          <div className="toolbar-left">
            <button type="button" className="secondary toolbar-nav-toggle" aria-label={mobileNavOpen ? 'Close navigation' : 'Toggle navigation'} aria-controls="workspace-navigation" aria-expanded={mobileViewport ? mobileNavOpen : !sidebarCollapsed} onClick={toggleNavigation}>
              <NavIcon name={mobileNavOpen ? 'close' : mobileViewport ? 'menu' : 'sidebar'} size={15} className="nav-icon" />
              <span className="toolbar-button-label">{mobileNavOpen ? 'Close' : 'Sidebar'}</span>
            </button>
            <div className="breadcrumbs" aria-label="Breadcrumb"><span>{activeGroup?.label || 'WORKSPACE'}</span><span className="crumb-sep" aria-hidden="true">/</span><strong>{activeNavigation?.[0] || 'Overview'}</strong></div>
          </div>
          <div className="toolbar-actions">
            <button ref={searchTrigger} type="button" className="secondary search-trigger" onClick={() => { setCommandQuery(''); setCommandOpen(true); }} aria-keyshortcuts="Control+K Meta+K">
              <span className="search-trigger-label"><NavIcon name="search" size={14} className="nav-icon" /><span>Search workspace</span></span>
              <kbd>Ctrl K</kbd>
            </button>
            <button type="button" className="secondary theme-toggle" onClick={toggleTheme} aria-label={`Appearance: ${theme}. Activate to change appearance.`} title="Cycle system, light, dark, and high-contrast appearances">
              <NavIcon name={themeIconName(theme)} size={14} className="nav-icon" />
              <span className="theme-toggle-text">{theme === 'contrast' ? 'High contrast' : theme}</span>
            </button>
          </div>
        </div>
        <div className="workspace-content">
        {error && (
          <div className="error" role="alert">
            <span className="error-text"><NavIcon name="alert" size={15} className="nav-icon" /><span>{error}</span></span>
            <button type="button" className="secondary error-dismiss" onClick={() => setError('')} aria-label="Dismiss error" title="Dismiss error">
              <NavIcon name="close" size={14} />
            </button>
          </div>
        )}

        <MotionPage key={active}>
        {active === 'overview' && <>
          <header className="overview-header">
            <div>
              <div className="eyebrow">DEFENSIVE SECURITY / CONTROL PLANE</div>
              <h1>Security operations<span>.</span></h1>
              <p>Real advisory intelligence, authorized assessments, and evidence-based remediation.</p>
              <div className="hero-actions">
                <button type="button" onClick={() => setActive('assessment')}><NavIcon name="assessment" size={14} className="nav-icon" />Start assessment</button>
                <button type="button" className="secondary" onClick={() => setActive('intel')}><NavIcon name="intel" size={14} className="nav-icon" />Search advisories</button>
                <button type="button" className="secondary" onClick={() => { setCommandQuery(''); setCommandOpen(true); }}><NavIcon name="search" size={14} className="nav-icon" /><span>Jump to…</span><kbd>Ctrl K</kbd></button>
              </div>
            </div>
            <div className="overview-visual">
              <div className="hero-telemetry">
                <div className="status"><i className={health ? '' : 'off'} />{health ? 'SYSTEM ONLINE' : 'SYSTEM OFFLINE'}</div>
                <div className="hero-telemetry-row"><small>OPERATOR</small><b>{user.username}</b></div>
                <div className="hero-telemetry-row"><small>RETAINED CASES</small><b>{historyLoading && !historyLoaded ? '…' : caseHistory.length}</b></div>
              </div>
              <div className="signal-graphic" aria-hidden="true"><span /><span /><span /></div>
            </div>
          </header>
          <div className="notice"><strong>AUTHORIZED USE</strong><span>Assess only systems and inventories you own or are explicitly authorized to review.</span></div>
          <div className="metrics">
            {[
              ['PACKAGES', result?.checked, true, 'neutral', 'package', 'CHECKED IN RUN'],
              ['MATCHES', result?.matched, true, result?.matched > 0 ? 'alert' : 'neutral', 'alert', 'ADVISORY HITS'],
              ['UNAVAILABLE', result?.unavailable, true, result?.unavailable > 0 ? 'warn' : 'neutral', 'history', 'UNREACHABLE'],
              ['LATENCY', result?.elapsed_ms, true, 'neutral', 'clock', 'ASSESSMENT MS'],
              ['BACKEND RSS', resources ? Math.round(resources.rss_bytes / 1048576) + ' MiB' : null, false, 'live', 'server', 'LIVE MEMORY'],
              ['CPU TIME', resources ? resources.cpu_seconds.toFixed(2) + ' s' : null, false, 'live', 'cpu', 'LIVE CPU'],
            ].map(([label, value, assessmentMetric, tone, icon, liveCaption]) => {
              const isEmpty = assessmentMetric && !result;
              const shown = assessmentMetric
                ? !result ? 'Not run' : result.error ? 'Failed' : value ?? '—'
                : value ?? '—';
              const caption = assessmentMetric
                ? reportReady ? liveCaption : result?.error ? 'CHECK STATUS' : 'RUN A SCAN'
                : liveCaption;
              const toneClass = tone === 'alert' ? ' metric-alert' : tone === 'warn' ? ' metric-warn' : tone === 'live' ? ' metric-live' : '';
              return (
                <section className={`metric${isEmpty || result?.error ? ' metric-status-text' : ''}${toneClass}`} key={label}>
                  <div className="metric-top">
                    <small>{label}</small>
                    <span className="metric-icon" aria-hidden="true"><NavIcon name={icon} size={13} /></span>
                  </div>
                  <b><AnimatedValue value={shown} /></b>
                  <span className={!assessmentMetric ? 'metric-caption-live' : ''}>{caption}</span>
                </section>
              );
            })}
          </div>
          {historyLoading && <div className="inline-loading"><LottieLoader label="Loading retained case history" /><span>Loading retained case history…</span></div>}
          {caseHistory.length > 0 && <PixiCaseTimeline cases={caseHistory} theme={theme} />}
          {result?.error && <p className="error" role="alert">{result.error}. Assessment metrics are unavailable for this run.</p>}
          {!result ? (
            <div className="bento-grid">
              <section className="panel">
                <small>NO ASSESSMENT YET</small>
                <h2>Start your first review</h2>
                <p className="muted">Upload a project to run independent dependency, advisory, source, and configuration checks. “Unavailable” marks unreachable lookups, not an offline dashboard.</p>
                <ol className="workflow-steps">
                  {[
                    ['01', 'Upload folder or ZIP', 'Supports manifests, lockfiles, SBOMs, and source files.', 'assessment'],
                    ['02', 'Independent check stages', 'OSV queries resolved versions; source stays strictly local.', 'assessment'],
                    ['03', 'Evidence-based review', 'Confirmed lockfile hits stay separate from unresolved items.', 'vulnerabilities'],
                  ].map(([num, title, desc, target]) => (
                    <li key={num}>
                      <button type="button" className="workflow-step" onClick={() => { setError(''); setActive(target); }}>
                        <span className="workflow-step-num">{num}</span>
                        <div><b>{title}</b><small>{desc}</small></div>
                        <span className="workflow-step-arrow" aria-hidden="true"><NavIcon name="arrowRight" size={13} /></span>
                      </button>
                    </li>
                  ))}
                </ol>
              </section>
              <section className="panel">
                <small>LIVE WORKFLOW</small>
                <h2>Assessment activity</h2>
                {busy && <ScanProgress />}
                <div className="terminal">
                  <div className="termhead"><span className="termhead-title"><span className="termhead-dots" aria-hidden="true"><i /><i /><i /></span><span className="termhead-dot" aria-hidden="true" />LIVE EVENT STREAM</span><span>{events.length} {events.length === 1 ? 'EVENT' : 'EVENTS'}</span></div>
                  <div className="term-body" ref={log}>{events.length ? events.map((item) => <p key={item.seq}><time>{new Date(item.at * 1000).toLocaleTimeString()}</time> <strong>[{item.agent}]</strong> {item.message}</p>) : <p className="muted">No active assessment events. Upload a project to stream live stage output.</p>}</div>
                </div>
              </section>
            </div>
          ) : (
            <section className="panel">
              <small>LIVE WORKFLOW</small><h2>Assessment activity</h2>
              {busy && <ScanProgress />}
              <div className="terminal">
                <div className="termhead"><span className="termhead-title"><span className="termhead-dots" aria-hidden="true"><i /><i /><i /></span><span className="termhead-dot" aria-hidden="true" />LIVE EVENT STREAM</span><span>{events.length} {events.length === 1 ? 'EVENT' : 'EVENTS'}</span></div>
                <div className="term-body" ref={log}>{events.length ? events.map((item) => <p key={item.seq}><time>{new Date(item.at * 1000).toLocaleTimeString()}</time> <strong>[{item.agent}]</strong> {item.message}</p>) : <p className="muted">No active assessment events. Upload a project to stream live stage output.</p>}</div>
              </div>
            </section>
          )}
        </>}

        {active === 'assessment' && (() => {
          const discoveredExternal = (result?.package_inventory || []).filter((item) =>
            ['third_party_package', 'ambiguous_distribution_mapping'].includes(item.kind));
          const totalFindingsCount = packageFindings.length
            + (result?.source_findings?.length || 0)
            + (result?.configuration_findings?.length || 0);
          const pipelineIssuesCount = (result?.unresolved_dependencies?.length || 0) + (result?.warnings?.length || 0);
          const uploadFormContent = (
            <>
              <p className="muted">Drop a project archive or folder—SentinelForge inspects manifests, lockfiles, source imports, HTML/CDN links, Vue/Svelte, CSS, Dockerfiles, and shell scripts locally.</p>
              <label className="consent registry-consent"><input type="checkbox" checked={metadataAuthorized} onChange={(event) => setMetadataAuthorized(event.target.checked)} /> For this upload only, authorize sending discovered package names (never source code, paths, or credentials) to official registries for public metadata.</label>
              <div
                className={`project-upload-drop${isDragging ? ' is-dragging' : ''}`}
                onDragOver={(event) => { event.preventDefault(); if (!busy && !isDragging) setIsDragging(true); }}
                onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setIsDragging(false); }}
                onDrop={dropProjectFiles}
                aria-label="Project upload drop zone"
              >
                <span className="drop-mark" aria-hidden="true"><NavIcon name="upload" size={20} /></span>
                <strong>{isDragging ? 'Release to start assessment' : 'Drop a project folder, ZIP, or supported files here'}</strong>
                <small>Folder upload preserves relative paths and automatically skips node_modules, .git, and .venv.</small>
                <div className="project-upload-options">
                  <label className="btn-file-picker"><NavIcon name="file" size={15} /><span>Choose project files</span><input type="file" multiple onChange={uploadProject} disabled={busy} /></label>
                  <label className="btn-file-picker secondary"><NavIcon name="folder" size={15} /><span>Choose project folder</span><input type="file" webkitdirectory="" onChange={uploadProject} disabled={busy} /></label>
                </div>
                <div className="upload-limits" aria-label="Upload limits">
                  <span className="chip">5 MiB upload max</span>
                  <span className="chip">500 entries max</span>
                  <span className="chip">Folder · ZIP · Manifests · Source</span>
                </div>
              </div>
              {uploadResult && <div className="upload-detected"><b>Discovery preview</b>{uploadDiscovery && <span className="state">{uploadDiscovery.recognized_files} files · {uploadDiscovery.manifest_files} manifests · {uploadSourceCount} source files · {uploadDiscovery.skipped_files} skipped</span>}{uploadDiscovery?.languages && <span className="muted">Languages: {Object.keys(uploadDiscovery.languages).join(', ') || 'none detected'}</span>}{uploadResult.length ? uploadResult.map((item) => <span className="state" key={item.file}>{item.file} · {item.ecosystem}</span>) : <span className="muted">No dependency manifests detected. Full file-level discovery will run.</span>}</div>}
              {busy && !aiExplaining && <div className="inline-loading"><LottieLoader label="Project security checks are running" /><span>Discovering files, analyzing source and dependencies. Partial results stay available if a stage is limited.</span></div>}
              {busy && !aiExplaining && <ScanProgress />}
            </>
          );
          return <>
            <header><div><div className="eyebrow">01 / PROJECT ASSESSMENT</div><h1>New assessment<span>.</span></h1><p>Upload any project folder or ZIP to analyze dependencies, embedded packages, source checks, and configurations.</p></div></header>
            {result ? (
              <details className="upload-collapse">
                <summary>
                  <span className="upload-collapse-title"><NavIcon name="upload" size={15} className="nav-icon" />Scan another project folder or ZIP</span>
                  <span className="state">Expand upload</span>
                </summary>
                <div className="upload-collapse-body">{uploadFormContent}</div>
              </details>
            ) : (
              <section className="panel"><small>AUTOMATIC PROJECT SCAN</small><h2>Scan dependencies and source code</h2>{uploadFormContent}</section>
            )}
            {result && <section className="panel assessment-result">
              <div className="assessment-result-heading">
                <div><small>ASSESSMENT RESULT</small><h2 style={{ marginTop: 2 }}>{result.status || 'Assessment completed'}</h2></div>
                <div className="actions" style={{ marginTop: 0 }}>
                  <span className={`assessment-status ${result.status === 'Completed' ? 'status-complete' : 'status-warning'}`}>{result.status || 'Completed'}</span>
                  {result.unavailable > 0 && <button className="secondary" type="button" disabled={busy} onClick={retryAdvisories}>Retry lookups</button>}
                  <button type="button" className="secondary" onClick={() => { setReportScope('current'); setActive('reports'); }}><NavIcon name="reports" size={14} className="nav-icon" />Export</button>
                </div>
              </div>
              {result.discovery && <div className="assessment-stats"><span><b>{result.discovery.recognized_files}</b> files analyzed</span><span><b>{result.discovery.manifest_files}</b> manifests</span><span><b>{result.discovery.lockfiles}</b> lockfiles</span><span><b>{result.source_scanned_files || 0}</b> source scanned</span><span><b>{result.checked || 0}</b> OSV checks</span><span><b>{result.elapsed_ms ?? 0}</b> ms</span></div>}

              <div className="result-tabs" role="tablist" aria-label="Assessment result sections">
                {[
                  ['summary', 'Summary', aiExplanation ? 'AI' : null],
                  ['findings', 'Findings', totalFindingsCount],
                  ['packages', 'Packages', discoveredExternal.length],
                  ['pipeline', 'Pipeline & Warnings', result.stages?.length || 0],
                ].map(([key, label, count]) => (
                  <button
                    type="button"
                    role="tab"
                    aria-selected={resultTab === key}
                    key={key}
                    className={`result-tab${resultTab === key ? ' is-active-tab' : ''}`}
                    onClick={() => setResultTab(key)}
                  >
                    {label}
                    {count !== null && <span className="tab-count">{count}</span>}
                  </button>
                ))}
              </div>

              {resultTab === 'summary' && <>
                <div className="summary-highlights">
                  <button type="button" className="summary-highlight" onClick={() => setResultTab('findings')}>
                    <small>SECURITY FINDINGS</small>
                    <b>{totalFindingsCount}</b>
                    <span>{result.matched || 0} confirmed · {result.potential_matches || 0} potential · {(result.source_findings?.length || 0) + (result.configuration_findings?.length || 0)} local</span>
                  </button>
                  <button type="button" className="summary-highlight" onClick={() => setResultTab('packages')}>
                    <small>PACKAGES DISCOVERED</small>
                    <b>{discoveredExternal.length}</b>
                    <span>From manifests, imports, HTML/CDN, & configs</span>
                  </button>
                  <button type="button" className="summary-highlight" onClick={() => setResultTab('pipeline')}>
                    <small>UNRESOLVED & WARNINGS</small>
                    <b>{pipelineIssuesCount}</b>
                    <span>{result.unavailable || 0} unavailable lookups · {result.stages?.length || 0} stages</span>
                  </button>
                </div>

                <div className="ai-card">
                  <div className="ai-card-header">
                    <div className="ai-card-meta">
                      <span className="ai-card-icon" aria-hidden="true"><NavIcon name="assistant" size={16} /></span>
                      <div>
                        <b>AI Explanation</b>
                        <small>Explains whether observed evidence looks risky or harmless, key loopholes, blind spots, and what to fix first. Source code, paths & credentials are excluded.</small>
                      </div>
                    </div>
                    <button type="button" disabled={busy || !aiAuthorized} onClick={explainAssessment}>
                      <NavIcon name="assistant" size={14} className="nav-icon" />
                      {aiExplaining ? 'Generating…' : aiExplanation ? 'Regenerate' : 'Explain results with AI'}
                    </button>
                  </div>
                  <label className="consent ai-card-consent">
                    <input type="checkbox" checked={aiAuthorized} onChange={(event) => setAIAuthorized(event.target.checked)} />
                    <span>I authorize sending a limited summary of verified findings and unresolved dependency names/constraints to the configured AI provider.</span>
                  </label>
                  {aiExplaining && (
                    <div className="ai-loading-state">
                      <LottieLoader label="Generating AI explanation" />
                      <span>Asking your configured AI provider for a concise security explanation…</span>
                    </div>
                  )}
                  {aiExplanation && !aiExplaining && (
                    <div className="ai-explanation-output">
                      <div className="ai-output-header">
                        <small>{aiExplanation.source}</small>
                        <div className="ai-output-actions">
                          <button type="button" className="secondary" onClick={async () => { try { await navigator.clipboard.writeText(aiExplanation.text); setAIExplainCopied(true); window.setTimeout(() => setAIExplainCopied(false), 2000); } catch {} }}>
                            {aiExplainCopied ? 'Copied!' : 'Copy'}
                          </button>
                          <button type="button" className="secondary" onClick={() => setActive('assistant')}>Open in AI assistant</button>
                          <button type="button" className="secondary" onClick={() => setAIExplanation(null)}>Dismiss</button>
                        </div>
                      </div>
                      <div className="ai-output-body">
                        <FormattedText text={aiExplanation.text} />
                      </div>
                    </div>
                  )}
                </div>
              </>}

              {resultTab === 'findings' && <>
                {packageFindings.length > 0 && <><h3 className="subheading">Dependency advisory matches and unavailable checks</h3>{packageFindings.map((item, index) => <div className="finding" key={`${item.ecosystem}-${item.name}-${index}`}><span className={`severity ${item.state === 'potential_match' ? 'medium' : item.state === 'unavailable' ? 'unknown' : 'high'}`}>{item.state === 'potential_match' ? 'POTENTIAL' : item.state === 'unavailable' ? 'UNAVAILABLE' : 'CONFIRMED'}</span><div><b>{item.name} {item.version}</b><small>{item.ecosystem} · {item.version_basis === 'lockfile' ? 'resolved lockfile version' : 'declared exact version; installation not confirmed'}</small>{item.advisories?.map((entry) => <p key={entry.id}><a href={entry.url} target="_blank" rel="noreferrer">{entry.id}</a> · {entry.severity} · {entry.source}</p>)}{item.state === 'unavailable' && <p className="muted">Advisory lookup did not complete; this dependency is not marked clean.</p>}</div></div>)}</>}
                {result.source_findings?.length > 0 && <><h3 className="subheading">Local source findings</h3>{result.source_findings.map((finding, index) => <div className="finding" key={`${finding.rule_id}-${finding.file}-${finding.line}-${index}`}><span className={`severity ${['critical', 'high'].includes(finding.severity) ? 'high' : finding.severity === 'medium' ? 'medium' : 'low'}`}>{finding.severity}</span><div><b>{finding.title}</b><small>{finding.file}:{finding.line} · {finding.rule_id}</small><p className="muted">{finding.message}</p><p className="muted">Recommendation: {finding.recommendation}</p></div></div>)}</>}
                {result.configuration_findings?.length > 0 && <><h3 className="subheading">Configuration findings</h3>{result.configuration_findings.map((finding, index) => <div className="finding" key={`${finding.rule_id}-${finding.file}-${finding.line}-${index}`}><span className={`severity ${finding.severity === 'high' ? 'high' : 'medium'}`}>{finding.severity}</span><div><b>{finding.title}</b><small>{finding.file}:{finding.line} · {finding.rule_id}</small><p className="muted">{finding.message}</p><p className="muted">Recommendation: {finding.recommendation}</p></div></div>)}</>}
                {totalFindingsCount === 0 && <p className="muted">{result.checked > 0 ? 'No known advisory matches or local source findings were reported. This does not guarantee that the project is secure.' : 'No findings were reported. Check the Packages and Pipeline tabs for discovered candidates and limitations.'}</p>}
              </>}

              {resultTab === 'packages' && <>
                {discoveredExternal.length > 0 ? (
                  <>
                    <div className="inventory-heading" style={{ marginBottom: 8 }}>
                      <p className="muted" style={{ margin: 0 }}>Showing {Math.min(discoveredExternal.length, 40)} of {discoveredExternal.length} discovered external package candidates.</p>
                      <button type="button" className="secondary" onClick={() => { setInventoryFilter('packages'); setActive('inventory'); }}>Open full inventory</button>
                    </div>
                    {discoveredExternal.slice(0, 40).map((item, index) => (
                      <div className="finding" key={`inv-${item.ecosystem}-${item.name}-${index}`}>
                        <span className={`severity ${item.version ? 'low' : 'unknown'}`}>{item.ecosystem || 'pkg'}</span>
                        <div>
                          <b>{item.name}{item.version ? ` ${item.version}` : ''}</b>
                          <small>{item.classification} · {item.version_evidence}</small>
                          {item.source_references?.length > 0 && (
                            <p className="muted">Found in: {item.source_references.slice(0, 4).map((ref) => `${ref.file}:${ref.line}`).join(', ')}{item.source_references.length > 4 ? ` (+${item.source_references.length - 4} more)` : ''}</p>
                          )}
                        </div>
                      </div>
                    ))}
                  </>
                ) : (
                  <p className="muted">No external packages were discovered from manifests, source imports, HTML/CDN links, or configs.</p>
                )}
              </>}

              {resultTab === 'pipeline' && <>
                {result.stages?.length > 0 && <div className="assessment-stage-grid" aria-label="Assessment stages">{result.stages.map((stage) => { const tone = stageTone(stage.status); return <div className="assessment-stage" key={stage.name}><span className={`stage-indicator ${tone}`} aria-hidden="true" /><div><b>{stage.name}</b><small className={tone}>{stage.status}</small><p>{stage.detail}</p></div></div>; })}</div>}
                {result.unresolved_dependencies?.length > 0 && <details className="assessment-details" open><summary>{result.unresolved_dependencies.length} unresolved or unsupported dependency declarations</summary>{result.unresolved_dependencies.map((item, index) => <div className="finding" key={`${item.ecosystem}-${item.name}-${index}`}><span className="severity unknown">{item.status || 'VERSION UNRESOLVED'}</span><div><b>{item.name}</b><small>{item.ecosystem} · {item.constraint} · {item.file}</small>{item.reason && <p>{item.reason}</p>}</div></div>)}</details>}
                {result.dependency_reports?.length > 0 && <details className="assessment-details"><summary>Dependency file parsing details ({result.dependency_reports.length})</summary>{result.dependency_reports.map((item) => <div className="finding" key={item.file}><span className="severity unknown">{item.status}</span><div><b>{item.file}</b><small>{item.ecosystem} · {item.resolved_count} resolved · {item.unresolved_count} unresolved</small>{item.warnings?.map((warning, index) => <p key={index} className="muted">{warning}</p>)}{item.error && <p className="muted">{item.error}</p>}</div></div>)}</details>}
                {result.warnings?.length > 0 && <details className="assessment-details"><summary>Assessment limitations and warnings ({result.warnings.length})</summary>{result.warnings.map((warning, index) => <p className="state" key={index} style={{ marginTop: 6 }}>{typeof warning === 'string' ? warning : `${warning.file}: ${warning.message}`}</p>)}</details>}
              </>}

              {result.error && <p className="error" role="alert" style={{ marginTop: 14 }}>{result.error}</p>}
              <p className="muted retention-note">Source contents are processed locally and not retained. Case history stores vulnerability metadata, finding locations, stage summaries and aggregate counts.</p>
            </section>}
          </>;
        })()}

        {active === 'website' && <>
          <header><div><div className="eyebrow">AUTHORIZED WEBSITE SECURITY</div><h1>Passive assessment<span>.</span></h1><p>Response headers, TLS, cookies, mixed content and publicly observable configuration only.</p></div></header>
          <section className="panel"><small>TARGET ENDPOINT</small><h2>Inspect a public URL</h2><form className="stack" onSubmit={submitWebsite}><label className="field-label">Website URL<input required type="url" value={websiteUrl} onChange={(e) => setWebsiteUrl(e.target.value)} placeholder="https://authorized.example.com" /></label><label className="consent"><input type="checkbox" checked={websiteAuthorized} onChange={(e) => setWebsiteAuthorized(e.target.checked)} /> I own or am authorized to assess this domain.</label><button disabled={busy || !websiteAuthorized}><NavIcon name="website" size={14} className="nav-icon" />Assess website</button></form></section>
          {websiteResult && <section className="panel"><small>RESULT</small><h2>{websiteResult.url}</h2>{websiteResult.findings.map((finding) => <div className="finding" key={finding.check}><span className={'severity ' + (finding.status === 'pass' ? 'low' : 'medium')}>{finding.status}</span><div><b>{finding.check}</b><p className="muted">{finding.detail}</p></div></div>)}<p className="muted">{websiteResult.limitations}</p></section>}
        </>}

        {active === 'intel' && <>
          <header><div><div className="eyebrow">CVE INTELLIGENCE</div><h1>Advisory lookup<span>.</span></h1><p>Retrieve live records from NVD or GitHub advisory sources.</p></div></header>
          <div className="intel-grid">
            <section className="panel"><small>SEARCH KNOWN IDENTIFIER</small><h2>Direct CVE / GHSA lookup</h2><form className="search-row" onSubmit={fetchAdvisory}><input required maxLength={64} value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder="CVE-2024-1234 or GHSA-xxxx-xxxx-xxxx" /><button disabled={busy}><NavIcon name="search" size={14} className="nav-icon" />Fetch</button></form></section>
            <section className="panel"><small>AUTOMATIC CVE DISCOVERY / LIVE NVD SEARCH</small><h2>Find advisories by package or issue</h2><form className="search-row" onSubmit={discoverAdvisories}><input required minLength={3} maxLength={120} value={cveQuery} onChange={(e) => setCVEQuery(e.target.value)} placeholder="Search e.g. OpenSSL, log4j, or CVE description" /><button disabled={busy}><NavIcon name="intel" size={14} className="nav-icon" />Search NVD</button></form><div className="quick-queries"><span>Quick fill:</span>{['openssl', 'log4j', 'requests', 'express', 'spring'].map((term) => <button type="button" className="query-chip" key={term} onClick={() => setCVEQuery(term)}>{term}</button>)}</div></section>
          </div>
          {cveSearch && <section className="panel panel-spaced"><small>NVD SEARCH RESULTS</small><h2>{cveSearch.total_results ?? cveSearch.results?.length ?? 0} matching records</h2><p className="muted">Source: {cveSearch.source} · Retrieved {cveSearch.retrieved_at ? new Date(cveSearch.retrieved_at).toLocaleString() : 'just now'}</p>{cveSearch.results?.length ? cveSearch.results.map((item) => <div className="finding" key={item.id}><span className={'severity ' + (['critical','high'].includes(item.cvss?.severity?.toLowerCase()) ? 'high' : item.cvss?.severity?.toLowerCase() === 'medium' ? 'medium' : item.cvss?.severity?.toLowerCase() === 'low' ? 'low' : 'unknown')}>{item.cvss?.severity || 'unknown'}</span><div><b>{item.id} {item.cvss?.base_score != null ? `· CVSS ${item.cvss.base_score}` : ''}</b><p>{item.summary}</p><button className="secondary" disabled={busy} onClick={() => selectDiscovered(item.id)}>Open advisory details</button></div></div>) : <p className="muted">No matching records were returned by the source.</p>}</section>}
          {advisory && <section className="panel panel-spaced"><small>AUTHORITATIVE RECORD</small><div className="advisory"><b>{advisory.id} · {advisory.source}</b><p>{advisory.summary}</p><a href={advisory.url} target="_blank" rel="noreferrer">Official advisory <NavIcon name="external" size={13} /></a></div></section>}
        </>}

        {active === 'assistant' && <>
          <header><div><div className="eyebrow">AI SECURITY ASSISTANT</div><h1>Assessment guidance<span>.</span></h1><p>Provider-backed explanations are available only after administrator configuration. Verified scanner output remains authoritative.</p></div></header>
          <section className="panel">
            <div className="terminal chat-terminal">
              <div className="termhead"><span className="termhead-title"><NavIcon name="assistant" size={13} className="nav-icon" />AI ASSISTANT</span><span>{chat.length} {chat.length === 1 ? 'MESSAGE' : 'MESSAGES'}</span></div>
              <div className="term-body">{chat.length ? chat.map((item, index) => <div className={`chat-msg${item.role === 'user' ? ' chat-msg-user' : ''}`} key={index}><span className="chat-msg-role">{item.role === 'user' ? 'YOU' : 'ASSISTANT'}</span>{item.role === 'assistant' ? <FormattedText text={item.text} /> : <p>{item.text}</p>}{item.source && <small className="chat-source">{item.source}</small>}</div>) : <p className="muted">Ask a defensive security question. Project files and credentials are not automatically attached; assessment summaries are sent only after explicit consent.</p>}</div>
            </div>
            <form className="stack stack-full" onSubmit={sendChat}><input value={chatInput} onChange={(e) => setChatInput(e.target.value)} placeholder="Ask about an assessment finding" /><label className="consent"><input type="checkbox" checked={aiAuthorized} onChange={(e) => setAIAuthorized(e.target.checked)} /> I authorize sending my question to the administrator-configured AI provider. Do not include passwords, API keys, or sensitive project data.</label><button disabled={busy || !chatInput.trim() || !aiAuthorized}>{busy ? 'Waiting for provider...' : 'Send to AI provider'}</button></form>
          </section>
        </>}

        {active === 'admin' && <>
          <header><div><div className="eyebrow">ADMINISTRATION / SYSTEM CONTROL</div><h1>Admin Panel<span>.</span></h1><p>Live account, assessment, activity and service status from the backend.</p></div><div className="admin-header-actions"><button type="button" className="secondary" disabled={adminLoading} onClick={refreshAdmin}><NavIcon name="history" size={14} className="nav-icon" />{adminLoading ? 'Refreshing…' : 'Refresh'}</button><div className="status"><i className={adminOverview ? '' : 'off'} />{adminLoading ? 'REFRESHING' : adminOverview ? 'ADMIN ACCESS' : 'UNAVAILABLE'}</div></div></header>
          {user.role !== 'Super Administrator' && user.role !== 'Administrator'
            ? <section className="panel"><h2>Administrator access required</h2><p className="muted">Your account role does not have permission to view system administration data.</p></section>
            : adminOverview && <>
              <div className="metrics">
                {[
                  ['TOTAL USERS', adminOverview.counts.users, 'users', 'ACCOUNTS'],
                  ['SESSIONS', adminOverview.counts.active_sessions, 'shield', 'ACTIVE NOW'],
                  ['ASSESSMENTS', adminOverview.counts.assessments, 'assessment', 'RETAINED'],
                  ['ACTIVE JOBS', adminOverview.counts.active_jobs, 'activity', 'RUNNING'],
                  ['AUDIT EVENTS', adminOverview.counts.audit_events, 'terminal', 'LOGGED'],
                  ['MEMORY', Math.round(adminOverview.system.rss_bytes / 1048576) + ' MiB', 'server', 'BACKEND RSS'],
                ].map(([label, value, icon, caption]) => (
                  <section className="metric metric-live" key={label}>
                    <div className="metric-top">
                      <small>{label}</small>
                      <span className="metric-icon" aria-hidden="true"><NavIcon name={icon} size={13} /></span>
                    </div>
                    <b>{value}</b>
                    <span className="metric-caption-live">{caption}</span>
                  </section>
                ))}
              </div>
              <section className="panel"><small>PLATFORM SERVICES</small><h2>System status</h2>
                <div className="services-grid">
                  <div className="service-card"><div className="service-card-meta"><span className="service-card-icon" aria-hidden="true"><NavIcon name="server" size={16} /></span><div><b>SentinelForge API</b><small>CPU time {adminOverview.system.cpu_seconds.toFixed(2)} s</small></div></div><span className="severity low">ONLINE</span></div>
                  <div className="service-card"><div className="service-card-meta"><span className="service-card-icon" aria-hidden="true"><NavIcon name="database" size={16} /></span><div><b>PostgreSQL / pgvector</b><small>{adminOverview.system.vector_store_configured ? 'Connected vector store' : 'No database URL configured'}</small></div></div><span className={'severity ' + (adminOverview.system.vector_store_configured ? 'low' : 'medium')}>{adminOverview.system.vector_store_configured ? 'READY' : 'NOT CONFIGURED'}</span></div>
                </div>
              </section>
              <section className="panel panel-spaced">
                <small>GLOBAL VISUAL EFFECTS</small>
                <h2>Coastal scene, sky & weather controls</h2>
                <p className="muted">Configure the global summer beach scene—sand dunes, ocean vessels (cruise ship, sailboat, fishing boat & lighthouse), automatic or locked Sun/Moon cycle, drifting clouds/seagulls/stars, and occasional rain. All changes apply globally and are audit-logged.</p>
                <div className="fx-control-grid">
                  <div className="service-card">
                    <div className="service-card-meta">
                      <span className="service-card-icon" aria-hidden="true"><NavIcon name="sun" size={16} /></span>
                      <div>
                        <b>Beach sand & waves</b>
                        <small>{visualEffects.beach_sand_enabled ? 'Visible globally' : 'Hidden globally'}</small>
                      </div>
                    </div>
                    <button type="button" className={visualEffects.beach_sand_enabled ? '' : 'secondary'} onClick={() => updateVisualEffects({ beach_sand_enabled: !visualEffects.beach_sand_enabled }, !visualEffects.beach_sand_enabled ? 'Beach sand enabled globally.' : 'Beach sand hidden globally.')}>
                      {visualEffects.beach_sand_enabled ? 'ON' : 'OFF'}
                    </button>
                  </div>
                  <div className="service-card">
                    <div className="service-card-meta">
                      <span className="service-card-icon" aria-hidden="true"><NavIcon name="website" size={16} /></span>
                      <div>
                        <b>Boats, cruise & lighthouse</b>
                        <small>{visualEffects.vessels_enabled ? 'Sailing globally' : 'Hidden globally'}</small>
                      </div>
                    </div>
                    <button type="button" className={visualEffects.vessels_enabled ? '' : 'secondary'} onClick={() => updateVisualEffects({ vessels_enabled: !visualEffects.vessels_enabled }, !visualEffects.vessels_enabled ? 'Ships & lighthouse enabled globally.' : 'Ships & lighthouse hidden globally.')}>
                      {visualEffects.vessels_enabled ? 'ON' : 'OFF'}
                    </button>
                  </div>
                  <div className="service-card">
                    <div className="service-card-meta">
                      <span className="service-card-icon" aria-hidden="true"><NavIcon name="assistant" size={16} /></span>
                      <div>
                        <b>Clouds, birds & stars</b>
                        <small>{visualEffects.clouds_birds_enabled ? 'Active globally' : 'Hidden globally'}</small>
                      </div>
                    </div>
                    <button type="button" className={visualEffects.clouds_birds_enabled ? '' : 'secondary'} onClick={() => updateVisualEffects({ clouds_birds_enabled: !visualEffects.clouds_birds_enabled }, !visualEffects.clouds_birds_enabled ? 'Clouds, birds & stars enabled.' : 'Clouds, birds & stars hidden.')}>
                      {visualEffects.clouds_birds_enabled ? 'ON' : 'OFF'}
                    </button>
                  </div>
                </div>
                <div className="fx-select-row">
                  <div className="fx-select-card">
                    <small>TIME OF DAY · SUN & MOON</small>
                    <div className="fx-pill-group" role="group" aria-label="Time of day mode">
                      {[
                        ['auto', 'Auto (Clock)'],
                        ['morning', 'Morning'],
                        ['day', 'Day'],
                        ['sunset', 'Sunset'],
                        ['night', 'Night (Moon)'],
                      ].map(([mode, label]) => (
                        <button
                          type="button"
                          key={mode}
                          className={`filter-pill${visualEffects.day_night_mode === mode ? ' is-selected' : ''}`}
                          onClick={() => updateVisualEffects({ day_night_mode: mode }, `Sky mode set to ${label}.`)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="fx-select-card">
                    <small>RAIN & WEATHER EFFECT</small>
                    <div className="fx-pill-group" role="group" aria-label="Rain mode">
                      {[
                        ['sometimes', 'Sometimes'],
                        ['on', 'Always on'],
                        ['off', 'Off'],
                      ].map(([mode, label]) => (
                        <button
                          type="button"
                          key={mode}
                          className={`filter-pill${visualEffects.rain_mode === mode ? ' is-selected' : ''}`}
                          onClick={() => updateVisualEffects({ rain_mode: mode }, `Rain mode set to ${label}.`)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
                {visualNotice && <p className="state" role="status" style={{ marginTop: 12 }}>{visualNotice}</p>}
              </section>
              <div className="admin-grid">
                <section className="panel"><small>AI PROVIDER</small><h2>Configure secure AI access</h2><p className="muted">Credentials are encrypted at rest. Configure AI_CREDENTIALS_KEY in the backend environment before saving. API keys are never shown after saving.</p><p className="state">{adminAI.configured ? `Configured · ${adminAI.provider} · ${adminAI.model}` : 'No provider configured'}</p><form className="stack" onSubmit={saveAIConfig}><div className="form-grid"><label className="field-label">Provider<select value={aiForm.provider} onChange={(e) => setAIForm({ ...aiForm, provider: e.target.value })}><option>OpenAI</option><option>Gemini</option><option>Groq</option><option>Ollama (local)</option></select></label><label className="field-label">Model<input required maxLength={120} value={aiForm.model} onChange={(e) => setAIForm({ ...aiForm, model: e.target.value })} placeholder="Provider model name" /></label></div><label className="field-label">API key<input type="password" autoComplete="new-password" value={aiForm.api_key} onChange={(e) => setAIForm({ ...aiForm, api_key: e.target.value })} placeholder={aiForm.provider === 'Ollama (local)' ? 'Optional local provider key' : 'Provider API key'} required={aiForm.provider !== 'Ollama (local)'} /></label><button disabled={busy}><NavIcon name="key" size={14} className="nav-icon" />Save encrypted provider settings</button></form><div className="actions"><button type="button" className="secondary" disabled={!adminAI.configured || busy} onClick={testAIConfig}>Test connection</button><button type="button" className="secondary" disabled={!adminAI.configured || busy} onClick={removeAIConfig}>Remove provider</button></div>{aiNotice && <p className="muted" role="status">{aiNotice}</p>}</section>
                <section className="panel"><small>USER MANAGEMENT</small><h2>Create a standard account</h2><p className="muted">Standard accounts can run authorized dependency and website assessments. They cannot access administration. The user must change this temporary password after first sign-in.</p><form className="stack" onSubmit={createAccount}><div className="form-grid"><label className="field-label">Username<input required minLength={3} maxLength={32} pattern="[A-Za-z0-9_.-]+" value={accountForm.username} onChange={(e) => setAccountForm({ ...accountForm, username: e.target.value })} placeholder="Username" /></label><label className="field-label">Role<select value={accountForm.role} onChange={(e) => setAccountForm({ ...accountForm, role: e.target.value })}><option>Developer</option><option>Security Analyst</option><option>Viewer</option></select></label></div><label className="field-label">Temporary password<input required type="password" minLength={12} maxLength={256} value={accountForm.password} onChange={(e) => setAccountForm({ ...accountForm, password: e.target.value })} placeholder="Temporary password (12+ characters)" /></label><button disabled={busy}><NavIcon name="users" size={14} className="nav-icon" />Create user account</button></form>{adminNotice && <p className="muted" role="status">{adminNotice}</p>}<h2 className="subheading">Accounts ({adminOverview.users.length})</h2><div className="account-list">{adminOverview.users.map((account) => <div className="account-row" key={account.username}><div className="account-meta"><span className="account-avatar" aria-hidden="true">{account.username.slice(0, 2).toUpperCase()}</span><div><b>{account.username}</b><small>{account.role}{account.must_change_password ? ' · password change required' : ''}</small></div></div><span className={'severity ' + (account.active ? 'low' : 'medium')}>{account.active ? 'ACTIVE' : 'DISABLED'}</span></div>)}</div></section>
              </div>
              <section className="panel panel-spaced"><small>SECURITY AUDIT</small><h2>Recent account activity</h2>{adminOverview.recent_activity.length ? <div className="audit-timeline">{adminOverview.recent_activity.map((entry, index) => <div className="audit-row" key={`${entry.at}-${index}`}><div className="audit-row-main"><span className="state">{entry.action.replaceAll('_', ' ')}</span><b>{entry.username}</b><span className="audit-row-detail">{entry.detail}</span></div><time>{new Date(entry.at * 1000).toLocaleString()}</time></div>)}</div> : <p className="muted">No audit activity recorded yet.</p>}</section>
            </>}
        </>}

        {active === 'history' && <>
          <header><div><div className="eyebrow">WORKSPACE / CASE RECORDS</div><h1>Assessment history<span>.</span></h1><p>Compact case summaries and retained vulnerability findings for your account.</p></div></header>
          {historyLoading && <p className="muted">Loading case history…</p>}
          {!historyLoading && !caseHistory.length && <section className="panel empty-state"><div className="empty-state-mark" aria-hidden="true"><NavIcon name="history" size={20} /></div><div><small>NO CASES YET</small><h2>History starts with an assessment</h2><p className="muted">Run a project scan to add a case summary. Source content and clean dependency inventories are not retained; vulnerability findings and their relative source locations are.</p><button type="button" onClick={() => setActive('assessment')}>Start an assessment</button></div></section>}
          {caseHistory.length > 0 && (
            <div className="filter-bar">
              <div className="filter-pills" role="group" aria-label="Filter assessment history">
                {[
                  ['all', 'All', caseHistory.length],
                  ['completed', 'Completed', caseHistory.filter((a) => String(a.status || '').toLowerCase() === 'completed').length],
                  ['warning', 'Other statuses', caseHistory.filter((a) => String(a.status || '').toLowerCase() !== 'completed').length],
                ].map(([key, label, count]) => (
                  <button type="button" key={key} className={`filter-pill${historyFilter === key ? ' is-selected' : ''}`} onClick={() => setHistoryFilter(key)}>
                    {label} <span className="filter-pill-count">{count}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
          <div className="case-list">{filteredCaseHistory.map((assessment) => <section className="panel case-card" key={assessment.id}>
            <div className="case-heading"><div><b>{assessment.kind.toUpperCase()} assessment</b><small>CASE {assessment.id.slice(0, 8)} · {new Date(assessment.created * 1000).toLocaleString()}</small></div><span className="state">{assessment.status.replaceAll('_', ' ')}</span></div>
            <div className="case-stats"><span>{assessment.result?.checked ?? 0} package checks</span><span>{assessment.result?.matched ?? 0} dependency matches</span><span>{assessment.result?.source_scanned_files ?? 0} source files</span><span>{assessment.result?.source_findings?.length ?? 0} source findings</span><span>{assessment.result?.unavailable ?? 0} unavailable</span></div>
            {(assessment.result?.packages || []).map((finding, index) => <div className="finding compact-finding" key={`${assessment.id}-${finding.name}-${index}`}><span className="severity high">MATCHED</span><div><b>{finding.name} {finding.version}</b><small>{finding.ecosystem}</small>{finding.advisories.map((entry) => <p key={entry.id}><a href={entry.url} target="_blank" rel="noreferrer">{entry.id}</a> · {entry.severity} · {entry.source}</p>)}</div></div>)}
            {(assessment.result?.source_findings || []).map((finding, index) => <div className="finding compact-finding" key={`${assessment.id}-${finding.rule_id}-${finding.file}-${finding.line}-${index}`}><span className={`severity ${['critical', 'high'].includes(finding.severity) ? 'high' : finding.severity === 'medium' ? 'medium' : 'low'}`}>{finding.severity}</span><div><b>{finding.title}</b><small>{finding.file}:{finding.line} · {finding.rule_id}</small><p className="muted">{finding.message}</p><p className="muted">Recommendation: {finding.recommendation}</p></div></div>)}
          </section>)}</div>
          {caseHistory.length > 0 && !filteredCaseHistory.length && (
            <section className="panel">
              <p className="muted">No assessment cases match the selected status filter.</p>
              <button type="button" className="secondary filter-reset" style={{ marginTop: 10 }} onClick={() => setHistoryFilter('all')}>Reset filter</button>
            </section>
          )}
        </>}

        {active === 'vulnerabilities' && <>
          <header><div><div className="eyebrow">INTELLIGENCE / SAVED FINDINGS</div><h1>Vulnerability explorer<span>.</span></h1><p>{caseFindings.length} dependency advisory match(es) and {sourceCaseFindings.length} source finding(s) across your assessment history.</p></div></header>
          {historyLoading && <div className="inline-loading"><LottieLoader label="Loading vulnerability findings" /><span>Loading vulnerability findings…</span></div>}
          {!historyLoading && !caseFindings.length && !sourceCaseFindings.length && <section className="panel empty-state"><div className="empty-state-mark" aria-hidden="true"><NavIcon name="vulnerabilities" size={20} /></div><div><small>NO FINDINGS</small><h2>No retained findings</h2><p className="muted">Dependency matches and source security findings are retained with case history. Clean dependency inventory rows and source content are discarded.</p><button type="button" onClick={() => setActive('assessment')}>Run an assessment</button></div></section>}
          <MatterFindingField findings={caseFindings} theme={theme} />
          {(caseFindings.length > 0 || sourceCaseFindings.length > 0) && (
            <div className="filter-bar">
              <div className="filter-pills" role="group" aria-label="Filter findings by severity">
                {[
                  ['all', 'All'],
                  ['high', 'Critical / High'],
                  ['medium', 'Medium'],
                  ['low', 'Low'],
                  ['unknown', 'Unknown'],
                ].map(([key, label]) => (
                  <button type="button" key={key} className={`filter-pill${vulnFilter === key ? ' is-selected' : ''}`} onClick={() => setVulnFilter(key)}>
                    {label} <span className="filter-pill-count">{vulnCounts[key]}</span>
                  </button>
                ))}
              </div>
              <div className="filter-search">
                <input type="search" value={vulnSearch} onChange={(e) => setVulnSearch(e.target.value)} placeholder="Filter by package, rule, or ID…" aria-label="Filter findings" />
              </div>
            </div>
          )}
          <div className="case-list">{filteredCaseFindings.map(({ assessment, packageFinding, advisory: item }, index) => <section className="panel compact-vulnerability" key={`${assessment.id}-${item.id}-${index}`}><span className="severity high">{item.severity || 'UNKNOWN'}</span><div><b>{item.id} · {packageFinding.name} {packageFinding.version}</b><small>{packageFinding.ecosystem} · {new Date(assessment.created * 1000).toLocaleDateString()} · CASE {assessment.id.slice(0, 8)}</small><p><a href={item.url} target="_blank" rel="noreferrer">Open advisory <NavIcon name="external" size={12} /></a> · {item.source}</p></div></section>)}</div>
          <div className="case-list">{filteredSourceFindings.map(({ assessment, finding }, index) => <section className="panel compact-vulnerability" key={`${assessment.id}-${finding.rule_id}-${finding.file}-${finding.line}-${index}`}><span className={`severity ${['critical', 'high'].includes(finding.severity) ? 'high' : finding.severity === 'medium' ? 'medium' : 'low'}`}>{finding.severity}</span><div><b>{finding.title}</b><small>{finding.file}:{finding.line} · {finding.rule_id} · {new Date(assessment.created * 1000).toLocaleDateString()} · CASE {assessment.id.slice(0, 8)}</small><p>{finding.message}</p><p className="muted">Recommendation: {finding.recommendation}</p></div></section>)}</div>
          {(caseFindings.length > 0 || sourceCaseFindings.length > 0) && !filteredCaseFindings.length && !filteredSourceFindings.length && (
            <section className="panel">
              <p className="muted">No findings match the current filter.</p>
              <button type="button" className="secondary filter-reset" style={{ marginTop: 10 }} onClick={() => { setVulnFilter('all'); setVulnSearch(''); }}>Reset filters</button>
            </section>
          )}
        </>}

        {active === 'inventory' && <>
          <header><div><div className="eyebrow">WORKSPACE / SOURCE INTELLIGENCE</div><h1>Project inventory<span>.</span></h1><p>Package and technology evidence from the current assessment only. Clean inventory rows are not retained in case history.</p></div></header>
          {result ? <>
            <section className="inventory-summary-grid" aria-label="Project inventory summary">
              <div className="metric"><span>Imports discovered</span><strong>{inventorySummary.discovered_imports ?? 0}</strong></div>
              <div className="metric"><span>External candidates</span><strong>{inventorySummary.unique_external_candidates ?? 0}</strong></div>
              <div className="metric"><span>Versions recorded</span><strong>{inventorySummary.resolved_versions ?? 0}</strong></div>
              <div className="metric"><span>Unresolved versions</span><strong>{inventorySummary.unresolved_versions ?? 0}</strong></div>
              <div className="metric"><span>Local modules</span><strong>{inventorySummary.local_project_modules ?? 0}</strong></div>
              <div className="metric"><span>Standard library</span><strong>{inventorySummary.standard_library_modules ?? 0}</strong></div>
            </section>
            <section className="panel inventory-panel">
              <div className="inventory-heading"><div><small>PACKAGE INTELLIGENCE</small><h2>{packageInventory.length} inventory records</h2></div><button className="secondary" type="button" onClick={() => setActive('assessment')}>New assessment</button></div>
              <p className="muted">Source imports are static evidence, not proof of runtime usage. Imported modules are mapped to distributions only where the mapping is supported. Lockfile versions take precedence; exact manifest declarations do not prove installation.</p>
              {result.technologies?.length > 0 && <div className="technology-list"><b>Technology signals</b>{result.technologies.map((technology) => <details className="technology-signal" key={technology.name}><summary>{technology.name} · {technology.confidence}</summary><p>{technology.evidence?.map((evidence) => `${evidence.source}: ${evidence.evidence}${evidence.file ? ` · ${evidence.file}:${evidence.line}` : ''}`).join(' · ')}</p></details>)}</div>}
              <div className="inventory-controls">
                <label className="inventory-search">Search inventory<input type="search" value={inventorySearch} onChange={(event) => setInventorySearch(event.target.value)} placeholder="Package, module, path..." /></label>
                <label>Evidence type<select value={inventoryFilter} onChange={(event) => setInventoryFilter(event.target.value)}><option value="all">All evidence</option><option value="packages">External package candidates</option><option value="standard">Standard library</option><option value="local">Local project modules</option><option value="unresolved">Unresolved evidence</option></select></label>
                {(inventorySearch || inventoryFilter !== 'all') && <button type="button" className="secondary filter-reset" onClick={() => { setInventorySearch(''); setInventoryFilter('all'); }}>Reset filters</button>}
              </div>
              {inventorySummary.inventory_truncated_records > 0 && <p className="state" role="status">{inventorySummary.inventory_truncated_records} inventory record(s) are beyond the display limit. Summary counts include all analyzed records.</p>}
              {filteredPackageInventory.length ? <div className="inventory-list">{filteredPackageInventory.map((item, index) => <details className="inventory-item" key={`${item.ecosystem}-${item.kind}-${item.name}-${index}`}>
                <summary><span className={`severity ${item.kind === 'unresolved_import' || item.mapping_confidence === 'ambiguous' || (item.declared && !item.version) ? 'unknown' : item.kind === 'third_party_package' || item.kind === 'ambiguous_distribution_mapping' ? 'medium' : 'low'}`}>{item.kind.replaceAll('_', ' ')}</span><span className="inventory-item-title"><b>{item.name}</b><small>{item.ecosystem} · {item.classification} · mapping: {item.mapping_confidence}</small></span><span className="inventory-version">{item.version ? `${item.version} · ${item.version_evidence === 'Lockfile-resolved version' ? 'lockfile' : String(item.version_evidence || '').toLowerCase().includes('cdn') ? 'cdn ref' : String(item.version_evidence || '').toLowerCase().includes('install command') ? 'install cmd' : 'declared'}` : item.version_evidence}</span><span className="inventory-chevron" aria-hidden="true"><NavIcon name="chevronDown" size={14} /></span></summary>
                <div className="inventory-item-details">
                  {item.declarations?.map((declaration, declarationIndex) => <p key={`${declaration.file}-${declarationIndex}`}><b>Declaration:</b> {declaration.constraint || declaration.status || 'version not specified'} · {declaration.file || 'manifest'}{declaration.basis ? ` · ${declaration.basis}` : ''}</p>)}
                  {item.imported_modules?.length > 0 && <p><b>Imported module(s):</b> {item.imported_modules.join(', ')}</p>}
                  {item.source_references?.length > 0 && <p><b>Source references:</b> {item.source_references.map((reference) => `${reference.file}:${reference.line}`).join(', ')}</p>}
                  <p><b>Version evidence:</b> {item.version_evidence}. An absent version is unresolved, not secure.</p>
                  {item.metadata && <div className="registry-metadata"><b>Public registry metadata · {item.metadata_status}</b>{item.metadata.description && <p>{item.metadata.description}</p>}{item.metadata.latest_version && <p>Latest published version: {item.metadata.latest_version} <span className="muted">(registry metadata only; not the project’s installed version)</span></p>}{item.metadata.license && <p>License: {item.metadata.license}</p>}{item.metadata.repository && <p>Repository: {item.metadata.repository}</p>}</div>}
                  {item.metadata_status && <p className="muted">Registry lookup: {item.metadata_status}</p>}
                </div>
              </details>)}</div> : <p className="muted">{packageInventory.length ? 'No inventory rows match these filters.' : 'No package inventory was produced for this assessment. Check the static import parsing stage and its warnings.'}</p>}
            </section>
            <section className="panel"><small>PRIVACY BY DESIGN</small><h2>Live evidence is temporary</h2><p className="muted">Dependency and source files are processed for this assessment and then discarded. Case history retains aggregate discovery counts and vulnerability/source findings, not source contents or clean package inventory rows. Public registry lookups are disabled unless explicitly authorized for an upload.</p></section>
          </> : <section className="panel empty-state"><div className="empty-state-mark" aria-hidden="true"><NavIcon name="inventory" size={20} /></div><div><small>NO CURRENT ASSESSMENT</small><h2>Inventory is created during a project scan</h2><p className="muted">Start an assessment to discover imports, package declarations, local modules, and technology signals. The live inventory is not stored after the session report expires.</p><button type="button" onClick={() => setActive('assessment')}>Scan a project folder</button></div></section>}
        </>}

        {active === 'reports' && <>
          <header className="no-print"><div><div className="eyebrow">ACCOUNT / EVIDENCE EXPORT</div><h1>Security reports<span>.</span></h1><p>Generate local, audit-ready JSON, CSV, Markdown, or printable PDF briefs strictly from real assessment evidence.</p></div><div className="status"><i className={reportTotalFindings > 0 ? 'off' : ''} />{generatedReport.summary.cases_included} {generatedReport.summary.cases_included === 1 ? 'CASE' : 'CASES'} IN SCOPE</div></header>
          <section className="panel no-print">
            <small>REPORT CONFIGURATION</small>
            <h2>Choose scope and export format</h2>
            <p className="muted">All exports are generated locally inside your browser—nothing is uploaded to external services, and clean dependency inventories or source contents are excluded.</p>
            <div className="report-controls">
              <div className="report-scope-group">
                <label>Report scope
                  <select value={effectiveReportScope} onChange={(e) => { setReportScope(e.target.value); setReportNotice(''); }}>
                    <option value="history">All retained cases ({caseHistory.length})</option>
                    {result && <option value="current">Current live assessment</option>}
                    {caseHistory.length > 0 && <option value="single">Single retained case</option>}
                  </select>
                </label>
                {effectiveReportScope === 'single' && caseHistory.length > 0 && (
                  <label>Select case
                    <select value={selectedReportCase || caseHistory[0]?.id || ''} onChange={(e) => { setSelectedReportCase(e.target.value); setReportNotice(''); }}>
                      {caseHistory.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.kind.toUpperCase()} · {item.id.slice(0, 8)} · {new Date(item.created * 1000).toLocaleDateString()}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              {reportNotice && <span className="state" role="status">{reportNotice}</span>}
            </div>
            <div className="export-grid">
              <div className="export-card">
                <div className="export-card-head"><span className="export-card-icon" aria-hidden="true"><NavIcon name="file" size={16} /></span><h3>JSON Evidence</h3></div>
                <p>Structured schema export with counts, severities, findings, and limitations.</p>
                <button type="button" onClick={() => { triggerDownload(`sentinelforge-report-${reportStamp}.json`, JSON.stringify(generatedReport, null, 2), 'application/json'); setReportNotice('JSON report downloaded.'); }}>Download JSON</button>
              </div>
              <div className="export-card">
                <div className="export-card-head"><span className="export-card-icon" aria-hidden="true"><NavIcon name="reports" size={16} /></span><h3>CSV Findings</h3></div>
                <p>Spreadsheet-ready table with formula-injection neutralization for Jira or Excel.</p>
                <button type="button" className="secondary" onClick={() => { triggerDownload(`sentinelforge-findings-${reportStamp}.csv`, buildCsvReport(generatedReport), 'text/csv;charset=utf-8'); setReportNotice('CSV findings downloaded.'); }}>Download CSV</button>
              </div>
              <div className="export-card">
                <div className="export-card-head"><span className="export-card-icon" aria-hidden="true"><NavIcon name="case" size={16} /></span><h3>Markdown Brief</h3></div>
                <p>Clean summary ready for pull requests, incident tickets, or documentation.</p>
                <div className="actions" style={{ marginTop: 0 }}>
                  <button type="button" className="secondary" onClick={() => { triggerDownload(`sentinelforge-brief-${reportStamp}.md`, markdownPreview, 'text/markdown;charset=utf-8'); setReportNotice('Markdown brief downloaded.'); }}>Download .md</button>
                  <button type="button" className="secondary" onClick={copyMarkdownBrief}>Copy</button>
                </div>
              </div>
              <div className="export-card">
                <div className="export-card-head"><span className="export-card-icon" aria-hidden="true"><NavIcon name="shield" size={16} /></span><h3>Print / Save PDF</h3></div>
                <p>Uses a clean print stylesheet that hides navigation and formats the brief for paper.</p>
                <button type="button" className="secondary" onClick={() => window.print()}>Print brief</button>
              </div>
            </div>
          </section>
          <section className="panel">
            <small>EVIDENCE SUMMARY</small>
            <h2>{generatedReport.scope}</h2>
            <div className="assessment-stats">
              <span><b>{generatedReport.summary.cases_included}</b> cases</span>
              <span><b>{generatedReport.summary.packages_checked}</b> checked</span>
              <span><b>{generatedReport.summary.confirmed_matches}</b> confirmed</span>
              <span><b>{generatedReport.summary.potential_matches}</b> potential</span>
              <span><b>{generatedReport.summary.source_findings}</b> source</span>
              <span><b>{generatedReport.summary.unavailable_lookups}</b> unavailable</span>
            </div>
            <div className="severity-bar" aria-label="Severity distribution">
              <div className="severity-bar-track">
                {reportTotalFindings > 0 ? (
                  <>
                    {reportHighTotal > 0 && <span className="severity-seg-high" style={{ flex: reportHighTotal }} title={`Critical/High: ${reportHighTotal}`} />}
                    {generatedReport.summary.severity_counts.medium > 0 && <span className="severity-seg-medium" style={{ flex: generatedReport.summary.severity_counts.medium }} title={`Medium: ${generatedReport.summary.severity_counts.medium}`} />}
                    {generatedReport.summary.severity_counts.low > 0 && <span className="severity-seg-low" style={{ flex: generatedReport.summary.severity_counts.low }} title={`Low: ${generatedReport.summary.severity_counts.low}`} />}
                    {generatedReport.summary.severity_counts.unknown > 0 && <span className="severity-seg-unknown" style={{ flex: generatedReport.summary.severity_counts.unknown }} title={`Unknown: ${generatedReport.summary.severity_counts.unknown}`} />}
                  </>
                ) : null}
              </div>
              <div className="severity-legend">
                <span><i className="severity-seg-high" />Critical / High <b>{reportHighTotal}</b></span>
                <span><i className="severity-seg-medium" />Medium <b>{generatedReport.summary.severity_counts.medium}</b></span>
                <span><i className="severity-seg-low" />Low <b>{generatedReport.summary.severity_counts.low}</b></span>
                <span><i className="severity-seg-unknown" />Unknown <b>{generatedReport.summary.severity_counts.unknown}</b></span>
              </div>
            </div>
            <h3 className="subheading">Markdown brief preview</h3>
            <pre className="report-preview">{markdownPreview}</pre>
          </section>
        </>}

        {active === 'notifications' && <>
          <header><div><div className="eyebrow">ACCOUNT / LIVE SIGNALS</div><h1>Notifications<span>.</span></h1><p>Real-time status alerts, retained findings, and session workflow events from your active workspace.</p></div><div className="status"><i className={notificationBadgeCount > 0 ? 'off' : ''} />{liveNotifications.length} {liveNotifications.length === 1 ? 'ITEM' : 'ITEMS'}</div></header>
          <div className="filter-bar">
            <div className="filter-pills" role="group" aria-label="Filter notifications">
              {[
                ['all', 'All', liveNotifications.length],
                ['alert', 'Alerts', liveNotifications.filter((item) => item.category === 'alert').length],
                ['finding', 'Findings', liveNotifications.filter((item) => item.category === 'finding').length],
                ['event', 'Live events', liveNotifications.filter((item) => item.category === 'event').length],
              ].map(([key, label, count]) => (
                <button type="button" key={key} className={`filter-pill${alertFilter === key ? ' is-selected' : ''}`} onClick={() => setAlertFilter(key)}>
                  {label} <span className="filter-pill-count">{count}</span>
                </button>
              ))}
            </div>
          </div>
          {filteredNotifications.length ? (
            <div className="alert-feed">
              {filteredNotifications.map((item) => (
                <article className={`alert-card alert-tone-${item.tone}`} key={item.id}>
                  <div className="alert-card-left">
                    <span className="alert-icon" aria-hidden="true"><NavIcon name={item.icon} size={15} /></span>
                    <div><b>{item.title}</b><p>{item.detail}</p></div>
                  </div>
                  <div className="alert-card-right">
                    <time>{item.time}</time>
                    <button type="button" className="secondary" onClick={() => { setError(''); setActive(item.target); }}>{item.actionLabel}</button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <section className="panel empty-state">
              <div className="empty-state-mark" aria-hidden="true"><NavIcon name="check" size={20} /></div>
              <div>
                <small>ALL CLEAR</small>
                <h2>No active items in this view</h2>
                <p className="muted">Service status alerts, retained vulnerability findings, and live WebSocket assessment events will appear here automatically.</p>
                {alertFilter !== 'all' ? (
                  <button type="button" className="secondary" onClick={() => setAlertFilter('all')}>Show all items</button>
                ) : (
                  <button type="button" onClick={() => setActive('assessment')}>Run an assessment</button>
                )}
              </div>
            </section>
          )}
        </>}

        {active === 'settings' && <>
          <header><div><div className="eyebrow">ACCOUNT / PREFERENCES</div><h1>System settings<span>.</span></h1><p>Customize appearance and local workspace layout. Security policies and AI providers remain admin-managed.</p></div></header>
          <section className="panel">
            <small>APPEARANCE</small>
            <h2>Choose interface theme</h2>
            <p className="muted">Your preference is stored locally in this browser and applies immediately across every view and chart.</p>
            <div className="theme-cards" role="radiogroup" aria-label="Interface theme">
              {[
                ['system', 'System', 'Follows OS theme', 'swatch-system'],
                ['light', 'Light', 'Crisp neutral light', 'swatch-light'],
                ['dark', 'Dark', 'Graphite ops dark', 'swatch-dark'],
                ['contrast', 'High contrast', 'WCAG max contrast', 'swatch-contrast'],
              ].map(([id, title, subtitle, swatchClass]) => (
                <button
                  type="button"
                  role="radio"
                  aria-checked={theme === id}
                  key={id}
                  className={`theme-card${theme === id ? ' is-active-theme' : ''}`}
                  onClick={() => { setTheme(id); setSettingsNotice(`Theme switched to ${title}.`); }}
                >
                  <div className={`theme-swatch ${swatchClass}`} aria-hidden="true"><span /><span /></div>
                  <div className="theme-card-label"><span>{title}</span>{theme === id && <NavIcon name="check" size={14} />}</div>
                  <small style={{ textTransform: 'none', letterSpacing: 0, fontWeight: 450 }}>{subtitle}</small>
                </button>
              ))}
            </div>
            {settingsNotice && <p className="state" role="status" style={{ marginTop: 14 }}>{settingsNotice}</p>}
          </section>
          <div className="settings-grid">
            <section className="panel">
              <small>WORKSPACE LAYOUT</small>
              <h2>Navigation & storage</h2>
              <p className="muted">Adjust how the sidebar displays on desktop screens or reset stored UI preferences.</p>
              <div className="actions" style={{ marginTop: 16 }}>
                <button type="button" className={summerEffect ? '' : 'secondary'} onClick={() => { setSummerEffect((on) => !on); setSettingsNotice(!summerEffect ? 'Summer ambient background enabled.' : 'Summer ambient background hidden.'); }}>
                  <NavIcon name="sun" size={14} className="nav-icon" />
                  {summerEffect ? 'Summer effect: On' : 'Summer effect: Off'}
                </button>
                <button type="button" className="secondary" onClick={() => setSidebarCollapsed((c) => !c)}>
                  <NavIcon name="sidebar" size={14} className="nav-icon" />
                  {sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                </button>
                <button type="button" className="secondary" onClick={resetLocalPreferences}>
                  <NavIcon name="history" size={14} className="nav-icon" />
                  Reset defaults
                </button>
              </div>
            </section>
            <section className="panel">
              <small>SECURITY & ADMIN</small>
              <h2>Account and platform controls</h2>
              <p className="muted">Manage your password or configure encrypted AI providers and user accounts if you hold an administrator role.</p>
              <div className="actions" style={{ marginTop: 16 }}>
                <button type="button" onClick={() => setActive('profile')}>
                  <NavIcon name="lock" size={14} className="nav-icon" />
                  Account security
                </button>
                {['Super Administrator', 'Administrator'].includes(user.role) && (
                  <button type="button" className="secondary" onClick={() => setActive('admin')}>
                    <NavIcon name="admin" size={14} className="nav-icon" />
                    Admin panel
                  </button>
                )}
              </div>
            </section>
          </div>
        </>}

        {workspaceView && <>
          <header><div><div className="eyebrow">WORKSPACE / CAPABILITY STATUS</div><h1>{NAV.find((item) => item[1] === active)?.[0]}<span>.</span></h1><p>Clear status for this workspace area and the actions available today.</p></div><div className="status status-muted">NOT CONNECTED</div></header>
          <section className="panel empty-state"><div className="empty-state-mark" aria-hidden="true"><NavIcon name={active} size={20} /></div><div><small>NOT AVAILABLE IN THIS BUILD</small><h2>{NAV.find((item) => item[1] === active)?.[0]}</h2><p className="muted">{workspaceView.description}</p><button type="button" onClick={() => { setError(''); setActive(workspaceView.target); }}>{workspaceView.action}</button></div></section>
        </>}

        {active === 'profile' && <>
          <header><div><div className="eyebrow">USER PROFILE</div><h1>Account security<span>.</span></h1><p>Manage your credentials and review active session boundaries.</p></div></header>
          {user.must_change_password && <div className="notice"><strong>PASSWORD REQUIRED</strong><span>Change the bootstrap password before continuing normal operations.</span></div>}
          <div className="profile-grid">
            <section className="panel">
              <small>ACCOUNT OVERVIEW</small>
              <div className="profile-identity" style={{ marginTop: 12 }}>
                <div className="profile-avatar-lg" aria-hidden="true">{user.username.slice(0, 2).toUpperCase()}</div>
                <div>
                  <h2>{user.username}</h2>
                  <p className="muted" style={{ margin: '3px 0 0' }}>{user.role}</p>
                </div>
              </div>
              <div className="profile-kv">
                <div className="profile-kv-row"><span>Session timeout</span><b>15 min idle</b></div>
                <div className="profile-kv-row"><span>Backend status</span><b>{health ? 'Online' : 'Offline'}</b></div>
                <div className="profile-kv-row"><span>Password policy</span><b>12+ characters</b></div>
                <div className="profile-kv-row"><span>Retained cases</span><b>{historyLoading && !historyLoaded ? '…' : caseHistory.length}</b></div>
              </div>
            </section>
            <section className="panel"><small>CHANGE PASSWORD</small><h2>Update credentials</h2><form className="stack" onSubmit={changePassword}><label className="field-label">Current password<input name="current" type="password" required minLength={1} placeholder="Enter current password" /></label><label className="field-label">New password<input name="next" type="password" required minLength={12} placeholder="At least 12 characters" /></label><button type="submit"><NavIcon name="lock" size={14} className="nav-icon" />Change password</button></form></section>
          </div>
        </>}

        </MotionPage>
        </div>
        <footer>SentinelForge X · {health?.mode || 'Backend status unavailable'} · No simulated security scores.</footer>
        {commandOpen && (() => {
          const visiblePages = matchingPages.map(([label, id]) => ({ type: 'page', id, label }));
          const visibleCases = normalizedCommandQuery ? matchingCases.map((assessment) => ({ type: 'case', id: assessment.id, assessment })) : [];
          const allCommandItems = [...visiblePages, ...visibleCases];
          const safeIndex = allCommandItems.length ? Math.min(commandIndex, allCommandItems.length - 1) : 0;
          const selectCommandItem = (item) => {
            if (!item) return;
            commandNavigated.current = true;
            setError('');
            setActive(item.type === 'page' ? item.id : 'history');
            setMobileNavOpen(false);
            setCommandOpen(false);
          };
          const handleCommandKeyDown = (event) => {
            if (event.key === 'ArrowDown') {
              event.preventDefault();
              if (allCommandItems.length) setCommandIndex((safeIndex + 1) % allCommandItems.length);
            } else if (event.key === 'ArrowUp') {
              event.preventDefault();
              if (allCommandItems.length) setCommandIndex((safeIndex - 1 + allCommandItems.length) % allCommandItems.length);
            } else if (event.key === 'Enter' && allCommandItems[safeIndex]) {
              event.preventDefault();
              event.stopPropagation();
              selectCommandItem(allCommandItems[safeIndex]);
            }
          };
          return (
            <div className="command-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setCommandOpen(false); }}>
              <section className="command-dialog" role="dialog" aria-modal="true" aria-labelledby="command-title" onKeyDown={handleCommandKeyDown}>
                <div className="command-search">
                  <NavIcon name="search" size={16} className="nav-icon" />
                  <h2 id="command-title" className="sr-only">Search workspace</h2>
                  <input ref={commandInput} value={commandQuery} onChange={(event) => { setCommandQuery(event.target.value); setCommandIndex(0); }} placeholder="Search pages, cases, packages, or advisories…" autoComplete="off" />
                  <button type="button" className="secondary" onClick={() => setCommandOpen(false)} aria-label="Close search">Esc</button>
                </div>
                <div className="command-results">
                  {visiblePages.length > 0 && <section><small>{normalizedCommandQuery ? 'PAGES' : 'QUICK NAVIGATION'}</small>{visiblePages.map((item, idx) => <button type="button" key={item.id} className={idx === safeIndex ? 'is-command-active' : ''} onMouseEnter={() => setCommandIndex(idx)} onClick={() => selectCommandItem(item)}><span className="command-glyph" aria-hidden="true"><NavIcon name={item.id} size={14} /></span><span>{item.label}</span><kbd>Open</kbd></button>)}</section>}
                  {visibleCases.length > 0 && <section><small>CASES AND RETAINED FINDINGS</small>{visibleCases.map((item, idx) => { const flatIdx = visiblePages.length + idx; return <button type="button" key={item.id} className={flatIdx === safeIndex ? 'is-command-active' : ''} onMouseEnter={() => setCommandIndex(flatIdx)} onClick={() => selectCommandItem(item)}><span className="command-glyph case-glyph" aria-hidden="true"><NavIcon name="case" size={14} /></span><span><b>{item.assessment.kind} assessment · {item.id.slice(0, 8)}</b><small>{item.assessment.result?.matched ?? 0} matched · {new Date(item.assessment.created * 1000).toLocaleDateString()}</small></span><kbd>View</kbd></button>; })}</section>}
                  {normalizedCommandQuery && !allCommandItems.length && <p className="muted command-empty">No matching pages or retained cases.</p>}
                </div>
                <div className="command-hint"><span><kbd>↑</kbd> <kbd>↓</kbd> to select · <kbd>Enter</kbd> to open</span><span><kbd>Ctrl</kbd> <kbd>K</kbd> to toggle · <kbd>Esc</kbd> to close</span></div>
              </section>
            </div>
          );
        })()}
      </main>
    </div>
  );
}
