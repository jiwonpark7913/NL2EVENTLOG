# Common Event Log Extraction Task

For each request, use the supplied relational database, schema and data dictionary. Return an event log with Case ID, Activity and Timestamp. Use actual occurrence times of the requested business events (including reporting or posting when that is the event). Include all applicable cases, including histories that have not reached a later milestone. Do not restrict the population to completed cases. Preserve repeated occurrences and do not invent timestamps, missing events or ordering between simultaneous events.

Apply this same instruction to every request and every evaluated method. The request defines the intended business scope; this instruction does not specify any query-specific case, activity, or extraction rule.
