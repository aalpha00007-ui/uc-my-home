# n8n workflow · Urban Company Discovery Engine

This is the n8n workflow behind the first collection run (21–24 Nov 2026). It collected 5,087 public posts about Urban Company from 10 sources, kept 4,503 after removing duplicates, had Gemini label a sample of 1,000 home-service posts, and wrote everything to a Google Sheet. That run is the data the dashboard starts with: `scripts/import_n8n_seed.py` turned the sheet into `data/records.csv` and `data/coded.csv`.

| File | What it is |
|---|---|
| `uc-discovery-engine.json` | The workflow itself, with my keys and personal details taken out. Import it into n8n to open every node. |
| `workflow-canvas.png` | The canvas, for a quick look without opening n8n. |
| `clean_workflow.py` | The script I ran on the n8n download before committing it (see [What was taken out](#what-was-taken-out)). |

![The workflow on the n8n canvas](workflow-canvas.png)

---

## What happens in one run

The canvas reads left to right in three rows.

| Stage | Nodes | What happens |
|---|---|---|
| **1. Setup** | Manual Trigger → Your keys → Settings → Setup & Config Check → Check Sheet Access | Reads the keys and the run settings (number of searches, limits). If a key, the sheet or Gemini is not set up, the run stops here, in the first minute, before any search is used. |
| **2. Plan and collect** | Research Agent (Gemini) → Parse Research Plan → Trustpilot Reviews (Apify) → Download Investor Reports → Extract Report Text → Collect All Sources | Gemini writes the research plan for the run. Trustpilot reviews come through Apify (optional). Urban Company's shareholder letters and earnings calls are downloaded and turned from PDF into text. Every other source is collected in one step: Play Store, App Store, Reddit, Google Search, YouTube comments, social media, Quora and complaint sites. |
| **3. Clean** | Standardise Data → Remove Duplicates → Validate & Enrich → Save Raw Data → Clean & Prepare | Puts every post in one format, removes duplicates, personal details, InstaHelp posts and posts from outside India, and saves everything to tab 5. Clean & Prepare keeps up to 1,000 home-service posts for labelling. |
| **4. Label and check** | AI Tagging Agent (Gemini) → Parse Tags → Save Tagged Data | Gemini tags every post: why the customer did or didn't come back, what they used instead, and their answers to the 8 research questions. Code then checks every label and every quote against the original post, and the result goes to tab 2. |
| **5. Analyse** | Group by Themes → Count Unique Evidence → Generate Insights (Gemini) → Evidence Validation → Compare Opportunities → Rank & Prioritise → Create Final Report → Save Summary / Save Opportunities / Save Evidence Log | Groups posts into themes, corrects for bias (unhappy customers post more), checks Gemini's insights against the evidence and ranks the opportunities Urban Company can act on. The report is split across tabs 1, 3 and 4. |

**Rules the workflow follows:** customers in India only. InstaHelp is left out. Redos, warranty and refund bookings don't count as repeat bookings. No ideas based on discounts, coupons, memberships, prices or professionals' pay.

**What you get in the sheet**

| Tab | Contents |
|---|---|
| 1 Summary | Answers to the 8 research questions and the top opportunities |
| 2 Feedback Analysis | Every labelled post with its tags |
| 3 Opportunities | Ranked opportunities with their scores and reasons |
| 4 AI Evidence Log | Sources, bias checks, quality checks, and 70 posts to check by hand (part B) |
| 5 Raw Data | Everything collected |
| 6 Golden Set Score | Agreement and Cohen's kappa between my hand labels and Gemini's |

---

## Open it in n8n (no keys needed)

1. Download `uc-discovery-engine.json` (open the file on GitHub, then **Download raw file**).
2. In n8n, create a new workflow, open the **⋯** menu and choose **Import from File**. You can also copy the JSON and paste it onto the canvas. (Import from URL no longer exists in n8n 3.0.)
3. Click any node to see its settings, prompts and code. Nodes that need a login show a warning until you add your own; that is expected.

## Run it yourself (optional, 20–35 minutes)

1. **Results sheet.** Make your own copy of the empty results sheet (File → Make a copy): TEMPLATE_SHEET_LINK. Paste your copy's link into `sheet_url` in the **Your keys** node. The sheet needs the six tabs above with their headers in row 1, which the copy already has.
2. **Keys.** In **Your keys**, paste:
   - a SerpApi key (free at serpapi.com: 250 searches a month; one run uses up to 98)
   - a YouTube Data API key (free in Google Cloud console)
   - optional: an Apify token (free at apify.com) for full Trustpilot reviews from India. Leave it empty to skip Trustpilot.
3. **Gemini.** Pick a Gemini login in all 3 **Gemini Model** nodes. New n8n accounts come with some free AI credits (about $0.80 to $1.00). If a node shows no credits, get a free key at aistudio.google.com/apikey, choose **Create new credential** in the node, paste it and pick it in the other two Gemini nodes as well.
4. **Google Sheets.** Open **Check Sheet Access**, sign in with the Google account that can edit your copy of the sheet, then pick the same login in the 5 **Save** nodes.
5. **Run.** Click **Execute workflow** and wait 20 to 35 minutes. If the sheet, the keys or Gemini are not set up, the run stops in the first minute, before any search is used.

After the run, label the 70 golden-set posts in tab 4 part B (Your Theme, Your Return Status, Your Speaker). Tab 6 works out agreement and Cohen's kappa by itself; there is no need to run the workflow again.

Tip: leave the timeout off in Workflow settings. The n8n Trial plan cuts any timeout to 3 minutes.

---

## What was taken out

The file in this folder is not my working copy. Before committing it I ran:

```bash
python -I n8n/clean_workflow.py ~/Downloads/uc-discovery-engine.json
```

| Taken out | Replaced with |
|---|---|
| My SerpApi, YouTube and Apify keys in the Your keys node, and any key inside a URL or header | `PASTE_YOUR_..._HERE` placeholders |
| Links to my saved n8n logins (Gemini, Google Sheets). n8n never puts the keys themselves in a download, but the file does name the logins. | Nothing: you pick your own login in each node |
| The link to my Google Sheet | `PASTE_YOUR_GOOGLE_SHEET_LINK_HERE` |
| Email addresses, pinned test data, the n8n instance ID and sharing details | Removed |

Expressions that read a key from the Your keys node are left as they are, so the workflow works as soon as you paste your own keys. The script prints every change it made and lists anything else that looks like a key, so the file can be checked by hand before it goes on GitHub.

## Why the project moved on from n8n

On 26 Nov 2026 I moved the discovery engine to the Python pipeline in this repo (`run.py`), so every step can be re-run, tested and shared without an n8n account. The n8n run was imported as seed data, its free-text answers were mapped onto the codebook, and the code quality gates re-checked every label. See steps 2 and 3 of "How I built it" in the [main README](../README.md).
