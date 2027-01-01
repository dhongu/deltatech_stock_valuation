# ©  2027 Terrabit
# See README.rst file on addons root folder for license details

from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _get_cogs_value(self):
        """A credit note takes back the cost of goods sold of the invoice it reverses.

        Core values the credit note again, for every cost method: from the stock moves of the
        order or, without a link to the order, from the cost of today. Core puts the sign of the
        credit note.
        """
        invoiced = self._refund_cost_invoiced_lines()
        quantity = sum(
            line.product_uom_id._compute_quantity(line.quantity, line.product_id.uom_id, round=False)
            for line in invoiced
        )
        if not quantity:
            return super()._get_cogs_value()
        # not only the entry of the invoice: when its period is locked, core books the correction
        # of its cost in a separate entry. The other line of each pair is on the stock account.
        expense = self.env["account.move.line"].search(
            [("cogs_origin_id", "in", invoiced.ids), ("parent_state", "=", "posted")]
        )
        expense = expense.filtered(lambda line: line.account_id.internal_group != "asset")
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
