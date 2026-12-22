# © 2026 Deltatech
# See README.rst file on addons root folder for license details
#
# OBYC-015: avertisment la produs stocabil fără clasă și copierea regulilor unei clase
# de pe o arie pe alte arii.

from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_common import TestCommon


@tagged("post_install", "-at_install")
class TestRulesCopyAndWarning(TestCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.area_b = cls.env["valuation.area"].create({"name": "Area B", "code": "AB"})
        cls.rules = cls.env["product.account.determination"]
        for key in ("stock_receipt", "stock_delivery"):
            cls.rules |= cls.rules.create(
                {
                    "transaction_key": key,
                    "valuation_class_id": cls.valuation_class.id,
                    "valuation_area_id": cls.valuation_area.id,
                    "company_id": cls.env.company.id,
                    "acc_src_id": cls.account_src.id,
                    "acc_valuation_id": cls.account_valuation.id,
                }
            )

    def _wizard(self):
        return self.env["product.account.determination.copy"].create(
            {
                "valuation_class_id": self.valuation_class.id,
                "source_area_id": self.valuation_area.id,
                "target_area_ids": [(6, 0, self.area_b.ids)],
            }
        )

    def test_copy_creates_missing_rules_only(self):
        wizard = self._wizard()
        self.assertIn("Area B", wizard.preview)
        wizard.action_copy()
        copied = self.rules.search([("valuation_area_id", "=", self.area_b.id)])
        self.assertEqual(set(copied.mapped("transaction_key")), {"stock_receipt", "stock_delivery"})
        self.assertEqual(copied.acc_valuation_id, self.account_valuation)
        # a doua rulare e idempotentă: nu duplică regulile
        wizard = self._wizard()
        wizard.action_copy()
        self.assertEqual(self.rules.search_count([("valuation_area_id", "=", self.area_b.id)]), 2)

    def test_copy_without_source_rules_raises(self):
        wizard = self._wizard()
        wizard.source_area_id = self.area_b
        wizard.target_area_ids = self.valuation_area
        with self.assertRaises(UserError):
            wizard.action_copy()

    def test_warning_storable_without_class(self):
        self.product_category.property_valuation = "real_time"
        template = self.product.product_tmpl_id
        template.valuation_class_id = False
        result = template._onchange_obyc_missing_valuation_class()
        self.assertTrue(result and result.get("warning"))
        # cu clasă pe categorie nu mai avertizează
        self.product_category.valuation_class_id = self.valuation_class
        self.assertFalse(template._onchange_obyc_missing_valuation_class())

    def test_copy_rejects_area_of_another_company(self):
        other_company = self.env["res.company"].create({"name": "OBYC Other Company"})
        other_area = self.env["valuation.area"].create({"name": "Other", "code": "OT", "company_id": other_company.id})
        with self.assertRaises(UserError):
            self.env["product.account.determination.copy"].create(
                {
                    "valuation_class_id": self.valuation_class.id,
                    "source_area_id": self.valuation_area.id,
                    "target_area_ids": [(6, 0, other_area.ids)],
                }
            )
