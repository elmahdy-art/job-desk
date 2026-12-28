"""Plays the job sites, so that no test ever goes online. fake_boards.Services() uses it. The employers and the jobs are invented. The shape of every
answer is the real one, with all its fields, as the first five sent it on 26 December 2026, and so are their habits:

    NHS Jobs            refuses a question that asks for JSON, takes any of the words, sends the best ones first, and has 404 for a town it does not know
    Teaching Vacancies  can't be searched and sends the newest first
    Himalayas           says how many there are, and a page in the middle can be short
    Jobicy              knows only its own names for places and gives a cursor for the next page
    Arbeitnow           goes on with jobs of other countries when its own list is over, and then `from` is empty

Nobody had a key for the other three when this was written. Their answers are made from their documents and from two public programs that use them, so
this is how they should answer and not how somebody saw them answer. Each wants its key the way it says, in KEYS:

    Adzuna              the id and the key in the address, 401 without them, the country and the page in the middle of the address, km, and the id in its links
    USAJOBS             the key and the mail address in the head of the question, 401 without them, the state behind the town, miles, and amounts in words
    Reed                the key as the name of a user, 401 without it, any of the words, miles, days like 25/12/2026, and nothing about the kind of job"""
import base64
import datetime
import json
import math
import re
import zlib
from urllib.parse import parse_qsl
from xml.sax.saxutils import escape

NOW = datetime.datetime.now(datetime.timezone.utc)
KEYS = {"ADZUNA_APP_ID": "9f3a7c21", "ADZUNA_APP_KEY": "played0adzuna0key0b41d", "USAJOBS_KEY": "pLayed+usajobs/key/77Qz=", "USAJOBS_EMAIL": "sam.wrenfield@example.org",
        "REED_KEY": "00played-reed-4c1e-key"}
MAP = {"washington": (38.895, -77.036), "bethesda": (38.981, -77.1), "alexandria": (38.805, -77.047), "falls church": (38.882, -77.171), "baltimore": (39.29, -76.612),
       "fort alder": (38.72, -77.15), "toronto": (43.7, -79.416), "manchester": (53.481, -2.237), "salford": (53.488, -2.29), "stockport": (53.41, -2.157), "leeds": (53.797, -1.548)}
TOWNS = {"manchester", "leeds", "london", "cardiff", "salford"}   # the ones the played NHS Jobs knows
GEO = {"usa": "USA", "uk": "UK", "canada": "Canada", "germany": "Germany", "france": "France", "emea": "EMEA", "apac": "APAC", "brazil": "Brazil",
       "united-arab-emirates": "UAE", "australia": "Australia", "philippines": "Philippines"}


def number(*what) -> int:
    """The same in every program, which hash() is not."""
    return zlib.crc32(repr(what).encode())


def ago(days: float) -> datetime.datetime:
    return NOW - datetime.timedelta(days=days)


def day(days: float) -> str:
    """A day on this computer's calendar. Days to come are below zero."""
    return ago(days).astimezone().date().isoformat()


# ---------------------------------------------------------------- one job, the way each site sends it
def nhs(title: str, employer: str = "Irkdale Hospital", place="Manchester, M1 9ZZ", days: float = 2, closes: float = 9, pay: str = "\u00a335000.00 to \u00a342500.00",
        kind: str = "Permanent", text: str = "You look after patients. We are proud of...", **more) -> dict:
    code = f"C{number(title, employer, place, days):010d}-26"
    return {"id": str(number(code)), "reference": code, "title": title, "description": text, "employer": f"{employer} ", "type": kind, "salary": pay,
            "closeDate": day(-closes), "postDate": ago(days).astimezone().strftime("%Y-%m-%dT%H:%M:%S.%f") + "107", "url": f"https://beta.jobs.nhs.uk/candidate/jobadvert/{code}",
            "locations": [place] if isinstance(place, str) else list(place)} | more


