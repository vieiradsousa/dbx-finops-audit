# dbx-finops-audit

A **read-only, zero-dependency** CLI that audits your Databricks workspace in 60 seconds using System Tables and your local Databricks CLI profile.

- **Read-only, local output:** Only queries `system.billing`, `system.lakeflow`, `system.compute`, and `system.query`. Reports stay on your machine, but can include user emails and SQL snippets, so review before sharing.
- **Zero external dependencies:** Pure Python 3.10+ standard library.
- **Actionable outputs:** Generates `finops_audit_report.md`, CSVs, and raw JSON locally.

## What It Catches
1. **SQL Warehouses kept awake 24/7 by polling** (and the exact `executed_by` + `client_application` culprit)
2. **All-Purpose Compute burned on automated jobs**
3. **Failed & retried job run waste**
4. **Oversized classic clusters** (low CPU & memory)
5. **30-day spend breakdown by SKU** (Serverless SQL, Serverless Jobs, DLT, Classic)
6. **Heaviest SQL queries** by execution hours, bytes read, and disk spill
7. **Untagged Serverless spend** (governance & chargeback gaps)

## Install
```bash
pip install dbx-finops-audit
```

## Quick Start
1. Find a SQL Warehouse ID:
   ```bash
   databricks warehouses list --profile DEFAULT
   ```
2. Run the audit:
   ```bash
   dbx-finops-audit --profile DEFAULT --warehouse-id <YOUR_WAREHOUSE_ID>
   ```

## Pro
**Planned, not available yet.** The idea is to add automated weekly audits, BI-tool culprit checks (Metabase/Looker), and ready-to-merge Terraform/GitHub PRs.

Pass `--no-upsell` to hide the Pro message in the CLI output.

## Publishing to PyPI (Maintainers)
Publishing a GitHub release triggers `.github/workflows/publish.yml`, which uploads to PyPI through Trusted Publishing. No API token is needed. Bump `version` in `pyproject.toml` and `src/dbx_finops_audit/__init__.py` first.
