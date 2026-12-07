# AutomotiveFlow — Data Dictionary

Synthetic operational snapshot for a fictional automotive manufacturer. Logical systems are presented together in one SQLite database. Not a production export or a complete vehicle BOM.

All time values are UTC text YYYY-MM-DD HH:MM:SS, second format with minute-resolution simulation. Planned, forecast, actual, posting, and ingestion times are distinguished by their individual definitions. No implied ordering between occurrences with equal timestamps.

Internal text identifiers are synthetic; commercial business numbers are separate where applicable. Header/line/operation positions form composite identities where declared in schema. Keys and references are explicit in schema.sql. Null time values indicate the corresponding condition did not occur where stated.

Operational snapshot as of 2025-06-02 18:45:00 UTC. Only observed business milestones are stored; planned and forecast times can be later than the cutoff. Some sales, procurement, manufacturing, inspection and delivery objects are incomplete. Component model monitors selected requirements, not a complete BOM. Commercial reassignment, material lot tracking and multiple final lots per vehicle are not modeled. Manufacturing jobs may be dispatched to multiple teams before execution. Cancelled sales orders and procurement rejection and resubmission are represented.

This dictionary describes ordinary operational records. SQLite foreign keys and uniqueness constraints are defined in schema.sql. Composite reference pairs are interpreted together, not as independent relationships.

## `business_partner` — Master
One customer account, dealership, or component supplier, distinguished by record_type.
Primary identity: `catalog_id`. Rows: 554.

| Column | SQLite type | Business meaning |
|---|---|---|
| `catalog_id` | TEXT | Internal identifier of this catalog record, equal to its subtype-specific identifier. |
| `record_type` | TEXT | Business subtype: DEALER, CUSTOMER, SUPPLIER. |
| `dealer_id` | TEXT | Internal dealership identifier. Present for DEALER records only. Applicable only to DEALER; NULL for other record types. |
| `dealer_code` | TEXT | Business dealership code. Applicable only to DEALER; NULL for other record types. |
| `region` | TEXT | Synthetic destination region. Applicable only to DEALER, SUPPLIER; NULL for other record types. |
| `customer_id` | TEXT | Internal account identifier. Present for CUSTOMER records only. Applicable only to CUSTOMER; NULL for other record types. |
| `account_no` | TEXT | Synthetic commercial account number. Applicable only to CUSTOMER; NULL for other record types. |
| `segment` | TEXT | Customer segment: RETAIL or FLEET. Applicable only to CUSTOMER; NULL for other record types. |
| `supplier_id` | TEXT | Internal supplier identifier. Present for SUPPLIER records only. Applicable only to SUPPLIER; NULL for other record types. |
| `supplier_code` | TEXT | Business supplier code. Applicable only to SUPPLIER; NULL for other record types. |

## `operating_location` — Master
One manufacturing site, work center, or inventory location; non-site records refer to their parent site.
Primary identity: `catalog_id`. Rows: 24.

| Column | SQLite type | Business meaning |
|---|---|---|
| `catalog_id` | TEXT | Internal identifier of this catalog record, equal to its subtype-specific identifier. |
| `record_type` | TEXT | Business subtype: PLANT, WORK_CENTER, WAREHOUSE. |
| `plant_id` | TEXT | Internal site identifier. Present for PLANT records only. Applicable only to PLANT; NULL for other record types. |
| `plant_code` | TEXT | Business code for the site. Applicable only to PLANT; NULL for other record types. |
| `region` | TEXT | Synthetic operating region. Applicable only to PLANT; NULL for other record types. |
| `wc_id` | TEXT | Internal work-center identifier. Present for WORK_CENTER records only. Applicable only to WORK_CENTER; NULL for other record types. |
| `center_code` | TEXT | Work-center code unique within the plant. Applicable only to WORK_CENTER; NULL for other record types. |
| `process_area` | TEXT | Manufacturing area: BODY, PAINT, ASSEMBLY or TEST. Applicable only to WORK_CENTER; NULL for other record types. |
| `warehouse_id` | TEXT | Internal location identifier. Present for WAREHOUSE records only. Applicable only to WAREHOUSE; NULL for other record types. |
| `location_code` | TEXT | Storage location code unique within site. Applicable only to WAREHOUSE; NULL for other record types. |
| `location_type` | TEXT | Receiving dock, central storage or line-side staging. Applicable only to WAREHOUSE; NULL for other record types. |
| `parent_plant_id` | TEXT | Manufacturing site that owns a work center or storage location; null for the plant itself. Applicable only to WORK_CENTER, WAREHOUSE; NULL for other record types. |

Declared relationships:
- `parent_plant_id` → `operating_location(plant_id)`.

## `product_catalog` — Master
One stocked component specification or sellable vehicle model family.
Primary identity: `catalog_id`. Rows: 64.

