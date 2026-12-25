"""LOOM: weaves a page's words into a website. No model is involved, and it takes no time.

Each layout is a different idea of a website, not a different skin. Text is escaped
here, and the result still goes through the sanitizer like any other page.
"""
import re
from dataclasses import dataclass
from html import escape
from random import Random

from engines.loom import ornament
from engines.loom.theme import CUTS, PALETTES, TYPE, chance
from models.drafts import Block, PageContent

LINK = re.compile(r"\[([^\]\[]+)\]\(([^)\s]+)\)")


@dataclass
class Sheet:
    address: str
    site_name: str
    year: int
    theme: dict
    content: PageContent
    dice: Random  # settles details that differ between pages of a site

    @property
    def host(self) -> str:
        return self.address.partition("/")[0]

    def site_dice(self) -> Random:
        return Random(self.theme["seed"])


# Words

def _href(address: str) -> str:
    address = re.sub(r"^\w+://", "", address.strip())
    return "https://" + address if "." in address.split("/")[0] else "/" + address.lstrip("/")


def inline(text: str) -> str:
    """Escapes text, keeping [links](address), **strong** and *emphasis*."""
    out, at = [], 0
    for match in LINK.finditer(text):
        out += [escape(text[at:match.start()]),
                f'<a href="{escape(_href(match[2]), quote=True)}">{escape(match[1])}</a>']
        at = match.end()
    out.append(escape(text[at:]))
    marked = re.sub(r"\*\*([^*<>]+)\*\*", r"<strong>\1</strong>", "".join(out))
    return re.sub(r"(?<!\*)\*([^*<>]+)\*(?!\*)", r"<em>\1</em>", marked)


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def link(label: str, address: str) -> str:
    return f'<a href="{escape(_href(address), quote=True)}">{escape(label)}</a>'


def heading(block: Block, level: int = 2) -> str:
    return f"<h{level}>{inline(block.heading)}</h{level}>" if block.heading.strip() else ""


def table(block: Block) -> str:
    rows = [cells(line) for line in block.lines if not re.fullmatch(r"[\s|:-]*", line)]
    if not rows:
        return ""
    width = max(map(len, rows))
    head, *body = rows
    if not body:
        head, body = [], rows
    top = "<thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head + [""] * (width - len(head))) + "</tr></thead>"
    return ('<div class="scroll"><table>' + (top if head else "") + "<tbody>"
            + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row + [""] * (width - len(row))) + "</tr>"
                      for row in body) + "</tbody></table></div>")


def paragraphs(block: Block) -> str:
    return "".join(f"<p>{inline(line)}</p>" for line in block.lines)


def bullets(block: Block) -> str:
    return "<ul>" + "".join(f"<li>{inline(line)}</li>" for line in block.lines) + "</ul>"


def post_parts(line: str) -> tuple[str, str, str]:
    """Who, when and what, from `who | when | what` or, as models often write it, `who: what`."""
    timed = re.match(r"\W*([^|:()\n]{2,40}?)\s*\(([^()]{3,20})\)[:\s]+(.+)", line, re.S)
    if timed:
        return timed[1], timed[2], timed[3]
    parts = cells(line)
    if len(parts) >= 3:
        return parts[0], parts[1], " ".join(parts[2:])
    if len(parts) == 2:
        return parts[0], "", parts[1]
    who, colon, said = line.replace(":\n", ": ").partition(": ")
    return (who, "", said) if colon and len(who) < 40 else ("", "", line)


def posts(block: Block) -> str:
    out = []
    for line in block.lines:
        who, when, said = post_parts(line)
        out.append(f'<div class="post"><p class="who"><b>{inline(who)}</b> <span>{inline(when)}</span></p>'
                   f"<p>{inline(said)}</p></div>")
    return "".join(out)


