# Detailed ERD and table descriptions

Amber = activity-determining column; green = registered occurrence timestamp; blue = primary key. These annotations concern registered EDs, not all conceivable business events. The diagrams below summarize table grain and target tables; the staged Graphviz ERD shows all column-level FK constraints and other date/time columns.

## Master

![Master table detail](Catalog_Master.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `business_partner` | Customer, dealership or supplier account | 554 | — | — |
| `operating_location` | Plant, work center or inventory location | 24 | — | — |
| `product_catalog` | Component specification or vehicle model family | 64 | — | — |

## ERP

![ERP table detail](Catalog_ERP.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `business_change` | Sales quantity amendment, plan revision or engineering change | 340 | — | approved_at, changed_at, implemented_at, rejected_at, requested_at, reviewed_at, revised_at |
| `sales_order` | Dealer-managed commercial order | 611 | — | — |
| `sales_item` | Commercial order line requesting vehicles | 879 | — | accepted_at, cancelled_at, entered_at |
| `production_plan` | Model-specific site planning batch | 155 | — | created_at, released_at |
| `production_order` | Execution order for a batch of vehicles | 312 | — | actual_finish_at, actual_start_at, closed_at, created_at, released_at |
| `vehicle_allocation` | Assignment of a vehicle to a sales line | 1619 | — | allocated_at, confirmed_at |
| `sales_order_status` | Sales order lifecycle transaction | 1833 | status | occurred_at |

## PLM

![PLM table detail](Catalog_PLM.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `bom_revision` | Effective version of the monitored component list | 48 | — | created_at, released_at |
| `bom_component` | Monitored component requirement within a revision | 150 | — | — |
| `approved_substitute` | Approved alternative component for a monitored requirement | 48 | — | — |

## MES

![MES table detail](Catalog_MES.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `production_confirmation` | Individual job or incremental batch output report | 8900 | confirmation_type | posted_at, reported_at |
| `production_operation` | Routing operation within a production order | 1248 | — | instructed_at |
| `vehicle` | Individual manufactured vehicle | 1619 | — | completed_at, registered_at |
| `vehicle_operation` | Actual execution of a routing operation on a vehicle | 6476 | operation_no | finished_at, started_at |
| `operation_interrupt` | Interruption interval within an individual job | 874 | — | paused_at, resumed_at |
| `rework_execution` | Execution attempt of a corrective work order | 505 | — | — |
| `job_dispatch` | Dispatch record for an individual manufacturing job | 6476 | — | assigned_at |
| `rework_job_history` | Corrective job lifecycle transaction | 1515 | job_code | occurred_at |

## SCM

![SCM table detail](Catalog_SCM.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `purchase_request` | Procurement request for reserved material quantity | 1161 | — | — |
| `purchase_order` | Commercial order to a supplier | 774 | — | acknowledged_at, closed_at, issued_at |
| `purchase_item` | Material line of a supplier purchase document | 1326 | — | confirmed_at, entered_at |
| `purchase_schedule` | Scheduled delivery quantity and date for a purchase line | 1642 | — | agreed_at |
| `supplier_shipment` | Inbound supplier dispatch to a plant | 1535 | — | arrived_at, departed_at, packed_at |
| `supplier_shipment_item` | Delivery-schedule quantity on an inbound shipment | 1886 | — | loaded_at, packed_at |
| `purchase_request_status` | Procurement request lifecycle transaction | 3483 | status | occurred_at |

## WMS

![WMS table detail](Catalog_WMS.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `material_reservation` | Reserved component requirement for a production order | 974 | — | allocated_at, fulfilled_at, reserved_at, substitution_authorized_at |
| `receipt` | Receiving transaction for an inbound shipment line | 1886 | — | counted_at, posted_at, unloaded_at |
| `material_movement` | Inventory transfer, issue or return | 6056 | movement_type | moved_at |

## QMS

![QMS table detail](Catalog_QMS.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `inspection_lot` | Final quality inspection work package for a vehicle | 1619 | — | — |
| `inspection_result` | Result of a specific inspection attempt | 3743 | result_class | tested_at |
| `rework_order` | Corrective work order responding to a failed check | 433 | — | authorized_at, closed_at, requested_at |
| `inspection_lot_status` | Inspection lot lifecycle transaction | 6476 | status | occurred_at |

## Logistics

![Logistics table detail](Catalog_Logistics.svg)

| Table | Business row grain | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `outbound_shipment` | Vehicle transport consignment to a dealer | 715 | — | arrived_at, carrier_assigned_at, closed_at, created_at, departed_at |
| `shipment_vehicle` | Individual vehicle transported on a shipment | 1619 | — | assigned_at, loaded_at, unloaded_at |
| `delivery_document` | Commercial delivery document for an order and consignment | 720 | — | accepted_at, issued_at |
| `delivery` | Individual commercial vehicle delivery | 1619 | — | customer_handover_at, dealer_accepted_at, prepared_at |

