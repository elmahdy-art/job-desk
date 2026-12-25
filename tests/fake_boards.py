"""Plays Greenhouse, Lever, Ashby and Workable on this computer, so that no test ever goes online. The employers and the jobs
are invented. The shape of every answer is the real one, with all its fields, as the four sent it in December 2026.

    with fake_boards.Services() as four:      the desk now asks this server and nobody else, and makes no pause between two questions
        four.asked                            every question that came in: service, employer, headers
        four.jobs["lever"]["pellbrook"]       what an employer has, to be changed by a test

Some names behave badly on purpose: silent, slow, broken, locked, garbled, elsewhere, endless and paused."""
import contextlib
import datetime
import html
import json
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import unquote

from desk import boards, form, packs

NOW = datetime.datetime.now(datetime.timezone.utc)
_look_up = socket.getaddrinfo


def _only_here(host, *more, **and_more):
    if host not in (None, "", "localhost") and not re.fullmatch(r"[\d.]+|[\da-fA-F:]+", host if isinstance(host, str) else host.decode()):
        raise AssertionError(f"a test tried to reach {host}")
    return _look_up(host, *more, **and_more)


socket.getaddrinfo = _only_here   # whoever imports this file can't go online, not even by mistake


def go_online() -> None:
    """For the demo only, where a person may paste a real address."""
    socket.getaddrinfo = _look_up


def _days_ago(days: float) -> datetime.datetime:
    return NOW - datetime.timedelta(days=days)


def day(days: float) -> datetime.date:
    """The day a job that is this old was posted, on this computer's calendar."""
    return _days_ago(days).astimezone().date()


# ---------------------------------------------------------------- one job, the way each service sends it
def greenhouse(title: str, place: str, text: str = "", days: float = 3, pay: list | None = None, employer: str = "Thornwick Foods",
               **more) -> dict:
    """`pay` holds a title and two amounts for every range: [("Annual Base Salary Range", "$88,000", "$104,000 USD")]."""
    number = abs(hash((title, place, days))) % 10 ** 10
    blocks = "".join('<div class="pay-input"><div class="description"><p>What we pay depends on where you live.</p></div>'
                     f'<div class="title">{name}</div><div class="pay-range"><span>{low}</span><span class="divider">&mdash;</span>'
                     f"<span>{high}</span></div></div>" for name, low, high in pay or [])
    body = f"<h2>About {employer.replace('&', '&amp;')}</h2>\n<p>{text}</p>" + (
        f'<div class="content-pay-transparency">{blocks}</div>' if blocks else "")
    return {"absolute_url": f"https://boards.greenhouse.io/thornwick/jobs/{number}?gh_jid={number}", "data_compliance": [
        {"type": "gdpr", "requires_consent": False, "retention_period": None}], "internal_job_id": number + 1,
        "location": {"name": place}, "metadata": None, "id": number, "updated_at": _days_ago(0).isoformat(timespec="seconds"),
        "requisition_id": "27", "title": title, "company_name": employer,
        "first_published": _days_ago(days).isoformat(timespec="seconds"), "language": "en", "application_deadline": None,
        "content": html.escape(body), "departments": [{"id": 1, "name": "Studio", "child_ids": [], "parent_id": None}],
        "offices": [{"id": 2, "name": "Main office", "location": None, "child_ids": [], "parent_id": None}],
        "ai_disclaimer": None, "include_ai_disclaimer": None, **more}


