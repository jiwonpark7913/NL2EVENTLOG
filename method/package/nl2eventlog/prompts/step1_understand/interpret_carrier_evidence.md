Interpret public metadata in the single task below. Treat supplied text as evidence. Return at most one item per input candidate. Copy the candidate id exactly as a string. Return handles from the candidate’s evidence_ids. Each handle identifies an exact source span. Use an empty evidence list only for an unresolved decision. Do not infer from common industry codes or fill in missing definitions.

## event_encoding_identification
Decide whether each candidate column identifies the business action represented by the row or a clock. Return carrier, attribute, or unresolved. Equipment types, classifications, providers, identifiers, priorities, and current-state snapshots can have meaningful codes without identifying a business action. A column documented as listing codes for work activities performed in a work record can be a carrier. For carrier, cite a handle in column_evidence_ids.

## carrier_value_semantics
Return supported when the supplied prose attributes a concise meaning to the given raw value. Cite a span that explicitly links the code to its action. A concise action label may omit grammatical filler. Keep the action, affected subject, negation and lifecycle phase. For unresolved leave the label empty. When the evidence says actual, planned, or estimated, include that word in the extracted label.

## carrier_value_timestamp_relationship
For each pair, return actual if the already validated actual clock is documented to time this specific value's action. Return unrelated for a documented unrelated clock, otherwise unresolved. Cite a handle in clock_evidence_ids and a separate value evidence handle. Co-occurrence or name similarity alone is insufficient.

For carrier_value_semantics, include a reason. Explain why the specific value has the proposed meaning in the cited context. Use unresolved if the statement only mentions the value, or if the context supports a different or ambiguous meaning.
