# © 2026 Deltatech
# See README.rst file on addons root folder for license details

from odoo import models
from odoo.exceptions import RedirectWarning


class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = "sale.advance.payment.inv"

    def _get_down_payment_account(self, product):
        """Contul liniei de avans pentru produsele OBYC (OBYC-008).

        Nucleul cere conturile produsului fără cheie de tranzacție, chiar dacă firma are
        cont de avans, iar `_get_product_accounts` oprește produsele cu clasă de evaluare.
        Cu `skip` conturile vin goale; contul de avans al firmei are oricum prioritate
        (`_prepare_down_payment_invoice_values`).

        Fără cont de avans pe firmă:
        - la firmele din România asistentul se oprește și trimite la setări: avansul se
          înregistrează pe 419, nu pe venituri;
        - la celelalte se folosește, ca în nucleu, contul de venit al produsului, adică cel
          din regula `stock_income`. Trebuie întors explicit: linia de avans nu are produs,
          deci cu cont gol ar primi cel mai frecvent cont al partenerului sau contul
          implicit al jurnalului."""
        # cheia se pune pe produs: vine din liniile comenzii, cu mediul lor, nu al wizardului
        account = super()._get_down_payment_account(product.with_context(transaction_key="skip"))
        company = self.company_id
        if account or company.downpayment_account_id:
            return account
        product = product.with_company(company)
        if not product._get_valuation_class():
            return account
        if company.account_fiscal_country_id.code == "RO":
            raise RedirectWarning(
                self.env._(
                    "Set the down payment account of the company %(company)s (419) to create down payment invoices.",
                    company=company.display_name,
                ),
                self.env.ref("account.action_account_config").id,
                self.env._("Go to the configuration"),
            )
        return self._obyc_get_income_account(product)

    def _obyc_get_income_account(self, product):
        """Contul de venit OBYC al produsului, ales ca pe linia facturii de vânzare
        (`account.move.line._compute_account_id`)."""
        company = self.company_id
        determination = self.env["product.account.determination"]
        valuation_class = product._get_valuation_class()
        account_modifier = self.env["account.modifier"]
        valuation_area = self._obyc_get_valuation_area(product)
        if company.use_valuation_area and not valuation_area and not product.is_storable:
            # nestocabil fără arie: regula fără arie, altfel contul standard de venit
            rule = determination.search(
                [
                    ("transaction_key", "=", "stock_income"),
                    ("account_modifier_id", "=", False),
                    ("valuation_class_id", "=", valuation_class.id),
                    ("valuation_area_id", "=", False),
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if not rule:
                return product.property_account_income_id or product.categ_id.property_account_income_categ_id
        else:
            rule = determination._get_rule_account(
                valuation_area=valuation_area,
                valuation_class=valuation_class,
                transaction_key="stock_income",
                account_modifier=account_modifier,
                company=company,
            )
        return rule.acc_dest_id or rule.acc_valuation_id

    def _obyc_get_valuation_area(self, product):
        """Aria livrărilor comenzii, dacă există, altfel aria implicită a firmei."""
        company = self.company_id
        if not company.use_valuation_area:
            return self.env["valuation.area"]
        order_lines = self.sale_order_ids.order_line.filtered(lambda line: line.product_id == product)
        stock_moves = order_lines.move_ids
        if stock_moves:
            return stock_moves[0]._get_valuation_area(raise_if_not_found=False)
        return company.valuation_area_id