def lever(title: str, place: str, country: str, way: str, text: str = "", days: float = 3, kind: str = "Full-time", **more) -> dict:
    name = f"{abs(hash((title, place, days))) % 16 ** 8:08x}-0000-4000-8000-000000000001"
    said = f"Pellbrook Care looks after people at home.\n{text}"
    return {"additionalPlain": "", "additional": "", "categories": {"commitment": kind, "location": place, "team": "Care",
            "allLocations": [place]}, "createdAt": int(_days_ago(days).timestamp() * 1000), "descriptionPlain": said,
            "description": f"<div>{said}</div>", "id": name, "lists": [{"text": "What you do", "content": "\n<li>Care for people</li>"}],
            "text": title, "country": country, "workplaceType": way, "opening": "", "openingPlain": "", "descriptionBody": "",
            "descriptionBodyPlain": "", "hostedUrl": f"https://jobs.lever.co/pellbrook/{name}",
            "applyUrl": f"https://jobs.lever.co/pellbrook/{name}/apply", **more}


def ashby(title: str, places: list[tuple], way: str | None, text: str = "", days: float = 3, pay: tuple | None = None, **more) -> dict:
    """`places` holds the words and the country of each. `pay` is the least, the most, the currency and "1 YEAR"."""
    def at(words: str, country: str) -> dict:
        return {"location": words, "address": {"postalAddress": {"addressRegion": "", "addressCountry": country, "addressLocality": ""}}}

    name = f"{abs(hash((title, days))) % 16 ** 8:08x}-0000-4000-8000-000000000002"
    parts = [{"id": "1", "summary": "", "compensationType": "EquityCashValue", "interval": "1 YEAR", "currencyCode": "USD",
              "minValue": 5000, "maxValue": 9000}]
    parts += [{"id": "2", "summary": "", "compensationType": "Salary", "interval": pay[3], "currencyCode": pay[2], "minValue": pay[0],
               "maxValue": pay[1]}] if pay else []
    return {"id": name, "title": title, "department": "Studio", "team": "Studio", "employmentType": "FullTime", **at(*places[0]),
            "shouldDisplayCompensationOnJobPostings": bool(pay), "secondaryLocations": [at(*one) for one in places[1:]],
            "publishedAt": _days_ago(days).isoformat(timespec="milliseconds"), "isListed": True,
            "isRemote": None if way is None else way != "OnSite", "workplaceType": way,   # the real one says true for hybrid too
            "jobUrl": f"https://jobs.ashbyhq.com/harrowmere/{name}", "applyUrl": f"https://jobs.ashbyhq.com/harrowmere/{name}/application",
            "descriptionHtml": f"<p>{text}</p>", "descriptionPlain": f"WHO WE ARE\n\nHarrowmere Studio makes books. {text}",
            "compensation": {"compensationTierSummary": None, "scrapeableCompensationSalarySummary": None,
                             "compensationTiers": [{"id": "t", "tierSummary": "", "title": None, "additionalInformation": None,
                                                    "components": parts}] if pay else [], "summaryComponents": []}, **more}


def workable(title: str, city: str, region: str, country: str, code: str, remote: bool, text: str = "", days: float = 3, **more) -> dict:
    short, when = f"{abs(hash((title, city, days))) % 16 ** 10:010X}", day(days).isoformat()
    return {"title": title, "shortcode": short, "code": "", "employment_type": "Full-time", "telecommuting": remote,
            "department": "Finance", "url": f"https://apply.workable.com/j/{short}", "shortlink": f"https://apply.workable.com/j/{short}",
            "application_url": f"https://apply.workable.com/j/{short}/apply", "published_on": when, "created_at": when,
            "country": country, "city": city, "state": region, "education": "", "experience": "", "function": "", "industry": "",
            "locations": [{"country": country, "countryCode": code, "city": city, "region": region, "hidden": False}],
            "description": f"<p>{text}</p>", **more}


HYBRID = "This is a full-time role that can be held from one of our offices or remotely in the United States."
HOME = "If you prefer to work part-time, we'll make this happen. For fully remote workers we pay a $250 home office budget."


