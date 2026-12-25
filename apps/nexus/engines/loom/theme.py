"""Decides how a site looks: once per site, from its own description, and always the same way."""
import hashlib
import random

# ground, ink, accent (text-safe on ground), second (decorative), panel (ink-safe)
PALETTES = {
    "oxblood": ("#f4ecd8", "#2c1b17", "#6e1423", "#a9bf9f", "#ebe6cc"),
    "slate": ("#e3e3de", "#28323a", "#3f5566", "#a7adaa", "#d6d8d3"),
    "sodium": ("#0e0b12", "#f6f0e2", "#ff9330", "#ec3d92", "#1d1724"),
    "newsprint": ("#dde8ee", "#14212b", "#8c1d1d", "#92abba", "#cfdde5"),
    "phosphor": ("#08130e", "#93dba5", "#dcf7b4", "#2f6244", "#0e2018"),
    "tea": ("#e9dac0", "#35241a", "#8a3b12", "#b99567", "#dfcba8"),
    "harbour": ("#123a40", "#e8efe2", "#f2c14e", "#4d8b8c", "#1b4a50"),
    "lichen": ("#dfe3cf", "#232b1e", "#4a5a1f", "#a3ad78", "#d0d7ba"),
    "plum": ("#251a33", "#ece3f0", "#e7a6c4", "#6a4f86", "#33254a"),
    "carbon": ("#f2f1ee", "#1c1c3a", "#2b2f8f", "#b7b6d6", "#e4e3ec"),
    "brick": ("#7d2a1d", "#fbeedc", "#ffd27a", "#b5583f", "#6b2217"),
    "linen": ("#f1e7e4", "#3a2430", "#93264f", "#d9a9b2", "#e8d8d5"),
    "midnight": ("#0f1b33", "#dfe6f2", "#f0d58a", "#40578a", "#18284a"),
    "mint": ("#d3e8dc", "#15302a", "#0b5c4c", "#7fb8a0", "#c2decf"),
}

TYPE = {
    "bookish": ("'Palatino Linotype',Palatino,Georgia,serif", "'Palatino Linotype',Palatino,Georgia,serif"),
    "engraved": ("Garamond,'Palatino Linotype',Georgia,serif", "Georgia,'Times New Roman',serif"),
    "gazette": ("'Arial Narrow','Helvetica Neue Condensed',Arial,sans-serif", "'Times New Roman',Times,serif"),
    "shout": ("Impact,'Arial Narrow',sans-serif", "'Trebuchet MS',Verdana,sans-serif"),
    "typed": ("'Courier New',Courier,monospace", "'Courier New',Courier,monospace"),
    "terminal": ("Consolas,'Lucida Console',monospace", "Consolas,'Lucida Console',monospace"),
    "clerk": ("'Arial Narrow',Arial,sans-serif", "Georgia,serif"),
    "plain": ("Verdana,Geneva,sans-serif", "Verdana,Geneva,sans-serif"),
    "hand": ("'Comic Sans MS','Comic Sans',cursive", "'Trebuchet MS',Verdana,sans-serif"),
    "signage": ("'Trebuchet MS',Arial,sans-serif", "Arial,Helvetica,sans-serif"),
}

# layout: (words that suggest it, palettes, type)
LAYOUTS = {
    "ledger": ("bank passbook ledger account insurance deposit savings loan trust accountant",
               ("oxblood", "lichen", "tea", "carbon"), ("engraved", "bookish")),
    "reference": ("encyclopedia encyclopaedia reference dictionary library archive academic science university wiki research",
                  ("slate", "lichen", "linen", "carbon"), ("bookish", "engraved")),
    "stall": ("market marketplace stall auction second-hand bargain shop goods seller bazaar pawn",
              ("sodium", "brick", "plum", "midnight"), ("shout", "hand")),
    "broadsheet": ("news newspaper broadsheet gazette journal press magazine columnist ticker bulletin",
                   ("newsprint", "tea", "linen", "carbon"), ("gazette", "clerk")),
    "board": ("forum board thread underground club members chat community replies",
              ("phosphor", "midnight", "plum", "slate"), ("terminal", "typed")),
    "bureau": ("ministry bureau office government licence permit council registry court department form tax union",
               ("carbon", "mint", "slate", "lichen"), ("typed", "clerk")),
    "diary": ("diary personal blog homepage journal fan hobby family poems memoir",
              ("linen", "mint", "tea", "harbour"), ("hand", "bookish")),
    "placard": ("museum gallery exhibition theatre hotel inn restaurant cafe memorial collection venue spa",
                ("tea", "plum", "linen", "harbour"), ("bookish", "clerk")),
    "timetable": ("timetable tram ferry railway station departures transport schedule clinic pharmacy delivery harbour service",
                  ("harbour", "midnight", "brick", "mint"), ("signage", "gazette")),
}
KINDS = {
    "bank": "ledger", "encyclopedia": "reference", "market": "stall", "shop": "stall", "news": "broadsheet",
    "forum": "board", "office": "bureau", "personal": "diary", "venue": "placard", "service": "timetable",
}
PALETTE_WORDS = {
    "oxblood": "oxblood cream passbook", "slate": "slate grey gray", "sodium": "sodium neon magenta",
    "newsprint": "newsprint broadsheet", "phosphor": "green-black terminal phosphor", "tea": "sepia brown tea",
    "harbour": "teal sea", "lichen": "moss olive", "plum": "plum purple violet", "brick": "brick red",
    "linen": "pink rose", "midnight": "navy midnight", "mint": "mint", "carbon": "blue-ink carbon",
}


