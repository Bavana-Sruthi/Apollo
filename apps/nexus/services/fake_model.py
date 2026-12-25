"""Stands in for the model in tests. Pages carry a random mark, so seeing the same
mark twice proves a page was stored rather than written again."""
import re
import secrets

from models.drafts import Claim, PageDraft, Verdict

HOSTS = ["dreambank.uni", "sleepedia.uni", "nightmarket.uni", "dreamwatch.uni"]


class FakeModel:
    max_prompt_chars = None
    progress = {"stage": "weaver", "characters": 0}

    def status(self):
        return {"provider": "fake", "state": "ready"}

    def loaded(self):
        return False

    def unload(self):
        pass

    def linger(self, long):
        pass

    def ask(self, purpose, system, prompt, shape):
        if shape is Verdict:
            return Verdict(conflicts=[]), "fake"
        address = re.search(r"<address>(.*?)</address>", prompt).group(1)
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
