"""Bank directory + indicative pre-screening.

IMPORTANT: every product figure below was taken from a public web page or press release (see `sources`),
checked on AS_OF. They are advertised/campaign figures and can change. Banks do NOT publish their internal
scoring cut-offs, so this module never pretends to know them: the pre-screen combines (a) published product
limits and (b) this platform's own rules + demo model. Each bank makes its own real decision."""
from . import rules

AS_OF = "2026-12-09"

BANKS = [
    {"id": "kapital", "name": "Kapital Bank (Birbank)", "verified": True,
     "product": {"name": "Cash loan", "max_amount": 80000, "max_term": 59, "rate_from": 10.9},
     "notes": ["Pensioners can borrow up to age 73, up to 50,000 AZN (published June 2026)."],
     "sources": ["https://ccl.birbank.az/en/order/GTKR", "https://az.trend.az/azerbaijan/society/4196491.html"]},
    {"id": "abb", "name": "ABB", "verified": True,
     "product": {"name": "Cash loan", "max_amount": 30000, "max_term": 60, "rate_from": 14.0},
     "notes": ["Figures come from a promotional campaign announcement; confirm the current terms with the bank."],
     "sources": ["https://azertag.az/xeber/__abb_den_her_kese_serfeli_kredit-2206499"]},
    {"id": "respublika", "name": "Bank Respublika", "verified": True,
     "product": {"name": "Cash loan", "max_amount": 50000, "max_term": 59, "rate_from": 10.0},
     "notes": ["Rate is the campaign minimum announced 22 Oct 2026 (3-month grace period in that campaign)."],
     "sources": ["https://az.trend.az/business/finance/4237942.html"]},
    {"id": "unibank", "name": "Unibank", "verified": True,
     "product": {"name": "Cash loan", "max_amount": 50000, "max_term": 60, "rate_from": 9.5},
     "notes": ["Figures from the bank's public loan page."],
     "sources": ["https://unibank.az/en/500-azn-kredit"]},
    {"id": "rabitabank", "name": "Rabitabank", "verified": False,
     "product": {"name": "Cash loan", "max_amount": None, "max_term": None, "rate_from": None},
     "notes": ["Offers cash loans; the bank states it assesses financial situation and repayment capacity. Limits not verified."],
     "sources": ["https://rabitabank.com/individual-customer/loan-application-loans/cash-loan"]},
    {"id": "pasha", "name": "PASHA Bank", "verified": False,
     "product": {"name": "Cash loan (salary card holders)", "max_amount": None, "max_term": None, "rate_from": None},
     "notes": ["Offers a cash loan to its salary-card holders, applied for in its mobile app; limits not verified."],
     "sources": ["https://www.pashabank.az/en/ferdi-retail-nagd-kredit"]},
    {"id": "yelo", "name": "Yelo Bank", "verified": False,
     "product": {"name": "Consumer loan", "max_amount": None, "max_term": None, "rate_from": None},
     "notes": ["Publishes general consumer-loan terms; product limits not verified."],
     "sources": ["https://www.yelo.az/site/assets/files/11442/stehlak_kreditl_ri_uzr_umumi_s_rtl_r_compressed.pdf"]},
]
BY_ID = {b["id"]: b for b in BANKS}

# What lending decisions in Azerbaijan are based on - only points backed by a public source.
BASIS = [
    {"title": "Repayment capacity (income vs. payments)",
     "text": "Banks assess the applicant's financial situation and ability to repay. The Central Bank tracks the ratio of "
             "debt payments to income and reports the share of loans above 45%.",
     "sources": ["https://rabitabank.com/individual-customer/loan-application-loans/cash-loan",
                 "https://az.trend.az/business/4235045.html"]},
    {"title": "Credit history and score",
     "text": "The Azerbaijan Credit Bureau issues a credit report that includes a calculated scoring value and rating description.",
     "sources": ["https://acb.az/storage/143/Kredit-Bürosundan-çıxarış.pdf"]},
    {"title": "Collateral (secured loans)",
     "text": "Secured products depend on the pledged asset; for example Bank Respublika's real-estate loan is capped at "
             "70% of the property value.",
     "sources": ["https://bankrespublika.az/en/pages/dasinmaz-emlak-krediti_413"]},
    {"title": "Guarantors",
     "text": "From 10 November a guarantor's total monthly debt payments must stay within a Central Bank limit "
             "(example given: income 1,000 AZN means payments of at most 700 AZN).",
     "sources": ["https://az.trend.az/azerbaijan/society/4244771.html"]},
    {"title": "Remote (online) consumer loans",
     "text": "Customers can ask banks in writing to block remote consumer loans in their name, and approved remote loans "
             "are not paid out instantly.",
     "sources": ["https://docs.rferl.org/az-az-latn/2026/10/02/pdf/33869106/2e1aaacc760c4060b2a97b7022f89737.pdf"]},
]


def prescreen(a: dict, assessment: dict) -> list[dict]:
    decision = assessment["decision"]
    out = []
    for b in BANKS:
        p, reasons = b["product"], []
        if p["max_amount"] is not None and a["loan_amount"] > p["max_amount"]:
            reasons.append(f"Requested amount is above this bank's advertised limit of {p['max_amount']:,} AZN")
        if p["max_term"] is not None and a["term_months"] > p["max_term"]:
            reasons.append(f"Requested term is longer than the advertised maximum of {p['max_term']} months")
        if not b["verified"]:
            status = "unverified"
        elif reasons:
            status = "unlikely"
        elif decision == "APPROVED":
            status = "likely"
        elif decision == "MANUAL_REVIEW":
            status = "possible"
        else:
            status, _ = "unlikely", reasons.append("Platform pre-screen declined this application")
        est = None
        if p["rate_from"] is not None:
            est = round(rules.installment(a["loan_amount"], a["term_months"], p["rate_from"] / 100), 2)
        out.append({"bank_id": b["id"], "name": b["name"], "verified": b["verified"], "status": status,
                    "reasons": reasons, "product": p, "est_monthly_payment": est,
                    "notes": b["notes"], "sources": b["sources"]})
    return out
