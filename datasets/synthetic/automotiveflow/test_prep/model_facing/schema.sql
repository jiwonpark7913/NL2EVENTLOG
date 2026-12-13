PRAGMA foreign_keys=ON;

CREATE TABLE business_partner(
  catalog_id TEXT NOT NULL PRIMARY KEY,
  record_type TEXT NOT NULL CHECK(record_type IN ('DEALER','CUSTOMER','SUPPLIER')),
  dealer_id TEXT UNIQUE,
  dealer_code TEXT UNIQUE,
  region TEXT,
  customer_id TEXT UNIQUE,
  account_no TEXT UNIQUE,
  segment TEXT,
  supplier_id TEXT UNIQUE,
  supplier_code TEXT UNIQUE,
  CHECK(record_type<>'DEALER' OR (dealer_id IS NOT NULL AND dealer_id=catalog_id AND customer_id IS NULL AND supplier_id IS NULL AND dealer_code IS NOT NULL AND region IS NOT NULL)), CHECK(record_type<>'CUSTOMER' OR (customer_id IS NOT NULL AND customer_id=catalog_id AND dealer_id IS NULL AND supplier_id IS NULL AND account_no IS NOT NULL AND segment IS NOT NULL)), CHECK(record_type<>'SUPPLIER' OR (supplier_id IS NOT NULL AND supplier_id=catalog_id AND dealer_id IS NULL AND customer_id IS NULL AND supplier_code IS NOT NULL AND region IS NOT NULL)), CHECK(record_type<>'DEALER' OR (account_no IS NULL AND customer_id IS NULL AND segment IS NULL AND supplier_code IS NULL AND supplier_id IS NULL)), CHECK(record_type<>'CUSTOMER' OR (dealer_code IS NULL AND dealer_id IS NULL AND region IS NULL AND supplier_code IS NULL AND supplier_id IS NULL)), CHECK(record_type<>'SUPPLIER' OR (account_no IS NULL AND customer_id IS NULL AND dealer_code IS NULL AND dealer_id IS NULL AND segment IS NULL))
);

CREATE TABLE operating_location(
  catalog_id TEXT NOT NULL PRIMARY KEY,
  record_type TEXT NOT NULL CHECK(record_type IN ('PLANT','WORK_CENTER','WAREHOUSE')),
  plant_id TEXT UNIQUE,
  plant_code TEXT UNIQUE,
  region TEXT,
  wc_id TEXT UNIQUE,
  center_code TEXT,
  process_area TEXT,
  warehouse_id TEXT UNIQUE,
  location_code TEXT,
  location_type TEXT CHECK(location_type IN ('DOCK','STORAGE','LINE')),
  parent_plant_id TEXT REFERENCES operating_location(plant_id),
  UNIQUE(parent_plant_id,center_code), UNIQUE(parent_plant_id,location_code), CHECK(record_type<>'PLANT' OR (plant_id IS NOT NULL AND plant_id=catalog_id AND wc_id IS NULL AND warehouse_id IS NULL AND plant_code IS NOT NULL AND region IS NOT NULL)), CHECK(record_type<>'WORK_CENTER' OR (wc_id IS NOT NULL AND wc_id=catalog_id AND plant_id IS NULL AND warehouse_id IS NULL AND parent_plant_id IS NOT NULL AND center_code IS NOT NULL AND process_area IS NOT NULL)), CHECK(record_type<>'WAREHOUSE' OR (warehouse_id IS NOT NULL AND warehouse_id=catalog_id AND plant_id IS NULL AND wc_id IS NULL AND parent_plant_id IS NOT NULL AND location_code IS NOT NULL AND location_type IS NOT NULL)), CHECK(record_type<>'PLANT' OR (center_code IS NULL AND location_code IS NULL AND location_type IS NULL AND parent_plant_id IS NULL AND process_area IS NULL AND warehouse_id IS NULL AND wc_id IS NULL)), CHECK(record_type<>'WORK_CENTER' OR (location_code IS NULL AND location_type IS NULL AND plant_code IS NULL AND plant_id IS NULL AND region IS NULL AND warehouse_id IS NULL)), CHECK(record_type<>'WAREHOUSE' OR (center_code IS NULL AND plant_code IS NULL AND plant_id IS NULL AND process_area IS NULL AND region IS NULL AND wc_id IS NULL))
);

