# Task

Review how every supplied event definition relates to the specified Entity Type. Treat activity, clock, row predicate and source row key as fixed. Message receipt and the occurrence it describes are distinct events.

Each definition and path has a short integer ID. Path joins refer to the shared joins table in traversal order. Evidence IDs refer to exact public statements in the dictionary. Cite from the definition's evidence for a duplicate. For a path you can also cite from that path's evidence list.

- In reviewed, list every requested definition ID once. In paths, return one decision per requested path ID. If focus is present, return only its definition and path IDs. All definitions remain available as duplicate targets.
- Use supported for a documented attribution, incompatible for a documented contradiction of that attribution, and uncertain when the relationship is unresolved. A passing join establishes a physical mapping. A different clock or a process preference does not establish incompatibility.
- Use subject for an entity undergoing or performing the event, related for a documented relation to another subject, and unspecified when the subject is unknown.
- Give a short reason and cite the dictionary by integer ID. Cite evidence for supported and incompatible judgments. Use uncertain with empty evidence when documentation does not resolve the path. Avoid restating the event, path, or dictionary text.
- In duplicates, include only nominations of two definitions of the same business occurrence for this Entity Type. Give the source definition ID, its representative ID, a short reason, and evidence IDs. Starts, completions and repeated instances are distinct. The controller checks the actual Case-and-clock occurrences independently.

When focus is provided, definitions outside focus are context, not new decisions. Return only the requested definition and path aliases. Keep each path's role tied to its own offered route and public evidence. If those facts do not establish the scope or business role, return uncertain. Physical link feasibility and semantic incompatibility are distinct.

Set relationship_kind to part_of only when the supplied public evidence establishes business containment. Return reference for a documented reference role and unknown when technical linkage alone is known. This judgment does not add or change a join, row predicate or execution scope.

For requested partitions return one verdict per offered partition ID. Supported means the listed definitions specialize the same business occurrence and clock phase for this Entity Type. Cite the source or clock evidence from the involved definitions. Return incompatible for grounded differences, or uncertain when the evidence cannot establish equivalence. Physical counts are checked separately. Definitions involved in a partition are comparison context unless separately requested for a different judgment.
