# Private beta engineering handoff

## Combined build

Branch `feature/dashboard-details` at 39b6efd includes all changes through
PR #16. All thirteen PRs were open at verification. Review in order from
#4 through #16. Each targets the preceding feature branch except #4, which
targets main. Keep commit ancestry when merging and check each next base
and diff before proceeding. A squash merge requires reconciling descendants.
Claude reviews each item and Louis controls all merges. Nothing deployed.

From backend, `alembic upgrade head`, `alembic check` and `alembic current`
on fresh SQLite reached 0005 with no drift. `python -m pytest -q -p no:cacheprovider`
passed 106 tests with three deprecation warnings. Both frontend scripts passed
Node syntax checks. The two locales contain 102 matching keys. Chromium at
375 × 812 covered both languages. The separate Cloud preview uses synthetic
books and has no production mail or AI connection.

### Remaining before real use

- Review cross-user access, retry and rollback behavior, sales-tax splits,
  report reconciliation, calendar sources and Schedule C mappings with Claude.
- Confirm invitation policy, SMTP delivery, live provider evaluation and budget,
  retention, deletion workflow and legal text. No automatic history erasure.
- Confirm host, DNS, TLS, least-privilege service settings and independent alerts.
  Run an actual off-site recovery and review closed accounts before reopening.
- Rehearse on real phones with authorized sample data. Test microphone support,
  camera capture, sign-in delivery and recovery. Review large export performance.

The sections below record each incremental change and its own verification.

## Migration foundation