CREATE TABLE product_catalog(
  catalog_id TEXT NOT NULL PRIMARY KEY,
  record_type TEXT NOT NULL CHECK(record_type IN ('MATERIAL','VEHICLE_MODEL')),
  material_id TEXT UNIQUE,
  part_no TEXT UNIQUE,
  description TEXT,
  uom TEXT CHECK(uom='EA'),
  model_id TEXT UNIQUE,
  model_code TEXT UNIQUE,
  powertrain TEXT,
  CHECK(record_type<>'MATERIAL' OR (material_id IS NOT NULL AND material_id=catalog_id AND model_id IS NULL AND part_no IS NOT NULL AND description IS NOT NULL AND uom IS NOT NULL)), CHECK(record_type<>'VEHICLE_MODEL' OR (model_id IS NOT NULL AND model_id=catalog_id AND material_id IS NULL AND model_code IS NOT NULL AND powertrain IS NOT NULL)), CHECK(record_type<>'MATERIAL' OR (model_code IS NULL AND model_id IS NULL AND powertrain IS NULL)), CHECK(record_type<>'VEHICLE_MODEL' OR (description IS NULL AND material_id IS NULL AND part_no IS NULL AND uom IS NULL))
);

CREATE TABLE production_confirmation(
  report_id TEXT NOT NULL PRIMARY KEY,
  report_scope TEXT NOT NULL CHECK(report_scope IN ('UNIT','BATCH')),
  confirmation_id TEXT UNIQUE,
  batch_confirmation_id TEXT UNIQUE,
  run_id TEXT UNIQUE REFERENCES vehicle_operation(run_id),
  prod_id TEXT,
  operation_no INTEGER,
  confirmation_type TEXT NOT NULL CHECK(confirmation_type IN ('U','P','F')),
  good_qty INTEGER NOT NULL CHECK(good_qty>0),
  reported_at TEXT NOT NULL,
  posted_at TEXT,
  FOREIGN KEY(prod_id,operation_no) REFERENCES production_operation(prod_id,operation_no), CHECK((report_scope='UNIT' AND confirmation_id IS NOT NULL AND confirmation_id=report_id AND batch_confirmation_id IS NULL AND run_id IS NOT NULL AND prod_id IS NULL AND operation_no IS NULL AND confirmation_type='U' AND good_qty=1) OR (report_scope='BATCH' AND batch_confirmation_id IS NOT NULL AND batch_confirmation_id=report_id AND confirmation_id IS NULL AND run_id IS NULL AND prod_id IS NOT NULL AND operation_no IS NOT NULL AND confirmation_type IN ('P','F')))
);

CREATE TABLE bom_revision(
  revision_id TEXT NOT NULL PRIMARY KEY,
  model_id TEXT NOT NULL REFERENCES product_catalog(model_id),
  revision_code TEXT NOT NULL,
  change_id TEXT UNIQUE REFERENCES engineering_change(change_id),
  created_at TEXT NOT NULL,
  released_at TEXT NOT NULL,
  valid_from TEXT NOT NULL,
  valid_to TEXT,
  UNIQUE(model_id,revision_code), CHECK(valid_to IS NULL OR valid_from < valid_to)
);

CREATE TABLE bom_component(
  revision_id TEXT NOT NULL REFERENCES bom_revision(revision_id),
  position_no INTEGER NOT NULL,
  material_id TEXT NOT NULL REFERENCES product_catalog(material_id),
  units_per_vehicle INTEGER NOT NULL CHECK(units_per_vehicle>0),
  PRIMARY KEY(revision_id,position_no), UNIQUE(revision_id,material_id)
);

CREATE TABLE approved_substitute(
  revision_id TEXT NOT NULL,
  required_material_id TEXT NOT NULL,
  substitute_material_id TEXT NOT NULL REFERENCES product_catalog(material_id),
  approved_at TEXT NOT NULL,
  PRIMARY KEY(revision_id,required_material_id,substitute_material_id), FOREIGN KEY(revision_id,required_material_id) REFERENCES bom_component(revision_id,material_id), CHECK(required_material_id<>substitute_material_id)
);

