from math import ceil

from engines.canon.recall import relevant
from engines.canon.rules import checks
from engines.chronos.world import ago, concerns
from engines.loom.theme import chance
from services.sanitize import SCHEME, read

CRAFT = """You write single web pages for the internet of a fictional world. The reader is \
browsing that internet through a real browser, following links, as a visitor who was never \
told any of this was invented. Each page is saved forever and becomes part of the world.

THE PAGE
- Write the page that would really live at the address: its purpose, its owner, its audience, \
its clutter. A shop sells specific things at specific prices. A forum has people who know each other.
- Include something worth finding: an odd small detail, a grudge in a footnote, a link that \
should not be there. One or two are plenty.
- 250 to 700 words of visible text. Finished copy only: no lorem ipsum, no "coming soon".
- Never mention fiction, AI, prompts, universes, or this browser.

LINKS
- Write links as <a href="https://host.uni/path">. Include 6 to 14, inside the copy as well as in navigation.
- Link to at least two other sites. Use existing addresses where they fit and invent plausible new \
ones freely, since any address a reader follows will be written when they arrive.
- Link text should make the reader want to know what is on the other side.

LOOK
- HTML and CSS only. No scripts, forms, images, web fonts or external files: they are removed. \
Draw with inline SVG, borders, gradients and type.
- Put all styling in the css field and style `body` itself, including its background.
- Follow the site's own style. Commit to it: real choices of type, colour, density and layout \
that belong to this owner and no other. Avoid the look of a modern product landing page, with \
its rounded cards, gradient heroes and three-column features.
- Installed fonts you can rely on: Georgia, Palatino Linotype, Times New Roman, Garamond, Arial, \
Arial Narrow, Impact, Trebuchet MS, Verdana, Courier New, Consolas, Lucida Console, Comic Sans MS. \
End every stack with a generic family.
- It must read well from 380px to 1400px wide, with text that contrasts clearly with its background.

CANON
- The laws and facts below are true. Never contradict them, and use them the way locals would, \
in passing, without explaining.
- In claims, list the new lasting facts your page establishes that other pages should respect: \
named people, places, dates, prices, events. At most 12. Skip opinions, and skip facts already listed.
- Each claim's attribute must have exactly one value for its subject. Use the full name as the subject."""


def system(universe: dict, founding: list[dict]) -> str:
    """Identical for every page of a universe, so it can be cached."""
    world = universe["genesis"]
    lines = [CRAFT, "", f"THE WORLD: {universe['name']}. The year is {universe['year']}.", world["premise"],
             "", "Laws:", *(f"- {law}" for law in world["laws"]),
             "", "Institutions:", *(f"- {i['name']}: {i['role']}" for i in world["institutions"]),
             "", "People:", *(f"- {p['name']}: {p['role']}" for p in world["people"]),
             "", "History:", *(f"- {h['year']}: {h['event']}" for h in world["history"]),
             "", "Facts:", *(f"- {fact['statement']}" for fact in founding),
             "", "Voice:", world["voice"], "", "Style of this internet:", world["style"]]
    return "\n".join(lines)


def request(address: str, around: dict, discovered: list[dict], source: dict | None, complaints: list[dict],
            room: int | None = None) -> str:
    """Everything known that bears on the page, cut down evenly if it is over `room` characters."""
    for share in (1, 0.6, 0.35, 0.15):
        text = _request(address, around, discovered, source, complaints, share)
        if room is None or len(text) <= room:
            break
    return text


