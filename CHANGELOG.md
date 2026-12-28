# Changelog

## 0.1.1

### Fixed
- **All-purpose compute check never found anything.** It relied on a job ID that Databricks does not record for all-purpose compute. It now matches job task runs to clusters by hour.
- **Failed runs check never matched most failures.** It looked for state names that Databricks does not use, such as `TIMEDOUT` and `CANCELED`, and missed `ERROR`. It also counted timeline rows instead of runs. It now uses the billed cost of each failed run.
- Savings for a job or cluster flagged by several checks are counted once.
- A failed check now marks the savings total as incomplete when it affects it, and the CLI exits with code 3.
- A request that times out is retried once.
- Rerunning into the same output folder no longer leaves stale results from failed checks.

### Added
- The report lists the assumption behind each savings figure.
- Documentation for permissions, exit codes and savings estimates, plus a sample report.
- Tests, run in CI.

### Changed
- The columns of the all-purpose compute, failed runs and oversized clusters results have changed.
