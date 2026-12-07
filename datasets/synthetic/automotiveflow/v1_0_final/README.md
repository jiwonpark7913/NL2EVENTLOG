# AutomotiveFlow v1.0

**Dataset content frozen by owner direction on 2026-12-07 (RC3.9). Technical validation passed; fresh independent semantic review and frozen operational evaluator integration remain pending. This release does not authorize official inference.**

AutomotiveFlow is a synthetic relational database representing the operations of a fictional automotive manufacturer. It covers sales and order fulfillment, production planning, shop-floor manufacturing, procurement, warehouse movements, engineering changes, final quality inspection and vehicle delivery. It is an operational snapshot at 2025-06-02 18:45 UTC. The dataset is a deterministic derivative of RC3.8, not an independent fresh simulation. No real company records are included.

## Download and use

Download [the complete SQLite database (gzip)](model_facing/AutomotiveFlow.sqlite.gz), [schema](model_facing/schema.sql), [data dictionary](model_facing/DATA_DICTIONARY.md) and [requests](queries/requests.csv). After cloning or downloading this directory, run `python restore_database.py` from any working directory to restore the byte-identical SQLite file and verify all seven model-facing input fingerprints. The gzip archive is lossless; do not pass compressed bytes or documentation annotations as database input.

## Dataset composition

| Metric | Value |
|---|---:|
| Tables | 41 |
| Columns | 281 |
| Rows | 65,493 |
| Declared FK constraints | 67 |
| Registered event definitions | 96 |
| Case notions | 21 |
| Requests | 100 |
| Reference scenarios | 60 |
| Table/timestamp event sources | 24 |
| Single-column activity sources | 8 |
| Other business-object tables | 9 |

## Operational systems

| System | Tables | Records | Description |
|---|---:|---:|---|
| **Master — Master Data Management** | 3 | 642 | Maintains shared identifiers for business partners, operating locations and products. |
| **ERP — Enterprise Resource Planning** | 8 | 5,534 | Manages commercial orders, demand changes, production plans and orders, and vehicle allocations. |
| **PLM — Product Lifecycle Management** | 4 | 294 | Controls engineering changes, monitored component specifications, BOM revisions and approved alternatives. |
| **MES — Manufacturing Execution System** | 8 | 24,805 | Records shop-floor work instructions, dispatch, vehicle operations, interruptions, production confirmations and rework. |
| **SCM — Supply Chain Management** | 7 | 11,475 | Coordinates procurement requests, supplier orders, delivery schedules and inbound shipments. |
| **WMS — Warehouse Management System** | 3 | 8,035 | Tracks material reservations, receipts, inventory transfers, issues and returns. |
| **QMS — Quality Management System** | 4 | 10,657 | Manages final inspection, inspection results, corrective work and quality release. |
| **Logistics — Outbound Transportation and Delivery** | 4 | 4,051 | Coordinates outbound vehicle consignments, loading, unloading, dealer acceptance and customer delivery. |

## Entity–relationship diagram

![AutomotiveFlow overview](erd/ERD_Overview.svg)

[Detailed ERD and all 41 table descriptions](erd/README.md) · [Full column-level ERD](erd/ERD_Detail.svg)

## Evaluation requests

[100 requests and aggregate distributions](queries/README.md). Model inputs comprise only the exact SQLite database, neutral dictionary, schema, request text and shared task instruction. ERD annotations and aggregate reference statistics are documentation, not additional model inputs. Never expose the evaluator package, per-request answer mapping, reference SQL or Gold to models.

## Data characteristics and limitations

RC3.9 separates sales amendments, plan revisions and engineering changes; includes cancellation, procurement rejection/resubmission, job redispatch, incomplete manufacturing, inspection and delivery. All four standard manufacturing routing stages are retained. No material lot tracking, vehicle-level component consumption, commercial reassignment or multiple final inspection lots per vehicle are modeled. Existing observed time gaps were preserved; resource and shift-based delay modeling was not added.

## Validation and release status

492/492 industrial, temporal, scope and DDL checks; V01–V10 75/75; 60/60 reference and independent ESpec checks; 100/100 witness checks; 596/596 regenerated automatic artifacts match SHA-256. Original RC3.8 preserved. Five competing Case pairs yield the same event partition but different typed Case identities; evaluator discrimination remains to be tested. The RC3.8 semantic approval does not transfer to RC3.9. The owner has frozen the content without a fresh independent semantic review. Operational evaluation remains NO-GO until authorized after integration. Registered ED scope checks do not certify all conceivable interpretations.

See [release.json](release.json) for exact fingerprints and publication status.
