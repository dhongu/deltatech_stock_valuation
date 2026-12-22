# © 2026 Deltatech
# See README.rst file on addons root folder for license details
#
# OBYC-012: notele de stoc din jurnalul propriu al ariei se grupează pe partener contabil,
# ca în nucleu, când mai multe transferuri se validează împreună.

from odoo import Command
from odoo.tests import tagged

from .test_nc_generation import TestNCGeneration


@tagged("post_install", "-at_install")
class TestBatchPartnerGrouping(TestNCGeneration):
    def _make_picking(self, partner, qty=5.0):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.picking_type_in.id,
                "partner_id": partner.id,
                "location_id": self.supplier_location.id,
                "location_dest_id": self.stock_location.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": qty,
                            "product_uom": self.product.uom_id.id,
                            "location_id": self.supplier_location.id,
                            "location_dest_id": self.stock_location.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids._set_quantity_done(qty)
        return picking

    def _validate_batch(self, pickings):
        result = pickings.with_context(demo_mode=True).button_validate()
        if isinstance(result, dict) and result.get("res_model") == "stock.immediate.transfer":
            self.env[result["res_model"]].browse(result["res_id"]).process()

    def test_batch_different_partners_separate_entries(self):
        """Doi parteneri comerciali diferiți, același jurnal al ariei: două note, fiecare cu partenerul lui."""
        p1 = self.env["res.partner"].create({"name": "OBYC Supplier 1"})
        p2 = self.env["res.partner"].create({"name": "OBYC Supplier 2"})
        pick1, pick2 = self._make_picking(p1), self._make_picking(p2)
        self._validate_batch(pick1 | pick2)
        nc1, nc2 = pick1.move_ids.account_move_id, pick2.move_ids.account_move_id
        self.assertTrue(nc1 and nc2)
        self.assertNotEqual(nc1, nc2)
        self.assertEqual(nc1.partner_id, p1)
        self.assertEqual(nc2.partner_id, p2)
        self.assertEqual(nc1.journal_id, self.stock_journal)

    def test_batch_same_commercial_partner_one_entry(self):
        """Contacte ale aceluiași partener comercial: o singură notă."""
        parent = self.env["res.partner"].create({"name": "OBYC Supplier Parent"})
        c1 = self.env["res.partner"].create({"name": "Contact 1", "parent_id": parent.id})
        c2 = self.env["res.partner"].create({"name": "Contact 2", "parent_id": parent.id})
        pick1, pick2 = self._make_picking(c1), self._make_picking(c2)
        self._validate_batch(pick1 | pick2)
        self.assertEqual(pick1.move_ids.account_move_id, pick2.move_ids.account_move_id)
        self.assertEqual(pick1.move_ids.account_move_id.partner_id, parent)
