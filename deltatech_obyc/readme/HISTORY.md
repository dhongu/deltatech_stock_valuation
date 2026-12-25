## 20.0.1.0.19 (2026-12-25)

- Account determination rules, valuation classes and account modifiers are maintained by accounting administrators (Accounting: Administrator); other internal users keep read access. Rules are filtered by company.
- Fix: the down payment wizard of the sale order works for products with a valuation class. The down payment goes to the down payment account of the company; a Romanian company without this account is sent to the settings. The module now depends on `sale_stock`.
- Fix: a transfer between two valuation areas through the transit location was posted at 0. The outgoing move is valued at the cost of the units moved, the incoming move at the value of the outgoing one, and the entry lines carry the area of the stock move.
- Fix: a vendor bill with another price or exchange rate than the receipt corrects the stock and clears the goods received not invoiced account: price difference on stock, the part already delivered on the expense account, exchange difference on the exchange accounts of the company. A bill with a future accounting date is corrected when it is posted at its date.
- Fix: a stock move whose value changes after validation (for example by a vendor bill) no longer gets its whole OBYC entry posted a second time. Entries posted twice before this version are not corrected automatically.

## 20.0.1.0.18 (2026-11-24)

- Tests: the scenarios that edit the quantity of a done receipt (`test_02_edit_done_quantity_*`, `test_05_edit_done_quantity_*`) are skipped when `l10n_ro_stock_constraints` is installed (e.g. with the CMP/FIFO packs), which forbids that edit on purpose. They failed on databases that mix `deltatech_obyc` with the Romanian modules, such as Odoo.sh builds. No code change.

## 20.0.1.0.17 (2026-11-21)

- Forward-port of 19.0.1.0.22/19.0.1.0.23: the stock moves of a transfer validated with the context key `skip_stock_valuation_entry` (set by a document that posts its own journal entry, for example the stock reclassification of `deltatech_stock_reclass`) do not post the OBYC entry. Without it a reclassification of an OBYC product was posted twice (the document entry and the OBYC entry of the moves), and was refused when the rule of the move key was missing.

## 20.0.1.0.16 (2026-11-04)

- Fix: on a company with valuation areas enabled and no default area, an invoice for a service or consumable from a category with a valuation class failed with "Valuation area is not defined". Only storable products require a valuation area now. For a non-storable product without an area, the OBYC rule without an area is used when one exists; otherwise the line gets the standard income or expense account of the product or its category. Storable products are not affected.

## 20.0.1.0.15 (2026-10-16)

- Fix: an invoice or journal entry line without a product failed with "Expected singleton: product.template()" when its account was computed (for example while loading the demo data of the chart of accounts). A line without a product now has no valuation class and keeps the standard account.

## 20.0.1.0.14 (2026-10-14)

- Fix: with `deltatech_stock_valuation`, the delivery of an OBYC product from a category with *Use valuation area price* failed with "Transaction key is not defined". The area valuation is now looked up on the valuation account of the OBYC rule of the move, and the delivery is valued at that price.

## 20.0.1.0.13 (2026-10-11)

- Docs: emoji symbols added to the bold headings of the module description, for a uniform look on the Odoo Apps page. No code change.

## 20.0.1.0.12 (2026-10-10)

- The module license changes from LGPL-3 to OPL-1 (same as the rest of the suite), so that OPL-1 modules can depend on it on Odoo Apps. No code change.

## 20.0.1.0.11 (2026-10-09)

- Docs: the consultant sheet now marks account 357 as not recommended for drop shipments
  (Dr 357 / Cr 401 or 408 is outside the function of the account in OMFP 1802/2014; 357 is only
  for goods really held by a third party, through 371 -> 357 -> 607), and words the VAT point
  precisely: the supplier invoice does not set the delivery date (art. 281 (6) Fiscal Code) but
  can bring forward the VAT chargeability (art. 282 (2) a)). It also states that a carrier is not
  a third party for account 357 (goods in transit stay in 371, or 327 if bought and on the way
  to us) and how a cash-on-delivery amount collected by a courier is recorded (461). No code
  change.

## 20.0.1.0.10 (2026-10-09)