def body(block: Block) -> str:
    """The plain way to show a block. Layouts replace the kinds they care about."""
    if block.kind == "table" and any("|" in line for line in block.lines):
        return table(block)
    if block.kind == "posts":
        return posts(block)
    if block.kind in ("list", "table"):
        return bullets(block)
    if block.kind == "quote":
        return f"<blockquote>{paragraphs(block)}</blockquote>"
    return paragraphs(block)


def section(block: Block, extra: str = "") -> str:
    return f'<section class="b {block.kind} {extra}">{heading(block)}{body(block)}</section>'


def mark(sheet: Sheet, dice: Random, size: int, usual=ornament.emblem) -> str:
    """The site's emblem. Half the sites of a found universe carry its sigil."""
    drawn = usual(dice, size)
    if "sigil" in sheet.theme and dice.random() < 0.5:
        return ornament.sigil(sheet.theme["sigil"], size)
    return drawn


def navigation(sheet: Sheet, between: str = "") -> str:
    items = [link("Front page", sheet.host), *(link(label, address) for label, address in sheet.theme["nav"])]
    return f"<nav>{between.join(items)}</nav>"


def onward(sheet: Sheet, title: str) -> str:
    items = "".join(f"<li>{link(item.label, item.address)}</li>" for item in sheet.content.links)
    return f'<aside class="onward"><h2>{title}</h2><ul>{items}</ul></aside>' if items else ""


# Layouts: each returns (body, css)

def ledger(s: Sheet):
    c, dice = s.content, s.site_dice()
    notes = [b for b in c.blocks if b.kind == "notice"]
    main = "".join(section(b) for b in c.blocks if b.kind != "notice")
    small = "".join(f"<li>{inline(line)}</li>" for b in notes for line in b.lines)
    html = (f'<div class="book"><header>{mark(s, dice, 104, ornament.rosette)}<p class="site">{escape(s.site_name)}</p>'
            f"{navigation(s)}</header><h1>{inline(c.title)}</h1><p class=\"tag\">{inline(c.tagline)}</p>{main}"
            f"{onward(s, 'Also at your disposal')}"
            f'{f"<footer><ol>{small}</ol></footer>" if small else ""}'
            f'<p class="folio">Folio {s.dice.randrange(11, 980)}</p></div>')
    return html, """
body{padding:clamp(.6rem,3vw,2.5rem);line-height:1.55}
.book{max-width:50rem;margin:auto;border:3px double var(--accent);outline:1px solid var(--accent);outline-offset:5px;padding:clamp(1rem,5vw,3.2rem);background:linear-gradient(90deg,transparent 2.1rem,var(--second) 2.1rem,var(--second) calc(2.1rem + 1px),transparent calc(2.1rem + 1px)),var(--panel)}
header{text-align:center;color:var(--accent)}.site{font:small-caps 700 clamp(1.5rem,5vw,2.3rem)/1.1 var(--display);margin:.4rem 0}
nav{display:flex;flex-wrap:wrap;justify-content:center;gap:.2rem 1.4rem;border-block:1px solid var(--accent);padding:.45rem 0;font-size:.92rem}
h1{font-size:clamp(1.5rem,4vw,2rem);font-weight:400;font-style:italic;margin:2rem 0 .2rem}.tag{margin:0 0 1.6rem}
h2{font:small-caps 700 1.2rem var(--display);color:var(--accent);border-bottom:1px solid var(--accent);margin:2rem 0 .7rem}
table{font-variant-numeric:tabular-nums;background:var(--ground)}td,th{border-inline:1px solid var(--second);border-bottom:1px solid var(--second)}th{border-bottom:3px double var(--accent)}td:last-child{text-align:right}
footer{font-size:.78rem;border-top:1px solid var(--accent);margin-top:2rem}.folio{text-align:right;font-size:.8rem;font-style:italic}
.onward ul{columns:2;padding:0;list-style:none}
@media(max-width:40rem){.book{background:var(--panel)}.onward ul{columns:1}}"""


