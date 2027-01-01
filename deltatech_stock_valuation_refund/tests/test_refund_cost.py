# ©  2027 Terrabit
# See README.rst file on addons root folder for license details

from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.stock_account.tests.common import TestStockValuationCommon


@tagged("post_install", "-at_install")
class TestRefundCost(TestStockValuationCommon):
    _test_user_groups = (
        "stock.group_stock_manager",  # the receipts and deliveries of the FIFO layers
        "product.group_product_manager",  # the cost of the product is changed between the documents
        "account.group_account_invoice",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "Refund customer"})
        cls.fifo = cls._valued_product("Candle FIFO", "fifo")

    @classmethod
    def _valued_product(cls, name, cost_method):
        category = cls.env["product.category"].create(
            {"name": name, "property_cost_method": cost_method, "property_valuation": "real_time"}
        )
        return cls.env["product.product"].create(
            {"name": name, "is_storable": True, "categ_id": category.id, "standard_price": 40.0, "taxes_id": False}
        )

    def _invoice(self, product, quantity=2):
        return self._create_invoice(product, quantity, 100.0, partner_id=self.customer.id)

    def _expense(self, moves):
        """What the entries put on the expense: positive on an invoice, negative on a credit note."""
        lines = moves.line_ids.filtered(lambda line: line.display_type == "cogs")
        return sum(lines.filtered(lambda line: line.account_id.account_type.startswith("expense")).mapped("balance"))

    def test_cost_of_the_invoice(self):
        """The credit note takes back the cost of the invoice, not the one of today, for every cost method."""
        for cost_method in ("fifo", "average", "standard"):
            with self.subTest(cost_method=cost_method):
                product = self._valued_product(f"Candle {cost_method}", cost_method)
                invoice = self._invoice(product)
                self.assertAlmostEqual(self._expense(invoice), 80.0)
                product.standard_price = 55.0
                self.assertAlmostEqual(self._expense(self._refund(invoice)), -80.0)

    def test_fifo_receipts(self):
        """The goods were invoiced from the layer of 40; the layer in stock today costs 55."""
        product = self._valued_product("Candle layers", "fifo")
        self._make_in_move(product, 2, 40.0)
        invoice = self._invoice(product)
        self.assertAlmostEqual(self._expense(invoice), 80.0)
        self._make_out_move(product, 2)
        self._make_in_move(product, 10, 55.0)
        self.assertAlmostEqual(self._expense(self._refund(invoice)), -80.0)

    def test_part_of_the_quantity(self):
        """Half of the quantity takes back half of the cost, and so does the other half."""
        invoice = self._invoice(self.fifo)
        self.fifo.standard_price = 55.0
        for _index in range(2):
            credit_note = self._refund(invoice, post=False)
            credit_note.invoice_line_ids.quantity = 1
            credit_note.action_post()
            self.assertAlmostEqual(self._expense(credit_note), -40.0)

    def test_another_unit(self):
        """An invoice in dozens, credited in units."""
        invoice = self._create_invoice(
            self.fifo, 1, 1200.0, partner_id=self.customer.id, product_uom=self.env.ref("uom.product_uom_dozen")
        )
        self.assertAlmostEqual(self._expense(invoice), 480.0)
        self.fifo.standard_price = 55.0
        credit_note = self._create_credit_note(
            self.fifo, 3, 100.0, partner_id=self.customer.id, reversed_entry_id=invoice.id
        )
        self.assertAlmostEqual(self._expense(credit_note), -120.0)

    def test_two_lines_of_one_product(self):
        """Two lines posted at different costs: the complete credit note takes back their total."""
        self._make_in_move(self.fifo, 1, 40.0)
        self._make_in_move(self.fifo, 10, 55.0)
        invoice = self._create_invoice(self.fifo, 1, 100.0, post=False, partner_id=self.customer.id)
        invoice.invoice_line_ids = [
            Command.create({"product_id": self.fifo.id, "quantity": 3, "price_unit": 90.0, "tax_ids": False})
        ]
        invoice.action_post()
        posted = self._expense(invoice)
        self.assertGreater(posted, 0)
        self.fifo.standard_price = 70.0
        self.assertAlmostEqual(self._expense(self._refund(invoice)), -posted)

    def test_cost_corrected_in_a_locked_period(self):
        """The period of the invoice is closed, so core books the correction of its cost apart."""
        past = fields.Date.today() - timedelta(days=40)
        invoice = self._create_invoice(self.fifo, 2, 100.0, partner_id=self.customer.id, invoice_date=past)
        self.env.company.sudo().sale_lock_date = past
        self.fifo.standard_price = 50.0
        vals_list = invoice.line_ids.filtered(lambda line: line.display_type == "cogs")._set_cogs()
        correction = (
            self.env["account.move"]
            .sudo()
            .create(
                {
                    "journal_id": self.env.company.account_stock_journal_id.id,
                    "line_ids": [Command.create(vals) for vals in vals_list],
                }
            )
        )
        correction.action_post()
        self.assertAlmostEqual(self._expense(invoice + correction), 100.0)
        self.fifo.standard_price = 55.0
        self.assertAlmostEqual(self._expense(self._refund(invoice)), -100.0)

    def test_invoice_without_cost(self):
        """An invoice that posted no cost has none to take back."""
        self.fifo.standard_price = 0.0
        invoice = self._invoice(self.fifo)
        self.assertFalse(invoice.line_ids.filtered(lambda line: line.display_type == "cogs"))
        self.fifo.standard_price = 55.0
        self.assertAlmostEqual(self._expense(self._refund(invoice)), 0.0)

    def test_without_the_invoice(self):
        """Not linked to an invoice, or for a product that is not on it: the standard cost of Odoo."""
        other = self._valued_product("Candle other", "fifo")
        invoice = self._invoice(other)
        self.fifo.standard_price = 55.0
        for reversed_entry in (False, invoice.id):
            with self.subTest(reversed_entry=reversed_entry):
                credit_note = self._create_credit_note(
                    self.fifo, 2, 100.0, partner_id=self.customer.id, reversed_entry_id=reversed_entry
                )
                line = credit_note.invoice_line_ids
                self.assertFalse(line._refund_cost_invoiced_lines())
                self.assertAlmostEqual(abs(self._expense(credit_note)), 110.0)