- Docs: the consultant sheet now explains the two ways to record a drop shipment (direct,
  Dr 607 / Cr 408, or through the warehouse in two steps, Dr 371 / Cr 408 then Dr 607 / Cr 371),
  and that account 357 is not used for it. New `readme/ROADMAP.md` with the sketch for several
  transaction keys on the same stock move. No code change.

## 20.0.1.0.9 (2026-10-06)

- New: reclassification by internal transfer. An internal transfer whose `internal_transfer`
  rule has different accounts on the two sides (e.g. Dr 371 / Cr 3028, selected through the
  account modifier of the operation type) now creates a stock entry, valued at the current
  cost of the product; the quantity in stock does not change. A transfer whose rule has no
  accounts, or the same account on both sides, still creates no entry.
- A stock entry is no longer created when the debit and credit accounts of the rule are the
  same.
- New: the valuation class of a category is inherited. If a product has no class of its own
  and its category has none either, the class of the nearest parent category that has one
  is used.

## 20.0.1.0.8 (2026-10-06)

- In the valuation class and account modifier dropdowns the code is shown in a second, dimmed
  column; both can also be searched by code. The plain name, `[CODE] Name`, is unchanged.

## 20.0.1.0.7 (2026-10-01)

- New: valuation class on the product category. A product without its own valuation class
  uses the class of its category; the class set on the product still takes priority.

## 20.0.1.0.6 (2026-10-01)

Port of the 19.0 documentation fixes after the accounting audit and the OBYC-001 fix,
adapted to Odoo 20.

- Docs: consultant sheet (`readme/FISA_CONSULTANT.md`): legal basis completed (OMFP items 53,
  69, 283 (2), 310; Fiscal Code art. 281, 282, 319 (16), 304, 25); invoice accounts per
  document type, credit notes with storno and the valuation area of the invoice line;
  configuration for finished products, raw materials and production; the same 408 on
  receipt, dropship and dropship return; vendor bill on 408 (new step 6b and screenshot 11);
  landed cost account = the account of the transport bill; inventory differences (shortages
  imputed without VAT, VAT adjustment Dr 635 / Cr 4426, profit tax); price and exchange
  differences left on 408; month-end procedure for deliveries not invoiced (OBYC-002): Dr 418
  / Cr 707 + 4428 and Dr 4428 / Cr 4427 in the month of the delivery, with the D300 tax tags
  on the 707 and 4427 lines (the D300 is computed from tax tags) and a reversal on day 1 of
  the next month; monthly reconciliation of the stock account per valuation area; the transit
  route between areas is no longer suggested (OBYC-009); error messages updated to the
  OBYC-007 fix; Odoo 20 menus.
- Docs: `readme/bugs.md`: OBYC-002 procedure and core wizard analysis, OBYC-008 (down payment
  wizard) and OBYC-009 (transit route at 0) checked in the Odoo 20 code; `DESCRIPTION.md`:
  the transit route is marked as not validated.
- Tests: the screenshot test seeds the income rule with 707 only in the destination account,
  uses the Romanian payable account (401) for the supplier, posts a vendor bill, checks the
  product line accounts of the customer invoice and of the vendor bill, and captures the vendor
  bill (`11_vendor_bill_408.png`).
- Code comment on credit notes corrected.

## 20.0.1.0.5 (2026-10-01)

Port of the 19.0 fixes (19.0.1.0.4 to 19.0.1.0.6).

- Fix (OBYC-001): the product line of a customer invoice, a vendor bill or a credit note
  got the valuation account of the rule, because the account was chosen from the line
  debit/credit, still 0 when the line is created. A vendor bill debited the stock account a
  second time (after the receipt entry) and left the GR/IR account (408) open; customer
  invoices booked the revenue on the stock account. The account is now chosen from the
  document type: customer invoice and credit note → destination account of the
  `stock_income` rule; vendor bill and credit note → source account of the
  `stock_receipt` rule; the valuation account only when that account is empty. Credit
  notes use the same account as the invoice.