| Column | SQLite type | Business meaning |
|---|---|---|
| `catalog_id` | TEXT | Internal identifier of this catalog record, equal to its subtype-specific identifier. |
| `record_type` | TEXT | Business subtype: MATERIAL, VEHICLE_MODEL. |
| `material_id` | TEXT | Internal material identifier. Present for MATERIAL records only. Applicable only to MATERIAL; NULL for other record types. |
| `part_no` | TEXT | Business part number. Applicable only to MATERIAL; NULL for other record types. |
| `description` | TEXT | Component description. Applicable only to MATERIAL; NULL for other record types. |
| `uom` | TEXT | Stockkeeping unit; EA means individual pieces. Applicable only to MATERIAL; NULL for other record types. |
| `model_id` | TEXT | Internal model identifier. Present for VEHICLE_MODEL records only. Applicable only to VEHICLE_MODEL; NULL for other record types. |
| `model_code` | TEXT | Business model code. Applicable only to VEHICLE_MODEL; NULL for other record types. |
| `powertrain` | TEXT | Powertrain category: EV, HYBRID or ICE. Applicable only to VEHICLE_MODEL; NULL for other record types. |

## `production_confirmation` — MES
One output confirmation report, either an individual vehicle job or an incremental routing-operation batch report.
Primary identity: `report_id`. Rows: 7,799.

| Column | SQLite type | Business meaning |
|---|---|---|
| `report_id` | TEXT | Internal report identity; equal to the unit or batch confirmation identifier. |
| `report_scope` | TEXT | Reporting scope; UNIT refers to one individual job, BATCH to a routing operation. |
| `confirmation_id` | TEXT | Individual confirmation identity; present only for unit reports. |
| `batch_confirmation_id` | TEXT | Batch confirmation identity; present only for batch reports. |
| `run_id` | TEXT | Individual job; present only for unit reports. |
| `prod_id` | TEXT | Production order for batch report; null for unit reports. |
| `operation_no` | INTEGER | Routing operation for batch report; null for unit reports. |
| `confirmation_type` | TEXT | Output report category: U is an individual job report, P an incremental routing-operation report with further reporting expected, F a final routing-operation report. The category is consistent with reporting scope. reported_at is submission; posted_at is successful system posting, not physical production completion. |
| `good_qty` | INTEGER | Incremental completed quantity; one for a unit report, not cumulative. |
| `reported_at` | TEXT | Actual report submission, not physical completion. |
| `posted_at` | TEXT | Actual successful system posting time. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `prod_id, operation_no` → `production_operation(prod_id, operation_no)`.
- `run_id` → `vehicle_operation(run_id)`.

## `bom_revision` — PLM
One effective revision of the simplified monitored model component list.
Primary identity: `revision_id`. Rows: 48.

| Column | SQLite type | Business meaning |
|---|---|---|
| `revision_id` | TEXT | Internal revision identifier. |
| `model_id` | TEXT | Model to which this revision applies. |
| `revision_code` | TEXT | Business revision code within a model. |
| `change_id` | TEXT | Change authorizing this revision; null for the initial specification. |
| `created_at` | TEXT | Actual creation of the revision record. |
| `released_at` | TEXT | Actual specification release. |
| `valid_from` | TEXT | Inclusive start of production applicability. |
| `valid_to` | TEXT | Exclusive end of applicability; null for the final revision. |

Declared relationships:
- `change_id` → `engineering_change(change_id)`.
- `model_id` → `product_catalog(model_id)`.

## `bom_component` — PLM
One monitored component requirement in a specific model revision; not a complete vehicle BOM.
Primary identity: `revision_id, position_no`. Rows: 150.

| Column | SQLite type | Business meaning |
|---|---|---|
| `revision_id` | TEXT | Parent product specification revision. |
| `position_no` | INTEGER | Component position within the revision. |
| `material_id` | TEXT | Required component. |
| `units_per_vehicle` | INTEGER | Pieces required for each vehicle. |

Declared relationships:
- `material_id` → `product_catalog(material_id)`.
- `revision_id` → `bom_revision(revision_id)`.

## `approved_substitute` — PLM
One approved interchangeable component specification for a monitored BOM requirement.
Primary identity: `revision_id, required_material_id, substitute_material_id`. Rows: 48.

| Column | SQLite type | Business meaning |
|---|---|---|
| `revision_id` | TEXT | Product specification permitting the substitution. |
| `required_material_id` | TEXT | BOM component being replaced. |
| `substitute_material_id` | TEXT | Interchangeable component permitted at the same unit quantity. |
| `approved_at` | TEXT | Actual technical approval of this substitution rule. |

Declared relationships:
- `revision_id, required_material_id` → `bom_component(revision_id, material_id)`.
- `substitute_material_id` → `product_catalog(material_id)`.

## `sales_order` — ERP
One dealer-managed commercial order, potentially containing multiple order lines. Historical processing milestones are recorded in sales_order_status.
Primary identity: `so_id`. Rows: 611.

| Column | SQLite type | Business meaning |
|---|---|---|
| `so_id` | TEXT | Internal sales document identifier. |
| `order_no` | TEXT | Business sales document number. |
| `dealer_id` | TEXT | Dealer managing the order and receiving vehicles. |
| `customer_id` | TEXT | Purchasing account. |

Declared relationships:
- `customer_id` → `business_partner(customer_id)`.
- `dealer_id` → `business_partner(dealer_id)`.

