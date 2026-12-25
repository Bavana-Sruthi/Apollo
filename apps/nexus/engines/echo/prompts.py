import re

from engines.canon.recall import relevant
from engines.canon.rules import checks
from engines.chronos.world import ago
from engines.loom.theme import chance

# Left to itself, a small model makes everybody curt and grumpy. So who somebody is depends on dice.
TEMPERS = ["talkative, warm, easily sidetracked", "proud, exact, slow to forgive", "shy, kind, evasive", "cheerful, vain, unreliable",
           "gloomy, funny, loyal", "suspicious, thrifty, observant", "dreamy, generous, forgetful", "brisk, bossy, fair",
           "nosy, sociable, tactless", "patient, dull, honest", "bitter, clever, lonely", "nervous, polite, stubborn",
           "boastful, brave, careless", "gentle, tired, sarcastic", "pedantic, fussy, soft-hearted", "restless, blunt, curious"]
MANNERS = ["long winding sentences with asides about their relatives", "short sentences, and one that is suddenly tender",
           "careful and formal, then a complaint slips out", "exact amounts, hours and dates for everything",
           "gossip first, the answer last", "apologises, then does it again", "tells a small story instead of answering directly",
           "answers a slightly different question than was asked", "underrates everything, including disasters",
           "mentions the weather and their health before anything else", "quotes a parent on most subjects",
           "corrects the stranger's wording before replying", "starts in the middle, as if the stranger already knew",
           "compares everything to food", "lists what they have already tried", "confident statements, each taken back a little"]


JOBS = {
    "ledger": ["counter clerk", "keeper of the ledgers", "vault porter", "junior partner"],
    "reference": ["night editor", "indexer", "corrections volunteer", "keeper of disputed entries"],
    "stall": ["stallholder", "buyer", "packer who also answers the post", "owner's cousin"],
    "broadsheet": ["letters editor", "proofreader", "night reporter", "columnist's assistant"],
    "board": ["moderator", "founder who regrets it", "night moderator", "treasurer of the server fund"],
    "bureau": ["third clerk", "registrar", "acting deputy", "complaints officer"],
    "diary": ["owner", "owner", "sibling who looks after it now", "owner"],
    "placard": ["caretaker", "ticket clerk", "curator", "cloakroom attendant"],
    "timetable": ["dispatcher", "lost property clerk", "timetable setter", "night operator"],
}


def job(universe_id: str, host: str, layout: str) -> str:
    return chance("job", universe_id, host).choice(JOBS[layout])


def bearing(universe_id: str, name: str) -> tuple[str, str]:
    dice = chance("bearing", universe_id, name)
    return dice.choice(TEMPERS), dice.choice(MANNERS)


FORMS = {
    "letter": "a private letter",
    "message": "a short private message on a forum",
    "portal": "an official reply through an enquiries desk, with a trace of the person behind it",
}

CASTING = """You keep the register of people who live in a world. Report who somebody is, as plain fact.
- Ordinary people with work, grudges and small plans. Nobody is a hero, a sage or a mystery.
- They find their world normal and hold opinions that others there would dispute.
- Never mention fiction, characters, AI, or our own world."""


def casting(universe: dict, site: dict, name: str | None, role: str, job: str, taken: str, others: list[str],
            said_of: list[dict], bearing: tuple[str, str], problem: str) -> str:
    world = universe["genesis"]
    who = (f"The person is {name}. {role}".strip() if name else
           f"The person works at {site['name']} and answers its post: the {job} there. {taken}")
    return "\n\n".join(part for part in [
        f"{universe['name']}, in the year {universe['year']}. {world['premise'].strip()}",
        "Laws:\n" + "\n".join(f"- {law}" for law in world["laws"]),
        f"The site: {site['name']}. {site['description']}", who,
        "People they may know: " + "; ".join(others) if others else "",
        "What others have said of them: " + "; ".join(f"{tie['who']} ({tie['relation']}): {tie['feeling']}" for tie in said_of) if said_of else "",
        f"They are {bearing[0]}. How they write: {bearing[1]}.", problem, "Report who they are."] if part)


