# Client Brief — Media Wave Interactive Pvt. Ltd. (MWI)

## The Client

**Media Wave Interactive Pvt. Ltd. (MWI)** is an Indian interactive live-streaming platform for gaming, IRL (In Real Life), and esports creators.

Headquartered in Bengaluru, with live-video ingestion and CDN operations centered in Mumbai, MWI operates a platform where creators broadcast live, viewers interact through chat and virtual gifts, and creators earn revenue through subscriptions, advertising, and virtual currency.

### Creator Tiers
The platform supports three creator tiers:
- **Partner:** Established creators with premium monetization benefits and contractual agreements.
- **Affiliate:** Growing creators eligible for selected monetization features.
- **Standard:** Regular creators with basic platform access.

*Note: Many creators are represented by external talent management agencies.*

### Organizational Structure
MWI has several departments responsible for operating the business:
- Infrastructure
- Engineering
- Partnerships
- Trust & Safety
- Finance
- Legal
- Product
- Communications
- HR

---

## How MWI Makes Money

MWI operates a multi-stream monetization model built around creator activity and viewer engagement.

### Primary Revenue Streams
- **Advertising:** Revenue generated from advertisements displayed during live streams, distributed between MWI and creators according to their tier-based revenue-sharing agreements.
- **Channel Subscriptions:** Viewers pay recurring fees to subscribe to their favorite creators.
- **MWI Gems:** Viewers purchase prepaid virtual currency packs using Indian Rupees (INR), which they can spend on the platform.
- **Super-Crown Gifts:** Viewers send real-time virtual gifts to creators during live streams.

### Financial Process
1. Viewers purchase MWI Gems.
2. Viewers spend Gems on Super-Crown gifts or other eligible features.
3. Platform transactions are recorded and reconciled.
4. Creator earnings are calculated according to monetization policies and creator tiers.
5. Earnings are adjusted for applicable fees, commissions, and contractual revenue shares.
6. Finance processes periodic creator payouts.

External talent management agencies may also participate in creator revenue arrangements.

> **Revenue accuracy is critical:** A mismatch between viewer transactions, creator earnings, agency commissions, and actual payouts can create financial disputes and damage creator relationships.

---

## How MWI Adds Value

MWI provides creators with the infrastructure, audience, and monetization tools required to build sustainable live-streaming businesses. Its value comes from four major areas:
- **Streaming infrastructure:** RTMP/RTMPS ingestion, adaptive HLS playback, WebRTC-based ultra-low-latency features, and CDN delivery.
- **Creator monetization:** Multiple revenue streams that allow creators to earn from their audiences.
- **Audience engagement:** Live chat, subscriptions, and real-time virtual gifting.
- **Creator ecosystem:** Partnerships with agencies, creator-tier programs, and operational support.

However, running a live-streaming business requires coordination across infrastructure, finance, engineering, trust and safety, legal, and partnerships. Information about a single incident or business decision may be distributed across several systems. 

For example, understanding why a creator's payout was delayed might require checking a payment gateway log, the creator's financial records, a payout record, an internal Slack discussion, and an email from the Finance department. The information exists, but finding and connecting it is difficult.

---

## The Problem

MWI generates enormous amounts of operational and business information across different systems. This information is stored in:
- **SQLite database:** Employee records, creator profiles, transactions, payouts, and operational data.
- **System logs:** Application errors, streaming infrastructure events, ingestion failures, and service incidents.
- **Cloud ACL logs:** Access-control changes and infrastructure permissions.
- **Moderation logs:** Content moderation actions and Trust & Safety events.
- **Payment gateway logs:** Payment failures, transaction processing, and reconciliation events.
- **Authentication logs:** Login attempts, access events, and authentication failures.
- **Corporate emails:** Internal discussions, approvals, decisions, and external agency communications.
- **Slack:** Real-time discussions, incident investigations, and cross-department coordination.
- **Company documents:** Policies, architecture specifications, SOPs, postmortems, runbooks, and town hall documents.

### The Challenge of Disconnected Sources
An employee investigating an issue may need to:
1. Search the SQLite database for a creator or transaction.
2. Locate relevant payment or infrastructure logs.
3. Search Slack for discussions about the incident.
4. Find related email approvals or communications.
5. Read company policies and SOPs.
6. Manually connect the evidence to understand what happened.

This manual process is:
- **Time-consuming:** Employees spend considerable time switching between systems.
- **Fragmented:** Relevant evidence is distributed across multiple formats and departments.
- **Repetitive:** Different employees investigate similar incidents independently.
- **Error-prone:** Important evidence can be overlooked or misinterpreted.
- **Difficult to audit:** Decisions need to be supported by verifiable evidence from original sources.

