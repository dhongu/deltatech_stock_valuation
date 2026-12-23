# ©  2026 Deltatech
#              Dorin Hongu <dhongu(@)gmail(.)com>
# See README.rst file on addons root folder for license details

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from ..models.product_valuation import _PARAM_COMPANY, _PARAM_STEP


@tagged("post_install", "-at_install", "deltatech_stock_valuation")
class TestRecomputeNoAccounts(AccountTestInvoicingCommon):
    """Recalculul pe o companie fără niciun cont de evaluare a stocului (SV-013)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.valuation_area_level = "company"
        cls.company.set_stock_valuation_at_company_level()
        categories = cls.env["product.category"].search([("property_stock_valuation_account_id", "!=", False)])
        categories.property_stock_valuation_account_id = False
        cls.env["account.account"].search([("is_for_stock_valuation", "=", True)]).is_for_stock_valuation = False
        cls.history = cls.env["product.valuation.history"].create(
            {
                "product_id": cls.product_a.id,
                "valuation_area_id": cls.company.valuation_area_id.id,
                "account_id": cls.company_data["default_account_assets"].id,
                "company_id": cls.company.id,
                "month": fields.Date.today().strftime("%Y%m"),
            }
        )

    def test_full_recompute_keeps_history(self):
        History = self.env["product.valuation.history"]
        self.assertFalse(self.env["account.account"].search([("is_for_stock_valuation", "=", True)]))
        with self.assertLogs("odoo.addons.deltatech_stock_valuation", level="WARNING"):
            History._recompute_all_amount()
        self.assertTrue(self.history.exists())

    def test_background_cycle_ends(self):
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(_PARAM_STEP, "1")
        ICP.set_param(_PARAM_COMPANY, str(self.company.id))
        for _i in range(7):
            self.env["product.valuation.history"]._auto_refresh_step()
        self.assertEqual(ICP.get_param(_PARAM_STEP), "1")
        self.assertFalse(ICP.get_param(_PARAM_COMPANY))
        self.assertTrue(self.history.exists())

    def test_settings_actions_explain_configuration(self):
        settings = self.env["res.config.settings"].create({})
        for method in ("refresh_stock_valuation", "action_recompute_in_background", "start_auto_refresh"):
            with self.subTest(method=method), self.assertRaisesRegex(UserError, "stock valuation account"):
                getattr(settings, method)()
