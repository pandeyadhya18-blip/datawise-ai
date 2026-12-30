# Functional audit checklist

Baseline commit 0ef11d0. The local branch and remote main matched at inspection.
The baseline test suite passed 15 tests. This checklist records the functional findings and implemented changes.

| Area | Finding | Implementation / verification |
| --- | --- | --- |
| Architecture | Streamlit interface contains loading, filtering and chart controls in one script. | Extract reusable analytics and chart query functions. Exercise UI navigation and controls. |
| Metric meaning | Name matching immediately activates business totals. Names alone cannot establish meaning or additivity. | Require explicit confirmation for uploaded business mappings. Sample data has known definitions. |
| Import | Ambiguous dates and mixed numbers are retained as text, but error messages and type review are limited. | Show field-level review and actionable format errors. Test CSV and Excel variants. |
| Quality | Missing and duplicate counts exist. There is no documented score, outlier table or descriptive profile. | Add defined completeness/uniqueness score, IQR flags and descriptive statistics. Test edge cases. |
| Visuals | Explorer supports four chart types. Grouped measures and top limits have limited controls. | Add type-aware chart queries, grouping, more chart types and tests for every type. |
| Business intelligence | Findings cover totals and one group or period. Customer, product, region and risk views are limited. | Add evidence-based business tables only when supported by mapped fields. |
| Conversation | Local answers have limited follow-up context. Gemini can return free-form numerical claims. | Calculate supported answers locally with explicit scope and follow-up state. Label optional AI interpretation separately. |
| Reports | HTML and a column profile CSV exist. PDF and analysis-result exports are absent. | Add paginated PDF, result CSV and methodology alongside existing HTML. |
| Performance | Profiles and charts are recalculated on reruns; report bytes are session-scoped. | Reuse session results keyed by dataset and selections where useful. Bound plotted points. |
| Testing | Baseline tests cover core loading and basic navigation. Chart variations, quality statistics and failure paths lack coverage. | Add deterministic calculation, chart, report and UI tests. |

Security-focused assessment and configuration are outside this functional audit. No security assurance is provided.

## Verification

- Automated tests cover the six workspace pages, all ten chart types, filters, metric confirmation, grouped and multi-metric calculations, follow-ups, CSV and XLSX imports, report generation and mocked Gemini responses.
- A browser session verified a real CSV upload, metric confirmation and a calculated chatbot answer.
- A generated PDF was rendered and visually reviewed.
- Live Gemini calls, legacy XLS files, production hosting and high-volume load tests remain unverified.
- PDF output simplifies text to Latin characters. Use HTML or CSV when original non-Latin text must be preserved.
