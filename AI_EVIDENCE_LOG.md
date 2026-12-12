# AI Evidence Log · Urban Company repeat bookings

The discovery engine read 4,503 public posts. Gemini labelled 892 of them, 875 labels passed the code checks, and
code, not the AI, produced every number in the deck. The labels are reliable for which posts count and who is
speaking (95 to 100% agreement with the checked labels) and weak on why customers come back (33% on theme). So the
posts set the scope, and the survey carries the finding about why customers don't come back. In My Home, a small model
trained inside the app reads the customer's own words; code checks every answer and builds every date.

| What | Link |
|---|---|
| Discovery engine (live) | [uc-discovery.streamlit.app](https://uc-discovery.streamlit.app) |
| My Home, the MVP (live) | [uc-my-home.streamlit.app](https://uc-my-home.streamlit.app) |
| Code, codebook, labelled data and evals | [github.com/aalpha00007-ui/uc-my-home](https://github.com/aalpha00007-ui/uc-my-home) |

## Sources and volume analysed

An n8n workflow collected 5,087 public posts from ten sources, India only, looking back 365 days. After duplicates
were removed, 4,503 were unique.

| Source | Unique posts | Candidates | AI-labelled | Passed checks | In scope | Customer posts | Core evidence |
|---|---|---|---|---|---|---|---|
| YouTube comments | 1,775 | 617 | 202 | 202 | 63 | 54 | 47 |
| Play Store reviews | 1,539 | 1,120 | 200 | 190 | 179 | 178 | 103 |
| App Store reviews | 494 | 422 | 201 | 196 | 187 | 187 | 91 |
| Shareholder letters, earnings calls | 214 | 214 | 31 | 31 | 15 | 0 | 0 |
| Trustpilot | 157 | 82 | 68 | 66 | 66 | 66 | 65 |
| Reddit (site searches) | 99 | 93 | 61 | 61 | 43 | 41 | 36 |
| Google Search results | 90 | 84 | 65 | 65 | 3 | 2 | 2 |
| Social media | 86 | 76 | 57 | 57 | 15 | 12 | 9 |
| Complaint sites | 39 | 36 | 7 | 7 | 6 | 6 | 5 |
| Quora | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **4,503** | **2,754** | **892** | **875** | **577** | **546** | **358** |

**Dropped in code before any AI:** 915 posts too short to read, 633 older than the lookback, 192 about InstaHelp (the
brief excludes it) and 9 from outside India. That left 2,754 home-service candidates.

**How many were labelled:** Gemini labelled 892 of the 2,754 candidates, a sample drawn in the n8n run. The engine's
own script (run.py) can label every candidate.

**Posts about booking again:** 358 customer posts say whether the customer booked again, where they went instead, or
give a reason tied to booking again. The other relevant posts are customer feedback without that signal.

**Company documents:** shareholder letters and earnings calls are used only for context, such as segment sizing. None
of them counts as a customer post.

**What the collection missed:** Reddit was reached only through Google searches restricted to reddit.com, so it gave
99 posts. The app stores return recent reviews only, so the store reviews cover about six weeks. Quora gave 10 posts
and none was labelled.

**Personal data:** no author names were stored. All posts are public, and the quotes shown are customers' own words.

## How the engine works

Code does the collecting, filtering and counting; Gemini only labels single posts, and every label must pass three
code checks before it is counted. No number on the dashboard, in My Home or in the deck was written by a model.

| Step | Done by | Result |
|---|---|---|
| 1. Collect | n8n workflow, 10 sources | 5,087 posts |
| 2. Clean and filter | Code | 4,503 unique; 2,754 home-service candidates |
| 3. Label | Gemini: 16 fields and a quote per post | 892 labels |
| 4. Check | Code: allowed values, exact quote, logic | 875 pass, 17 rejected |
| 5. Count and score | Code | Every number on the dashboard and in the deck |
| Human checks | Me | 20-post golden set, 2 corrections, and the brief applied to the ranking |

Any count can be opened down to its posts: the dashboard's Browse posts tab lists each post with its labels and quote.

**Where AI was used, and what it may not do**

| Step | Model | What the AI does | What it may not do |
|---|---|---|---|
| Label posts | Gemini, in the n8n workflow (the labels behind every count); the engine's own prompt (engine/label.py) is scored on the same golden set | Codes each post on 16 fields and copies a word-for-word quote | Use a value outside the codebook, paraphrase a quote, guess a city, age or household |
| Map free-text answers from the n8n run | Claude, in session (seed data only) | Mapped 439 free-text answers in 5 fields onto the codebook | Change a label without a logged mapping (the mapping is in the repo and on the dashboard) |
| Ask the engine (dashboard) | Gemini, Lite model first | Answers a question from retrieved posts | Write numbers, make a claim without a quote found in a post, answer off-topic questions |
| Read the customer's own words (My Home) | Small text model trained inside the app (scikit-learn), no API key | Says what each short run of words is about: an appliance, the deep clean, pest control, pests, pets, kids, renting or owning, hard water, frying | Write a date (rules read dates), pass an answer the code checks reject, or fill in anything the customer can't see and change |
| Code, write-ups and drafts | Claude, as a coding assistant | Wrote code and text with me, drafted the golden-set labels I then checked, proposed 2 InstaHelp corrections | Produce a figure: every figure comes from code |

## How themes are found and opportunities are compared

**Codebook.** Every post gets the same 16 fields, and every field takes one value from a fixed menu. The fields answer
the eight research questions written from the brief: what customers expect after a job, how they decide a job is
needed, who they turn to next, why they book again or don't, what they do away from the app, how customers who came
back differ from those who didn't, which category, city and household they belong to, and what they still need. A
theme, such as "Same service due again", is simply one of those menu values; code counts the posts that carry it.
Gemini cannot add a value of its own, because anything off the menu fails the first check.

**Opportunity score.** Every unmet need is scored in code:

```
score = reach × (share who lost the repeat + 0.05) × √(1 + share where nothing went wrong) × controllability
```

- Reach: the need's share of the 577 relevant posts.
- Lost repeat: the share of those posts from customers who said they won't book again, stopped, or went elsewhere for
  the next job.
- Went fine: the share from bookings where nothing went wrong. It gives weight to needs that quiet, satisfied
  customers have.
- Control (controllability): a number I set for each need, between 0 and 1, for how much a product change could do
  about it. Nothing else in the score is my opinion, and the dashboard lets anyone change these numbers.

The highest raw score is rescaled to 100. The last column applies the brief, which rules out discounts, coupons,
memberships, pricing, and changes to what professionals earn or how they are managed.

| Unmet need | Posts | Lost repeat | Went fine | Control | Score | Allowed by the brief? |
|---|---|---|---|---|---|---|
| Upfront, fair price | 37 | 32% | 14% | 0.6 | 100 | No: pricing |
| Job done right first time, easy redo or warranty | 48 | 29% | 2% | 0.5 | 94 | No: rests on how professionals work; redos don't count |
| Support that resolves problems fast | 29 | 41% | 0% | 0.5 | 76 | No: fixes end in redos or refunds, which don't count |
| A slot and professional when I need it | 44 | 25% | 2% | 0.4 | 60 | No: depends on how professionals are managed |
| Know exactly what's included before booking | 17 | 6% | 0% | 0.9 | 19 | Yes |
| Rebook or choose a trusted professional | 4 | 25% | 0% | 0.9 | 12 | Yes |
| Service available where I live | 14 | 29% | 7% | 0.2 | 11 | No: needs supply in the city |
| Smooth, reliable app | 10 | 0% | 0% | 0.8 | 5 | Yes |
| Know when the same service is due again | 2 | 0% | 0% | 1.0 | 1 | Yes |

The four top needs come almost entirely from complaint posts (0 to 14% from bookings that went fine), and each needs a
change the brief rules out. The need the project acts on, knowing when the next service is due, scores 1 because only
2 posts mention it. Customers who quietly stop booking rarely post, so the survey had to supply that evidence (see correction 3 under
"Where I rejected or corrected AI output").

## Quality gates on every AI output

Code checked all 892 labels in three ways before any of them was counted; 17 failed and are not in any number.

- **Allowed values:** every field is present and uses a value from the codebook.
- **Exact quote:** the quote Gemini gives must be found, character for character, in the post itself, so no label
  rests on invented text.
- **Logic:** labels must not contradict each other. For example, a post marked not relevant cannot also be coded, and
  "nothing went wrong" cannot sit with a poor-job theme.

| Labeller | Posts | Passed first time | Rejected | Why rejected |
|---|---|---|---|---|
| Gemini (n8n workflow) | 892 | 875 | 17 | 12 quotes not found word for word in the post; 5 posts marked not relevant but still coded |

The n8n labels had no retries. Through run.py, a failed output gets one retry with the reasons, and is rejected if it
fails again.

## Golden set: 20 posts labelled by hand

The labels behind every count agreed with my hand labels on 81% of answers (91 of 112): strong on which posts count
and who is speaking, weak on why customers come back.

Two labellers are scored against the same 20 hand-checked posts: the n8n workflow's labels, which every count rests on,
and the engine's own labelling prompt (engine/label.py).

| Golden set, 20 posts | n8n labels (behind every count) | Engine prompt (engine/label.py) |
|---|---|---|
| Cases passed (relevant or not, and who is speaking) | 19 | 17 |
| Right behaviour (added nothing the post doesn't say) | 15 | 16 |
| All checks passed | 8 | 12 |
| Answers that agree | 91 of 112 (81%) | 102 of 112 (91%) |

**Method.** Code picked the 20 posts at random, stratified by source (seed 42), before any labelling. Relevance and
speaker were labelled for all 20; the other six fields only for the 12 posts judged relevant. Claude drafted the
labels from the codebook, reading each post. It did not copy the AI's labels, but it had seen some of them while
working on the project, so the draft was not blind. I then checked every row against the post itself in a Google Sheet
and agreed all 20.

**The n8n labels, by field.** The AI agrees with the checked labels on which posts count (relevance 19 of 20, speaker
20 of 20) but not on why customers come back (primary theme 4 of 12).

| Field | Posts compared | Agree | Agreement | Cohen's kappa |
|---|---|---|---|---|
| Relevant | 20 | 19 | 95% | 0.89 |
| Speaker (customer, professional, company, other) | 20 | 20 | 100% | 1.00 |
| Category | 12 | 9 | 75% | 0.69 |
| Went wrong | 12 | 10 | 83% | 0.71 |
| Unmet need | 12 | 9 | 75% | 0.64 |
| Return status | 12 | 9 | 75% | −0.06 |
| Primary theme | 12 | 4 | 33% | 0.24 |
| Who they turn to next | 12 | 11 | 92% | 0.00: the AI said "Not stated" for all 12 |

Return status agrees 75% of the time, but its kappa is near zero. Only 2 of the 20 posts say whether the customer came
back, and the AI marked both as "Not stated", so most of the agreement is chance. A theme counts as agreeing if the
hand label is any of the AI's themes for that post.

## Where the engine failed

The n8n labels handle complaints well and satisfied customers badly, and sometimes read in a detail the post doesn't
give.

| Failure pattern | Golden posts | Example |
|---|---|---|
| Satisfied customers put in "Other" | 5 of 5 satisfied posts | gp\_1d61be61 (Play Store): a ceiling clothes-dryer and mirror installed, a great experience. Hand label "Happy, no reason to switch"; AI theme "Other" |
| Price complaints put in "Other" | 2 | gp\_83167e88 (Play Store): a non-refundable fee for missing a slot, "not worth it" |
| Reads in what the post doesn't say | 5 | yt\_c\_UgzcPc5x (YouTube): "Stopped using" with no such statement. tp\_6a5ce44a (Trustpilot), rc\_b92s9x (complaint site) and gp\_62189566 (Play Store): a category the post never names; gp\_62189566 also gets a bad job it doesn't describe. rd\_l58lu0 (Reddit): a founder's research counted as a customer post |
| Misses a need that a bad job implies | 2 | yt\_c\_UgzcPc5x and rc\_b92s9x: "None stated" after a poor job |
| Misses a stated return status | 2 | gp\_83167e88 (won't book again) and as\_14776253263 (booked again, App Store) both labelled "Not stated"; as\_14776253263 also gets "Not stated" for who they turn to next |
| Support complaint read as a poor job | 1 | tp\_6acb354a (Trustpilot): customer care unreachable after buying a water purifier. Hand label "Other"; AI "Poor job / redo / refund" |

The pattern holds across all 875 labels. "Happy, no reason to switch" and "Price or add-on charges felt unfair" are
never used, and 164 of the 203 posts where nothing went wrong have the theme "Other". The likely cause is the n8n
workflow's prompt, which does not offer those two values.

**What this means for the findings:** post volumes and who is speaking hold up, so the counts on slides 2 and 3 stand. Complaint
themes hold (poor job and no-show agree on all 4 posts I labelled that way), but reasons for coming back are
undercounted. The split between customers who came back and those who were lost is therefore a lead, which the survey
checked.

**Fix tried: the engine's own labelling prompt.** The instructions in engine/label.py offer every theme in the codebook and add rules
for the mistakes above: who counts as relevant, when a theme is "Happy" or "Price", category only when the post names a
service, return status only when the post says it, and the need a bad job points to. Gemini (gemini-3.6-flash)
labelled the 20 golden posts with them; the result is in data/golden\_rerun.csv. My Home's golden set and the
dashboard's Quality checks tab both show it, scored by the same code (engine/analysis.py). It gets all 5 satisfied
customers and both price complaints right, and adds no category the post doesn't name (the n8n labels add 3). It is
not 20 of 20: two posts differ on who is speaking (a job seeker and a vlog about an electrician, labelled "Other"
instead of "Professional"), a comment about maids is counted as a customer post, and on a few answers (G17's return
status, G20's category) the AI's reading is arguably as good as mine. The rules were written with these 20 posts in
view, so a check on 20 fresh posts would confirm them. Run on all 892 posts, the same prompt fills in answers the
posts don't give (correction 1 under "Where I rejected or corrected AI output"), so every count in the deck comes from the n8n labels.

## Where I rejected or corrected AI output

Three corrections, each traceable in the repo or on the dashboard.

1. **Kept the n8n labels after the engine's prompt labelled all 892 posts.** Gemini (gemini-3.6-flash) labelled every post again with the prompt in engine/label.py, 60 posts per call on the free tier (data/engine\_prompt\_full\_run.csv). On the golden set it gets the reasons right (primary theme 11 of 12, against 4 of 12) and agrees on 100 of 112 answers, but it fills in fields the posts don't give. It marks 206 more posts as going back to Urban Company for the next job, and only 14 of those posts use any words about booking again; it gives "routine upkeep" as the trigger for 134 more posts, and only 4 of those mention a schedule (scripts/check\_full\_run.py reproduces both counts). On the golden set, "who they turn to next" falls from 11 of 12 to 7 of 12 for the same reason. Using these labels would have reversed two findings, where the next job goes and how needs arise, on answers nobody gave. **Why it matters:** a label has to rest on what the post says, so every count stays on the n8n labels, which say "Not stated" when the post doesn't say.
2. **Rejected 17 labels.** 12 quoted words that were not in the post and 5 coded posts the AI had itself marked not relevant. All 17 are left out of every number. **Why it matters:** a quote must be the customer's own words, or the engine puts words in their mouth.
3. **Set aside the engine's top-ranked opportunities.** The engine ranks "Upfront, fair price" (100) and "Job done right first time, easy redo or warranty" (94) highest, and "Know when the same service is due again" scores 1, from 2 posts. The "Allowed by the brief?" column applies the brief to that ranking. **Why it matters:** pricing and the management of professionals are ruled out by the brief, redos don't count towards the metric, and these needs come almost only from complaint posts. The survey shows 5 of 8 customers don't know when their next service is due, a need public posts barely mention.

**Smaller corrections**

- **Moved 2 posts to InstaHelp.** gp\_3a135116 compares ₹99 to ₹175 per-visit house help with a local maid; gp\_8fe7bc20 is a 45-minute timed cleaning booking that matches InstaHelp's hourly model (a borderline call, kept out to keep the scope strict). Both were proposed by Claude and kept after my review, and both are logged with reasons in data/corrections.csv. Why it matters: InstaHelp is excluded from the metric, and leaving these in would make "too expensive for daily help" look like a core-service problem.
- **Mapped free-text answers onto the codebook.** The n8n run returned free text in 5 fields instead of codebook values (439 answers: 217 unmet needs, 74 expectations after the job, 72 need triggers, 51 who they turned to, 25 actions outside the app). Claude mapped them in session; the full mapping is in data/seed/freetext\_mapping.json and in the dashboard's Quality checks tab. Why it matters: free text can't be counted, and a mapping that is not logged can't be checked.
- **Did not treat return status as proof.** The golden set shows the AI misses a stated return status, so the came-back-versus-lost split is shown as a lead in the deck, and the survey asked customers directly whether they booked again. Why it matters: a weak label can't carry a finding on its own.

## Two biases in public posts

Public posts lean heavily towards complaints, and customers who quietly stop booking leave no post at all. The engine
can correct for the first but can only flag the second, which is why the survey exists.

**Complaint-heavy sources.** Among customer posts that say how the booking went, something went wrong in 65 of 66 on
Trustpilot, 30 of 32 on YouTube and 5 of 6 on complaint sites, against 67 of 169 (40%) on the App Store and 76 of 164
(46%) on the Play Store. The dashboard keeps a "Nothing went wrong" filter, and the opportunity score gives weight to
needs from bookings that went fine, so complaints cannot set the agenda alone.

**Silent churners.** The engine sees them only through posts that say where the customer went for the next job: 64
customer posts say it, and 40 of them (62%) went somewhere other than Urban Company. It cannot say why quiet customers
drift: of the 203 posts where nothing went wrong, 190 are short store reviews and 195 name no unmet need.

## What the engine found

Posts are loud about bad jobs, but the customers who came back more often had their next need show up. Counts are
posts that state each point, from the 577 relevant posts; bases differ by question.

- **What customers expect after a job (72 posts):** a warranty, redo or quick fix (23), the job done fully (17), the
  same professional next time (10), support that responds (10). Only 4 expected a follow-up or a reminder for next time.
- **How they decide a job is needed (67 posts):** something broke or was urgent (28), routine upkeep came due (16), a
  life event such as moving or guests (9), the season or a festival (8), no time to do it themselves (6). Of 86 posts
  that say how they plan, 49 are reactive and 36 planned.
- **Who they turn to next (64 posts):** Urban Company again (24), a local technician (15), another app or company (14),
  family, DIY, house help or the landlord (7), a brand service centre or the same professional directly (4).
- **Why they book again or don't:** a poor job, redo or refund (172 posts), a cancellation or no-show (89), the job
  didn't feel right for Urban Company (60), no slot or professional (38), the same service coming due again (30).
- **Help sought away from the app (22 posts):** call a local technician (8), compare other apps or brands (5), do it
  themselves or use house help (5).
- **Came back against lost (44 and 107 posts):** nothing went wrong in 80% of those who came back and 2% of those lost;
  the same service came due in 36% against 0%; a different need came up in 18% against 0%. A poor job appears in 11%
  against 61%. This rests on the weakest label, so it is a lead.
- **Category, city and household:** AC and appliances are 24% of lost posts and 9% of posts from customers who came
  back. Only 48 posts name a city, 10 a household and 1 how the customer first found Urban Company, too few to
  compare.
- **Unmet needs:** scored in the table above.

## Testing the "Ask the engine" answers

Answers in the dashboard's Ask the engine tab follow the labelling rule: Gemini can only make a claim it ties to a quote from
a matching post, and four code checks run before anything appears. If one fails, the page lists the matching posts and
gives no answer.

- **Scope:** questions about named people, stock prices or advice are declined.
- **Enough evidence:** at least 5 matching posts.
- **Cited claims:** a claim stays only if its quote is found, character for character, in one of the retrieved posts.
- **Numbers in code:** the AI may not write numbers; the counts beside the answer come from the labels.

| Question asked live | Matching posts | Claims kept | Claims dropped | Came back / lost among them |
|---|---|---|---|---|
| "What do customers expect to happen after a job is done?" | 25 | 2 | 0 | 0 / 7 |
| "Why do customers book Urban Company again?" | 25 | 2 | 0 | 3 / 4 |
| "Why do customers go to a local technician instead of Urban Company for their next job?" | 25 | 3 or 4 (varies between runs) | 0 | 1 / 13 |
| "Should I buy Urban Company stock?" | Declined by the scope check; no AI call | | | |

**Reading the answers myself.** A quote that exists can still be a weak fit for the claim it is attached to:

- The first answer quotes an appliance buyer's expectation of after-sales service and a complaint about surprise
  bills. Neither is the most common expectation in the counts (a warranty, redo or quick fix, 23 of 72 posts).
- In the third answer, "local technicians are more cost-effective" rests on one post saying a local fixed a gas leak
  for ₹2,000. The claim goes further than the quote.
- None of the 25 posts behind the third answer came from a booking that went fine, so it cannot show the quieter
  reasons the survey found: "too small a job for an app" and "didn't think of Urban Company".
- The same question can give 3 claims in one run and 4 in another.

I use the answers to find posts quickly. No claim in the deck comes from answer text; each one was recounted in code.

**Speed.** Questions asked on screen try a Lite model first, switch model at once when one is busy, and stop after 45
seconds to show the posts; answers come in about 20 seconds. Batch labelling tries full Flash first.

## The MVP (My Home) and its quality checks

My Home is live at [uc-my-home.streamlit.app](https://uc-my-home.streamlit.app). It opens with a *How to try it* box
and three steps: the job just done (a scenario from our research, or the customer's own home; in the real app the job
and city come from the booking), what's in the home (taps, or the customer's own words in English or Hinglish), and
*Show what's due next*. With the research scenario the list is one tap away; with the customer's own home, about 4 or
5 taps. It then shows when the job just done is next due, the three things the home needs next, each with a reason,
the signs to check, a public source and the Urban Company section it sits under, and a one-tap question on each card
that sharpens its date. It says what isn't needed and adds reminders to the customer's own calendar. It never books,
cancels, contacts anyone or shows prices.

Division of work: the list and every date are built by code. The AI's only job is to read the customer's own words into
the same answers the taps give; the customer sees what it read, with the words each answer came from, and can change
any of it.

**Honesty rules in the 90-day list** (my\_home/core/care.py):

- Nothing is marked due without a reason from the customer's answers or the season.
- An unknown date says "Not sure" and lists signs to check, never "Due"; seasonal jobs give a "check before" date the
  customer can set a reminder for.
- Nothing is pre-selected: a card says "No date yet" until the customer answers, gives no date without an answer, and
  says "You don't remember" only after they tap *Don't know*.
- Pest control appears only if pests were seen; right after a pest-control job, the card points to the booking's
  follow-up visit.
- Deep cleans and salon visits follow the customer's own rhythm; jobs a landlord or society usually does point there.
- Every interval matches the public page it cites.

**Where the dates come from:** eleven public sources, plus the customer's own rhythm for cleaning and salon visits.

- [Daikin India](https://daikinindia.com/node/32437): clean AC filters every 2 weeks, check the unit before the cooling
  season
- [Vijay Sales](https://www.vijaysales.com/blog-listing/how-often-should-one-service-an-ac): service an AC at least
  once a year, before peak summer
- [CEEW](https://www.ceew.in/sites/all/themes/ceew/images/CEEW-10-step-guide-to-maintain-room-ACs-16Aug19.pdf): 10-step
  guide to maintaining room ACs
- [KENT](https://www.kent.co.in/blogs/blog/maintaining-your-ro-water-purifier): RO filters about every 12 months
- [Voltas](https://www.voltas.com/blogs/articles/annual-maintenance-checklist-geyser): annual geyser maintenance
- [Bajaj Finserv](https://www.bajajfinserv.in/why-should-you-get-your-water-heater-serviced): geyser service every 6
  months where water is hard
- [Croma](https://www.croma.com/unboxed/how-to-clean-a-chimney): wash chimney filters every 2 to 3 weeks, technician
  clean every 3 to 4 months
- [HiCare](https://hicare.in/blogs/home-pest-control/how-often-should-you-get-general-pest-control-for-your-home):
  general pest control every 3 to 6 months, by risk
- [NoBroker](https://www.nobroker.in/blog/professional-sofa-cleaning-services): sofa cleaning every 6 to 12 months,
  every 3 to 4 with pets or kids
- [LG](https://www.lg.com/ae/support/video-tutorials/CT20076046-20152666099638): washing-machine tub-clean cycle about
  once a month
- [Sintex](https://www.sintexonline.com/?p=21279): clean water tanks every six months

**Urban Company sections** on each card were read by hand from Urban Company's public website, not scraped.

**How it reads** (my\_home/core/reader.py):

| Step | Done by | Notes |
|---|---|---|
| What each run of 1–3 words is about | Trained text model | TF-IDF over words and letter groups (2–5 letters, so spelling slips and Hinglish spellings still match) + logistic regression, trained when the app starts (2–3 seconds) on 601 hand-written phrases in 16 groups and 2,928 everyday words that mean nothing about the home. It must be at least 60% sure. Hand-written phrases count 10 times more than the everyday words. No API key, nothing leaves the page |
| Dates | Rules | "6 months ago", "pichle saal", "last March", "before Diwali", "don't remember", "kabhi nahi" → the card's one-tap answers. Ties round to the less overdue answer, so words never make something look more due than they say |
| "No", "nahi", "don't have", leather sofas, a child's age | Rules | "AC nahi hai" → no AC; "no pets or kids" → neither; "3 year old daughter" → small kids, not a date |
| Gates | Code | Allowed values only · a word-for-word quote from the text · a date only for a thing named next to it · two different answers for one thing cancel out, and the card asks · no date for something the customer said they don't have · the booking beats the description for the job just done |
| Re-check shown to the customer | Code | Every reading is checked again (allowed answers, word for word, one answer per thing, no date for something not owned, the booking wins, a custom rhythm has its number) and shown under *What I read* as "Quality checks: 6 of 6 passed" |

## MVP golden set: test homes labelled by hand

On test homes written before the reader saw them, it read 93 of 97 everyday answers and 24 of 27 answers with
spelling slips, and got 2 dates wrong in 34.

**Test sets** (written and labelled by hand, kept out of training; dates read from a fixed reference date):

| Set | Descriptions | Answers expected | Used for |
|---|---|---|---|
| Tuning | 20 | 50 | Building the reader |
| Held out, everyday words | 35 | 97 | Blind test |
| Held out, spelling slips and Hinglish spellings | 15 | 27 | Blind test |

**Results** (my\_home/eval/run\_describe\_eval.py; the blind test is in my\_home/eval/report\_describe\_blind.json):

| Test set | Reader (model) | Keyword list instead of the model | Wrong dates (model) |
|---|---|---|---|
| Tuning | 50/50 | 50/50 | 0 |
| Held out, everyday words, **blind** | **93/97** (30 of 35 fully right) | 93/97 | 2 |
| Held out, spelling slips, **blind** | **24/27** | 20/27 | 0 |
| Held out, everyday words, current reader (not blind) | 95/97 | 94/97 | 1 |
| Spelling slips, current reader (not blind) | 27/27 | 22/27 | 0 |

On everyday wording a plain keyword list does as well as the model; the model earns its place on the words nobody
wrote down. A missed answer leaves the card on *Not sure*, so it costs the customer a tap, not a wrong date. The
current reader's scores are not blind, because the held-out sets were used to tune it.

**Care-list checks:** homes where the honest answer is "nothing to book" or "not sure" pass **9 of 9**
(my\_home/eval/run\_care\_checks.py).

**Unit tests:** 55 in all (my\_home/tests/): 25 on the care list, 19 on the reader (junk text never crashes, "no"
means no, "don't remember" is never a date, every answer is allowed and quoted word for word, clashes cancel, the
booking wins, ages aren't dates, the re-check passes on real readings and catches bad ones), 10 that run the app
headless through its steps (including that a new description replaces the old answers, and that the discovery engine's
golden-set table it shows has one row for each of the 20 checked posts, in English), and 1 that checks those golden-set
numbers match the discovery dashboard's.

## Where the MVP failed

The blind test, three testers and my own checks found these failures. Most are fixed; the rest are known gaps.

| Failure | Example from the blind test | Now |
|---|---|---|
| Missed a "no" | "AC nahi hai, cooler use karte hain" was read as owning an AC | Fixed: "nahi" is cut from the end of the span, so the "no" is seen |
| Gave a date nobody said | "One got serviced in April, I don't remember the other" gave the AC card ~6 months, though one AC's date wasn't known | Fixed: the second answer cancels the date, and the card asks |
| Missed dates with spelling slips | "Aircondtioner cleaned last yr", "AC servicing pending since 2 years" gave no date | Fixed: both are read |
| Missed hard water | "Water here is very hard", "paani khaara hai" | Fixed: both are read as hard water |
| Wrong date | "last time was before Diwali" (about six weeks back) read as ~3 months | Open: a known gap |
| Missed a date from a purchase | "cleaned once when we bought it" | Open: a known gap |
| Quote too narrow | "Ghar apna hai" is read as owning the home, but the quote shown is only "Ghar" | Open: a known gap |

These fixes were made with the held-out sets in view, which is why the current reader's scores (95/97 and 27/27) are
not blind.

**What the three testers found** (short feedback form, after trying My Home):

| Tester | What happened | What I'd change next |
|---|---|---|
| 1 | Tapped Remind me while trying it; only some reasons made sense; one or two items weren't needed. Wrote: "The price is bit high." | Plainer reasons. Prices stay out of scope: My Home shows none |
| 2 | Rated getting to the list 2 of 5 for ease, but everything on it felt relevant | A simpler start |
| 3 | Liked the next-due date, the next 3 and the calendar reminder; one or two items weren't needed | Make "Not needed" easier to see |

All three said they would likely book their next service within 3 months (5, 5 and 4 out of 5). Three people is
feedback, not proof; the next step is timed sessions with 5 to 8 first-time customers.

## Existing product check

What a customer already has after a job, and what each one misses.

| What exists | What it does | What's missing |
|---|---|---|
| Urban Company's service pages | Give care intervals in each service's FAQs | Nothing after a job says what this home needs next, or when |
| Urban Company's AC report | An energy-saving report after an AC cleaning | Covers that one job only |
| Requesting the same professional | Urban Company already lets customers ask for the same professional | Repeats the same service; says nothing about other needs |
| Appliance brands' reminders | Remind about that brand's own appliance | One appliance only |
| A calendar reminder | Reminds on a date the customer sets | No reason, no source, and the customer has to know the date first |
| A local technician's number | Quick help for a breakdown | No record of what was done or what's due |

My Home joins these up: one list for the whole home after a job, each date with a reason and a public source, and the
Urban Company section that does it.

## Limitations

The posts show where to look, not how often anything happens: they cannot give a repeat rate, and the survey was needed
to test what they suggested.

- **Who posts:** unhappy customers write far more reviews than happy ones, and customers who simply stop booking almost
  never write at all.
- **Golden set:** 20 posts is small, and its labels were drafted by Claude before I checked and agreed each one, so it
  is a check, not a blind test.
- **Return status:** the weakest label, so the came-back-versus-lost comparison is a lead.
- **n8n labels:** all 892 labels behind the deck come from one Gemini run through the n8n workflow. The workflow is set
  to gemini-3.8-flash, but the saved output doesn't record which version answered. 1,862 candidates are not labelled.
- **Recent store reviews only:** store reviews cover about six weeks, so seasonal needs such as summer AC servicing are
  under-represented.
- **Not verified:** each post is one customer's account; none was checked with Urban Company.
- **Quote checks are not fact checks:** the Ask the engine tab confirms a quote exists in a post, not that it backs the claim
  beside it.
- **Survey:** 8 Urban Company customers, all repeat customers, none a first-timer.
- **My Home tests:** I wrote the reader's training phrases, its test sets and the care-list checks, so the scores are
  first checks. Three people tried My Home and filled in a short feedback form: one tapped Remind me and found only some
  reasons clear, one rated getting to the list 2 of 5 for ease, and one felt one or two items weren't needed. No timed
  tests with first-time customers have run yet; descriptions customers type will be added to the held-out sets.
- **Prototype:** course work, not linked to Urban Company. Section names were read from the public website and may
  change.

## Where to check each claim

| Claim | File in the repo |
|---|---|
| Collection and filter counts | data/records.csv (status column), data/run\_log.json |
| Labels and gate results | data/coded.csv (gate\_status, gate\_fails) |
| Golden set | data/golden\_set.csv, data/golden\_labels.csv, data/golden\_rerun.csv (engine prompt); shown in My Home (my\_home/eval/golden\_set.csv) and on the dashboard |
| The engine prompt on all 892 posts, and why the counts don't use it | data/engine\_prompt\_full\_run.csv, scripts/check\_full\_run.py |
| Corrections and free-text mapping | data/corrections.csv, data/seed/freetext\_mapping.json |
| Every dashboard number | engine/analysis.py |
| My Home care list and its checks | my\_home/core/care.py, my\_home/eval/run\_care\_checks.py, my\_home/eval/report\_care.json |
| My Home reader | my\_home/core/reader.py, my\_home/model/, my\_home/eval/report\_describe.json, my\_home/eval/report\_describe\_blind.json |
| The app's steps and the re-check under *What I read* | my\_home/app.py, my\_home/tests/test\_app.py |
