"""What a played AI finds when the scout lets it search the web. It searches nothing. Its employers are invented, and four of the ones for each person are open at the played job
services after put(). The others are the ways it goes wrong: a page that does not exist, one on a host nobody knows, one that is followed already, and links that nobody should press.

    put(four.jobs)                 the employers it names are there, at the services of fake_boards.py
    answer(came, "usual")          its whole answer to the question of the scout
    is_one(came)                   is this that question?

finds: usual, nothing, only links, nasty, many, no sites, or a text of a test's own that starts with a brace.

Real answers of this kind had this shape on 27 December 2026, see scout.py."""
import json

MANCHESTER, CAIRO, WASHINGTON = "Manchester", "Cairo", "Washington"
ON = {"greenhouse": "https://boards.greenhouse.io/", "lever": "https://jobs.lever.co/", "ashby": "https://jobs.ashbyhq.com/", "workable": "https://apply.workable.com/"}
# For each town: the name, the service, the name in the address, and why.
FOUND = {
    MANCHESTER: [("Mossbank Hospital Group", "greenhouse", "mossbank", "Runs three hospitals around Manchester"), ("Harrowgill", "lever", "harrowgill", "Health centres in Manchester and Salford"),
                 ("Irwellside Clinics", "workable", "irwellside", "Clinics along the river"), ("Fernacre Hospice", "ashby", "fernacre", "Hospice care in the north of the city")],
    CAIRO: [("Delta Reed Foods", "greenhouse", "deltareed", "Food company with its head office in Cairo"), ("Nilebridge Trading", "workable", "nilebridge", "Trading house in Cairo"),
            ("Papyrus Leaf", "lever", "papyrusleaf", "Publisher in Giza"), ("Blue Felucca Travel", "ashby", "bluefelucca", "Travel agency that hires from home")],
    WASHINGTON: [("Lantern Lake Museum", "greenhouse", "lanternlake", "Museum with a design team of its own"), ("Larkspur", "ashby", "larkspur", "Makes exhibitions"),
                 ("Copperfern", "lever", "copperfern", "Exhibits and signs in Maryland"), ("Tidewater Press", "workable", "tidewater", "Publisher in Alexandria")]}
MISSING = ("closedlongago", "nobody-at-all")   # names that no service knows
LINKS = {MANCHESTER: ("Heronsgate Hospital", "https://www.heronsgate.example/working-here", "Large hospital with many wards"),
         CAIRO: ("Saltmarsh Holding", "https://careers.saltmarsh.example/egypt/", "Finance team in New Cairo"),
         WASHINGTON: ("Harbor Policy Institute", "https://www.harborpolicy.example/jobs", "Institute that publishes reports")}
SITES = {MANCHESTER: [("NHS Jobs", "https://www.jobs.nhs.uk/candidate", "The jobs of the health service"), ("Ward Round Jobs", "https://www.wardround.example/", "Nursing jobs in the north west"),
                      ("Tes", "https://www.tes.com/jobs", "School jobs")],
         CAIRO: [("Mahrousa Jobs", "https://jobs.mahrousa.example/accounting?ref=ai", "Accounting jobs in Cairo, in Arabic"), ("Nile Careers", "https://www.nilecareers.example/", "Any field in Egypt")],
         WASHINGTON: [("Exhibit Makers", "https://jobs.exhibitmakers.example/", "Museum and exhibition jobs"), ("Himalayas", "https://himalayas.app/jobs", "Jobs from home")]}
# Every one of these has to be left out, whatever stands beside it.
NASTY = ["https://user@heronsgate.example/jobs", "https://user:secret@heronsgate.example/", "https://127.0.0.1/jobs", "https://[::1]/", "https://192.168.1.1/", "https://2130706433/", "https://0x7f.0.0.1/",
         "https://localhost/jobs", "https://router.local/", "https://nas.lan/", "https://nas.fritz.box/", "https://10.0.0.1.nip.io/", "https://xn--80ak6aa92e.com/", "https://www.\u0430pple.com/",
         "javascript:alert(1)", "data:text/html,<b>x</b>", "http://heronsgate.example/", "https://heronsgate.example:8443/", "https:/heronsgate.example/", "https://heronsgate/", "https://-heronsgate.example/",
         "https://herons gate.example/", "https://heronsgate.example/a b", "https://heronsgate.example\\@evil.example/", "https://bit.ly/3abcde", "https://heronsgate.example/" + "a" * 200,
         "https://heronsgate.example/amp/s/www.evil.example/", "https://heronsgate.example/go/https://evil.example/", "https://www.routerlogin.net/",
         "https://heronsgate.example/\u202egnp.exe", "https://jobs.lever.co/", "", "Heronsgate Hospital"]


def is_one(came: str) -> bool:
    return "Search the web now and find employers" in came