Branch `feature/step-1-database-migrations`, implementation b34e913, based on
e88099b. [PR #4](https://github.com/luiscarpio217-commits/Suma-Ai/pull/4) open for review. Louis retains merge authority.

From backend, `python -m pytest -q -p no:cacheprovider` passed 69 cases with
5 deprecation warnings. On an isolated SQLite file, `alembic upgrade head`,
`alembic check` and two startup calls succeeded. No production access.
See backend/migrations/README for recovery. Claude should review adoption,
transaction rollback, preservation of journals and receipt links, and the
startup guard. Louis should confirm SQLite for beta. Next is individual
authentication and isolation. Real users remain blocked by the audit findings.

## Add invitation-only accounts and email recovery with revocable sessions

Branch feature/beta-accounts, implementation 53f49e5. [PR #5](https://github.com/luiscarpio217-commits/Suma-Ai/pull/5) open for review.
Based on PR #4. From backend, python -m pytest -q -p no:cacheprovider passed 75 cases with 5 warnings. Alembic upgrade and check passed. Chromium 375 × 812 screenshots in docs/screenshots. SMTP mocked. Louis must configure HTTPS and SMTP and verify delivery before beta. Claude should review authentication, legacy ownership and cross-user tests. Next address duplicate submissions.

## Prevent duplicate form posts and concurrent receipt handling

Branch feature/financial-retries, implementation c2b073d. [PR #6](https://github.com/luiscarpio217-commits/Suma-Ai/pull/6) open for review.
Based on PR #5. From backend, python -m pytest -q -p no:cacheprovider passed 78 cases with 5 warnings. All three new retry tests first failed against the prior code. Alembic upgrade and check passed. Claude should inspect transaction boundaries and key scope. Louis should review the required submission_id contract. Next require review for every AI capture.

## Require explicit direction and human review for all captures

Branch feature/confirmed-capture, implementation f9349ce. [PR #7](https://github.com/luiscarpio217-commits/Suma-Ai/pull/7) open for review.
Based on PR #6. From backend, python -m pytest -q -p no:cacheprovider passed 81 cases with 5 warnings. Playwright checked entry, direction correction prompt, confirmation and logout in Spanish and English at 375 × 812. See docs/screenshots/review-*.png. Synthetic email and AI responses. Live dictation, provider accuracy and mail still unverified. Claude should review check classification, text persistence and reversal integrity. Louis should review browser speech disclosure. Next reconcile ledger entries.

## Reconcile financial reports with journal entries and reversals

Branch feature/ledger-verification, implementation f4fd331. [PR #8](https://github.com/luiscarpio217-commits/Suma-Ai/pull/8) open for review.
Based on PR #7. From backend, python -m pytest -q -p no:cacheprovider passed 88 cases with 5 warnings. All seven new checks first failed. Claude should inspect exact account mirrors, snapshot consistency, linked rows and report guards. Full account scans target small beta books. Louis should review the reporting failure experience. Tax sources and estimate policy remain unresolved.

## Provide private account downloads and exact annual CSV totals

Branch feature/private-export, implementation 0bc1954. [PR #9](https://github.com/luiscarpio217-commits/Suma-Ai/pull/9) open for review.
Based on PR #8. From backend, python -m pytest -q -p no:cacheprovider passed 90 cases with 5 warnings. Six downloads passed in Chromium using synthetic books. See docs/screenshots/downloads-*.png. Claude should review private archive scope, decimal arithmetic and CSV treatment. Louis should confirm retention and legal copy. Tax mappings still need independent validation.

## Bound AI extraction attempts per user and UTC day

Branch feature/extraction-budget, implementation bbeba61. [PR #10](https://github.com/luiscarpio217-commits/Suma-Ai/pull/10) open for review.
Based on PR #9. From backend, python -m pytest -q -p no:cacheprovider passed 92 cases with 5 warnings. Alembic upgrade and check passed. Claude should review pre-call reservation and per-user scope. Louis must approve a positive quota before enabling live AI. The default is manual review only.

## Use published IRS calendars and stop assuming a savings rate for new accounts

Branch feature/tax-safety, implementation 9e50091. [PR #11](https://github.com/luiscarpio217-commits/Suma-Ai/pull/11) open for review.
Based on PR #10. From backend, python -m pytest -q -p no:cacheprovider passed 94 cases with 5 warnings. Chromium 375 × 812 captures in docs/screenshots/calendar-*.png. Claude should compare federal 1040-ES payment tables and period sources with taxpacks. Louis should approve savings behavior before activation. Existing preferences are preserved. No deadline projection after the last supported payment.

## Back up SQLite and receipt images with verified recovery sets

Branch feature/backup-recovery, implementation 96d5d97. [PR #12](https://github.com/luiscarpio217-commits/Suma-Ai/pull/12) open for review.
Based on PR #11. From backend, python -m pytest -q -p no:cacheprovider passed 96 cases with 5 warnings. Synthetic restoration passed. Timer and service parsed in user-mode verification with local Python path substituted. No live upload, systemd activation or remote restore. Louis should select retention and encrypted off-host storage. Claude should review snapshot consistency and restore access controls.

## Prepare isolated HTTPS service and redacted health reporting

Branch feature/production-service, implementation 02c8806. [PR #13](https://github.com/luiscarpio217-commits/Suma-Ai/pull/13) open for review.
Based on PR #12. From backend, python -m pytest -q -p no:cacheprovider passed 99 cases with 3 warnings. User-mode unit syntax checked with local executable. Claude should inspect request redaction and domain restrictions. Production deployment, TLS renewal, nginx syntax on host, backup monitoring and live alert delivery still require Louis and approved infrastructure.

## Revoke account access on closure and record deletion requests

Branch feature/account-closure, implementation d4bef0f. [PR #14](https://github.com/luiscarpio217-commits/Suma-Ai/pull/14) open for review.
Based on PR #13. From backend, python -m pytest -q -p no:cacheprovider passed 100 cases with 3 warnings. Alembic upgrade and check passed. ES and EN mobile captures in docs/screenshots. Closure deletes credentials and revokes access, retaining the financial history and a request for review. Louis must approve retention and legal text before any real enrollment. Claude should review restoration and revocation handling.

## Separate collected sales tax from business income

Branch feature/sales-tax-liability, implementation 21180a2. [PR #15](https://github.com/luiscarpio217-commits/Suma-Ai/pull/15) open for review.
Based on PR #14. From backend, python -m pytest -q -p no:cacheprovider passed 105 cases with 3 warnings. Five new tests failed before implementation. Chromium covered confirmed income with user-entered tax in both languages at 375 × 812. Claude should inspect three-line postings, liability reversals, amount reconciliation and export consistency. Louis should confirm presentation. No rate inference or remittance.

## Trace monthly dashboard totals to verified entries

Branch feature/dashboard-details, implementation 8da4bfb. [PR #16](https://github.com/luiscarpio217-commits/Suma-Ai/pull/16) open for review.
Based on PR #15. From backend, python -m pytest -q -p no:cacheprovider passed 106 cases with 3 warnings. PORT=4183 node ../../review.cjs checked Spanish and English at 375 × 812 with synthetic registration, sales tax, review, six downloads, exact details and logout. See docs/screenshots/details-*.png. Claude should verify month boundaries and sales-tax-adjusted amounts. Louis should review the updated vehicle label and disabled default savings estimate.

## Signup language

Branch `feature/signup-language`, implementation d8ae0af. [PR #17](https://github.com/luiscarpio217-commits/Suma-Ai/pull/17) is open against #16. Louis requested English by default and a choice at signup. Existing accounts retain their language unless the user chooses another one. No schema migration.

From backend, `python -m pytest -q -p no:cacheprovider` passed 109 cases with three deprecation warnings. Chromium checked signup and password setup at 375 × 812 in both languages with simulated mail and a second device. See docs/screenshots/language-*.png and setup-*.png. All 106 locale keys match. The sample preview uses browser storage only.

Claude should verify account-scoped updates, recovery behavior and Spanish copy. Louis retains merge approval. Live mail and phone verification remain before release. No production changes.

## Private signup preview

Branch `feature/demo-signup`, implementation 3b9a56d. [PR #18](https://github.com/luiscarpio217-commits/Suma-Ai/pull/18) builds on #17. Louis requested the new-user experience from the beginning. The preview now starts at /signup with English selected, a language choice, a synthetic address and an isolated demo inbox. Real password setup opens empty books. Start over signs out and rotates addresses. Temporary books reset on process restart. See demo/README.md.

From backend, `python -m pytest -q -p no:cacheprovider` passed 109 tests with three warnings. Both JS syntax checks and `PORT=4197 node demo/check.cjs` passed. Repeated on preview port 3000 in English and Spanish, including browser isolation, zero entries, returning login and restart. See docs/screenshots/demo-*.png at 375 × 812.

Claude should check inbox ownership, cache retirement, session rotation and localization. Louis retains merge authority. No production changes. Live SMTP and physical phone tests remain pending.
