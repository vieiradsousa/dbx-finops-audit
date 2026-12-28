# dbx-finops-audit

A **read-only, zero-dependency** CLI that audits your Databricks workspace in a few minutes using System Tables and your local Databricks CLI profile.

- **Read-only, local output:** Only queries `system.billing`, `system.lakeflow`, `system.compute`, and `system.query`. Reports stay on your machine, but can include user emails and SQL snippets, so review before sharing.
- **Zero external dependencies:** Pure Python 3.10+ standard library.
- **Actionable outputs:** Generates `finops_audit_report.md`, CSVs, and raw JSON locally.

## Sample Output
Made-up data from the [full sample report](https://github.com/vieiradsousa/dbx-finops-audit/blob/main/examples/sample_report.md):

> - **Estimated Monthly Savings:** `$2,487.00/mo`
> - **Overlap Removed:** `$700.00/mo` was flagged by more than one check and is counted once.

**Who is keeping the SQL warehouse awake?**

| executed_by | client_application | query_count | active_hours_30d | avg_sec |
| --- | --- | --- | --- | --- |
| bi-service@example.com | Example BI Tool | 79200 | 720 | 0.32 |
| analyst@example.com | Databricks SQL Dashboard | 7200 | 210 | 1.40 |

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

Run time depends on the warehouse size and how much history you have.

Exit codes: `0` all checks ran, `1` Databricks CLI or login problem, `2` bad arguments, `3` at least one check failed. If a savings check fails, the total is marked `INCOMPLETE`.

## Permissions
You need the [Databricks CLI](https://docs.databricks.com/aws/en/dev-tools/cli/) logged in, **Can use** on the SQL warehouse, and read access to these system tables:

| Schema | Tables |
| --- | --- |
| `system.billing` | `usage`, `list_prices` |
| `system.lakeflow` | `job_run_timeline`, `job_task_run_timeline` |
| `system.compute` | `node_timeline` |
| `system.query` | `history` |

By default only account admins can query them. Someone who is both an account admin and a metastore admin can grant access:

```sql
GRANT USE CATALOG ON CATALOG system TO `finops-auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA system.billing TO `finops-auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA system.lakeflow TO `finops-auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA system.compute TO `finops-auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA system.query TO `finops-auditors`;
```

`system.query.history` covers every workspace in your account in the same region, including user emails, so grant it with care. Databricks shows the SQL text as `<REDACTED>` unless you are an account admin or in the `databricks_pii_access` group. The savings checks work either way.

## How Savings Are Estimated
Savings are estimates based on Databricks **list prices** for the last 30 days. They leave out negotiated discounts and cloud provider charges for classic compute.

| Check | Assumption |
| --- | --- |
| All-purpose compute used by jobs | 45% of the cost of job hours |
| Failed, timed-out and cancelled runs | 100% of the cost of those runs |
| Oversized clusters | 35% of cluster cost |
| Warehouses kept awake by polling | 30% of warehouse cost |

When several checks flag the same job or cluster, only the largest amount counts toward the total.

## Pro
**Planned, not available yet.** The idea is to add automated weekly audits, BI-tool culprit checks (Metabase/Looker), and ready-to-merge Terraform/GitHub PRs.

Pass `--no-upsell` to hide the Pro message in the CLI output.

## Publishing to PyPI (Maintainers)
Publishing a GitHub release triggers `.github/workflows/publish.yml`, which uploads to PyPI through Trusted Publishing. No API token is needed. Bump `version` in `pyproject.toml` and `src/dbx_finops_audit/__init__.py` first.
