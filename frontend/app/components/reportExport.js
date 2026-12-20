/**
 * Local client-side report builders for SentinelForge X.
 * Uses only real retained case metadata and the active session report.
 * No fabricated scores, no external network calls, and CSV cells neutralize
 * spreadsheet formula prefixes to prevent formula injection.
 */

export function escapeCsvCell(value) {
  const raw = String(value ?? '');
  const neutralized = /^[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
  return `"${neutralized.replaceAll('"', '""')}"`;
}

export function normalizeSeverity(raw = '') {
  const value = String(raw).toLowerCase();
  if (value === 'critical') return 'critical';
  if (value === 'high') return 'high';
  if (value === 'medium') return 'medium';
  if (value === 'low') return 'low';
  return 'unknown';
}

export function collectReportData({ scope, activeJob, caseHistory, selectedCaseId }) {
  const generatedAt = new Date().toISOString();
  let cases = [];
  let label = 'All retained cases';

  if (scope === 'current' && activeJob?.result) {
    label = `Current session assessment (${String(activeJob.id || 'live').slice(0, 8)})`;
    cases = [activeJob];
  } else if (scope === 'single' && selectedCaseId) {
    const match = caseHistory.find((entry) => entry.id === selectedCaseId);
    if (match) {
      label = `Case ${match.id.slice(0, 8)}`;
      cases = [match];
    }
  } else {
    cases = caseHistory;
  }

  const dependencyFindings = [];
  const sourceFindings = [];
  const configFindings = [];
  let totalChecked = 0;
  let totalMatched = 0;
  let totalPotential = 0;
  let totalUnavailable = 0;
  let totalSourceScanned = 0;

  cases.forEach((assessment) => {
    const result = assessment.result || {};
    const caseShort = String(assessment.id || 'live').slice(0, 8);
    const createdAt = assessment.created
      ? new Date(assessment.created * 1000).toISOString()
      : generatedAt;

    totalChecked += Number(result.checked || 0);
    totalMatched += Number(result.matched || 0);
    totalPotential += Number(result.potential_matches || 0);
    totalUnavailable += Number(result.unavailable || 0);
    totalSourceScanned += Number(result.source_scanned_files || 0);

    (result.packages || []).forEach((pkg) => {
      if (!['matched', 'potential_match', 'unavailable'].includes(pkg.state)) return;
      const advisories = pkg.advisories || [];
      if (!advisories.length) {
        dependencyFindings.push({
          case_id: caseShort,
          recorded_at: createdAt,
          kind: 'dependency',
          state: pkg.state,
          package: pkg.name || '',
          version: pkg.version || '',
          ecosystem: pkg.ecosystem || '',
          advisory_id: '',
          severity: 'unknown',
          source: pkg.state === 'unavailable' ? 'OSV lookup unavailable' : 'Advisory',
          location: pkg.version_basis === 'lockfile' ? 'lockfile' : 'declared',
          url: '',
          summary: pkg.state === 'unavailable' ? 'Advisory lookup did not complete; not marked clean.' : '',
        });
        return;
      }
      advisories.forEach((adv) => {
        dependencyFindings.push({
          case_id: caseShort,
          recorded_at: createdAt,
          kind: 'dependency',
          state: pkg.state || 'matched',
          package: pkg.name || '',
          version: pkg.version || '',
          ecosystem: pkg.ecosystem || '',
          advisory_id: adv.id || '',
          severity: normalizeSeverity(adv.severity),
          source: adv.source || '',
          location: pkg.version_basis === 'lockfile' ? 'lockfile' : 'declared',
          url: adv.url || '',
          summary: adv.summary || '',
        });
      });
    });

    (result.source_findings || []).forEach((finding) => {
      sourceFindings.push({
        case_id: caseShort,
        recorded_at: createdAt,
        kind: 'source',
        rule_id: finding.rule_id || '',
        title: finding.title || '',
        severity: normalizeSeverity(finding.severity),
        location: `${finding.file || ''}:${finding.line ?? ''}`,
        message: finding.message || '',
        recommendation: finding.recommendation || '',
      });
    });

    (result.configuration_findings || []).forEach((finding) => {
      configFindings.push({
        case_id: caseShort,
        recorded_at: createdAt,
        kind: 'configuration',
        rule_id: finding.rule_id || '',
        title: finding.title || '',
        severity: normalizeSeverity(finding.severity),
        location: `${finding.file || ''}:${finding.line ?? ''}`,
        message: finding.message || '',
        recommendation: finding.recommendation || '',
      });
    });
  });

  const severityCounts = { critical: 0, high: 0, medium: 0, low: 0, unknown: 0 };
  [...dependencyFindings, ...sourceFindings, ...configFindings].forEach((item) => {
    const key = severityCounts[item.severity] !== undefined ? item.severity : 'unknown';
    severityCounts[key] += 1;
  });

  return {
    schema_version: '1.0',
    tool: 'SentinelForge X',
    generated_at: generatedAt,
    scope: label,
    disclaimer: 'Real retained evidence only. No simulated security scores. A no-known-match result does not guarantee software is secure. Clean dependency inventories and source contents are not included.',
    summary: {
      cases_included: cases.length,
      packages_checked: totalChecked,
      confirmed_matches: totalMatched,
      potential_matches: totalPotential,
      unavailable_lookups: totalUnavailable,
      source_files_scanned: totalSourceScanned,
      dependency_finding_rows: dependencyFindings.length,
      source_findings: sourceFindings.length,
      configuration_findings: configFindings.length,
      severity_counts: severityCounts,
    },
    dependency_findings: dependencyFindings,
    source_findings: sourceFindings,
    configuration_findings: configFindings,
  };
}

export function buildCsvReport(report) {
  const header = [
    'Case ID',
    'Recorded At',
    'Category',
    'Severity',
    'State',
    'Identifier',
    'Package / Title',
    'Version',
    'Ecosystem',
    'Location',
    'Detail / Recommendation',
    'Reference URL',
  ];
  const rows = [
    ...report.dependency_findings.map((item) => [
      item.case_id,
      item.recorded_at,
      'dependency',
      item.severity,
      item.state,
      item.advisory_id,
      item.package,
      item.version,
      item.ecosystem,
      item.location,
      item.summary || item.source,
      item.url,
    ]),
    ...report.source_findings.map((item) => [
      item.case_id,
      item.recorded_at,
      'source',
      item.severity,
      'heuristic_finding',
      item.rule_id,
      item.title,
      '',
      '',
      item.location,
      `${item.message}${item.recommendation ? ` | Recommendation: ${item.recommendation}` : ''}`,
      '',
    ]),
    ...report.configuration_findings.map((item) => [
      item.case_id,
      item.recorded_at,
      'configuration',
      item.severity,
      'heuristic_finding',
      item.rule_id,
      item.title,
      '',
      '',
      item.location,
      `${item.message}${item.recommendation ? ` | Recommendation: ${item.recommendation}` : ''}`,
      '',
    ]),
  ];
  return [header, ...rows].map((row) => row.map(escapeCsvCell).join(',')).join('\r\n');
}

export function buildMarkdownReport(report) {
  const s = report.summary;
  const lines = [
    `# SentinelForge X — Security Evidence Report`,
    '',
    `- **Generated:** ${report.generated_at}`,
    `- **Scope:** ${report.scope}`,
    `- **Cases included:** ${s.cases_included}`,
    `- **Packages checked:** ${s.packages_checked}`,
    `- **Confirmed lockfile matches:** ${s.confirmed_matches}`,
    `- **Potential declared-version matches:** ${s.potential_matches}`,
    `- **Unavailable lookups:** ${s.unavailable_lookups}`,
    `- **Source files scanned:** ${s.source_files_scanned}`,
    '',
    `## Severity Distribution`,
    '',
    `| Critical | High | Medium | Low | Unknown |`,
    `| --- | --- | --- | --- | --- |`,
    `| ${s.severity_counts.critical} | ${s.severity_counts.high} | ${s.severity_counts.medium} | ${s.severity_counts.low} | ${s.severity_counts.unknown} |`,
    '',
  ];

  if (report.dependency_findings.length) {
    lines.push('## Dependency Advisory Findings', '');
    report.dependency_findings.forEach((item) => {
      const ref = item.url ? ` ([advisory](${item.url}))` : '';
      lines.push(`- **[${item.severity.toUpperCase()}]** \`${item.package} ${item.version}\` (${item.ecosystem}, ${item.state}) — ${item.advisory_id || item.source}${ref} *(case ${item.case_id})*`);
    });
    lines.push('');
  }

  if (report.source_findings.length) {
    lines.push('## Local Source Findings', '');
    report.source_findings.forEach((item) => {
      lines.push(`- **[${item.severity.toUpperCase()}]** \`${item.rule_id}\` **${item.title}** at \`${item.location}\` — ${item.message} *Recommendation: ${item.recommendation}*`);
    });
    lines.push('');
  }

  if (report.configuration_findings.length) {
    lines.push('## Configuration Findings', '');
    report.configuration_findings.forEach((item) => {
      lines.push(`- **[${item.severity.toUpperCase()}]** \`${item.rule_id}\` **${item.title}** at \`${item.location}\` — ${item.message} *Recommendation: ${item.recommendation}*`);
    });
    lines.push('');
  }

  if (!report.dependency_findings.length && !report.source_findings.length && !report.configuration_findings.length) {
    lines.push('## Findings', '', 'No retained advisory matches, source findings, or configuration findings are present in this scope.', '');
  }

  lines.push('---', '', `> **Disclaimer:** ${report.disclaimer}`, '');
  return lines.join('\n');
}

export function triggerDownload(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
