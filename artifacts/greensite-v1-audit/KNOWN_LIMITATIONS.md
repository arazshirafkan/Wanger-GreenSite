# Defects and Known Limitations

## Fixed on this branch

Each fix has a test in `tests/integration/test_audit_regressions.py`. All 14 tests there fail on the original V1. The original V1 branch still has these defects.

| Id | Severity | Defect in V1 |
| --- | --- | --- |
| C1 | Critical | Scenario comparison and decision support did not say that values came from synthetic data. The data assessment counted a synthetic boundary as complete. |
| H1 | High | Two simultaneous updates to different fields of a record lost one of them. This happened in 134 of 150 attempts. |
| H2 | High | A climate series that ends after year 9999 was stored, and then every report of the site failed with a server error. |
| H3 | High | An observation with an uncertainty of the wrong kind, such as kelvin for an elevation, or an extreme value was stored. Reports and decision support could then fail. Records cannot be deleted, so the site stayed broken. |
| H4 | High | A new run with fewer methods hid earlier results from the report and comparison without notice. A notice now names them. |
| H5 | High | After a change of site location or time zone, old results were shown as current. |
| H6 | High | Day length was one hour wrong when a clock change fell between sunrise and sunset. In six places tested over 40 years, this needed a time zone that does not match the site. |
| M1 | Medium | `solar-day` listed the stated site location as an input when it had used the boundary. This lowered the classification. |
| M2 | Medium | The synthetic warning was missing when old results came from a replaced synthetic boundary. |
| M3 | Medium | A boundary could be classified as observed without evidence. |
| L1 | Low | The text for a missing sunrise claimed that the sun does not cross the horizon, which is not always true. |
| L2 | Low | The error for a boundary around a pole only mentioned the 180° meridian. |

## Open: medium

1. **Uncertainty is not propagated.** Results say "not stated", which is honest but limits their use.
2. **Classification is the user's claim.** A boundary called measured is accepted with any evidence, even a user statement, and then the advice to consult a surveyor disappears.
3. **The stated site location has no classification or evidence.** Results based only on an invented location are not labelled synthetic.
4. **Only the latest run is compared.** Earlier runs cannot be selected.
5. **Superseded evidence is not followed up.** Records that rely on it are not flagged.
6. **The time zone is not checked against the location.**
7. **A mean is calculated from an incomplete series.** It is flagged, but the method status can still be `success`.
8. **Full shading of a window is listed as an opportunity.** In winter it may be a disadvantage.
9. **Some coordinate systems cannot be exported to WGS 84.** Confirmed for EPSG:27700 (Great Britain) and EPSG:2263 (New York). Measurements still work.
10. **Most simultaneous boundary uploads are refused.** About 28 to 30 of 40 got status 409 and must be repeated. None was corrupted.
11. **A report is not read from one database snapshot.** A write during the read can give a mixed state.
12. **Stored records are checked again when read.** A future stricter rule can make old records unreadable without a data migration.
13. **API responses mirror the internal model,** so internal changes can break clients.

## Open: low

- On PostgreSQL, an identifier with a NUL character gives status 500 instead of 404.
- For systems with south and west axes, such as EPSG:5513, coordinates are read as south, west. The documentation says easting, northing.
- Scores are cut off at 0 and 1 without a notice.
- Slightly negative night-time irradiance, common in real sensors, is rejected.
- Three CI actions use the deprecated Node.js 20 runtime.

## Outside the scope of V1

No energy, daylight, irradiation, PV yield, embodied carbon, flood, ground, or zoning analysis. No interface, PDF, project import, record deletion, heights, boundaries across the 180° meridian, or languages other than English.

## Release blockers

1. No independent expert has reviewed the methods.
2. No authentication, authorization, encryption, or deletion of data. This blocks shared use and customer data.
3. CI has never run on this code.
4. The product owner has not decided on ADRs 0003 to 0007.
5. No license has been chosen, and transitive license terms have not had a legal review.
