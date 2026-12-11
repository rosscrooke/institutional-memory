"""
Demo UI — builds a single static HTML page from the files in outputs/.

Shows, in three tabs:
  1. Answers   — session 1 and session 2 answers side by side
  2. Memory    — what the agent changed in its memory store between sessions
  3. Other     — any other outputs/*.txt file (extra sessions from stretch goals)

It makes NO API call: it only reads files, so it is safe to use live.

Inputs (all in outputs/):
    session1.txt, session2.txt          written by run_session_1/2.py
    memory_after_session1.txt           python inspect_memory.py --full > outputs/memory_after_session1.txt
    memory_after_session2.txt           python inspect_memory.py --full > outputs/memory_after_session2.txt

Usage:
    python build_demo_ui.py             # writes outputs/demo.html
    python build_demo_ui.py --serve     # also serves it on http://localhost:8000/demo.html

Autoplay: open demo.html?play for a self-running walkthrough (about two minutes).
record_demo.py records that walkthrough to outputs/demo.mp4.
"""

import difflib
import html
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import markdown
except ImportError:
    raise SystemExit("Missing dependency. Run:  pip install -r requirements.txt")


OUTPUT_DIR = Path("outputs")
PAGE = OUTPUT_DIR / "demo.html"
PORT = 8000

MEMORY_HEADER = re.compile(r"^--- (/\S+)  \(\d+ chars\) ---$")
KNOWN = {
    "session1.txt",
    "session2.txt",
    "memory_after_session1.txt",
    "memory_after_session2.txt",
}


def render_markdown(text: str) -> str:
    # Agent messages are concatenated without separators, so a horizontal
    # rule can end up glued to the previous sentence ("...answer you.---").
    text = re.sub(r"(?<=[^\s-])---\n", "\n\n---\n", text)
    # python-markdown is stricter than the agent's Markdown: nested list items
    # need a 4-space indent, and a list needs a blank line before it.
    item = r"(?:[-*+]|\d+\.) "
    text = re.sub(rf"^ {{2,3}}(?={item})", "    ", text, flags=re.MULTILINE)
    text = re.sub(rf"^(?!\s*{item})(\S.*)\n(?=\s*{item})", r"\1\n\n", text, flags=re.MULTILINE)
    rendered = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    return re.sub(r"~~(.+?)~~", r"<del>\1</del>", rendered)


def parse_session(path: Path) -> dict | None:
    """Split a session output file into its question and answer."""
    if not path.exists():
        return None
    raw = path.read_text()
    question = re.search(r"^Question: (.*)$", raw, re.MULTILINE)
    _, _, answer = raw.partition("--- ANSWER ---\n")
    return {
        "question": question.group(1) if question else "",
        "answer": answer.strip() or raw.strip(),
    }


def parse_memory(path: Path) -> dict[str, str] | None:
    """Parse the output of `inspect_memory.py --full` into {memory path: content}."""
    if not path.exists():
        return None
    memories: dict[str, list[str]] = {}
    current = None
    for line in path.read_text().splitlines():
        header = MEMORY_HEADER.match(line)
        if header:
            current = header.group(1)
            memories[current] = []
        elif current is not None:
            memories[current].append(line)
    return {name: "\n".join(lines).strip() for name, lines in memories.items()}


def diff_lines(before: str, after: str) -> tuple[str, int, int]:
    """Line diff as HTML. Unchanged lines far from a change are tagged `far`
    so the page can hide them by default. Returns (html, added, removed)."""
    a, b = before.splitlines(), after.splitlines()
    rows, added, removed = [], 0, 0

    def row(css: str, text: str) -> str:
        return f'<div class="line {css}">{html.escape(text) or "&nbsp;"}</div>'

    opcodes = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    for index, (tag, a1, a2, b1, b2) in enumerate(opcodes):
        if tag in ("replace", "delete"):
            removed += a2 - a1
            rows += [row("del", line) for line in a[a1:a2]]
        if tag in ("replace", "insert"):
            added += b2 - b1
            rows += [row("add", line) for line in b[b1:b2]]
        if tag == "equal":
            lines = b[b1:b2]
            # Keep one line of context next to each neighbouring change.
            keep_head = 1 if index > 0 else 0
            keep_tail = 1 if index < len(opcodes) - 1 else 0
            for i, line in enumerate(lines):
                near = bool(line.strip()) and (i < keep_head or i >= len(lines) - keep_tail)
                rows.append(row("ctx" if near else "ctx far", line))
            if len(lines) > keep_head + keep_tail and 0 < index < len(opcodes) - 1:
                rows.insert(len(rows) - keep_tail, '<div class="gap">⋯</div>')
    return "\n".join(rows), added, removed


