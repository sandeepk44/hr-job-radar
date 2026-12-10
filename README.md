# TA Job Radar

A free, self-updating job board for **Talent Acquisition and recruiting roles**:
recruiters, sourcers, executive search, campus / early careers, recruiting operations, employer brand,
agency / RPO recruitment, **recruiting-tech and talent / people analytics** (Talent Engineer, Recruiting Systems,
People Analytics), and **HR roles whose description includes recruitment**.

- **India**: jobs across Indian cities, with a filter for each city.
- **Abroad, visa sponsored**: on-site or hybrid roles outside India that show evidence the *employer* will handle the visa or work permit.
- **Remote from India**: remote roles that accept candidates based in India.

It refreshes every morning at 06:00 IST on GitHub's free servers and publishes a web page you can share with friends. **Running cost: ₹0.**

The resume is optional. Anyone can upload or paste one to get a match % on each job. It is processed only inside their own browser and never uploaded anywhere.

---

## How it works

```
GitHub Actions (daily, free)
   ├─ fetch jobs ─ Adzuna · Jooble · Reed · Himalayas · Remotive · Jobicy · RemoteOK · Arbeitnow
   │              + company careers sites (Greenhouse, Lever, Ashby, SmartRecruiters, Workday,
   │                Workable, Recruitee, Personio)
   │              + open-web search for "visa sponsorship" HR jobs (Tavily or Serper)
   ├─ careers-site discovery: probes employers seen in results + official sponsor registers
   │     for Greenhouse / Lever / Ashby / Workable / Recruitee / SmartRecruiters / Breezy boards
   ├─ keep Talent Acquisition / recruiting-tech roles only (src/classify.py → ta_function)
   ├─ detect posting language + "English is the working language" / "German required" etc.
   ├─ classify: city, country, function, seniority, employment type, work model
   ├─ sponsorship evidence:
   │     posting text ("visa sponsorship available" / "no sponsorship")
   │     + official registers (UK Home Office, Dutch IND, US Dept of Labor H-1B filings)
   │     + country rules (Gulf = employer visa standard, Germany = Blue Card salary)
   │     + salary vs 2026 thresholds (config/visa_rules.json)
   └─ write docs/data/jobs.json  →  GitHub Pages serves docs/index.html
```

No LLM is used, so there are no AI quotas to run out and results are repeatable.

## Sponsorship labels (Abroad tab)

| Label | Meaning | Shown by default |
|---|---|---|
| Sponsorship stated in posting | The ad says visa / work permit / sponsorship is provided | ✅ |
| Employer-sponsored visa is standard here | UAE, Saudi, Qatar, Oman, Kuwait, Bahrain: the employer always applies | ✅ |
| Employer is a licensed visa sponsor | Company is on the UK or Dutch official sponsor register | ✅ |
| Salary meets Blue Card threshold | Germany: any employer can hire through the EU Blue Card at this salary | ✅ |
| Employer has filed H-1B petitions | US: weak signal (lottery) | ✅ |
| Relocation support mentioned | No visa wording | off |
| No sponsorship evidence | — | off |
| Posting excludes sponsorship | "Must have right to work", "no sponsorship" | off |

**HR-specific note (UK):** since July 2025 new Skilled Worker roles generally need degree level (RQF 6). HR officers (SOC 3571) qualify only through the Temporary Shortage List, which ends 31 Dec 2026. HR managers and directors (SOC 1136) need £52,900+. The salary check uses these rules.

---

## Set it up (about 20 minutes, no coding)

### 1. Create the repository
1. Sign in at github.com (create a free account if needed).
2. Click **+ → New repository**. Name it `hr-job-radar` and choose **Public** (needed for free GitHub Pages; the repo holds only job data, no personal info).
3. Click **uploading an existing file**, drag in **everything inside this folder** (including the hidden `.github` folder), and commit.
   *Tip: if your file browser hides `.github`, use GitHub Desktop or `git push` instead.*

### 2. Add free API keys (optional, but strongly recommended)
The tool works without keys (remote boards, Arbeitnow and company boards), but India coverage comes mainly from Adzuna and Jooble.

