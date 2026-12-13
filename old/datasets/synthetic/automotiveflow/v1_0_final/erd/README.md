# Detailed ERD and table descriptions

[Full ERD](ERD_Detail.svg) · [Overview](ERD_Overview.svg)

Amber: registered activity-determining column. Green: registered occurrence timestamp. Gray: other time columns. Blue: PK/FK. Color annotations are documentation, not model inputs. The declared FK constraints are represented by arrows from referencing to referenced tables.

## Master — Master Data Management

Maintains shared identifiers for business partners, operating locations and products.

![Master detailed ERD](Detail_Master.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `business_partner` | One customer account, dealership, or component supplier, distinguished by record_type. | 554 | — | — |
| `operating_location` | One manufacturing site, work center, or inventory location; non-site records refer to their parent site. | 24 | — | — |
| `product_catalog` | One stocked component specification or sellable vehicle model family. | 64 | — | — |

## ERP — Enterprise Resource Planning

Manages commercial orders, demand changes, production plans and orders, and vehicle allocations.

![ERP detailed ERD](Detail_ERP.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `sales_order` | One dealer-managed commercial order, potentially containing multiple order lines. Historical processing milestones are recorded in sales_order_status. | 611 | — | — |
| `sales_item` | One line of a sales document; a line can request several individually identifiable vehicles. | 879 | — | accepted_at, cancelled_at, entered_at |
| `production_plan` | One model-specific site production planning batch covering multiple production orders. | 155 | — | created_at, released_at |
| `production_order` | One execution order for a batch of vehicles sharing a model, plant and monitored BOM revision. | 307 | — | actual_finish_at, actual_start_at, closed_at, created_at, released_at |
| `vehicle_allocation` | One vehicle assignment record to a sales line. This snapshot records at most one vehicle-to-sales assignment; historical commercial reassignment is not modeled. | 1,496 | — | allocated_at, confirmed_at |
| `sales_order_status` | One retained lifecycle transaction for a sales order. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff. | 1,796 | status | occurred_at |
| `sales_amendment` | One quantity amendment to a sales line before acceptance; multiple amendments may occur. | 247 | — | changed_at |
| `plan_revision` | One recorded schedule amendment for a production plan. | 43 | — | revised_at |

## PLM — Product Lifecycle Management

Controls engineering changes, monitored component specifications, BOM revisions and approved alternatives.

![PLM detailed ERD](Detail_PLM.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `bom_revision` | One effective revision of the simplified monitored model component list. | 48 | — | created_at, released_at |
| `bom_component` | One monitored component requirement in a specific model revision; not a complete vehicle BOM. | 150 | — | — |
| `approved_substitute` | One approved interchangeable component specification for a monitored BOM requirement. | 48 | — | — |
| `engineering_change` | One proposed modification to a model specification, with its decision and implementation milestones. | 48 | — | approved_at, implemented_at, rejected_at, requested_at, reviewed_at |

## MES — Manufacturing Execution System

Records shop-floor work instructions, dispatch, vehicle operations, interruptions, production confirmations and rework.

![MES detailed ERD](Detail_MES.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `production_confirmation` | One output confirmation report, either an individual vehicle job or an incremental routing-operation batch report. | 7,799 | confirmation_type | posted_at, reported_at |
| `production_operation` | One planned routing operation within a production order, shared by the vehicles in that order. | 1,228 | — | instructed_at |
| `vehicle` | One physical vehicle manufactured in a specific production order. | 1,496 | — | completed_at, registered_at |
| `vehicle_operation` | One actual execution of a routing operation on a particular vehicle. | 5,666 | operation_no | finished_at, started_at |
| `operation_interrupt` | One interruption interval within an individual job; a job may stop more than once. | 784 | — | paused_at, resumed_at |
| `rework_execution` | One actual execution attempt of an authorized corrective work order; further attempts may follow a failed retest. Historical processing milestones are recorded in rework_job_history. | 443 | — | — |
| `job_dispatch` | One assignment of an individual manufacturing job to a team in its work center execution queue. A job can be reassigned before work begins. Each dispatch is a distinct transaction. | 6,064 | — | assigned_at |
| `rework_job_history` | One retained lifecycle transaction for a rework execution. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff. | 1,325 | job_code | occurred_at |

## SCM — Supply Chain Management

Coordinates procurement requests, supplier orders, delivery schedules and inbound shipments.

![SCM detailed ERD](Detail_SCM.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `purchase_request` | One procurement requisition for a specified quantity of a production material reservation. A reservation may require multiple requisitions and a requisition may be split across supplier purchase lines. Historical processing milestones are recorded in purchase_request_status. | 1,141 | — | — |
| `purchase_order` | One commercial order to a single supplier; contains one or more material lines. | 755 | — | acknowledged_at, closed_at, issued_at |
| `purchase_item` | One material line on a purchase document for a quantity of an approved requisition. Several supplier lines may fulfill one requisition. | 1,298 | — | confirmed_at, entered_at |
| `purchase_schedule` | One scheduled delivery quantity and date for a purchase line; a line can have multiple schedules. | 1,609 | — | agreed_at |
| `supplier_shipment` | One inbound dispatch by one supplier to a receiving plant; may consolidate several scheduled lines. | 1,378 | — | arrived_at, departed_at, packed_at |
| `supplier_shipment_item` | One quantity of a delivery schedule assigned to an inbound shipment. | 1,699 | — | loaded_at, packed_at |
| `purchase_request_status` | One retained lifecycle transaction for a purchase request. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff. | 3,595 | status | occurred_at |

## WMS — Warehouse Management System

Tracks material reservations, receipts, inventory transfers, issues and returns.

![WMS detailed ERD](Detail_WMS.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `material_reservation` | One reserved monitored component requirement for a production order. | 957 | — | allocated_at, fulfilled_at, reserved_at, substitution_authorized_at |
| `receipt` | One posted receiving transaction for an inbound shipment line. An observed inbound line can have zero or one receiving transaction; multiple receipts per purchase line are retained. | 1,691 | — | counted_at, posted_at, unloaded_at |
| `material_movement` | One physical inventory transfer or issue/return for a received lot and reservation. | 5,387 | movement_type | moved_at |

## QMS — Quality Management System

Manages final inspection, inspection results, corrective work and quality release.

![QMS detailed ERD](Detail_QMS.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `inspection_lot` | One independently identified final quality inspection work package for a vehicle. Vehicles with an opened final lot have one lot; retests are recorded separately. Historical processing milestones are recorded in inspection_lot_status. | 1,407 | — | — |
| `inspection_result` | One result for a specific check attempt within an inspection lot. | 3,251 | result_class | tested_at |
| `rework_order` | One authorized corrective work order responding to a failed check. | 379 | — | authorized_at, closed_at, requested_at |
| `inspection_lot_status` | One retained lifecycle transaction for a inspection lot. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff. | 5,620 | status | occurred_at |

## Logistics — Outbound Transportation and Delivery

Coordinates outbound vehicle consignments, loading, unloading, dealer acceptance and customer delivery.

![Logistics detailed ERD](Detail_Logistics.svg)

| Table | Business purpose / row grain | Rows | Activity column | Occurrence timestamps |
|---|---|---:|---|---|
| `outbound_shipment` | One transport consignment to a particular dealer; a dealer order can be split across consignments. | 629 | — | arrived_at, carrier_assigned_at, closed_at, created_at, departed_at |
| `shipment_vehicle` | One individual vehicle assigned to and transported on a shipment. | 1,400 | — | assigned_at, loaded_at, unloaded_at |
| `delivery_document` | One commercial delivery document for a sales order carried on a particular outbound consignment; its items are individual vehicle deliveries. | 632 | — | accepted_at, issued_at |
| `delivery` | One item of a commercial delivery document associated with a physical transport assignment; dealer acceptance and customer handover are independent milestones. An observed transport assignment may have zero or one delivery item. | 1,390 | — | customer_handover_at, dealer_accepted_at, prepared_at |