def memory_section(before: dict[str, str] | None, after: dict[str, str] | None) -> str:
    if before is None or after is None:
        return (
            '<p class="empty">No memory snapshots yet. After each session, run '
            "<code>python inspect_memory.py --full &gt; outputs/memory_after_sessionN.txt</code>.</p>"
        )
    cards = []
    changed_files = total_added = total_removed = 0
    for name in sorted(set(before) | set(after)):
        old, new = before.get(name, ""), after.get(name, "")
        if name not in before:
            status, css = "New", "added"
        elif name not in after:
            status, css = "Deleted", "removed"
        elif old != new:
            status, css = "Rewritten", "changed"
        else:
            status, css = "Unchanged", "same"
        body, added, removed = diff_lines(old, new)
        if css != "same":
            changed_files += 1
            total_added += added
            total_removed += removed
        stats = (
            f'<span class="stat add">+{added}</span><span class="stat del">−{removed}</span>'
            if css != "same"
            else ""
        )
        toggle = '<button class="more" data-toggle="full">Show the whole file</button>' if css != "same" else ""
        cards.append(
            f'<details class="memory" {"open" if css != "same" else ""}>'
            f'<summary><span class="badge {css}">{status}</span><span class="file">{html.escape(name.lstrip("/"))}</span>{stats}</summary>'
            f'<div class="diff {"full" if css == "same" else ""}">{body}</div>{toggle}</details>'
        )
    headline = (
        f'<p class="headline"><strong>{changed_files}</strong> of {len(after)} memory file{"s" if len(after) > 1 else ""} '
        f'updated · <strong class="add-text">{total_added}</strong> lines written · '
        f'<strong class="del-text">{total_removed}</strong> lines replaced</p>'
    )
    return headline + "\n".join(cards)


def answers_section(s1: dict | None, s2: dict | None) -> str:
    def column(css: str, tag: str, title: str, session: dict | None, script: str) -> str:
        if session is None:
            body = f'<p class="empty">No output yet. Run <code>python {script}</code>.</p>'
            more = ""
        else:
            body = render_markdown(session["answer"])
            more = '<button class="more" data-toggle="open">Read the full answer</button>'
        return (
            f'<section class="answer {css}"><header><span class="tag">{tag}</span><h2>{title}</h2></header>'
            f'<div class="markdown clamp">{body}</div>{more}</section>'
        )

    return (
        '<div class="columns">'
        + column("before", "Session 1", "Empty memory", s1, "run_session_1.py")
        + column("after", "Session 2", "With its memory", s2, "run_session_2.py")
        + "</div>"
    )


def extras_section(paths: list[Path]) -> str:
    blocks = []
    for path in paths:
        session = parse_session(path)
        question = f'<p class="extra-question">{html.escape(session["question"])}</p>' if session["question"] else ""
        blocks.append(
            f'<section class="answer"><header><span class="tag">Session</span><h2>{html.escape(path.stem)}</h2></header>'
            f'{question}<div class="markdown">{render_markdown(session["answer"])}</div></section>'
        )
    return "\n".join(blocks)


