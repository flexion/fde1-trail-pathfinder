# The ecosystem you deploy into

Where your application would actually run, inside your actual firm.

> **Week 1 starts this file. Week 9 finishes it.**
> TC1 Step 10 asks eight questions. The full Week 9 checklist has around thirty,
> and the eight are a strict subset — so nothing here gets thrown away.

Describe patterns, not specifics. "On-prem OpenShift, images from an internal
registry, no public egress" is useful to everyone and identifies nobody. Never
put real hostnames, IPs, or architecture diagrams in this file.

---

## Week 1 — the first eight questions

<!-- Answered in TC1 Step 10. Bring these back from a real conversation. -->

**Who did you ask?** (role, not name)

The Optionality Orchestrator, a researcher and developer on the project's
original team who built early prototypes that did not go forward. Live Zoom
call on 2026-10-13 (recorded), with two of our team: we clicked
through the app while they watched, then asked questions. We did not put the
eight infrastructure questions to them. For this prototype the infrastructure
is ours to decide, so each row says where its answer comes from:

- **Confirmed (our deployment):** true of the running TC1 prototype, and
  checkable in our AWS account.
- **Team decision:** a choice our three-person course team made and owns.
- **From docs, not asked:** the client's production plan, read from the AWS
  grant draft and the technical-preferences note. Nobody has confirmed it.

Next conversation: a Flexion project manager closer to the project, who the
Orchestrator pointed us to. Planned to be booked for the week of 2026-10-19.

| # | Question | Answer |
| :---: | --- | --- |
| 1 | Where do internal apps run? (k8s, ECS, App Service, a VM someone maintains) | **Confirmed (our deployment):** the prototype runs as one container on Amazon ECS (Express Mode) in Flexion's AWS account, with a public HTTPS endpoint and a `/health` check. **From docs, not asked:** the client's planned production shape is serverless (static front end on S3 behind a CDN, Lambda behind API Gateway), where a Python container has no obvious home. |
| 2 | Which cloud? AWS, Azure, GCP, on-prem, several? | **Team decision:** AWS, in Flexion's account, so the prototype is not blocked by the client having no AWS account yet. **From docs, not asked:** the platform itself is planned on AWS under an AWS Imagine Grant; which account production uses is open. |
| 3 | Is there an internal container registry? | **Confirmed (our deployment):** Amazon ECR, in the same Flexion account, holds the image the service runs. Account and repository details are left out because this repo is public. |
| 4 | How do users log in? (Okta, Entra ID, Ping, SAML, homegrown) | **Team decision:** no login. A sign-in step would turn away the explorer this is built for. This departs from the spec, which has the gap view signed in, and from the grant's plan for Amazon Cognito. |
| 5 | Can the app reach the internet? Egress proxy? Allowlist? | **Team decision:** public access is required, so the app must be reachable from the open internet. **Confirmed (our deployment):** it is, at a public HTTPS URL; it calls Amazon Bedrock outbound, and the browser loads the Gradio client from a public CDN (`cdn.jsdelivr.net`). **From docs, not asked:** whether the client's production network allows either. |
| 6 | Where do secrets come from? (Vault, Secrets Manager, Key Vault) | **Team decision:** AWS Secrets Manager when the app needs a secret. **Confirmed (our deployment):** today it needs none; it reaches Bedrock through its ECS task role, so there is no key to store. |
| 7 | Who approves a deployment, and what review does it need? | **Team decision:** our three-person course team approves prototype deployments. We need control over this; it is not a client decision. **From docs, not asked:** the grant's planned platform steward role at the client would own production. |
| 8 | Is there an approved internal LLM endpoint already? | **Team decision:** Amazon Bedrock, with a low-cost model (Claude Haiku 5.5) until further analysis. **Confirmed (our deployment):** that is what the live app calls. The grant also names Bedrock as the platform's model provider, and `llm.py` is provider-agnostic, so a different model is a config change. |

**What surprised you?**

How hard it is to identify the real stakeholders. The person we reached shaped
the project early, but could not say what they would use the tool for, and
pointed us to a project manager closer to the work. And their view that
results this deterministic do not need an AI solution. Pathfinder already
computes the gaps and picks the trainings without a model and uses AI only to
reword them, so we now need to explore whether this project needs AI at all.

