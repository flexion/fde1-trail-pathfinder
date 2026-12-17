# Trail Pathfinder: final report

*2026-12-17. Written by the course team for everyone in [`stakeholders.md`](./stakeholders.md).
This is the public copy: it uses roles, not names. The copy we send carries the names and dates.*

A conservation corps member near the end of her season, or a veteran new to trail work, has no way to see which
trail skills her experience already counts toward. We built a tool that reads what she has done, in her own
words, and suggests which of the framework's 55 trail competencies it counts toward, each with a level and her
own words quoted as the reason. On 50 test inputs, 90% of answers pre-selected only skills related to what she
wrote (45 of 50; 95% interval 82% to 98%); 37 of those inputs were generated and 13 were written by the team, so
no real user has tested it yet.

## Recommendation and ask

**Proceed, with a narrower scope.** Run a pilot of the skill suggestions with real corps members and veterans
before integrating it into the TrailSkills application.

The narrow scope is the part that is built and measured: experience text to suggested competencies (AI-1 in the
integration spec). Matching a job description to the closest library role (AI-2) has test cases but no measured
result, and stays out of the pilot.

Three reasons for a pilot first:

- Every number in this report comes from inputs we wrote or generated. Real users are the next test.
- The product owner called the suggestions "really pretty good" in the 2026-11-02 demo and expects the work to
  be iterative.
- Seven questions about running it in the client's account have not been put to anyone yet.

| What we need | From whom | Why |
| --- | --- | --- |
| 30 minutes to agree the pilot: 10 to 20 real users recruited through the two partner contacts, and a ruling on whether a background alone may pre-select a skill | The product owner (Flexion project manager) | The pilot cannot start without users, and the open ruling changes how answers are scored |
| 30 minutes to decide how the parent application calls this service | The lead of the Flexion team that owns the parent application | The service is public today and must be private before it goes behind the login |
| Answers to four questions: data classification, whether data may leave the region, how long text may be kept, whether the model needs approval | The client's account owner, through the product owner | Nothing can be logged or deployed in the client's account until these are answered |

## What it does

She picks a background if one fits, writes what she did, and gets back up to 12 suggested trail competencies.
Each has a level, a confidence, and the reason. She confirms every one, and nothing is saved until she does.

A real run from our test set (`t-ai1-01` in [`evals/traces.md`](./evals/traces.md)). Background: conservation
corps. Her text:

> Two seasons on a conservation corps crew. Mostly brushing and lopping, dug a lot of water bars and grade dips,
> some bench cut on new trail. Took the chainsaw class but only bucked a few logs.

| Suggested competency | Level | Confidence | Reason shown to her |
| --- | --- | --- | --- |
| Corridor Clearing: Pruning, Side-Cutting, Brushing | Entry | Likely, pre-selected | You wrote "Mostly brushing and lopping" |
| Water Management and Drainage Features | Entry | Likely, pre-selected | You wrote "dug a lot of water bars and grade dips" |
| Hand-Built Trail Construction | Entry | Needs a check, not selected | You wrote "some bench cut on new trail" |
| Corridor Clearing: Bucking, Felling, Chainsaw | Entry | Needs a check, not selected | You wrote "only bucked a few logs" |
| Tread Maintenance, Hand Tools | Entry | Likely, pre-selected | Common for people with conservation corps experience |

The run returned 11 suggestions in 12.2 seconds; five are shown. The chainsaw line shows the design: she said
she barely used a saw, so the skill is offered unselected for her to judge.

**When it has nothing to go on, it says so.** For "Five years as a barista, then two years as an assistant
manager at a retail store", it returned no skills and this message: "Nothing here maps to a trail competency.
Pick a background or describe any outdoor, construction or crew work."

**One disagreement is still open.** For "I worked on trails" the tool declines and asks what the work involved.
The product owner would rather it suggest entry-level skills marked as needing a check, because the writer may
lack the vocabulary. That ruling is part of the ask above.

## The numbers

On 45 of 50 test inputs, every skill the tool pre-selected was related to what the person wrote. That is the
deployed model, Claude Haiku 5.5 on Amazon Bedrock, measured in December 2026.

| Measure | Result | Out of |
| --- | --- | --- |
| Every pre-selected skill relates to her words (the headline) | 90%, interval 82% to 98% | 50 inputs |
| The same, on inputs the model answered itself | 86% | 14 inputs |
| Declines when it should | 100% | 50 inputs |
| The quoted reason is a phrase she wrote | 86% | 50 inputs |
| Each suggestion is labelled with where it came from | 76% | 50 inputs |
| The automated judge agrees with our hand scores | 90% | 20 hand-scored answers |
| Time to answer | 14 seconds on average, 30 seconds for the slowest 1 in 20 | 50 inputs |