CSS = """
:root { --bg:#f4f5f7; --card:#fff; --text:#161b26; --muted:#667085; --line:#e3e6ec; --accent:#2f54d8;
        --add-bg:#e2f6e8; --add:#12692b; --del-bg:#fde8e8; --del:#a61b1b; --code:#eef0f4; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#101319; --card:#1a1e27; --text:#e8ebf1; --muted:#98a1b3; --line:#2a303c; --accent:#8ea5ff;
          --add-bg:#11351e; --add:#7fe0a0; --del-bg:#431b1b; --del:#ff9d9d; --code:#252b37; }
}
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text); font:18px/1.6 system-ui, "Segoe UI", sans-serif; }
.top { position:sticky; top:0; z-index:2; background:var(--card); border-bottom:1px solid var(--line); padding:22px 40px 0; }
.question { margin:0 0 16px; font-size:26px; line-height:1.3; font-weight:700; max-width:44em; }
nav { display:flex; gap:8px; }
nav button { font:inherit; font-size:16px; font-weight:600; color:var(--muted); background:none; border:0;
             border-bottom:3px solid transparent; padding:8px 14px; cursor:pointer; }
nav button.active { color:var(--accent); border-bottom-color:var(--accent); }
main { padding:32px 40px 80px; max-width:1500px; margin:0 auto; }
.tab { display:none; } .tab.active { display:block; }
.columns { display:grid; grid-template-columns:1fr 1fr; gap:28px; align-items:start; }
@media (max-width: 900px) { .columns { grid-template-columns:1fr; } }
.answer { background:var(--card); border:1px solid var(--line); border-top:4px solid var(--line); border-radius:12px;
          margin-bottom:24px; overflow:hidden; }
.answer.after { border-top-color:var(--accent); }
.answer header { display:flex; align-items:baseline; gap:12px; padding:20px 28px 4px; }
.answer h2 { margin:0; font-size:22px; }
.tag { font-size:13px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.answer.after .tag { color:var(--accent); }
.markdown { padding:0 28px 8px; overflow-wrap:anywhere; }
.markdown.clamp { max-height:58vh; overflow:hidden; -webkit-mask-image:linear-gradient(#000 80%, transparent);
                  mask-image:linear-gradient(#000 80%, transparent); }
.markdown.clamp.open { max-height:none; -webkit-mask-image:none; mask-image:none; }
.markdown h1, .markdown h2, .markdown h3 { font-size:19px; margin:22px 0 6px; }
.markdown table { border-collapse:collapse; width:100%; font-size:16px; margin:12px 0; }
.markdown th, .markdown td { border-bottom:1px solid var(--line); padding:7px 10px 7px 0; text-align:left; vertical-align:top; }
.markdown code, .empty code { background:var(--code); padding:1px 6px; border-radius:4px; font-size:.9em; }
.markdown hr { display:none; }
.markdown blockquote { margin:12px 0; padding:2px 16px; border-left:3px solid var(--line); color:var(--muted); }
.markdown del { color:var(--del); }
.more { display:block; width:100%; font:inherit; font-size:15px; font-weight:600; color:var(--accent); background:none;
        border:0; border-top:1px solid var(--line); padding:12px; cursor:pointer; }
.headline { font-size:30px; line-height:1.3; font-weight:500; margin:0 0 28px; }
.headline strong { font-weight:800; } .add-text { color:var(--add); } .del-text { color:var(--del); }
.memory { background:var(--card); border:1px solid var(--line); border-radius:12px; margin-bottom:16px; overflow:hidden; }
.memory summary { display:flex; align-items:center; gap:12px; padding:16px 24px; cursor:pointer; list-style:none; }
.memory summary::-webkit-details-marker { display:none; }
.file { font-size:20px; font-weight:700; margin-right:auto; }
.badge { font-size:13px; font-weight:700; padding:3px 11px; border-radius:99px; background:var(--code); color:var(--muted); }
.badge.added { background:var(--add-bg); color:var(--add); } .badge.removed { background:var(--del-bg); color:var(--del); }
.badge.changed { background:var(--accent); color:var(--card); }
.stat { font-size:14px; font-weight:700; padding:2px 8px; border-radius:6px; }
.stat.add { background:var(--add-bg); color:var(--add); } .stat.del { background:var(--del-bg); color:var(--del); }
.diff { border-top:1px solid var(--line); padding:12px 0; font:15px/1.65 ui-monospace, Consolas, monospace; }
.line { white-space:pre-wrap; padding:1px 24px; overflow-wrap:anywhere; border-left:4px solid transparent; }
.line.add { background:var(--add-bg); color:var(--add); border-left-color:var(--add); }
.line.del { background:var(--del-bg); color:var(--del); border-left-color:var(--del); text-decoration:line-through;
            text-decoration-color:color-mix(in srgb, var(--del) 45%, transparent); }
.line.ctx { color:var(--muted); }
.gap { color:var(--muted); padding:2px 24px; line-height:1; }
.diff:not(.full) .far { display:none; } .diff.full .gap { display:none; }
.extra-question { margin:0; padding:8px 28px 12px; font-weight:600; color:var(--muted); }
.empty { color:var(--muted); padding:16px 0; }
/* Autoplay mode (demo.html?play) */
#stage { position:fixed; inset:0; z-index:10; display:none; flex-direction:column; justify-content:center; gap:28px;
         padding:0 12vw; background:var(--bg); opacity:0; transition:opacity .6s; }
#stage.on { opacity:1; }
#stage .kicker { font-size:20px; font-weight:700; letter-spacing:.1em; text-transform:uppercase; color:var(--accent); margin:0; }
#stage .big { font-size:52px; line-height:1.2; font-weight:800; margin:0; }
#stage .small { font-size:20px; color:var(--muted); margin:0; }
#caption { position:fixed; left:0; right:0; bottom:0; z-index:5; display:none; padding:20px 40px; background:var(--text);
           color:var(--bg); font-size:24px; font-weight:600; text-align:center; }
body.playing { zoom:1.3; }  /* larger text so the recording stays readable */
.playing #stage { display:flex; } .playing #caption { display:block; }
.playing main { padding-bottom:140px; } .playing .more { display:none; }
.playing .markdown.clamp { max-height:none; -webkit-mask-image:none; mask-image:none; }
.playing .answer, .playing .memory, .playing .headline { transition:opacity .6s; }
.playing .reveal > * { opacity:0; transform:translateY(8px); transition:opacity .45s, transform .45s; }
.playing .reveal > .shown { opacity:1; transform:none; }
.playing .dim { opacity:.12; }
"""