## `sales_item` — ERP
One line of a sales document; a line can request several individually identifiable vehicles.
Primary identity: `so_id, line_no`. Rows: 879.

| Column | SQLite type | Business meaning |
|---|---|---|
| `so_id` | TEXT | Parent sales document. |
| `line_no` | INTEGER | Position within the sales document. |
| `model_id` | TEXT | Requested model. |
| `color` | TEXT | Requested exterior color. |
| `original_qty` | INTEGER | Initially requested count of vehicles. |
| `final_qty` | INTEGER | Current ordered quantity after amendments; zero for cancelled lines. |
| `entered_at` | TEXT | Actual registration of the line. |
| `accepted_at` | TEXT | Actual acceptance into demand planning; null for cancelled lines. |
| `cancelled_at` | TEXT | Actual line cancellation; null when not cancelled. |
| `requested_delivery_at` | TEXT | Requested delivery target, not actual handover. |

Declared relationships:
- `model_id` → `product_catalog(model_id)`.
- `so_id` → `sales_order(so_id)`.

## `production_plan` — ERP
One model-specific site production planning batch covering multiple production orders.
Primary identity: `plan_id`. Rows: 155.

| Column | SQLite type | Business meaning |
|---|---|---|
| `plan_id` | TEXT | Internal production-plan identifier. |
| `plan_no` | TEXT | Business plan reference. |
| `plant_id` | TEXT | Site scheduled to manufacture the batch. |
| `model_id` | TEXT | Planned vehicle model. |
| `created_at` | TEXT | Actual plan creation. |
| `released_at` | TEXT | Actual release to manufacturing planning. NULL means the milestone has not been observed at the snapshot cutoff. |
| `planned_start_at` | TEXT | Current target beginning of batch. |
| `planned_finish_at` | TEXT | Current target completion of batch. |
| `planned_qty` | INTEGER | Total planned number of vehicles. |

Declared relationships:
- `model_id` → `product_catalog(model_id)`.
- `plant_id` → `operating_location(plant_id)`.

## `production_order` — ERP
One execution order for a batch of vehicles sharing a model, plant and monitored BOM revision.
Primary identity: `prod_id`. Rows: 307.

| Column | SQLite type | Business meaning |
|---|---|---|
| `prod_id` | TEXT | Internal production-order identifier. |
| `order_no` | TEXT | Business manufacturing order number. |
| `plan_id` | TEXT | Parent production plan. |
| `revision_id` | TEXT | Specification applicable when manufacture begins. |
| `quantity` | INTEGER | Ordered number of vehicles, not individual output. |
| `created_at` | TEXT | Actual manufacturing order creation. |
| `released_at` | TEXT | Actual authorization for execution. NULL means the milestone has not been observed at the snapshot cutoff. |
| `planned_start_at` | TEXT | Target start of the order. |
| `expected_start_at` | TEXT | Latest predicted start; not an observed start. |
| `actual_start_at` | TEXT | Actual first vehicle operation start in the batch. NULL means the milestone has not been observed at the snapshot cutoff. |
| `actual_finish_at` | TEXT | Actual completion of final manufacturing operation in the batch, not quality release. NULL means the milestone has not been observed at the snapshot cutoff. |
| `closed_at` | TEXT | Actual administrative closure following manufacturing and final quality clearance. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `revision_id` → `bom_revision(revision_id)`.
- `plan_id` → `production_plan(plan_id)`.

## `production_operation` — MES
One planned routing operation within a production order, shared by the vehicles in that order.
Primary identity: `prod_id, operation_no`. Rows: 1,228.

| Column | SQLite type | Business meaning |
|---|---|---|
| `prod_id` | TEXT | Parent manufacturing order. |
| `operation_no` | INTEGER | Operation sequence within order routing. |
| `wc_id` | TEXT | Responsible work center. |
| `operation_code` | TEXT | Manufacturing process area. |
| `instructed_at` | TEXT | Actual issue of the batch work instruction. NULL means the milestone has not been observed at the snapshot cutoff. |
| `planned_start_at` | TEXT | Target operation start, not execution. |
| `planned_finish_at` | TEXT | Target operation completion. |

Declared relationships:
- `wc_id` → `operating_location(wc_id)`.
- `prod_id` → `production_order(prod_id)`.

## `vehicle` — MES
One physical vehicle manufactured in a specific production order.
Primary identity: `vehicle_id`. Rows: 1,496.

| Column | SQLite type | Business meaning |
|---|---|---|
| `vehicle_id` | TEXT | Internal vehicle identifier. |
| `vin` | TEXT | Synthetic 17-character VIN-like identifier; not a registered VIN. |
| `prod_id` | TEXT | Order under which the vehicle is manufactured. |
| `color` | TEXT | Exterior color of the vehicle. |
| `registered_at` | TEXT | Actual assignment of internal vehicle identity before work. |
| `completed_at` | TEXT | Actual completion of all manufacturing operations on the individual vehicle. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `prod_id` → `production_order(prod_id)`.

## `vehicle_allocation` — ERP
One vehicle assignment record to a sales line. This snapshot records at most one vehicle-to-sales assignment; historical commercial reassignment is not modeled.
Primary identity: `allocation_id`. Rows: 1,496.

