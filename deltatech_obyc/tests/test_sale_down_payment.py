# © 2026 Deltatech
# See README.rst file on addons root folder for license details
#
# OBYC-008: factura de avans din comanda de vânzare, pentru produse cu clasă de evaluare.

from odoo import Command
from odoo.exceptions import RedirectWarning
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class DownPaymentCommon(AccountTestInvoicingCommon):
    # testele din DownPaymentCases rulează pe ambele planuri de conturi
    allow_inherited_tests_method = True

    @classmethod
    def get_default_groups(cls):
        return super().get_default_groups() | cls.env.ref("sales_team.group_sale_manager")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.tax = cls.company_data["default_tax_sale"]
        cls.account_advance = cls._advance_account()
        cls.account_income = cls.env["account.account"].create(
            {"name": "OBYC Income", "code": "707991", "account_type": "income"}
        )
        cls.company.downpayment_account_id = cls.account_advance
        cls.valuation_class = cls.env["product.valuation.class"].create({"name": "DP Class", "code": "DPC"})
        cls.valuation_area = cls.env["valuation.area"].create(
            {"name": "DP Area", "code": "DPA", "company_id": cls.company.id}
        )
        cls.company.write({"use_valuation_area": True, "valuation_area_id": cls.valuation_area.id})
        cls.rule_income = cls.env["product.account.determination"].create(
            {
                "transaction_key": "stock_income",
                "valuation_class_id": cls.valuation_class.id,
                "valuation_area_id": cls.valuation_area.id,
                "company_id": cls.company.id,
                "acc_dest_id": cls.account_income.id,
            }
        )
        cls.product_obyc = cls._product("OBYC product", valuation_class_id=cls.valuation_class.id)
        cls.product_standard = cls._product("Standard product")
        cls.customer = cls.env["res.partner"].create({"name": "DP Customer"})

    @classmethod
    def _advance_account(cls):
        return cls.env["account.account"].create(
            {"name": "Customer advances", "code": "419991", "account_type": "liability_current"}
        )

    @classmethod
    def _product(cls, name, **values):
        return cls.env["product.product"].create(
            {
                "name": name,
                "is_storable": True,
                "invoice_policy": "order",
                "list_price": 1000.0,
                "taxes_id": [Command.set(cls.tax.ids)],
                **values,
            }
        )

    def _order(self, *products):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    Command.create({"product_id": product.id, "product_uom_qty": 1.0, "price_unit": 1000.0})
                    for product in products
                ],
            }
        )
        order.action_confirm()
        return order

    def _wizard_invoice(self, order, user=None, **values):
        wizard = self.env["sale.advance.payment.inv"].with_user(user or self.env.user)
        wizard = wizard.with_context(active_model="sale.order", active_ids=order.ids).create(values)
        invoice = wizard._create_invoices(wizard.sale_order_ids).sudo()
        invoice.action_post()
        return invoice

    def _percentage(self, order, **kwargs):
        return self._wizard_invoice(order, advance_payment_method="percentage", amount=30.0, **kwargs)

    def _final(self, order):
        return self._wizard_invoice(order, advance_payment_method="delivered")

    def _balance(self, invoices, account):
        return sum(invoices.line_ids.filtered(lambda line: line.account_id == account).mapped("balance"))

    def _tax_balance(self, invoices):
        return sum(invoices.line_ids.filtered("tax_line_id").mapped("balance"))

    def _check_flow(self, order, down_payment, advance, total):
        """Avansul stă pe contul de avans, iar factura finală îl închide (bază și TVA)."""
        rate = self.tax.amount / 100.0
        self.assertEqual(
            down_payment.line_ids.filtered(lambda line: line.display_type == "product").account_id,
            self.account_advance,
        )
        self.assertAlmostEqual(self._balance(down_payment, self.account_advance), -advance)
        self.assertAlmostEqual(self._tax_balance(down_payment), -advance * rate)
        final = self._final(order)
        self.assertAlmostEqual(self._balance(final, self.account_advance), advance)
        self.assertAlmostEqual(self._balance(down_payment | final, self.account_advance), 0.0)
        self.assertAlmostEqual(final.amount_untaxed, total - advance)
        self.assertAlmostEqual(self._tax_balance(down_payment | final), -total * rate)
        return final


class DownPaymentCases:
    def test_percentage(self):
        order = self._order(self.product_obyc)
        final = self._check_flow(order, self._percentage(order), advance=300.0, total=1000.0)
        self.assertAlmostEqual(self._balance(final, self.account_income), -1000.0)

    def test_fixed_amount(self):
        order = self._order(self.product_obyc)
        fixed_amount = 200.0 * (1 + self.tax.amount / 100.0)
        down_payment = self._wizard_invoice(order, advance_payment_method="fixed", fixed_amount=fixed_amount)
        self.assertAlmostEqual(down_payment.amount_total, fixed_amount)
        final = self._check_flow(order, down_payment, advance=200.0, total=1000.0)
        self.assertAlmostEqual(self._balance(final, self.account_income), -1000.0)

    def test_mixed_order(self):
        """Comandă mixtă, în ambele ordini: contul liniei de avans vine de la primul produs."""
        standard_income = self.product_standard.product_tmpl_id.get_product_accounts()["income"]
        self.assertNotEqual(standard_income, self.account_income)
        for products in (
            (self.product_obyc, self.product_standard),
            (self.product_standard, self.product_obyc),
        ):
            with self.subTest(first=products[0].name):
                order = self._order(*products)
                final = self._check_flow(order, self._percentage(order), advance=600.0, total=2000.0)
                self.assertAlmostEqual(self._balance(final, self.account_income), -1000.0)
                self.assertAlmostEqual(self._balance(final, standard_income), -1000.0)


