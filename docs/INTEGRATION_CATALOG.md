# Integration Catalog

**Status:** research only. **No candidate is approved.** pvlib is connected as an optional comparison, proposed in [ADR 0010](decisions/0010-external-engine-contract.md). No other candidate is connected. An entry does not permit anyone to implement, buy, or accept terms.

- **Last reviewed:** 2026-12-31, from public pages and package metadata. No vendor was contacted, and full license texts were not reviewed.
- **Rule:** unknown terms or costs block selection. See `INTEGRATION_AND_COMPETITIVE_STRATEGY.md`.

Status words: **Reported** means that a public source says so and it still needs confirmation. **Unknown** means that it was not established.

## Terms and cost

| Candidate | Capability | API or SDK | License and commercial use | Cost |
| --- | --- | --- | --- | --- |
| Autodesk Platform Services, Revit | BIM/CAD | Reported: public APIs | Unknown | Reported: some APIs are charged by use; AEC Data Model charges since October 2026 |
| Rhino, Grasshopper | CAD, parametric design | Reported: Rhino Compute | Unknown for embedding | Reported: $0.10 per core-hour on servers |
| IfcOpenShell (IFC files) | Open BIM exchange | Python package | Reported: LGPL-3.0-or-later | No license fee reported |
| GIS platforms | Maps, parcels | Not reviewed | Unknown | Unknown |
| ERA5, Copernicus Climate Data Store | Climate data | Reported: `cdsapi`, Apache 2.0 | Reported: CC-BY since July 2025, commercial use with attribution | Unknown |
| PVGIS (JRC) | Solar data, PV estimates | Reported: web API, 30 calls per second | Reported: free, no use restrictions; commercial use not named | Reported: free |
| pvlib | Solar and PV modelling | Python package | Reported: BSD-3-Clause | No license fee reported |
| EnergyPlus | Energy simulation | Reported: C and Python APIs | Reported: BSD-3-like, with extra terms | No license fee reported |
| Ladybug Tools | Climate, energy, and daylight workflows | Python packages | Reported: AGPL-3.0 for core packages | Unknown for commercial terms |
| Radiance | Daylight simulation | Command line | Reported: own open license; name restrictions | No license fee reported |
| PVsyst | PV yield | Reported: PVsystCLI | Unknown | Reported by third parties: separate annual CLI license |
| NREL SAM (PySAM) | PV and energy finance | Python package | Reported: BSD-3-Clause | No license fee reported |
| One Click LCA | Life-cycle assessment | Reported: partner API, access through sales | Unknown | Unknown |
| Geotechnical data | Ground conditions | Not reviewed; differs by country | Unknown | Unknown |
| Building regulations | Zoning and codes | Not reviewed; differs by country | Unknown | Unknown |

The open source tools, with versions, are evaluated in [ENGINE_ADAPTERS](ENGINE_ADAPTERS.md).

## Fit and risk

Value, complexity, and risk are engineering judgements, not measurements.

| Candidate | Workflow value | Data portability | Complexity | Dependency risk | Validation needed | Mode | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Autodesk, Revit | High | Unknown | High | High: cost and terms can change | Round-trip geometry | Partner | Research |
| Rhino, Grasshopper | Medium | Unknown | High | Medium | Round-trip geometry | Partner | Defer |
| IFC | High | Open standard | High | Low | Georeferencing, units | Integrate | Research |
| GIS platforms | High | Unknown | Medium | Unknown | Positional accuracy | Integrate | Research |
| ERA5 | High | Open formats | Medium | Low | Fit of coarse data to a site | Integrate | Research first |
| PVGIS | Medium | Unknown | Low | Medium: outside service | Coverage, comparison with measurements | Integrate | Research |
| pvlib | Medium | Open source | Low | Low | Published reference cases | Integrate | Optional; ADR 0010 proposed |
| EnergyPlus | High | Text-based files | High | Low | Standard benchmark cases | Integrate | Research after climate data |
| Ladybug Tools | High | Open source | Medium | High: AGPL effect on Wanger | Same as its engines | Partner | Blocked by license review |
| Radiance | Medium | Text-based files | High | Low | Published daylight cases | Integrate | Defer |
| PVsyst | Medium | Unknown | Medium | Medium | Comparison with pvlib or SAM | Partner | Defer |
| NREL SAM | Medium | Open source | Medium | Low | Published reference cases | Integrate | Defer |
| One Click LCA | High | Unknown | Medium | High: lock-in | Emission-factor sources | Partner | Research |
| Geotechnical data | High | Unknown | High | Unknown | Professional review | Defer | Defer |
| Building regulations | High | Unknown | High | High: errors have legal effect | Local professional review | Defer | Defer |