| Column | SQLite type | Business meaning |
|---|---|---|
| `allocation_id` | TEXT | Internal assignment identifier. |
| `vehicle_id` | TEXT | Individual assigned vehicle. |
| `so_id` | TEXT | Sales document receiving the vehicle. |
| `line_no` | INTEGER | Receiving sales line. |
| `allocated_at` | TEXT | Actual allocation decision. |
| `confirmed_at` | TEXT | Actual allocation confirmation. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `so_id, line_no` → `sales_item(so_id, line_no)`.
- `vehicle_id` → `vehicle(vehicle_id)`.

## `vehicle_operation` — MES
One actual execution of a routing operation on a particular vehicle.
Primary identity: `run_id`. Rows: 5,666.

| Column | SQLite type | Business meaning |
|---|---|---|
| `run_id` | TEXT | Internal execution identifier. |
| `vehicle_id` | TEXT | Vehicle undergoing work. |
| `prod_id` | TEXT | Manufacturing order owning the routing operation. |
| `operation_no` | INTEGER | Specific operation within that order. |
| `started_at` | TEXT | Actual execution start. NULL means the milestone has not been observed at the snapshot cutoff. |
| `finished_at` | TEXT | Actual execution finish. NULL means the milestone has not been observed at the snapshot cutoff. |
| `recorded_at` | TEXT | MES ingestion time, potentially later than actual execution. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `prod_id, operation_no` → `production_operation(prod_id, operation_no)`.
- `vehicle_id` → `vehicle(vehicle_id)`.

## `operation_interrupt` — MES
One interruption interval within an individual job; a job may stop more than once.
Primary identity: `interrupt_id`. Rows: 784.

| Column | SQLite type | Business meaning |
|---|---|---|
| `interrupt_id` | TEXT | Internal interruption identifier. |
| `run_id` | TEXT | Affected individual job. |
| `paused_at` | TEXT | Actual pause onset. |
| `resumed_at` | TEXT | Actual restart after the pause. NULL means the milestone has not been observed at the snapshot cutoff. |
| `reason` | TEXT | Downtime cause: EQUIPMENT or MATERIAL. |

Declared relationships:
- `run_id` → `vehicle_operation(run_id)`.

## `material_reservation` — WMS
One reserved monitored component requirement for a production order.
Primary identity: `reservation_id`. Rows: 957.

| Column | SQLite type | Business meaning |
|---|---|---|
| `reservation_id` | TEXT | Internal material reservation identifier. |
| `prod_id` | TEXT | Manufacturing order consuming material. |
| `material_id` | TEXT | BOM component requirement before substitution. |
| `supply_material_id` | TEXT | Actual component selected for procurement and issue; equals required component unless an approved interchangeable material is used. |
| `substitution_authorized_at` | TEXT | Actual decision to fulfill this requirement with an approved interchangeable component; null if original material is supplied. NULL means the milestone has not been observed at the snapshot cutoff. |
| `quantity` | INTEGER | Reserved pieces for the entire order. |
| `reserved_at` | TEXT | Actual reservation entry. |
| `allocated_at` | TEXT | Actual full stock allocation to the whole reservation after all its purchase portions are received; not a line-level allocation. NULL means the milestone has not been observed at the snapshot cutoff. |
| `fulfilled_at` | TEXT | Actual completion of net issue for the entire reservation to production; not a separate event for each purchase portion. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `supply_material_id` → `product_catalog(material_id)`.
- `material_id` → `product_catalog(material_id)`.
- `prod_id` → `production_order(prod_id)`.

## `purchase_request` — SCM
One procurement requisition for a specified quantity of a production material reservation. A reservation may require multiple requisitions and a requisition may be split across supplier purchase lines. Historical processing milestones are recorded in purchase_request_status.
Primary identity: `pr_id`. Rows: 1,141.

| Column | SQLite type | Business meaning |
|---|---|---|
| `pr_id` | TEXT | Internal requisition identifier. |
| `request_no` | TEXT | Business requisition number. |
| `reservation_id` | TEXT | Requirement motivating purchase. |
| `requested_qty` | INTEGER | Quantity of this requisition, which may be a portion of the reservation. |

Declared relationships:
- `reservation_id` → `material_reservation(reservation_id)`.

## `purchase_order` — SCM
One commercial order to a single supplier; contains one or more material lines.
Primary identity: `po_id`. Rows: 755.

| Column | SQLite type | Business meaning |
|---|---|---|
| `po_id` | TEXT | Internal purchasing document identifier. |
| `order_no` | TEXT | Business purchase order number. |
| `supplier_id` | TEXT | Contracted supplier. |
| `issued_at` | TEXT | Actual communication of the order to supplier. NULL means the milestone has not been observed at the snapshot cutoff. |
| `acknowledged_at` | TEXT | Actual supplier acknowledgment. NULL means the milestone has not been observed at the snapshot cutoff. |
| `closed_at` | TEXT | Actual administrative closure after all scheduled receipts. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `supplier_id` → `business_partner(supplier_id)`.

