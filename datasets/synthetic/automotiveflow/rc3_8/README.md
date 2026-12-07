# AutomotiveFlow — RC3.8

**Technically validated candidate. Official evaluator integration is pending. This is not a v1.0 freeze.**

Synthetic operational relational database for a fictional automotive manufacturer, covering sales, product engineering, production, procurement, inventory, quality and outbound distribution. All records are synthetic.

## Operational systems

The following groups represent business-system responsibilities in the synthetic database, not separate vendor products or physical database instances.

| System | Tables | Role in AutomotiveFlow |
|---|---:|---|
| **Master Data — Master Data Management** | 3 | Maintains shared identifiers for business partners, operating locations, and products used across operational systems. |
| **ERP — Enterprise Resource Planning** | 7 | Manages dealer demand, commercial orders, production planning and authorization, and allocation of finished vehicles to sales commitments. |
| **PLM — Product Lifecycle Management** | 3 | Controls engineering specifications, bill-of-material revisions, component requirements, and approved alternative parts. |
| **MES — Manufacturing Execution System** | 8 | Records shop-floor work instructions, job dispatch, vehicle-level operations, interruptions, production confirmations, and rework execution. |
| **SCM — Supply Chain Management** | 7 | Coordinates procurement requests, supplier purchase orders, delivery schedules, and inbound shipments of production materials. |
| **WMS — Warehouse Management System** | 3 | Tracks material reservations, physical receipts, inventory transfers, production issues, and material returns. |
| **QMS — Quality Management System** | 4 | Manages vehicle inspections, inspection outcomes, corrective work orders, and quality release decisions. |
| **Logistics — Outbound Transportation and Delivery** | 4 | Coordinates vehicle transport consignments, loading and unloading, dealer acceptance, and commercial delivery to customers. |

## Entity–relationship overview