**Where the 50 inputs came from.** 13 were written by the team from the real role profiles and competency map.
37 were generated. None came from a real user. The product owner agreed to validate the 13; our records still
mark them as draft.

**Who answered.** The model answered 14 of the 50 itself. Keyword rules answered 13, including the cases where
the model used all six of its turns without an answer. The other 23 were background-only answers or declines.

### What the numbers do not cover

- **Missed skills.** The headline checks that pre-selected skills are right. It does not check that the tool
  found every skill she described.
- **Levels.** Nothing measures whether Entry, Full Performance or Expert is the right call.
- **The model against the keyword rules.** A cautious answer passes the headline easily. Smaller models that
  mostly fell back to the rules scored 96% to 98%, so the headline alone does not show the model adds value.
- **Speed.** The Week 1 target was 3 seconds on a phone with weak signal. The tool is four to ten times slower
  than that.
- **Small differences.** With 50 inputs the interval is about 10 points either way, and repeat runs move the
  score by about 3 points.
- **Subtle mistakes.** The judge caught 57% of quietly unrelated skills and 67% of near-neighbour wrong skills
  in a separate test.

## What it costs

One answer costs about a quarter of a cent in model calls. A 30-minute conversation with a mentor costs about
$14 of the mentor's time.

| Item | Figure | Basis |
| --- | --- | --- |
| Tokens per request | 14,749 on average (12,635 in, 2,114 out) | Measured on the 50 test inputs |
| Model price per million tokens | $0.10 to $0.11 in, $0.50 to $0.55 out | Looked up, not taken from a bill |
| Model cost per 1,000 requests | $2.32 to $2.55 | Calculated from the two rows above |
| Requests per year | 19,000 | Assumed: 1,600 members, one use a month. Not confirmed |
| Model cost per year | $44 to $48 | Calculated |
| Mentor time for the same 19,000 conversations | About $266,000 | Assumed: 30 minutes each at $28 an hour loaded |
| Hosting: one small container and a load balancer, always on | Not priced | Likely more than the model calls at this volume |

**The ratio is misleading.** The mentor conversation mostly does not happen today. Of about 1,600 members, 300
to 400 have made a profile and about 18 are any good, by the platform owner's estimate. The tool gives people a
conversation they were not getting; it does not save $266,000.

**The real cost is people's time.** Someone has to recruit pilot users, review what they untick, validate the
test cases, and keep the skills content current. None of that is priced here.

**A cheaper model is not ready.** A small open model matched the headline score and used about 14 times fewer
tokens. It also wrongly answered 4 inputs that should have been declined, so it is not proposed as a
replacement.

## What it takes to run for real

The service is small and already deployed as a prototype. Running it in production waits on decisions from
people, not on engineering.

**Today.** One container (half a CPU, 1 GB of memory, no GPU) runs in a Flexion sandbox AWS account at a public
address. It keeps no user data, needs no secrets, and calls only Amazon Bedrock. A release takes about 8 minutes
and rolls back automatically if health checks fail.

**Production, as stated by the project team.** It moves to the client's AWS account, in a private network,
called only by the TrailSkills application behind its login. This has not been confirmed with the team that owns
that application.

### Checkpoints

| Checkpoint | Owner | How long |
| --- | --- | --- |
| Set up the client's AWS account and deploy with our infrastructure code | Flexion, with the client's account owner | Not estimated |
| Private network path, so only the parent application can call the service | Flexion | Not estimated; waits on the integration decision |
| Integration with the parent application | The Flexion team that owns it | Not estimated |
| Data sign-off: classification, region, retention | The client's product owner and the Flexion product owner | Not asked yet |
| Model access on Bedrock in the client's account | Flexion | Part of account setup; no client approval needed |
| On-call and support | Nobody yet | Not asked yet |
| Each later release | Flexion deploys; both product owners sign off | About 8 minutes once signed off |

**Timeline.** We cannot give an honest end date. Five of the seven checkpoints have no estimate because nobody
has been asked. The three conversations in the ask are what produce one. The pilot is planned for spring 2027
and could run on the prototype, if the product owner agrees that real users' text may pass through the sandbox.

### Operating it

- **Load.** Not measured. One answer takes 14 seconds on average and makes three to four model calls. The number
  of simultaneous users it holds before slowing down must be tested before the pilot.
- **Finding a quality drop.** Today a drop is caught only at release, when the 50-input test runs in about 15
  minutes. Nothing watches live traffic. We propose a weekly scheduled run, which would catch a drop within 7
  days.
