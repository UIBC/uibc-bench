# Security Policy

## Supported versions

Only the latest commit on the default branch receives security fixes. This repository does not maintain long-term-support branches; if you are running a pinned version, state the commit SHA when you report.

## Reporting a vulnerability

Please use GitHub Private Vulnerability Reporting ("Report a vulnerability" under the Security tab). If that is unavailable, open a minimal issue that says only that you have a security report and how to reach you — do not put exploit detail, payloads, or reproduction steps in a public issue.

Useful in a report:

- affected commit SHA and, if relevant, the version string you saw;
- the smallest reproduction you can build, and whether it is deterministic;
- what an attacker gains, stated as a capability ("can make the verifier accept a forged entry") rather than a severity label;
- whether the issue is already public anywhere.

## What we will do

- Acknowledge within 7 days.
- Give an initial assessment within 30 days: accepted, needs more information, or out of scope, with the reason.
- If accepted, agree a disclosure date with you before publishing. Our default is 90 days from acknowledgement, shortened if the issue is already public and lengthened only with your agreement.
- Credit you in the advisory unless you ask us not to.

We do not run a paid bounty programme, and we will not pretend otherwise.

## Scope

In scope: the code and schemas in this repository, and any published verification procedure that this repository defines.

Out of scope, and please do not spend time on them here: findings that depend only on a compromised maintainer account or on GitHub itself; reports generated solely by a scanner with no demonstrated impact; missing hardening headers on documentation-only pages; and anything about a third-party implementation of this specification — report that to its own maintainers.

## A note on what this repository does not claim

A passing test suite here means the code agrees with the test vectors shipped with it. It is not a security certification, and it is not an independent audit. Where a check has not been run, the documentation says so; treat any claim in this repository that lacks a commit SHA and a command as unverified.

## Machine-readable pointer

`/.well-known/security.txt` is not served by this repository. If you need a signed contact, ask in the advisory thread and we will provide one.