def reference(s: Sheet):
    c = s.content
    margin = [b for b in c.blocks if b.kind in ("notice", "quote")]
    main = [b for b in c.blocks if b not in margin]
    contents = "".join(f'<li><a href="#s{n}">{escape(b.heading)}</a></li>' for n, b in enumerate(main, 1) if b.heading)
    html = (f'<header><p class="site">{escape(s.site_name)}</p>{navigation(s, " / ")}</header><div class="page"><main>'
            f"<h1>{inline(c.title)}</h1><p class=\"tag\">{inline(c.tagline)}</p>"
            f'{f"<div class=contents><b>Contents</b><ol>{contents}</ol></div>" if len(main) > 2 else ""}'
            + "".join(f'<section id="s{n}" class="b {b.kind}">{heading(b)}{body(b)}</section>' for n, b in enumerate(main, 1))
            + f'</main><div class="margin">{"".join(section(b) for b in margin)}{onward(s, "See also")}</div></div>'
            f'<footer>Revision {s.dice.randrange(12, 4000)}. Last touched in {s.year}.</footer>')
    return html, """
body{line-height:1.6;font-size:1rem;counter-reset:part}header{border-bottom:5px solid var(--accent);padding:.8rem clamp(1rem,5vw,4rem);display:flex;flex-wrap:wrap;gap:.3rem 2rem;align-items:baseline}
.site{font:italic 700 1.6rem var(--display);margin:0}nav{font-size:.9rem}
.page{display:grid;grid-template-columns:minmax(0,38rem) minmax(0,15rem);gap:clamp(1.5rem,5vw,4rem);padding:1.5rem clamp(1rem,5vw,4rem)}
h1{font-size:clamp(1.9rem,5vw,2.8rem);font-weight:400;margin:.3rem 0;border-bottom:1px solid var(--second)}.tag{font-style:italic}
main h2{font-size:1.3rem;font-weight:400;margin:2rem 0 .4rem}main section h2::before{counter-increment:part;content:counter(part) ". ";color:var(--accent)}
.contents{background:var(--panel);border:1px solid var(--second);padding:.7rem 1rem;display:inline-block;font-size:.9rem}.contents ol{margin:.3rem 0 0}
.margin{font-size:.85rem;border-left:1px dotted var(--accent);padding-left:1.1rem}.margin h2{font-size:1rem;color:var(--accent)}.margin blockquote{margin:0}
footer{padding:1rem clamp(1rem,5vw,4rem);font-size:.8rem;border-top:1px solid var(--second)}
@media(max-width:46rem){.page{grid-template-columns:minmax(0,1fr)}.margin{border-left:0;border-top:1px dotted var(--accent);padding:0}}"""