| Secret name | Where to get it | Free limit |
|---|---|---|
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | developer.adzuna.com → Register | ~250 calls/day (tool uses ≤120) |
| `JOOBLE_API_KEY` | jooble.org/api/about → request key | see Jooble note below |
| `REED_API_KEY` | reed.co.uk/developers/jobseeker | UK jobs |

In the repo: **Settings → Secrets and variables → Actions → New repository secret**, then add each one.

**Jooble note (needed for UAE / Gulf / Africa / APAC coverage).** Jooble runs a separate site per country (`in.jooble.org`, `ae.jooble.org`, `sa.jooble.org` ...), and a key may only work on the site where it was requested. Some reports also say each key has a lifetime limit of about 500 requests. The tool therefore:
- uses at most 2 calls per country per day, and stops a key at 480 calls (counted in `data/jooble_usage.json`);
- reads an optional secret **`JOOBLE_KEYS`** in the form `in=KEY1,ae=KEY2,sa=KEY3,qa=KEY4` (one key per country site);
- otherwise tries `JOOBLE_API_KEY` on every country site.

`health.json → jooble_by_country` shows which country sites worked. To get a key for a country, open that country's `xx.jooble.org/api/about` page (e.g. `ae.jooble.org/api/about`) and fill in the form.

### 2b. Open-web search (optional, recommended)
Searches the web daily for HR jobs that mention visa / work-permit sponsorship, and adds every company careers site it finds to the daily check list (`data/discovered_boards.json`), so coverage grows over time.

| Secret name | Where to get it | Free limit |
|---|---|---|
| `TAVILY_API_KEY` | app.tavily.com → sign up (no card) | 1,000 credits/month; tool uses ≤450 searches/month |
| `SERPER_API_KEY` (alternative) | serper.dev → sign up (no card) | 2,500 searches once; tool uses ≤600/month |

If both are set, Tavily is used. Queries, roles, regions and the monthly cap are in `config/web_search.json`. Jobs found only through search show a "Found by web search" badge; their details come from the search snippet, so open the link before applying.

### 3. Turn on the web page
**Settings → Pages → Build and deployment**: Source **Deploy from a branch**, Branch **main**, folder **/docs** → Save.
Your page will be at `https://<your-username>.github.io/hr-job-radar/`.

### 4. Allow the daily job to save data
**Settings → Actions → General → Workflow permissions** → choose **Read and write permissions** → Save.

### 5. Run it the first time
**Actions** tab → **Daily HR job refresh** → **Run workflow**. It takes about 5–10 minutes (the first run also downloads the sponsor registers). When it turns green, open your Pages URL.

From then on it runs every morning automatically. Share the URL with friends.

---

## Finding jobs that aren't on job boards
Many recruiting jobs are posted only on a company's own careers site and are barely indexed by Google. The tool reaches them three ways:
1. **Careers-site probing** (`src/sources/discovery.py`, no quota): for every employer seen in job results, and every company on the official sponsor registers (Dutch IND first, then US H-1B filers and UK licensed sponsors), it checks whether the company has a Greenhouse, Lever, Ashby, Workable, Recruitee, SmartRecruiters or Breezy board. Found boards are saved in `data/discovered_boards.json` and read in full every day. About 2,500 checks a day; results are cached in `data/probe_cache.json`.
2. **Web search discovery** (Tavily and/or Serper): rotating searches across careers platforms (with visa wording), the open web by region, English-speaking roles in EMEA cities, and careers platforms with no public feed (SuccessFactors, iCIMS, Taleo, Jobvite, Teamtailor and others). Workday and Oracle Cloud careers sites found this way are read directly.
3. **Direct careers-site readers** for Greenhouse, Lever, Ashby, SmartRecruiters, Workday, Oracle Cloud, Workable, Recruitee, Personio and Breezy.

Jobs that are never published (filled by referral or private search) can't be found by any tool.

## Language and English-speaking roles
Every posting gets a detected language (English, German, Dutch, French, Spanish, Arabic, …) and two signals:
- **English-speaking role**: the posting is in English and doesn't require another language, or says English is the working language;
- **X required**: the posting asks for fluent German / Dutch / Arabic / etc.