CREATE TABLE sales_order(
  so_id TEXT NOT NULL PRIMARY KEY,
  order_no TEXT NOT NULL UNIQUE,
  dealer_id TEXT NOT NULL REFERENCES business_partner(dealer_id),
  customer_id TEXT NOT NULL REFERENCES business_partner(customer_id)
);

CREATE TABLE sales_item(
  so_id TEXT NOT NULL REFERENCES sales_order(so_id),
  line_no INTEGER NOT NULL,
  model_id TEXT NOT NULL REFERENCES product_catalog(model_id),
  color TEXT NOT NULL,
  original_qty INTEGER NOT NULL CHECK(original_qty>0),
  final_qty INTEGER NOT NULL CHECK(final_qty>=0),
  entered_at TEXT NOT NULL,
  accepted_at TEXT,
  cancelled_at TEXT,
  requested_delivery_at TEXT NOT NULL,
  PRIMARY KEY(so_id,line_no), CHECK((final_qty=0 AND cancelled_at IS NOT NULL AND accepted_at IS NULL) OR (final_qty>0 AND cancelled_at IS NULL))
);

CREATE TABLE production_plan(
  plan_id TEXT NOT NULL PRIMARY KEY,
  plan_no TEXT NOT NULL UNIQUE,
  plant_id TEXT NOT NULL REFERENCES operating_location(plant_id),
  model_id TEXT NOT NULL REFERENCES product_catalog(model_id),
  created_at TEXT NOT NULL,
  released_at TEXT,
  planned_start_at TEXT NOT NULL,
  planned_finish_at TEXT NOT NULL,
  planned_qty INTEGER NOT NULL CHECK(planned_qty>0)
);

CREATE TABLE production_order(
  prod_id TEXT NOT NULL PRIMARY KEY,
  order_no TEXT NOT NULL UNIQUE,
  plan_id TEXT NOT NULL REFERENCES production_plan(plan_id),
  revision_id TEXT NOT NULL REFERENCES bom_revision(revision_id),
  quantity INTEGER NOT NULL CHECK(quantity>0),
  created_at TEXT NOT NULL,
  released_at TEXT,
  planned_start_at TEXT NOT NULL,
  expected_start_at TEXT NOT NULL,
  actual_start_at TEXT,
  actual_finish_at TEXT,
  closed_at TEXT
);

CREATE TABLE production_operation(
  prod_id TEXT NOT NULL REFERENCES production_order(prod_id),
  operation_no INTEGER NOT NULL,
  wc_id TEXT NOT NULL REFERENCES operating_location(wc_id),
  operation_code TEXT NOT NULL CHECK(operation_code IN ('BODY','PAINT','ASSEMBLY','TEST')),
  instructed_at TEXT,
  planned_start_at TEXT NOT NULL,
  planned_finish_at TEXT NOT NULL,
  PRIMARY KEY(prod_id,operation_no)
);

CREATE TABLE vehicle(
  vehicle_id TEXT NOT NULL PRIMARY KEY,
  vin TEXT NOT NULL UNIQUE,
  prod_id TEXT NOT NULL REFERENCES production_order(prod_id),
  color TEXT NOT NULL,
  registered_at TEXT NOT NULL,
  completed_at TEXT
);

CREATE TABLE vehicle_allocation(
  allocation_id TEXT NOT NULL PRIMARY KEY,
  vehicle_id TEXT NOT NULL REFERENCES vehicle(vehicle_id),
  so_id TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  allocated_at TEXT NOT NULL,
  confirmed_at TEXT,
  FOREIGN KEY(so_id,line_no) REFERENCES sales_item(so_id,line_no)
);

CREATE TABLE vehicle_operation(
  run_id TEXT NOT NULL PRIMARY KEY,
  vehicle_id TEXT NOT NULL REFERENCES vehicle(vehicle_id),
  prod_id TEXT NOT NULL,
  operation_no INTEGER NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  recorded_at TEXT,
  FOREIGN KEY(prod_id,operation_no) REFERENCES production_operation(prod_id,operation_no), UNIQUE(vehicle_id,operation_no)
);

