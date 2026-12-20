/**
 * Safe, dependency-free Markdown-lite renderer using pure React elements.
 * Zero dangerouslySetInnerHTML so untrusted AI output can never inject HTML/JS.
 */

function renderInline(line, keyPrefix) {
  const tokens = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let lastIndex = 0;
  let match;
  let idx = 0;
  while ((match = pattern.exec(line)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(line.slice(lastIndex, match.index));
    }
    const raw = match[0];
    if (raw.startsWith('**') && raw.endsWith('**')) {
      tokens.push(<strong key={`${keyPrefix}-b-${idx++}`}>{raw.slice(2, -2)}</strong>);
    } else if (raw.startsWith('`') && raw.endsWith('`')) {
      tokens.push(<code key={`${keyPrefix}-c-${idx++}`}>{raw.slice(1, -1)}</code>);
    }
    lastIndex = pattern.lastIndex;
  }
  if (lastIndex < line.length) {
    tokens.push(line.slice(lastIndex));
  }
  return tokens;
}

export default function FormattedText({ text }) {
  const lines = String(text || '').replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let listItems = [];
  let listOrdered = false;
  let keyCounter = 0;

  const flushList = () => {
    if (!listItems.length) return;
    const Tag = listOrdered ? 'ol' : 'ul';
    blocks.push(
      <Tag key={`list-${keyCounter++}`}>
        {listItems.map((item, i) => (
          <li key={i}>{renderInline(item, `li-${keyCounter}-${i}`)}</li>
        ))}
      </Tag>
    );
    listItems = [];
  };

  lines.forEach((rawLine) => {
    const line = rawLine.trim();
    if (!line) {
      flushList();
      return;
    }
    const headingMatch = line.match(/^#{1,4}\s+(.*)$/);
    if (headingMatch) {
      flushList();
      blocks.push(<h4 key={`h-${keyCounter++}`}>{renderInline(headingMatch[1], `h-${keyCounter}`)}</h4>);
      return;
    }
    const ulMatch = line.match(/^[-*•]\s+(.*)$/);
    if (ulMatch) {
      if (listItems.length && listOrdered) flushList();
      listOrdered = false;
      listItems.push(ulMatch[1]);
      return;
    }
    const olMatch = line.match(/^\d+[.)]\s+(.*)$/);
    if (olMatch) {
      if (listItems.length && !listOrdered) flushList();
      listOrdered = true;
      listItems.push(olMatch[1]);
      return;
    }
    flushList();
    blocks.push(<p key={`p-${keyCounter++}`}>{renderInline(line, `p-${keyCounter}`)}</p>);
  });

  flushList();
  return <div className="formatted-text">{blocks}</div>;
}