# How the same idea of a website is cut by different hands. Only sites that get their look from now on have one.
CUTS = {
    "plain": "",
    "roomy": "body{font-size:1.12rem;line-height:1.75}section,.b{margin-block:2.4rem}h1{letter-spacing:-.01em}",
    "cramped": "body{font-size:.9rem;line-height:1.32}section,.b{margin-block:.7rem}p{margin-block:.35rem}td,th{padding:.2rem .45rem}h2{margin-top:.8rem}",
    "loud": "h1{font-size:clamp(2.6rem,11vw,7rem);line-height:.92;letter-spacing:-.03em;overflow-wrap:anywhere}h2{font-size:1.9rem}",
    "ruled": "section+section,.b+.b{border-top:1px solid var(--second);padding-top:1.1rem}h2{border:0}blockquote{border-left:6px solid var(--accent);margin-left:0;padding-left:1.1rem}",
    "framed": "body{outline:1px solid var(--second);outline-offset:-10px;padding:clamp(1.4rem,4vw,3rem)}h1{border-block:3px double var(--accent);padding-block:.5rem}",
    "quiet": "h1{font-size:1.5rem;font-weight:400}h2{font-size:1rem;font-weight:400;color:var(--accent)}body{line-height:1.7}nav{font-size:.85rem}",
    "struck": "h2{background:var(--ink);color:var(--ground);display:inline-block;padding:.12em .5em}th{background:var(--ink);color:var(--ground)}",
    "indented": "p+p{text-indent:1.6em}section h2,.b h2{margin-left:-.4rem}ul,ol{padding-left:2.6rem}h1{text-align:right}",
}


def chance(*about: str) -> random.Random:
    """The same dice for the same thing, on every computer and in every run."""
    return random.Random(int.from_bytes(hashlib.sha256(" ".join(map(str, about)).encode()).digest()[:8], "big"))


def _score(words: str, text: str) -> int:
    return sum(word in text for word in words.split())


def choose(host: str, name: str, description: str, style_notes: str = "", kind: str = "",
           world: dict | None = None) -> dict:
    """`world` is the identity of a universe that has one: its colours and habits come first."""
    dice = chance("theme", host)
    text = f"{host} {name} {description} {style_notes}".lower()
    scores = {layout: _score(words, text) for layout, (words, _, _) in LAYOUTS.items()}
    if kind in KINDS:
        scores[KINDS[kind]] += 4
    best = max(scores.values())
    layout = dice.choice([name for name, score in scores.items() if score == best])
    _, palettes, types = LAYOUTS[layout]
    asked = {name: _score(words, style_notes.lower()) for name, words in PALETTE_WORDS.items()}
    palette = max(asked, key=asked.get) if any(asked.values()) else dice.choice(palettes)
    look = {} if not world else {
        "colours": dice.choice(world["palettes"]), "sigil": world["sigil"],
        "habits": {key: world[key] for key in ("heading", "links", "band", "corner")},
        "cut": chance("cut", host, world["sigil"][:40]).choice(sorted(CUTS))}
    return {**look, "layout": layout, "palette": palette, "type": types[0] if style_notes else dice.choice(types),
            "seed": dice.randrange(10**9), "nav": []}