def stall(s: Sheet):
    c, dice, cards = s.content, s.site_dice(), []

    def card(inside, kind=""):
        tilt = s.dice.choice((-2.4, -1.6, -.8, .7, 1.4, 2.2))
        cards.append(f'<div class="card {kind} t{s.dice.randrange(3)}" style="transform:rotate({tilt}deg)">{inside}</div>')

    for block in c.blocks:
        rows = [cells(line) for line in block.lines]
        if block.kind == "table" and len(rows) > 1:
            cards.append(f'<div class="cry">{heading(block)}</div>')
            for row in rows[1:]:
                price = next((n for n in range(len(row) - 1, 0, -1) if re.search(r"\d", row[n])), None)
                rest = [cell for n, cell in enumerate(row[1:], 1) if n != price]
                card(f"<h3>{inline(row[0])}</h3>" + (f'<p class="price">{inline(row[price])}</p>' if price else "")
                     + "".join(f"<p>{inline(cell)}</p>" for cell in rest if cell), "ware")
        else:
            card(heading(block) + body(block), block.kind)
    html = (f'<header>{ornament.burst(dice, 72)}<p class="site">{escape(s.site_name)}</p>{ornament.burst(dice, 72)}</header>'
            f"{navigation(s)}<h1>{inline(c.title)}</h1><p class=\"tag\">{inline(c.tagline)}</p>"
            f'<div class="rows">{"".join(cards)}</div>{onward(s, "Other alleys")}')
    return html, """
body{padding:1rem clamp(.8rem,4vw,3rem) 3rem;line-height:1.4;background:radial-gradient(ellipse at 20% 0,var(--panel),transparent 60%),var(--ground)}
header{display:flex;justify-content:center;align-items:center;gap:1rem;color:var(--second)}.site{font:400 clamp(2.3rem,10vw,5.5rem)/.95 var(--display);text-transform:uppercase;margin:0;color:var(--accent);transform:rotate(-2deg)}
nav{display:flex;flex-wrap:wrap;justify-content:center;gap:.4rem 1.2rem;margin:1rem 0;text-transform:uppercase;font-weight:700}
h1{font:400 clamp(1.4rem,5vw,2.5rem) var(--display);margin:1.5rem 0 0}.tag{font-size:1.15rem;margin:.2rem 0 1.4rem}
.rows{display:flex;flex-wrap:wrap;gap:1.5rem;align-items:flex-start}.cry{flex-basis:100%}.cry h2{margin:.6rem 0 0;font-size:1.8rem;color:var(--accent)}
.card{flex:1 1 15rem;max-width:32rem;padding:1rem 1.2rem;border:3px solid var(--accent);background:var(--panel)}.card.ware{flex:0 1 14rem}.t1{border-color:var(--second);border-style:dashed}.t2{border-width:1px 9px 9px 1px}
h2,h3{font:400 1.45rem/1.1 var(--display);text-transform:uppercase;margin:0 0 .5rem}.price{font:400 2.4rem/1 var(--display);color:var(--accent);margin:.2rem 0}
.onward{margin-top:2.5rem;border-top:6px dotted var(--second)}.onward ul{display:flex;flex-wrap:wrap;gap:.5rem 2rem;padding:0;list-style:none;font-size:1.15rem}"""


def broadsheet(s: Sheet):
    c = s.content
    lead, *rest = c.blocks
    figures = next((b for b in c.blocks if b.kind == "table"), None)
    ticker = "".join(f"<span>{inline(' '.join(cells(line)[:2]))}</span>" for line in (figures.lines[1:6] if figures else []))
    html = (f'<header><p class="ear">{escape(c.tagline)}</p><p class="site">{escape(s.site_name)}</p>'
            f'<p class="ear">Night edition, {s.year}<br>No. {s.dice.randrange(4000, 31000)}</p></header>{navigation(s)}'
            f'{f"<p class=ticker>{ticker}</p>" if ticker else ""}<h1>{inline(c.title)}</h1>'
            f'<div class="lead">{section(lead)}</div><div class="cols">{"".join(section(b) for b in rest)}'
            f'{onward(s, "Elsewhere in print")}</div>')
    return html, """
body{padding:0 clamp(.8rem,4vw,3.5rem) 3rem;line-height:1.42}
header{display:grid;grid-template-columns:1fr auto 1fr;gap:1rem;align-items:center;border-bottom:1px solid var(--ink);padding:.8rem 0}.site{font:700 clamp(2.2rem,8vw,5rem)/.9 var(--display);letter-spacing:-.03em;margin:0;text-align:center}.ear{font-size:.8rem;margin:0}.ear:last-child{text-align:right}
nav{display:flex;flex-wrap:wrap;gap:.2rem 1.6rem;border-bottom:4px solid var(--ink);padding:.35rem 0;font:700 .9rem var(--display);text-transform:uppercase}
.ticker{background:var(--ink);color:var(--ground);margin:0;padding:.4rem .8rem;font:.95rem Consolas,monospace;display:flex;flex-wrap:wrap;gap:.2rem 2rem}.ticker a{color:inherit}
h1{font:700 clamp(2rem,6.5vw,4.2rem)/.98 var(--display);margin:1.3rem 0 .8rem;letter-spacing:-.02em}
.lead{font-size:1.15rem;border-bottom:1px solid var(--ink);padding-bottom:1rem;max-width:62rem}.lead p:first-of-type::first-letter{font:700 3.6rem/.78 var(--display);float:left;padding:.35rem .5rem 0 0;color:var(--accent)}
.cols{columns:19rem;column-gap:2.2rem;column-rule:1px solid var(--second);padding-top:1rem}.cols section,.onward{break-inside:avoid;margin-bottom:1.6rem}
h2{font:700 1.5rem/1.05 var(--display);margin:0 0 .4rem}blockquote{margin:0;font-size:1.35rem;font-style:italic;border-block:3px double var(--accent);padding:.3rem 0}.notice{font-size:.85rem;border:1px solid var(--ink);padding:.7rem}
@media(max-width:40rem){header{grid-template-columns:1fr}.ear,.ear:last-child{text-align:center}}"""


