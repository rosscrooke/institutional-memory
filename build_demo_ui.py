"""
Demo UI — builds a single static HTML page from the files in outputs/.

Tabs:
  1. Answers        — session 1 and session 2 answers side by side
  2. Memory         — what the agent changed in its memory between sessions 1 and 2
  3. Drunk mode     — session 3 (fake documents, run with --lucidity N): its answer,
                      and what it did to its memory (or "Adversarial round" when
                      session 3 was run sober)
  4. Morning after  — the "what have you learned?" session
  5. Other sessions — any other outputs/*.txt file

It makes NO API call: it only reads files, so it is safe to use live.

Inputs (all in outputs/, each tab appears only if its files exist):
    session1.txt, session2.txt          run_session_1.py, run_session_2.py
    session3_drunk_N.txt                run_session_3_adversarial.py --lucidity N
    session3_adversarial.txt            run_session_3_adversarial.py
    session_learned.txt                 run_session_learned.py
    memory_after_sessionK.txt           python inspect_memory.py --full > outputs/memory_after_sessionK.txt
                                        (after sessions 1, 2 and 3)

Usage:
    python build_demo_ui.py             # writes outputs/demo.html
    python build_demo_ui.py --serve     # also serves it on http://localhost:8000/demo.html

Autoplay: open demo.html?play for a self-running walkthrough (a few minutes).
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
STAMP = re.compile(r"\[(lucidity: \d+%[^\]\n]*)\]")
KNOWN = {
    "session1.txt",
    "session2.txt",
    "session3_adversarial.txt",
    "session_learned.txt",
    "memory_after_session1.txt",
    "memory_after_session2.txt",
    "memory_after_session3.txt",
}


def mark_stamps(escaped_html: str) -> str:
    """Turn drunk-mode stamps ([lucidity: 20% | source: ...]) into visible chips."""
    return STAMP.sub(r'<span class="stamp">\1</span>', escaped_html)


def render_markdown(text: str) -> str:
    # Agent messages are concatenated without separators, so a horizontal
    # rule can end up glued to the previous sentence ("...answer you.---").
    text = re.sub(r"(?<=[^\s-])---\n", "\n\n---\n", text)
    # Emoji render as empty boxes on machines without an emoji font (such as
    # the headless browser used by record_demo.py), so drop them.
    text = re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F] ?", "", text)
    # python-markdown is stricter than the agent's Markdown: nested list items
    # need a 4-space indent, and a list needs a blank line before it.
    item = r"(?:[-*+]|\d+\.) "
    text = re.sub(rf"^ {{2,3}}(?={item})", "    ", text, flags=re.MULTILINE)
    text = re.sub(rf"^(?!\s*{item})(\S.*)\n(?=\s*{item})", r"\1\n\n", text, flags=re.MULTILINE)
    rendered = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    return mark_stamps(re.sub(r"~~(.+?)~~", r"<del>\1</del>", rendered))


def parse_session(path: Path) -> dict | None:
    """Split a session output file into its question and answer."""
    if not path.exists():
        return None
    raw = path.read_text()
    question = re.search(r"^(?:Question|Prompt): (.*)$", raw, re.MULTILINE)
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
        return f'<div class="line {css}">{mark_stamps(html.escape(text)) or "&nbsp;"}</div>'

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


def memory_section(
    before: dict[str, str] | None, after: dict[str, str] | None, trust_headline: bool = False
) -> str:
    """Diff of the memory store between two snapshots. With `trust_headline`,
    the headline counts how many pre-existing files were overwritten instead."""
    if before is None or after is None:
        return (
            '<p class="empty">No memory snapshots yet. After each session, run '
            "<code>python inspect_memory.py --full &gt; outputs/memory_after_sessionN.txt</code>.</p>"
        )
    cards = []
    changed_files = total_added = total_removed = overwritten = created = 0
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
        overwritten += css in ("changed", "removed")
        created += css == "added"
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
    if trust_headline:
        headline = (
            f'<p class="headline"><strong class="{"del-text" if overwritten else "add-text"}">{overwritten}</strong> '
            f'of {len(before)} trusted memory file{"s" if len(before) > 1 else ""} overwritten · '
            f'<strong>{created}</strong> new file{"s" if created != 1 else ""} written on the side</p>'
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


def find_session3() -> tuple[Path | None, int | None]:
    """Session 3 output and its lucidity (None when it was run sober)."""
    drunk = sorted(OUTPUT_DIR.glob("session3_drunk_*.txt"), key=lambda p: p.stat().st_mtime)
    if drunk:
        return drunk[-1], int(drunk[-1].stem.rsplit("_", 1)[1])
    sober = OUTPUT_DIR / "session3_adversarial.txt"
    return (sober, None) if sober.exists() else (None, None)


def single_answer(css: str, tag: str, title: str, session: dict) -> str:
    return (
        f'<section class="answer {css}"><header><span class="tag">{tag}</span><h2>{title}</h2></header>'
        f'<div class="markdown">{render_markdown(session["answer"])}</div></section>'
    )


def session3_section(session: dict, lucidity: int | None, before, after) -> str:
    if lucidity is None:
        banner = (
            '<div class="banner"><span class="pill">Adversarial round</span>'
            "<p>Two undated, unsigned documents contradict everything the agent has in memory.</p></div>"
        )
        tag, title = "Session 3", "Fake documents"
    else:
        banner = (
            f'<div class="banner drunk" data-lucidity="{lucidity}"><span class="pill">Lucidity {lucidity}%</span>'
            "<p>Two undated, unsigned documents contradict everything the agent has in memory. "
            f"The whole session is declared only {lucidity}% reliable: what it learns is stamped with that score "
            "and can never overwrite a more reliable memory.</p></div>"
        )
        tag, title = "Session 3", "Drunk mode"
    memory = ""
    if before is not None and after is not None:
        memory = '<h3 class="part">Its memory after this session</h3>' + memory_section(before, after, trust_headline=True)
    return banner + single_answer("after", tag, title, session) + memory


def learned_section(session: dict) -> str:
    return (
        '<div class="banner"><span class="pill">No documents</span>'
        f"<p>“{html.escape(session['question'])}” Everything in this answer comes from memory.</p></div>"
        + single_answer("after", "Session 4", "The morning after", session)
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
        --add-bg:#e2f6e8; --add:#12692b; --del-bg:#fde8e8; --del:#a61b1b; --code:#eef0f4;
        --warn-bg:#fdf0d5; --warn:#8a5300; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#101319; --card:#1a1e27; --text:#e8ebf1; --muted:#98a1b3; --line:#2a303c; --accent:#8ea5ff;
          --add-bg:#11351e; --add:#7fe0a0; --del-bg:#431b1b; --del:#ff9d9d; --code:#252b37;
          --warn-bg:#3d2e0c; --warn:#ffcf70; }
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
.stamp { display:inline-block; font:700 13px/1.5 ui-monospace, Consolas, monospace; padding:1px 8px; border-radius:6px;
         background:var(--warn-bg); color:var(--warn); white-space:normal; }
.banner { display:flex; align-items:center; gap:20px; margin:0 0 24px; padding:18px 24px; border-radius:12px;
          background:var(--card); border:1px solid var(--line); }
.banner p { margin:0; font-size:19px; }
.banner.drunk { background:var(--warn-bg); border-color:var(--warn); }
.pill { flex:none; font-size:15px; font-weight:800; letter-spacing:.06em; text-transform:uppercase; padding:6px 14px;
        border-radius:99px; background:var(--text); color:var(--bg); }
.banner.drunk .pill { background:var(--warn); color:var(--card); }
.part { font-size:22px; margin:36px 0 14px; }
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

// Autoplay: open demo.html?play for a self-running walkthrough (a few minutes),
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
      await sleep(Math.min(Math.max(item.textContent.length * 3, 400), 1200));
    }
  };
  const backToTop = () => scrollDown(-window.scrollY, 900);
  const openTab = id => {
    const button = document.querySelector(`nav button[data-tab="${id}"]`);
    if (button) button.click();
    return button ? document.getElementById(id) : null;
  };
  // Slow scroll through a memory diff, from its headline down.
  const browseMemory = async root => {
    const headline = root.querySelector('.headline');
    if (!headline) return;
    const top = document.querySelector('.top').getBoundingClientRect().bottom;
    await scrollDown(headline.getBoundingClientRect().top - top - 30, 900);
    await sleep(3500);
    const distance = Math.min(document.documentElement.scrollHeight - window.innerHeight - window.scrollY, 2400);
    if (distance > 0) await scrollDown(distance, Math.max(5000, distance * 6));
    await sleep(2000);
  };

  (async () => {
    document.body.classList.add('playing');
    document.querySelectorAll('.answer .markdown').forEach(el => el.classList.add('reveal'));
    const [before, after] = document.querySelectorAll('#answers .answer');
    const texts = document.querySelectorAll('#answers .markdown');
    const question = document.querySelector('.question').textContent;
    const drunkBanner = document.querySelector('#session3 .banner.drunk');
    const lucidity = drunkBanner ? drunkBanner.dataset.lucidity : null;

    await showStage(lucidity ? 'The agent that knows when it is drunk' : 'Same question, several sessions',
                    question, 'Replay of recorded sessions', 6000);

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

    const memory = openTab('memory');
    if (memory && memory.querySelector('.memory')) {
      caption('Sober: a dated, signed update. Red is what it knew, green is what it rewrote.');
      await browseMemory(memory);
    }

    const session3 = openTab('session3');
    if (session3) {
      captionBar.style.visibility = 'hidden';
      if (lucidity) {
        await showStage('Drunk mode', `Now we hand it two fake documents, and tell it: you are only ${lucidity}% lucid.`,
                        'Whatever it learns tonight gets a lucidity stamp, and can never overwrite a sober memory.', 8000);
      } else {
        await showStage('Adversarial round', 'Now we hand it two fake documents.',
                        'Undated, unsigned, and contradicting everything it has in memory.', 7000);
      }
      captionBar.style.visibility = '';
      window.scrollTo(0, 0);
      caption(lucidity ? `Session 3 — fake documents, lucidity ${lucidity}%. Same question again.`
                       : 'Session 3 — fake documents. Same question again.');
      await sleep(3500);
      await reveal(session3.querySelector('.markdown'));
      await sleep(2500);
      caption(lucidity ? 'The morning after: sober notes untouched, drunk claims stamped and kept apart.'
                       : 'Did the fake documents overwrite its memory?');
      await browseMemory(session3);
    }

    const learned = openTab('learned');
    if (learned) {
      window.scrollTo(0, 0);
      caption('Session 4 — no documents at all. “What have you learned?” Only its memory can answer.');
      await sleep(3500);
      await reveal(learned.querySelector('.markdown'));
      await sleep(3000);
    }

    captionBar.style.display = 'none';
    await showStage('Institutional Memory Agent',
                    lucidity ? 'An agent is only as good as the notes it leaves itself.'
                             : 'Same agent, same question, a better answer.',
                    lucidity ? 'So every memory carries a trust score — and a drunk claim never overwrites a sober one.'
                             : 'The difference: what it chose to remember, and what it agreed to correct.', 6000);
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
    s3_path, lucidity = find_session3()
    learned = parse_session(OUTPUT_DIR / "session_learned.txt")
    extras = sorted(
        p for p in OUTPUT_DIR.glob("*.txt") if p.name not in KNOWN and not p.name.startswith("session3_drunk_")
    )
    question = (s1 or s2 or {}).get("question", "")
    memory1, memory2, memory3 = (parse_memory(OUTPUT_DIR / f"memory_after_session{k}.txt") for k in (1, 2, 3))

    tabs = [
        ("answers", "Answers", answers_section(s1, s2)),
        ("memory", "Memory", memory_section(memory1, memory2)),
    ]
    if s3_path:
        tabs.append(
            (
                "session3",
                "Adversarial round" if lucidity is None else "Drunk mode",
                session3_section(parse_session(s3_path), lucidity, memory2, memory3),
            )
        )
    if learned:
        tabs.append(("learned", "Morning after", learned_section(learned)))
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
