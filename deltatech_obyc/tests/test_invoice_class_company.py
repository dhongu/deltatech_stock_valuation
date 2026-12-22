# © 2026 Deltatech
# See README.rst file on addons root folder for license details
#
# OBYC-011: clasa de evaluare a liniei de factură se citește în compania liniei,
# nu în compania curentă a mediului.

from odoo.tests import tagged

from .test_common import TestCommon


@tagged("post_install", "-at_install")
class TestInvoiceClassCompany(TestCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "OBYC Company B"})
        cls.class_y = cls.env["product.valuation.class"].create({"name": "Class Y", "code": "CY"})
        cls.account_b_income = (
            cls.env["account.account"]
            .with_company(cls.company_b)
            .create({"name": "B Income", "code": "BINC01", "account_type": "income"})
        )
        cls.account_b_receivable = (
            cls.env["account.account"]
            .with_company(cls.company_b)
            .create({"name": "B Receivable", "code": "BREC01", "account_type": "asset_receivable", "reconcile": True})
        )
        cls.account_b_valuation = (
            cls.env["account.account"]
            .with_company(cls.company_b)
            .create({"name": "B Valuation", "code": "BVAL01", "account_type": "asset_current"})
        )
        # clasa produsului: X în compania A (setată în test_common), Y în compania B
        cls.product.with_company(cls.company_b).valuation_class_id = cls.class_y
        cls.env["product.account.determination"].create(
            {
                "transaction_key": "stock_income",
                "valuation_class_id": cls.class_y.id,
                "company_id": cls.company_b.id,
                "acc_dest_id": cls.account_b_income.id,
                "acc_valuation_id": cls.account_b_valuation.id,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "OBYC Customer B"})
        cls.partner.with_company(cls.company_b).property_account_receivable_id = cls.account_b_receivable
        cls.journal_b = cls.env["account.journal"].create(
            {"name": "B Sales", "code": "BSL", "type": "sale", "company_id": cls.company_b.id}
        )

    def test_invoice_class_read_in_line_company(self):
        """Factura din B, recalculată din mediul A: se folosește clasa Y a lui B, nu X a lui A
        (pentru X nu există regulă în B și ar fi apărut RedirectWarning)."""
        invoice = (
            self.env["account.move"]
            .with_company(self.company_b)
            .create(
                {
                    "move_type": "out_invoice",
                    "invoice_date": "2026-01-01",
                    "partner_id": self.partner.id,
                    "journal_id": self.journal_b.id,
                    "invoice_line_ids": [
                        (0, 0, {"product_id": self.product.id, "quantity": 1.0, "price_unit": 10.0, "tax_ids": []})
                    ],
                }
            )
        )
        line = invoice.invoice_line_ids
        self.assertEqual(line.company_id, self.company_b)
        line.account_id = self.account_b_valuation
        line.with_company(self.company_a)._compute_account_id()
        self.assertEqual(line.account_id, self.account_b_income)
