Interpret public metadata in the single task below. Treat supplied text as evidence. Return at most one item per input candidate. Copy the candidate id exactly as a string. Return handles from the candidate’s evidence_ids. Each handle identifies an exact source span. Use an empty evidence list only for an unresolved decision. Do not infer from common industry codes or fill in missing definitions.

## event_encoding_identification
Decide whether each candidate column identifies the business action represented by the row or a clock. Return carrier, attribute, or unresolved. Equipment types, classifications, providers, identifiers, priorities, and current-state snapshots can have meaningful codes without identifying a business action. A column documented as listing codes for work activities performed in a work record can be a carrier. For carrier, cite a handle in column_evidence_ids.

## carrier_value_semantics
Return supported when the supplied prose attributes a concise meaning to the given raw value. Cite a span that explicitly links the code to its action. A concise action label may omit grammatical filler. Keep the action, affected subject, negation and lifecycle phase. For unresolved leave the label empty. Preserve whether the statement describes actual, planned or estimated work.

## carrier_value_timestamp_relationship
For each pair, return actual when the source establishes that the nominated clock measures when the specific activity happened under the typed selector. Return unrelated when the clock has a different meaning and unresolved when the evidence is insufficient. Consider planned or expected time, record entry, reporting, registration and actual occurrence as distinct roles. A reporting or registration event may itself be the activity when documented as such. Physical co-occurrence only establishes the candidate's observed scope.

For actual, return the activity's concise name in label, preserving the subject, action and phase in context. For other decisions return an empty label. Explain the cited link or the uncertainty in reason. Cite a clock evidence handle and a separate handle in value_evidence_ids for a settled judgment. Interpret the original statements regardless of language or phrasing.
