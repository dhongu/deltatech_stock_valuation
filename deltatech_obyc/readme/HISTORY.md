## 19.0.1.0.26 (2026-12-22)

- Fix (OBYC-011): the valuation class of an invoice line is read in the company of the line, not in the current company of the environment. The class of the product and of its category is company dependent, so a bill of company B recomputed from company A looked for the rule of the class of A (wrong rule or a wrong "No account determination rule found" warning).
- Fix (OBYC-012): when several transfers are validated together, the stock entries of a valuation area with its own journal are grouped by journal, company and accounting partner, as the core does. Before, transfers of different partners ended in one entry and the partner was computed on several records (singleton error that could stop the validation).
- OBYC-015: the product form warns (it does not block) when a storable product with automated valuation has no valuation class and the company uses OBYC: such a product gets no stock journal entries. New wizard *Copy rules to other areas*: copies the rules of a valuation class from one area to others, only the missing ones, with a preview, so a new area or a warehouse without its own area does not need the rules entered one by one. Not done: a seed template of accounts per key (378/4428, dropshipping, 30x sold as such need an accounting decision, see the pull request).

## 19.0.1.0.25 (2026-12-15)

- Fix (OBYC-008): the down payment wizard of the sale order (percentage or fixed amount) no longer stops with "Transaction key is not defined" on orders with products that have a valuation class. The advance is posted on the down payment account of the company (Invoicing settings; 419 for Romanian companies) and the final invoice clears it together with its VAT. When the company has no down payment account, a Romanian company is sent to the settings to fill it in (an advance is not revenue); for other companies the advance goes to the income account of the `stock_income` rule, as Odoo does with the income account of standard products. The module now depends on `sale_stock`.

## 19.0.1.0.24 (2026-11-20)

- Fix (OBYC-014): a vendor bill with a price or exchange rate different from the receipt now corrects the stock. Before, the bill debited 408100 at the invoice price while the receipt had credited it at the order price, so 408100 stayed open, 371/30x was not corrected and the stock card no longer matched the ledger. On posting, correction lines (hidden type, removed on reset to draft) are added to the bill: the price difference goes Dr 371/30x / Cr 408100 (reversed when the bill is lower), taken from the `stock_receipt_price_difference` rule (the `stock_receipt` rule when it is missing); for the quantity already delivered it moves on to the delivery expense (Dr expense of `stock_delivery` / Cr 371/30x). An exchange rate difference does not change the stock (non-monetary item, kept at the receipt rate): it goes to the exchange difference accounts of the company (665/765). The value of the receipt moves follows the ledger, so the average cost follows the invoice price. Credit notes and bills posted before the receipt are not affected. Entries already posted are not changed.
- Consultant sheet: new step 6c (bill with price or exchange rate difference), updated monograph notes, configuration (exchange difference accounts, optional `stock_receipt_price_difference` rule), checks and error message.

## 19.0.1.0.23 (2026-11-12)

- The context key that stops the OBYC entry of the moves of a transfer is renamed from `stock_reclassification_skip_entry` to `skip_stock_valuation_entry`: it is a general key, any document that posts its own journal entry for the moves it creates can use it, it is not tied to the stock reclassification. The old key is no longer read: update `deltatech_stock_reclass` together with this module.

## 19.0.1.0.22 (2026-11-11)

- The stock moves of a transfer validated with the context key `stock_reclassification_skip_entry` (set by the stock reclassification document, `deltatech_stock_reclass`) do not post the OBYC entry: the document posts its own. Without it a reclassification toward a location outside the stock (for example fixed assets) was posted twice when the rule of the move key had accounts, and was refused when the rule was missing.

## 19.0.1.0.21 (2026-11-11)