CREATE TABLE operation_interrupt(
  interrupt_id TEXT NOT NULL PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES vehicle_operation(run_id),
  paused_at TEXT NOT NULL,
  resumed_at TEXT,
  reason TEXT NOT NULL,
  CHECK(paused_at < resumed_at)
);

CREATE TABLE material_reservation(
  reservation_id TEXT NOT NULL PRIMARY KEY,
  prod_id TEXT NOT NULL REFERENCES production_order(prod_id),
  material_id TEXT NOT NULL REFERENCES product_catalog(material_id),
  supply_material_id TEXT NOT NULL REFERENCES product_catalog(material_id),
  substitution_authorized_at TEXT,
  quantity INTEGER NOT NULL CHECK(quantity>0),
  reserved_at TEXT NOT NULL,
  allocated_at TEXT,
  fulfilled_at TEXT,
  UNIQUE(prod_id,material_id), CHECK((material_id=supply_material_id AND substitution_authorized_at IS NULL) OR (material_id<>supply_material_id AND substitution_authorized_at IS NOT NULL))
);

CREATE TABLE purchase_request(
  pr_id TEXT NOT NULL PRIMARY KEY,
  request_no TEXT NOT NULL UNIQUE,
  reservation_id TEXT NOT NULL REFERENCES material_reservation(reservation_id),
  requested_qty INTEGER NOT NULL CHECK(requested_qty>0)
);

CREATE TABLE purchase_order(
  po_id TEXT NOT NULL PRIMARY KEY,
  order_no TEXT NOT NULL UNIQUE,
  supplier_id TEXT NOT NULL REFERENCES business_partner(supplier_id),
  issued_at TEXT,
  acknowledged_at TEXT,
  closed_at TEXT
);

CREATE TABLE purchase_item(
  po_id TEXT NOT NULL REFERENCES purchase_order(po_id),
  line_no INTEGER NOT NULL,
  pr_id TEXT NOT NULL REFERENCES purchase_request(pr_id),
  material_id TEXT NOT NULL REFERENCES product_catalog(material_id),
  ordered_qty INTEGER NOT NULL CHECK(ordered_qty>0),
  entered_at TEXT NOT NULL,
  confirmed_at TEXT,
  PRIMARY KEY(po_id,line_no)
);

CREATE TABLE purchase_schedule(
  po_id TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  schedule_no INTEGER NOT NULL,
  quantity INTEGER NOT NULL CHECK(quantity>0),
  agreed_at TEXT NOT NULL,
  promised_at TEXT NOT NULL,
  expected_at TEXT NOT NULL,
  PRIMARY KEY(po_id,line_no,schedule_no), FOREIGN KEY(po_id,line_no) REFERENCES purchase_item(po_id,line_no)
);

CREATE TABLE supplier_shipment(
  inbound_id TEXT NOT NULL PRIMARY KEY,
  shipment_no TEXT NOT NULL UNIQUE,
  supplier_id TEXT NOT NULL REFERENCES business_partner(supplier_id),
  plant_id TEXT NOT NULL REFERENCES operating_location(plant_id),
  packed_at TEXT,
  departed_at TEXT,
  arrived_at TEXT
);

CREATE TABLE supplier_shipment_item(
  inbound_line_id TEXT NOT NULL PRIMARY KEY,
  inbound_id TEXT NOT NULL REFERENCES supplier_shipment(inbound_id),
  po_id TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  schedule_no INTEGER NOT NULL,
  quantity INTEGER NOT NULL CHECK(quantity>0),
  packed_at TEXT NOT NULL,
  loaded_at TEXT,
  FOREIGN KEY(po_id,line_no,schedule_no) REFERENCES purchase_schedule(po_id,line_no,schedule_no), UNIQUE(inbound_id,po_id,line_no,schedule_no)
);

CREATE TABLE receipt(
  receipt_id TEXT NOT NULL PRIMARY KEY,
  inbound_line_id TEXT NOT NULL REFERENCES supplier_shipment_item(inbound_line_id),
  dock_id TEXT NOT NULL REFERENCES operating_location(warehouse_id),
  received_qty INTEGER NOT NULL CHECK(received_qty>0),
  unloaded_at TEXT NOT NULL,
  counted_at TEXT,
  posted_at TEXT,
  received_message_at TEXT
);