Filters: *Language*, *English-speaking roles only*, *In EMEA countries where English isn't the first language*, and *Region* (Europe non-English-speaking, Gulf & Middle East, Africa, Asia-Pacific, Australia & NZ, North America, UK & Ireland).

## Using the dashboard
- **Tabs:** All jobs, India, Abroad (visa sponsored) and Remote from India. Each tab shows how many jobs match your current filters.
- **Search box** (press `/` to jump to it) understands two styles:
  - **Plain English**: `senior technical recruiter in Dubai with visa sponsorship posted this week`. Places (cities, countries, regions such as Gulf, Europe, EMEA, APAC), visa words, seniority, remote / hybrid / on-site, contract / full-time / internship, dates ("today", "this week", "last 3 days"), language ("english-speaking", "no German required"), recruiting function (sourcing, campus, people analytics, executive search, agency) and "no agencies" / "with salary" are recognised and shown as removable chips; other words are matched as keywords. "Search the exact words instead" turns this off. If nothing matches, the site suggests which part to drop.
  - **Boolean**: `"talent acquisition" AND (Riyadh OR Dubai) NOT agency`, `title:sourcer OR title:researcher -intern`. Operators AND, OR, NOT, brackets, "quoted phrases", `-word`, and fields `title:` `company:` `city:` `country:` `function:` `lang:`.
- **Shortcuts:** one click for common views: visa stated or standard, English-speaking roles in non-English EMEA, Gulf & Middle East, posted this week, senior & leadership, recruiting tech & analytics.
- **Filters panel:** location (region, country, city), visa evidence, language, recruiting function, seniority, job type and work model, date posted, salary and agencies. Every active filter appears as a chip above the results; click × to remove it.
- **The visa stamp** on each job abroad shows the strength of the evidence (see "How it works" on the site).
- **Logo:** click "TA Job Radar" at any time to start over. It clears the search and all filters; saved jobs, hidden jobs and your resume are kept.
- **Saved, Hide, Copy link, Export, Draft outreach** work as before; everything personal stays in your own browser.

## Customising
- `config/search.json`: search terms, countries queried, daily call budgets, and the `discovery` section (probe budget, which sponsor registers to probe and how many names).
- `config/companies.json`: company career boards to watch. After each run, `docs/data/health.json` lists boards that failed (wrong slug), so fix or remove them there. To find a slug, open the company's jobs page: `boards.greenhouse.io/<slug>`, `jobs.lever.co/<slug>`, `jobs.ashbyhq.com/<slug>`.
- `config/visa_rules.json`: thresholds. **Update every January** (Germany's 2027 figures are already included; the Netherlands publishes in December).
- `src/classify.py`: which titles count as HR, and the sponsorship phrases.
- US sponsor data comes from the Department of Labor's quarterly LCA (H-1B) disclosure files, downloaded monthly. If that stops working, set a repository **variable** `US_H1B_URLS` to the current `LCA_Disclosure_Data_FY....xlsx` link from dol.gov/agencies/eta/foreign-labor/performance, or put a CSV (employer name in column 1) in `data/sponsors/manual/us_h1b.csv`. The same works for `uk_*.csv` / `nl_*.csv`.

## Checking health
`https://<you>.github.io/hr-job-radar/data/health.json` shows, per run: each source (fetched / kept / error), each company board, sponsor register status and job counts.

## Limits (by design)
- No LinkedIn, Naukri, Indeed or Glassdoor scraping (their terms forbid it). Job volume depends on the free APIs above.
- Sponsorship labels are evidence, not guarantees, and not legal advice. Always confirm with the employer.
- Register matching is by company name. Large groups have many legal entities, so check the "Register match" line in Details.
- GitHub may start the daily run late when it's busy. A step in the workflow keeps the schedule from being auto-disabled.

## Run locally (optional)
```bash
pip install -r requirements.txt
python -m pytest -q tests
python src/main.py                 # keys read from environment variables if set
cd docs && python -m http.server   # open http://localhost:8000
```