- Fix: a transfer between two valuation areas through the transit location is valued. In Odoo 19 a stock-to-transit move is neither an entry nor an exit, so `stock.move.value` stayed empty and the OBYC entries of `internal_transfer_out` / `internal_transfer_in` were posted with value and quantity 0. The outgoing move is valued at the cost of the moved units according to the valuation method of the product: FIFO at the next cost layers (per lot for lot valuation), average cost with lot valuation at the cost of each lot, average cost with area price (`deltatech_stock_valuation`) at the price of the source area, otherwise at the current cost. The incoming move takes the value of the outgoing one: from the chained moves, or, when the two transfers were entered separately, from the average cost of the goods left in the transit location, so the transit account is cleared. Entries already posted at 0 are not changed.

## 19.0.1.0.20 (2026-11-11)

- Fix: the lines of an OBYC stock entry get the valuation area of the stock move (for example the area of the warehouse). Until now the area stored on the lines was the default area of the company, because the lines were created before the stock move was linked to the entry. The account rule and the journal were already chosen from the area of the move; only the area stored on the lines was wrong, so any report or balance per area was off. Entries already posted are not changed.

## 19.0.1.0.19 (2026-11-04)

- Fix: on a company with valuation areas enabled and no default area, an invoice for a service or consumable from a category with a valuation class failed with "Valuation area is not defined". Only storable products require a valuation area now. For a non-storable product without an area, the OBYC rule without an area is used when one exists; otherwise the line gets the standard income or expense account of the product or its category. Storable products are not affected.

## 19.0.1.0.18 (2026-10-16)

- Account determination rules, valuation classes and account modifiers are maintained by
  accounting administrators; other users keep read access. Rules are filtered by company.

## 19.0.1.0.17 (2026-10-16)

- Fix: an invoice or journal entry line without a product failed with "Expected singleton: product.template()" when its account was computed (for example while loading the demo data of the chart of accounts). A line without a product now has no valuation class and keeps the standard account.

## 19.0.1.0.15 (2026-10-14)

- Fix: with `deltatech_stock_valuation`, the delivery of an OBYC product from a category with *Use valuation area price* failed with "Transaction key is not defined". The area valuation is now looked up on the valuation account of the OBYC rule of the move, and the delivery is valued at that price.

## 19.0.1.0.14 (2026-10-10)

- Docs: emoji symbols added to the remaining headings of the module description, for a uniform look on the Odoo Apps page. No code change.

## 19.0.1.0.13 (2026-10-10)

- The module license changes from LGPL-3 to OPL-1 (same as the rest of the suite), so that OPL-1 modules can depend on it on Odoo Apps. No code change.

## 19.0.1.0.12 (2026-10-09)

- Docs: the consultant sheet now marks account 357 as not recommended for drop shipments
  (Dr 357 / Cr 401 or 408 is outside the function of the account in OMFP 1802/2014; 357 is only
  for goods really held by a third party, through 371 -> 357 -> 607), and words the VAT point
  precisely: the supplier invoice does not set the delivery date (art. 281 (6) Fiscal Code) but
  can bring forward the VAT chargeability (art. 282 (2) a)). It also states that a carrier is not
  a third party for account 357 (goods in transit stay in 371, or 327 if bought and on the way
  to us) and how a cash-on-delivery amount collected by a courier is recorded (461). No code
  change.

## 19.0.1.0.11 (2026-10-09)

- Docs: the consultant sheet now explains the two ways to record a drop shipment (direct,
  Dr 607 / Cr 408, or through the warehouse in two steps, Dr 371 / Cr 408 then Dr 607 / Cr 371),
  and that account 357 is not used for it. New `readme/ROADMAP.md` with the sketch for several
  transaction keys on the same stock move. No code change.

## 19.0.1.0.10 (2026-10-05)

- New: reclassification by internal transfer. An internal transfer whose `internal_transfer`
  rule has different accounts on the two sides (e.g. Dr 371 / Cr 3028, selected through the
  account modifier of the operation type) now creates a stock entry, valued at the current
  cost of the product; the quantity in stock does not change. A transfer whose rule has no
  accounts, or the same account on both sides, still creates no entry.