JS = """
document.querySelectorAll('nav button').forEach(button => button.addEventListener('click', () => {
  document.querySelectorAll('nav button, .tab').forEach(el => el.classList.remove('active'));
  button.classList.add('active');
  document.getElementById(button.dataset.tab).classList.add('active');
  window.scrollTo(0, 0);
}));
document.querySelectorAll('button.more').forEach(button => button.addEventListener('click', () => {
  const on = button.previousElementSibling.classList.toggle(button.dataset.toggle);
  button.dataset.label = button.dataset.label || button.textContent;
  button.textContent = on ? 'Collapse' : button.dataset.label;
}));

// Autoplay: open demo.html?play for a self-running walkthrough (about two minutes),
// meant to be screen-recorded. record_demo.py turns it into an mp4.
if (new URLSearchParams(location.search).has('play')) {
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const stage = document.getElementById('stage');
  const captionBar = document.getElementById('caption');
  const caption = text => { captionBar.textContent = text; };
  const showStage = async (kicker, big, small, ms) => {
    stage.innerHTML = '';
    for (const [css, text] of [['kicker', kicker], ['big', big], ['small', small]]) {
      const el = document.createElement('p'); el.className = css; el.textContent = text; stage.appendChild(el);
    }
    stage.style.display = 'flex';
    await sleep(50); stage.classList.add('on');
    await sleep(ms);
    stage.classList.remove('on'); await sleep(600); stage.style.display = 'none';
  };
  const scrollDown = async (distance, ms) => {
    const start = window.scrollY, t0 = performance.now();
    await new Promise(done => {
      const tick = now => {
        const t = Math.min((now - t0) / ms, 1);
        window.scrollTo(0, start + distance * (t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2));
        t < 1 ? requestAnimationFrame(tick) : done();
      };
      requestAnimationFrame(tick);
    });
  };

  // Show an answer block by block, at reading pace, scrolling so that the
  // newest block always stays above the caption bar.
  const reveal = async container => {
    for (const item of container.children) {
      item.classList.add('shown');
      const overflow = item.getBoundingClientRect().bottom - (captionBar.getBoundingClientRect().top - 40);
      if (overflow > 0) await scrollDown(overflow, 500);
      await sleep(Math.min(Math.max(item.textContent.length * 4, 450), 1600));
    }
  };
  const backToTop = () => scrollDown(-window.scrollY, 900);

  (async () => {
    document.body.classList.add('playing');
    const [before, after] = document.querySelectorAll('#answers .answer');
    const texts = document.querySelectorAll('#answers .markdown');
    texts.forEach(el => el.classList.add('reveal'));
    const question = document.querySelector('.question').textContent;

    await showStage('Same question, two sessions', question, 'Replay of recorded sessions', 6000);

    if (before && after) {
      after.classList.add('dim');
      caption('Session 1 — the agent reads the documents for the first time. Its memory is empty.');
      await reveal(texts[0]);
      await sleep(2500);

      await backToTop();
      caption('Session 2 — new conversation, updated documents. All it has left is its memory.');
      before.classList.add('dim'); after.classList.remove('dim');
      await reveal(texts[1]);
      await sleep(2500);

      await backToTop();
      caption('Same question, two answers.');
      before.classList.remove('dim');
      await sleep(4000);
    }

    const memoryTab = document.querySelector('nav button[data-tab="memory"]');
    const cards = [...document.querySelectorAll('#memory .memory')];
    if (memoryTab && cards.length) {
      cards.forEach(card => card.classList.add('dim'));
      memoryTab.click();
      caption('What the agent changed in its memory between the two sessions');
      await sleep(4000);
      cards.forEach(card => card.classList.remove('dim'));
      caption('Red: what it knew. Green: what it rewrote.');
      await sleep(2500);
      const distance = Math.min(document.documentElement.scrollHeight - window.innerHeight, 2600);
      if (distance > 0) await scrollDown(distance, Math.max(6000, distance * 7));
      await sleep(2500);
    }

    captionBar.style.display = 'none';
    await showStage('Institutional Memory Agent', 'Same agent, same question, a better answer.',
                    'The difference: what it chose to remember, and what it agreed to correct.', 6000);
    stage.style.display = 'flex'; stage.classList.add('on');
    window.demoFinished = true;
  })();
}
"""


