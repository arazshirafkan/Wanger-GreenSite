# Troubleshooting

| What you see | Reason | What to do |
| --- | --- | --- |
| `blocked` with "CRS unknown" | The boundary has no coordinate reference system | Ask the source of the file. Do not guess. Upload the boundary again with its EPSG code. |
| `blocked` with a missing input | The method needs something that is not recorded | Add the named input and run again |
| `blocked` with `engine_unavailable` | pvlib is not installed | Only needed for the comparison. See [INSTALLATION](INSTALLATION.md). |
| Result is `stale` | An input, a source, or the method changed after the run | Run the analysis again |
| `version_conflict` | Another window or program changed the same record | Read the record again and repeat your change |
| `busy` | Another program is writing to the SQLite file | Try again. Nothing was changed. |
| "The site already has these samples" on import | The same data was imported before | Use the existing series, or allow the repetition on purpose (`--allow-repeated`) |
| Many findings after a climate import | The file has gaps, fixed limits are exceeded, or columns were not read | Read them. GreenSite repairs nothing. |
| Pages from an old version after an upgrade | The browser kept them | Reload the page |
| No other computer can open the page | GreenSite has no login, so it listens on this computer only | This is intended. See [SECURITY](SECURITY.md). |
| Port already in use | Another program uses port 8000 | `greensite serve --port 8001` |
| HTTP 500 with `invalid_stored_record` | A stored record was changed outside GreenSite | Restore the copy of the database, or delete the record |

Messages have a stable `code` and often a `hint`. The server log has the details of unexpected errors.