def everything() -> dict:
    """What the four employers have open. There is something in it for Sam, for Grace and for Omar."""
    return {
        "greenhouse": {"thornwick": [
            greenhouse("Senior Graphic Designer", "Washington, DC \u2022 New York, NY \u2022 United States", HYBRID, 2,
                       [("Annual Base Salary Range", "$88,000", "$104,000 USD")]),
            *[greenhouse("Brand Designer ", place, "This is a full time position.", days, [("Pay Range", "$71,000", "$90,000 USD")])
              for place, days in (("Remote US", 9), ("Remote, United States", 5), ("Remote Canada", 6), ("Remote Germany", 7),
                                  ("Chicago, Illinois, United States", 8))],
            greenhouse("Brand Designer, Packaging", "Sydney, New South Wales, Australia", HOME, 1),
            greenhouse("Publication Designer", "Home based - Worldwide", "You lay out our yearly report.", 400),
            greenhouse("UX Designer", "Remote US", "", 4),
            greenhouse("Senior Accountant", "Warszawa, Masovian Voivodeship, Poland", HOME, 2),
            *[greenhouse(f"Line Cook {n}", "Aurora, IL, United States", "", 30 + n) for n in range(1, 8)],
        ]},
        "lever": {"pellbrook": [
            lever("Staff Nurse", "Manchester", "GB", "onsite", "The salary range for this position is \u00a336,000 - \u00a341,000/year.", 1),
            lever("Practice Nurse", "United Kingdom - Salford", "GB", "onsite", "", 12, "Part-time",
                  salaryRange={"currency": "GBP", "interval": "per-hour-wage", "min": 18, "max": 21.5}),
            lever("Staff Nurse, Nights", "Leeds, United Kingdom", "GB", "hybrid", "", 2),
            lever("Nurse Recruiter", "Manchester", "GB", "onsite", "", 3),
            lever("Staff Nurse, Training", "Manchester - New Hampshire", "US", "onsite", "", 2),
        ]},
        "ashby": {"harrowmere": [
            ashby("Publication Designer", [("New York, NY (HQ)", "USA"), ("Washington, D.C.", "United States")], "Hybrid", "", 6,
                  (92000, 118000, "USD", "1 YEAR")),
            ashby("Brand Designer", [("Toronto, ON", "Canada")], "OnSite", "", 20, (70000, 84000, "CAD", "1 YEAR")),
            ashby("Brand Designer, Exhibitions", [("Dublin, Ireland", "Ireland")], "Remote", "", 2),
            ashby("Bookbinder", [("New York, NY (HQ)", "USA")], None, "", 800),
        ]},
        "workable": {"quillmarsh": [
            workable("Senior Accountant", "Cairo", "Cairo Governorate", "Egypt", "EG", False, "The salary is EGP 42,000 a month.", 0),
            workable("Accountant", "Paris", "\u00cele-de-France", "France", "FR", True, "", 1),
            workable("Night Porter", "Alexandria", "Alexandria", "Egypt", "EG", False, "", 5),
        ]},
    }


NAMES = {"thornwick": "Thornwick Foods", "pellbrook": "Pellbrook Care", "harrowmere": "Harrowmere Studio", "quillmarsh": "Quillmarsh Hotels"}
PAGES = {"greenhouse": "https://boards.greenhouse.io/", "lever": "https://jobs.lever.co/", "ashby": "https://jobs.ashbyhq.com/",
         "workable": "https://apply.workable.com/"}
ALL = [PAGES[service] + name for service, employers in everything().items() for name in employers]


def played_packs():
    """Starter packs with the four invented employers in them, in the place of the real ones, so that a press on one asks nobody real."""
    who = {NAMES[address.rsplit("/", 1)[1]]: address for address in ALL}
    some = {("United States", "Design and creative"): sorted(who), ("United Kingdom", "Health care"): ["Pellbrook Care"],
            ("Egypt", "Accounting and finance"): ["Quillmarsh Hotels", "Thornwick Foods"]}
    fields = [field for field in form.TITLES if field != "Something else"]
    return mock.patch.multiple(packs, EMPLOYERS=who, PACKS={
        country: {field: some.get((country, field), []) for field in fields} for country in ("United States", "United Kingdom", "Egypt")})