Hiring more operational staff does not solve the underlying information-discovery problem. MWI needs a centralized investigation system that can understand questions, retrieve evidence across different enterprise data sources, and connect related events.

---

## What They Want

An internal AI-powered investigation assistant — **MWI Intelligence Copilot** — that allows authorized MWI employees to investigate business and operational questions using natural language.

### Core System Requirements
- Allow employees to ask questions in plain English.
- Search across PDFs, DOCX, Markdown, TXT, JSON, CSV, emails, Slack messages, logs, and SQLite databases.
- Retrieve relevant information from multiple sources for a single question.
- Connect related records using identifiers such as creator IDs, employee IDs, transaction IDs, payout IDs, and incident references.
- Generate answers grounded exclusively in the provided enterprise dataset.
- Provide exact citations for every important factual claim.
- Display the underlying evidence so employees can independently verify answers.
- Identify conflicting or missing evidence instead of making assumptions.
- Maintain conversation history so employees can revisit previous investigations.
- Support role-appropriate access to sensitive enterprise information.

*The assistant should function as an investigation layer over MWI's existing enterprise data rather than replacing the underlying systems.*

---

## Example Investigation Questions

The current investigation dataset contains company records covering **July 1, 2026, through November 25, 2026**. The assistant should handle complex questions that require combining information from multiple sources.

### 1. Creator Monetization and Payout Investigation
A creator reports receiving less money than expected. Investigate the creator's monetization activity, including advertising revenue, channel subscriptions, MWI Gems, and Super-Crown gifts.
- What was the creator's total recorded earning?
- What deductions, commissions, or revenue-sharing adjustments were applied?
- What amount was ultimately paid?
- Can every difference be explained using the available financial records and policies?

### 2. Payment Gateway Failure Investigation
Finance reports an unusual number of failed viewer payments.
- Which payment transactions failed?
- What errors were returned by the payment gateway?
- Were the failures concentrated within a particular time window?
- Did Engineering or Finance discuss the issue in Slack or email?
- What was the documented resolution?

### 3. Creator Payout Delay Investigation
An agency escalates a complaint about delayed creator payouts.
- Which creators were affected?
- What were their expected and actual payout statuses?
- Were there payment gateway failures or reconciliation issues?
- Did any internal approval or policy requirement delay processing?
- Which department was responsible for handling the issue?

### 4. Streaming Infrastructure Incident Investigation
Viewers report buffering, stream interruptions, and playback failures.
- Which infrastructure incidents occurred during the reported period?
- Were RTMP ingestion, HLS delivery, WebRTC, or CDN services affected?
- Which creators or streams were impacted?
- What do system logs and infrastructure postmortems indicate?
- Were the incidents resolved, and what preventive actions were documented?

### 5. Creator Tier and Monetization Policy Investigation
A creator disputes their revenue-sharing percentage.
- What tier was the creator assigned to during the relevant period?
- Which monetization policy applied?
- Were there any changes to their creator tier?
- Were agency agreements involved?
- Does the recorded payout calculation match the applicable policy and agreement?

### 6. Trust & Safety Investigation
A creator claims that their account was unfairly restricted.
- What moderation actions were recorded?
- Which policy provisions were referenced?
- Were there previous moderation warnings?
- Did the creator appeal the decision?
- What communications or internal discussions explain the final action?

### 7. Security and Access-Control Investigation
An unexpected access-control change is detected in MWI's cloud infrastructure.
- Which account or employee initiated the change?
- What permissions were modified?
- When did the change occur?
- Was the activity authorized?
- Are there related authentication events, Slack discussions, or approval emails?

### 8. Employee and Organizational Investigation
A department head wants to understand responsibility for a particular operational incident.
- Which employees were involved?
- Which departments participated?
- Who raised the initial issue?
- Who approved the proposed resolution?
- Which actions were assigned and completed?

### 9. Cross-Department Incident Timeline
Management wants a complete timeline of a major incident.
- When was the issue first detected?
- Which logs recorded the initial failure?
- When was it escalated to Engineering?
- What discussions took place in Slack?
- Were external communications sent?
- When was the incident resolved?
- What preventive measures were agreed upon?

### 10. Evidence-Based Business Investigation
An executive asks whether MWI experienced a significant increase in operational or financial issues during the dataset period.
- What payment, infrastructure, moderation, or authentication incidents were recorded?
- Which departments were involved?
- What patterns can be established from the available records?
- Which conclusions are directly supported by the evidence?
- What information is missing to establish a definitive trend?