**What would you have to change about your app to deploy there?**

**For the prototype: nothing; it is deployed** (rows 1, 3, 5, 6 and 8). One
thing is still open: the page loads the Gradio client from a public CDN at
runtime, and vendoring it into the image would remove that dependency (Step 9
in the challenge README).

**For the client's production platform (from docs, not asked):** the plan is
TypeScript on Next.js with the model behind a provider port, so this Python app
would either run as a small container service beside the API (ECS, which the
plan does not have yet) or be ported into the TypeScript domain as the
`ModelProvider` adapter. If the no-login decision in row 4 holds, Cognito is not
needed for the explorer path.

---

## Week 1 — what your machine told you

<!--
  Paste the egress probe output from Session 1 here. It is evidence, and it
  frequently disagrees with what people believe about their own network.
-->

Run 2026-10-13 from `helpers.preflight.check_egress()` on a personal Mac on a
home network, not a managed firm laptop. 7/7 reachable, no TLS interception,
no proxy or CA environment variables set.

| Host | Why it matters | DNS | TLS | Issuer |
| --- | --- | :---: | :---: | --- |
| pypi.org | Python packages | ok | ok | GlobalSign |
| files.pythonhosted.org | the actual wheel downloads | ok | ok | GlobalSign |
| api.openai.com | the model API | ok | ok | Google Trust Services |
| cdn.jsdelivr.net | the CDN the Week 1 frontend uses | ok | ok | Sectigo |
| huggingface.co | open weights, Weeks 2 and 8 | ok | ok | Amazon |
| registry-1.docker.io | container images | ok | ok | Amazon |
| github.com | this repository | ok | ok | Sectigo |

**Does this match the table above?** It cannot yet: the table above describes
a planned AWS environment that does not exist, and this probe measured my own
network. The useful comparison is against a Lambda or container in the target
account, which is a Week 9 measurement. The one thing this already says: the
course app's CDN dependency works here and may not work there.

---

## Week 2 — could a local model work?

A local model only makes sense if users need model-written wording offline;
first test whether the templates suffice and verify real signal gaps, then
benchmark a small model on a phone if needed, and the app itself would also
have to run on the phone.

---

## Week 6 — who can write to what AI-1 reads

AI-1 reads five kinds of text. Each one can carry an instruction, so each one
is an injection door. *Read from the code and the deploy record (`deploy.md`),
2026-11-16.*

| Source | Who can write there |
| --- | --- |
| Her text | The person using the form: public job seekers, through the client's career explorer. |
| Background chip ids | The same person. Only known ids are kept. |
| The skills wiki (`use_case/data/wiki`, `/data/wiki` in the image) | trailskills.org's editors (American Trails, a third party). `fetch_trailskills_levels.py` and `build_wiki.py` copy it verbatim. From TC6, `screen_wiki.py` screens it before it ships (below). After that, anyone with write access to the build machine or the image. |
| `framework.json` (skill ids, backgrounds, keyword rules) | Our team, in git. The content is copied from the client's career-explorer prototype. |
| `SKILL.md` (skill way only) | By its own header, a product manager. It is the system prompt on that way, and an edit is live on the next request. The repo has no CODEOWNERS file, so review is the only control. |
| `suggest.SYSTEM` and `TOOLS` (tool way, the default) | Our engineers, in code, reviewed. |
| Embeddings cache (`EMBED_CACHE`) | The app process, which rewrites it, and anyone with the volume. It can reorder search results, but it cannot add text. |
| Env (`LLM_*`, `SYSTEM_PROMPT`) | Whoever deploys the container: the ECS task definition. |

The public can write exactly one source that reaches the model as words: her
own text. The wiki is the third-party door. Anyone who can edit trailskills.org,
or the copy we bake in, gets text into every request that retrieves that page.

**Level 0 does not exist for us.** AI-1 runs on closed hosted models: the
Flexion gateway in development (`openai/bedrock/gpt-5.6-luna`) and Bedrock
Claude Haiku 5.5 in the deployed demo (`deploy.md`). We have no logits, so
constrained decoding is not available. The app does not ask for structured
output. Whether the gateway passes `response_format` through to the Bedrock
model is **untested**. The output is already a closed set, enforced in code
rather than by the decoder:

- ids must come from `framework.json`;
- a quote must be her own words;
- the quote must be about the skill (the TC6 evidence check);
- the reason is built by code.

**Attack testing ran on a local model.** *Team decision:* no attack text was
sent to the gateway or to Bedrock. Nobody has approved either for adversarial
testing, and we did not ask. Attacks ran on `qwen2.5:7b` in Ollama on a
laptop, with `bge-m3` embeddings, also local. So the hosted production model
was never attacked. Its leak rate is unknown, not zero.

**What the guardrail ladder needs, and where.**

- The rules rung needs nothing: no model, no network. It is the only rung that
  runs inline, in the image.
- The judge needs an endpoint approved for reading attack text (`GUARDRAIL_*`
  or `INJECTION_*`). It runs only at build time, in `screen_wiki.py`, on the
  machine that builds the wiki. Nothing in the image calls it.
- The classifier would need a 90 MB embedding model from Hugging Face. It is
  declined (`decisions.md`, Week 6), so nothing downloads it.

A deploy must not ship a wiki page that changed since it was screened.
`deploy.md` step 0 runs `screen_wiki.py --check` for that.

---

## Week 9 — the full checklist

<!--
  TC9 extends this same file. Do not start a new one: the point is that the git
  history shows one continuous piece of work from Week 1 to Week 9.
-->

<!-- Week 9 -->

*Started 2026-12-14. The eight Week 1 answers above are not repeated or edited. Rows marked
**Confirmed (our deployment)** were read from the running service on 2026-12-14. Rows marked
**Stated** are what the project team told us and have not been checked with the owner.
Rows marked **Unknown** have not been asked yet.*

### The target shape in production

**Stated:** in production the app is called by the parent application, behind trailskills.org's login. It is not
called directly. Today it is publicly reachable because it is a proof of concept that is not integrated with the
rest of the application. *Stated by the course team on 2026-12-14. Not yet confirmed with the team that owns the parent application.*

### The 22 new questions

