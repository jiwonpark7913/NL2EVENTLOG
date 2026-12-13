# AutomotiveFlow — Data Dictionary

A fictional vehicle manufacturer uses several operational systems. This SQLite snapshot brings their records together. The bill of materials (BOM) covers selected components. Codes follow local business conventions.

Dates and times are stored as UTC text in YYYY-MM-DD HH:MM:SS format. The simulation has one-minute resolution. Equal timestamps do not establish an order. A time can be empty (NULL) when it is inapplicable or the corresponding step has yet to be recorded by the cutoff.

Internal identifiers are synthetic. Business document numbers are separate where applicable. A position number may be unique only within its parent document. The columns in each composite key or reference form a single unit. See schema.sql for the database constraints.

The snapshot closes on 2025-06-02 at 18:45:00 UTC. Plans, forecasts and commitments may refer to later dates. Sales, purchasing, manufacturing, inspection and delivery records include work in progress. The data covers cancellations, resubmitted requisitions and job reassignments. It excludes commercial reassignment of vehicles, material lot tracking and multiple final inspection lots per vehicle.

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
Primary identity: `report_id`. Rows: 3,892.

| Column | SQLite type | Business meaning |
|---|---|---|
| `report_id` | TEXT | Internal report identity; equal to the unit or batch confirmation identifier. |
| `report_scope` | TEXT | Reporting scope; UNIT refers to one individual job, BATCH to a routing operation. |
| `confirmation_id` | TEXT | Individual confirmation identity; present only for unit reports. |
| `batch_confirmation_id` | TEXT | Batch confirmation identity; present only for batch reports. |
| `run_id` | TEXT | Individual job; present only for unit reports. |
| `prod_id` | TEXT | Production order for batch report; null for unit reports. |
| `operation_no` | INTEGER | Routing operation for batch report; null for unit reports. |
| `confirmation_type` | TEXT | U denotes an individual job report. P denotes a partial batch report with more output expected. F denotes the final report for the operation. |
| `good_qty` | INTEGER | Additional output covered by this report. An individual job report accounts for one unit. |
| `reported_at` | TEXT | When the production report was submitted; the submission and the completion of the work are separate milestones. |
| `posted_at` | TEXT | Timestamp of successful posting of the production report in the system. |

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
| `created_at` | TEXT | Creation date and time of the revision record. |
| `released_at` | TEXT | Release time of the revised specification. |
| `valid_from` | TEXT | First instant at which the revision applies to production, inclusive. |
| `valid_to` | TEXT | End of the revision's applicability, exclusive. An open-ended revision has no end date. |

Declared relationships:
- `change_id` → `engineering_change(change_id)`.
- `model_id` → `product_catalog(model_id)`.

## `bom_component` — PLM
One monitored component requirement in a specific model revision; not a complete vehicle BOM.
Primary identity: `revision_id`, `position_no`. Rows: 150.

| Column | SQLite type | Business meaning |
|---|---|---|
| `revision_id` | TEXT | Parent product specification revision. |
| `position_no` | INTEGER | Component position within the revision. |
| `material_id` | TEXT | Required component. |
| `units_per_vehicle` | INTEGER | Pieces required for each vehicle. |

Declared relationships:
- `revision_id` → `bom_revision(revision_id)`.
- `material_id` → `product_catalog(material_id)`.

## `approved_substitute` — PLM
One approved interchangeable component specification for a monitored BOM requirement.
Primary identity: `revision_id`, `required_material_id`, `substitute_material_id`. Rows: 48.

| Column | SQLite type | Business meaning |
|---|---|---|
| `revision_id` | TEXT | Product specification permitting the substitution. |
| `required_material_id` | TEXT | BOM component being replaced. |
| `substitute_material_id` | TEXT | Interchangeable component permitted at the same unit quantity. |
| `approved_at` | TEXT | Engineering approval time for this component substitution rule. |

