from datetime import timedelta

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestStockReclassification(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        Account = cls.env["account.account"]
        cls.acc_a = Account.create({"name": "Reclass A", "code": "991001", "account_type": "asset_current"})
        cls.acc_b = Account.create({"name": "Reclass B", "code": "991002", "account_type": "asset_current"})
        cls.acc_c = Account.create({"name": "Reclass C", "code": "991003", "account_type": "expense"})
        cls.journal = cls.env["account.journal"].create({"name": "Reclass test", "code": "RCT", "type": "general"})
        cls.rule = cls.env["stock.reclassification.rule"].create(
            {"account_src_id": cls.acc_a.id, "account_dest_id": cls.acc_b.id}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Reclass Product", "is_storable": True, "standard_price": 10.0}
        )
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.sub = cls.env["stock.location"].create({"name": "Reclass Sub", "location_id": cls.stock.id})
        cls.outside = cls.env["stock.location"].create({"name": "Fixed assets", "usage": "inventory"})
        cls.supplier = cls.env.ref("stock.stock_location_suppliers")

    def _receive(self, product, qty, lot=None):
        move_line_vals = []
        if lot:
            move_line_vals = [
                Command.create(
                    {
                        "product_id": product.id,
                        "uom_id": product.uom_id.id,
                        "location_id": self.supplier.id,
                        "location_dest_id": self.stock.id,
                        "lot_id": lot.id,
                        "quantity": qty,
                    }
                )
            ]
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "uom_id": product.uom_id.id,
                "location_id": self.supplier.id,
                "location_dest_id": self.stock.id,
                "move_line_ids": move_line_vals,
            }
        )
        move._action_confirm()
        if not lot:
            move._action_assign()
            move.quantity = qty
        move.picked = True
        move._action_done()
        return move

    def _doc(self, qty=4.0, product=None, lot=None, dest=None, rule=None, **kwargs):
        product = product or self.product
        return self.env["stock.reclassification"].create(
            {
                "rule_id": (rule or self.rule).id,
                "location_src_id": self.stock.id,
                "location_dest_id": (dest or self.stock).id,
                "journal_id": self.journal.id,
                "line_ids": [
                    Command.create({"product_id": product.id, "quantity": qty, "lot_id": lot.id if lot else False})
                ],
                **kwargs,
            }
        )

    def _qty(self, product, location):
        return self.env["stock.quant"]._get_available_quantity(product, location, strict=True)

    def _lines(self, move):
        return {line.account_id: (line.debit, line.credit) for line in move.line_ids}

    # --------------------------------------------------------------- the flow

    def test_same_location(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=4)
        self.assertEqual(doc.state, "draft")
        self.assertNotEqual(doc.name, "/")
        doc.action_validate()
        self.assertEqual(doc.state, "done")
        self.assertEqual(doc.picking_id.state, "done")
        self.assertEqual(self.product.qty_available, 10)
        lines = self._lines(doc.account_move_id)
        self.assertEqual(lines[self.acc_b], (40.0, 0.0))
        self.assertEqual(lines[self.acc_a], (0.0, 40.0))
        self.assertEqual(doc.account_move_id.state, "posted")
        self.assertEqual(doc.line_ids.unit_cost, 10.0)
        self.assertEqual(doc.line_ids.value, 40.0)

    def test_transfer_uses_the_internal_type_of_the_warehouse(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=1)
        doc.action_validate()
        self.assertEqual(doc.picking_id.picking_type_id, self.warehouse.int_type_id)

    def test_two_lines_of_the_same_product(self):
        """The moves of a transfer are not merged on confirmation: each line keeps its own move."""
        self._receive(self.product, 10)
        doc = self._doc(qty=4)
        doc.line_ids = [Command.create({"product_id": self.product.id, "quantity": 3.0})]
        doc.action_validate()
        self.assertEqual(doc.state, "done")
        self.assertEqual(len(doc.picking_id.move_ids), 2)
        self.assertEqual(sorted(doc.line_ids.mapped("value")), [30.0, 40.0])
        self.assertEqual(doc.account_move_id.amount_total, 70.0)

    def test_other_location(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.sub)
        doc.action_validate()
        self.assertEqual(self._qty(self.product, self.sub), 4)
        self.assertEqual(self._qty(self.product, self.stock), 6)
        self.assertEqual(doc.account_move_id.amount_total, 40.0)

    def test_destination_outside_the_stock(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.outside)
        doc.action_validate()
        self.assertEqual(self.product.qty_available, 6)
        self.assertEqual(self._lines(doc.account_move_id)[self.acc_b], (40.0, 0.0))

    def test_no_automatic_valuation_entry(self):
        categ = self.env["product.category"].create(
            {
                "name": "Reclass real time",
                "property_valuation": "real_time",
                "property_stock_valuation_account_id": self.acc_a.id,
            }
        )
        product = self.env["product.product"].create(
            {"name": "Reclass RT", "is_storable": True, "standard_price": 10.0, "categ_id": categ.id}
        )
        self.outside.valuation_account_id = self.acc_c
        self._receive(product, 10)
        doc = self._doc(qty=4, product=product, dest=self.outside)
        doc.action_validate()
        # the transfer posts no entry of its own: the only entry is the one of the document, and the
        # move is linked to it (the stock reports take the account and the value from there)
        move = self.env["account.move"].search([("ref", "=", doc.name)])
        self.assertEqual(move, doc.account_move_id)
        self.assertEqual(doc.picking_id.move_ids.account_move_id, doc.account_move_id)

    def test_moves_linked_to_the_entry(self):
        """Internal transfer: the core does not value it, the move gets the value of the line and the
        link to the entry; the reversal transfer is linked to the reversal entry."""
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.sub)
        doc.action_validate()
        move = doc.picking_id.move_ids
        self.assertEqual(move.account_move_id, doc.account_move_id)
        self.assertEqual(move.value, 40.0)
        doc.action_cancel()
        reverse_move = doc.reverse_picking_id.move_ids
        self.assertEqual(reverse_move.account_move_id, doc.reverse_account_move_id)
        self.assertEqual(reverse_move.value, 40.0)

    def test_moves_linked_as_transfer_entry_with_the_warehouse_module(self):
        """With l10n_ro_stock_gestiune the entry is also the inter-warehouse transfer entry of the moves
        (the stock sheet per warehouse reads the accounts of each side from it)."""
        if "l10n_ro_transfer_move_id" not in self.env["stock.move"]._fields:
            self.skipTest("l10n_ro_stock_gestiune is not installed")
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.sub)
        doc.action_validate()
        self.assertEqual(doc.picking_id.move_ids.l10n_ro_transfer_move_id, doc.account_move_id)
        doc.action_cancel()
        self.assertEqual(doc.reverse_picking_id.move_ids.l10n_ro_transfer_move_id, doc.reverse_account_move_id)

    def test_many_lines_not_linked_as_transfer_entry(self):
        """The inter-warehouse stock sheet pairs the entry with a move without looking at the product:
        with more lines the entry is not written there (its lines would be repeated for each move)."""
        if "l10n_ro_transfer_move_id" not in self.env["stock.move"]._fields:
            self.skipTest("l10n_ro_stock_gestiune is not installed")
        other = self.env["product.product"].create(
            {"name": "Reclass Other", "is_storable": True, "standard_price": 5.0}
        )
        self._receive(self.product, 10)
        self._receive(other, 10)
        doc = self._doc(qty=4, dest=self.sub)
        doc.write({"line_ids": [Command.create({"product_id": other.id, "quantity": 2.0})]})
        doc.action_validate()
        moves = doc.picking_id.move_ids
        self.assertEqual(moves.account_move_id, doc.account_move_id)
        self.assertFalse(moves.l10n_ro_transfer_move_id)

    def test_move_outside_the_stock_keeps_the_value_of_the_core(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.outside)
        doc.action_validate()
        move = doc.picking_id.move_ids
        self.assertEqual(move.account_move_id, doc.account_move_id)
        self.assertEqual(move.value, -40.0)  # outgoing move: negative value in 20

    # ------------------------------------------------------------ validations

    def test_decision_and_reason_required(self):
        self._receive(self.product, 10)
        self.rule.write({"require_decision": True, "require_reason": True})
        doc = self._doc(qty=2)
        with self.assertRaises(UserError):
            doc.action_validate()
        doc.decision_note = "Decision 12/2026"
        with self.assertRaises(UserError):
            doc.action_validate()
        doc.reason = "New destination"
        doc.action_validate()
        self.assertEqual(doc.state, "done")

    def test_not_enough_stock(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=20)
        with self.assertRaises(UserError):
            doc.action_validate()
        self.assertEqual(doc.state, "draft")
        self.assertFalse(self.env["stock.picking"].search([("origin", "=", doc.name)]))

    def test_rule_accounts_must_belong_to_the_company(self):
        other_company = self.env["res.company"].create({"name": "Other reclass company"})
        foreign = self.env["account.account"].create(
            {
                "name": "Foreign",
                "code": "991999",
                "account_type": "asset_current",
                "company_ids": [Command.set(other_company.ids)],
            }
        )
        with self.assertRaises(UserError):
            self.env["stock.reclassification.rule"].create(
                {"company_id": self.company.id, "account_src_id": foreign.id, "account_dest_id": self.acc_b.id}
            )

    def test_archived_rule_refused(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=2)
        self.rule.active = False
        with self.assertRaises(UserError):
            doc.action_validate()

    def test_pair_must_differ_and_be_unique(self):
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            self.env["stock.reclassification.rule"].create(
                {"account_src_id": self.acc_a.id, "account_dest_id": self.acc_a.id}
            )
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            self.env["stock.reclassification.rule"].create(
                {"account_src_id": self.acc_a.id, "account_dest_id": self.acc_b.id}
            )

    def test_serial_number(self):
        product = self.env["product.product"].create(
            {"name": "Reclass Serial", "is_storable": True, "tracking": "serial", "standard_price": 10.0}
        )
        lot1 = self.env["stock.lot"].create({"name": "RS1", "product_id": product.id})
        lot2 = self.env["stock.lot"].create({"name": "RS2", "product_id": product.id})
        self._receive(product, 1, lot=lot1)
        self._receive(product, 1, lot=lot2)
        with self.assertRaises(UserError):
            self._doc(qty=1, product=product).action_validate()
        with self.assertRaises(UserError):
            self._doc(qty=2, product=product, lot=lot1).action_validate()
        doc = self._doc(qty=1, product=product, lot=lot2, dest=self.sub)
        doc.action_validate()
        quant = self.env["stock.quant"].search([("location_id", "=", self.sub.id), ("lot_id", "=", lot2.id)])
        self.assertEqual(quant.quantity, 1)
        self.assertFalse(self.env["stock.quant"].search([("location_id", "=", self.sub.id), ("lot_id", "=", lot1.id)]))

    def test_lot_on_untracked_product_refused(self):
        self._receive(self.product, 10)
        other = self.env["product.product"].create({"name": "Other", "is_storable": True, "tracking": "lot"})
        lot = self.env["stock.lot"].create({"name": "L1", "product_id": other.id})
        doc = self._doc(qty=1)
        doc.line_ids.lot_id = lot
        with self.assertRaises(UserError):
            doc.action_validate()

    # -------------------------------------------------------- vendor bill line

    def _bill(self, qty=5.0, price=12.0):
        partner = self.env["res.partner"].create({"name": "Reclass Vendor"})
        payable = self.env["account.account"].create(
            {"name": "Reclass payable", "code": "991090", "account_type": "liability_payable", "reconcile": True}
        )
        partner.property_account_payable_id = payable
        journal = self.env["account.journal"].create({"name": "Reclass bills", "code": "RCB", "type": "purchase"})
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": partner.id,
                "journal_id": journal.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "quantity": qty,
                            "price_unit": price,
                            "account_id": self.acc_c.id,
                            "tax_ids": [],
                        }
                    )
                ],
            }
        )
        bill.action_post()
        return bill.invoice_line_ids[0]

    def test_bill_line_quantity_limit_and_price_warning(self):
        self._receive(self.product, 10)
        bill_line = self._bill(qty=5.0, price=12.0)
        first = self._doc(qty=4)
        first.line_ids.invoice_line_id = bill_line
        first.action_validate()
        self.assertTrue(
            first.message_ids.filtered(lambda m: "differs from the price" in (m.body or "")),
            "the cost of the stock (10) differs from the bill price (12): a warning is expected",
        )
        second = self._doc(qty=2)
        second.line_ids.invoice_line_id = bill_line
        with self.assertRaises(UserError):
            second.action_validate()
        third = self._doc(qty=1)
        third.line_ids.invoice_line_id = bill_line
        third.action_validate()
        self.assertEqual(third.state, "done")

    def test_bill_line_quantity_limit_in_the_same_document(self):
        """Two lines of one document on the same bill line are checked together."""
        self._receive(self.product, 20)
        bill_line = self._bill(qty=10.0, price=10.0)
        doc = self._doc(qty=6)
        doc.line_ids.invoice_line_id = bill_line
        doc.line_ids = [
            Command.create({"product_id": self.product.id, "quantity": 6.0, "invoice_line_id": bill_line.id})
        ]
        with self.assertRaises(UserError):
            doc.action_validate()
        self.assertEqual(doc.state, "draft")
        doc.line_ids[1].quantity = 4.0
        doc.action_validate()
        self.assertEqual(doc.state, "done")

    # ---------------------------------------------------------------- cancel

    def test_cancel_done_reverses_transfer_and_entry(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.sub)
        doc.action_validate()
        doc.action_cancel()
        self.assertEqual(doc.state, "cancel")
        self.assertEqual(doc.reverse_picking_id.state, "done")
        self.assertEqual(self._qty(self.product, self.sub), 0)
        self.assertEqual(self._qty(self.product, self.stock), 10)
        self.assertEqual(doc.reverse_account_move_id.state, "posted")
        # the reversal is a second entry with the accounts swapped and positive amounts (the stock
        # reports read the accounts from the debit and the credit), linked to the original entry
        self.assertEqual(self._lines(doc.reverse_account_move_id), {self.acc_a: (40.0, 0.0), self.acc_b: (0.0, 40.0)})
        self.assertEqual(doc.reverse_account_move_id.reversed_entry_id, doc.account_move_id)
        balance = sum(
            self.env["account.move.line"]
            .search([("account_id", "=", self.acc_b.id), ("parent_state", "=", "posted")])
            .mapped("balance")
        )
        self.assertEqual(balance, 0.0)

    def test_reverse_without_accounting_rights(self):
        """The operator who validates a reclassification can also reverse it: the entries are
        posted with elevated rights, the operator has no accounting rights."""
        reclass_group = self.env.ref("deltatech_stock_reclass.group_stock_reclassification_user")
        user = self.env["res.users"].create(
            {
                "name": "Reclass operator",
                "login": "reclass_operator_rev",
                "group_ids": [Command.set([reclass_group.id])],
            }
        )
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.sub).with_user(user)
        doc.action_validate()
        doc.action_cancel()
        self.assertEqual(doc.state, "cancel")
        self.assertEqual(doc.reverse_account_move_id.state, "posted")

    def test_reversal_keeps_the_value_of_the_entry(self):
        """The reverse transfer is valued with the value of the document, not with the cost of the
        day of the reversal: the entry and the stock reports must match even if the cost changed."""
        categ = self.env["product.category"].create(
            {
                "name": "Reclass average",
                "property_cost_method": "average",
                "property_valuation": "real_time",
                "property_stock_valuation_account_id": self.acc_a.id,
            }
        )
        product = self.env["product.product"].create(
            {"name": "Reclass AVCO", "is_storable": True, "standard_price": 10.0, "categ_id": categ.id}
        )
        self._receive(product, 10)
        doc = self._doc(qty=4, product=product, dest=self.outside)
        doc.action_validate()
        self.assertEqual(doc.picking_id.move_ids.value, -40.0)  # outgoing move: negative value in 20
        product.with_company(self.company).standard_price = 15.0
        doc.action_cancel()
        self.assertEqual(doc.reverse_account_move_id.amount_total, 40.0)
        self.assertEqual(doc.reverse_picking_id.move_ids.value, 40.0)

    def _reverse_after_cost_change(self, cost_method):
        """Two lines of the same product (4 and 3 of 10 pieces at 10) leave the stock, the cost becomes 20,
        then the document is reversed.

        Each step has its own time: in 20 a cost change replays the valuation by date, so a delivery in the
        same second as the change would get the new cost."""
        categ = self.env["product.category"].create(
            {
                "name": f"Reclass {cost_method}",
                "property_cost_method": cost_method,
                "property_valuation": "real_time",
                "property_stock_valuation_account_id": self.acc_a.id,
            }
        )
        product = self.env["product.product"].create(
            {"name": "Reclass link", "is_storable": True, "standard_price": 10.0, "categ_id": categ.id}
        )
        now = fields.Datetime.now()
        with freeze_time(now + timedelta(hours=1)):
            receipt = self._receive(product, 10)
            # fixed value, as from a bill: without it, the cost change revalues the receipt and its deliveries
            self.env["product.value"].create({"move_id": receipt.id, "value": 100.0})
        with freeze_time(now + timedelta(hours=2)):
            doc = self._doc(qty=4, product=product, dest=self.outside)
            doc.line_ids = [Command.create({"product_id": product.id, "quantity": 3.0})]
            doc.action_validate()
        with freeze_time(now + timedelta(hours=3)):
            product.with_company(self.company).standard_price = 20.0
        with freeze_time(now + timedelta(hours=4)):
            doc.action_cancel()
        direct = doc.picking_id.move_ids.sorted("id")
        reverse = doc.reverse_picking_id.move_ids.sorted("id")
        self.assertFalse(direct.origin_returned_move_id)
        self.assertEqual(direct.mapped("value"), [-40.0, -30.0])
        self.assertEqual(len(reverse), 2)
        for direct_move, reverse_move in zip(direct, reverse, strict=True):
            self.assertEqual(reverse_move.origin_returned_move_id, direct_move)
            self.assertEqual(reverse_move.quantity, direct_move.quantity)
            # in 20 the value of an outgoing move is negative
            self.assertEqual(reverse_move.value, -direct_move.value)
            # the value computed by the core, without the correction made by the document
            self.assertEqual(reverse_move._get_value(), -direct_move.value)
        self.assertEqual(reverse.mapped("value"), [40.0, 30.0])
        return product.with_company(self.company)

    def test_reverse_moves_linked_average(self):
        """The cost of the product is recomputed with the value the goods left with:
        (3 x 20 + 70) / 10, not 20."""
        product = self._reverse_after_cost_change("average")
        self.assertEqual(product.standard_price, 13.0)

    def test_reverse_moves_linked_standard(self):
        product = self._reverse_after_cost_change("standard")
        self.assertEqual(product.standard_price, 20.0)

    def test_reverse_moves_linked_internal_and_lots(self):
        """Transfer inside the stock, two lots of the same product: each reverse move has its own
        direct move and lot."""
        product = self.env["product.product"].create(
            {"name": "Reclass Lots", "is_storable": True, "tracking": "lot", "standard_price": 10.0}
        )
        lots = self.env["stock.lot"].create([{"name": name, "product_id": product.id} for name in ("RL1", "RL2")])
        for lot in lots:
            self._receive(product, 5, lot=lot)
        doc = self._doc(qty=2, product=product, lot=lots[1], dest=self.sub)
        doc.line_ids = [Command.create({"product_id": product.id, "quantity": 3.0, "lot_id": lots[0].id})]
        doc.action_validate()
        doc.action_cancel()
        direct = doc.picking_id.move_ids.sorted("id")
        reverse = doc.reverse_picking_id.move_ids.sorted("id")
        for line, direct_move, reverse_move in zip(doc.line_ids, direct, reverse, strict=True):
            self.assertEqual(reverse_move.origin_returned_move_id, direct_move)
            self.assertEqual(reverse_move.move_line_ids.lot_id, line.lot_id)
            self.assertEqual(direct_move.move_line_ids.lot_id, line.lot_id)

    def test_signed_quantity_on_the_entries(self):
        """The credit line has the negative quantity, on the entry and on the reversal."""
        self._receive(self.product, 10)
        doc = self._doc(qty=6, dest=self.sub)
        doc.action_validate()
        doc.action_cancel()

        def quantities(note):
            return {line.account_id: line.quantity for line in note.line_ids}

        self.assertEqual(quantities(doc.account_move_id), {self.acc_a: -6.0, self.acc_b: 6.0})
        self.assertEqual(quantities(doc.reverse_account_move_id), {self.acc_a: 6.0, self.acc_b: -6.0})
        self.assertEqual(doc.account_move_id.line_ids.product_uom_id, self.product.uom_id)
        self.assertEqual(doc.account_move_id.amount_total, 60.0)

    def test_reverse_transfer_from_a_location_without_warehouse(self):
        """The reverse transfer of a document with the destination outside the warehouses uses the
        operation type of the original transfer, not the first internal type found."""
        self._receive(self.product, 10)
        doc = self._doc(qty=4, dest=self.outside)
        doc.action_validate()
        doc.action_cancel()
        self.assertEqual(doc.reverse_picking_id.picking_type_id, doc.picking_id.picking_type_id)

    def test_cancel_draft(self):
        doc = self._doc(qty=4)
        doc.action_cancel()
        self.assertEqual(doc.state, "cancel")
        self.assertFalse(doc.picking_id)

    def test_cancel_hook_can_refuse(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=4)
        doc.action_validate()
        model = type(doc)
        original = model._check_before_cancel

        def refuse(self):
            raise UserError(self.env._("refused"))

        model._check_before_cancel = refuse
        try:
            with self.assertRaises(UserError):
                doc.action_cancel()
        finally:
            model._check_before_cancel = original
        self.assertEqual(doc.state, "done")

    def test_validated_document_cannot_be_deleted(self):
        self._receive(self.product, 10)
        doc = self._doc(qty=1)
        doc.action_validate()
        with self.assertRaises(UserError):
            doc.unlink()

    # ---------------------------------------------------------------- groups

    def test_rules_menu_follows_the_configuration_group(self):
        stock_group = self.env.ref("stock.group_stock_user")
        reclass_group = self.env.ref("deltatech_stock_reclass.group_stock_reclassification_user")
        manager_group = self.env.ref("deltatech_stock_reclass.group_stock_reclassification_manager")
        menu_rules = self.env.ref("deltatech_stock_reclass.menu_stock_reclassification_rule")
        menu_docs = self.env.ref("deltatech_stock_reclass.menu_stock_reclassification")
        user = self.env["res.users"].create(
            {"name": "Reclass user", "login": "reclass_menu_user", "group_ids": [Command.set([reclass_group.id])]}
        )

        def visible(menu):
            return bool(menu.with_user(user)._filter_visible_menus())

        self.assertTrue(visible(menu_docs))
        self.assertFalse(visible(menu_rules))
        # the configuration group alone (no Inventory manager role) must see the rules menu
        user.group_ids = [Command.set([manager_group.id])]
        self.assertTrue(visible(menu_rules))
        self.assertIn(stock_group, user.all_group_ids)

    def test_groups(self):
        stock_group = self.env.ref("stock.group_stock_user")
        user = self.env["res.users"].create(
            {"name": "Stock only", "login": "stock_only_rcl", "group_ids": [Command.set([stock_group.id])]}
        )
        with self.assertRaises(AccessError):
            self._doc().with_user(user).read(["name"])
        reclass_group = self.env.ref("deltatech_stock_reclass.group_stock_reclassification_user")
        user.group_ids = [Command.link(reclass_group.id)]
        self.assertTrue(self._doc().with_user(user).read(["name"]))
        with self.assertRaises(AccessError):
            self.env["stock.reclassification.rule"].with_user(user).create(
                {"account_src_id": self.acc_b.id, "account_dest_id": self.acc_c.id}
            )
        manager_group = self.env.ref("deltatech_stock_reclass.group_stock_reclassification_manager")
        user.group_ids = [Command.link(manager_group.id)]
        rule = (
            self.env["stock.reclassification.rule"]
            .with_user(user)
            .create({"account_src_id": self.acc_b.id, "account_dest_id": self.acc_c.id})
        )
        self.assertTrue(rule)
