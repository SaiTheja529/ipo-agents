# ipo-agents

Multi-agent research on Indian IPOs that are open today. It ranks them and shows a
verified quote and link for every point. **It is a research aid, not investment advice.**

## How the agents work

    scout ──> evaluate (one per IPO, in parallel) ──> chair ──> report
                 rhp ─┬─ financials extractor ─┐
                      ├─ valuation extractor  │
                      ├─ offer extractor      ├─> checker + gap filler ─> scorer
                      ├─ demand extractor     │
                      └─ red-flag extractor  ─┘

| Agent | Uses AI | Job |
|---|---|---|
| Scout | no | Loads the IPO list, keeps those open today |
| RHP reader | no | Finds the RHP PDF on SEBI / NSE / BSE, checks it names the company, picks pages per section |
| Five extractors | yes | Copy numbers (and red flags) with an exact quote and link. They never judge the numbers |
| Checker | no | Keeps a number only if its quote is on the cited page and contains it; converts units to ₹ crore; leaves a number unknown if two sources differ by over 5% |
| Gap filler | per search | Targeted searches for key facts still missing: at most 2 rounds of 3, demand first |
| Scorer | no | Fixed rules turn numbers into points; red flags block a pick; sets confidence and stage |
| Chair | once | Writes the case for and against the top pick, from proven facts only |

**What the score predicts:** a listing above the issue price. Mainboard IPOs only.

**Score** (`ipo_agents/scoring.py`): demand 40, financials 25, valuation 20, offer 15
(starting weights). Each part averages rules such as "QIB 50× or more = full marks" or
"P/E at 0.7× peers or less = full marks". A part with no proven numbers is left out, not
given half marks. GMP is shown but not scored (SEBI advisory, 23 Nov 2026).

**Pick:** score 60+, at least medium confidence (enough of the 11 key facts proven) and no
proven red flag. Before the last day of bidding, results are marked provisional.

## Back-test

Checks whether the score would have picked IPOs that listed above their issue price
(listing-day close).

### 1. Build the history file

Save one or more tables of past IPOs as CSV or tab-separated text ("seed" files). For
example: a downloaded dataset, or a yearly IPO subscription and listing table copied from
a web page into a spreadsheet (check that site's terms). Then:

    python main.py --build-history --seed 2018-2021.csv --seed 2022-2026.tsv

- Columns are recognised by common names (Company Name, Opening Date, Listing Date, Issue
  Price, QIB (x), NII/HNI, Retail/RII, Total, Close Price on Listing, % Gain / Loss, Issue
  Amount). The report lists what it matched; name anything else with
  `--map "Their Column=listing_date"`.
- Mainboard only; 2018 onwards by default (`--years 2020-2025` to change).
- Listing prices are cross-checked against NSE's official daily price files (downloaded
  once into `data/nse_cache/`, about one small file per listing date). Companies NSE no
  longer lists keep the seed's price. `--no-nse` skips this.
- Writes `data/history.csv` (refuses to overwrite without `--force`) and a build report
  in `reports/`.

### 2. Add facts from past RHPs (costs AI calls)

    python main.py --rhp-facts data/history.csv --limit 20     # try a small batch first
    python main.py --rhp-facts data/history.csv                # then the rest

- Finds each IPO's RHP in SEBI's list "Red Herring Documents filed with ROC" (same company
  name, filed within 90 days before listing), downloads it and reads its text.
- Runs the financials, valuation, offer and red-flag extractors with the same proof check
  as live runs. **Web search is switched off**: pages about past IPOs mention how they
  listed. Only empty columns are filled; values from your seed files are kept.
- Shows the cost (up to 4 AI calls per IPO; no web searches) and asks before spending
  (`--yes` skips the question). Each finished IPO is cached in `data/rhp_cache/`, so a
  rerun or a crash never pays twice.
- Writes `data/history_proof.csv` (quote and RHP page link for every value), a coverage
  report and a spot-check sheet of 15 random IPOs in `reports/`. Check that sheet by hand
  before trusting the back-test.
- Scanned RHPs (images, no text) are reported as "scanned" and left blank.
- An RHP prints the issue price and the company's own P/E as blanks ("[●]") because the
  price band is set later, so the P/E column usually stays empty.

### 3. Run the back-test

    python main.py --backtest data/history.csv --parts demand    # demand facts only
    python main.py --backtest data/history.csv                   # all parts

