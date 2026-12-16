## 19.0.1.0.4 (2026-12-16)

- On reversal, each move of the reverse transfer is linked to the move of the same line in the original transfer (as the **Return** button does), including when two lines have the same product. The goods come back at the cost they left with, so the average or FIFO cost of the product is also recomputed from that value; before, it was recomputed from the cost of the day, although the move and the reversal entry had the right value. Documents that are already reversed are not recomputed.
- Fix: the credit line of the journal entry, and of the reversal entry, has the negative quantity and the unit of the line. It got quantity 1, so the stock quantities read from the entries were wrong on the source account ([#149](https://github.com/dhongu/deltatech_stock_valuation/issues/149)).
- Fix: the lines of one document linked to the same vendor bill line are checked together against the quantity of the bill line. Each line was checked alone, so two lines of 6 passed on a bill line of 10 ([#148](https://github.com/dhongu/deltatech_stock_valuation/issues/148)).
- Tests: the SQL errors expected from the rule constraints no longer reach the log ([#159](https://github.com/dhongu/deltatech_stock_valuation/issues/159)).

## 19.0.1.0.3 (2026-11-12)

- Consultant sheet: reclassification between two warehouses with their own stock accounts. The entry of the document takes the place of the inter-warehouse transfer entry, so the rule must have the account of the source warehouse as source and the account where the goods end up as destination (the account of the destination warehouse, or another stock account). Documentation only.

## 19.0.1.0.2 (2026-11-12)

- The moves of the transfer (and of the reversal transfer on cancel) are linked to the journal entry of the document, and a transfer between two internal locations gets the value of the line on its moves. Without this the stock reports (analytic stock balance, stock sheet) did not show the reclassification: they take the stock account and the value of a move from its entry, so the analytic balance stayed on the source account while the entry moved the value.
- "Cancel" of a validated document is now **Reverse** (state **Reversed**): the reversal entry has the same amounts with the accounts swapped, in positive amounts, instead of a negative "storno" entry, because the stock reports read the accounts of a reclassification from the debit and the credit of the entry. The reversal entry is posted with elevated rights, so the operator who validated the document can also reverse it without accounting rights. A draft document has no Cancel button any more: it is deleted, so the state Reversed always means a document that had a transfer and an entry.
- With `l10n_ro_stock_gestiune` installed, the entry of a document with one line is also set as the inter-warehouse transfer entry of its move, so that the stock sheet per warehouse or location shows the source account on the source and the destination account on the destination (it needs `l10n_ro_stock_gestiune` 19.0.3.1.8 or newer, which does not post its own transfer entry for these moves). The sheet pairs the entry with the move without looking at the product, so a document with several lines does not write it: its entry would be repeated for every move.
- The reverse transfer uses the operation type of the original transfer (it took the first internal type found, for example Quality Control, when the destination of the document was a location outside the warehouses), and its move gets the value of the document, so that the stock reports match the reversal entry even if the cost of the product changed meanwhile.
- The context key that stops the automatic valuation entry is renamed `skip_stock_valuation_entry` (it needs `deltatech_obyc` 19.0.1.0.23 or newer when both are installed).

## 19.0.1.0.1 (2026-11-11)

- Fix: a document with two lines of the same product could not be validated: the transfer merged their moves on confirmation and the lines no longer matched the moves. The moves are now confirmed without merge.
- The accounts of a rule must belong to the company of the rule.

## 19.0.1.0.0 (2026-11-11)

- First version: reclassification rules by pair of accounts, the reclassification document with products (lot/serial required for tracked products, vendor bill line optional), validation with transfer and journal entry, cancellation with reversal, dedicated groups.
