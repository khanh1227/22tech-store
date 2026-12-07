// Minimal, safe Markdown for assistant answers: paragraphs, line breaks, bullet/numbered lists,
// headings (rendered as bold lines), **bold**, *italic*, `code`, [text](url) and bare shop paths.
// Never renders raw HTML. Links: shop paths ("/products/...") use the router; only http(s) is
// allowed for external links (opened in a new tab); anything else is shown as plain text.
import { Fragment, type ReactNode } from "react";
import { Link } from "react-router-dom";

const INLINE =
  /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(__[^_\n]+__)|(\[[^\]\n]+\]\([^)\s]+\))|(\*[^*\s][^*\n]*\*)|((?<![\w/])\/(?:products|orders)\/[\w-]+)/g;

function safeHref(url: string): { internal: boolean; href: string } | null {
  if (url.startsWith("/") && !url.startsWith("//")) return { internal: true, href: url };
  if (/^https?:\/\//i.test(url)) return { internal: false, href: url };
  return null;
}

function renderLink(text: string, url: string, key: string, onNavigate?: () => void): ReactNode {
  const safe = safeHref(url);
  if (!safe) return <Fragment key={key}>{text}</Fragment>;
  if (safe.internal) {
    return (
      <Link key={key} to={safe.href} className="chat-link" onClick={onNavigate}>
        {text}
      </Link>
    );
  }
  return (
    <a key={key} href={safe.href} className="chat-link" target="_blank" rel="noopener noreferrer nofollow">
      {text}
    </a>
  );
}

export function renderInline(text: string, keyPrefix = "i", onNavigate?: () => void): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let n = 0;
  for (const m of text.matchAll(INLINE)) {
    const start = m.index ?? 0;
    if (start > last) out.push(text.slice(last, start));
    const tok = m[0];
    const key = `${keyPrefix}-${n++}`;
    if (m[1]) out.push(<code key={key}>{tok.slice(1, -1)}</code>);
    else if (m[2] || m[3]) out.push(<strong key={key}>{renderInline(tok.slice(2, -2), key, onNavigate)}</strong>);
    else if (m[4]) {
      const close = tok.indexOf("](");
      out.push(renderLink(tok.slice(1, close), tok.slice(close + 2, -1), key, onNavigate));
    } else if (m[5]) out.push(<em key={key}>{renderInline(tok.slice(1, -1), key, onNavigate)}</em>);
    else if (m[6]) out.push(renderLink(tok, tok, key, onNavigate));
    last = start + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

type Block =
  | { kind: "p"; lines: string[] }
  | { kind: "h"; text: string }
  | { kind: "ul" | "ol"; items: string[] };

const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;
const HEADING = /^\s*#{1,6}\s+(.*)$/;

function parseBlocks(src: string): Block[] {
  const blocks: Block[] = [];
  let cur: Block | null = null;
  const flush = () => {
    if (cur) blocks.push(cur);
    cur = null;
  };
  for (const line of src.replace(/\r\n?/g, "\n").split("\n")) {
    if (!line.trim()) {
      flush();
      continue;
    }
    const h = HEADING.exec(line);
    const b = BULLET.exec(line);
    const o = NUMBERED.exec(line);
    if (h) {
      flush();
      blocks.push({ kind: "h", text: h[1] });
    } else if (b || o) {
      const kind = b ? "ul" : "ol";
      const item = (b ?? o)![1];
      if (cur && cur.kind === kind) cur.items.push(item);
      else {
        flush();
        cur = { kind, items: [item] };
      }
    } else if (cur && (cur.kind === "ul" || cur.kind === "ol") && /^\s{2,}\S/.test(line)) {
      // indented continuation of the previous list item
      cur.items[cur.items.length - 1] += ` ${line.trim()}`;
    } else if (cur && cur.kind === "p") {
      cur.lines.push(line);
    } else {
      flush();
      cur = { kind: "p", lines: [line] };
    }
  }
  flush();
  return blocks;
}

export function ChatMarkdown({ text, onNavigate }: { text: string; onNavigate?: () => void }) {
  return (
    <div className="chat-md">
      {parseBlocks(text).map((block, bi) => {
        const k = `b${bi}`;
        if (block.kind === "h") return <p key={k} className="chat-md-h">{renderInline(block.text, k, onNavigate)}</p>;
        if (block.kind === "p") {
          return (
            <p key={k}>
              {block.lines.map((line, li) => (
                <Fragment key={li}>
                  {li > 0 && <br />}
                  {renderInline(line, `${k}-${li}`, onNavigate)}
                </Fragment>
              ))}
            </p>
          );
        }
        const List = block.kind;
        return (
          <List key={k}>
            {block.items.map((item, ii) => (
              <li key={ii}>{renderInline(item, `${k}-${ii}`, onNavigate)}</li>
            ))}
          </List>
        );
      })}
    </div>
  );
}
