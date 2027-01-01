A credit note takes back the cost of goods sold that its invoice posted, whatever the product costs today.

Odoo does not take this cost from the invoice. It values the credit note again, for every cost method: from
the stock moves of the sales order or, without a link to the order, from the cost of today. The expense of the sale
can then stay partly reversed, and the difference stays in the cost of goods sold.

With this module, every cost method follows the same rule:

- the credit note linked to an invoice uses the unit cost posted by that invoice;
- a partial credit note takes back the same unit cost, for the credited quantity;
- if the product is on several lines of the invoice, the average cost of these lines is used, so a complete
  credit note takes back exactly what was posted;
- if the period of the invoice is closed and Odoo booked a correction of its cost apart, the correction counts;
- if the invoice posted no cost for the product, the credit note posts none.

A credit note that is not linked to an invoice, or a product that is not on the invoice, keeps the standard
behavior of Odoo.

The module applies to perpetual valuation, when the cost of goods sold is posted with the invoice. There is
nothing to configure.