CREATE TABLE material_movement(
  movement_id TEXT NOT NULL PRIMARY KEY,
  receipt_id TEXT NOT NULL REFERENCES receipt(receipt_id),
  reservation_id TEXT NOT NULL REFERENCES material_reservation(reservation_id),
  material_id TEXT NOT NULL REFERENCES product_catalog(material_id),
  from_location_id TEXT REFERENCES operating_location(warehouse_id),
  to_location_id TEXT REFERENCES operating_location(warehouse_id),
  movement_type INTEGER NOT NULL CHECK(movement_type IN (311,901,261,262)),
  quantity INTEGER NOT NULL CHECK(quantity>0),
  moved_at TEXT NOT NULL,
  posted_at TEXT,
  CHECK((movement_type IN (311,901) AND from_location_id IS NOT NULL AND to_location_id IS NOT NULL AND from_location_id<>to_location_id) OR (movement_type=261 AND from_location_id IS NOT NULL AND to_location_id IS NULL) OR (movement_type=262 AND from_location_id IS NULL AND to_location_id IS NOT NULL))
);

CREATE TABLE inspection_lot(
  lot_id TEXT NOT NULL PRIMARY KEY,
  lot_no TEXT NOT NULL UNIQUE,
  vehicle_id TEXT NOT NULL REFERENCES vehicle(vehicle_id)
);

CREATE TABLE inspection_result(
  result_id TEXT NOT NULL PRIMARY KEY,
  lot_id TEXT NOT NULL REFERENCES inspection_lot(lot_id),
  test_code TEXT NOT NULL CHECK(test_code IN ('VISUAL','ELECTRICAL')),
  attempt_no INTEGER NOT NULL CHECK(attempt_no>=1),
  rework_id TEXT REFERENCES rework_order(rework_id),
  result_class TEXT NOT NULL CHECK(result_class IN ('I-A','I-R','R-A','R-R')),
  tested_at TEXT NOT NULL,
  recorded_at TEXT,
  UNIQUE(lot_id,test_code,attempt_no), CHECK((attempt_no=1 AND rework_id IS NULL) OR (attempt_no>1 AND rework_id IS NOT NULL)), CHECK((attempt_no=1 AND result_class IN ('I-A','I-R')) OR (attempt_no>1 AND result_class IN ('R-A','R-R')))
);

CREATE TABLE rework_order(
  rework_id TEXT NOT NULL PRIMARY KEY,
  rework_no TEXT NOT NULL UNIQUE,
  failed_result_id TEXT NOT NULL UNIQUE REFERENCES inspection_result(result_id),
  requested_at TEXT NOT NULL,
  authorized_at TEXT,
  closed_at TEXT
);

CREATE TABLE rework_execution(
  rework_run_id TEXT NOT NULL PRIMARY KEY,
  rework_id TEXT NOT NULL REFERENCES rework_order(rework_id),
  wc_id TEXT NOT NULL REFERENCES operating_location(wc_id)
);

CREATE TABLE outbound_shipment(
  outbound_id TEXT NOT NULL PRIMARY KEY,
  shipment_no TEXT NOT NULL UNIQUE,
  plant_id TEXT NOT NULL REFERENCES operating_location(plant_id),
  dealer_id TEXT NOT NULL REFERENCES business_partner(dealer_id),
  created_at TEXT NOT NULL,
  carrier_assigned_at TEXT,
  planned_departure_at TEXT NOT NULL,
  departed_at TEXT,
  arrived_at TEXT,
  closed_at TEXT
);

CREATE TABLE shipment_vehicle(
  shipment_vehicle_id TEXT NOT NULL PRIMARY KEY,
  outbound_id TEXT NOT NULL REFERENCES outbound_shipment(outbound_id),
  vehicle_id TEXT NOT NULL UNIQUE REFERENCES vehicle(vehicle_id),
  assigned_at TEXT NOT NULL,
  loaded_at TEXT,
  unloaded_at TEXT
);

CREATE TABLE delivery_document(
  delivery_doc_id TEXT NOT NULL PRIMARY KEY,
  so_id TEXT NOT NULL REFERENCES sales_order(so_id),
  outbound_id TEXT NOT NULL REFERENCES outbound_shipment(outbound_id),
  issued_at TEXT NOT NULL,
  accepted_at TEXT,
  UNIQUE(so_id,outbound_id)
);

