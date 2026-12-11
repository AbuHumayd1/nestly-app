# Nestly source publication candidate

A sanitized source snapshot for owner review. This is not clearance to publish or deploy. The original private repository and its history remain separate.

This candidate retains the official logo geometry and Inter/Lato fonts with their bundled SIL Open Font License notices. Uncleared campaign/product photography is omitted and replaced by neutral original SVG previews. These source-only previews are not the accepted staging appearance. Runtime product photographs require separately licensed, approved uploads; never use private documents as public media.

No hosted configuration, recovery evidence, private documentation, data dump, secrets or private Git history is included. Payments remain simulated/disabled by default. Only isolated synthetic test fixtures are permitted in CI. Artifact uploads and persistent dependency caches are disabled to avoid extra shared-storage charges.

The standard GitHub-hosted Actions workflows build/test without deployment credentials. They keep the 100/500/100 workloads and strict p95 <300ms gates. Public standard runners can be free; larger/paid runners and self-hosted installations are not configured. Effective branch protections, required checks, fork approval, secret scanning, push protection, vulnerability reporting and final rights/security approval must be verified before owner-authorized publication. See `.publication/` for prepared policy, not active settings.

Future deployment must use the existing owner-controlled private release procedure, a reviewed exact commit, scoped credentials and separate approval. No deployment workflow or hosted auto-deploy binding is enabled by this snapshot.

For local development use Python 3.12+, PostgreSQL, `backend/requirements.txt`, and `npm ci` in `frontend`. Supply secrets privately; never commit `.env` files. Use only explicit loopback synthetic databases for fixtures and performance tests. All proprietary and third-party notices remain applicable.
