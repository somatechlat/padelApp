# 10 — Versioning & Release Policy

## 10.1 Document Identification

| Attribute | Value |
|-----------|-------|
| Project | Padel Court Reservation & Management System |
| Document | Versioning & Release Policy |
| Document ID | SRS-PADEL-001-10 |
| Version | 1.0 |
| Status | Normative — enforced |
| Date | 2026-12-18 |
| Parent document | SRS-PADEL-001 v1.4 (`00-document-control.md` §0.4) |
| Standards | ISO 9001:2015 §8.6 (release of products), ISO/IEC/IEEE 29148:2018 |
| Enforcement | `mobile/tool/release_ipa.sh` (automated guards, §10.5) |
| Classification | Internal — Confidential |

## 10.2 Revision History

| Version | Date | Author | Description |
|---------|------|--------|-------------|
| 1.0 | 2026-12-18 | Engineering | Initial policy. Codifies Semantic Versioning as observed in releases 1.0.0 → 1.1.0 → 1.2.0 after an operator query on why 1.2.0 was not 1.1.1. |

---

## 10.3 Purpose

Every future agent or engineer changing this repository **must** classify each
release and bump the version accordingly. A version number is not a label: it
communicates the *kind* of change to users, testers, the App Store, and other
agents. Wrong bumps (e.g. shipping new features as a PATCH, or jumping MAJOR
without cause) are **non-conformities** under this policy.

## 10.4 Normative Rules — Semantic Versioning (`MAJOR.MINOR.PATCH`)

| Bump | When to use | Examples |
|------|-------------|----------|
| **PATCH** `1.2.x` | Bug fixes, polish, performance, wording, **no new user-visible functionality** | fixing a layout overflow, Twemoji artwork polish in the emoji picker, translation corrections |
| **MINOR** `1.x.0` | New features or behavior, backward compatible | a malla change-set (new screens, new chips, new admin content), new optional API fields |
| **MAJOR** `x.0.0` | Breaking changes for users or the API contract | removing/replacing a user flow, breaking REST contract, forced data migration, rebranding requiring a fresh listing |

### 10.4.1 Binding constraints

1. **PATCH releases must contain zero features.** If the change set adds any
   user-visible functionality, it is a MINOR — no exceptions.
2. **MAJOR bumps require the operator's explicit approval** before release,
   recorded as `MAJOR_BUMP_REASON` (see §10.5). Never bump MAJOR "because it
   feels big".
3. **Version strings strictly increase** across release trains. Never reuse or
   lower a released `MAJOR.MINOR.PATCH`.
4. **Build numbers (`+NN`) strictly increase and are never reused**, for every
   binary uploaded to TestFlight/Play, even for the same marketing version.
   Build numbers are shared across trains (monotonic counter, currently 16).
5. **One source of truth**: `mobile/pubspec.yaml` `version: X.Y.Z+NN` drives
   both iOS (`CFBundleShortVersionString` + `CFBundleVersion`) and Android
   (`versionName` + `versionCode`). Do not version them separately.
6. **Released trains are closed**: once a version is in review or shipped, its
   content is frozen. New changes go into the *next* version, never into a
   train already submitted (builds may be added to an open train only before
   submission).

### 10.4.2 Worked example (why 1.2.0, not 1.1.1)

The 2026-12 change-set (M18, F-0107…F-0124) added ~18 new requirements —
gallery, eligibility chips, change-request flow, emoji picker, strict level
match. That is new functionality ⇒ **MINOR**: `1.1.0 → 1.2.0`. A `1.1.1` would
have falsely advertised "fixes only". The earlier `1.0.0 → 1.1.0` jump followed
the same rule. `1.2.1` is reserved for the next fixes/polish-only release.

### 10.4.3 Release history

| Version | Build(s) | Bump type | Content class |
|---------|----------|-----------|---------------|
| 1.0.0 | 10–13 | — (initial) | First release (rejected 90186/90062, trains fixed) |
| 1.1.0 | 14–15 | MINOR | Fixes + features (auth hardening, i18n, payment progress) |
| 1.2.0 | 16 | MINOR | M18 change-set (December malla) — **live on the App Store since 2026-12-18** |
| 1.3.0 | — | MINOR | Reserved: next feature set + LIM-04 store-metadata fix (operator decision 2026-12-18) + optional Twemoji palette polish |

## 10.5 Enforcement

### 10.5.1 Automated (`mobile/tool/release_ipa.sh`)

The release script refuses to run when:

| Guard | Condition | Behavior |
|-------|-----------|----------|
| G1 — Major bump | `MAJOR` differs from highest released version | **Fatal** unless `ALLOW_MAJOR_BUMP=1` **and** `MAJOR_BUMP_REASON` (non-empty) are set; the reason is echoed into the release log |
| G2 — Patch with features | PATCH bump while `feat:` commits exist since the previous version change | **Warning** (heuristic) — review the commit list and upgrade to MINOR if any feature shipped |
| G3 — Train closed | version already released | Auto-bump to next MINOR train (pre-existing behavior) |
| G4 — Build monotonic | build ≤ highest uploaded build | Auto-increment (pre-existing behavior) |
| G5 — Loopback API | `API_BASE_URL` points at localhost | Fatal (pre-existing behavior) |

### 10.5.2 Process

1. Every release records its bump type and justification in
   `docs/srs/09-delivery-verification-record.md` (§9.4) and the A2A ledger.
2. Code review checks the bump matches the commit set (rule 10.4.1.1).
3. Baseline changes to this policy itself go through `00-document-control.md` §0.4.

## 10.6 Deviations

Deviating from this policy requires the operator's approval, recorded in the
change log of `00-document-control.md` with rationale. Silent deviations are
non-conformities.

## 10.7 Sign-off

| Role | Name | Date | Signature |
|------|------|------|-----------|
| Product Owner / Client | TBD | | |
| Technical Lead | TBD | | |