def nhs_xml(jobs: list[dict], pages: int, results: int) -> bytes:
    def one(job: dict) -> str:
        fields = "".join(f"<{name}>{escape(value)}</{name}>" for name, value in job.items() if name != "locations")
        return f"<vacancyDetails>{fields}<locations>{''.join(f'<location>{escape(town)}</location>' for town in job['locations'])}</locations></vacancyDetails>"

    return (f"<?xml version='1.0' encoding='UTF-8'?><nhsJobs>{''.join(map(one, jobs))}<totalPages>{pages}</totalPages><totalResults>{results}</totalResults>"
            "</nhsJobs>").encode()


def teaching(title: str, school: str = "Aldermoor Primary School", town: str = "Leeds", code: str = "LS1 9ZZ", days: float = 2, closes: float = 12,
             pay: str | None = "MPS/UPS \u00a332,916 - \u00a351,048", kinds=("FULL_TIME",), text: str = "You teach a class of thirty.", **more) -> dict:
    name = f"{re.sub('[^a-z]+', '-', title.lower())}-{number(title, school, days):08x}"
    money = {"baseSalary": {"@type": "MonetaryAmount", "currency": "GBP", "value": {"@type": "QuantitativeValue", "value": pay, "unitText": "YEAR"}}} if pay else {}
    return {"@context": "http://schema.org", "@type": "JobPosting", "title": title, "jobBenefits": None, "datePosted": day(days), "description": f"<p>{text}</p>",
            "occupationalCategory": "teacher", "directApply": False, "employmentType": list(kinds), "industry": "Education",
            "jobLocation": {"@type": "Place", "address": {"@type": "PostalAddress", "addressLocality": town, "addressRegion": "Yorkshire and the Humber",
                                                          "streetAddress": "1 School Lane", "postalCode": code, "addressCountry": "GB"}},
            **money, "url": f"https://teaching-vacancies.service.gov.uk/jobs/{name}",
            "hiringOrganization": {"@type": "Organization", "name": school, "sameAs": "http://school.example.org/", "identifier": "100001", "description": None,
                                   "logo": "/assets/images/govuk-icon-180-e3675089.png"},
            "validThrough": ago(-closes).isoformat(timespec="seconds")} | more


def himalayas(title: str, employer: str = "Tidewell Software", there=(), days: float = 2, closes: float = 30, pay=(None, None), money: str | None = None,
              per: str = "annual", kind: str = "Full Time", text: str = "You keep the books of a small company.", **more) -> dict:
    who, what = (re.sub("[^a-z0-9]+", "-", words.lower()).strip("-") for words in (employer, title))
    link = f"https://himalayas.app/companies/{who}/jobs/{what}-{number(title, employer, days)}"
    return {"title": title, "excerpt": text, "companyName": employer, "companySlug": who, "companyLogo": "", "employmentType": kind, "minSalary": pay[0], "maxSalary": pay[1],
            "salaryPeriod": per, "seniority": ["Mid-level"], "currency": money, "locationRestrictions": list(there), "timezoneRestrictions": [-5, 0, 1, 2], "categories": [],
            "parentCategories": ["Finance"], "description": f"<h3>About us</h3><p>{text}</p>", "pubDate": int(ago(days).timestamp()), "expiryDate": int(ago(-closes).timestamp()),
            "applicationLink": f"{link}?utm_source=api", "guid": link} | more


def jobicy(title: str, employer: str = "Oakstave Books", geo: str = "USA", days: float = 2, pay: tuple | None = None, kind: str = "Full-Time",
           text: str = "You work with a small team.", **more) -> dict:
    n = number(title, employer, days)
    name = f"{n}-{re.sub('[^a-z0-9]+', '-', title.lower())}"
    money = dict(zip(("salaryMin", "salaryMax", "salaryCurrency", "salaryPeriod"), pay)) if pay else {}
    return {"id": n, "url": f"https://jobicy.com/jobs/{name}", "jobSlug": name, "jobTitle": title, "companySlug": employer.lower().replace(" ", "-"), "companyName": employer,
            "companyLogo": "", "jobIndustry": ["Design"], "jobType": [kind], "jobTypeSlugs": [kind.lower()], "jobLevelSlugs": [], "jobGeo": geo, "jobLevel": "Any",
            "jobExcerpt": text, "jobDescription": f"<h3>Who we are</h3>\n<p>{text}</p>", "pubDate": ago(days).isoformat(timespec="seconds"),
            "expiryDate": ago(days - 30).isoformat(timespec="seconds")} | money | more