*The assistant must distinguish between documented facts, reasonable interpretations, and questions that cannot be answered from the available dataset.*

---

## What "Trust" Means Here

MWI operates a platform where financial transactions, creator relationships, infrastructure reliability, and user safety are critical. A confident but incorrect answer could lead to:
- Incorrect creator payouts.
- Unjustified account restrictions.
- Incorrect incident attribution.
- Security and compliance risks.
- Poor management decisions.
- Disputes with external agencies and business partners.

Therefore, the assistant must follow **strict evidence requirements**:

1. **Never invent facts:** If information is missing from the dataset, the assistant must explicitly say so. It must not fabricate employee actions, financial amounts, incident causes, or policy interpretations.
2. **Always cite:** Every important factual claim must have an exact source citation using these supported formats:
   - **Documents:** `[DOC: filename#p<page>]` or a document section.
   - **SQLite:** `[SQL: table:primary_key]`
   - **Logs:** `[LOG: filename:line_number]`
   - **Emails:** `[EMAIL: email_id]`
   - **Slack:** `[SLACK: message_id]`
3. **Show underlying evidence:** The assistant must display the original passages, database records, log entries, or messages supporting its answer so employees can verify evidence without manually searching the entire repository.
4. **Connect evidence across sources:** When an answer involves multiple systems, the assistant should connect relevant records and explain how they relate (e.g., combining a creator record, transaction records, payout information, payment gateway logs, and an internal email).
5. **Distinguish facts from assumptions:** The assistant must clearly distinguish:
   - Directly documented facts.
   - Conclusions supported by multiple pieces of evidence.
   - Interpretations that require caution.
   - Information that is unavailable.

> **A wrong but confident answer is worse than no answer.**

---

## Constraints

- **Dataset:** MWI enterprise investigation repository.
- **Time window:** July 1, 2026 – November 25, 2026.
- **Timezone:** Strict UTC using ISO-8601 timestamps.
- **Currency:** Indian Rupees (INR / ₹).
- **Data sources:** SQLite, CSV, JSON, PDF, DOCX, Markdown, TXT, email threads, Slack messages, and operational logs.
- **Database:** `mwi_enterprise.db`.
- **Users:** Authorized employees across MWI departments.
- **Departments:** Infrastructure, Engineering, Partnerships, Trust & Safety, Finance, Legal, Product, Communications, and HR.
- **Geography:** Bengaluru headquarters and Mumbai streaming infrastructure operations.
- **Hosting:** A practical, scalable cloud deployment suitable for an enterprise investigation application.
- **Architecture:** Retrieval-Augmented Generation (RAG) with structured database querying and hybrid retrieval where appropriate.
- **Evidence:** Exact source-level citations are mandatory.
- **Currency and time consistency:** All financial calculations must use INR, and all timestamps must be interpreted in UTC.

---

## Out of Scope (Explicitly)

The system is an investigation and knowledge-discovery assistant, **not** an autonomous decision-making agent. It will explicitly **not** perform the following actions:
- Making financial decisions or automatically initiating creator payouts.
- Automatically banning, suspending, or restricting creators.
- Modifying source databases or enterprise records.
- Executing infrastructure changes or modifying cloud permissions.
- Sending emails or Slack messages on behalf of employees.
- Generating facts from external news, websites, or unsupported data sources.
- Making conclusions that cannot be grounded in the provided dataset.
- Replacing existing enterprise applications.
- Automatically approving financial, legal, or HR decisions.

---

## Definition of Done

MWI selects a pilot group of employees from five key departments:
1. Engineering
2. Infrastructure
3. Finance
4. Trust & Safety
5. Partnerships

The pilot group uses **MWI Intelligence Copilot for one week** to investigate real business and operational questions using the provided enterprise dataset.

### Pilot Success Criteria
- Employees can ask natural-language questions without knowing the underlying database schema or file structure.
- The assistant retrieves relevant evidence across multiple data formats.
- Answers include accurate, verifiable source citations.
- Financial and operational answers are consistent with the underlying records.
- The assistant refuses to make unsupported claims.
- Cross-source investigations take significantly less time than manual investigation.
- Employees report measurable improvements in investigation speed and productivity.

> **Primary Success Metric:** Reduce the time employees spend searching, correlating, and verifying enterprise information by **at least 50%** during the pilot.

If the pilot demonstrates reliable answers, accurate citations, and meaningful time savings, MWI plans to expand the assistant across its departments.