## Status by question

"Not assessed" means that nobody has examined the question for Wanger. No candidate has a commercial agreement.

| Candidate | Technical | Licensing | Commercial | Cost | Exit strategy |
| --- | --- | --- | --- | --- | --- |
| Autodesk, Revit | API reported, not tried | UNKNOWN | UNKNOWN | Partly reported | Keep IFC and GeoJSON as the exchange formats |
| Rhino, Grasshopper | API reported, not tried | UNKNOWN for embedding | UNKNOWN | Partly reported | Same |
| IFC | Package exists, not tried | LGPL reported, not assessed | Not needed for the format | None reported | Open standard; another reader can replace the package |
| GIS platforms | Not assessed | UNKNOWN | UNKNOWN | UNKNOWN | Keep GeoJSON import |
| ERA5 | API reported, not tried | CC-BY reported, not assessed | Not assessed | UNKNOWN | Supplied series work without it |
| PVGIS | API reported, not tried | Commercial use UNKNOWN | UNKNOWN | Free reported | Supplied series; pvlib or SAM |
| pvlib | Optional comparison of the solar position; also used in validation | BSD-3-Clause reported | Not needed | None reported | In-house solar geometry remains |
| EnergyPlus | API reported, not tried | Extra terms not assessed | Not assessed | None reported | Store inputs in Wanger's own form |
| Ladybug Tools | Not tried | **AGPL-3.0: no use without legal review and owner approval** | UNKNOWN | UNKNOWN | Use the underlying engines directly |
| Radiance | Not tried | Own license, not assessed | Not assessed | None reported | Store inputs in Wanger's own form |
| PVsyst | Command line reported, not tried | UNKNOWN | UNKNOWN | UNKNOWN | pvlib or SAM |
| NREL SAM | Package exists, not tried | BSD-3-Clause reported | Not needed | None reported | pvlib |
| One Click LCA | API reported, not tried | UNKNOWN | UNKNOWN | UNKNOWN | Store results with their method, and export them |
| Geotechnical data, building regulations | Not assessed | UNKNOWN | UNKNOWN | UNKNOWN | Not applicable yet |

## Build and compete

Wanger **builds** its evidence model, orchestration, comparison, decision support, and reports. It **competes** only there, with fragmented manual workflows, and not with the specialist engines above. This is the strategy of ADR 0002, not a market finding.

## Open questions

1. How far does the AGPL reach if Wanger calls Ladybug Tools as a separate service? This needs legal advice.
2. Do the EnergyPlus and Radiance licenses, including name restrictions, fit Wanger's intended distribution?
3. May One Click LCA results be stored and shown beside results from other tools?
4. Do Autodesk's terms allow results to be shown in a competing decision tool, and what would typical use cost?
5. Which country comes first? It decides which parcel, regulation, and ground data matter.

## Sources

- Autodesk: [data model API pricing](https://aps.autodesk.com/blog/data-model-apis-included-subscriptions-plus-flexible-ways-scale), [pricing](https://aps.autodesk.com/pricing)
- Rhino Compute: [licensing and billing](https://developer.rhino3d.com/guides/compute/core-hour-billing/)
- ERA5: [change to CC-BY](https://forum.ecmwf.int/t/cc-by-licence-to-replace-licence-to-use-copernicus-products-on-02-july-2025/13464)
- PVGIS: [API](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/getting-started-pvgis/api-non-interactive-service_en), [conditions of use](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/general-information/usage-conditions-data-protection_en)
- EnergyPlus: [repository](https://github.com/NREL/EnergyPlus)
- Radiance: [download and license](https://radsite.lbl.gov/radiance/download.html)
- PVsyst: [presentation on PVsystCLI](https://www.sandia.gov/app/uploads/sites/243/dlm_uploads/2024/05/UpdatesPVsyst_SplitAnimations.pdf)
- One Click LCA: [API case studies](https://oneclicklca.com/en/resources/case-studies/integrating-lca-with-api/)
- Package licenses: PyPI metadata for `ifcopenshell`, `cdsapi`, `pvlib`, `ladybug-core`, `honeybee-energy`, `honeybee-radiance`, and `NREL-PySAM`
