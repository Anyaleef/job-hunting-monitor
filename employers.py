WD = {
    "Intel": "intel.wd1/External",
    "NVIDIA": "nvidia.wd5/NVIDIAExternalCareerSite",
    "Broadcom": "broadcom.wd1/External_Career",
    "Marvell": "marvell.wd1/MarvellCareers",
    "Jabil": "jabil.wd5/Jabil_Careers",
    "KLA": "kla.wd1/Israel",
    "Applied Materials": "amat.wd1/External",
    "Philips": "philips.wd3/jobs-and-careers",
    "Medtronic": "medtronic.wd1/MedtronicCareers",
    "GE HealthCare": "gehc.wd5/GEHC_ExternalSite",
}


def wd(name):
    host, site = WD[name].split("/")
    root = "https://" + host + ".myworkdayjobs.com"
    return (
        root + "/en-US/" + site,
        root + "/wday/cxs/" + host.split(".")[0] + "/" + site,
    )


EIGHT = {
    "Amdocs": "jobs.amdocs.com",
    "Qualcomm": "careers.qualcomm.com",
    "Microsoft": "apply.careers.microsoft.com",
}
PAGES = {n: wd(n)[0] + ("?q=Israel" if n != "KLA" else "") for n in WD}
PAGES.update(
    {n: "https://" + host + "/careers?location=Israel" for n, host in EIGHT.items()}
)
PAGES.update(
    {
        "Apple": "https://jobs.apple.com/en-il/search?location=israel-ISR",
        "Elbit Systems": "https://elbitsystemscareer.com/jobs/",
        "IAI": "https://jobs.iai.co.il/students/",
        "Plasan": "https://career.plasan.com/",
        "ADAMA": "https://careers.adama.com/search/?q=&locationsearch=Israel",
        "Google": "https://www.google.com/about/careers/applications/jobs/results/?location=Israel",
        "Amazon": "https://www.amazon.jobs/en/search?country=ISR",
        "ZIM": "https://www.zim.com/careers/job-opportunities?location=IL",
        "Plus500": "https://careers.plus500.com/",
        "IBM": "https://www.ibm.com/us-en/careers/search?field_keyword_05%5B0%5D=Israel",
        "SAP": "https://careers.sap.com/go/SAP-Jobs-in-Israel/851401/",
        "Check Point": "https://careers.checkpoint.com/index.php?a=search&fa%5B%5D=country_ss%3AIsrael&module=cpcareers&q=&sort=",
        "Wix": "https://careers.wix.com/positions",
        "monday.com": "https://monday.com/careers/",
        "Mobileye": "https://careers.mobileye.com/jobs",
        "Israel Electric Corporation": "https://careers.iec.co.il/",
    }
)
PAGES.update(
    {
        "Tower": "https://careers.towersemi.com/search-jobs/",
        "Flex": "https://flextronics.wd1.myworkdayjobs.com/en-US/Careers?Location_Country=084562884af243748dad7c84c304d89a",
        "Rafael": "https://career.rafael.co.il/",
    }
)


# Workday uses different filter keys by tenant. A keyword search is only
# a starting point where no stable country facet is available.
for employer, keyword in {
    "Intel": "Haifa",
    "KLA": "student",
    "Medtronic": "Yoqneam",
    "Philips": "Haifa",
    "GE HealthCare": "Haifa",
    "NVIDIA": "Yokneam",
    "Applied Materials": "Migdal",
}.items():
    PAGES[employer] = wd(employer)[0] + "?q=" + keyword
PAGES["Marvell"] = wd("Marvell")[0] + "?Country=084562884af243748dad7c84c304d89a"
PAGES["Jabil"] = wd("Jabil")[0] + "?Location_Country=084562884af243748dad7c84c304d89a"


def endpoint(name):
    if name in EIGHT:
        host = EIGHT[name]
        return (
            "https://"
            + host
            + "/api/pcsx/search?domain="
            + host.split(".", 1)[1].removeprefix("careers.")
            + "&location=Israel&start=0",
            None,
        )
    if name == "Amazon":
        return (
            "https://www.amazon.jobs/en/search.json?country=ISR&offset=0&result_limit=10",
            None,
        )
    return PAGES[name], None