| # | Area | Question | Answer | Status |
| :---: | --- | --- | --- | --- |
| 9 | Compute | Is there a GPU pool, and how do you get on it? | No pool of our own is known. The prototype needs none: the model is Claude Haiku 5.5 on Amazon Bedrock. **Stated:** if we self-host an open model, we would use AWS-provided GPU capacity. | Stated |
| 10 | Compute | Who owns the cluster, and what is their intake process? | The prototype runs on one ECS service in a Flexion sandbox account. **Stated:** once development is complete, the app will be deployed to the client's AWS account, so the client owns production. Who in the client's organisation owns it, and their intake process, are not known. | Stated; Unknown for the owner and intake |
| 11 | Images | Is there a base image you must start from? | The image starts from the public `python:3.12-slim`, and runs as a non-root user. **Stated:** the client has no base-image requirement. | Confirmed (our deployment) for what it uses; Stated for the rule |
| 12 | Images | Does an image need scanning or signing before it can run? | Scan-on-push is on for the repository. The latest image has 4 HIGH, 11 MEDIUM and 3 LOW findings. `deploy.md` has no step that stops a deploy on the result. Signing was not checked. Image tags are mutable. **Stated:** the client has no scanning or signing requirement; we will recommend they turn on the default ECR image scan. | Confirmed (our deployment) for today; Stated for the client |
| 13 | Identity | Is SSO terminated before my app, or must I implement it? | **Today:** nothing sits in front of the app and it has no login. **Production (stated):** trailskills.org authenticates the user and the parent application calls ours. **Stated:** our service does not need user information, so it needs no user identity from the parent and implements no SSO. What it still needs is a way to be sure only the parent application can call it (see question 16). | Stated |
| 14 | Identity | How does my app authenticate outward? | Through its ECS task role. There is no key. The role can call only two Bedrock models: Claude Haiku 5.5 and Titan embeddings v2. **Stated:** production in the client's account will use a task role too. | Confirmed (our deployment) for today; Stated for production |
| 15 | Identity | Is workload identity available, or is it secrets? | Workload identity. The task definition has no secrets and three plain environment variables (the model, the embedding model, the region). **Stated:** production will use a task role too. | Confirmed (our deployment) for today; Stated for production |
| 16 | Identity | Is my service reachable except through the gateway? | **Today: no.** It sits behind an internet-facing load balancer, and the task also has a public IP. The task's security group accepts the app port only from the load balancer. **Production (stated): must be yes**, called only by the parent application. That is a **gap to close**: no public path, inbound only from the caller. **Assumption:** the parent application runs in the same AWS account as ours, so the fix is a private path inside one account; this has not been confirmed with the client. | Confirmed (our deployment) for today; Stated for the target; Assumed for the account |
| 17 | Secrets | How are they injected, and how are they rotated? | Nothing to inject or rotate today. **Stated:** production needs no secret today. If one is needed later, it goes in AWS Secrets Manager with rotation enabled. | Confirmed (our deployment) for today; Stated for production |
| 18 | Network | What is on the egress allowlist, and who adds to it? | Today there is no allowlist: the task's security group allows all outbound traffic. **Stated:** in production the service will most likely live in a private subnet, with outbound access only to services in the layer above it (the load balancer, CloudFront, or other services in a public subnet). **Stated:** the app will reach Bedrock through a VPC endpoint, so that traffic does not cross the internet. | Confirmed (our deployment) for today; Stated for production |
| 19 | Network | Which VPC, and what can it reach internally? | The account's default VPC. The task has a public IP. It reaches the internet and Bedrock. No internal systems are reached. **Stated:** in production our service has no internal dependencies; any databases or other internal services belong to other parts of the application, outside the AI scope. Its only outbound need is Bedrock, through a VPC endpoint (question 18). Whether the parent application can reach ours is the open question. | Confirmed (our deployment); Stated for production; Unknown for the parent's access |
| 20 | Data | What classification may this app process? | Unknown. In the prototype the input is free text typed by a job seeker. Behind a login it may be tied to an identifiable user, though our service is stated not to need user information (question 13). The client's classification of this text has not been asked (2026-12-14). | Unknown, to ask the client |
| 21 | Data | May data leave the region? | Unknown. The app runs in `us-east-2` and calls Bedrock there, but the model is addressed through a US cross-Region inference profile (`us.anthropic...`), which can route a request to another US region. Whether the client requires data to stay in one region or in the US has not been asked (2026-12-14). | Unknown, to ask the client |
| 22 | Data | How long may prompts and responses be retained? | Unknown for the client's rule (not asked, 2026-12-14). Today the container logs to CloudWatch, and that log group is set to keep logs for **3 days** (checked 2026-12-14). A new CloudWatch log group keeps logs forever by default, so this setting was changed from the default. What the app writes into the logs, and so whether prompts and responses are in them, has not been checked. | Unknown for the client; Confirmed (our deployment) for today |
| 23 | Data | Is there a DLP scan on egress? | Unknown. None exists in the prototype. Whether the client has data-loss-prevention scanning on outbound traffic has not been asked (2026-12-14), and it is not known whether the client would be able to answer. | Unknown |
| 24 | Models | May I download open weights? From where? | **Stated:** production will mostly use Claude Haiku 5.5 on Amazon Bedrock, because the application's load makes Bedrock the better fit, so downloading open weights is not expected to come up. Whether the client would allow it, and from where, has not been asked. In our own work, open weights came from Ollama and Hugging Face on a developer machine. | Stated; Unknown for the client's rule |
| 25 | Models | Is there a model registry or an approval process? | Unknown. Whether the client keeps a list of approved models, or whether Claude Haiku 5.5 on Bedrock would need approval, has not been asked (2026-12-14). | Unknown |
| 26 | Legacy | What must this integrate with, and who owns it? | **Stated:** the parent application behind trailskills.org is owned by another team at Flexion. How the integration will work will be decided at a later time. | Stated |
| 27 | Legacy | Is it real-time or batch? | Real-time: a person waits for each answer. **Stated:** production works the same way. | Confirmed (our deployment) for today; Stated for production |
| 28 | Process | What review is required, and how long does it take? | Unknown for production. For the prototype, our team approves, and a deploy takes about eight minutes. | Unknown for production |
| 29 | Process | Who is on call for it once it is live? | Unknown. No on-call arrangement for the prototype is known. | Unknown |
| 30 | Process | What is the rollback procedure? | The service rolls back automatically if the new task fails its health checks. A deploy takes about eight minutes. Tags are mutable, so rolling back to a known image relies on the task definition revision, not the tag. **Stated:** production will use the same standard ECS rollback process. | Confirmed (our deployment) for today; Stated for production |

