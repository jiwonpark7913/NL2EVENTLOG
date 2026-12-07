# Detailed ERD and table descriptions

Amber = activity-determining column; green = registered occurrence timestamp; blue = primary key. These annotations concern registered EDs, not all conceivable business events. The diagrams below summarize table grain and target tables; the staged Graphviz ERD shows all column-level FK constraints and other date/time columns.

## Master Data — Master Data Management

Maintains shared identifiers for business partners, operating locations, and products used across operational systems.

![Master table detail](Catalog_Master.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `business_partner` | Stores the identities of customers, dealers and suppliers so that sales, procurement and transportation records refer to the same business parties. | 554 | — | — |
| `operating_location` | Defines plants, work centers and inventory locations used to identify where production, storage and material movements take place. | 24 | — | — |
| `product_catalog` | Maintains the vehicle model and component identifiers referenced by commercial orders, engineering specifications and material transactions. | 64 | — | — |

## ERP — Enterprise Resource Planning

Manages dealer demand, commercial orders, production planning and authorization, and allocation of finished vehicles to sales commitments.

![ERP table detail](Catalog_ERP.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `business_change` | Records sales quantity amendments, production plan revisions and engineering change requests, with the relevant decision or implementation milestones. | 340 | — | approved_at, changed_at, implemented_at, rejected_at, requested_at, reviewed_at, revised_at |
| `sales_order` | Identifies each dealer-managed commercial order and serves as the parent record for its requested vehicle lines and order lifecycle history. | 611 | — | — |
| `sales_item` | Records an individual vehicle configuration and quantity requested on a commercial order, including its entry, acceptance and cancellation milestones. | 879 | — | accepted_at, cancelled_at, entered_at |
| `production_plan` | Defines a site-level manufacturing plan for a vehicle model and groups the production orders authorized to execute that plan. | 155 | — | created_at, released_at |
| `production_order` | Identifies an authorized manufacturing batch, its applicable specification and the lifecycle from order creation and release through manufacturing completion and administrative closure. | 312 | — | actual_finish_at, actual_start_at, closed_at, created_at, released_at |
| `vehicle_allocation` | Links an individual manufactured vehicle to a sales order line and records when the commercial assignment is made and confirmed. | 1619 | — | allocated_at, confirmed_at |
| `sales_order_status` | Stores individual commercial order lifecycle records, such as opening, confirmation and closure, with the time each status was recorded. | 1833 | status | occurred_at |

## PLM — Product Lifecycle Management

Controls engineering specifications, bill-of-material revisions, component requirements, and approved alternative parts.

![PLM table detail](Catalog_PLM.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `bom_revision` | Identifies a distinct version of the monitored vehicle component specification and records its creation and release milestones. | 48 | — | created_at, released_at |
| `bom_component` | Specifies an individual monitored component requirement within a particular BOM revision. | 150 | — | — |
| `approved_substitute` | Links a required component to an approved alternative material that may be used under the corresponding specification revision. | 48 | — | — |

## MES — Manufacturing Execution System

Records shop-floor work instructions, job dispatch, vehicle-level operations, interruptions, production confirmations, and rework execution.

![MES table detail](Catalog_MES.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `production_confirmation` | Records individual job reports and partial or final batch output confirmations, distinguishing operator reporting from system posting. | 8900 | confirmation_type | posted_at, reported_at |
| `production_operation` | Defines a routing step within a manufacturing batch and records the issuance of instructions for that step. | 1248 | — | instructed_at |
| `vehicle` | Identifies each individually manufactured vehicle, links it to its production order and records registration and manufacturing completion. | 1619 | — | completed_at, registered_at |
| `vehicle_operation` | Records the execution of a particular manufacturing operation on an individual vehicle, with its actual start and finish times. | 6476 | operation_no | finished_at, started_at |
| `operation_interrupt` | Stores each pause-and-resume interval associated with an individual manufacturing job. | 874 | — | paused_at, resumed_at |
| `rework_execution` | Identifies an execution attempt under a corrective work order and its operating location. | 505 | — | — |
| `job_dispatch` | Records the assignment of an individual manufacturing job before its execution. | 6476 | — | assigned_at |
| `rework_job_history` | Stores the start, completion and reporting milestones of corrective work as individual coded history records. | 1515 | job_code | occurred_at |

## SCM — Supply Chain Management

Coordinates procurement requests, supplier purchase orders, delivery schedules, and inbound shipments of production materials.

![SCM table detail](Catalog_SCM.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `purchase_request` | Identifies an internal procurement request linked to the reserved material requirement that motivated it. | 1161 | — | — |
| `purchase_order` | Records a supplier-facing purchasing document and its issuance, supplier acknowledgment and administrative closure. | 774 | — | acknowledged_at, closed_at, issued_at |
| `purchase_item` | Defines an individual material and quantity position on a purchase order and links it to the relevant procurement request. | 1326 | — | confirmed_at, entered_at |
| `purchase_schedule` | Specifies a scheduled delivery quantity and date for a purchase item, including the time the delivery commitment was agreed. | 1642 | — | agreed_at |
| `supplier_shipment` | Identifies an inbound supplier consignment and tracks its preparation, departure and arrival at the manufacturing site. | 1535 | — | arrived_at, departed_at, packed_at |
| `supplier_shipment_item` | Records the material quantity carried on an inbound consignment against a delivery schedule, including packing and loading milestones. | 1886 | — | loaded_at, packed_at |
| `purchase_request_status` | Stores the submission, approval and conversion milestones of an internal procurement request as individual status history records. | 3483 | status | occurred_at |

## WMS — Warehouse Management System

Tracks material reservations, physical receipts, inventory transfers, production issues, and material returns.

![WMS table detail](Catalog_WMS.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `material_reservation` | Tracks a production order's component requirement from reservation and stock allocation through fulfillment, including authorized substitution when applicable. | 974 | — | allocated_at, fulfilled_at, reserved_at, substitution_authorized_at |
| `receipt` | Records the physical receipt of an inbound material line, including unloading, quantity counting and system receipt posting. | 1886 | — | counted_at, posted_at, unloaded_at |
| `material_movement` | Records an individual inventory transfer, production issue or return, together with the movement time and relevant material and location references. | 6056 | movement_type | moved_at |

## QMS — Quality Management System

Manages vehicle inspections, inspection outcomes, corrective work orders, and quality release decisions.

![QMS table detail](Catalog_QMS.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `inspection_lot` | Identifies the final-quality inspection work package associated with an individual manufactured vehicle. | 1619 | — | — |
| `inspection_result` | Records the outcome and actual testing time of an individual initial inspection or subsequent inspection attempt. | 3743 | result_class | tested_at |
| `rework_order` | Identifies corrective work requested in response to a failed inspection and records its request, authorization and closure milestones. | 433 | — | authorized_at, closed_at, requested_at |
| `inspection_lot_status` | Stores the opening, inspection, acceptance and shipping-release milestones of a vehicle inspection lot as individual status history records. | 6476 | status | occurred_at |

## Logistics — Outbound Transportation and Delivery

Coordinates vehicle transport consignments, loading and unloading, dealer acceptance, and commercial delivery to customers.

![Logistics table detail](Catalog_Logistics.svg)

| Table | Business purpose (one row) | Rows | Activity column | Occurrence timestamp |
|---|---|---:|---|---|
| `outbound_shipment` | Identifies a vehicle transport consignment to a dealer and tracks preparation, carrier assignment, departure, arrival and closure. | 715 | — | arrived_at, carrier_assigned_at, closed_at, created_at, departed_at |
| `shipment_vehicle` | Links an individual vehicle to an outbound consignment and records transport assignment, loading and unloading. | 1619 | — | assigned_at, loaded_at, unloaded_at |
| `delivery_document` | Identifies a commercial delivery document linking a sales order to an outbound consignment, with issuance and acceptance milestones. | 720 | — | accepted_at, issued_at |
| `delivery` | Records the delivery of an individual vehicle, including preparation, dealer acceptance and final customer handover. | 1619 | — | customer_handover_at, dealer_accepted_at, prepared_at |

