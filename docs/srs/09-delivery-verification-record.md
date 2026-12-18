# 09 — Delivery & Verification Record

## 9.1 Document Identification

| Attribute | Value |
|-----------|-------|
| Project | Padel Court Reservation & Management System |
| Document | Delivery & Verification Record |
| Document ID | SRS-PADEL-001-09 |
| Version | 1.0 |
| Status | Released |
| Date | 2026-12-18 |
| Parent document | SRS-PADEL-001 v1.3 (`00-document-control.md`) |
| Standards | ISO/IEC/IEEE 29148:2018, ISO 9001:2015 (§8.6 release of products), ISO/IEC 25010:2011 |
| Classification | Internal — Confidential |

## 9.2 Revision History

| Version | Date | Author | Description |
|---------|------|--------|-------------|
| 1.0 | 2026-12-18 | Engineering | Initial record: M18 (malla de diciembre) delivery, production deployment, visual verification in the iOS simulator, store submissions. |

---

## 9.3 Scope of This Delivery

Release of the v1.3 baseline (module **M18**, F-0107…F-0124) covering the
operator's change list `docs/plans/2026-12-15-malla-de-cambios.md` (sections
A–J + iOS/Store). Nothing outside that list was removed; additions followed the
operator's "SOLO AÑADE" rule (e.g. F-0117: hero CTA and big button coexist).

## 9.4 Delivery Items

> Version bumps follow the normative policy `10-versioning-release-policy.md`
> (PATCH = fixes only · MINOR = features · MAJOR = breaking, operator-approved).

| Item | Target | Version / Build | Bump | Status | Date |
|------|--------|-----------------|------|--------|------|
| Backend (Django + DRF) | Production `140.82.15.48` (`/opt/padelapp`, compose `andespadel-prod`) | `main` @ release train | — | ✅ Deployed & live | 2026-12 |
| Admin panel | Same deployment | same | — | ✅ Live | 2026-12 |
| Android APK | Club landing `padelapp.apk` (no Play Store, per F-0123) | 1.2.0 | MINOR (M18 features) | ✅ Published | 2026-12 |
| iOS app | App Store Connect (F-0124) | 1.2.0 (build 16) | MINOR (M18 features) | ✅ **READY_FOR_DISTRIBUTION** — live on the App Store since 2026-12-18T20:27Z (submission `c7235ad1` COMPLETE) | 2026-12-18 |
| Mobile source | Git `main` | commits through `cb2fcd6` | — | ✅ Pushed | 2026-12-18 |
| Next release (reserved) | — | **1.3.0** | MINOR (next feature set) + **LIM-04 metadata fix** (card-payment and pt/ca claims removed, both locales) + optional Twemoji palette polish | Planned (operator decision 2026-12-18) | — |

## 9.5 Verification Evidence (iOS simulator vs production)

All functional acceptance checks were executed against the **live production
API** on an iPhone 16e simulator (iOS runtime 26.3.1) with real screenshots.

| TC | Artifact | Result |
|----|----------|--------|
| TC-0107 | `capture_register_test.dart` register snapshot (mandatory Nivel + Categoría) | Pass |
| TC-0108 | `app_journeys_test.dart` f30 profile (Intermedio / Segunda echo) | Pass |
| TC-0111 | `capture_fixes_test.dart` f20 event cards with Nivel/Categoría chips | Pass |
| TC-0112 | `capture_fixes_test.dart` f21 "YA NO ME APUNTO" join/unjoin | Pass |
| TC-0114 | `capture_fixes_test.dart` C13 price breakdown (wraps, not truncated) | Pass |
| TC-0117 | `app_journeys_test.dart` f01 home hero CTA + big RESERVA AHORA | Pass |
| TC-0118 | `capture_fixes_test.dart` f05 "Fotos del Club" slider | Pass |
| TC-0119 | `app_journeys_test.dart` photo-viewer snapshot | Pass |
| TC-0122 | `capture_emoji_test.dart` e02 emoji palette (colored artwork) | Pass |
| TC-0109 / TC-0110 / TC-0113 / TC-0115 / TC-0116 / TC-0120 / TC-0121 | Automated suites (`apps/*/tests*`, `mobile/test/malla_widgets_test.dart`) | Pass |

Automated results at release time:

- `flutter test` — 70/70 passed.
- `flutter analyze` — no issues.
- Backend suites (`pytest`/`manage.py test` incl. `tests_malla_*`) — green at deploy.

## 9.6 Known Limitations & Deviations

| ID | Item | Disposition |
|----|------|-------------|
| LIM-01 | Color emoji render as tofu **in the iOS 26.3/26.3.1 simulator runtime** (broken `AppleColorEmoji` — Apple defect, [flutter/flutter#183828](https://github.com/flutter/flutter/issues/183828)). | Accepted. Simulator-only; real devices render emoji natively. Mitigation: emoji picker displays bundled Twemoji artwork (F-0122, CC-BY 4.0 in `THIRD_PARTY_NOTICES.md`). Runtime upgrade blocked on macOS update (out of scope per operator). |
| LIM-02 | Real push delivery (APNs/FCM) not exercisable in the simulator (no APNs token). | Accepted. Push payloads verified server-side; on-device validation pending review/production usage. |
| LIM-03 | iOS release pending Apple review. | **Closed.** Apple approved and released 1.2.0 on 2026-12-18 (submission `COMPLETE`, `READY_FOR_DISTRIBUTION`). |
| LIM-04 | The live App Store listing (es-MX **and** en-US descriptions) claims "pagos con tarjeta" (card payments — removed from scope, transfer + cash only) and "portugués y catalán" languages (dropped, Spanish + English only). | **Deferred by operator decision (2026-12-18):** fix rides the next feature release (1.3.0) metadata, both locales. Live metadata is locked by Apple (API 409 STATE_ERROR), so it cannot be fixed on 1.2.0. Resolved text ready: "transferencia bancaria o en efectivo en el club" + "español e inglés". |

## 9.7 Conformance Statement

- Every F-0107…F-0124 requirement is mapped in `07-traceability-matrix.md` and
  has a verification method and acceptance criteria in `08-verification-matrix.md`.
- No business value is hardcoded in the mobile client (F-0121); values are
  admin/API-driven and contract violations fail loudly.
- Code comments audited against the current code on 2026-12-18 (A4 strict-match
  semantics corrected in `apps/events/models.py`; emoji palette provenance
  documented in `mobile/lib/core/widgets/emoji_picker_button.dart`).

## 9.8 Sign-off

| Role | Name | Date | Signature |
|------|------|------|-----------|
| Product Owner / Client | TBD | | |
| Technical Lead | TBD | | |
| QA Lead | TBD | | |

> Released for production use pending formal sign-off.