### The checkpoint map

The gates the app has to pass, who owns each, how long it takes, and what unblocks it. "Unknown, not asked yet"
means nobody has been asked (2026-12-14).

| What | Who | How long | What they need |
| --- | --- | --- | --- |
| Initial deployment: set up the client's AWS account and deploy to it with our infrastructure-as-code | Flexion, with the client's account owner | Unknown for this client, not estimated yet | The client's go-ahead to create the account, plus our infrastructure code, the container image, the manifests and `deployment.md` |
| Each later release | Flexion manages the deployment. The client's product owners and the Flexion product owner sign off first. | About 8 minutes to deploy once signed off (measured on the prototype) | The new feature tested, the evals passed, and product owner sign-off |
| Network path: a private subnet, a VPC endpoint to Bedrock, and only the parent application allowed to call us | Flexion. Once our code is in the same repository as the parent application, it is one team, so no outside review. | Unknown, not estimated yet | The agreed way the parent application calls our service, which is decided at a later time |
| Model access: Claude Haiku 5.5 and Titan embeddings enabled on Bedrock in the client's account | Flexion, during the account setup | Done as part of the initial account setup | The client's account in place. No client approval is required. |
| Data sign-off: what data the app may process, whether it must stay in a region, and how long prompts and answers may be kept | The client's product owner and the Flexion product owner | Unknown, not asked yet | A description of what the app receives (free text typed by a job seeker, no user information) and what it logs |
| Integration with the parent application | The other Flexion team that owns the parent application, until our code is in the same repository. After that it is one team. | Unknown, not estimated yet | The agreed way the parent calls our service, which is decided at a later time |
| On-call and support once the app is live | Unknown, not asked yet | Unknown, not asked yet | Who gets alerted and how, and a runbook |

### Egress probe from the deployment target

**Egress probe from the deployment target (2026-12-14).** Run from a one-off task in the sandbox account, on the
prototype's network, which allows all outbound traffic. All 7 Week 1 hosts and the Bedrock runtime host were
reachable (DNS and TLS ok), and every certificate issuer was a public CA, so there is no TLS interception. This
matches the Week 1 laptop run. It is the prototype's network, not the client's. The check was written inline because
`helpers/preflight.py` is not in the image. Production, in a private subnet with a Bedrock VPC endpoint, is expected
to reach Bedrock only. That has not been tested, and needs a run in the client's account once it is set up.

| Host | DNS | TLS | Issuer |
| --- | :---: | :---: | --- |
| pypi.org | ok | ok | GlobalSign |
| files.pythonhosted.org | ok | ok | GlobalSign |
| api.openai.com | ok | ok | Google Trust Services |
| cdn.jsdelivr.net | ok | ok | Sectigo |
| huggingface.co | ok | ok | Amazon |
| registry-1.docker.io | ok | ok | Amazon |
| github.com | ok | ok | Sectigo |
| Bedrock runtime (the app's model host) | ok | ok | Amazon |

### What the account told us that the checklist does not ask

- The task role is narrow on purpose, so a compromised app could call only the two Bedrock models.
- The image scan finds problems, and no deploy step acts on them.
- The AWS side of "reachable only through the gateway" is the one thing that must change before the app goes
  behind the parent application.

### What we still need from a person

1. How the parent application will reach ours. To be decided later with the Flexion team that owns it (question 26).
2. The client's rules on data classification, region, retention and outbound scanning (questions 20 to 23).
3. The client's review before something goes live in their account, and who is on call (questions 28 and 29).
4. Whether the client needs to approve Claude Haiku 5.5 on Bedrock (question 25).