You can also fill `data/history_template.csv` by hand: **use only what was known by the
close of bidding** (RHP, final-day subscription). Do not fill it from web searches about
past IPOs: those return articles about how the IPO listed, and the test would cheat. At
least 30 rows are needed, over 100 is better.

It fits the part weights on the older 75% of IPOs and tests them on the most recent 25%
against "apply to every IPO" and "apply only if QIB > 10×". The report is saved in
`reports/`. To use the fitted weights in live runs, add `--save` (writes
`data/weights.json`; delete it to go back to the starting weights). Weights from a
`--parts` run are never saved, because live runs score every part. Only the weights are
fitted, not the thresholds inside the rules.

## Run it

    python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python main.py --demo            # offline, invented companies, no keys
    python -m pytest -q

For a real run:

1. `cp .env.example .env` and add a Tavily API key.
2. The model is **GPT-6 Luna**. By default it is called through Amazon Bedrock: create a
   Bedrock API key and put it in `OPENAI_API_KEY`. `.env.example` also shows how to use
   OpenAI's own API instead.
3. Fill `data/ipos.csv`. `price` is the upper band; `gmp` and `previous_gmp` are optional:

       name,segment,open_date,close_date,price,gmp,previous_gmp
       Example Company Ltd,Mainboard,2026-12-09,2026-12-11,100,12,9

4. `python main.py --csv data/ipos.csv`

Each IPO costs up to 18 searches and 11 model calls (usually fewer), plus 1 model call
per run. The RHP PDF download is free.

## Web app

A local React app ("Proof desk") shows today's active IPOs, runs the research with live
progress, and presents the verdict with a stamped quote and link for every claim.

    pip install -r requirements.txt
    cd web && npm install && npm run build && cd ..
    python serve.py                  # then open http://127.0.0.1:8000

It listens on 127.0.0.1 only, so it is not reachable from the network. Switch on
**Demo mode** to try it free with invented companies. With demo mode off, pressing
the research button spends Tavily searches and AI calls (the button shows how many).
Each run is saved in `reports/` as `.json` and `.md`, and listed under "Earlier research".

For frontend work, run `python serve.py` and `cd web && npm run dev` together; the dev
server forwards `/api` calls to the Python server.

## Reading a GMP website

`python main.py --url <page>` reads an HTML table with Company, Price, GMP, Open and
Close columns. It checks robots.txt, but **you must also check the site's terms**:
for example, ipomarket.in forbids scraping without written permission. It reads
ipowatch.in's layout (one date-range column, Status and Trend columns) and keeps only
IPOs marked Open whose dates include today. It cannot read tables built by JavaScript.

SEBI's advisory of 23 Nov 2026 says GMP is unofficial, unverified and unregulated, and
asks for its publication to stop across the securities market. Keep this tool and its
reports private; do not host them as a public website or share them as tips.

## Limits

- The checker proves a page contains the quote and the number. It cannot tell whether
  the page is right, or whether the AI put a number under the right heading (for
  example last year's revenue as this year's).
- Subscription figures come from web pages, not straight from NSE/BSE: their pages are
  built with JavaScript and their data feeds refuse automated reading.
- When the RHP cannot be found or read, all facts come from web pages; each IPO says
  which was used.
- Rule thresholds are reasoned, not fitted. Past results do not guarantee future ones.

## Deploy on EC2 (Ubuntu, t3.small)

1. Security group: allow SSH from your IP only. No other inbound ports are needed.
2. The IAM user behind your Bedrock API key needs `bedrock:InvokeModel` on the
   `global.openai.gpt-6-luna` inference profile and on
   `arn:aws:bedrock:ap-south-1:<account-id>:project/default`. No instance role is needed.
3. Keep `.env` on the server readable only by you (`chmod 600 .env`).
4. Copy the project and build it:

       scp -i key.pem ipo-agents.zip ubuntu@<ip>:~
       ssh -i key.pem ubuntu@<ip>
       sudo apt update && sudo apt install -y docker.io unzip
       unzip ipo-agents.zip && cd ipo-agents
       cp .env.example .env && nano .env
       sudo docker build -t ipo-agents .

5. Run it:

       sudo docker run --rm --env-file .env \
         -v "$PWD/data:/app/data" -v "$PWD/reports:/app/reports" \
         ipo-agents --csv data/ipos.csv

The `global.` model profile can process requests in AWS Regions outside India.

**Cost:** OpenAI models on Bedrock are third-party models. Check in AWS Billing that
your credits cover them before running often.
