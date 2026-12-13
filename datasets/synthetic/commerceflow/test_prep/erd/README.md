# CommerceFlow L23 ERD

![CommerceFlow L23 ERD](ERD_L23.svg)

Generated from the registered `schema_constraints.json`. Arrows point from referencing to referenced tables. All 40 declared FK constraints are listed, including composite and alternate-key references. This is the physical schema, not the EEG or Gold.

| Referencing table | FK columns | Referenced table | Target columns |
|---|---|---|---|
| `product` | `merchant_ref` | `seller` | `merchant_key` |
| `orders` | `prior_checkout` | `orders` | `order_id` |
| `orders` | `buyer_ref` | `customer` | `customer_key` |
| `order_item` | `item_ref` | `product` | `item_key` |
| `order_item` | `order_ref` | `orders` | `order_id` |
| `payment` | `checkout_no` | `orders` | `order_no` |
| `inventory` | `product_id` | `product` | `item_key` |
| `inventory` | `warehouse_id` | `warehouse` | `warehouse_id` |
| `inv_alloc` | `stock_site`, `stock_item` | `inventory` | `warehouse_id`, `product_id` |
| `inv_alloc` | `sales_line_ref` | `order_item` | `line_key` |
| `inv_txn` | `site_ref`, `item_ref` | `inventory` | `warehouse_id`, `product_id` |
| `inv_txn` | `to_site` | `warehouse` | `warehouse_id` |
| `inv_txn` | `from_site` | `warehouse` | `warehouse_id` |
| `inv_txn` | `reservation_ref` | `inv_alloc` | `reservation_no` |
| `shipment` | `last_mile_carrier_id` | `carrier_mst` | `carrier_id` |
| `shipment` | `origin_carrier_id` | `carrier_mst` | `carrier_id` |
| `shipment` | `dispatch_site` | `warehouse` | `warehouse_id` |
| `shipment` | `order_ref` | `orders` | `order_id` |
| `shipment_item` | `reservation_ref` | `inv_alloc` | `reservation_no` |
| `shipment_item` | `sales_line_ref` | `order_item` | `line_key` |
| `shipment_item` | `shipment_ref` | `shipment` | `shipment_ref` |
| `wh_task` | `dispatch_ref` | `shipment` | `shipment_ref` |
| `shp_hist` | `reported_by` | `carrier_mst` | `carrier_id` |
| `shp_hist` | `shipment_no` | `shipment` | `shipment_no` |
| `rtn_req` | `pickup_carrier_id` | `carrier_mst` | `carrier_id` |
| `rtn_req` | `receipt_site` | `warehouse` | `warehouse_id` |
| `rtn_req` | `purchase_ref` | `orders` | `order_id` |
| `return_item` | `disposition_ref` | `inv_txn` | `movement_ref` |
| `return_item` | `original_line_ref` | `shipment_item` | `shipment_item_id` |
| `return_item` | `request_ref` | `rtn_req` | `return_id` |
| `refund` | `return_line_ref` | `return_item` | `return_item_id` |
| `refund` | `shipped_line_ref` | `shipment_item` | `shipment_item_id` |
| `refund` | `capture_ref` | `payment` | `attempt_ref` |
| `settlement` | `merchant_ref` | `seller` | `merchant_key` |
| `stl_item` | `refund_attempt_ref` | `refund` | `refund_attempt_key` |
| `stl_item` | `outbound_line_ref` | `shipment_item` | `shipment_item_id` |
| `stl_item` | `batch_ref` | `settlement` | `batch_no` |
| `prd_rev_hist` | `listing_ref` | `product` | `item_key` |
| `cus_veri_hist` | `customer_ref` | `customer` | `customer_key` |
| `sel_onb_hist` | `merchant_ref` | `seller` | `merchant_key` |
