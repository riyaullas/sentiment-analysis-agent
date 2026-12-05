# Demo Script (5–7 minutes)

**App:** <https://sentimentanalysisagent.streamlit.app>

**Before the demo:**
- Open the URL a few minutes early. The free tier sleeps after 12 hours, and waking takes about 45 s.
- Visit **Recurring issues** once, so its clustering is cached.
- Rehearse the Analyse step, because the live result comes from VADER and should be checked beforehand.

**Words to keep straight:**
- Ticket data is **synthetic**.
- Tweets are **real** (TWCS).
- Phase 7/8 figures are agreement with an **AI reference**, not human accuracy.
- Human evaluation is **pending**.

---

## 1. Problem (≈ 40 s) · *About page or slide*

> "Service desks get thousands of tickets and comments. Leads need to know how customers feel, which customers are angry enough to escalate today, and which problems keep coming back. Three-way sentiment isn't enough: an ordinary complaint and a customer threatening to leave both come out 'negative'. So this project adds a fourth category, **highly unsatisfied**, and explains every escalation."

## 2. Architecture (≈ 50 s) · *About page*

> "A pretrained RoBERTa model, used as-is and not fine-tuned, gives positive, neutral or negative. A transparent rule layer, version 1.2, can raise a negative to highly unsatisfied. It needs one decisive cue (a threat to leave, profanity, shouting, intense wording) or three supporting cues together. It records its reasons."
>
> "Everything is stored in SQLite with every scoring run kept, and shown in Streamlit. There are two datasets: 1,000 **synthetic** ServiceNow-style tickets to demonstrate the workflow, and **real** customer-support tweets from Kaggle's TWCS for research. The public site only ever receives synthetic data and TWCS aggregates."

## 3. Dashboard tour: the nine pages (≈ 60 s) · *sidebar*

Point to each page briefly:
1. **Overview:** sentiment mix and dissatisfaction share, based on the 887 tickets that have feedback.
2. **Dissatisfaction tracker:** the follow-up queue.
3. **Recurring issues:** issue groups.
4. **Trends & anomalies:** weekly share, with flagged weeks.
5. **Ticket explorer:** search any ticket.
6. **Analyse text:** try any text live.
7. **Research:** real-tweet aggregates.
8. **Model evaluation:** human validation status.
9. **About:** method and limitations.

## 4. Sample ticket analysis (≈ 60 s) · *Ticket explorer → `INC0010394`*

> "This is a synthetic critical incident: VPN keeps disconnecting, SLA breached, still in progress. The customer writes that GlobalProtect drops several times an hour, they're missing deadlines, and asks us to escalate today."

Show the stored result:
- **highly unsatisfied** (the model said negative);
- reasons: **threat_or_escalation**, which is decisive, plus strong_negative, repeated_contact and exclamations.

> "The label never comes without its reasons."

**Optional: Analyse text.** Type a short ordinary complaint, then one with a threat to switch provider.

> "In production, live analysis uses the lighter VADER model because of the free host's 1 GB memory. The page says so. The dashboards use the stored RoBERTa results."

## 5. Dissatisfaction tracking and recurring issues (≈ 60 s)

**Tracker:**

> "The queue is ordered by ITSM priority, then SLA breach, then hours overdue. Sentiment only breaks ties. A furious P4 doesn't jump a breached P1; customer dissatisfaction only decides between otherwise equal tickets, or can be chosen as its own sort mode. 'Needs review' flags texts where the wording sounds dissatisfied but the model didn't say negative. It prompts a person and never changes the label."

**Recurring issues:**

> "TF-IDF and hierarchical clustering group similar tickets, each with a representative ticket. On this synthetic data it recovers the generator's 16 issue templates. That shows the method works on designed data. It isn't a real-world claim."

**Trends:**

> "Weekly dissatisfaction with robust (MAD) anomaly flags. The generator injected three incident waves, so flagged weeks here show the method working on designed data, not a real event."

## 6. Model evaluation and limitations (≈ 60 s) · *Model evaluation page*

> "This page deliberately shows **no accuracy**. Accuracy needs two independent human annotators on a frozen batch of 500 real tweets: 300 random and 200 hard cases, reported separately. Progress is 0 of 500 for each annotator. Until labelling is complete, the app refuses to publish metrics."
>
> "As an interim check, Claude labelled the batch blind. On the random subset, the 4-category system agreed with Claude 67% of the time, and the 3-class model 80%. That is agreement with **one AI labeller**, not human-validated accuracy, and it isn't shown on this page."

**Limitations to name:**
- no human-validated accuracy yet;
- VADER for live analysis in production;
- no sarcasm handling;
- the English-only model (non-English text is flagged);
- synthetic tickets;
- 2017 tweets.

## 7. Phase 8 improvement (≈ 50 s) · *About page (rule version)*

> "The AI-reference check showed the main weakness: over-escalation. About half of the old rule's promotions were ordinary complaints. A strong negative plus one 'again' or one exclamation mark was enough."
>
> "Rules v1.2 require a decisive cue or three supporting cues. I developed them on 400 *different* tweets, split into tune and test halves, and never touched the evaluation batch. On the held-out random half, false escalations fell from 10 to 6, and agreement went from 71% to 73%. The cost is two more missed severe cases. It isn't statistically significant (p = 0.80). It's a deliberate precision-for-recall trade, and the human evaluation will decide whether it holds."

## Close (≈ 15 s)

> "So: a deployed, explainable sentiment pipeline, honest about what is synthetic, what is model output and what still needs human validation. The next step is the human annotation."

---

**Timing:** about 6 min 15 s spoken. Drop the optional Analyse step to save about 30 s.

**Likely questions:**
- *Why not fine-tune?* There are no human labels yet. Fine-tuning on AI labels would bake in one AI's reading.
- *Why VADER live?* The free host's 1 GB limit can't hold torch and the model. Paid hosting (the Render path in `docs/DEPLOYMENT.md`) would allow RoBERTa live.
- *How do you avoid leakage?*
  - The batch is frozen and hashed.
  - Development tweets are disjoint from it.
  - The test half was used once.
  - Labels were frozen before predictions were read.