- A stock entry is no longer created when the debit and credit accounts of the rule are the
  same.

## 19.0.1.0.9 (2026-10-05)

- New: the valuation class of a category is inherited. If a product has no class of its own
  and its category has none either, the class of the nearest parent category that has one
  is used.

## 19.0.1.0.8 (2026-10-02)

- New: valuation class on the product category. A product without its own valuation class
  uses the class of its category; the class set on the product still takes priority.

## 19.0.1.0.7 (2026-10-06)

- In the valuation class and account modifier dropdowns the code is shown in a second, dimmed
  column; both can also be searched by code. The plain name, `[CODE] Name`, is unchanged.

## 19.0.1.0.6 (2026-10-01)

- Fix: the inventory adjustment keys were swapped — a gain used the
  `inventory_adjustment_minus` rule and a loss the `inventory_adjustment_plus` rule. A gain
  now uses `inventory_adjustment_plus` and a loss `inventory_adjustment_minus`. **Rules
  configured around the old behavior must swap their keys**; the update logs a warning for
  each rule that looks configured that way and does not change it.
- Fix: stock entries were created for products with a valuation class even
  without real-time valuation, for consumables and for stock owned by a third party, and a
  missing rule blocked the validation of these moves. The core checks (storable product,
  real-time valuation, non-zero quantity, no third-party owner) now come before the rule
  lookup; a move the core does not value and whose locations have no transaction key gets no
  entry instead of an error.
- Fix: the "No account
  determination rule found" message shows the transaction key in the user's language; the rule
  title shows the key label and no "None" for an empty account modifier.
- Docs: `DESCRIPTION.md` and the consultant sheet.

## 19.0.1.0.5 (2026-10-01)

- Fix: the "Transaction key could not be determined" error showed the literal placeholders
  `{source_usage}` / `{dest_usage}` instead of the location usages — `env._()` interpolates
  `%(name)s` placeholders, not `{name}`. The message now names the actual source and destination
  usages (e.g. `internal` to `consume`), in the English text and in the Romanian translation.

## 19.0.1.0.4 (2026-10-01)

- Fix: the product line of a customer invoice, a vendor bill or a credit note
  got the valuation account of the rule, because the account was chosen from the line
  debit/credit, still 0 when the line is created. A vendor bill debited the stock account a
  second time (after the receipt entry) and left the GR/IR account (408) open; customer
  invoices booked the revenue on the stock account. The account is now chosen from the
  document type: customer invoice and credit note → destination account of the
  `stock_income` rule; vendor bill and credit note → source account of the
  `stock_receipt` rule; the valuation account only when that account is empty. Credit
  notes use the same account as the invoice.
- Docs: consultant sheet corrected after the accounting audit and a posting fix: invoice
  accounts per document type, credit notes with storno, configuration for finished products,
  raw materials and production, vendor bill on 408, landed cost account, inventory differences
  (shortages, imputation, VAT, profit tax), price and exchange differences on 408, month-end
  procedure for deliveries not invoiced, compatible with the D300 computed from tax
  tags; screenshots 01 and 10 regenerated, 11 (vendor bill) added. `DESCRIPTION.md`: account
  mapping examples follow the code convention.

## 19.0.1.0.3 (2026-10-01)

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
  delivery, not at invoicing.
- Docs: consultant sheet updated to the current code (cost of goods sold at delivery, landed
  cost, storno returns, journal per valuation area), 10 screenshots regenerated in Romanian;
  the screenshot test checks the journal entries before taking the screenshots.

## 19.0.1.0.2 (2026-09-30)

- Own module icon in the flat style of the other modules.

## 19.0.1.0.1 (2026-08-19)

- Fix: dropship moves (supplier -> customer) for products with an OBYC valuation class were
  not valued — `stock.move.value` stayed 0, because the `stock_account` core fills this
  field only for `is_in` moves, not for `is_dropship` ones. The journal entry generated
  right after was posted with debit=0/credit=0 — apparently recorded, but with no value.
