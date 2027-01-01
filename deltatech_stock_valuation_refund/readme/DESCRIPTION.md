A credit note takes back the cost of goods sold that its invoice posted, whatever the product costs today.

Odoo does this for products on standard or average cost. For a FIFO product, it values the credit note again. If
the credit note has no link to the sales order, it takes the cost of the oldest goods in stock today. The expense
of the sale is then not fully reversed, and the difference stays in the cost of goods sold.

With this module, every cost method follows the same rule:

- the credit note linked to an invoice uses the unit cost posted by that invoice;
- a partial credit note takes back the same unit cost, for the credited quantity;
- if the product is on several lines of the invoice, the average cost of these lines is used, so a complete
  credit note takes back exactly what was posted;
- if the invoice posted no cost for the product, the credit note posts none.

A credit note that is not linked to an invoice, or a product that is not on the invoice, keeps the standard
behavior of Odoo.

The module applies to perpetual valuation, when the cost of goods sold is posted with the invoice. There is
nothing to configure.
