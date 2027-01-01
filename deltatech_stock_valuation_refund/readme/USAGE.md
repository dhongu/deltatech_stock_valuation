1. Open the posted customer invoice and select **Credit Note**.

   ![Posted invoice with two pieces and the Credit Note button](static/description/en/01_factura.png)

2. Enter the reason and select **Reverse**. Odoo creates the credit note, linked to the invoice.

   ![Credit Note window with the reason and the Reverse button](static/description/en/02_fereastra_stornare.png)

3. If only a part of the goods came back, change the quantities on the credit note.
4. Select **Confirm**.

   ![Draft credit note with one piece and the Confirm button](static/description/en/03_cantitati.png)

To check the result, open the **Journal Items** tab of the invoice and of the credit note. The cost of goods sold
has the same unit cost on both.

![Journal items of the credit note: the cost of goods sold is taken back at 40, the cost of the invoice](static/description/en/04_elemente_jurnal.png)

**Limitations**

- Credit notes already posted do not change.
- The link to the invoice is necessary. A credit note created by hand, without it, keeps the cost of Odoo.
- If the product is on several lines of the invoice at different costs, a partial credit note uses their average.
- If the invoice posted no cost, the value of the returned goods is corrected at the next stock closing.
- A credit note only for a price difference, with the product on its line and linked to the invoice, also takes
  back the cost, as Odoo does for standard and average cost. Use a line without the product.
- The value of the goods received back in stock comes from the return transfer, not from this module.