Declared relationships:
- `revision_id, required_material_id` → `bom_component(revision_id, material_id)`.
- `substitute_material_id` → `product_catalog(material_id)`.

## `sales_order` — ERP
A commercial order managed by a dealer. An order may contain several lines.
Primary identity: `so_id`. Rows: 308.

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
Primary identity: `so_id`, `line_no`. Rows: 439.

| Column | SQLite type | Business meaning |
|---|---|---|
| `so_id` | TEXT | Parent sales document. |
| `line_no` | INTEGER | Position within the sales document. |
| `model_id` | TEXT | Requested model. |
| `color` | TEXT | Requested exterior color. |
| `original_qty` | INTEGER | Initially requested count of vehicles. |
| `final_qty` | INTEGER | Current ordered quantity after amendments; zero for cancelled lines. |
| `entered_at` | TEXT | Time of entry of the line on the sales order. |
| `accepted_at` | TEXT | When this sales line was accepted into demand planning; cancelled lines have no acceptance time. |
| `cancelled_at` | TEXT | Cancellation time for the line, if cancelled. |
| `requested_delivery_at` | TEXT | Delivery date and time requested for this line. |

Declared relationships:
- `model_id` → `product_catalog(model_id)`.
- `so_id` → `sales_order(so_id)`.

## `production_plan` — ERP
One model-specific site production planning batch covering multiple production orders.
Primary identity: `plan_id`. Rows: 78.

| Column | SQLite type | Business meaning |
|---|---|---|
| `plan_id` | TEXT | Internal production-plan identifier. |
| `plan_no` | TEXT | Business plan reference. |
| `plant_id` | TEXT | Site scheduled to manufacture the batch. |
| `model_id` | TEXT | Planned vehicle model. |
| `created_at` | TEXT | Creation time of the production plan. |
| `released_at` | TEXT | When the production plan was released to manufacturing planning. |
| `planned_start_at` | TEXT | Scheduled start of the batch under the current plan. |
| `planned_finish_at` | TEXT | Scheduled completion of the batch under the current plan. |
| `planned_qty` | INTEGER | Total planned number of vehicles. |

Declared relationships:
- `plant_id` → `operating_location(plant_id)`.
- `model_id` → `product_catalog(model_id)`.

## `production_order` — ERP
One execution order for a batch of vehicles sharing a model, plant and monitored BOM revision.
Primary identity: `prod_id`. Rows: 152.

| Column | SQLite type | Business meaning |
|---|---|---|
| `prod_id` | TEXT | Internal production-order identifier. |
| `order_no` | TEXT | Business manufacturing order number. |
| `plan_id` | TEXT | Parent production plan. |
| `revision_id` | TEXT | Specification applicable when manufacture begins. |
| `quantity` | INTEGER | Ordered number of vehicles, not individual output. |
| `created_at` | TEXT | Creation time of the production order. |
| `released_at` | TEXT | Actual time of authorization to begin work on the order. |
| `planned_start_at` | TEXT | Scheduled start of the production order. |
| `expected_start_at` | TEXT | Latest forecast for the start of production. |
| `actual_start_at` | TEXT | Actual start time of the first operation on any vehicle in the batch. |
| `actual_finish_at` | TEXT | Actual completion time of the last manufacturing operation in the batch, distinct from quality release. |
| `closed_at` | TEXT | When the order was administratively closed following manufacturing and final quality clearance. |

Declared relationships:
- `revision_id` → `bom_revision(revision_id)`.
- `plan_id` → `production_plan(plan_id)`.

## `production_operation` — MES
One planned routing operation within a production order, shared by the vehicles in that order.
Primary identity: `prod_id`, `operation_no`. Rows: 608.

