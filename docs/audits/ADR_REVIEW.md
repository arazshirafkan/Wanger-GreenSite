# Review of the Decision Records

**Status:** 2026-12-31, by the implementer. **Only the owner can accept a decision.** ADRs 0003 to 0010 stay *Proposed*.

| ADR | Technically correct | Scientific effect | Security | Growth | Upkeep | Exchange with others | Vendor neutral | International use | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0001 Modular monolith | Yes; import rules tested | None | One process, small surface | Enough for one user | Low | API and export | Yes | Neutral | Keep |
| 0002 Integration first | Yes | Prefers proven engines | Every engine is reviewed | Good | Medium | Open formats | Yes | Neutral | Keep; now has one real engine |
| 0003 Standard-library domain | Yes | None | Constructors check input | Good | Mapping code | Neutral | Yes | Neutral | Accept |
| 0004 pyproj and Shapely | Yes | Compared with geographiclib | Mature libraries | Slow only for extreme outlines | Low | EPSG codes, GeoJSON | Yes | Any EPSG system; grids can be missing | Accept after a look at LGPL for bundling |
| 0005 Classification and uncertainty | **Was not:** *synthetic* was one of the classes | High | None | Good | Data migration needed | Export 3.0 | Yes | Neutral | **Changed;** accept the new form |
| 0006 In-house solar geometry | Yes, within stated limits | Medium | None | Good | Wanger owns the accuracy | Neutral | Yes | Places up to 89.5° | Accept for geometry only |
| 0007 Documents and local API | Yes | None | Local only | Weak for searches inside records | Migrations | OpenAPI | Yes | Neutral | Accept for local use only |
| 0008 Versions and result lifecycle | Yes | High: old results are never shown as current | History keeps old values | Time grows with the history | Low | Neutral | Yes | Neutral | Accept |
| 0009 Local web interface | Yes | Shows status and limits | Strict policy, nothing from outside | One person | One large file | Only the API | Yes | English and Persian | Accept for local use only |
| 0010 External engines | Yes, tested with a faulty engine | Engines cannot replace results | Engines run with the user's rights | No long runs yet | Follow pvlib | One result form | Yes | Neutral | Accept |

## Notes

**0005.** Measurement status and epistemic class are one dimension here, because *measured* and *observed* are ways to know a value. Synthetic data, provenance, quality, confidence, and uncertainty are separate fields. Old synthetic records became *unknown*, since what they stood for was never stored.

**0006.** The in-house method was compared again with two independent programs and stays within 0.02°. There is no reason to replace it, and pvlib is now available as a second opinion. This does not extend to irradiance.

**0008.** The fingerprint of a result covers the method version, boundary, location, time zone, climate series, evidence, scenario, and parameters. The version of an external engine is part of its method version. **Changed:** a new version of pyproj, PROJ, the EPSG dataset, Shapely, or GEOS now also makes results of a boundary stale, and the next run measures the boundary again. Before, it was only recorded.

## Language, country, and rules

Language, country (ISO 3166-1), region, time zone, and units are separate fields, and none is derived from another. Persian does not imply Iran, and English implies no country. Missing on purpose, because nothing uses them yet:

- **Jurisdiction:** no regulation is applied, so there is nothing to select.
- **Currency:** there are no costs.
- **Preferred units:** results are in SI units; inputs keep their original unit.
