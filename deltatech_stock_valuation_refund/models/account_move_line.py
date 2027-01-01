# ©  2027 Terrabit
# See README.rst file on addons root folder for license details

from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _get_cogs_value(self):
        """A credit note takes back the cost of goods sold of the invoice it reverses.

        Core does it only for the standard and average cost. A FIFO product is valued again, from
        the stock moves of the order or, without a link to the order, from the layers of today.
        Core puts the sign of the credit note.
        """
        invoiced = self._refund_cost_invoiced_lines()
        quantity = sum(
            line.product_uom_id._compute_quantity(line.quantity, line.product_id.uom_id, round=False)
            for line in invoiced
        )
        if not quantity:
            return super()._get_cogs_value()
        # the other line of each pair is on the stock account; the sign stays, because an invoice
        # that corrects an earlier estimate can post a negative cost
        expense = invoiced.move_id.line_ids.filtered(
            lambda line: line.display_type == "cogs"
            and line.cogs_origin_id in invoiced
            and line.account_id.internal_group != "asset"
        )
        # the average of the lines: a complete credit note takes back exactly what was posted
        return sum(expense.mapped("balance")) / quantity

    def _refund_cost_invoiced_lines(self):
        """The lines of the reversed invoice with the product of this credit note line."""
        self.ensure_one()
        invoice = self.move_id.reversed_entry_id
        if self.move_id.move_type != "out_refund" or not self.product_id or invoice.move_type != "out_invoice":
            return self.browse()
        return invoice.invoice_line_ids.filtered(
            lambda line: line.product_id == self.product_id and line.quantity > 0 and line.parent_state == "posted"
        )