- Fix (OBYC-005): the inventory adjustment keys were swapped — a gain used the
  `inventory_adjustment_minus` rule and a loss the `inventory_adjustment_plus` rule. A gain
  now uses `inventory_adjustment_plus` and a loss `inventory_adjustment_minus`. **Rules
  configured around the old behavior must swap their keys**; the update logs a warning for
  each rule that looks configured that way and does not change it.
- Fix (OBYC-006): stock entries were created for products with a valuation class even
  without real-time valuation, for consumables and for stock owned by a third party, and a
  missing rule blocked the validation of these moves. The core checks (storable product,
  real-time valuation, non-zero quantity, no third-party owner) now come before the rule
  lookup; a move the core does not value and whose locations have no transaction key gets no
  entry instead of an error.
- Fix (OBYC-007): the "Transaction key could not be determined" error showed the literal
  placeholders `{source_usage}` / `{dest_usage}` (`env._()` interpolates `%(name)s`); the "No
  account determination rule found" message shows the transaction key in the user's language;
  the rule title shows the key label and no "None" for an empty account modifier.
- Docs: `readme/bugs.md` aligned with 19.0 (OBYC-001/005/006/007 fixed, OBYC-002/003 analysis,
  OBYC-004 lowered to P3, OBYC-008/009 added), `DESCRIPTION.md` aligned with 19.0 (account
  mapping examples follow the code convention), consultant sheet.

## 20.0.1.0.4 (2026-10-01)

- Docs: consultant sheet (`readme/FISA_CONSULTANT.md`) brought to Odoo 20, with the
  11-section structure from 19.0: cost of goods sold at delivery, sale invoice without COGS
  lines, landed cost, return without the selection wizard, negative move value on outgoing
  moves and the *Keep move value on retroactive recompute* setting.
- Docs: screenshots regenerated from `tests/test_screenshots.py` (delivery entry, sale invoice
  and landed cost entry added); the test checks the Dr/Cr of the entries before capturing.
- Docs: known limitations OBYC-005 to OBYC-007 added to `readme/bugs.md`.

## 20.0.1.0.3 (2026-10-01)

- Fix: validating a landed cost on a product with an OBYC valuation class crashed with
  `AttributeError: 'int' object has no attribute 'id'`. `_get_product_accounts` returned
  account ids instead of `account.account` records, which the core (fiscal position
  `map_account`, landed cost entries) expects.
- Fix: a customer invoice for a product with an OBYC valuation class in real-time valuation
  could not be posted ("Transaction key is not defined"). The core builds the COGS lines
  of the invoice without a transaction key. With OBYC the cost of goods sold is already
  booked at delivery (`stock_delivery` key), so the invoice now gets no COGS lines for
  these products; other products keep the standard behavior.
- Fix: an invoice with two or more products with an OBYC valuation class failed with
  "Expected singleton". `account.move.line._compute_account_id` read the product,
  account modifier and company from all the lines (`self`) instead of the current line.
- Docs: the description states that, with OBYC, the cost of goods sold is booked at
  delivery, not at invoicing; known limitations are listed in `readme/bugs.md`.

## 20.0.1.0.2 (2026-10-01)

- Migration to Odoo 20: in 20 `stock.move.value` is negative on outgoing moves; the OBYC
  journal entry keeps posting the absolute value, so the Dr/Cr amounts are the same as in 19.
- Odoo 20 replays the valuation and rewrites the value of outgoing moves already done when an
  incoming move is backdated, a done quantity is edited or a vendor bill revalues a receipt.
  For products with an OBYC valuation class the move value stays the one posted at validation
  (as in 19), consistent with the OBYC journal entry; other products keep the Odoo 20 behaviour.
  This applies only while the company setting *Keep move value on retroactive recompute*
  (`deltatech_valuation_area`) is enabled (the default); when disabled, OBYC products also
  follow the standard Odoo 20 recompute.

## 19.0.1.0.2 (2026-09-30)

- Own module icon in the flat style of the other modules.

## 19.0.1.0.1 (2026-08-19)

- Fix: dropship moves (supplier -> customer) for products with an OBYC valuation class were
  not valued — `stock.move.value` stayed 0, because the `stock_account` core fills this
  field only for `is_in` moves, not for `is_dropship` ones. The journal entry generated
  right after was posted with debit=0/credit=0 — apparently recorded, but with no value.