## `purchase_item` — SCM
One material line on a purchase document for a quantity of an approved requisition. Several supplier lines may fulfill one requisition.
Primary identity: `po_id, line_no`. Rows: 1,298.

| Column | SQLite type | Business meaning |
|---|---|---|
| `po_id` | TEXT | Parent purchasing document. |
| `line_no` | INTEGER | Position within purchase order. |
| `pr_id` | TEXT | Originating requisition; multiple purchase lines can serve the same requisition. |
| `material_id` | TEXT | Ordered material. |
| `ordered_qty` | INTEGER | Ordered pieces. |
| `entered_at` | TEXT | Actual creation of the purchasing line. |
| `confirmed_at` | TEXT | Actual supplier line confirmation. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `material_id` → `product_catalog(material_id)`.
- `pr_id` → `purchase_request(pr_id)`.
- `po_id` → `purchase_order(po_id)`.

## `purchase_schedule` — SCM
One scheduled delivery quantity and date for a purchase line; a line can have multiple schedules.
Primary identity: `po_id, line_no, schedule_no`. Rows: 1,609.

| Column | SQLite type | Business meaning |
|---|---|---|
| `po_id` | TEXT | Parent purchase document. |
| `line_no` | INTEGER | Parent purchasing line. |
| `schedule_no` | INTEGER | Schedule sequence within line. |
| `quantity` | INTEGER | Pieces assigned to this delivery schedule. |
| `agreed_at` | TEXT | Actual agreement of delivery commitment. |
| `promised_at` | TEXT | Promised delivery time, not actual receipt. |
| `expected_at` | TEXT | Latest forecast of arrival, not observed receipt. |

Declared relationships:
- `po_id, line_no` → `purchase_item(po_id, line_no)`.

## `supplier_shipment` — SCM
One inbound dispatch by one supplier to a receiving plant; may consolidate several scheduled lines.
Primary identity: `inbound_id`. Rows: 1,378.

| Column | SQLite type | Business meaning |
|---|---|---|
| `inbound_id` | TEXT | Internal inbound shipment identifier. |
| `shipment_no` | TEXT | Business supplier dispatch reference. |
| `supplier_id` | TEXT | Dispatching supplier. |
| `plant_id` | TEXT | Receiving manufacturing site. |
| `packed_at` | TEXT | Actual shipment preparation completion. NULL when preparation has not completed. |
| `departed_at` | TEXT | Actual dispatch from supplier. NULL means the milestone has not been observed at the snapshot cutoff. |
| `arrived_at` | TEXT | Actual arrival at receiving site gate. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `plant_id` → `operating_location(plant_id)`.
- `supplier_id` → `business_partner(supplier_id)`.

## `supplier_shipment_item` — SCM
One quantity of a delivery schedule assigned to an inbound shipment.
Primary identity: `inbound_line_id`. Rows: 1,699.

| Column | SQLite type | Business meaning |
|---|---|---|
| `inbound_line_id` | TEXT | Internal shipment-line identifier. |
| `inbound_id` | TEXT | Physical inbound shipment. |
| `po_id` | TEXT | Purchase document being delivered. |
| `line_no` | INTEGER | Purchase line being delivered. |
| `schedule_no` | INTEGER | Delivery schedule being fulfilled. |
| `quantity` | INTEGER | Pieces on the shipment line. |
| `packed_at` | TEXT | Actual packing of this line. |
| `loaded_at` | TEXT | Actual loading of this line at supplier. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `po_id, line_no, schedule_no` → `purchase_schedule(po_id, line_no, schedule_no)`.
- `inbound_id` → `supplier_shipment(inbound_id)`.

## `receipt` — WMS
One posted receiving transaction for an inbound shipment line. An observed inbound line can have zero or one receiving transaction; multiple receipts per purchase line are retained.
Primary identity: `receipt_id`. Rows: 1,691.

| Column | SQLite type | Business meaning |
|---|---|---|
| `receipt_id` | TEXT | Internal receiving transaction identifier. |
| `inbound_line_id` | TEXT | Inbound line physically received. |
| `dock_id` | TEXT | Destination receiving dock. |
| `received_qty` | INTEGER | Pieces physically received and accepted. |
| `unloaded_at` | TEXT | Actual unloading completion for this line. |
| `counted_at` | TEXT | Actual quantity verification. NULL means the milestone has not been observed at the snapshot cutoff. |
| `posted_at` | TEXT | Actual goods receipt posting to inventory. NULL means the milestone has not been observed at the snapshot cutoff. |
| `received_message_at` | TEXT | Actual receipt of upstream message by inventory interface, not physical unload. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `dock_id` → `operating_location(warehouse_id)`.
- `inbound_line_id` → `supplier_shipment_item(inbound_line_id)`.

## `material_movement` — WMS
One physical inventory transfer or issue/return for a received lot and reservation.
Primary identity: `movement_id`. Rows: 5,387.