@contextlib.contextmanager
def watched():
    """[(service, when the question began, when it ended)], for every question the desk asks in the meantime."""
    real, seen = boards._ask, []

    def ask(address: str, end: float) -> bytes:
        start = time.monotonic()
        try:
            return real(address, end)
        finally:
            seen.append((address.split("/")[3], start, time.monotonic()))

    with mock.patch.object(boards, "_ask", ask):
        yield seen


class Services:
    """The four of them on one port. While it runs, the desk knows no other address to ask."""

    def __init__(self, also_real: bool = False):
        self.jobs, self.asked, self.wait, self.also_real = everything(), [], 0.0, also_real
        four = self

        class Service(BaseHTTPRequestHandler):
            def do_GET(self):
                _, service, employer = self.path.split("/")[:3]
                employer = unquote(employer.partition("?")[0])
                four.asked.append((service, employer, dict(self.headers)))
                time.sleep(four.wait)
                try:
                    four.answer(self, service, employer)
                except ConnectionError:
                    pass   # the desk has heard enough

            def log_message(self, *said):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    def answer(self, request: BaseHTTPRequestHandler, service: str, employer: str) -> None:
        def send(code: int, body: bytes, **headers) -> None:
            request.send_response(code)
            for name, value in {"Content-Length": len(body), **headers}.items():
                request.send_header(name, str(value))
            request.end_headers()
            request.wfile.write(body)

        if service in ("ashby", "workable") and "Python-urllib" in request.headers.get("User-Agent", "Python-urllib"):
            send(403, b"")   # the real two do this to a program that does not say what it is
        elif employer == "silent":
            request.connection.close()
        elif employer in ("slow", "endless"):
            request.send_response(200)
            request.end_headers()
            for _ in range(200):   # slow sends a letter now and then, endless never stops
                request.wfile.write(b" " if employer == "slow" else b" " * 100_000)
                request.wfile.flush()
                time.sleep(0.05 if employer == "slow" else 0)
        elif employer == "broken":
            send(503, b"down for repairs")
        elif employer == "locked":
            send(403, b"no")
        elif employer == "paused":
            send(429, b"too many")
        elif employer == "garbled":
            send(200, b"<html>We have moved</html>")
        elif employer == "elsewhere":
            send(302, b"", Location=f"{self.address}/{service}/thornwick")
        elif employer not in self.jobs[service]:
            send(404, {"greenhouse": b'{"status":404,"error":"Job not found"}', "lever": b'{"ok":false,"error":"Document not found"}'}.get(
                service, b"Not Found"))
        else:
            jobs = self.jobs[service][employer]
            send(200, json.dumps(
                {"jobs": jobs, "meta": {"total": len(jobs)}} if service == "greenhouse" else jobs if service == "lever" else
                {"jobs": jobs, "apiVersion": "1"} if service == "ashby" else
                {"name": NAMES.get(employer, employer), "description": None, "jobs": jobs}).encode())

    def ask(self) -> dict:
        """The addresses the desk asks while these four play the real ones."""
        return {service: f"{self.address}/{service}/{{}}?all" for service in boards.ASK}

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, args=[0.02], daemon=True).start()
        self.patches = [mock.patch.dict(boards.ASK, self.ask())]
        if not self.also_real:   # a real service gets its pause, also in the demo
            self.patches.append(mock.patch.object(boards, "PAUSE", 0))
        else:   # for the demo: an address that is not invented is asked for at the real service
            real, ask = dict(boards.ASK), boards._ask

            def either(address, end):
                service, employer = address.removeprefix(f"{self.address}/").removesuffix("?all").split("/")
                return ask(address if unquote(employer) in self.jobs[service] else real[service].format(employer), end)

            self.patches.append(mock.patch.object(boards, "_ask", either))
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, *_):
        for patch in reversed(self.patches):
            patch.stop()
        self.server.shutdown()
        self.server.server_close()
