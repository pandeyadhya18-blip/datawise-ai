# AI Studio functional audit

## Findings and changes

| Finding | Change |
| --- | --- |
| Studio showed generic suggestions with little evidence. | Added prioritized observations with calculated evidence, review actions and calculation notes. The same suggestions feed business views and reports. |
| Hinglish questions often fell through. | Added common English, Hinglish and Hindi phrasing for supported operations and short Hinglish responses for totals and rankings. |
| Grouped profit margin returned the overall margin. | Calculate each group's ratio using paired values and exclude nonpositive revenue totals. |
| Questions about a decline could receive an increase explanation. | Check the observed direction and withhold a decline explanation when the latest comparable months show no decline. |
| Year comparisons could ignore a requested group filter. | Apply recognized filters and ask for clarification when scope is unknown. |
| Relationship questions could fall through to totals. | Calculate pairwise Pearson correlation where enough varying observations exist, with a causation limitation. |
| Recommendations were unavailable without an API. | Show calculated review priorities locally. Optional Gemini interpretation can use calculated evidence and propose a bounded plan for unrecognized questions. |
| Some unsupported group requests returned an overall total. | Ask for an available grouping field where the requested grouping cannot be identified. |

## Verification and limits

Automated tests cover calculations, grouped margins, direction checks, scoped comparisons, common multilingual phrasing, evidence cards and mocked Gemini planning. Streamlit navigation and report tests remain part of the suite.

The local planner supports a defined set of questions. Unrecognized filters and causal or forecast claims need clarification. A date span cannot prove source completeness. Gemini may interpret a question incorrectly, so the calculated method remains visible. Live Gemini calls require a configured account and have not been verified here.

This is a functional audit. Security-focused assessment and configuration were outside its scope.