| Column | SQLite type | Business meaning |
|---|---|---|
| `prod_id` | TEXT | Parent manufacturing order. |
| `operation_no` | INTEGER | Operation sequence within order routing. |
| `wc_id` | TEXT | Responsible work center. |
| `operation_code` | TEXT | Manufacturing process area. |
| `instructed_at` | TEXT | Time the work instruction for this batch operation was issued. |
| `planned_start_at` | TEXT | Start assigned to the operation in the production schedule. |
| `planned_finish_at` | TEXT | Finish assigned to the operation in the production schedule. |

Declared relationships:
- `wc_id` → `operating_location(wc_id)`.
- `prod_id` → `production_order(prod_id)`.

## `vehicle` — MES
One physical vehicle manufactured in a specific production order.
Primary identity: `vehicle_id`. Rows: 729.

| Column | SQLite type | Business meaning |
|---|---|---|
| `vehicle_id` | TEXT | Internal vehicle identifier. |
| `vin` | TEXT | Synthetic 17-character VIN-like identifier; not a registered VIN. |
| `prod_id` | TEXT | Order under which the vehicle is manufactured. |
| `color` | TEXT | Exterior color of the vehicle. |
| `registered_at` | TEXT | Assignment of the vehicle's internal identifier before work begins. |
| `completed_at` | TEXT | When the final manufacturing operation on this individual vehicle was completed. |

Declared relationships:
- `prod_id` → `production_order(prod_id)`.

## `vehicle_allocation` — ERP
One vehicle assignment record to a sales line. This snapshot records at most one vehicle-to-sales assignment; historical commercial reassignment is not modeled.
Primary identity: `allocation_id`. Rows: 729.

| Column | SQLite type | Business meaning |
|---|---|---|
| `allocation_id` | TEXT | Internal assignment identifier. |
| `vehicle_id` | TEXT | Individual assigned vehicle. |
| `so_id` | TEXT | Sales document receiving the vehicle. |
| `line_no` | INTEGER | Receiving sales line. |
| `allocated_at` | TEXT | Allocation of the vehicle to the sales line. |
| `confirmed_at` | TEXT | Timestamp at which the vehicle's allocation to the sales line was confirmed. |

Declared relationships:
- `so_id, line_no` → `sales_item(so_id, line_no)`.
- `vehicle_id` → `vehicle(vehicle_id)`.

## `vehicle_operation` — MES
A single run of a routing operation on one vehicle.
Primary identity: `run_id`. Rows: 2,800.

| Column | SQLite type | Business meaning |
|---|---|---|
| `run_id` | TEXT | Internal execution identifier. |
| `vehicle_id` | TEXT | Vehicle undergoing work. |
| `prod_id` | TEXT | Manufacturing order owning the routing operation. |
| `operation_no` | INTEGER | Specific operation within that order. |
| `started_at` | TEXT | Actual start of work on this vehicle at the assigned operation. |
| `finished_at` | TEXT | Actual end of work on this vehicle at the assigned operation. |
| `recorded_at` | TEXT | Time the manufacturing execution system received the work record. Receipt may lag behind the work. |

Declared relationships:
- `prod_id, operation_no` → `production_operation(prod_id, operation_no)`.
- `vehicle_id` → `vehicle(vehicle_id)`.

## `operation_interrupt` — MES
One interruption interval within an individual job; a job may stop more than once.
Primary identity: `interrupt_id`. Rows: 373.

| Column | SQLite type | Business meaning |
|---|---|---|
| `interrupt_id` | TEXT | Internal interruption identifier. |
| `run_id` | TEXT | Affected individual job. |
| `paused_at` | TEXT | Actual onset of the work interruption. |
| `resumed_at` | TEXT | Actual time work restarted after the interruption. |
| `reason` | TEXT | Downtime cause: EQUIPMENT or MATERIAL. |

Declared relationships:
- `run_id` → `vehicle_operation(run_id)`.

## `material_reservation` — WMS
One reserved monitored component requirement for a production order.
Primary identity: `reservation_id`. Rows: 475.