@tagged("post_install", "-at_install")
class TestSaleDownPayment(DownPaymentCases, DownPaymentCommon):
    def test_no_company_account(self):
        """Fără cont de avans pe firmă: contul de venit din regula `stock_income`, ca la
        produsele standard, nu cel mai frecvent cont al partenerului."""
        self.company.downpayment_account_id = False
        other_account = self.company_data["default_account_revenue"].copy({"code": "708991"})
        for _index in range(3):
            self.env["account.move"].create(
                {
                    "move_type": "out_invoice",
                    "partner_id": self.customer.id,
                    "invoice_date": "2026-01-15",
                    "invoice_line_ids": [
                        Command.create({"name": "Other", "price_unit": 10.0, "account_id": other_account.id})
                    ],
                }
            ).action_post()
        order = self._order(self.product_obyc)
        down_payment = self._percentage(order)
        self.assertAlmostEqual(self._balance(down_payment, self.account_income), -300.0)
        final = self._final(order)
        self.assertAlmostEqual(self._balance(down_payment | final, self.account_income), -1000.0)

    def test_no_company_account_no_rule(self):
        """Fără cont de avans și fără regulă de venit: trimitere la configurare, ca pe factură."""
        self.company.downpayment_account_id = False
        self.rule_income.unlink()
        with self.assertRaises(RedirectWarning):
            self._percentage(self._order(self.product_obyc))

    def test_company_account_no_rule(self):
        """Cu cont de avans pe firmă, avansul nu cere regula de venit."""
        self.rule_income.unlink()
        down_payment = self._percentage(self._order(self.product_obyc))
        self.assertAlmostEqual(self._balance(down_payment, self.account_advance), -300.0)

    def test_no_company_account_service_without_area(self):
        """Serviciu cu clasă, firmă fără arie implicită: regula fără arie, altfel contul standard."""
        self.company.write({"downpayment_account_id": False, "valuation_area_id": False})
        standard_income = self.company_data["default_account_revenue"].copy({"code": "704991"})
        service = self._product(
            "OBYC service",
            type="service",
            is_storable=False,
            valuation_class_id=self.valuation_class.id,
            property_account_income_id=standard_income.id,
        )
        down_payment = self._percentage(self._order(service))
        self.assertAlmostEqual(self._balance(down_payment, standard_income), -300.0)
        self.rule_income.copy({"valuation_area_id": False})
        down_payment = self._percentage(self._order(service))
        self.assertAlmostEqual(self._balance(down_payment, self.account_income), -300.0)

    def test_warehouse_area(self):
        """Fără cont de avans pe firmă, regula se alege după aria depozitului din livrare."""
        self.company.downpayment_account_id = False
        order = self._order(self.product_obyc)
        area = self.env["valuation.area"].create({"name": "WH Area", "code": "WHA", "company_id": self.company.id})
        account = self.account_income.copy({"code": "707992"})
        self.rule_income.copy({"valuation_area_id": area.id, "acc_dest_id": account.id})
        order.warehouse_id.valuation_area_id = area
        self.assertEqual(order.order_line.move_ids._get_valuation_area(), area)
        self.assertAlmostEqual(self._balance(self._percentage(order), account), -300.0)

    def test_salesperson(self):
        """Vânzătorul, fără drepturi contabile, creează factura de avans."""
        user = self.env["res.users"].create(
            {
                "name": "DP Salesperson",
                "login": "dp_salesperson",
                "company_id": self.company.id,
                "company_ids": [Command.set(self.company.ids)],
                "group_ids": [Command.set(self.env.ref("sales_team.group_sale_salesman_all_leads").ids)],
            }
        )
        for account in (self.account_advance, self.env["account.account"]):
            with self.subTest(company_account=bool(account)):
                self.company.downpayment_account_id = account
                down_payment = self._percentage(self._order(self.product_obyc), user=user)
                self.assertAlmostEqual(self._balance(down_payment, account or self.account_income), -300.0)


@tagged("post_install", "-at_install")
class TestSaleDownPaymentRo(DownPaymentCases, DownPaymentCommon):
    """Planul RO, cu TVA: 4111 = 419 + 4427, închis de factura finală."""

    @classmethod
    @AccountTestInvoicingCommon.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()

    @classmethod
    def _advance_account(cls):
        return cls.env["account.account"].search(
            [("code", "=like", "419%"), ("company_ids", "in", cls.env.company.ids)], limit=1
        )

    def test_vat_account(self):
        self.assertTrue(self.tax.amount)
        self.assertEqual(self.account_advance.code[:3], "419")
        down_payment = self._percentage(self._order(self.product_obyc))
        tax_line = down_payment.line_ids.filtered("tax_line_id")
        self.assertEqual(tax_line.account_id.code[:4], "4427")

    def test_no_company_account(self):
        """Firmă din România fără cont de avans: trimitere la setări, nu avans pe venituri."""
        self.company.downpayment_account_id = False
        order = self._order(self.product_obyc)
        with self.assertRaises(RedirectWarning) as error:
            self._percentage(order)
        self.assertEqual(error.exception.args[1], self.env.ref("account.action_account_config").id)
        self.assertFalse(order.invoice_ids)