def arbeitnow(title: str, employer: str = "Marram Logistics", place: str = "Manchester", days: float = 2, remote: bool = False, kinds=("Full Time",),
              text: str = "You work in our office.", home: str = "co.uk", **more) -> dict:
    slug = f"{re.sub('[^a-z0-9]+', '-', title.lower())}-{number(title, employer, place, days)}"
    return {"slug": slug, "company_name": employer, "title": title, "description": escape(f"<p>{text}</p>"), "remote": remote,
            "url": f"https://www.arbeitnow.{home}/jobs/companies/{employer.lower().replace(' ', '-')}/{slug}", "tags": ["Office"], "job_types": list(kinds), "location": place,
            "created_at": int(ago(days).timestamp())} | more


def adzuna(title: str, employer: str = "Larkspur Museum", area=("US", "District of Columbia", "Washington"), days: float = 2, pay=(None, None), guess: bool = False,
           time: str | None = "full_time", kind: str | None = "permanent", text: str = "You design the labels of our halls and...", at: tuple | None = None, **more) -> dict:
    """`area` begins with the country, and the title is as an employer typed it. The link has no id in it yet, and gets a new end at every question, see Sites._adzuna()."""
    n = str(4_000_000_000 + number(title, employer, area, days))
    spot = at or MAP.get(area[-1].lower())
    money = {"salary_min": pay[0], "salary_max": pay[1], "salary_is_predicted": str(int(guess))} if pay[0] else {}
    return {"__CLASS__": "Adzuna::API::Response::Job", "id": n, "adref": f"eyJhbGciOiJIUzI1NiJ9.{n}", "title": title, "description": text, "created": ago(days).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "redirect_url": f"https://www.adzuna.com/land/ad/{n}?se={{se}}&utm_medium=api&utm_source={{id}}&v=0A1B",
            "location": {"__CLASS__": "Adzuna::API::Response::Location", "display_name": ", ".join(area[:0:-1][:2]) or area[0], "area": list(area)},
            "category": {"__CLASS__": "Adzuna::API::Response::Category", "label": "Creative & Design Jobs", "tag": "creative-design-jobs"},
            "company": {"__CLASS__": "Adzuna::API::Response::Company", "display_name": employer} if employer else {"__CLASS__": "Adzuna::API::Response::Company"},
            **({"latitude": spot[0], "longitude": spot[1]} if spot else {}), **({"contract_time": time} if time else {}), **({"contract_type": kind} if kind else {}), **money} | more