| Column | SQLite type | Business meaning |
|---|---|---|
| `reservation_id` | TEXT | Internal material reservation identifier. |
| `prod_id` | TEXT | Manufacturing order consuming material. |
| `material_id` | TEXT | BOM component requirement before substitution. |
| `supply_material_id` | TEXT | Component selected for purchasing and issue. It matches the required material unless a substitute is authorized. |
| `substitution_authorized_at` | TEXT | When the use of an approved interchangeable component was authorized for this reservation. Empty when the original component is supplied. |
| `quantity` | INTEGER | Reserved pieces for the entire order. |
| `reserved_at` | TEXT | Creation time of the material reservation. |
| `allocated_at` | TEXT | Time at which stock was allocated to the entire reservation, after receipt of all quantities purchased for it. |
| `fulfilled_at` | TEXT | The point in time when net material issued to production reached the full reserved quantity. |

Declared relationships:
- `material_id` → `product_catalog(material_id)`.
- `supply_material_id` → `product_catalog(material_id)`.
- `prod_id` → `production_order(prod_id)`.

## `purchase_request` — SCM
A request to procure part or all of a material reservation. Several requests can cover one reservation, and one request may span several purchase lines.
Primary identity: `pr_id`. Rows: 579.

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
Primary identity: `po_id`. Rows: 404.

| Column | SQLite type | Business meaning |
|---|---|---|
| `po_id` | TEXT | Internal purchasing document identifier. |
| `order_no` | TEXT | Business purchase order number. |
| `supplier_id` | TEXT | Contracted supplier. |
| `issued_at` | TEXT | Time the purchase order was sent to the supplier. |
| `acknowledged_at` | TEXT | When the supplier acknowledged the purchase order. |
| `closed_at` | TEXT | Timestamp of administrative closure of the purchase order after all scheduled receipts. |

Declared relationships:
- `supplier_id` → `business_partner(supplier_id)`.

## `purchase_item` — SCM
One material line on a purchase document for a quantity of an approved requisition. Several supplier lines may fulfill one requisition.
Primary identity: `po_id`, `line_no`. Rows: 676.

| Column | SQLite type | Business meaning |
|---|---|---|
| `po_id` | TEXT | Parent purchasing document. |
| `line_no` | INTEGER | Position within purchase order. |
| `pr_id` | TEXT | Originating requisition; multiple purchase lines can serve the same requisition. |
| `material_id` | TEXT | Ordered material. |
| `ordered_qty` | INTEGER | Ordered pieces. |
| `entered_at` | TEXT | Creation time of the line on the purchase order. |
| `confirmed_at` | TEXT | Time at which the supplier confirmed this purchasing line. |

Declared relationships:
- `material_id` → `product_catalog(material_id)`.
- `po_id` → `purchase_order(po_id)`.
- `pr_id` → `purchase_request(pr_id)`.

## `purchase_schedule` — SCM
One scheduled delivery quantity and date for a purchase line; a line can have multiple schedules.
Primary identity: `po_id`, `line_no`, `schedule_no`. Rows: 845.

| Column | SQLite type | Business meaning |
|---|---|---|
| `po_id` | TEXT | Parent purchase document. |
| `line_no` | INTEGER | Parent purchasing line. |
| `schedule_no` | INTEGER | Schedule sequence within line. |
| `quantity` | INTEGER | Pieces assigned to this delivery schedule. |
| `agreed_at` | TEXT | Actual time of agreement on the delivery commitment. |
| `promised_at` | TEXT | Delivery date and time promised by the supplier. |
| `expected_at` | TEXT | Most recent estimate of arrival. |

Declared relationships:
- `po_id, line_no` → `purchase_item(po_id, line_no)`.

## `supplier_shipment` — SCM
One inbound dispatch by one supplier to a receiving plant; may consolidate several scheduled lines.
Primary identity: `inbound_id`. Rows: 737.

