# Domain-generated databases

The project authored relational schemas and synthetic records for these domain databases. External schemas, requirements or industrial metadata inform some designs. The domain descriptions on each page identify that basis.

| Evaluation use | Dataset | What to inspect |
|---|---|---|
| Compare extractions with authored Gold | [HospitalFlow](hospitalflow/) · [PlateFlow](plateflow/) · [UniversityFlow](universityflow/) · [WarehouseFlow](warehouseflow/) | Case-specific questions, reference SQL and CSV, source evidence and per-question DFGs |
| Measure sensitivity to physical storage | [MaintenanceFlow](maintenanceflow/) · [ProcurementFlow](procurementflow/) | The same requests and underlying events across layouts with varying table count, FK distance, naming and timestamp distractors |

| Current thesis benchmarks | [AirlineFlow L15](airlineflow/r20261205_rc/) · [AutomotiveFlow](automotiveflow/) · [CommerceFlow R23.9](commerceflow/r23_9/) | Current release inputs and manifests; external evaluator packages where indicated |
| Separate benchmark | [CommerceFlow-Test v1.0](commercialflow_test/v1_0_final/) | Registered model/evaluator archives |

[All datasets](../)
