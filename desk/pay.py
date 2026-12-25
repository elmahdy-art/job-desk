"""Pay, read and compared by code. A person's lowest pay is used here and nowhere else. No model ever sees it.

    read("The rate is $45 an hour", "United States")    45 to 45, USD, by the hour
    compare(my_pay, that)                               "enough", "less", or None and the reason in plain words
    only("$45 an hour", "USD")                          the same as read(), when the words are one amount and nothing else
    at_most(that, only("$45 an hour", "USD"))           is that no more than this?

What a posting does not say stays unknown, and compare() says so. There are no exchange rates here, so pay in another
currency is shown and not compared."""
import re

# How many of each make a full time year: 40 hours a week, 5 days a week, 52 weeks.
IN_A_YEAR = {"year": 1, "month": 12, "week": 52, "day": 260, "hour": 2080}
SYMBOLS = {"USD": "$", "CAD": "$", "AUD": "$", "GBP": "£", "EUR": "€", "INR": "₹", "NGN": "₦", "PHP": "₱", "BRL": "R$"}
SIGNS = {"US$": "USD", "CA$": "CAD", "C$": "CAD", "AU$": "AUD", "A$": "AUD", "R$": "BRL", "E£": "EGP", "£": "GBP",
         "€": "EUR", "₹": "INR", "₦": "NGN", "₱": "PHP", "KSh": "KES", "USD": "USD", "GBP": "GBP", "EUR": "EUR",
         "CAD": "CAD", "AUD": "AUD", "INR": "INR", "NGN": "NGN", "KES": "KES", "BRL": "BRL", "PHP": "PHP",
         "EGP": "EGP", "AED": "AED", "SAR": "SAR", "$": ""}
# Money of other countries is shown, and never compared.
SIGNS |= {letters: letters for letters in (
    "NZD SGD HKD TWD JPY CNY KRW CHF SEK NOK DKK PLN CZK HUF RON ILS ZAR MXN QAR KWD BHD OMR JOD MAD PKR BDT IDR MYR THB VND").split()}
# A plain dollar sign means a different dollar in each of these. Anywhere else it stays unknown.
DOLLARS = {"United States": "USD", "Canada": "CAD", "Australia": "AUD"}
PERIODS = {"annum": "year", "yr": "year", "annual": "year", "p.a.": "year", "mo": "month", "wk": "week", "dai": "day",
           "hr": "hour"}

# No letter may stand right before a sign, so S$ is not taken for a US dollar.
_SIGN = r"(?<![A-Za-z])(?:" + "|".join(re.escape(s) + (r"(?![A-Za-z])" if s[-1].isalpha() else "") for s in SIGNS) + ")"
# 12,00,000 or 82,000 or 52.500 or 45 000 or 21.50
_NUMBER = (r"(?:\d{1,2}(?:,\d{2})+,\d{3}|\d{1,3}(?:[.,\u00a0\u202f ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?!\d)")
_PER = (r"(?i:(?:\ban?\s|\bper\s|\beach\s|\bevery\s|/\s?)(?:year|annum|yr|month|mo|week|wk|day|hour|hr)\b|"
        r"(?<!bi-)(?<!semi-)\b(?:annual|year|month|week|dai|hour)ly\b|\bannual\b|\bp\.a\.)")
_AMOUNT = rf"(?:{_SIGN}\s?){{0,2}}{_NUMBER}(?:\s?[kK]\b)?(?:\s?{_SIGN}){{0,2}}(?!\s?(?:million|billion|bn|mn|m)\b)"
_PAY = re.compile(rf"(?P<low>{_AMOUNT})(?:\s?{_PER})?\s?(?:to|and|[-\u2010-\u2015])\s?(?P<high>{_AMOUNT})|(?P<one>{_AMOUNT})")
_PERIOD = re.compile(_PER)
_NEXT = re.compile(r"\d|(?<!p\.a)[.;]\s|" + _SIGN)   # where the words about one amount end
_FROM = re.compile(r"\b(?:from|at least|minimum(?: of)?|start(?:s|ing) (?:at|from))\s*$", re.I)
_UP_TO = re.compile(r"\b(?:up to|maximum(?: of)?)\s*$", re.I)
_K = re.compile(r"\d\s?[kK]\b")
# "A €250 home office setup budget" is money, and no pay. In "$90,000 plus bonus" the bonus comes on top of it.
_EXTRA = (r"(?:budget|bonus|stipend|allowance|voucher|credit|grant|reimbursement|discount|sum|award|donation|fund|funding|revenue|"
          r"benefit|perk)s?\b")
_NO_PAY_AFTER = re.compile(rf"(?:\s?{_PER})?(?:\s(?!(?:plus|and|with|or|per|base|salary|pay)\b)[\w'\u2019-]+){{0,4}}?\s{_EXTRA}", re.I)
_NO_PAY_BEFORE = re.compile(rf"\b{_EXTRA}\s?(?:of|is|worth|up to|:)?\s(?:up to\s|about\s)?$", re.I)


def amount(words: str) -> float:
    """'$82,000', '52.500', '12,00,000', '21.50', '5.500,00' and '85k' all mean what a person would read."""
    number = re.sub(r"\s", "", re.search(_NUMBER, words)[0])
    cents = re.fullmatch(r"(.*)[.,](\d{1,2})", number)
    whole, part = (cents[1], cents[2]) if cents else (number, "0")
    return float(re.sub(r"[.,]", "", whole) + "." + part) * (1000 if _K.search(words) else 1)