```mermaid
flowchart LR
  subgraph S0["Master Data — Master Data Management"]
    business_partner["business_partner"]
    operating_location["operating_location"]
    product_catalog["product_catalog"]
  end
  subgraph S1["ERP — Enterprise Resource Planning"]
    business_change["business_change"]
    sales_order["sales_order"]
    sales_item["sales_item"]
    production_plan["production_plan"]
    production_order["production_order"]
    vehicle_allocation["vehicle_allocation"]
    sales_order_status["sales_order_status"]
  end
  subgraph S2["PLM — Product Lifecycle Management"]
    bom_revision["bom_revision"]
    bom_component["bom_component"]
    approved_substitute["approved_substitute"]
  end
  subgraph S3["MES — Manufacturing Execution System"]
    production_confirmation["production_confirmation"]
    production_operation["production_operation"]
    vehicle["vehicle"]
    vehicle_operation["vehicle_operation"]
    operation_interrupt["operation_interrupt"]
    rework_execution["rework_execution"]
    job_dispatch["job_dispatch"]
    rework_job_history["rework_job_history"]
  end
  subgraph S4["SCM — Supply Chain Management"]
    purchase_request["purchase_request"]
    purchase_order["purchase_order"]
    purchase_item["purchase_item"]
    purchase_schedule["purchase_schedule"]
    supplier_shipment["supplier_shipment"]
    supplier_shipment_item["supplier_shipment_item"]
    purchase_request_status["purchase_request_status"]
  end
  subgraph S5["WMS — Warehouse Management System"]
    material_reservation["material_reservation"]
    receipt["receipt"]
    material_movement["material_movement"]
  end
  subgraph S6["QMS — Quality Management System"]
    inspection_lot["inspection_lot"]
    inspection_result["inspection_result"]
    rework_order["rework_order"]
    inspection_lot_status["inspection_lot_status"]
  end
  subgraph S7["Logistics — Outbound Transportation and Delivery"]
    outbound_shipment["outbound_shipment"]
    shipment_vehicle["shipment_vehicle"]
    delivery_document["delivery_document"]
    delivery["delivery"]
  end
  operating_location --> operating_location
  production_confirmation --> production_operation
  production_confirmation --> vehicle_operation
  business_change --> product_catalog
  business_change --> production_plan
  business_change --> sales_item
  bom_revision --> business_change
  bom_revision --> product_catalog
  bom_component --> bom_revision
  bom_component --> product_catalog
  approved_substitute --> bom_component
  approved_substitute --> product_catalog
  sales_order --> business_partner
  sales_item --> product_catalog
  sales_item --> sales_order
  production_plan --> operating_location
  production_plan --> product_catalog
  production_order --> bom_revision
  production_order --> production_plan
  production_operation --> operating_location
  production_operation --> production_order
  vehicle --> production_order
  vehicle_allocation --> sales_item
  vehicle_allocation --> vehicle
  vehicle_operation --> production_operation
  vehicle_operation --> vehicle
  operation_interrupt --> vehicle_operation
  material_reservation --> product_catalog
  material_reservation --> production_order
  purchase_request --> material_reservation
  purchase_order --> business_partner
  purchase_item --> product_catalog
  purchase_item --> purchase_order
  purchase_item --> purchase_request
  purchase_schedule --> purchase_item
  supplier_shipment --> business_partner
  supplier_shipment --> operating_location
  supplier_shipment_item --> purchase_schedule
  supplier_shipment_item --> supplier_shipment
  receipt --> operating_location
  receipt --> supplier_shipment_item
  material_movement --> material_reservation
  material_movement --> operating_location
  material_movement --> product_catalog
  material_movement --> receipt
  inspection_lot --> vehicle
  inspection_result --> inspection_lot
  inspection_result --> rework_order
  rework_order --> inspection_result
  rework_execution --> operating_location
  rework_execution --> rework_order
  outbound_shipment --> business_partner
  outbound_shipment --> operating_location
  shipment_vehicle --> outbound_shipment
  shipment_vehicle --> vehicle
  delivery_document --> outbound_shipment
  delivery_document --> sales_order
  delivery --> delivery_document
  delivery --> shipment_vehicle
  job_dispatch --> vehicle_operation
  sales_order_status --> sales_order
  purchase_request_status --> purchase_request
  inspection_lot_status --> inspection_lot
  rework_job_history --> rework_execution
  classDef sys0 fill:#64748b,color:#fff,stroke:#334155
  class business_partner,operating_location,product_catalog sys0
  classDef sys1 fill:#355c82,color:#fff,stroke:#334155
  class business_change,sales_order,sales_item,production_plan,production_order,vehicle_allocation,sales_order_status sys1
  classDef sys2 fill:#726496,color:#fff,stroke:#334155
  class bom_revision,bom_component,approved_substitute sys2
  classDef sys3 fill:#347b79,color:#fff,stroke:#334155
  class production_confirmation,production_operation,vehicle,vehicle_operation,operation_interrupt,rework_execution,job_dispatch,rework_job_history sys3
  classDef sys4 fill:#906330,color:#fff,stroke:#334155
  class purchase_request,purchase_order,purchase_item,purchase_schedule,supplier_shipment,supplier_shipment_item,purchase_request_status sys4
  classDef sys5 fill:#507e53,color:#fff,stroke:#334155
  class material_reservation,receipt,material_movement sys5
  classDef sys6 fill:#9a5862,color:#fff,stroke:#334155
  class inspection_lot,inspection_result,rework_order,inspection_lot_status sys6
  classDef sys7 fill:#3d6c91,color:#fff,stroke:#334155
  class outbound_shipment,shipment_vehicle,delivery_document,delivery sys7
```

Arrows represent declared FK references at the table level; multiple roles between the same tables are collapsed in this overview. The full column-level ERD and exact DDL are in the publication archive.

[Detailed ERD and table explanations](erd/README.md) · [Query statistics and requests](queries/README.md)

| Metric | Value |
|---|---:|
| Tables | 39 |
| Columns | 279 |
| Rows | 71,917 |
| Declared FK constraints | 67 |
| Registered EDs | 94 |
| Case notions | 21 |
| Requests | 100 |
| Independent scenarios | 60 |
| Table/timestamp event sources | 22 |
| Single-column activity sources | 8 |
| Other business-object tables | 9 |

## Publication status

Query CSV and JSONL are exact original bytes. Documentation is registered here. **SQLite, schema, data dictionary and full Graphviz ERD files await upload from the exact public archive.** Use the verified staging helper with `AutomotiveFlow_RC38_GitHub_Public.zip` to install them, then commit and push. Never upload the private evaluator package.

DB SHA-256: `5819a3f4b5150dd15405032aa71d35de63c88738afab2c6debd6d5e3ce9ef1ac`.

The snapshot is closed historical manufacturing and fulfillment; it has no right-censored active manufacturing orders, historical vehicle reassignments, or multiple final lots per vehicle. The monitored component list is not a full vehicle BOM. Repeat inspections and split receipts are represented.

Registered ED audit: zero mixed encoding or independent multiple activity columns; reference scenarios contain no explicit case-population filter. Automatic regeneration matched 596/596 artifacts. The owner reports semantic review complete; a separate reviewer submission was not reverified here. Official evaluator integration remains pending.

ERD annotations and reference-derived aggregate statistics are for documentation only, not additional model inputs. No per-request answer mappings, Reference, Gold or occurrence ledger are published.
