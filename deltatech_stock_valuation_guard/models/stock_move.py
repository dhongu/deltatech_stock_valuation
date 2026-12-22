from odoo import models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class StockMove(models.Model):
    _inherit = "stock.move"

    def _action_done(self, cancel_backorder=False):
        self._valuation_guard_check()
        return super()._action_done(cancel_backorder=cancel_backorder)

    def _valuation_guard_skip(self):
        """Extension point: moves validated outside the user's hands (e.g. a POS order) are not blocked."""
        self.ensure_one()
        return False

    def _valuation_guard_out_costs(self, product):
        """Unit costs the outgoing move will be valued with, as (name, cost) pairs.

        A lot-valued product is valued per lot, with the cost of the lot (the cost of the product
        for a line without lot); any other product, with the cost of the product.
        """
        self.ensure_one()
        if not product.lot_valuated:
            return [(product.display_name, product.standard_price)]
        costs = []
        for line in self.move_line_ids:
            lot = line.lot_id.with_company(self.company_id)
            if lot:
                costs.append((f"{product.display_name} [{lot.name}]", lot.standard_price))
            else:
                costs.append((product.display_name, product.standard_price))
        return costs or [(product.display_name, product.standard_price)]

    def _valuation_guard_check(self):
        if self.env.context.get("skip_valuation_guard"):
            return
        errors = []
        for move in self:
            company = move.company_id
            if not company.valuation_guard_zero_cost or move.state in ("done", "cancel"):
                continue
            if not move.product_id.is_storable or move._valuation_guard_skip():
                continue
            product = move.product_id.with_company(company)
            rounding = company.currency_id.rounding
            # never coarser than the unit cost can be held: a real cost of 0.001 is a cost
            cost_digits = max(self.env["decimal.precision"].precision_get("Product Price"), 6)
            if move._is_in():
                # the value the move will get at validation: bill, purchase order, return or cost
                value = move.with_company(company).sudo()._get_value()
                if float_compare(value, 0.0, precision_rounding=rounding) <= 0:
                    errors.append(
                        self.env._("%(product)s enters the stock with no value", product=product.display_name)
                    )
            elif move._is_out():
                # the unit cost is compared at its own precision, not at the currency rounding
                for name, cost in move._valuation_guard_out_costs(product):
                    if float_compare(cost, 0.0, precision_digits=cost_digits) <= 0:
                        errors.append(self.env._("%(product)s has no cost", product=name))
        if errors:
            raise UserError(
                self.env._(
                    "These stock moves would carry no value:\n%(lines)s\n\n"
                    "Set the cost of the product, or the price on the purchase order, before validating.",
                    lines="\n".join(f"- {e}" for e in errors),
                )
            )
