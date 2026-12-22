## 19.0.1.0.5 (2026-12-22)

- The zero-cost check of outgoing moves compares the unit cost at its own precision (6 decimals
  at least), no longer at the currency rounding: a cost of 0.001 is no longer treated as zero.
- For lot-valued products the check uses the cost of each lot of the move, not the product cost.
- Documented: a product with a cost whose stock came in at zero value is not blocked on the way out.

## 19.0.1.0.4 (2026-12-11)

- Romanian translation (`i18n/ro.po`) and translation template (`.pot`).

## 19.0.1.0.3 (2026-11-04)

- Consultant sheet reviewed: Odoo 19 bookkeeping mechanics, steps order, screenshots.

## 19.0.1.0.2 (2026-11-04)

- The *Valuation Control* menus open for the stock managers: the server actions behind them
  had no group and were refused to every user except the superuser.
- Consultant sheet (`readme/FISA_CONSULTANT.md`) with its screenshots.

## 19.0.1.0.1 (2026-10-23)

- Main image for the Odoo Apps Store (banner); the manifest points to it in `images`.

## 19.0.1.0.0 (2026-10-21)

- First version: *One Cost Method* per company with the alignment of the categories (costs
  saved before), *Block Unvalued Moves* on validation, and the *Valuation Control* lists.