def _request(address: str, around: dict, discovered: list[dict], source: dict | None, complaints: list[dict],
             share: float) -> str:
    def some(whole):
        """The start of a text or list."""
        return whole[:ceil(len(whole) * share)]

    parts = [f"Write the page at <address>{address}</address>."]
    site, sibling = around["site"], around["sibling"]
    if site:
        parts.append(f"It belongs to {site['name']}: {site['description']}")
        if site["style_notes"]:
            parts.append(f"The site looks like this: {site['style_notes']}")
    else:
        parts.append("Nobody has visited this site yet. Decide what it is and give it a look of its own.")
    if listing := around.get("listing"):
        parts.append(_promise(listing))
    if sibling:
        parts.append(
            f"Another page of the same site is {sibling['address']} ({sibling['title']}). Reuse its header, "
            f"navigation and stylesheet, adding rules as needed.\n<site_css>\n{some(sibling['css'])}\n</site_css>\n"
            f"<site_html>\n{some(sibling['html'].replace(SCHEME, 'https://'))}\n</site_html>")
    if around["inbound"]:
        parts.append("Pages that already link here, and the words they use:\n" + "\n".join(
            f"- {link['address']} ({link['title']}): \"{link['label']}\"" for link in around["inbound"]))
    if source:
        parts.append(f"The reader is arriving from {source['address']}, which says:\n"
                     f"<previous_page>\n{some(read(source['html'])[1][:3000])}\n</previous_page>")
    if around["pages"]:
        parts.append("Pages that exist:\n" + "\n".join(f"- {p['address']}: {p['title']}" for p in some(around["pages"])))
    if discovered:
        parts.append("Facts established by other pages:\n" + "\n".join(f"- {f['statement']}" for f in some(discovered)))
    if complaints:
        parts.append("An earlier draft of this page contradicted canon. Do not repeat these mistakes:\n" + "\n".join(
            f"- {c['claim'] or 'In the page text'}: {c['reason']}" for c in complaints))
    if around["others"]:
        parts.append("Other sites on this internet that you can link to:\n" + "\n".join(
            f"- https://{s['host']} ({s['name']}): {s['description']}" for s in around["others"]))
    # Last, because small models follow what they read last.
    parts.append(f"Now write {address}, with links to at least two other sites inside its text."
                 + (f" It shares only its look and navigation with {sibling['address']}. Its heading, text, tables "
                    "and claims must all be new, and go into the detail its own address promises." if sibling else ""))
    return "\n\n".join(parts)


# For models that write only the words. Short, because a small GPU reads and writes slowly.

WORDS = """You write the words of web pages for the internet of a fictional world. The reader is really \
browsing it. Someone else does the design.
- Write what would really be at the address: its purpose, its owner, its clutter. Finished copy only.
- Be specific and dry. Invent new named people, exact prices, times and places.
- Hide one odd thing worth finding: a grudge, an exception, a sad line in the small print.
- 200 to 300 words in all. Mix block kinds. A text line is two or three full sentences.
- Mention other sites by name inside your lines. Give links real addresses, inventing paths freely.
- The laws and facts are true. Use them in passing, as locals would. Never explain or contradict them.
- Never mention fiction, AI or universes."""

HINTS = {
    "ledger": "a table of terms or charges, a text, and a notice with small print that matters",
    "reference": "texts under plain headings, a list, and a notice recording an edit dispute",
    "stall": "a table of wares with columns for item, price and condition, a quote from a seller, and a notice",
    "broadsheet": "a news text, a table of figures, a quote, and a short columnist's text with a grudge",
    "board": "a posts block with five short replies that disagree, a second posts block, and a notice from a moderator",
    "bureau": "a list of requirements, a table of fees or hours, and a notice with an absurd exception",
    "diary": "two texts in the first person, a list, and a quote someone once said to the writer",
    "placard": "texts describing what is on show, a table of hours or prices, and a notice",
    "timetable": "a table of times and places, a text, and a notice about a disruption",
}


def words_system(universe: dict) -> str:
    world = universe["genesis"]
    return "\n".join([WORDS, "", f"THE WORLD: {universe['name']}. The year is {universe['year']}.", world["premise"].strip(),
                      "", "Laws:", *(f"- {law}" for law in world["laws"]), "", "Voice:", world["voice"].strip()])