def board(s: Sheet):
    c, dice = s.content, s.site_dice()
    rule = dice.choice(("-=" * 60, "~." * 60, "+--" * 40, "::" * 60))
    main = []
    for block in c.blocks:
        if block.kind == "posts":
            nested = "".join(re.sub('class="post"', f'class="post" style="margin-left:{min(depth, 4) * 1.5}rem"', post, count=1)
                             for depth, post in zip(_depths(s.dice, len(block.lines)),
                                                    re.findall(r'<div class="post">.*?</div>', posts(block), re.S)))
            main.append(f"<section>{heading(block)}{nested}</section>")
        else:
            main.append(section(block))
        main.append(f'<p class="rule">{rule}</p>')
    html = (f'<header><p class="site">{escape(s.site_name)}</p>{navigation(s, " | ")}</header><p class="rule">{rule}</p>'
            f"<h1>&gt; {inline(c.title)}</h1><p class=\"tag\">{inline(c.tagline)}</p>{''.join(main)}"
            f"{onward(s, 'signals from outside')}<footer>{s.dice.randrange(3, 60)} still awake</footer>")
    return html, """
body{padding:1rem clamp(.8rem,4vw,3rem);line-height:1.55;font-size:.95rem;max-width:62rem}
.site{font:700 1.7rem var(--display);margin:0;color:var(--accent)}.site::after{content:"_"}.rule{white-space:nowrap;overflow:hidden;color:var(--second);margin:.8rem 0}
h1{font-size:1.3rem;color:var(--accent);margin:.4rem 0}h2{font-size:1rem;margin:0 0 .6rem;text-decoration:underline;text-underline-offset:.3em}
.post{border-left:2px solid var(--second);padding:.1rem 0 .1rem .9rem;margin-bottom:1rem}.post p{margin:.15rem 0}.who b{color:var(--accent)}.who span{opacity:.8;margin-left:.6rem}
.notice{border:1px dashed var(--second);padding:.7rem .9rem}ul{list-style:none;padding-left:0}li::before{content:"* ";color:var(--accent)}footer{margin-top:1rem}"""


def _depths(dice: Random, count: int) -> list[int]:
    depth, out = 0, []
    for _ in range(count):
        out.append(depth)
        depth = max(0, depth + dice.choice((1, 1, 0, -1, -2)))
    return out