def usajobs(title: str, employer: str = "Bureau of River Charts", place: str = "Washington, District of Columbia", days: float = 2, closes: float = 12,
            pay=("88520", "115079", "PA"), schedule: str = "Full-time", kind: str = "Permanent", remote: bool = False, path: str = "public",
            text: str = "You draw charts of rivers for sailors.", **more) -> dict:
    """The part with the details has much more in it than the documents name. `path` says who can apply, which is only in the question at the real one."""
    n = number(title, employer, place, days)
    places = [place] if isinstance(place, str) else list(place)
    places = ["Anywhere in the U.S. (remote job)"] if remote else places

    def at(words: str) -> dict:
        north, east = MAP.get(words.split(",")[0].lower(), (39.83, -98.58))
        return {"LocationName": words, "CountryCode": "United States", "CountrySubDivisionCode": words.rpartition(", ")[2], "CityName": words, "Longitude": east, "Latitude": north}

    link = f"https://www.usajobs.gov/job/{n}"
    about = {"PositionID": f"RC-{n % 10 ** 8}-26-DE", "PositionTitle": title, "PositionURI": link, "ApplyURI": [f"{link}?PostingChannelID=RESTAPI"],
             "PositionLocationDisplay": places[0] if len(places) == 1 else "Multiple Locations", "PositionLocation": [at(one) for one in places], "OrganizationName": employer,
             "DepartmentName": "Department of Rivers", "JobCategory": [{"Name": "Visual Information", "Code": "1084"}], "JobGrade": [{"Code": "GS"}],
             "PositionSchedule": [{"Name": schedule, "Code": "1"}], "PositionOfferingType": [{"Name": kind, "Code": "15317"}], "QualificationSummary": "One year of such work.",
             "PositionRemuneration": [{"MinimumRange": pay[0], "MaximumRange": pay[1], "RateIntervalCode": pay[2], "Description": "Per Year"}] if pay else [],
             "PositionStartDate": day(days) + "T00:00:00.0000", "PositionEndDate": day(-closes) + "T23:59:59.9970", "PublicationStartDate": day(days) + "T00:00:00.0000",
             "ApplicationCloseDate": day(-closes) + "T23:59:59.9970", "PositionFormattedDescription": [{"Label": "Dynamic Teaser", "LabelDescription": "Hit highlighting for keyword searches."}],
             "UserArea": {"Details": {"JobSummary": text, "WhoMayApply": {"Name": "United States Citizens", "Code": "15514"}, "LowGrade": "11", "HighGrade": "12", "SubAgencyName": "",
                                      "OrganizationCodes": "RV/RV01", "Relocation": "False", "HiringPath": [path], "MajorDuties": ["You draw charts.", "You check the drawings of others."],
                                      "Education": "", "Requirements": "", "Evaluations": "", "HowToApply": "", "WhatToExpectNext": "", "RequiredDocuments": "", "Benefits": "",
                                      "BenefitsUrl": "", "OtherInformation": "", "KeyRequirements": [], "WithinArea": "False", "CommuteDistance": "0", "ServiceType": "01",
                                      "AnnouncementClosingType": "01", "AgencyContactEmail": "jobs@example.org", "SecurityClearance": "Not Required", "DrugTestRequired": "False",
                                      "TravelCode": "0", "TotalOpenings": "1", "TeleworkEligible": True, "RemoteIndicator": remote}, "IsRadialSearch": False}}
    return {"MatchedObjectId": str(n), "MatchedObjectDescriptor": about | more, "RelevanceRank": 0}


def reed(title: str, employer: str = "Irkdale Hospital", place: str = "Manchester", days: float = 2, closes: float = 26, pay=(None, None), text: str = "You look after patients...",
         **more) -> dict:
    def written(back: float) -> str:
        return ago(back).astimezone().strftime("%d/%m/%Y")

    n = number(title, employer, place, days) % 10 ** 8
    return {"jobId": n, "employerId": number(employer) % 10 ** 6, "employerName": employer, "employerProfileId": None, "employerProfileName": None, "jobTitle": title,
            "locationName": place, "minimumSalary": pay[0], "maximumSalary": pay[1], "currency": "GBP" if pay[0] else None, "expirationDate": written(-closes), "date": written(days),
            "jobDescription": text, "applications": 3, "jobUrl": f"https://www.reed.co.uk/jobs/{re.sub('[^a-z0-9]+', '-', title.lower())}/{n}"} | more