| Column | SQLite type | Business meaning |
|---|---|---|
| `inbound_id` | TEXT | Internal inbound shipment identifier. |
| `shipment_no` | TEXT | Business supplier dispatch reference. |
| `supplier_id` | TEXT | Dispatching supplier. |
| `plant_id` | TEXT | Receiving manufacturing site. |
| `packed_at` | TEXT | Completion of shipment preparation at the supplier. |
| `departed_at` | TEXT | Actual departure time from the supplier's premises. |
| `arrived_at` | TEXT | Actual arrival time at the receiving site's gate. |

Declared relationships:
- `supplier_id` → `business_partner(supplier_id)`.
- `plant_id` → `operating_location(plant_id)`.

## `supplier_shipment_item` — SCM
One quantity of a delivery schedule assigned to an inbound shipment.
Primary identity: `inbound_line_id`. Rows: 903.

| Column | SQLite type | Business meaning |
|---|---|---|
| `inbound_line_id` | TEXT | Internal shipment-line identifier. |
| `inbound_id` | TEXT | Physical inbound shipment. |
| `po_id` | TEXT | Purchase document being delivered. |
| `line_no` | INTEGER | Purchase line being delivered. |
| `schedule_no` | INTEGER | Delivery schedule being fulfilled. |
| `quantity` | INTEGER | Pieces on the shipment line. |
| `packed_at` | TEXT | Packing time for the contents of this shipment line. |
| `loaded_at` | TEXT | Loading time for this line at the supplier. |

Declared relationships:
- `po_id, line_no, schedule_no` → `purchase_schedule(po_id, line_no, schedule_no)`.
- `inbound_id` → `supplier_shipment(inbound_id)`.

## `receipt` — WMS
A receiving record for one inbound shipment line. An inbound line has at most one such record. A purchase line can have several receipts.
Primary identity: `receipt_id`. Rows: 896.

| Column | SQLite type | Business meaning |
|---|---|---|
| `receipt_id` | TEXT | Internal receiving transaction identifier. |
| `inbound_line_id` | TEXT | Inbound line physically received. |
| `dock_id` | TEXT | Destination receiving dock. |
| `received_qty` | INTEGER | Pieces physically received and accepted. |
| `unloaded_at` | TEXT | Actual completion time of unloading for this inbound line. |
| `counted_at` | TEXT | Verification of the received quantity. |
| `posted_at` | TEXT | Actual posting time of the goods receipt to inventory. |
| `received_message_at` | TEXT | Time the upstream message reached the inventory interface, which is a separate step from unloading the goods. |

Declared relationships:
- `dock_id` → `operating_location(warehouse_id)`.
- `inbound_line_id` → `supplier_shipment_item(inbound_line_id)`.

## `material_movement` — WMS
One physical inventory transfer or issue/return for a received lot and reservation.
Primary identity: `movement_id`. Rows: 2,842.

| Column | SQLite type | Business meaning |
|---|---|---|
| `movement_id` | TEXT | Internal movement transaction identifier. |
| `receipt_id` | TEXT | Originating received lot from which pieces are drawn. |
| `reservation_id` | TEXT | Manufacturing requirement served by the movement. |
| `material_id` | TEXT | Moved component. |
| `from_location_id` | TEXT | Source warehouse location; null for return from production. |
| `to_location_id` | TEXT | Destination warehouse location; null for issue into production. |
| `movement_type` | INTEGER | Local inventory codes are 311 (putaway from receiving to storage), 901 (replenishment from storage to the line), 261 (issue to production) and 262 (return to line-side stock). Code 901 is specific to this manufacturer. |
| `quantity` | INTEGER | Absolute pieces moved; direction follows category. |
| `moved_at` | TEXT | Actual time of physical movement of the material. |
| `posted_at` | TEXT | When the inventory transaction was posted to the system; the physical transfer may have taken place earlier. |

Declared relationships:
- `reservation_id` → `material_reservation(reservation_id)`.
- `from_location_id` → `operating_location(warehouse_id)`.
- `to_location_id` → `operating_location(warehouse_id)`.
- `material_id` → `product_catalog(material_id)`.
- `receipt_id` → `receipt(receipt_id)`.

