# CommerceFlow R19 — staged review metadata

**PARTIAL UPLOAD — NOT A RUNNABLE DATASET OR DATASET FREEZE.**

The complete R19 archive was generated outside GitHub from CommerceFlow R18. This branch stages the actual 120-query CSV and the 188-condition Gold checksum manifest (17 changed L20 conditions). Database binaries, event-log and witness CSVs, reference SQL/specifications and integrated review HTML are not yet uploaded. Do not execute experiments from this incomplete directory.

R19 changes: CF012-IE removes the unobserved abandonment outcome; CF086-EE/IE clarify the all-orders scope; CF087-EE limits the analysis to quality checks. The canonical RETURN_DAMAGE activity is now "Returned stock placed in damaged inventory". The local technical replay passed 188/188 conditions (2,545,966 event rows); 2,210 occurrences were relabelled across 17 conditions. Case, source records, timestamps and physical occurrence multisets are otherwise unchanged. R18 databases and dictionaries remain unchanged.

Review visualization: solid arrows count occurrence pairs across adjacent distinct timestamp groups; dashed undirected links represent within-group co-occurrences. This is not a conventional DFG when timestamps tie. The conventional linearized DFG is retained separately in the local archive. CF008 and CF097 explicitly distinguish original and replacement checkout. Cross-shipment transitions at order grain are not individual parcel paths.

Before merging to main, copy the complete locally generated CommerceFlow_Benchmark_R19.zip contents into this directory, verify SHA256SUMS.txt, validate the Production Evaluator and record independent approval of the four revised questions. Do not replace other datasets or silently declare freeze.