def bureau(s: Sheet):
    c, dice = s.content, s.site_dice()
    code = f"{dice.choice('ABCDEFHKLMNPRST')}{dice.randrange(10, 99)}-{s.dice.randrange(1, 400)}"
    parts = "".join(f'<section class="b {b.kind}"><div class="no">{n}</div><div>{heading(b)}{body(b)}</div></section>'
                    for n, b in enumerate(c.blocks, 1))
    verdict = s.dice.choice(("RECEIVED", "NOTED", "PENDING", "COPY", "FILED"))
    html = (f'<div class="form"><header><div>{mark(s, dice, 60)}</div><div><p class="site">{escape(s.site_name)}</p>'
            f"{navigation(s)}</div><p class=\"code\">Form<br><b>{code}</b></p></header>"
            f'<div class="top"><div><h1>{inline(c.title)}</h1><p class="tag">{inline(c.tagline)}</p></div>'
            f"{ornament.stamp(s.dice, verdict)}</div>{parts}{onward(s, 'Refer to')}</div>")
    return html, """
body{padding:clamp(.5rem,3vw,2rem);line-height:1.5;background:var(--panel)}.form{max-width:56rem;margin:auto;background:var(--ground);border:2px solid var(--ink)}
header{display:grid;grid-template-columns:auto 1fr auto;border-bottom:2px solid var(--ink)}header>*{padding:.8rem 1rem}.site{font:700 clamp(1.1rem,4vw,1.7rem) var(--display);text-transform:uppercase;letter-spacing:.06em;margin:0}.code{border-left:2px solid var(--ink);margin:0;text-align:center}
nav{display:flex;flex-wrap:wrap;gap:.2rem 1.2rem;font-size:.9rem}.top{display:flex;gap:1rem;justify-content:space-between;align-items:center;padding:1.2rem}h1{font:700 clamp(1.4rem,4vw,2.1rem)/1.1 var(--display);margin:0}.stamp{color:var(--accent);transform:rotate(-13deg);flex:none}
section{display:grid;grid-template-columns:3rem minmax(0,1fr);border-top:1px solid var(--ink)}section>*{padding:.8rem 1rem}.no{border-right:1px solid var(--ink);font-weight:700;text-align:center;padding-inline:0}h2{font:700 1.05rem var(--display);margin:0 0 .4rem;text-transform:uppercase}
.notice{background:var(--panel)}.onward{border-top:2px solid var(--ink);padding:.8rem 1rem}td,th{border:1px solid var(--ink)}
@media(max-width:34rem){header{grid-template-columns:1fr}.code{border:0;border-top:1px solid}.top{flex-direction:column}}"""


def diary(s: Sheet):
    c, dice = s.content, s.site_dice()
    main = "".join(f'<section class="b {b.kind}" style="margin-left:{s.dice.choice((0, 0, 1.5, 3))}rem">{heading(b)}{body(b)}</section>'
                   for b in c.blocks)
    html = (f'<div class="leaf"><header>{mark(s, dice, 76)}<p class="site">{escape(s.site_name)}</p></header>'
            f'<h1>{inline(c.title)}</h1><p class="tag">{inline(c.tagline)}</p>{main}</div>'
            f'<div class="side">{navigation(s)}{onward(s, "places I go")}<p class="count">you are visitor<br>'
            f"<b>{s.dice.randrange(12, 9000):06}</b></p></div>")
    return html, """
body{display:grid;grid-template-columns:minmax(0,40rem) 13rem;gap:2rem;padding:clamp(.8rem,4vw,3rem);line-height:1.75rem;background:repeating-linear-gradient(transparent 0 calc(1.75rem - 2px),var(--panel) calc(1.75rem - 2px) 1.75rem),var(--ground)}
header{display:flex;align-items:center;gap:1rem;color:var(--accent)}.site{font:700 clamp(1.6rem,6vw,2.6rem)/1.1 var(--display);margin:0}h1{font:400 1.7rem/1.2 var(--display);margin:1.75rem 0 0}h2{font:700 1.15rem var(--display);color:var(--accent);margin:1.75rem 0 0}p{margin:0 0 1.75rem}.post p{margin:0}.post{margin-bottom:1.75rem}
.notice,.quote{background:var(--panel);padding:.9rem 1.2rem;transform:rotate(-1deg);box-shadow:3px 4px 0 var(--second)}blockquote{margin:0}.leaf{border-left:2px solid var(--accent);padding-left:clamp(.8rem,4vw,2rem)}
nav{display:flex;flex-direction:column}.side{font-size:.92rem}.onward ul{padding-left:1rem;margin:0}.count{margin-top:1.75rem;text-align:center;border:3px ridge var(--accent);background:var(--panel)}table{background:var(--ground)}
@media(max-width:46rem){body{grid-template-columns:minmax(0,1fr)}}"""