def everything() -> dict:
    """What the sites have open. There is something in it for a nurse in Manchester, a teacher in Leeds, a designer in the United States and an accountant in Cairo."""
    maryland, virginia, uk = ("US", "Maryland", "Montgomery County"), ("US", "Virginia"), ("UK", "North West England", "Greater Manchester")
    return {
        "nhs": [
            nhs("Practice Nurse", "Larkfield Surgery", "Salford, M5 9ZZ", 1),
            nhs("Staff Nurse", days=2, closes=1, pay="\u00a331500.00 to \u00a338200.00"),
            nhs("Staff Nurse", "Brackenwater Care", days=5),
            nhs("Senior Staff Nurse", "Fernacre Hospice", "ALTRINCHAM, WA14 9ZZ", 7, 3),
            nhs("Bank Staff Nurse", days=3, pay="\u00a317.20 to \u00a320.90", kind="Bank"),
            nhs("Registered Nurse, Stroke Ward", days=1, closes=13),
            nhs("Registered Nurse", "Brackenwater Care", "Rochdale, OL12 9ZZ", 3),
            nhs("Band 5 Nurse", "Fernacre Hospice", "Stockport, SK1 9ZZ", 4),
            nhs("Practice Nurse", "Medlockside Practice", days=6, pay="Negotiable"),
            nhs("Staff Nurse, Occupational Health", "Thornwick Foods", "Leeds, LS1 9ZZ", 4),
            nhs("Nursing Associate", days=2), nhs("Nurse Recruiter", days=2), nhs("Clinical Coder", days=2, text="You work beside a nurse and..."),
        ],
        "teaching": [
            teaching("Primary Teacher"), teaching("Class Teacher", days=3), teaching("Teaching Assistant", "Beckside School", "Bradford", "BD1 9ZZ", 4, kinds=("PART_TIME",)),
            teaching("Primary Teacher", "Fenwold School", "Ixworth", "IP31 9ZZ", 5), teaching("Caretaker", days=6),
            teaching("Assistant Head Teacher", "Beckside School", days=7),
        ],
        "himalayas": [
            himalayas("Senior Accountant", days=1, pay=(41000, 52000), money="USD"),
            himalayas("Financial Analyst", "Marram Logistics", ["Egypt", "Kenya", "Nigeria", "Germany", "France", "Spain"], 3),
            himalayas("Finance Analyst", "Marram Logistics", days=2), himalayas("Accountant", "Harrowmere Studio", ["United States"], 4),
            himalayas("Accountant", "Saltmarsh Health", days=6, kind="Contractor", pay=(24, 24), money="USD", per="hourly"),
            himalayas("Brand Designer", there=["United States"], days=0, pay=(92000, 110000), money="USD"),
            himalayas("Visual Designer", "Marram Logistics", ["United States"], 1),
        ],
        "jobicy": [
            jobicy("Brand Designer", "Tidewell Software"), jobicy("Accountant", "Copperline Travel", "EMEA", 5), jobicy("Accountant", "Oakstave Books", "Europe", 4),
            jobicy("Graphic Designer", "Saltmarsh Health", "Anywhere", 4, (46, 60, "USD", "hourly"), "Contract"),
        ],
        "arbeitnow-uk": [
            arbeitnow("Staff Nurse, Day Surgery", "Brackenwater Care", "Bury", 6), arbeitnow("Practice Nurse", "Larkfield Surgery", "Salford", 1),
            arbeitnow("Accountant", "copperline travel", "Remote UK", 2, True, text="At Copperline Travel we book trips. We pay \u00a341,000 a year."),
            arbeitnow("Sales Manager", place=""),
        ],
        "arbeitnow": [arbeitnow("Accountant", "Oakstave Books", "Hamburg", 1, home="com"), arbeitnow("Brand Designer", "Oakstave Books", "Paris", 2, home="fr")],
        "adzuna-us": [
            adzuna(" Senior Graphic Designer ", days=1, pay=(88000, 99000)), adzuna("Brand Designer", "Quarry Lane Theatre", (*maryland, "Bethesda"), 3, (71234.5, 71234.5), True),
            adzuna("Publication Designer", "Wrenfield College", (*virginia, "Falls Church"), 4, (84000, 91000), time=None),
            adzuna("Graphic Designer", "Bureau of River Charts", days=2, pay=(88520, 115079)), adzuna("Visual Designer", "Larkspur Museum", days=5, time=None, kind=None),
            adzuna("Graphic Designer", "Saltmarsh Health", ("US", "Maryland", "Baltimore"), 2), adzuna("Museum Guard", days=1),
        ],
        "adzuna-ca": [adzuna("Graphic Designer", "Maplecross Books", ("Canada", "Ontario", "Toronto"), 2, (70000, 82000))],
        "adzuna-gb": [adzuna("Staff Nurse", "Fernacre Hospice", (*uk, "Stockport"), 3, (32000, 36000), text="You look after our guests and..."),
                      adzuna("Practice Nurse", "Larkfield Surgery", (*uk, "Salford"), 1, (35000, 42500), text="You run the clinic...")],
        "usajobs": [
            usajobs("GRAPHIC DESIGNER"), usajobs("Brand Designer", place="Fort Alder, Virginia", days=6, closes=1), usajobs("Visual Designer", "Paper Archive", days=3, remote=True),
            usajobs("Publication Designer", "Paper Archive", days=4, kind="Term", pay=("41.50", "52.10", "PH")), usajobs("Graphic Designer", "Paper Archive", days=1, path="fed-internal-search"),
            usajobs("Graphic Designer", "Bridge Survey", ["Leeds, Alabama", "Baltimore, Maryland"], 2), usajobs("Bridge Inspector", "Bridge Survey"),
        ],
        "reed": [
            reed("Staff Nurse", "Brackenwater Care", days=2, pay=(33000, 37000)), reed("Practice Nurse", "Medlockside Practice", "Stockport", 4, pay=(19.5, 22)),
            reed("Registered Nurse", "Pellbrook Care", "Salford", 3), reed("Staff Nurse", "Thornwick Foods", "Leeds", 1, pay=(34000, 34000)), reed("Night Porter", text="You help a nurse with..."),
        ],
    }


