# Acceptance Criteria: 1.0.0-rc1

**Historical.** [V1_FINAL_ACCEPTANCE_REPORT](V1_FINAL_ACCEPTANCE_REPORT.md) describes the present version.

**Met** means that the named evidence exists in this repository. **Blocked** means that it cannot be met by implementation work alone.

## Defects from the audit

| Defect | Status | Regression test |
| --- | --- | --- |
| Simultaneous updates lose data | Met | `test_concurrency.py`, `validation/results/concurrency-*.json` |
| Same field, last write wins silently | Met | `test_update_of_a_changed_field_conflicts_and_can_be_retried` |
| Boundary uploads refused under load | Met | `test_simultaneous_boundaries_get_one_revision_each` |
| Invalid records stop reports | Met | `test_invalid_records.py` |
| Synthetic label lost | Met | `test_synthetic_label.py`, `test_audit_regressions.py` |
| Outdated results shown as current | Met | `test_lifecycle.py` |
| A newer run hides older results | Met | `test_a_newer_run_of_other_methods_hides_nothing` |
| Superseded evidence not followed up | Met | `test_replaced_evidence_makes_results_stale` |
| Day length wrong across a clock change | Met | `test_day_length_is_elapsed_time_across_a_clock_change` |
| Sunrise errors above latitude 66° | Met, with a stated error | `validation/results/solar-*-events.json` |
| Uncertainty not propagated | Met for massing, site area, perimeter and coverage, climate means and totals; stated as not propagated elsewhere | `test_uncertainty_reference.py` |
| Stated location without a source | Met | `test_synthetic_location_labels_its_results` |
| Less accurate coordinate export impossible | Met, with consent | `test_less_accurate_operation_needs_consent` |
| West-axis coordinate systems misread | Met: refused | `test_west_axis_crs_is_refused` |
| Report not read from one state | Met | `test_a_reader_sees_one_state` |
| Responses mirror the internal model | Met | `test_published_contract_is_up_to_date` |
| Identifier with a NUL character gives 500 | Met | `test_malformed_identifiers_are_client_errors` |

## Release

| Criterion | Status | Evidence or reason |
| --- | --- | --- |
| Complete workflow by API and command line | Met | `test_api.py`, `test_cli.py` |
| Export, import, deletion | Met | `test_transfer.py` |
| Upgrade from 0.1.0 | Met | `test_database_of_version_0_1_0_is_upgraded` |
| SQLite and PostgreSQL 16 | Met | CI and local runs |
| Independent numerical comparison | Met | [SCIENTIFIC_VALIDATION](../SCIENTIFIC_VALIDATION.md) |
| CI on the final commit | See the checks of the pull request | A document cannot state the result of its own commit |
| Independent expert review | **Blocked** | Needs a qualified person outside the implementation |
| Decision on ADRs 0003 to 0009 | **Blocked** | Only the owner can decide. See [SUMMARY](../decisions/SUMMARY.md). |
| License | **Blocked** | Owner decision and legal review |
| Session links in public commit messages | **Blocked** | Removal needs a rewrite of public history. See [SECURITY](../SECURITY.md). |
| Safe network use | **Blocked** | Authentication and hosting are outside the authorized scope |
| Graphical interface | Met for one user on one computer; not tested with users | `test_a_person_can_take_a_site_from_nothing_to_a_report` |
| PDF | Deferred | Printing from the browser is possible |
| Agreement with real sites | **Blocked** | No real data is available or permitted |
