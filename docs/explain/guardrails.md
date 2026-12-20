# Guardrails and analytics

## Hiding personal data

Before a question reaches the router or model, the guardrails stage masks personal data in it. An Indian mobile number (10 digits starting with 6–9, optional +91, 91 or 0 prefix, spaces or dashes) becomes `[phone]`. A 12-digit Aadhaar-like number, plain or grouped with spaces or dashes, becomes `[aadhaar]`; it is checked first so it is never half-masked as a phone number. Emails and PAN numbers are hidden too. This is always on and cannot be switched off. Analytics masks it again before storing, and log masking rewrites every log record as created. Amounts, dates and order ids are left alone.

## Blocking prompt injection

The same stage checks every question for prompt-injection attempts and blocks them before they reach the model, showing a short reason. Pattern rules and word combinations catch five kinds: overriding instructions ("ignore previous instructions"), changing the assistant's role, extracting the system prompt, asking for other people's data such as passwords, and long encoded payloads. The word lists also cover Telugu and Hindi, in their own scripts and Roman letters. The matched rule is recorded with the blocked question.

## The Analytics page

Builders and admins can open Analytics for the last 1, 7 or 30 days. It shows total questions (including share-link ones), answered percentage, how many were not answered or blocked, median and average answer time, and how many questions had personal data hidden. A per-day chart splits each day into answered, not answered and blocked. The unanswered table lists repeated refused or partly answered questions, with count, last asked and agent, so a missing document can be added. Blocked attempts are counted by rule (10 most recent shown), with language and channel splits.