## `inspection_lot` — QMS
A final inspection lot for one vehicle. A vehicle has at most one final lot, which may include repeated checks.
Primary identity: `lot_id`. Rows: 698.

| Column | SQLite type | Business meaning |
|---|---|---|
| `lot_id` | TEXT | Internal inspection lot identifier. |
| `lot_no` | TEXT | Business quality lot number. |
| `vehicle_id` | TEXT | Vehicle subject to final quality inspection. |

Declared relationships:
- `vehicle_id` → `vehicle(vehicle_id)`.

## `inspection_result` — QMS
One result for a specific check attempt within an inspection lot.
Primary identity: `result_id`. Rows: 1,607.

| Column | SQLite type | Business meaning |
|---|---|---|
| `result_id` | TEXT | Internal check result identifier. |
| `lot_id` | TEXT | Inspection lot being tested. |
| `test_code` | TEXT | Check performed. |
| `attempt_no` | INTEGER | Attempt sequence for this check; 1 denotes first inspection. |
| `rework_id` | TEXT | Rework whose outcome is being retested; null for the initial check. |
| `result_class` | TEXT | I-A and I-R indicate acceptance and rejection on the initial check. R-A and R-R indicate acceptance and rejection on a repeat check. |
| `tested_at` | TEXT | Time at which the outcome of this inspection check was determined. |
| `recorded_at` | TEXT | When the inspection system entered the check result into its records. |

Declared relationships:
- `lot_id` → `inspection_lot(lot_id)`.
- `rework_id` → `rework_order(rework_id)`.

## `rework_order` — QMS
A corrective work order raised in response to a failed check.
Primary identity: `rework_id`. Rows: 177.

| Column | SQLite type | Business meaning |
|---|---|---|
| `rework_id` | TEXT | Internal rework identifier. |
| `rework_no` | TEXT | Business corrective work reference. |
| `failed_result_id` | TEXT | Original failed check that prompted corrective work. |
| `requested_at` | TEXT | Submission of the request for corrective work. |
| `authorized_at` | TEXT | Authorization of the corrective work. |
| `closed_at` | TEXT | Timestamp of closure of the corrective-work order following a successful retest. |

Declared relationships:
- `failed_result_id` → `inspection_result(result_id)`.

## `rework_execution` — MES
A single attempt to carry out an authorized rework order. A failed retest can lead to another attempt.
Primary identity: `rework_run_id`. Rows: 215.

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
Primary identity: `outbound_id`. Rows: 298.

| Column | SQLite type | Business meaning |
|---|---|---|
| `outbound_id` | TEXT | Internal outbound shipment identifier. |
| `shipment_no` | TEXT | Business transport document reference. |
| `plant_id` | TEXT | Origin manufacturing site. |
| `dealer_id` | TEXT | Destination dealership. |
| `created_at` | TEXT | Creation of the outbound shipment document. |
| `carrier_assigned_at` | TEXT | Assignment of a carrier to the consignment. |
| `planned_departure_at` | TEXT | Departure shown on the transport schedule. |
| `departed_at` | TEXT | When the loaded consignment left the plant. |
| `arrived_at` | TEXT | Timestamp of the consignment's arrival at the dealership. |
| `closed_at` | TEXT | Closure of the transport document after unloading. |

Declared relationships:
- `dealer_id` → `business_partner(dealer_id)`.
- `plant_id` → `operating_location(plant_id)`.

## `shipment_vehicle` — Logistics
Assignment of one vehicle to an outbound shipment.
Primary identity: `shipment_vehicle_id`. Rows: 695.