# ---------------------------------------------------------------- the sites
class Sites:
    """What each site has, what it was asked, and what goes wrong there."""

    def __init__(self):
        self.jobs, self.asked, self.trouble = everything(), [], {}   # trouble: {"nhs": "broken"}, or {"nhs": ("broken", 2)} for after two answers
        self.page = {"teaching": 100, "himalayas": 20, "arbeitnow": 300, "arbeitnow-uk": 100, "jobicy": 100}

    def questions(self, site: str) -> list[dict]:
        return [words for name, words, _ in self.asked if name == site]

    def answer(self, site: str, query: str, headers: dict, path: list[str] | None = None) -> tuple[int, bytes] | str:
        """A code and what is in it, or the name of a trouble."""
        words = dict(parse_qsl(query))
        if site == "adzuna":   # /us/search/2
            words |= dict(zip(("country", "page"), (path or ["", "", ""])[::2]))
        trouble, after = one if isinstance(one := self.trouble.get(site, ""), tuple) else (one, 0)
        before = len(self.questions(site))
        self.asked.append((site, words, headers))
        if trouble and before >= after:
            return trouble
        if site == "nhs":
            return self._nhs(words, headers)
        if site in ("adzuna", "usajobs", "reed"):
            got = {"adzuna": self._adzuna, "usajobs": self._usajobs, "reed": self._reed}[site](words, headers)
            return got if isinstance(got, tuple) else (200, json.dumps(got).encode())
        got = {"teaching": self._teaching, "himalayas": self._himalayas, "jobicy": self._jobicy}.get(site, self._arbeitnow)(site, words)
        return got if isinstance(got, tuple) else (200, json.dumps(got).encode())

    def _nhs(self, words: dict, headers: dict) -> tuple[int, bytes]:
        if "xml" not in headers.get("Accept", ""):
            return 403, b"Access Denied"
        if "location" in words and words["location"].lower() not in TOWNS:
            return 404, b"<!doctype html><html lang=en>Sorry, there is a problem with the service</html>"
        asked = set(re.findall(r"\w+", words.get("keyword", "").lower()))
        found = [(len(asked & set(re.findall(r"\w+", job["title"].lower()))), job) for job in self.jobs["nhs"]
                 if asked & set(re.findall(r"\w+", f"{job['title']} {job['description']}".lower()))]
        found = [job for _, job in sorted(found, key=lambda one: -one[0])]
        limit, page = min(int(words.get("limit", 10)), 100), int(words.get("page", 1))
        return 200, nhs_xml(found[(page - 1) * limit:page * limit], math.ceil(len(found) / limit), len(found))

    @staticmethod
    def _near(words: str | None, at, most: float, miles: bool) -> bool:
        """Is this point near enough to the town that was asked for? The first word of a town is enough here. Nothing is near a town nobody knows."""
        home = next((spot for name, spot in MAP.items() if (words or "").lower().startswith(name)), None)
        if words is None or not home or not at:
            return words is None
        (a, b), (c, d) = (map(math.radians, one) for one in (home, at))
        far = 2 * 6371 * math.asin(math.sqrt(math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2))
        return far <= most * (1.609344 if miles else 1)

    @staticmethod
    def _has(title: str, words: str) -> bool:
        return set(re.findall(r"\w+", words.lower())) <= set(re.findall(r"\w+", title.lower()))

    def _adzuna(self, words: dict, headers: dict) -> dict | tuple[int, bytes]:
        def wrong(code: int, kind: str, display: str) -> tuple[int, bytes]:
            return code, json.dumps({"__CLASS__": "Adzuna::API::Response::Exception", "exception": kind, "display": display, "doc": "https://api.adzuna.com/v1/doc"}).encode()

        if (words.get("app_id"), words.get("app_key")) != (KEYS["ADZUNA_APP_ID"], KEYS["ADZUNA_APP_KEY"]):
            return wrong(401, "AUTH_FAIL", "Authorisation failed")
        if words["country"] not in ("us", "gb", "ca", "au", "de", "fr", "in", "br"):
            return wrong(404, "UNSUPPORTED_COUNTRY", "Not a country we know")
        jobs = [job for job in self.jobs.get(f"adzuna-{words['country']}", []) if self._has(job["title"], words["title_only"]) and self._near(
            words.get("where"), (job.get("latitude"), job.get("longitude")) if "latitude" in job else None, float(words.get("distance", 5)), False)]
        jobs, size, page = sorted(jobs, key=lambda job: job["created"], reverse=True), min(int(words["results_per_page"]), self.page.get("adzuna", 50)), int(words["page"])
        some = [job | {"redirect_url": job["redirect_url"].replace("{id}", words["app_id"]).replace("{se}", f"pL{len(self.asked)}")} for job in jobs[(page - 1) * size:page * size]]
        return {"__CLASS__": "Adzuna::API::Response::JobSearchResults", "count": len(jobs), "mean": 87654.32, "results": some}

    def _usajobs(self, words: dict, headers: dict) -> dict | tuple[int, bytes]:
        if (headers.get("Authorization-Key"), headers.get("User-Agent")) != (KEYS["USAJOBS_KEY"], KEYS["USAJOBS_EMAIL"]):
            return 401, b""
        jobs = []
        for job in self.jobs["usajobs"]:
            about = job["MatchedObjectDescriptor"]
            details, spots = about["UserArea"]["Details"], [(one["Latitude"], one["Longitude"]) for one in about["PositionLocation"]]
            if (words.get("HiringPath", "public") in details["HiringPath"] and self._has(about["PositionTitle"], words.get("PositionTitle", ""))
                    and words.get("RemoteIndicator", str(details.get("RemoteIndicator"))) == str(details.get("RemoteIndicator"))
                    and any(self._near(words.get("LocationName"), at, float(words.get("Radius", 25)), True) for at in spots)):
                jobs.append(job)
        jobs.sort(key=lambda job: job["MatchedObjectDescriptor"]["PublicationStartDate"], reverse=words.get("SortDirection") == "desc")
        size, page = min(int(words.get("ResultsPerPage", 25)), self.page.get("usajobs", 500)), int(words.get("Page", 1))
        some = jobs[(page - 1) * size:page * size]
        return {"LanguageCode": "EN", "SearchParameters": {}, "SearchResult": {"SearchResultCount": len(some), "SearchResultCountAll": len(jobs), "SearchResultItems": some,
                                                                               "UserArea": {"NumberOfPages": str(math.ceil(len(jobs) / size)), "IsRadialSearch": "Radius" in words}}}

    def _reed(self, words: dict, headers: dict) -> dict | tuple[int, bytes]:
        if headers.get("Authorization") != "Basic " + base64.b64encode(f"{KEYS['REED_KEY']}:".encode()).decode():
            return 401, b'{"message":"Authorization has been denied for this request."}'
        asked = set(re.findall(r"\w+", words["keywords"].lower()))
        jobs = [job for job in self.jobs["reed"] if asked & set(re.findall(r"\w+", f"{job['jobTitle']} {job['jobDescription']}".lower()))
                and self._near(words.get("locationName"), MAP.get(job["locationName"].lower()), float(words.get("distanceFromLocation", 10)), True)]
        size, skip = min(int(words.get("resultsToTake", 100)), self.page.get("reed", 100)), int(words.get("resultsToSkip", 0))
        return {"results": jobs[skip:skip + size], "ambiguousLocations": [], "totalResults": len(jobs)}

    def _cut(self, site: str, jobs: list, page: int) -> tuple[list, int]:
        size = self.page[site]
        return jobs[(page - 1) * size:page * size], math.ceil(len(jobs) / size)

    def _teaching(self, site: str, words: dict) -> dict:
        jobs, page = sorted(self.jobs[site], key=lambda job: job["datePosted"], reverse=True), int(words["page"])
        some, pages = self._cut(site, jobs, page)
        here = "https://teaching-vacancies.service.gov.uk/api/v1/jobs.json?page="
        return {"info": {"title": "GOV UK - Teaching Vacancies"}, "openapi": "3.0.0", "data": some, "links": {
            "self": f"{here}{page}", "first": f"{here}1", "last": f"{here}{pages}", "prev": None, "next": f"{here}{page + 1}" if page < pages else None},
            "meta": {"totalPages": pages, "count": len(jobs)}}

    def _himalayas(self, site: str, words: dict) -> dict:
        from desk import places   # only for the names of the countries

        country, asked = places.country(words["country"]), words["q"].lower().split()
        jobs = [job for job in self.jobs[site] if any(word in job["title"].lower() for word in asked)
                and (not job["locationRestrictions"] or country in job["locationRestrictions"])]
        jobs, page = sorted(jobs, key=lambda job: -job["pubDate"]), int(words["page"])
        return {"comments": "Search results come 20 to a page.", "updatedAt": int(NOW.timestamp()), "offset": (page - 1) * self.page[site], "limit": self.page[site],
                "totalCount": len(jobs), "jobs": self._cut(site, jobs, page)[0]}

    def _jobicy(self, site: str, words: dict) -> dict | tuple[int, bytes]:
        if not set(words["geo"].split(",")) <= set(GEO):
            return 400, b'{"success":false,"error":"Invalid \'geo\' value. Use a supported slug or a comma-separated list of supported slugs."}'
        if not 2 <= len(words["tag"]) <= 140:
            return 400, b'{"success":false,"error":"Invalid \'tag\' value."}'
        near = {GEO[one] for one in words["geo"].split(",")} | {"Anywhere"}
        near |= {"Europe", "EMEA"} if near & {"UK", "Germany", "France"} else {"Europe", "UK", "Germany", "France"} if "EMEA" in near else set()
        jobs = [job for job in self.jobs[site] if near & {one.strip() for one in job["jobGeo"].split(",")}
                and any(all(word in job["jobTitle"].lower() for word in one.lower().split()) for one in words["tag"].split(","))]
        page, size = int(words.get("cursor", "cursor-1/=").split("-")[1].split("/")[0]), min(self.page[site], int(words["count"]))
        more = len(jobs) > page * size
        return {"apiVersion": "2.4.1", "documentationUrl": "https://jobi.cy/apidocs", "friendlyNotice": "Thanks for using Jobicy API!", "jobCount": len(jobs[(page - 1) * size:page * size]),
                "lastUpdate": NOW.isoformat(timespec="seconds"), "nextCursor": f"cursor-{page + 1}/=" if more else None, "hasMore": more, "appliedFilters": {},
                "jobs": jobs[(page - 1) * size:page * size], "statusCode": 200, "success": True}

    def _arbeitnow(self, site: str, words: dict) -> dict:
        page = int(words["page"])
        some, pages = self._cut(site, self.jobs[site], page)
        here, foreign = f"https://www.arbeitnow.{'co.uk' if site.endswith('uk') else 'com'}/api/job-board-api?page=", []
        if site == "arbeitnow" and not some:   # the real one never stops
            foreign = [arbeitnow("Head of Nothing", "Elsewhere", "Zurich", page, home="ch")]
        first = (page - 1) * self.page[site] + 1
        return {"data": some or foreign, "links": {"first": f"{here}1", "last": None, "prev": f"{here}{page - 1}" if page > 1 else None,
                                                   "next": f"{here}{page + 1}" if foreign or page < pages or site == "arbeitnow" else None},
                "meta": {"current_page": page, "current_page_url": f"{here}{page}", "from": first if some else None, "path": here.partition("?")[0],
                         "per_page": self.page[site], "to": first + len(some) - 1 if some else None, "terms": "This is a free public API for jobs, please do not abuse.", "info": ""}}