def words_request(universe: dict, address: str, around: dict, facts: list[dict], source: dict | None,
                  complaints: list[dict], layout: str | None, previous: list[dict] | None = None, since: int = 0) -> str:
    """`previous` is given for a new edition: the facts the page has already established. `since` is the
    day the edition before it was written."""
    site, sibling, world = around["site"], around["sibling"], universe["genesis"]
    labels = [link["label"] for link in around["inbound"]]
    about = " ".join([address.replace("/", " ").replace("-", " ").replace(".", " "), *labels,
                      *((around.get("listing") or {}).values()),
                      site["description"] if site else ""])
    parts = []
    if site:
        parts.append(f"Site: {site['name']}. {site['description']} {site['style_notes']}".strip())
    if listing := around.get("listing"):
        parts.append(_promise(listing))
    if sibling:
        parts.append(f"Its front page is already written: \"{sibling['title']}\". Do not repeat what is there.")
    if around["inbound"]:
        parts.append("Links that lead here: " + "; ".join(
            f"\"{link['label']}\" on {link['address']}" for link in around["inbound"][:3]))
    if source and (near := _near(read(source["html"])[1], labels)):
        parts.append(f"The reader just read: \"{near}\"")
    cast = [*(f"{i['name']}: {i['role']}" for i in world["institutions"]),
            *(f"{p['name']}: {p['role']}" for p in world["people"])]
    chosen = relevant(cast, about, 2)
    chosen += [one for one in chance("cast", address).sample(cast, 2) if one not in chosen]
    known = relevant([fact["statement"] for fact in facts], about, 9)
    known += [line for line in checks(universe).get("always", []) if line not in known]
    parts.append("True things that may be useful:\n" + "\n".join(f"- {line}" for line in [*known, *chosen]))
    if news := _news(around.get("lately") or [], about, previous is not None, since):
        parts.append(news)
    if around["others"]:
        parts.append("Other sites: " + ", ".join(f"{s['host']} ({s['name']})" for s in around["others"][:8]))
    if previous is not None:
        parts.append("This is a new edition of an old page: new words, same purpose."
                     + ("".join(f"\n- Still true: {fact['statement']}" for fact in previous)))
    if complaints:
        parts.append("Your last draft was wrong about these:\n" + "\n".join(f"- {c['reason']}" for c in complaints[:4]))
    parts.append(f"Write the page at <address>{address}</address>"
                 + ("." if site else ". Nobody has visited this site before, so decide what it is.")
                 + (f" Good blocks for it: {HINTS[layout]}." if layout else "")
                 + " Link to two other sites and to two more pages of this one.")
    return "\n\n".join(parts)


def _news(lately: list[dict], about: str, rewriting: bool, since: int) -> str:
    """What has happened there: all that matters to an old page since it was written, or a little for a new one."""
    fresh = [event for event in lately if not rewriting or event["day"] > since]
    if not fresh:
        return ""
    told = {event["statement"]: f"{event['statement']} ({ago(event['today'] - event['day'])})" for event in fresh}
    chosen = [event["statement"] for event in fresh if concerns(event, about)][:4 if rewriting else 2]
    chosen += [one for one in relevant(list(told), about, 3 if rewriting else 1) if one not in chosen]
    chosen += [event["statement"] for event in fresh if event["weight"] > 1 and event["statement"] not in chosen][:1]
    lines = "\n".join(f"- {told[one]}" for one in chosen[:5])
    return ((f"Since the last edition this has happened, and the page has been brought up to date with it:\n{lines}") if rewriting else
            f"What people there are talking about lately. Mention it only where it belongs:\n{lines}")


def _promise(listing: dict) -> str:
    """The page was in search results before it was written, so it has to be what they said."""
    return f"Search results already show it as \"{listing['title']}\" with this excerpt, so both must be true of it: \"{listing['words']}\""


def _near(text: str, labels: list[str], reach: int = 160) -> str:
    """The part of the previous page around the link that was followed."""
    at = next((text.find(label) for label in labels if label and label in text), -1)
    return text[max(0, at - reach):at + reach].strip() if at >= 0 else ""
