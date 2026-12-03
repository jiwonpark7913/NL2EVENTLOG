# CommerceFlow R21 migration

**Verified core migration, not an experiment-ready dataset.** The R20 archive is required as input. The full SQLite and Gold artifacts are not stored in this repository yet. Do not run benchmark jobs from this directory.

The R21 design changes 47 L20 column names, retaining the prior business data and mixed identifier types. Two FK edges change value space:
- payment.checkout_no -> orders.order_no (unique alternate key)
- shipment_history.shipment_no -> shipment.shipment_no (unique alternate key)

Both preserve canonical entity identity and FK constraints. Carrier-based and Non-carrier are ED-level encoding categories; no occurrence ED is defined for the inventory snapshot. A carrier code combined with multiple Timestamp Units is still carrier-based. Physical tables, ET candidates and ED catalogs remain distinct.

## Reproduce the core migration
Extract CommerceFlow_Benchmark_R20.zip locally and use an empty output directory outside the source tree:

```bash
python check_r21.py /path/to/CommerceFlow_Benchmark_R20 . /path/to/R21_core
```

This produces four migrated SQLite databases, standard DDs, schemas, rewritten reference SQL, a DB audit and condition-level replay receipts. It checks reverse mapping and physical event-bag equality against the R20 witnesses and logs. The local run validated 188/188 conditions (2,382,841 event rows). It does not regenerate the full release, runtime EEG, full PI/ESpec or review HTML. Production evaluation and dataset freeze remain pending.
