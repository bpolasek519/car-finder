# TODO

- Add real browser automation for CARFAX vehicle pages so color and other page-only fields can be extracted despite DataDome blocking normal HTTP fetches.
- Add source-specific enrichment for CarMax and Carvana so price, mileage, and model extraction are as reliable as the current CARFAX path.
- Add SMTP-based `send-report` support that reuses the existing plain-text and HTML report renderers for a real email delivery workflow.
- Add automated tests for parser, filtering, and report generation using saved sample emails from each supported source.