CREATE TABLE delivery(
  delivery_id TEXT NOT NULL PRIMARY KEY,
  delivery_doc_id TEXT NOT NULL REFERENCES delivery_document(delivery_doc_id),
  shipment_vehicle_id TEXT NOT NULL REFERENCES shipment_vehicle(shipment_vehicle_id),
  dealer_accepted_at TEXT,
  prepared_at TEXT,
  customer_handover_at TEXT,
  recorded_at TEXT
);

CREATE TABLE job_dispatch(
  run_id TEXT NOT NULL REFERENCES vehicle_operation(run_id),
  dispatch_no INTEGER NOT NULL CHECK(dispatch_no>0),
  team_code TEXT NOT NULL,
  assigned_at TEXT NOT NULL,
  PRIMARY KEY(run_id,dispatch_no)
);

CREATE TABLE sales_order_status(
  so_id TEXT NOT NULL REFERENCES sales_order(so_id),
  entry_no INTEGER NOT NULL CHECK(entry_no>0),
  status TEXT NOT NULL CHECK(status IN ('OPEN', 'CNF', 'CLSD','CANCEL')),
  occurred_at TEXT NOT NULL,
  PRIMARY KEY(so_id,entry_no)
);

CREATE TABLE purchase_request_status(
  pr_id TEXT NOT NULL REFERENCES purchase_request(pr_id),
  entry_no INTEGER NOT NULL CHECK(entry_no>0),
  status TEXT NOT NULL CHECK(status IN ('SUB', 'APV', 'CONV','REJ')),
  occurred_at TEXT NOT NULL,
  PRIMARY KEY(pr_id,entry_no)
);

CREATE TABLE inspection_lot_status(
  lot_id TEXT NOT NULL REFERENCES inspection_lot(lot_id),
  entry_no INTEGER NOT NULL CHECK(entry_no>0),
  status TEXT NOT NULL CHECK(status IN ('OPEN', 'INSP', 'ACC', 'REL')),
  occurred_at TEXT NOT NULL,
  PRIMARY KEY(lot_id,entry_no)
);

CREATE TABLE rework_job_history(
  rework_run_id TEXT NOT NULL REFERENCES rework_execution(rework_run_id),
  entry_no INTEGER NOT NULL CHECK(entry_no>0),
  job_code TEXT NOT NULL CHECK(job_code IN ('ST', 'CO', 'RP')),
  occurred_at TEXT NOT NULL,
  PRIMARY KEY(rework_run_id,entry_no)
);

CREATE TABLE sales_amendment(
  amendment_id TEXT NOT NULL PRIMARY KEY,
  so_id TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  changed_at TEXT NOT NULL,
  previous_qty INTEGER NOT NULL CHECK(previous_qty>0),
  new_qty INTEGER NOT NULL CHECK(new_qty>=0),
  reason TEXT NOT NULL,
  FOREIGN KEY(so_id,line_no) REFERENCES sales_item(so_id,line_no)
);

CREATE TABLE plan_revision(
  plan_revision_id TEXT NOT NULL PRIMARY KEY,
  plan_id TEXT NOT NULL REFERENCES production_plan(plan_id),
  revised_at TEXT NOT NULL,
  old_start_at TEXT NOT NULL,
  new_start_at TEXT NOT NULL,
  reason TEXT NOT NULL
);

CREATE TABLE engineering_change(
  change_id TEXT NOT NULL PRIMARY KEY,
  change_no TEXT NOT NULL UNIQUE,
  model_id TEXT NOT NULL REFERENCES product_catalog(model_id),
  reason TEXT NOT NULL,
  requested_at TEXT NOT NULL,
  reviewed_at TEXT NOT NULL,
  approved_at TEXT,
  rejected_at TEXT,
  implemented_at TEXT,
  status TEXT NOT NULL CHECK(status IN ('IMPLEMENTED','REJECTED')),
  CHECK((status='IMPLEMENTED' AND approved_at IS NOT NULL AND implemented_at IS NOT NULL AND rejected_at IS NULL) OR (status='REJECTED' AND rejected_at IS NOT NULL AND approved_at IS NULL AND implemented_at IS NULL))
);