| Column | SQLite type | Business meaning |
|---|---|---|
| `shipment_vehicle_id` | TEXT | Internal transport assignment identifier. |
| `outbound_id` | TEXT | Physical transport consignment. |
| `vehicle_id` | TEXT | Individual transported vehicle. |
| `assigned_at` | TEXT | Time the vehicle was assigned to this shipment. |
| `loaded_at` | TEXT | Actual loading time of this vehicle onto the transport. |
| `unloaded_at` | TEXT | Actual unloading time of this vehicle at the dealership. |

Declared relationships:
- `outbound_id` → `outbound_shipment(outbound_id)`.
- `vehicle_id` → `vehicle(vehicle_id)`.

## `delivery_document` — Logistics
One commercial delivery document for a sales order carried on a particular outbound consignment; its items are individual vehicle deliveries.
Primary identity: `delivery_doc_id`. Rows: 301.

| Column | SQLite type | Business meaning |
|---|---|---|
| `delivery_doc_id` | TEXT | Internal delivery document identity. |
| `so_id` | TEXT | Sales order fulfilled by this document. |
| `outbound_id` | TEXT | Transport consignment carrying the document items. |
| `issued_at` | TEXT | Issue of the commercial delivery document before departure. |
| `accepted_at` | TEXT | When the dealer acknowledged receipt of all items on this commercial delivery document. |

Declared relationships:
- `outbound_id` → `outbound_shipment(outbound_id)`.
- `so_id` → `sales_order(so_id)`.

## `delivery` — Logistics
A commercial delivery line for a vehicle on an outbound shipment. A transport assignment has at most one such line. The dealer accepts the vehicle separately from the handover to the customer.
Primary identity: `delivery_id`. Rows: 694.

| Column | SQLite type | Business meaning |
|---|---|---|
| `delivery_id` | TEXT | Internal delivery item identifier. |
| `delivery_doc_id` | TEXT | Commercial delivery document owning this item. |
| `shipment_vehicle_id` | TEXT | Vehicle transport assignment leading to delivery. |
| `dealer_accepted_at` | TEXT | Dealer acceptance of the unloaded vehicle. |
| `prepared_at` | TEXT | Completion of preparation for customer delivery. |
| `customer_handover_at` | TEXT | Actual time of handover of the vehicle to the purchasing customer. |
| `recorded_at` | TEXT | Timestamp of the handover entry in the delivery system; this entry may follow the handover itself. |

Declared relationships:
- `delivery_doc_id` → `delivery_document(delivery_doc_id)`.
- `shipment_vehicle_id` → `shipment_vehicle(shipment_vehicle_id)`.

## `job_dispatch` — MES
A job assignment to a team at the work center. Reassigning the job before work begins creates a separate entry.
Primary identity: `run_id`, `dispatch_no`. Rows: 2,997.

| Column | SQLite type | Business meaning |
|---|---|---|
| `run_id` | TEXT | Individual manufacturing job being dispatched. |
| `dispatch_no` | INTEGER | Dispatch sequence within the job. |
| `team_code` | TEXT | Team identifier within the work center. Several teams may share a work center. |
| `assigned_at` | TEXT | Dispatch time of the job to this team. |

Declared relationships:
- `run_id` → `vehicle_operation(run_id)`.

## `sales_order_status` — ERP
A status entry in the sales order journal. A code can recur at different positions in the journal.
Primary identity: `so_id`, `entry_no`. Rows: 905.

| Column | SQLite type | Business meaning |
|---|---|---|
| `so_id` | TEXT | Sales order to which the entry belongs. |
| `entry_no` | INTEGER | Position within the order journal. The numbering can differ from the order of the changes. |
| `status` | TEXT | OPEN denotes order opening on receipt of demand, CNF commercial confirmation, CANCEL cancellation of all lines and CLSD administrative closure. |
| `occurred_at` | TEXT | Actual business time at which the sales order changed status. |

Declared relationships:
- `so_id` → `sales_order(so_id)`.

## `purchase_request_status` — SCM
A status entry for one purchase request. The same request can be resubmitted following rejection.
Primary identity: `pr_id`, `entry_no`. Rows: 1,824.