| Column | SQLite type | Business meaning |
|---|---|---|
| `movement_id` | TEXT | Internal movement transaction identifier. |
| `receipt_id` | TEXT | Originating received lot from which pieces are drawn. |
| `reservation_id` | TEXT | Manufacturing requirement served by the movement. |
| `material_id` | TEXT | Moved component. |
| `from_location_id` | TEXT | Source warehouse location; null for return from production. |
| `to_location_id` | TEXT | Destination warehouse location; null for issue into production. |
| `movement_type` | INTEGER | Local inventory transaction type: 311 receiving putaway into storage, 901 replenishment transfer from storage to production line, 261 consumption against production, 262 return of previously issued stock to line-side inventory. 901 is a fictional manufacturer-specific configuration, not a claim about SAP standard codes. Origin and destination remain independently recorded. |
| `quantity` | INTEGER | Absolute pieces moved; direction follows category. |
| `moved_at` | TEXT | Actual physical movement time. |
| `posted_at` | TEXT | Actual system posting time, not physical movement. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `to_location_id` → `operating_location(warehouse_id)`.
- `from_location_id` → `operating_location(warehouse_id)`.
- `material_id` → `product_catalog(material_id)`.
- `reservation_id` → `material_reservation(reservation_id)`.
- `receipt_id` → `receipt(receipt_id)`.

## `inspection_lot` — QMS
One independently identified final quality inspection work package for a vehicle. Vehicles with an opened final lot have one lot; retests are recorded separately. Historical processing milestones are recorded in inspection_lot_status.
Primary identity: `lot_id`. Rows: 1,407.

| Column | SQLite type | Business meaning |
|---|---|---|
| `lot_id` | TEXT | Internal inspection lot identifier. |
| `lot_no` | TEXT | Business quality lot number. |
| `vehicle_id` | TEXT | Vehicle subject to final quality inspection. |

Declared relationships:
- `vehicle_id` → `vehicle(vehicle_id)`.

## `inspection_result` — QMS
One result for a specific check attempt within an inspection lot.
Primary identity: `result_id`. Rows: 3,251.

| Column | SQLite type | Business meaning |
|---|---|---|
| `result_id` | TEXT | Internal check result identifier. |
| `lot_id` | TEXT | Inspection lot being tested. |
| `test_code` | TEXT | Check performed. |
| `attempt_no` | INTEGER | Attempt sequence for this check; 1 denotes first inspection. |
| `rework_id` | TEXT | Rework whose outcome is being retested; null for the initial check. |
| `result_class` | TEXT | Local quality result classification: I-A initial check accepted, I-R initial check rejected, R-A repeat check accepted, R-R repeat check rejected. Initial results belong to attempt 1 and repeat results to later attempts; attempt_no independently records the sequence. tested_at is the time the result was determined. |
| `tested_at` | TEXT | Actual determination of the check outcome. |
| `recorded_at` | TEXT | Actual result recording time. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `rework_id` → `rework_order(rework_id)`.
- `lot_id` → `inspection_lot(lot_id)`.

## `rework_order` — QMS
One authorized corrective work order responding to a failed check.
Primary identity: `rework_id`. Rows: 379.

| Column | SQLite type | Business meaning |
|---|---|---|
| `rework_id` | TEXT | Internal rework identifier. |
| `rework_no` | TEXT | Business corrective work reference. |
| `failed_result_id` | TEXT | Original failed check that prompted corrective work. |
| `requested_at` | TEXT | Actual corrective work request. |
| `authorized_at` | TEXT | Actual approval for rework. NULL means the milestone has not been observed at the snapshot cutoff. |
| `closed_at` | TEXT | Actual closure following successful retest. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `failed_result_id` → `inspection_result(result_id)`.

## `rework_execution` — MES
One actual execution attempt of an authorized corrective work order; further attempts may follow a failed retest. Historical processing milestones are recorded in rework_job_history.
Primary identity: `rework_run_id`. Rows: 443.

| Column | SQLite type | Business meaning |
|---|---|---|
| `rework_run_id` | TEXT | Internal corrective work execution identifier. |
| `rework_id` | TEXT | Authorized corrective work order; repeated work attempts may occur before successful retest. |
| `wc_id` | TEXT | Responsible work center. |

Declared relationships:
- `wc_id` → `operating_location(wc_id)`.
- `rework_id` → `rework_order(rework_id)`.

## `outbound_shipment` — Logistics
One transport consignment to a particular dealer; a dealer order can be split across consignments.
Primary identity: `outbound_id`. Rows: 629.

| Column | SQLite type | Business meaning |
|---|---|---|
| `outbound_id` | TEXT | Internal outbound shipment identifier. |
| `shipment_no` | TEXT | Business transport document reference. |
| `plant_id` | TEXT | Origin manufacturing site. |
| `dealer_id` | TEXT | Destination dealership. |
| `created_at` | TEXT | Actual shipment document creation. |
| `carrier_assigned_at` | TEXT | Actual transport carrier assignment. NULL means the milestone has not been observed at the snapshot cutoff. |
| `planned_departure_at` | TEXT | Target departure time. |
| `departed_at` | TEXT | Actual departure after vehicle loading. NULL means the milestone has not been observed at the snapshot cutoff. |
| `arrived_at` | TEXT | Actual dealership arrival. NULL means the milestone has not been observed at the snapshot cutoff. |
| `closed_at` | TEXT | Actual transport document closure after unloading. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `dealer_id` → `business_partner(dealer_id)`.
- `plant_id` → `operating_location(plant_id)`.