def _town(came: str) -> str:
    return next((town for town in FOUND if town in came), WASHINGTON)


def put(jobs: dict) -> None:
    """Two or three open jobs at each of them. In every town one of the four has nothing that fits."""
    from fake_boards import ashby, greenhouse, lever, workable

    jobs["greenhouse"] |= {
        "mossbank": [greenhouse("Staff Nurse, Theatres", "Manchester, United Kingdom", "You work in our theatres. The salary range for this position is \u00a336,000 - \u00a341,000/year.", 2, employer="Mossbank Hospital Group"),
                     greenhouse("Senior Staff Nurse", "Manchester, United Kingdom", "You lead a ward. The salary range for this position is \u00a341,000 - \u00a346,000/year.", 4, employer="Mossbank Hospital Group"),
                     greenhouse("Practice Nurse", "Salford, United Kingdom", "You see patients in our clinic. The salary range for this position is \u00a335,000 - \u00a339,000/year.", 6, employer="Mossbank Hospital Group"),
                     greenhouse("Hospital Porter", "Manchester, United Kingdom", "", 3, employer="Mossbank Hospital Group")],
        "deltareed": [greenhouse("Senior Accountant", "Cairo, Egypt", "You close the books at the month end.", 3, employer="Delta Reed Foods"),
                      greenhouse("Food Technologist", "Cairo, Egypt", "", 5, employer="Delta Reed Foods")],
        "lanternlake": [greenhouse("Publication Designer", "Washington, DC, United States", "You lay out our catalogues.", 3, employer="Lantern Lake Museum"),
                        greenhouse("Museum Guard", "Washington, DC, United States", "", 5, employer="Lantern Lake Museum")]}
    jobs["lever"] |= {
        "harrowgill": [lever("Practice Nurse", "Manchester", "GB", "onsite", "The salary range for this position is \u00a334,000 - \u00a338,000/year.", 2), lever("Receptionist", "Manchester", "GB", "onsite", "", 4)],
        "papyrusleaf": [lever("Translator", "Giza", "EG", "onsite", "", 2)],
        "copperfern": [lever("Senior Graphic Designer", "Washington, DC", "US", "onsite", "", 3), lever("Welder", "Baltimore, MD", "US", "onsite", "", 3)]}
    jobs["ashby"] |= {
        "fernacre": [ashby("Fundraiser", [("Manchester", "United Kingdom")], "OnSite", "", 9)],
        "bluefelucca": [ashby("Financial Analyst", [("Cairo", "Egypt")], "Remote", "", 2)],
        "larkspur": [ashby("Exhibition Carpenter", [("Washington, DC", "United States")], "OnSite", "", 9)]}
    jobs["workable"] |= {
        "irwellside": [], "nilebridge": [workable("Financial Analyst", "Cairo", "Cairo Governorate", "Egypt", "EG", False, "", 2)],
        "tidewater": [workable("Brand Designer", "Alexandria", "Virginia", "United States", "US", False, "", 2)]}


def _one(name: str, address: str, reason: str = "") -> dict:
    return {"name": name, "address": address, "reason": reason}


def answer(came: str, finds: str = "usual") -> str:
    if finds.startswith("{"):
        return finds
    town = _town(came)
    employers = [_one(name, ON[service] + there, why) for name, service, there, why in FOUND[town]]
    sites = [_one(*one) for one in SITES[town]]
    if finds == "nothing":
        employers, sites = [], []
    elif finds == "only links":
        employers = [_one(*LINKS[town])]
    elif finds == "nasty":
        employers = [_one(f"Nasty {n}", address, "looks fine") for n, address in enumerate(NASTY[:20])]
        sites = [_one(f"Nasty {n}", address, "looks fine") for n, address in enumerate(NASTY[20:], 20)][:8]
    elif finds == "many":
        employers = [_one(f"Number {n}", f"{ON['lever']}number-{n}", "one of many") for n in range(40)]
        sites = [_one(f"Site {n}", f"https://site-{n}.example/", "one of many") for n in range(20)]
    else:
        employers += [_one("Pellbrook Care", ON["lever"] + "pellbrook/some-job", "Care at home"), _one("Quillmarsh Hotels", ON["workable"] + "quillmarsh", "Hotels"),
                      _one("Closed Long Ago", ON["greenhouse"] + MISSING[0], "I remember this one"), _one("Nobody At All", ON["ashby"] + MISSING[1], "Sounds right"),
                      _one(*LINKS[town])]
        employers.append(_one("Mossbank again", employers[0]["address"] + "/jobs/123?gh_src=abc", "The same one twice"))
        sites += [_one("Free Money Jobs", "https://user@money.example/", "Pay first, work later")]
    if finds == "no sites":
        sites = []
    return json.dumps({"employers": employers, "sites": sites}, ensure_ascii=False)