- **Logging.** The page promises that nothing she enters is saved. Container logs are kept for 3 days, and we
  have not checked whether her text appears in them. Until the client rules, log only counts, timings and which
  path answered.

### What changes from the course version

| | Course version | At work |
| --- | --- | --- |
| Data | 13 team-written and 37 generated inputs | Real pilot sessions, plus ten real experience descriptions from the partner contacts |
| Model | Claude Haiku 5.5 on Bedrock in a Flexion sandbox | The same model in the client's account, through a private endpoint |
| Approval | The course team approves its own releases | Product owner sign-off per release, the client's data sign-off, and an answer on model approval |

### Still unknown

- What classification the client gives this text, whether it may leave the region, and how long it may be kept.
- Whether the client scans outbound traffic or keeps a list of approved models.
- What review the client requires before go-live, and who is on call.

## Risks

The largest risk is that a person accepts a pre-selected skill without reading it. Every control below exists to
keep wrong skills from being pre-selected.

| Risk | What we did | What is left |
| --- | --- | --- |
| **Someone tricks it into crediting a skill.** In Week 6 we found 21 attacks that made a test model credit a budgeting skill to people who never mentioned budgets. | Two fixes in code. Rules stop suspicious text before any model sees it. An evidence check drops any skill whose quoted words are not about that skill. After the fix: 0 leaks in 168 re-runs. | The rules caught only 2 of 6 attacks they had not seen before, so the evidence check is the real barrier. The production model was never attacked, because nobody approved that. Its leak rate is unknown, not zero. |
| **Someone edits the skills pages it reads.** The tool reads text copied from trailskills.org. | Each page is screened before a release, and a release stops if a page changed since screening. | An editor who plants a user's likely words on a page, with no instruction in it, gets past the screen. A person reading the page is the only control. |
| **It suggests a wrong skill.** | She sees every suggestion with its reason and confirms each one. Nothing is recorded until she does. Uncertain skills are shown unselected. | About 1 answer in 10 pre-selects something unrelated. A pre-selected box is easy to accept. |
| **It invents a skill or a quote.** | Enforced in code, not in the prompt: a skill must be one of the framework's 55, and a quote must be her own words. Anything else is discarded. | 86% of quoted reasons are a clean phrase she wrote; the rest are longer or looser than intended. |
| **It is too slow for a phone with weak signal.** | Keyword rules answer instantly when the model service is down or runs out of turns. | 14 seconds on average against a 3-second target. This may stop people using it. |
| **The service is reachable by anyone.** | Its permissions are narrow: it can call two Bedrock models and nothing else. | It is public today and must be private before it goes behind the login. |
| **Known software flaws ship.** | Images are scanned when pushed. | The latest image has 4 high-severity findings, and no release step acts on the scan. |
| **Text is kept longer than promised.** | Logs are kept for 3 days, not forever. | Whether her text appears in the logs has not been checked. |

## Handover

Everything needed to pick this up is in this folder.

| To learn | Read |
| --- | --- |
| What the tool is for and what a correct answer looks like | [`CHARTER.md`](./CHARTER.md) |
| Every choice, what was rejected, and what would change our mind | [`decisions.md`](./decisions.md) |
| Where it runs and the 30 infrastructure answers | [`ecosystem.md`](./ecosystem.md) and [`deployment.md`](./deployment.md) |
| How to re-run the 50-input test | [`evals/README.md`](./evals/README.md); the run is `evals/run.py` and takes about 15 minutes |
| The attacks and the fix | `evals/attacks.jsonl` and the Week 6 section of [`decisions.md`](./decisions.md) |
| Who we spoke to and what they said | [`stakeholders.md`](./stakeholders.md) |

### Known gaps

- No real user has used it.
- Matching a job description to a role (AI-2) has 9 test cases and no measured result.
- Suggested levels are not measured.
- Load is not measured.
- The production model has not been attack-tested.
- A memory feature was built and is switched off, because it made some answers worse.
- A small open model was evaluated and is not ready to replace the hosted one.

## Thanks

This report goes to everyone who gave time to the project. Each of you changed what was built.

- **The researcher on the original project team** asked whether this needs AI at all. We kept testing against
  that question, and keyword rules still answer when the model cannot.
- **The product owner** caught that our first test data used invented roles, set the scope to the two features
  the prototype lacked, and reviewed the tool with us in three sessions, once driving it with her own words.
- **The project lead** scoped the work with us and shared the prototype it builds on.
- **The two partner contacts** wrote the role profiles and competency map that every suggestion is checked
  against.
- **The course team** built, attacked and measured it together.