def build() -> Path:
    if not OUTPUT_DIR.exists():
        raise SystemExit("No outputs/ folder yet. Run run_session_1.py first.")

    s1 = parse_session(OUTPUT_DIR / "session1.txt")
    s2 = parse_session(OUTPUT_DIR / "session2.txt")
    extras = sorted(p for p in OUTPUT_DIR.glob("*.txt") if p.name not in KNOWN)
    question = (s1 or s2 or {}).get("question", "")

    tabs = [
        ("answers", "Answers", answers_section(s1, s2)),
        (
            "memory",
            "Memory",
            memory_section(
                parse_memory(OUTPUT_DIR / "memory_after_session1.txt"),
                parse_memory(OUTPUT_DIR / "memory_after_session2.txt"),
            ),
        ),
    ]
    if extras:
        tabs.append(("extras", "Other sessions", extras_section(extras)))

    buttons = "".join(
        f'<button data-tab="{tab_id}" class="{"active" if i == 0 else ""}">{label}</button>'
        for i, (tab_id, label, _) in enumerate(tabs)
    )
    panels = "".join(
        f'<div id="{tab_id}" class="tab {"active" if i == 0 else ""}">{content}</div>'
        for i, (tab_id, _, content) in enumerate(tabs)
    )

    PAGE.write_text(
        f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Institutional Memory Agent — demo</title>
<style>{CSS}</style>
</head>
<body>
<div class="top">
  <p class="question">“{html.escape(question)}”</p>
  <nav>{buttons}</nav>
</div>
<main>{panels}</main>
<div id="stage"></div>
<div id="caption"></div>
<script>{JS}</script>
</body>
</html>
""",
        encoding="utf-8",
    )
    return PAGE


def main() -> None:
    page = build()
    print(f"Wrote {page}")
    if "--serve" in sys.argv:
        handler = partial(SimpleHTTPRequestHandler, directory=str(OUTPUT_DIR))
        print(f"Serving on http://localhost:{PORT}/{page.name}  (Ctrl+C to stop)")
        try:
            ThreadingHTTPServer(("127.0.0.1", PORT), handler).serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