def period(words: str, last: bool = False) -> str | None:
    found = _PERIOD.findall(words)
    if not found:
        return None
    word = re.sub(r"^(?:an?|per|each|every)\s|^/\s?|ly$", "", found[-1 if last else 0].lower())
    return PERIODS.get(word, word)


def _reading(m: re.Match, words: str, country: str) -> dict:
    """One amount or range, with what the words around it say about the currency and the period."""
    before, after = words[max(0, m.start() - 60):m.start()], words[m.end():m.end() + 40]
    per = (period(_NEXT.split(after)[0]) or period(m[0]) or period(re.split(r"[.;]\s", before)[-1], last=True))
    signs = re.findall(_SIGN, m[0])
    named = [SIGNS[s] for s in signs if SIGNS[s]]   # CAD next to a dollar sign says more than the dollar sign
    low, high = (amount(m["low"]), amount(m["high"])) if m["low"] else [amount(m["one"])] * 2
    if _K.search(m[0]) and low * 1000 <= high:
        low *= 1000   # 80 to 90k
    edge = "" if m["low"] else "From " if _FROM.search(before) or after[:1] == "+" else "Up to " if _UP_TO.search(before) else ""
    return {"low": low, "high": high, "currency": named[0] if named else DOLLARS.get(country) if signs else None,
            "per": per, "sign": signs[0] if signs else "", "edge": edge,
            "said": (bool(signs or _PERIOD.match(after.lstrip())) and not _NO_PAY_AFTER.match(after)
                     and not _NO_PAY_BEFORE.search(before))}


def read(words: str, country: str = "") -> dict | None:
    """The pay named in a few words of a posting, or None when there is none. The first amount with both a currency sign
    and a period wins, so a welcome bonus is not taken for the wage, and money for something else is left out. What the
    words do not say stays None. `country` is where the job is, and it only decides what a plain dollar sign means."""
    # A number without a currency sign counts only when "a month" or the like comes right after it.
    found = [r for r in (_reading(m, words, country) for m in _PAY.finditer(words)) if r["said"]]
    return next((r for r in found if r["sign"] and r["per"]), found[0] if found else None)


def money(amount: float, currency: str | None, mine: bool = True) -> str:
    """£34,000 or EGP 35,000. A dollar that is not the person's own is written with its letters: CAD 95,000."""
    number = f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}" if amount == round(amount, 2) else f"{amount:,}"
    sign = SYMBOLS.get(currency, "") if mine or SYMBOLS.get(currency) != "$" else ""
    return sign + number if sign else f"{currency} {number}" if currency else number


def a(period: str) -> str:
    return f"an {period}" if period == "hour" else f"a {period}"


def posted(p: dict, my_currency: str) -> str:
    """The pay as it was posted, in one style."""
    mine = p["currency"] == my_currency
    low, high = (money(n, p["currency"], mine) if p["currency"] else p["sign"] + money(n, None) for n in (p["low"], p["high"]))
    high = high.removeprefix(f"{p['currency']} ")   # AED 9,500 to 11,000 needs its letters once
    return (low if p["low"] == p["high"] else f"{low} to {high}") + (f" {a(p['per'])}" if p["per"] else "")


def only(words: str, my_currency: str) -> dict | None:
    """The amount, when these words are one amount and nothing else. A plain dollar sign is the person's own dollar here, the way
    money() writes it."""
    if not re.fullmatch(rf"{_AMOUNT}(?:\s?{_PER})?", words):
        return None
    found = _reading(_PAY.match(words), words, "")
    return found | ({"currency": my_currency} if found["sign"] == "$" and SYMBOLS.get(my_currency) == "$" and not found["currency"] else {})


def at_most(p: dict | None, most: dict) -> bool:
    """Is this pay, at the top of its range, no more than that amount? Pay that can't be compared never is."""
    if not (p and p["per"] and p["currency"] and p["currency"] == most["currency"]) or p["edge"] == "From ":
        return False
    return p["high"] * IN_A_YEAR[p["per"]] <= most["high"] * IN_A_YEAR[most["per"]] + 1e-6


def compare(mine: dict, p: dict | None) -> tuple[str | None, str]:
    """'enough' or 'less' against the person's lowest pay, and the pay in words. None means it can't be told, and the
    words say why. A range is enough when its top reaches the lowest pay."""
    if p is None:
        return None, "No pay found"
    words = p["edge"] + posted(p, mine["currency"])
    if not mine["lowest"]:
        return None, words
    if not p["currency"]:
        missing = "which dollar" if p["sign"] == "$" else "which money"
        return None, f"{words}. It does not say {missing}, so it is not compared with your lowest pay"
    if p["currency"] != mine["currency"]:
        return None, f"{words}. Your lowest pay is in {mine['currency']}, so the two are not compared"
    if not p["per"]:
        return None, f"{words}. It does not say if that is per year, month, day or hour, so it is not compared"
    low, high = (n * IN_A_YEAR[p["per"]] / IN_A_YEAR[mine["per"]] for n in (p["low"], p["high"]))
    if p["per"] != mine["per"]:
        digits = 2 if mine["per"] == "hour" else None
        same = p | {"low": round(low, digits), "high": round(high, digits), "per": mine["per"]}
        words += f", about {posted(same, mine['currency'])} at full time hours"
    if high >= mine["lowest"] - 1e-9:
        return "enough", words
    if p["edge"] == "From ":
        return None, f"{words}. It does not say how high it goes, so it is not compared"
    return "less", words
