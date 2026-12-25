"""Stands in for the model in tests. Pages carry a random mark, so seeing the same
mark twice proves a page was stored rather than written again."""
import re
import secrets
import time

from models.drafts import Claim, PageDraft, Verdict
from models.developments import Development
from models.dressing import Dressing
from models.finds import Finds
from models.people import Persona, Recollection
from services.llm import Cancelled, ModelProblem, let_go
from models.worlds import Breaches, Ground, Inspection, Order, Past, Wires

HOSTS = ["dreambank.uni", "sleepedia.uni", "nightmarket.uni", "dreamwatch.uni"]


WORLD = {
    Ground: {
        "name": "Placeholder Reach", "tagline": "Lamps burn longer when nobody watches.",
        "premise": "Light here is shy. People have arranged their towns so that nobody looks at a lamp.",
        "nature": ["A lamp burns longer when nobody looks at it.", "Shadows arrive a little before whoever casts them."],
        "society": ["Streets are walked with lowered eyes after dusk.", "Mirrors are taxed by the inch.",
                    "Nobody may ask a stranger how old their lamp is."]},
    Order: {
        "capital": "Lampwater", "government": "Three retired judges rule by turns.", "ruler": "Hester Vane", "office": "Judge of the Week",
        "money": "wicks", "economy": "The place lives on oil and discretion.",
        "institutions": [{"name": "Office of Dimming", "role": "Puts out lamps nobody claims."},
                         {"name": "Mirror Exchequer", "role": "Measures and taxes mirrors."},
                         {"name": "Night School", "role": "Teaches people to walk without looking."}],
        "peoples": [{"name": "Hill Lamplighters", "role": "Sleep by day."}, {"name": "Quay Folk", "role": "Own no mirrors."}],
        "technology": ["Oil is raised by clockwork pumps.", "Letters travel by covered lantern."],
        "customs": ["Guests bring a wick and never mention it.", "Knocking twice is an insult."],
        "prices": [{"thing": "loaf of bread", "amount": 2}, {"thing": "pint of oil", "amount": 9}, {"thing": "small mirror", "amount": 60}]},
    Past: {
        "events": [{"year": 1201, "event": "The first shy lamp was recorded by a night watchman."},
                   {"year": 1260, "event": "Judges replaced the last monarch, who had stared too much."},
                   {"year": 1288, "event": "Mirrors began to be taxed after the glare riots."},
                   {"year": 1299, "event": "A school for walking opened in Lampwater."},
                   {"year": 1300, "event": "Oil ran short and the harbour was closed for a winter."}],
        "people": [{"name": "Hester Vane", "role": "Judge of the Week, bad at resting", "died": 0},
                   {"name": "Tobias Crake", "role": "Watchman who saw the first shy lamp", "died": 1260},
                   {"name": "Orla Finch", "role": "Mirror assessor who avoids their own", "died": 0},
                   {"name": "Mungo Weir", "role": "Oil merchant with a cough", "died": 0}]},
    Wires: {
        "voice": "Careful and indirect. Nobody writes that they saw something.",
        "sites": [{"name": name, "host": host, "kind": kind, "description": f"{name}, open at night.", "look": "Dim and tidy."}
                  for name, host, kind in (("Office of Dimming", "dimming", "office"), ("The Covered Lantern", "lantern", "news"),
                                           ("Wick & Daughter", "wicks", "shop"), ("Lowered Eyes", "eyes", "forum"),
                                           ("Orla's Notes", "orla", "personal"))]},
    Inspection: {"checks": []},
    Breaches: {"checks": []},
}


def in_time(shape, prompt: str) -> dict:
    """The answer, with its history (which ends in 1300) moved to end in the year of the world asked about."""
    answer = WORLD[shape]
    now = re.search(r"The year now is (\d+)", prompt)
    if shape is not Past or not now:
        return answer
    later = int(now[1]) - 1300
    return {"events": [{**event, "year": event["year"] + later} for event in answer["events"]],
            "people": [{**person, "died": person["died"] and person["died"] + later} for person in answer["people"]]}


class FakeModel:
    max_prompt_chars = None
    progress = {"stage": "weaver", "characters": 0}
    cut_off = False
    broken: set = set()

    def status(self):
        return {"provider": "fake", "state": "ready"}

    def loaded(self):
        return False

    def unload(self):
        pass

    def linger(self, long):
        pass

    def tell(self, purpose, system, prompt):
        asked = re.search(r'now writes:\n"(.*?)"\n\n', prompt, re.S)[1]
        yield "Your letter "
        yield f"reached me. You wrote: {asked} "
        yield f"I have nothing to add. {secrets.token_hex(4)}."

    def ask(self, purpose, system, prompt, shape):
        if shape is Dressing:
            return Dressing(title="Placeholder on the shelf", account="It is small and dull. The room is quieter with it.", whisper="I should not have kept it."), "fake"
        if shape is Development:
            return Development(domain="culture", headline="A kettle is named", effect="good", because=0,
                               statement=f"Neighbours agreed on a name for the shared kettle after {secrets.randbelow(80) + 2} meetings."), "fake"
        if shape is Persona:
            site = re.search(r"The site: (.*?)\. ", prompt)[1]
            return Persona(name=f"Placeholder {re.sub(r'[^A-Z]', '', site.title()) or 'X'}son", occupation=f"Clerk at {site}", detail="Owns a kettle.",
                           wants="A quiet day.", opinions=[{"about": "stamps", "view": "Too many."}, {"about": "rain", "view": "Too little."}],
                           ignorant_of=["ferries", "opera"], ties=[]), "fake"
        if shape is Recollection:
            return Recollection(summary="They wrote to each other.", promised=["The visitor will write often."]), "fake"
        if shape is Verdict:
            return Verdict(conflicts=[]), "fake"
        if shape in WORLD:
            return shape.model_validate(in_time(shape, prompt)), "fake"
        if shape is Finds:
            words = re.search(r'looks for: "(.*)"', prompt)[1]
            slug = re.sub(r"[^a-z]+", "-", words.lower()).strip("-")[:20]
            return Finds(pages=[{"site_name": f"{name} of {words}", "host": f"{slug}-{name.lower()}", "kind": kind, "path": "notes",
                                 "title": f"{name} notes on {words}", "excerpt": f"The {name.lower()} keeps notes on {words}."}
                                for name, kind in (("Office", "office"), ("Friends", "forum"), ("Museum", "venue"), ("Shop", "shop"))]), "fake"
        address = re.search(r"<address>(.*?)</address>", prompt).group(1)
        if address.startswith("slow."):  # takes its time, unless it is let go
            stop = let_go.get()
            for _ in range(200):
                if stop and stop.is_set():
                    raise Cancelled
                time.sleep(0.05)
        if address.startswith("broken."):  # fails the first time
            if address not in self.broken:
                self.broken.add(address)
                raise ModelProblem("out_of_memory", "This computer ran out of memory.")
        links = "".join(f'<li><a href="https://{h}">{h}</a></li>' for h in HOSTS if h != address)
        return PageDraft(
            title=f"Placeholder for {address}",
            site_name=address.partition("/")[0],
            site_description="A placeholder site.",
            css="body{font-family:Georgia,serif;background:#f3ecd8;color:#4a1420;padding:3rem}",
            html=f'<h1>{address}</h1><p id="mark">{secrets.token_hex(8)}</p><ul>{links}</ul>',
            claims=[Claim(subject=address, attribute="placeholder", value="yes",
                          statement=f"{address} has a placeholder page.")],
        ), "fake"