def placard(s: Sheet):
    c, dice = s.content, s.site_dice()
    main = "".join(f'<section class="b {b.kind}"><p class="num">{chr(96 + n)}.</p><div>{heading(b)}{body(b)}</div></section>'
                   for n, b in enumerate(c.blocks, 1))
    html = (f'<header><p class="site">{escape(s.site_name)}</p>{navigation(s)}</header><div class="door">'
            f"{mark(s, dice, 150)}<h1>{inline(c.title)}</h1><p class=\"tag\">{inline(c.tagline)}</p></div>"
            f"{main}{onward(s, 'Leaving by')}")
    return html, """
body{line-height:1.65;font-size:1.05rem}header{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.5rem 2rem;padding:1.2rem clamp(1rem,6vw,6rem)}.site{margin:0;font:400 1.2rem var(--display)}nav{display:flex;flex-wrap:wrap;gap:.3rem 1.4rem}
.door{padding:clamp(2rem,8vw,6rem) clamp(1rem,6vw,6rem);background:var(--panel);color:var(--accent)}h1{font:400 clamp(2.2rem,8vw,5.2rem)/1 var(--display);margin:1rem 0 .5rem;max-width:14ch}.tag{color:var(--ink);font-size:1.25rem;font-style:italic;margin:0}
section{display:grid;grid-template-columns:minmax(2rem,1fr) minmax(0,3fr);gap:1rem;padding:2.2rem clamp(1rem,6vw,6rem);border-bottom:1px solid var(--second)}section>div{max-width:42rem}.num{font:italic 400 2.2rem/1 var(--display);color:var(--accent);margin:0;text-align:right;padding-right:1rem}h2{font:400 1.6rem/1.15 var(--display);margin:0 0 .6rem}.notice{font-size:.88rem}
.onward{padding:2rem clamp(1rem,6vw,6rem)}.onward ul{list-style:none;padding:0;font-size:1.3rem}"""


def timetable(s: Sheet):
    c, dice = s.content, s.site_dice()
    main = "".join(f'<section class="b stop {b.kind}">{heading(b)}{body(b)}</section>' for b in c.blocks)
    html = (f'<header><span class="disc">{escape(s.site_name[:1].upper())}{dice.randrange(1, 9)}</span>'
            f'<p class="site">{escape(s.site_name)}</p></header>{navigation(s)}'
            f'<h1>{inline(c.title)}</h1><p class="tag">{inline(c.tagline)}</p><div class="line">{main}</div>'
            f"{onward(s, 'Change here for')}")
    return html, """
body{padding-bottom:3rem;line-height:1.5}body>*{margin-inline:clamp(1rem,6vw,5rem)}header{display:flex;align-items:center;gap:1rem;padding:1.4rem 0}.disc{background:var(--accent);color:var(--ground);border-radius:50%;width:3.6rem;height:3.6rem;display:grid;place-items:center;font:700 1.5rem var(--display);flex:none}.site{font:700 clamp(1.4rem,5vw,2.4rem)/1.05 var(--display);margin:0}
nav{display:flex;flex-wrap:wrap;gap:.3rem 1.5rem;background:var(--accent);margin-inline:0;padding:.55rem clamp(1rem,6vw,5rem);font-weight:700}nav a{color:var(--ground)}
h1{font:700 clamp(1.6rem,5vw,2.7rem)/1.1 var(--display);margin-top:2rem;margin-bottom:.3rem}
.line{border-left:9px solid var(--accent);margin-top:2rem;margin-left:calc(clamp(1rem,6vw,5rem) + .8rem)}.stop{position:relative;padding:0 0 1.8rem 2rem;max-width:52rem}.stop::before{content:"";position:absolute;left:-1.05rem;top:.15rem;width:.75rem;height:.75rem;border:5px solid var(--accent);background:var(--ground);border-radius:50%}
h2{font:700 1.3rem var(--display);margin:0 0 .5rem}table{background:#101010;color:#ffd45c;font-family:Consolas,'Lucida Console',monospace}td,th{border-bottom:1px solid #3a3a3a}td a,th a{color:#fff}.notice{font-style:italic}.onward ul{columns:16rem;padding:0;list-style:none}"""