## `shipment_vehicle` — Logistics
One individual vehicle assigned to and transported on a shipment.
Primary identity: `shipment_vehicle_id`. Rows: 1,400.

| Column | SQLite type | Business meaning |
|---|---|---|
| `shipment_vehicle_id` | TEXT | Internal transport assignment identifier. |
| `outbound_id` | TEXT | Physical transport consignment. |
| `vehicle_id` | TEXT | Individual transported vehicle. |
| `assigned_at` | TEXT | Actual vehicle transport assignment. |
| `loaded_at` | TEXT | Actual individual vehicle loading. NULL means the milestone has not been observed at the snapshot cutoff. |
| `unloaded_at` | TEXT | Actual individual vehicle unloading at dealership. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `vehicle_id` → `vehicle(vehicle_id)`.
- `outbound_id` → `outbound_shipment(outbound_id)`.

## `delivery_document` — Logistics
One commercial delivery document for a sales order carried on a particular outbound consignment; its items are individual vehicle deliveries.
Primary identity: `delivery_doc_id`. Rows: 632.

| Column | SQLite type | Business meaning |
|---|---|---|
| `delivery_doc_id` | TEXT | Internal delivery document identity. |
| `so_id` | TEXT | Sales order fulfilled by this document. |
| `outbound_id` | TEXT | Transport consignment carrying the document items. |
| `issued_at` | TEXT | Actual issuance of the commercial delivery document before departure. |
| `accepted_at` | TEXT | Actual confirmation of dealer receipt of all document items. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `outbound_id` → `outbound_shipment(outbound_id)`.
- `so_id` → `sales_order(so_id)`.

## `delivery` — Logistics
One item of a commercial delivery document associated with a physical transport assignment; dealer acceptance and customer handover are independent milestones. An observed transport assignment may have zero or one delivery item.
Primary identity: `delivery_id`. Rows: 1,390.

| Column | SQLite type | Business meaning |
|---|---|---|
| `delivery_id` | TEXT | Internal delivery item identifier. |
| `delivery_doc_id` | TEXT | Commercial delivery document owning this item. |
| `shipment_vehicle_id` | TEXT | Vehicle transport assignment leading to delivery. |
| `dealer_accepted_at` | TEXT | Actual dealer acceptance of the unloaded vehicle. NULL means the milestone has not been observed at the snapshot cutoff. |
| `prepared_at` | TEXT | Actual completion of pre-delivery preparation. NULL means the milestone has not been observed at the snapshot cutoff. |
| `customer_handover_at` | TEXT | Actual handover to purchasing customer. NULL means the milestone has not been observed at the snapshot cutoff. |
| `recorded_at` | TEXT | Actual delivery system recording, not physical handover. NULL means the milestone has not been observed at the snapshot cutoff. |

Declared relationships:
- `shipment_vehicle_id` → `shipment_vehicle(shipment_vehicle_id)`.
- `delivery_doc_id` → `delivery_document(delivery_doc_id)`.

## `job_dispatch` — MES
One assignment of an individual manufacturing job to a team in its work center execution queue. A job can be reassigned before work begins. Each dispatch is a distinct transaction.
Primary identity: `run_id, dispatch_no`. Rows: 6,064.

| Column | SQLite type | Business meaning |
|---|---|---|
| `run_id` | TEXT | Individual manufacturing job being dispatched. |
| `dispatch_no` | INTEGER | Dispatch sequence within the job. |
| `team_code` | TEXT | Local resource/team identifier within the work center; distinct teams can share a center. It identifies the assigned resource, not an activity or lifecycle status. |
| `assigned_at` | TEXT | Actual time of dispatch to the assigned execution team. |

Declared relationships:
- `run_id` → `vehicle_operation(run_id)`.

## `sales_order_status` — ERP
One retained lifecycle transaction for a sales order. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff.
Primary identity: `so_id, entry_no`. Rows: 1,796.

| Column | SQLite type | Business meaning |
|---|---|---|
| `so_id` | TEXT | Identity of the business object whose processing history is recorded. |
| `entry_no` | INTEGER | Journal entry position within the parent identity. It distinguishes occurrences, not necessarily their chronological order; use the occurrence time for temporal analysis. |
| `status` | TEXT | Local lifecycle transition status: OPEN — Customer demand document received and opened; CNF — Order commercially confirmed; CLSD — Administrative order closure. This is a synthetic local code list, not a vendor standard.; CANCEL — All order lines have been cancelled; the commercial order is cancelled before administrative closure. |
| `occurred_at` | TEXT | Actual business time of the recorded transition or job transaction, not its planned time or database ingestion time. |

Declared relationships:
- `so_id` → `sales_order(so_id)`.

## `purchase_request_status` — SCM
One retained lifecycle transaction for a purchase request. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff.
Primary identity: `pr_id, entry_no`. Rows: 3,595.

