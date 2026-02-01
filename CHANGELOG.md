# Changelog

## [Unreleased]
### Added
- Canonical EditSpec op normalization and dict-op validation.
- Policy override merge behavior with effective policy diagnostics.
- Telemetry + policy audit wiring (masked events) in API + UI-local.
- Bounded diff window for PDF-safe reporting.
- Tests for editop normalization and policy insertion length guard.

### Changed
- Omega engine now routes edits through `local_apply` (single executor).
- UI sends explicit `mode` on `/edit/apply` requests.
- API config uses Settings and default paths to repo-relative locations.

### Fixed
- Policy insertion length guard recognizes both `seq` and `insert` fields.
