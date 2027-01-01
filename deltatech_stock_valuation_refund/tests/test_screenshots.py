# ©  2027 Terrabit
# See README.rst file on addons root folder for license details
#
# Capturile pentru fișa consultant (RO) și pentru readme/USAGE.md (EN), pe planul de conturi RO.
#
# Seed determinist: un produs FIFO recepționat la 40 lei, vândut (2 buc.) și facturat, apoi
# recepționat din nou la 55 lei. Clientul întoarce o bucată.
#
# Rulare:
#   .venv/bin/python odoo/odoo-bin -c odoo.conf -d test20 \
#       -i l10n_ro,deltatech_stock_valuation_refund,deltatech_doc_screenshots \
#       --test-tags=fise_screenshots --stop-after-init --http-port=8170
import unittest

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

try:
    from odoo.addons.deltatech_doc_screenshots.tests.screenshot_case import ScreenshotCase
except ImportError:
    ScreenshotCase = None


# without the Sales app, the product and the quantity are hidden on the invoice lines
SHOW_COLUMNS_JS = """
    async () => {
        const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        const list = ".o_field_widget[name='invoice_line_ids']";
        for (const name of ["product_id", "quantity"]) {
            if (document.querySelector(`${list} th[data-name='${name}']`)) { continue; }
            document.querySelector(`${list} .o_optional_columns_dropdown button`).click();
            await pause(400);
            document.querySelector(`.o-dropdown--menu input[name='${name}']`)?.click();
            await pause(400);
            document.body.click();
            await pause(400);
        }
    }
"""


@tagged("-at_install", "post_install", "fise_screenshots")
class TestRefundCostScreenshots(AccountTestInvoicingCommon, ScreenshotCase or object):
    screenshots_module = "deltatech_stock_valuation_refund"

    @classmethod
    @AccountTestInvoicingCommon.setup_country("ro")
    def setUpClass(cls):
        if ScreenshotCase is None:
            raise unittest.SkipTest("deltatech_doc_screenshots indisponibil")
        super().setUpClass()
        cls.prepare_ro_company(name="Magazin Demo SRL")
        env = cls.env
        company = env.company
        env.ref("base.user_admin").write({"company_ids": [(4, company.id)], "company_id": company.id})
        goods_account = env["account.account"].search(
            [("code", "=like", "371%"), ("company_ids", "in", company.ids)], limit=1
        )
        category = env["product.category"].create(
            {
                "name": "Mărfuri FIFO",
                "property_cost_method": "fifo",
                "property_valuation": "real_time",
                "property_stock_valuation_account_id": goods_account.id,
            }
        )
        cls.warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
        cls.product = env["product.product"].create(
            {
                "name": "Lumânare parfumată",
                "is_storable": True,
                "categ_id": category.id,
                "taxes_id": [Command.set(company.account_sale_tax_id.ids)],
            }
        )
        stock = cls.warehouse.lot_stock_id
        cls._move(env.ref("stock.stock_location_suppliers"), stock, 4, 40.0)
        cls.invoice = cls._invoice("Client Demo SRL")
        credited = cls._invoice("Magazin Exemplu SRL")
        cls._move(stock, env.ref("stock.stock_location_customers"), 4)
        cls._move(env.ref("stock.stock_location_suppliers"), stock, 10, 55.0)
        cls.draft = cls._credit_note(cls.invoice)
        cls.posted = cls._credit_note(credited)
        cls.posted.action_post()
        env.flush_all()

    @classmethod
    def _move(cls, source, destination, quantity, cost=None):
        move = cls.env["stock.move"].create(
            {
                "product_id": cls.product.id,
                "product_uom_qty": quantity,
                "location_id": source.id,
                "location_dest_id": destination.id,
            }
        )
        move._action_confirm()
        move.quantity = quantity
        move.picked = True
        move._action_done()
        if cost:
            move.value_manual = quantity * cost

    @classmethod
    def _invoice(cls, customer):
        """Two pieces, invoiced at the cost of the first receipt."""
        partner = cls.env["res.partner"].create(
            {"name": customer, "city": "Cluj-Napoca", "country_id": cls.env.ref("base.ro").id}
        )
        invoice = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create({"product_id": cls.product.id, "quantity": 2, "price_unit": 100.0})
                ],
            }
        )
        invoice.action_post()
        return invoice

    @classmethod
    def _credit_note(cls, invoice):
        """One of the two pieces came back."""
        reversal = (
            cls.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"journal_id": invoice.journal_id.id, "reason": "Retur marfă"})
        )
        credit_note = cls.env["account.move"].browse(reversal.refund_moves()["res_id"])
        credit_note.invoice_line_ids.quantity = 1
        return credit_note

    def test_cost_on_the_captures(self):
        """The captures show the cost of the invoice (40), not the one of today (55)."""
        cogs = self.posted.line_ids.filtered(lambda line: line.display_type == "cogs")
        self.assertEqual({abs(line.balance) for line in cogs}, {40.0})

    def _shots(self, journal_tab="Journal Items"):
        invoice = f"id={self.invoice.id}&model=account.move&view_type=form"
        return [
            {
                "url": invoice,
                "name": "01_factura.png",
                "wait": ".o_form_view",
                "eval": SHOW_COLUMNS_JS,
                "highlight": ["button[name='action_reverse']"],
                "settle": 2000,
            },
            {
                "url": invoice,
                "name": "02_fereastra_stornare.png",
                "wait": ".o_form_view",
                "eval": SHOW_COLUMNS_JS,
                "click_btn": "button[name='action_reverse']",
                "wait_after": ".modal-dialog",
                "highlight": [".modal-dialog div[name='reason']", ".modal-dialog button[name='refund_moves']"],
                "settle": 2000,
            },
            {
                "url": f"id={self.draft.id}&model=account.move&view_type=form",
                "name": "03_cantitati.png",
                "wait": ".o_form_view",
                "eval": SHOW_COLUMNS_JS,
                "highlight": [
                    "div[name='invoice_line_ids'] td[name='quantity']",
                    ".o_statusbar_buttons button[name='action_post']:visible",
                ],
                "settle": 2000,
            },
            self.account_move_shot(self.posted, "04_elemente_jurnal.png", click_tab=journal_tab),
        ]

    def test_capture_fise(self):
        self.capture_screenshots(self._shots("Elemente de jurnal"))

    def test_capture_usage(self):
        self.capture_screenshots(self._shots(), lang="en_US")
