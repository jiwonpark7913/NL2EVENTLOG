# Data Dictionary Standard v1.0

Provide a neutral business data dictionary, not extraction guidance. Database description: purpose, domain, timezone, naming, units and common business terms. Table descriptions: business purpose, row grain, identifiers, meaningful relationships and multiplicity. Column descriptions: real name/type, precise business meaning, allowed values, NULL meaning, units/currency, actual/planned/estimated/recorded/reported/received timestamps, current vs historical state, transaction vs cumulative values, relationship roles and conditional applicability. Explain distinctions not obvious from physical constraints.

Cross-check every description with schema, simulator and source ledger. Record evidence and resolve ambiguity; do not infer timestamp meaning from value order alone. Do not include query answers, Case selection instructions, ED inventories, extraction rules, scenario-specific join paths, reference SQL or method prompts.

Documentation practice references: Harvard Medical School Data Management, https://datamanagement.hms.harvard.edu/collect-analyze/documentation-metadata/data-dictionary ; Oracle Fusion Cloud SCM Tables and Views, https://docs.oracle.com/en/cloud/saas/supply-chain-and-manufacturing/ . These guide documentation style; synthetic business rules are independently specified, not represented as actual company data.
