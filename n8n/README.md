# n8n workflow · Urban Company Discovery Engine

This is the n8n workflow behind the collection run. It collected 5,087 public posts about Urban Company from 10 sources, kept 4,503 after removing duplicates, sent a sample of 1,000 home-service posts to Gemini for labelling (892 labelled posts were saved), and wrote everything to a Google Sheet. That run is the data the dashboard starts with: `scripts/import_n8n_seed.py` turned the sheet into `data/records.csv` and `data/coded.csv`.

| File | What it is |
|---|---|
| [`uc-discovery-engine.json`](uc-discovery-engine.json) | The workflow itself (35 nodes and 2 notes), with my keys and logins taken out. Import it into n8n to open every node, prompt and line of code. |
| [Results sheet from the run](https://docs.google.com/spreadsheets/d/1kHheKEPXmuiPNiS-vCB7StV32p21ZbLIKAv6Rw9E19Y/edit) | What one run produces, all six tabs (view only). |
| `workflow-canvas.png` | The canvas, for a quick look without opening n8n. |
| `clean_workflow.py` | The script I ran on the n8n download before committing it (see [What was taken out](#what-was-taken-out)). |

![The workflow on the n8n canvas](workflow-canvas.png)

---

## What happens in one run

The canvas reads left to right in three rows. Everything that can be checked by code is done in code; Gemini (`gemini-3.8-flash`) is used in three places only, and code checks each of its answers.

| Stage | Nodes | What happens |
|---|---|---|
| **1. Setup** | Manual Trigger → Your keys → Settings → Setup & Config Check → Check Sheet Access | **Settings** holds the brief: research goal, metric definition, constraints, the metric-tree themes, search seeds and limits. **Setup & Config Check** stops the run if a key is missing, and **Check Sheet Access** stops it if the sheet can't be opened, both in the first minute, before any search is used. |
| **2. Plan and collect** | Research Agent → Parse Research Plan → Trustpilot Reviews (Apify) → Download Investor Reports → Extract Report Text → Collect All Sources | **Research Agent** (Gemini) writes the search queries for YouTube, Reddit and Google: India only, no InstaHelp. **Parse Research Plan** adds the fixed Reddit seed queries from Settings. Trustpilot reviews come through Apify (optional). Four of Urban Company's public PDFs on NSE (three shareholder letters and an earnings-call transcript) are downloaded and turned into text. **Collect All Sources** then calls every other source in one step: Play Store reviews (SerpApi), App Store reviews (Apple's public feed, India store), YouTube videos and comments (YouTube Data API), and Reddit, Google, complaint sites, social media and Quora (Google through SerpApi). Each source runs on its own, so one failure never stops the others. |
| **3. Clean** | Standardize Data → Remove Duplicates → Validate & Enrich → Save Raw Data → Clean & Prepare | Puts all sources in one format. Reviewers' names are not kept; emails, phone numbers and booking IDs are replaced. Duplicates are removed by post ID and by near-identical text (85% word overlap). Each post is marked Valid or excluded (InstaHelp, outside India, under 25 characters, older than 365 days) and saved to tab 5. **Clean & Prepare** keeps up to 1,000 home-service posts, taking sources in turn so no source dominates, with 1–2 star store reviews capped at 25%. |
| **4. Label and check** | AI Tagging Agent → Parse Tags → Save Tagged Data | **AI Tagging Agent** (Gemini) labels each post in batches of 60: up to 3 metric-tree themes, who is speaking, return status and timing, whether something went wrong, what they used instead, answers to the 8 research questions, and a word-for-word quote. **Parse Tags** takes source, link, date and rating from the data (never from the AI), checks every quote against the post, and corrects labels that break the rules. For example, a redo, refund or InstaHelp booking doesn't count as a repeat, and only a customer's own bookings get a return status. Every correction is logged. Saved to tab 2. |
| **5. Analyse** | Group by Themes → Count Unique Evidence → Generate Insights → Evidence Validation → Compare Opportunities → Rank & Prioritize → Create Final Report → Save Summary / Save Opportunities / Save Evidence Log | **Count Unique Evidence** corrects for bias: store reviews are re-weighted to match the public ratings (Play Store 4.7, App Store 4.8), complaint-site posts are capped, every source counts equally, and no post counts more than 5 average posts. It also counts "silent churners": posts where nothing went wrong but the repeat was still lost. **Generate Insights** (Gemini) writes an insight and a "How might we" for each theme and answers the 8 research questions. **Evidence Validation** rejects any made-up post ID or paraphrased quote. **Compare Opportunities** scores each theme on six criteria (out of 30), caps addressability by the theme's lever, and flags any idea that mentions discounts, memberships, price changes or professionals' pay. The top 3 picks must stay within the brief. The report goes to tabs 1, 3 and 4. |

**Rules the workflow follows:** customers in India only. InstaHelp is left out. Redos, warranty and refund bookings don't count as repeat bookings. No ideas based on discounts, coupons, memberships, prices or professionals' pay.

**What you get in the sheet**

| Tab | Contents |
|---|---|
| 1 Summary | Data analysed, bias correction, answers to the 8 research questions, top opportunities, emerging themes, segment comparison, next steps |
| 2 Feedback Analysis | Every labelled post with its labels and its checked quote |
| 3 Opportunities | Every theme ranked, with its six scores and the reason for its rank |
| 4 AI Evidence Log | A: sources, volume and bias checks · B: 70 golden-set posts to label by hand (50 tuning, 20 held-out) · C: every AI output that was accepted, flagged, rejected or corrected |
| 5 Raw Data | Everything collected, with its status |
| 6 Golden Set Score | Formulas only: agreement and Cohen's kappa between the hand labels in tab 4 part B and Gemini's |

---

## Open it in n8n (no keys needed)

1. Download [`uc-discovery-engine.json`](uc-discovery-engine.json) (on GitHub, click **Download raw file**).
2. In n8n, create a new workflow, open the **⋯** menu and choose **Import from File**. You can also copy the JSON and paste it onto the canvas. (Import from URL no longer exists in n8n 3.0.)
3. Click any node to see its settings, prompt or code. The two notes on the canvas (Setup Guide and Goal) explain the workflow in short.

## Run it yourself (optional, about 20–25 minutes)

1. **Results sheet.** Open the [results sheet](https://docs.google.com/spreadsheets/d/1kHheKEPXmuiPNiS-vCB7StV32p21ZbLIKAv6Rw9E19Y/edit) and choose **File → Make a copy**. In your copy, delete rows 2 and below in tabs 1 to 5. Leave tab 6 as it is, because it is all formulas. Paste your copy's link into `sheet_url` in the **Your keys** node.
2. **Keys.** In **Your keys**, replace the placeholders with:
   - a SerpApi key (free at serpapi.com: 250 searches a month; one run uses up to 52)
   - a YouTube Data API key (free in Google Cloud console)
   - optional: an Apify token (free at apify.com) for full Trustpilot reviews from India. Leave the placeholder to skip Trustpilot; its reviews then come only through Google search.
3. **Gemini.** The 3 **Gemini Model** nodes use n8n's AI credits; one run uses about $0.80 to $1.00 of them. If a node shows **No credits**, get a free key at aistudio.google.com/apikey, choose **Create new credential** in the node, paste it and pick it in all 3 Gemini nodes.
4. **Google Sheets.** Open **Check Sheet Access**, sign in with the Google account that owns your copy of the sheet, then pick the same login in the 5 **Save** nodes.
5. **Run.** Click **Execute workflow**. If the sheet, the keys or Gemini are not set up, the run stops in the first minute, before any search is used.

After the run, label the 70 golden-set posts in tab 4 part B (Your Theme, Your Return Status, Your Speaker). Tab 6 works out agreement and Cohen's kappa by itself. (For this project the golden set is in the Python engine, on 20 posts: `data/golden_labels.csv`, so tab 6 of the results sheet is empty.)

Tip: leave the timeout off in Workflow settings. The n8n Trial plan cuts any timeout to 3 minutes.

---

## What was taken out

The file in this folder is not my working copy. Before committing it I ran:

```bash
python -I n8n/clean_workflow.py ~/Downloads/uc-discovery-engine.json
```

| Taken out | Replaced with |
|---|---|
| My SerpApi, YouTube and Apify keys in the Your keys node | `PASTE_YOUR_..._HERE` placeholders. Setup & Config Check treats these as empty, so the run stops at once until real keys are pasted. |
| The link to my results sheet in `sheet_url` | `PASTE_YOUR_GOOGLE_SHEET_LINK_HERE`. Your run needs a sheet you can edit, so it can't write to mine. |
| The link to my Google Sheets login in the 6 Google Sheets nodes. n8n never puts the login itself in a download, but the file names it. | Nothing: you sign in with your own account |
| The workflow ID, version ID and n8n instance ID | Removed |

The Gemini nodes keep their setting to use n8n's own AI credits, which holds nothing personal. Expressions that read a key from the Your keys node are unchanged, so the workflow works once you paste your own keys. Step 1 of the Setup Guide note points here. Apart from that, every node, prompt, line of code and connection is exactly as it ran.

The script prints every change it makes and lists anything else that looks like a key, so the file can be checked by hand before it goes on GitHub.

## n8n and the Python engine

The discovery engine in this repo (`run.py`) runs every step without an n8n account, so it can be re-run, tested and shared. It imports the n8n run as seed data, maps its free-text answers onto the codebook, and re-checks every label with the code gates. See steps 2 and 3 of "How I built it" in the [main README](../README.md).
