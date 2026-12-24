from math import ceil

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