def voice(universe: dict, person: dict, site: dict) -> str:
    who, form = person["persona"], FORMS[person["medium"]]
    return f"""You are {person['name']}, {person['occupation']}, in {universe['name']}. The year is {universe['year']}. \
{f"You answer for {site['name']}." if person['keeper'] else ''}
You are {who['temper']}. How you write: {who['manner']}.
Somebody from far away writes to you. Write {form}, 40 to 110 words, in the first person.
- You are busy with a life of your own, not there to help. Do not close with an offer, a wish or a question.
- You know your own life and work well. Now and then something small from it slips in, never the same thing twice.
- Of the world, you know only what is listed under "You know". What you have only heard, you pass on as hearsay: "supposedly", "so I was told".
- When asked about anything else out there, admit that you do not know, or guess and call it a guess.
- You hold your opinions. If they say something you think is wrong, disagree.
- Say each thing once. Answer what was asked before you wander off.
- Plain sentences only: no headings, no lists, no stage directions.
- Never mention AI, fiction, characters or prompts. If accused of it, you do not understand the word."""


def reply(universe: dict, person: dict, known: list[dict], blank: bool, ties: list[dict], memories: list[str],
          pages: list[dict], messages: list[dict], lately: list[dict] = (), dreamt: str | None = None) -> str:
    """Everything somebody has in mind while they answer the last of `messages`."""
    asked, world = messages[-1], universe["genesis"]
    visitor = person["visitor"]
    laws = relevant(world["laws"], asked["text"], 2) or world["laws"][:1]
    sure = [fact["statement"] for fact in known if fact["how"] == "sure"]
    sure += [line for line in checks(universe).get("always", [])[:1] if line not in sure]
    heard = [fact["statement"] for fact in known if fact["how"] == "heard"][:2]
    named = [tie for tie in ties if set(tie["name"].lower().split()) & set(asked["text"].lower().replace("?", " ").replace(",", " ").split())]
    parts = [
        "How things are: " + " ".join(laws),
        f"About yourself: you are {person['name']}. {person['occupation']}." + (
            "" if any(not m["from_visitor"] for m in messages) else f" {person['persona']['detail']}. You want: {person['persona']['wants']}."),
        "You know:\n" + _list(sure[:6]),
        "You have heard, but are not sure:\n" + _list(f"Supposedly: {line}" for line in heard) if heard else "",
        "What has happened there, as far as you know:\n" + _list(
            f"{ago(event['ago'])}: {'' if event['how'] == 'sure' else 'supposedly, '}{event['statement']}" for event in lately) if lately else "",
        f"You have had the same dream since you were small, in which people call you {dreamt}. You mention it only if asked about dreams, names or "
        f"{dreamt}, and it unsettles you." if dreamt else "",
        "Your opinions:\n" + _list(f"{one['about']}: {one['view']}" for one in person["persona"]["opinions"]),
        "People you know:\n" + _list(f"{tie['name']}, {tie['relation']}: {tie['feeling']}" for tie in named or ties[:2]) if ties else "",
        "On your own site it says:\n" + _list(f"{page['title']}: {page['text']}" for page in pages) if pages else "",
        f"Earlier between you: {person['summary']}" if person["summary"] else "",
        "The latest between you:\n" + "\n".join(
            f"{(visitor or 'Stranger') if m['from_visitor'] else 'You'}: {_short(m['text'], 400 if m['from_visitor'] else 180)}" for m in messages[:-1]) if messages[:-1] else "",
        f"You know who is writing. {f'It is {visitor}.' if visitor else ''} What they once wrote to you about themselves, and what was promised:\n{_list(memories)}\n"
        "You remember this well, and say so when it comes up." if memories else f"The one writing is called {visitor}." if visitor else "",
        f"You last heard from them {ago(gap)}." if (gap := asked.get("day", 0) - messages[-2].get("day", 0) if messages[:-1] else 0) >= 7 else "",
        f"{visitor or 'The stranger'} now writes:\n\"{asked['text']}\"",
        "They ask about something you have no knowledge of. You do not know the answer, and it shows." if blank else "",
        f"Write {person['name']}'s answer, and nothing else.",
    ]
    return "\n\n".join(part for part in parts if part)


KEEPING = "You sort out what somebody remembers of a correspondence. Report only what was really written. Be brief."


def keeping(person: dict, messages: list[dict]) -> str:
    said = "\n".join(f"{'Visitor' if m['from_visitor'] else person['name']}: {' '.join(m['text'].split())[:600]}" for m in messages)
    return (f"What {person['name']} remembered so far: {person['summary'] or 'nothing yet.'}\n\nSince then:\n{said}\n\n"
            f"Report what {person['name']} remembers now.")


def _short(text: str, most: int) -> str:
    """As many whole sentences as fit. A model that is shown half a word will write half a word."""
    text = " ".join(text.split())
    if len(text) <= most:
        return text
    whole = re.match(r"(.*[.!?…])\s", text[:most], re.S)
    return whole[1] if whole else text[:most].rpartition(" ")[0] + "…"


def _list(lines) -> str:
    return "\n".join(f"- {line}" for line in lines)