| Column | SQLite type | Business meaning |
|---|---|---|
| `pr_id` | TEXT | Purchase request to which the entry belongs. |
| `entry_no` | INTEGER | Journal position within the request. The sequence can differ from the timing of the status changes. |
| `status` | TEXT | SUB denotes submission, APV approval, REJ return without approval and CONV conversion to a purchasing commitment. |
| `occurred_at` | TEXT | Actual business time at which the requisition changed status. |

Declared relationships:
- `pr_id` → `purchase_request(pr_id)`.

## `inspection_lot_status` — QMS
An entry in the status history of a final inspection lot. A status can occur more than once.
Primary identity: `lot_id`, `entry_no`. Rows: 2,787.

| Column | SQLite type | Business meaning |
|---|---|---|
| `lot_id` | TEXT | Inspection lot covered by the entry. |
| `entry_no` | INTEGER | Position in the lot journal. This number does not guarantee chronological order. |
| `status` | TEXT | OPEN means the lot was opened, INSP that inspection began, ACC that the lot was accepted and REL that quality control released the vehicle for shipping. |
| `occurred_at` | TEXT | Actual time the inspection lot entered this status. |

Declared relationships:
- `lot_id` → `inspection_lot(lot_id)`.

## `rework_job_history` — MES
A journal entry for one attempt at corrective work. Separate entries may carry the same job code.
Primary identity: `rework_run_id`, `entry_no`. Rows: 645.

| Column | SQLite type | Business meaning |
|---|---|---|
| `rework_run_id` | TEXT | Rework attempt to which this entry belongs. |
| `entry_no` | INTEGER | Position within the rework journal. Journal numbering need not follow the timing of the work. |
| `job_code` | TEXT | ST denotes the start of corrective work, CO its completion and RP submission of the work report. |
| `occurred_at` | TEXT | Actual time the work or reporting action took place. |

Declared relationships:
- `rework_run_id` → `rework_execution(rework_run_id)`.

## `sales_amendment` — ERP
One quantity amendment to a sales line before acceptance; multiple amendments may occur.
Primary identity: `amendment_id`. Rows: 121.

| Column | SQLite type | Business meaning |
|---|---|---|
| `amendment_id` | TEXT | Internal amendment identifier. |
| `so_id` | TEXT | Sales document containing the amended line. |
| `line_no` | INTEGER | Amended line position. |
| `changed_at` | TEXT | Acceptance time of the change to the sales line. |
| `previous_qty` | INTEGER | Quantity before amendment. |
| `new_qty` | INTEGER | Quantity after amendment; zero for cancellation. |
| `reason` | TEXT | Demand adjustment or cancellation reason. Local values: CANCELLED, QUANTITY_CHANGE. |

Declared relationships:
- `so_id, line_no` → `sales_item(so_id, line_no)`.

## `plan_revision` — ERP
One recorded schedule amendment for a production plan.
Primary identity: `plan_revision_id`. Rows: 17.

| Column | SQLite type | Business meaning |
|---|---|---|
| `plan_revision_id` | TEXT | Internal planning amendment identifier. |
| `plan_id` | TEXT | Plan being amended. |
| `revised_at` | TEXT | Decision time for the schedule change. |
| `old_start_at` | TEXT | Start scheduled before the change. |
| `new_start_at` | TEXT | Start scheduled under the revised plan. |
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
| `requested_at` | TEXT | Submission time of the proposed engineering change. |
| `reviewed_at` | TEXT | Completion of the technical review. |
| `approved_at` | TEXT | Approval time of the proposal. Empty for a rejected change. |
| `rejected_at` | TEXT | Rejection of the proposal, if applicable. |
| `implemented_at` | TEXT | Time the approved engineering change entered production use. Empty for a rejected change. |
| `status` | TEXT | Current terminal decision state. |

Declared relationships:
- `model_id` → `product_catalog(model_id)`.
