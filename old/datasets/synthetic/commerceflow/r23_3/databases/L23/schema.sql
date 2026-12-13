CREATE TABLE "carrier_mst" (
  carrier_id INTEGER PRIMARY KEY,
  carrier_code TEXT NOT NULL UNIQUE,
  service_class TEXT NOT NULL,
  contracted_at TEXT NOT NULL
);
CREATE TABLE "cus_veri_hist" (
  verification_record_id TEXT NOT NULL PRIMARY KEY,
  customer_ref TEXT NOT NULL REFERENCES customer(customer_key),
  attempt_no INTEGER CHECK(attempt_no IS NULL OR attempt_no>0),
  event_type TEXT NOT NULL CHECK(event_type IN ('REGISTERED','VERIFICATION_STARTED','VERIFICATION_FAILED','RETRY_SUBMITTED','VERIFIED','REJECTED','WITHDRAWN','ACTIVATED')),
  occurred_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  reason_code TEXT,
  CHECK(recorded_at>=occurred_at)
);
CREATE TABLE customer (
  "customer_key" TEXT NOT NULL PRIMARY KEY,
  customer_no TEXT NOT NULL UNIQUE,
  region TEXT NOT NULL,
  registered_at TEXT NOT NULL,
  verified_at TEXT,
  activated_at TEXT,
  status TEXT NOT NULL
);
CREATE TABLE "inv_alloc" (
  "reservation_no" INTEGER PRIMARY KEY,
  "sales_line_ref" INTEGER NOT NULL REFERENCES order_item("line_key"),
  "stock_site" INTEGER NOT NULL,
  "stock_item" TEXT NOT NULL,
  quantity INTEGER NOT NULL CHECK(quantity>0),
  reserved_at TEXT NOT NULL,
  released_at TEXT,
  consumed_at TEXT,
  status TEXT NOT NULL,
  FOREIGN KEY("stock_site","stock_item") REFERENCES inventory(warehouse_id,product_id),
  CHECK(released_at IS NULL OR consumed_at IS NULL)
);
CREATE TABLE "inv_txn" (
  "movement_ref" TEXT NOT NULL PRIMARY KEY,
  "site_ref" INTEGER NOT NULL,
  "item_ref" TEXT NOT NULL,
  "reservation_ref" INTEGER REFERENCES "inv_alloc"("reservation_no"),
  transfer_ref TEXT,
  "from_site" INTEGER REFERENCES warehouse(warehouse_id),
  "to_site" INTEGER REFERENCES warehouse(warehouse_id),
  movement_type TEXT NOT NULL,
  on_hand_delta INTEGER NOT NULL,
  damaged_delta INTEGER NOT NULL,
  occurred_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  FOREIGN KEY("site_ref","item_ref") REFERENCES inventory(warehouse_id,product_id),
  CHECK(on_hand_delta!=0 OR damaged_delta!=0),
  CHECK((transfer_ref IS NULL AND "from_site" IS NULL AND "to_site" IS NULL AND movement_type NOT IN ('T31','T32')) OR (transfer_ref IS NOT NULL AND "from_site" IS NOT NULL AND "to_site" IS NOT NULL AND "from_site"!="to_site" AND movement_type IN ('T31','T32')))
);
CREATE TABLE inventory (
  warehouse_id INTEGER NOT NULL REFERENCES warehouse(warehouse_id),
  product_id TEXT NOT NULL REFERENCES product("item_key"),
  on_hand_qty INTEGER NOT NULL CHECK(on_hand_qty>=0),
  reserved_qty INTEGER NOT NULL CHECK(reserved_qty>=0),
  damaged_qty INTEGER NOT NULL CHECK(damaged_qty>=0),
  snapshot_at TEXT NOT NULL,
  PRIMARY KEY(warehouse_id,product_id),
  CHECK(reserved_qty<=on_hand_qty)
);
CREATE TABLE order_item (
  "line_key" INTEGER PRIMARY KEY,
  "order_ref" TEXT NOT NULL REFERENCES orders(order_id),
  line_no INTEGER NOT NULL CHECK(line_no>0),
  "item_ref" TEXT NOT NULL REFERENCES product("item_key"),
  quantity INTEGER NOT NULL CHECK(quantity>0),
  unit_price_minor INTEGER NOT NULL CHECK(unit_price_minor>0),
  added_at TEXT NOT NULL,
  accepted_at TEXT,
  cancelled_at TEXT,
  closed_at TEXT,
  status TEXT NOT NULL,
  UNIQUE("order_ref",line_no)
);
CREATE TABLE orders (
  order_id TEXT NOT NULL PRIMARY KEY,
  order_no TEXT NOT NULL UNIQUE,
  "buyer_ref" TEXT NOT NULL REFERENCES customer("customer_key"),
  "prior_checkout" TEXT UNIQUE REFERENCES orders(order_id) DEFERRABLE INITIALLY DEFERRED,
  shipping_region TEXT NOT NULL,
  created_at TEXT NOT NULL,
  submitted_at TEXT,
  confirmed_at TEXT,
  cancelled_at TEXT,
  closed_at TEXT,
  updated_at TEXT NOT NULL,
  status TEXT NOT NULL,
  delivery_note TEXT
);
CREATE TABLE payment (
  "attempt_ref" TEXT NOT NULL PRIMARY KEY,
  "checkout_no" TEXT NOT NULL REFERENCES "orders"("order_no"),
  attempt_no INTEGER NOT NULL CHECK(attempt_no>0),
  method TEXT NOT NULL,
  amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
  requested_at TEXT NOT NULL,
  authorized_at TEXT,
  captured_at TEXT,
  failed_at TEXT,
  recorded_at TEXT NOT NULL,
  status TEXT NOT NULL,
  UNIQUE("checkout_no",attempt_no),
  CHECK((captured_at IS NULL)!=(failed_at IS NULL))
);
CREATE TABLE "prd_rev_hist" (
  review_record_id TEXT NOT NULL PRIMARY KEY,
  listing_ref TEXT NOT NULL REFERENCES product(item_key),
  attempt_no INTEGER CHECK(attempt_no IS NULL OR attempt_no>0),
  event_type TEXT NOT NULL CHECK(event_type IN ('SUBMITTED','REVIEW_STARTED','CHANGES_REQUESTED','RESUBMITTED','APPROVED','REJECTED','WITHDRAWN','PUBLISHED')),
  occurred_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  reason_code TEXT,
  CHECK(recorded_at>=occurred_at)
);
CREATE TABLE product (
  "item_key" TEXT NOT NULL PRIMARY KEY,
  "merchant_ref" INTEGER NOT NULL REFERENCES seller("merchant_key"),
  sku TEXT NOT NULL,
  category TEXT NOT NULL,
  current_price_minor INTEGER NOT NULL CHECK(current_price_minor>0),
  listed_at TEXT NOT NULL,
  reviewed_at TEXT,
  published_at TEXT,
  status TEXT NOT NULL,
  listing_title TEXT NOT NULL,
  UNIQUE("merchant_ref",sku)
);
CREATE TABLE refund (
  "refund_attempt_key" TEXT NOT NULL PRIMARY KEY,
  refund_ref TEXT NOT NULL,
  attempt_no INTEGER NOT NULL CHECK(attempt_no>0),
  "capture_ref" TEXT NOT NULL REFERENCES payment("attempt_ref"),
  "shipped_line_ref" INTEGER NOT NULL REFERENCES shipment_item(shipment_item_id),
  "return_line_ref" INTEGER REFERENCES return_item(return_item_id),
  reason TEXT NOT NULL,
  quantity INTEGER NOT NULL CHECK(quantity>0),
  amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
  requested_at TEXT NOT NULL,
  completed_at TEXT,
  failed_at TEXT,
  recorded_at TEXT NOT NULL,
  status TEXT NOT NULL,
  UNIQUE(refund_ref,attempt_no),
  CHECK((completed_at IS NULL)!=(failed_at IS NULL))
);
CREATE TABLE return_item (
  return_item_id INTEGER PRIMARY KEY,
  "request_ref" INTEGER NOT NULL REFERENCES "rtn_req"(return_id),
  "original_line_ref" INTEGER NOT NULL REFERENCES shipment_item(shipment_item_id),
  quantity INTEGER NOT NULL CHECK(quantity>0),
  registered_at TEXT NOT NULL,
  inspected_at TEXT,
  condition_code TEXT,
  "disposition_ref" TEXT UNIQUE REFERENCES "inv_txn"("movement_ref"),
  UNIQUE("request_ref","original_line_ref")
);
CREATE TABLE "rtn_req" (
  return_id INTEGER PRIMARY KEY,
  return_no TEXT NOT NULL UNIQUE,
  "purchase_ref" TEXT NOT NULL REFERENCES orders(order_id),
  "receipt_site" INTEGER NOT NULL REFERENCES warehouse(warehouse_id),
  pickup_carrier_id INTEGER REFERENCES "carrier_mst"(carrier_id),
  reason TEXT NOT NULL,
  requested_at TEXT NOT NULL,
  approved_at TEXT,
  rejected_at TEXT,
  collected_at TEXT,
  expected_receipt_at TEXT,
  received_at TEXT,
  closed_at TEXT NOT NULL,
  status TEXT NOT NULL,
  customer_comment TEXT,
  CHECK((approved_at IS NULL)!=(rejected_at IS NULL))
);
CREATE TABLE "sel_onb_hist" (
  onboarding_record_id TEXT NOT NULL PRIMARY KEY,
  merchant_ref INTEGER NOT NULL REFERENCES seller(merchant_key),
  attempt_no INTEGER CHECK(attempt_no IS NULL OR attempt_no>0),
  event_type TEXT NOT NULL CHECK(event_type IN ('APPLIED','REVIEW_STARTED','CHANGES_REQUESTED','RESUBMITTED','APPROVED','REJECTED','WITHDRAWN','ACTIVATED')),
  occurred_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  reason_code TEXT,
  CHECK(recorded_at>=occurred_at)
);
CREATE TABLE seller (
  "merchant_key" INTEGER PRIMARY KEY,
  seller_no TEXT NOT NULL UNIQUE,
  region TEXT NOT NULL,
  applied_at TEXT NOT NULL,
  approved_at TEXT,
  activated_at TEXT,
  status TEXT NOT NULL,
  storefront_name TEXT NOT NULL
);
CREATE TABLE settlement (
  "batch_no" INTEGER PRIMARY KEY,
  "merchant_ref" INTEGER NOT NULL REFERENCES seller("merchant_key"),
  period_start TEXT NOT NULL,
  period_end TEXT NOT NULL,
  created_at TEXT NOT NULL,
  approved_at TEXT NOT NULL,
  paid_at TEXT NOT NULL,
  scheduled_pay_at TEXT NOT NULL,
  net_minor INTEGER NOT NULL,
  status TEXT NOT NULL,
  UNIQUE("merchant_ref",period_start)
);
CREATE TABLE shipment (
  "shipment_ref" TEXT NOT NULL PRIMARY KEY,
  shipment_no TEXT NOT NULL UNIQUE,
  "order_ref" TEXT NOT NULL REFERENCES orders(order_id),
  "dispatch_site" INTEGER NOT NULL REFERENCES warehouse(warehouse_id),
  "origin_carrier_id" INTEGER NOT NULL REFERENCES "carrier_mst"(carrier_id),
  last_mile_carrier_id INTEGER NOT NULL REFERENCES "carrier_mst"(carrier_id),
  created_at TEXT NOT NULL,
  promised_delivery_at TEXT NOT NULL,
  planned_dispatch_at TEXT NOT NULL,
  dispatched_at TEXT,
  status TEXT NOT NULL,
  packaging_note TEXT
);
CREATE TABLE shipment_item (
  shipment_item_id INTEGER PRIMARY KEY,
  "shipment_ref" TEXT NOT NULL REFERENCES shipment("shipment_ref"),
  line_no INTEGER NOT NULL,
  "sales_line_ref" INTEGER NOT NULL REFERENCES order_item("line_key"),
  "reservation_ref" INTEGER NOT NULL UNIQUE REFERENCES "inv_alloc"("reservation_no"),
  quantity INTEGER NOT NULL CHECK(quantity>0),
  assigned_at TEXT NOT NULL,
  UNIQUE("shipment_ref",line_no)
);
CREATE TABLE "shp_hist" (
  "scan_record_no" INTEGER PRIMARY KEY,
  "shipment_no" TEXT NOT NULL REFERENCES "shipment"("shipment_no"),
  "reported_by" INTEGER NOT NULL REFERENCES "carrier_mst"(carrier_id),
  event_type TEXT NOT NULL,
  attempt_no INTEGER,
  occurred_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL
);
CREATE TABLE "stl_item" (
  settlement_item_id INTEGER PRIMARY KEY,
  "batch_ref" INTEGER NOT NULL REFERENCES settlement("batch_no"),
  "outbound_line_ref" INTEGER NOT NULL REFERENCES shipment_item(shipment_item_id),
  "refund_attempt_ref" TEXT UNIQUE REFERENCES refund("refund_attempt_key"),
  entry_type TEXT NOT NULL,
  quantity INTEGER NOT NULL CHECK(quantity>0),
  gross_minor INTEGER NOT NULL,
  fee_minor INTEGER NOT NULL,
  net_minor INTEGER NOT NULL,
  booked_at TEXT NOT NULL,
  CHECK(net_minor=gross_minor-fee_minor)
);
CREATE TABLE warehouse (
  warehouse_id INTEGER PRIMARY KEY,
  warehouse_code TEXT NOT NULL UNIQUE,
  region TEXT NOT NULL,
  opened_at TEXT NOT NULL,
  facility_name TEXT NOT NULL
);
CREATE TABLE "wh_task" (
  "job_no" INTEGER PRIMARY KEY,
  "dispatch_ref" TEXT NOT NULL REFERENCES shipment("shipment_ref"),
  task_type TEXT NOT NULL,
  scheduled_start_at TEXT NOT NULL,
  attempt_no INTEGER NOT NULL CHECK(attempt_no>0),
  created_at TEXT NOT NULL,
  started_at TEXT NOT NULL,
  completed_at TEXT,
  failed_at TEXT,
  recorded_at TEXT NOT NULL,
  status TEXT NOT NULL,
  UNIQUE("dispatch_ref",task_type,attempt_no),
  CHECK((completed_at IS NULL)!=(failed_at IS NULL))
);
CREATE INDEX idx_cus_veri_hist_obj ON "cus_veri_hist"(customer_ref,occurred_at);
CREATE INDEX idx_prd_rev_hist_obj ON "prd_rev_hist"(listing_ref,occurred_at);
CREATE INDEX idx_sel_onb_hist_obj ON "sel_onb_hist"(merchant_ref,occurred_at);