LAYOUTS = {f.__name__: f for f in (ledger, reference, stall, broadsheet, board, bureau, diary, placard, timetable)}

BASE = """body{margin:0;background:var(--ground);color:var(--ink);font-family:var(--text);overflow-wrap:break-word}*{box-sizing:border-box}a{color:var(--accent);text-underline-offset:.15em}a:hover{text-decoration-thickness:2px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}td,th{padding:.45rem .7rem;text-align:left;vertical-align:top}nav a{text-decoration:none}nav a:hover{text-decoration:underline}svg{max-width:100%}.post{margin:0 0 1rem}.post p{margin:.1rem 0}"""


def _link_mentions(content: PageContent, names: dict[str, str]) -> PageContent:
    """Turns the first mention of each name into a link, longest names first."""
    left = dict(sorted(names.items(), key=lambda item: -len(item[0])))
    content = content.model_copy(deep=True)
    for block in content.blocks:
        for n, line in enumerate(block.lines):
            for name in list(left):
                spot = re.search(rf"(?<![\w\[]){re.escape(name)}(?![\w\]])", line)
                taken = [m.span() for m in LINK.finditer(line)]
                if spot and not any(a <= spot.start() < b for a, b in taken):
                    line = f"{line[:spot.start()]}[{spot[0]}]({left.pop(name)}){line[spot.end():]}"
            block.lines[n] = line
    return content


def weave(address: str, site_name: str, year: int, theme: dict, content: PageContent,
          names: dict[str, str] | None = None) -> tuple[str, str]:
    """The page's HTML and CSS. `names` are things worth linking when the text mentions them."""
    if content.tagline and content.title.strip().lower() == site_name.strip().lower():
        # Models name front pages after the site, which every layout already shows.
        content = content.model_copy(update={"title": content.tagline, "tagline": ""})
    here = {name: target for name, target in (names or {}).items() if target != address}
    content = _link_mentions(content, here | {link.label: link.address for link in content.links if len(link.label) > 3})
    sheet = Sheet(address, site_name, year, theme, content, chance("page", address))
    html, css = LAYOUTS[theme["layout"]](sheet)
    ground, ink, accent, second, panel = theme.get("colours") or PALETTES[theme["palette"]]
    display, text = TYPE[theme["type"]]
    variables = (f"html{{--ground:{ground};--ink:{ink};--accent:{accent};--second:{second};--panel:{panel};"
                 f"--display:{display};--text:{text}}}")
    return html, variables + BASE + css + CUTS.get(theme.get("cut"), "") + _habits(theme.get("habits"))


def _habits(habits: dict | None) -> str:
    """What every site of one universe has in common, whatever its layout."""
    if not habits:
        return ""
    band = habits["band"].format(a="var(--accent)", b="var(--second)")
    corner = habits["corner"]
    return (f"\nhtml{{border-top:9px solid;border-image:repeating-linear-gradient({band}) 9}}"
            f"h1,h2,.site{{{habits['heading']}}}main a,p a,li a{{text-decoration:{habits['links']}}}"
            + (f".card,.book,.form,.notice,.contents,table,.scroll,.door{{border-radius:{corner}px}}" if corner else ""))