| Column | SQLite type | Business meaning |
|---|---|---|
| `pr_id` | TEXT | Identity of the business object whose processing history is recorded. |
| `entry_no` | INTEGER | Journal entry position within the parent identity. It distinguishes occurrences, not necessarily their chronological order; use the occurrence time for temporal analysis. |
| `status` | TEXT | Local lifecycle transition status: SUB — Internal sourcing request submitted; APV — Sourcing request authorized; CONV — Request converted to purchasing commitment. This is a synthetic local code list, not a vendor standard.; REJ — Request returned without approval; a corrected request can subsequently be submitted under the same identity. |
| `occurred_at` | TEXT | Actual business time of the recorded transition or job transaction, not its planned time or database ingestion time. |

Declared relationships:
- `pr_id` → `purchase_request(pr_id)`.

## `inspection_lot_status` — QMS
One retained lifecycle transaction for a inspection lot. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff.
Primary identity: `lot_id, entry_no`. Rows: 5,620.

| Column | SQLite type | Business meaning |
|---|---|---|
| `lot_id` | TEXT | Identity of the business object whose processing history is recorded. |
| `entry_no` | INTEGER | Journal entry position within the parent identity. It distinguishes occurrences, not necessarily their chronological order; use the occurrence time for temporal analysis. |
| `status` | TEXT | Local lifecycle transition status: OPEN — Final quality work package opened; INSP — Final inspection work commenced; ACC — Final quality acceptance granted; REL — Vehicle released by quality for shipping. This is a synthetic local code list, not a vendor standard. |
| `occurred_at` | TEXT | Actual business time of the recorded transition or job transaction, not its planned time or database ingestion time. |

Declared relationships:
- `lot_id` → `inspection_lot(lot_id)`.

## `rework_job_history` — MES
One retained lifecycle transaction for a rework execution. Each row has its own journal position within the parent; repeated transaction codes can be recorded under different positions. The snapshot contains only observed milestones up to the common cutoff.
Primary identity: `rework_run_id, entry_no`. Rows: 1,325.

| Column | SQLite type | Business meaning |
|---|---|---|
| `rework_run_id` | TEXT | Identity of the business object whose processing history is recorded. |
| `entry_no` | INTEGER | Journal entry position within the parent identity. It distinguishes occurrences, not necessarily their chronological order; use the occurrence time for temporal analysis. |
| `job_code` | TEXT | Local job transaction classification: ST — Physical corrective job commenced; CO — Physical corrective job completed; RP — Corrective job execution report submitted. This is a synthetic local code list, not a vendor standard. |
| `occurred_at` | TEXT | Actual business time of the recorded transition or job transaction, not its planned time or database ingestion time. |

Declared relationships:
- `rework_run_id` → `rework_execution(rework_run_id)`.

## `sales_amendment` — ERP
One quantity amendment to a sales line before acceptance; multiple amendments may occur.
Primary identity: `amendment_id`. Rows: 247.

| Column | SQLite type | Business meaning |
|---|---|---|
| `amendment_id` | TEXT | Internal amendment identifier. |
| `so_id` | TEXT | Sales document containing the amended line. |
| `line_no` | INTEGER | Amended line position. |
| `changed_at` | TEXT | Actual acceptance of the amendment. |
| `previous_qty` | INTEGER | Quantity before amendment. |
| `new_qty` | INTEGER | Quantity after amendment; zero for cancellation. |
| `reason` | TEXT | Demand adjustment or cancellation reason. Local values: CANCELLED, QUANTITY_CHANGE. |

Declared relationships:
- `so_id, line_no` → `sales_item(so_id, line_no)`.

## `plan_revision` — ERP
One recorded schedule amendment for a production plan.
Primary identity: `plan_revision_id`. Rows: 43.

| Column | SQLite type | Business meaning |
|---|---|---|
| `plan_revision_id` | TEXT | Internal planning amendment identifier. |
| `plan_id` | TEXT | Plan being amended. |
| `revised_at` | TEXT | Actual schedule change decision. |
| `old_start_at` | TEXT | Previous target start. |
| `new_start_at` | TEXT | Revised target start. |
| `reason` | TEXT | Reason for schedule change. Local values: SUPPLY_DELAY, CAPACITY_ADJUSTMENT. |

Declared relationships:
- `plan_id` → `production_plan(plan_id)`.

## `engineering_change` — PLM
One proposed modification to a model specification, with its decision and implementation milestones.
Primary identity: `change_id`. Rows: 48.

| Column | SQLite type | Business meaning |
|---|---|---|
| `change_id` | TEXT | Internal change identifier. |
| `change_no` | TEXT | Business engineering change number. |
| `model_id` | TEXT | Model affected by the change. |
| `reason` | TEXT | Business motivation for the modification. Local values: SUPPLIER_CHANGE, RELIABILITY, DESIGN_OPTIMIZATION, COST_REVIEW. |
| `requested_at` | TEXT | Actual submission of the change request. |
| `reviewed_at` | TEXT | Actual technical review completion. |
| `approved_at` | TEXT | Actual approval; null if rejected. |
| `rejected_at` | TEXT | Actual rejection; null if approved. |
| `implemented_at` | TEXT | Actual release into production use; null if rejected. |
| `status` | TEXT | Current terminal decision state. |

Declared relationships:
- `model_id` → `product_catalog(model_id)`.

