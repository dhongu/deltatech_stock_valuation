# © 2025 Deltatech
# See README.rst file on addons root folder for license details

from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    valuation_class_id = fields.Many2one(
        "product.valuation.class",
        string="Valuation Class",
        company_dependent=True,
    )

    def _get_valuation_class(self):
        """Clasa de evaluare a produsului; dacă produsul nu are, cea a categoriei sau a părinților ei."""
        if not self:
            return self.env["product.valuation.class"]
        self.ensure_one()
        return self.valuation_class_id or self.categ_id._get_valuation_class()

    def _get_product_accounts(self):
        res = super()._get_product_accounts()
        valuation_class = self._get_valuation_class()
        if valuation_class:
            for key in res:
                res[key] = self.env["account.account"]
            transaction_key = self.env.context.get("transaction_key")
            if not self.env.context.get("transaction_key"):
                raise UserError(self.env._("Transaction key is not defined. Please set it in the context."))
            if transaction_key == "skip":
                return res
            if self.env.context.get("transaction_key"):
                transaction_key = self.env.context.get("transaction_key")
                account_modifier = self.env.context.get("account_modifier")
                valuation_area = self.env.context.get("valuation_area")

                _get_rule_account = self.env["product.account.determination"]._get_rule_account
                rule = _get_rule_account(
                    valuation_area=valuation_area,
                    valuation_class=valuation_class,
                    transaction_key=transaction_key,
                    account_modifier=account_modifier,
                    company=self.env.company,
                )
                if rule:
                    res["stock_valuation"] = rule.acc_valuation_id
                    res["income"] = rule.acc_src_id
                    res["expense"] = rule.acc_dest_id
                    res["stock_input"] = rule.acc_src_id
                    res["stock_output"] = rule.acc_dest_id
                else:
                    raise UserError(self.env._("No account found for the given valuation class and transaction key."))

        return res

    @api.onchange("is_storable", "categ_id", "valuation_class_id")
    def _onchange_obyc_missing_valuation_class(self):
        """OBYC-015: un produs stocabil cu evaluare automată și fără clasă de evaluare, într-o
        companie care folosește OBYC, nu primește note de stoc; doar avertisment, nu eroare."""
        self.ensure_one()
        company = self.env.company
        if not (self.is_storable and not self._get_valuation_class()):
            return None
        if self.with_company(company).valuation != "real_time":
            return None
        if not self.env["product.account.determination"].search_count([("company_id", "=", company.id)], limit=1):
            return None
        return {
            "warning": {
                "title": self.env._("Valuation class missing"),
                "message": self.env._(
                    "This storable product has automated valuation but no valuation class, "
                    "neither on the product nor on its category (or parent categories). "
                    "Company %(company)s uses account determination (OBYC), so its stock moves "
                    "will not generate stock journal entries. Set a valuation class.",
                    company=company.name,
                ),
            }
        }
