# ©  2026 Deltatech
# See README.rst file on addons root folder for license details
#
# Capturi de ecran pentru fișa consultant a modulului `deltatech_obyc` (matrice OBYC de
# determinare conturi), generate în timpul testelor, în limba RO, pe planul de conturi RO
# (setup_country("ro")).
#
# Seed determinist: companie RO cu arie de evaluare proprie (cu Stock Journal dedicat), o
# clasă de evaluare, un account modifier, o matrice de reguli OBYC și un produs cu Valuation
# Class. Pentru notele contabile reale se validează: o recepție de furnizor (cheia
# stock_receipt), un retur la furnizor cu Storno accounting activ (înregistrare în roșu), o
# livrare la client (cheia stock_delivery: costul mărfii vândute se înregistrează la livrare),
# factura de vânzare (doar venit + TVA, fără linii de cost), factura de furnizor (linia pe 408)
# și un cost de achiziție (landed cost) pe o a doua recepție.
#
# Convenția din cod pentru notele de stoc: dacă regula are Cont sursă → Dr Cont de evaluare /
# Cr Cont sursă; altfel → Dr Cont destinație / Cr Cont de evaluare.
#
# Rulare:
#   ./odoo/odoo-bin -c odoo.conf -d test19 -u deltatech_obyc \
#       --test-tags=fise_screenshots --stop-after-init --http-port=8170
import unittest

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

try:
    from odoo.addons.l10n_ro_doc_screenshots.tests.screenshot_case import ScreenshotCase
except ImportError:
    ScreenshotCase = None


@tagged("-at_install", "post_install", "fise_screenshots")
class TestObycScreenshots(AccountTestInvoicingCommon, ScreenshotCase or object):
    screenshots_module = "deltatech_obyc"

    @classmethod
    def get_default_groups(cls):
        return super().get_default_groups() | cls.env.ref("sales_team.group_sale_manager")

    @classmethod
    @AccountTestInvoicingCommon.setup_country("ro")
    def setUpClass(cls):
        if ScreenshotCase is None:
            raise unittest.SkipTest("l10n_ro_doc_screenshots indisponibil")
        super().setUpClass()
        cls.prepare_ro_company(name="RO Company")  # RON, drepturi contabile, limba RO, light theme
        company = cls.env.company
        cls.env.ref("base.user_admin").write({"company_ids": [(4, company.id)], "company_id": company.id})

        env = cls.env

        # --- Conturi din planul RO pentru regulile OBYC -------------------------------
        # 371 Mărfuri (cont de evaluare), 408 Furnizori - facturi nesosite, 607 Cheltuieli
        # privind mărfurile, 707 Venituri din vânzarea mărfurilor
        cls.account_valuation = cls._ro_account("371%", "Mărfuri", "371000", "asset_current")
        cls.account_src = cls._ro_account("408%", "Furnizori - facturi nesosite", "408000", "liability_current")
        cls.account_dest = cls._ro_account("607%", "Cheltuieli privind mărfurile", "607000", "expense")
        cls.account_income = cls._ro_account("707%", "Venituri din vânzarea mărfurilor", "707000", "income")

        # --- Date de bază OBYC --------------------------------------------------------
        cls.valuation_class = env["product.valuation.class"].create({"name": "Marfă", "code": "MF"})
        cls.account_modifier = env["account.modifier"].create({"name": "Transferuri interne", "code": "INT"})

        # jurnal de stoc dedicat ariei de evaluare (secțiunea 7.1 din fișă)
        cls.stock_journal = env["account.journal"].create(
            {"name": "Stoc - Magazin central", "code": "STMC", "type": "general", "company_id": company.id}
        )

        # aria de evaluare la nivel de companie, cu jurnal propriu
        # (doar câmpurile din deltatech_valuation_area, dependența modulului — fără
        # deltatech_stock_valuation, care nu e necesar pentru OBYC)
        cls.valuation_area = env["valuation.area"].create(
            {
                "name": "Magazin central",
                "code": "MAG",
                "company_id": company.id,
                "stock_journal_id": cls.stock_journal.id,
            }
        )
        company.write({"use_valuation_area": True, "valuation_area_id": cls.valuation_area.id})

        # --- Matricea de reguli OBYC --------------------------------------------------
        # (cheie, cont sursă, cont destinație, cont de evaluare)
        #   recepție:            Dr 371 / Cr 408  (sursă completată)
        #   retur la furnizor:   Dr 408 / Cr 371  (fără sursă) — cu storno: Dr 371 −V / Cr 408 −V
        #   livrare:             Dr 607 / Cr 371  (fără sursă) — costul la livrare
        #   retur de la client:  Dr 371 / Cr 607  (sursă completată)
        #   venit (factura):     Cr 707 — doar Cont destinație (factura de vânzare și nota de
        #                        credit iau Contul destinație al regulii Venituri, OBYC-001 reparat)
        #   cost de achiziție:   Dr 371 / Cr contul liniei de cost
        det = env["product.account.determination"]
        for key, src, dest, val in [
            ("stock_receipt", cls.account_src, False, cls.account_valuation),
            ("return_to_supplier", False, cls.account_src, cls.account_valuation),
            ("stock_delivery", False, cls.account_dest, cls.account_valuation),
            ("return_from_customer", cls.account_dest, False, cls.account_valuation),
            ("stock_income", False, cls.account_income, False),
            ("landed_cost", False, False, cls.account_valuation),
        ]:
            det.create(
                {
                    "transaction_key": key,
                    "valuation_class_id": cls.valuation_class.id,
                    "valuation_area_id": cls.valuation_area.id,
                    "company_id": company.id,
                    "acc_src_id": src and src.id,
                    "acc_dest_id": dest and dest.id,
                    "acc_valuation_id": val and val.id,
                }
            )
        # o regulă cu account modifier completat, ca matricea să arate coloana folosită;
        # transferul în aceeași arie nu schimbă valoarea stocului: conturi goale → fără notă
        cls.rule_modifier = det.create(
            {
                "transaction_key": "internal_transfer",
                "account_modifier_id": cls.account_modifier.id,
                "valuation_class_id": cls.valuation_class.id,
                "valuation_area_id": cls.valuation_area.id,
                "company_id": company.id,
            }
        )
        cls.rule_delivery = det.search(
            [("transaction_key", "=", "stock_delivery"), ("valuation_class_id", "=", cls.valuation_class.id)], limit=1
        )

        # --- Categorie real_time + produs cu Valuation Class --------------------------
        cls.categ = env["product.category"].create(
            {
                "name": "Mărfuri OBYC",
                "property_valuation": "real_time",
                "property_cost_method": "average",  # landed cost cere FIFO sau cost mediu
                "property_stock_valuation_account_id": cls.account_valuation.id,
                "property_stock_journal": cls.stock_journal.id,
            }
        )
        cls.product = cls.product_a
        cls.product.write(
            {
                "name": "Marfă demo OBYC",
                "is_storable": True,
                "categ_id": cls.categ.id,
                "valuation_class_id": cls.valuation_class.id,
                # conturile standard ale produsului nu sunt folosite de OBYC; le aliniem cu
                # matricea ca să nu deruteze în captura produsului
                "property_account_income_id": cls.account_income.id,
                "property_account_expense_id": cls.account_dest.id,
            }
        )
        # separat, după schimbarea categoriei (cost mediu), ca prețul să nu fie suprascris
        cls.product.standard_price = 100.0

        # --- Locații / tipuri de picking (din depozitul companiei RO) -----------------
        warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
        if not warehouse:
            warehouse = env["stock.warehouse"].create({"name": "Depozit RO", "code": "MAG", "company_id": company.id})
        else:
            # referințe lizibile în capturi (MAG/IN/00001 în loc de compa/IN/00001)
            warehouse.code = "MAG"
        cls.supplier_location = env.ref("stock.stock_location_suppliers")
        cls.stock_location = warehouse.lot_stock_id
        cls.customer_location = env.ref("stock.stock_location_customers")
        cls.picking_type_in = warehouse.in_type_id
        cls.picking_type_out = warehouse.out_type_id
        cls.supplier = cls.partner_b
        cls.supplier.name = "Furnizor Demo SRL"
        # contul de furnizor din planul RO (common-ul de test pune o copie „(copy)" a contului)
        cls.supplier.property_account_payable_id = cls._ro_account("401%", "Furnizori", "401100", "liability_payable")
        cls.customer = cls.partner_a
        cls.customer.name = "Client Demo SRL"

        # --- Note contabile reale prin OBYC ------------------------------------------
        # 1) Recepție furnizor → NC OBYC (Dr 371 / Cr cont sursă), pe jurnalul ariei
        cls.receipt_picking = cls._make_receipt(qty=10.0)
        cls.move_receipt = cls.receipt_picking.move_ids.account_move_id[:1]

        # 1b) Factura de furnizor pentru recepție → linia de produs pe Contul sursă (408) al
        #     regulii de recepție, care stinge 408 (OBYC-001): Dr 408 + Dr 4426 / Cr 401
        cls.vendor_bill = cls._make_vendor_bill(qty=10.0, price=100.0)

        # 1c) Transfer între arii prin locația de tranzit (Pasul 8b): ieșire din Magazin central
        #    către tranzit (Dr 371.09 / Cr 371.00) și intrare în Depozit (Dr 371.02 / Cr 371.09)
        cls.account_transit = cls._get_or_create_account("371090", "Mărfuri în tranzit între gestiuni")
        cls.account_valuation2 = cls._get_or_create_account("371020", "Mărfuri - Depozit")
        cls.valuation_area2 = env["valuation.area"].create(
            {"name": "Depozit", "code": "DEP", "company_id": company.id, "stock_journal_id": cls.stock_journal.id}
        )
        warehouse2 = env["stock.warehouse"].create(
            {"name": "Depozit secundar", "code": "DEP", "company_id": company.id}
        )
        warehouse2.valuation_area_id = cls.valuation_area2
        for key, area, valuation, src, dest in [
            ("internal_transfer_out", cls.valuation_area, cls.account_valuation, False, cls.account_transit),
            ("internal_transfer_in", cls.valuation_area2, cls.account_valuation2, cls.account_transit, False),
        ]:
            det.create(
                {
                    "transaction_key": key,
                    "valuation_class_id": cls.valuation_class.id,
                    "valuation_area_id": area.id,
                    "company_id": company.id,
                    "acc_src_id": src and src.id,
                    "acc_dest_id": dest and dest.id,
                    "acc_valuation_id": valuation.id,
                }
            )
        transit = company.internal_transit_location_id
        internal_type = cls.stock_location.warehouse_id.int_type_id
        cls.transit_out_picking = cls._make_picking(internal_type, cls.stock_location, transit, 4.0, cls.supplier)
        cls.move_transit_out = cls.transit_out_picking.move_ids.account_move_id[:1]
        cls.transit_in_picking = cls._make_picking(internal_type, transit, warehouse2.lot_stock_id, 4.0, cls.supplier)
        cls.move_transit_in = cls.transit_in_picking.move_ids.account_move_id[:1]

        # 2) Retur la furnizor cu Storno activ → aceleași conturi, sume negative (roșu)
        cls.move_storno = cls._make_storno_return(cls.receipt_picking, qty=5.0)

        # 3) Livrare la client → costul mărfii vândute la livrare (Dr 607 / Cr 371)
        cls.delivery_picking = cls._make_picking(
            cls.picking_type_out, cls.stock_location, cls.customer_location, 2.0, cls.customer
        )
        cls.move_delivery = cls.delivery_picking.move_ids.account_move_id[:1]

        # 4) Factura de vânzare → doar venit + TVA (Dr 4111 / Cr 707 + 4427), fără linii de cost
        cls.invoice = cls._make_sale_invoice(qty=2.0, price=150.0)

        # 5) Cost de achiziție (transport) pe o a doua recepție → Dr 371 / Cr contul liniei de cost
        cls.receipt_lc = cls._make_receipt(qty=10.0)
        cls.landed_cost = cls._make_landed_cost(cls.receipt_lc, amount=50.0)
        cls.move_landed_cost = cls.landed_cost.account_move_id

        # 6) Factura unui serviciu fără arie de evaluare (Pasul 9b): compania folosește arii,
        #    dar fără arie implicită; serviciul moștenește clasa din categorie și, fără regulă
        #    fără arie, ia contul de venit al categoriei (704)
        cls.account_service_income = cls._ro_account("704%", "Venituri din servicii prestate", "704000", "income")
        service_class = env["product.valuation.class"].create({"name": "Servicii", "code": "SV"})
        service_categ = env["product.category"].create(
            {
                "name": "Servicii",
                "valuation_class_id": service_class.id,
                "property_account_income_categ_id": cls.account_service_income.id,
            }
        )
        cls.service = env["product.product"].create({"name": "Montaj", "type": "service", "categ_id": service_categ.id})
        company.valuation_area_id = False
        cls.service_invoice = cls._make_sale_invoice(qty=1.0, price=100.0, product=cls.service)
        company.valuation_area_id = cls.valuation_area

        # 7) Factura de furnizor cu diferență de preț (Pasul 6c, OBYC-014): recepție din comandă
        #    la 100 lei, factură la 110 lei → linii de corecție Dr 371 / Cr 408
        cls.price_diff_bill = cls._make_price_difference_bill(qty=10.0, order_price=100.0, bill_price=110.0)

        # 8) Avans din comanda de vânzare (Pasul 9c, OBYC-008): 30% din 2 × 150 lei, pe contul de
        #    avans al firmei (419), apoi factura finală, care închide avansul și TVA-ul lui
        cls.account_advance = cls._ro_account("419%", "Clienți - creditori", "419000", "liability_current")
        company.downpayment_account_id = cls.account_advance
        cls.down_payment_invoice, cls.final_invoice = cls._make_down_payment_flow(qty=2.0, price=150.0, percentage=30.0)

        # 9) Pasul 5b (OBYC-015): produs stocabil cu evaluare automată, fără clasă de evaluare
        categ_no_class = env["product.category"].create(
            {"name": "Piese de schimb", "property_valuation": "real_time", "property_cost_method": "average"}
        )
        cls.product_no_class = env["product.product"].create(
            {"name": "Piesă fără clasă", "is_storable": True, "categ_id": categ_no_class.id}
        )
        # 10) Pasul 5c (OBYC-015): copierea regulilor clasei „Marfă” din aria sursă în a doua arie
        cls.copy_wizard = env["product.account.determination.copy"].create(
            {
                "company_id": company.id,
                "valuation_class_id": cls.valuation_class.id,
                "source_area_id": cls.valuation_area.id,
                "target_area_ids": [Command.set(cls.valuation_area2.ids)],
            }
        )

        # --- Acțiuni -----------------------------------------------------------------
        cls.act_determination = env.ref("deltatech_obyc.action_product_account_determination").id
        cls.act_valuation_class = env.ref("deltatech_obyc.action_product_valuation_class").id
        cls.act_modifier = env.ref("deltatech_obyc.action_account_modifier").id
        cls.act_out_invoice = env.ref("account.action_move_out_invoice_type").id
        cls.act_in_invoice = env.ref("account.action_move_in_invoice_type").id

    # ---------------------------------------------------------------------------------
    # Helperi de seed
    # ---------------------------------------------------------------------------------
    @classmethod
    def _ro_account(cls, code_like, name, code, account_type):
        env = cls.env
        account = env["account.account"].search(
            [("code", "=like", code_like), ("company_ids", "in", [env.company.id])], order="code", limit=1
        )
        if not account:
            account = env["account.account"].create({"name": name, "code": code, "account_type": account_type})
        return account

    @classmethod
    def _get_or_create_account(cls, code, name):
        account = cls.env["account.account"].search(
            [("code", "=", code), ("company_ids", "in", [cls.env.company.id])], limit=1
        )
        return account or cls.env["account.account"].create(
            {"name": name, "code": code, "account_type": "asset_current"}
        )

    @classmethod
    def _validate_picking(cls, picking):
        picking.action_confirm()
        picking.move_ids._set_quantity_done(picking.move_ids[0].product_uom_qty)
        result = picking.with_context(demo_mode=True).button_validate()
        if isinstance(result, dict) and result.get("res_model") == "stock.immediate.transfer":
            cls.env[result["res_model"]].browse(result["res_id"]).process()

    @classmethod
    def _make_picking(cls, picking_type, location, location_dest, qty, partner):
        picking = cls.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": location.id,
                "location_dest_id": location_dest.id,
                "partner_id": partner.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": qty,
                            "product_uom": cls.product.uom_id.id,
                            "location_id": location.id,
                            "location_dest_id": location_dest.id,
                        }
                    )
                ],
            }
        )
        cls._validate_picking(picking)
        return picking

    @classmethod
    def _make_receipt(cls, qty=10.0):
        return cls._make_picking(cls.picking_type_in, cls.supplier_location, cls.stock_location, qty, cls.supplier)

    @classmethod
    def _make_sale_invoice(cls, qty, price, product=None):
        company = cls.env.company
        tax = company.account_sale_tax_id
        invoice = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": cls.customer.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": (product or cls.product).id,
                            "quantity": qty,
                            "price_unit": price,
                            "tax_ids": [Command.set(tax.ids)],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        return invoice

    @classmethod
    def _make_down_payment_flow(cls, qty, price, percentage):
        cls.product.invoice_policy = "order"
        # etichetele liniilor de avans se traduc în limba clientului
        cls.customer.lang = "ro_RO"
        order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "payment_term_id": cls.env.ref("account.account_payment_term_immediate").id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": qty,
                            "price_unit": price,
                            "tax_ids": [Command.set(cls.env.company.account_sale_tax_id.ids)],
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        invoices = []
        for values in (
            {"advance_payment_method": "percentage", "amount": percentage},
            {"advance_payment_method": "delivered"},
        ):
            wizard = cls.env["sale.advance.payment.inv"].with_context(active_model="sale.order", active_ids=order.ids)
            wizard = wizard.create(values)
            invoice = wizard._create_invoices(wizard.sale_order_ids)
            invoice.action_post()
            invoices.append(invoice)
        return invoices

    @classmethod
    def _make_price_difference_bill(cls, qty, order_price, bill_price):
        tax = cls.env.company.account_purchase_tax_id
        order = cls.env["purchase.order"].create(
            {
                "partner_id": cls.supplier.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_qty": qty,
                            "price_unit": order_price,
                            "tax_ids": [Command.set(tax.ids)],
                        }
                    )
                ],
            }
        )
        order.button_confirm()
        picking = order.picking_ids
        picking.move_ids._set_quantity_done(qty)
        picking.with_context(demo_mode=True).button_validate()
        order.action_create_invoice()
        bill = order.invoice_ids
        bill.write(
            {
                "invoice_date": fields.Date.today(),
                "ref": "FF-1002",
                "invoice_payment_term_id": cls.env.ref("account.account_payment_term_immediate").id,
            }
        )
        bill.invoice_line_ids.price_unit = bill_price
        # etichetele liniilor de corecție se traduc după limba din context: captura e în RO
        bill.with_context(lang="ro_RO").action_post()
        return bill

    @classmethod
    def _make_vendor_bill(cls, qty, price):
        tax = cls.env.company.account_purchase_tax_id
        bill = cls.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": cls.supplier.id,
                "invoice_date": fields.Date.today(),
                "ref": "FF-1001",
                # o singură scadență: o singură linie 401 în captură
                "invoice_payment_term_id": cls.env.ref("account.account_payment_term_immediate").id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "quantity": qty,
                            "price_unit": price,
                            "tax_ids": [Command.set(tax.ids)],
                        }
                    )
                ],
            }
        )
        bill.action_post()
        return bill

    @classmethod
    def _make_landed_cost(cls, picking, amount):
        cost_product = cls.env["product.product"].create(
            {"name": "Transport marfă", "type": "service", "landed_cost_ok": True}
        )
        landed_cost = cls.env["stock.landed.cost"].create(
            {
                "picking_ids": [Command.set(picking.ids)],
                "account_journal_id": cls.stock_journal.id,
                "cost_lines": [
                    Command.create(
                        {
                            "name": "Transport marfă",
                            "product_id": cost_product.id,
                            "price_unit": amount,
                            "split_method": "by_quantity",
                            "account_id": cls.account_src.id,
                        }
                    )
                ],
            }
        )
        landed_cost.compute_landed_cost()
        landed_cost.button_validate()
        return landed_cost

    @classmethod
    def _make_storno_return(cls, picking, qty=5.0):
        cls.env.company.account_storno = True
        return_wizard = (
            cls.env["stock.return.picking"].with_context(active_id=picking.id, active_model="stock.picking").create({})
        )
        return_wizard.product_return_moves.quantity = qty
        action = return_wizard.action_create_returns()
        return_picking = cls.env["stock.picking"].browse(action["res_id"])
        cls._validate_picking(return_picking)
        return return_picking.move_ids.account_move_id[:1]

    # ---------------------------------------------------------------------------------
    # Capturi
    # ---------------------------------------------------------------------------------
    def _dr_cr(self, move):
        return sorted((line.account_id.code[:3], round(line.debit, 2), round(line.credit, 2)) for line in move.line_ids)

    def test_capture_fise(self):
        # notele din capturi trebuie să fie cele descrise în fișă (altfel captura ar minți)
        self.assertEqual(self._dr_cr(self.move_receipt), [("371", 1000.0, 0.0), ("408", 0.0, 1000.0)])
        self.assertEqual(self._dr_cr(self.move_storno), [("371", -500.0, 0.0), ("408", 0.0, -500.0)])
        self.assertEqual(self._dr_cr(self.move_delivery), [("371", 0.0, 200.0), ("607", 200.0, 0.0)])
        # transfer prin tranzit (Pasul 8b): aceeași valoare la ieșire și la intrare, 371.09 se stinge
        self.assertEqual(self._dr_cr(self.move_transit_out), [("371", 0.0, 400.0), ("371", 400.0, 0.0)])
        self.assertEqual(self._dr_cr(self.move_transit_in), [("371", 0.0, 400.0), ("371", 400.0, 0.0)])
        transit_balance = sum(
            (self.move_transit_out | self.move_transit_in)
            .line_ids.filtered(lambda line: line.account_id == self.account_transit)
            .mapped("balance")
        )
        self.assertEqual(transit_balance, 0.0)
        self.assertFalse(self.invoice.line_ids.filtered(lambda line: line.display_type == "cogs"))
        self.assertEqual(
            [code for code, _dr, _cr in self._dr_cr(self.invoice)], ["411", "442", "707"], self._dr_cr(self.invoice)
        )
        # linia de produs ia Contul destinație al regulii Venituri (OBYC-001), fără recalculare
        self.assertEqual(self.invoice.invoice_line_ids.account_id, self.account_income)
        # factura de furnizor: linia de produs pe 408 (Contul sursă al regulii de recepție)
        self.assertEqual(self.vendor_bill.invoice_line_ids.account_id, self.account_src)
        self.assertEqual(
            self._dr_cr(self.vendor_bill), [("401", 0.0, 1210.0), ("408", 1000.0, 0.0), ("442", 210.0, 0.0)]
        )
        self.assertEqual(self._dr_cr(self.move_landed_cost), [("371", 50.0, 0.0), ("408", 0.0, 50.0)])
        # factura cu diferență de preț (OBYC-014): linia produsului pe 408 + corecția Dr 371 / Cr 408
        self.assertEqual(
            self._dr_cr(self.price_diff_bill),
            [("371", 100.0, 0.0), ("401", 0.0, 1331.0), ("408", 0.0, 100.0), ("408", 1100.0, 0.0), ("442", 231.0, 0.0)],
        )
        # avansul din comandă (OBYC-008): Cr 419 + 4427, închise de factura finală
        advance_lines = (self.down_payment_invoice | self.final_invoice).line_ids
        self.assertEqual(
            self._dr_cr(self.down_payment_invoice), [("411", 108.9, 0.0), ("419", 0.0, 90.0), ("442", 0.0, 18.9)]
        )
        self.assertEqual(self.final_invoice.amount_total, 254.1)
        self.assertEqual(
            sum(advance_lines.filtered(lambda line: line.account_id == self.account_advance).mapped("balance")), 0.0
        )
        self.assertEqual(self.move_delivery.journal_id, self.stock_journal)
        # serviciul fără arie: factura postată, linia fără arie, pe contul de venit al categoriei
        self.assertEqual(self.service_invoice.state, "posted")
        self.assertFalse(self.service_invoice.invoice_line_ids.valuation_area_id)
        self.assertEqual(self.service_invoice.invoice_line_ids.account_id, self.account_service_income)

        # ascunde butonul „Nou(ă)" din control panel (consultăm înregistrări existente)
        hide_new_btn_js = """
            () => {
                document.querySelectorAll(
                    ".o_control_panel .o_form_button_create, .o_control_panel .o-form-buttonbox-new"
                ).forEach((e) => { e.style.display = "none"; });
                const btn = [...document.querySelectorAll(".o_control_panel button")].find(
                    (e) => ["Nou(ă)", "New"].includes(e.textContent.trim())
                );
                if (btn) { btn.style.display = "none"; }
            }
        """

        shots = [
            # 1. Matricea OBYC: lista de reguli product.account.determination
            {
                "path": f"/web?debug=0#action={self.act_determination}&view_type=list",
                "name": "01_account_determination_matrix.png",
                "wait": ".o_list_view",
                "settle": 2000,
            },
            # 2. Formularul regulii de livrare (condiții + conturi): Cont sursă gol →
            #    Dr Cont destinație (607) / Cr Cont de evaluare (371)
            {
                "path": (
                    f"/web?debug=0#action={self.act_determination}&id={self.rule_delivery.id}"
                    "&model=product.account.determination&view_type=form"
                ),
                "name": "02_account_determination_form.png",
                "wait": ".o_form_view",
                "eval": hide_new_btn_js,
                "highlight": [
                    "div[name='acc_src_id']",
                    "div[name='acc_dest_id']",
                    "div[name='acc_valuation_id']",
                ],
                "settle": 2000,
            },
            # 3. Lista claselor de evaluare (Evaluation Class)
            {
                "path": f"/web?debug=0#action={self.act_valuation_class}&view_type=list",
                "name": "03_valuation_class_list.png",
                "wait": ".o_list_view",
                "settle": 2000,
            },
            # 4. Aria de evaluare cu Stock Journal dedicat (jurnalul OBYC pe arie)
            {
                "path": f"/web?debug=0#id={self.valuation_area.id}&model=valuation.area&view_type=form",
                "name": "04_valuation_area_journal.png",
                "wait": ".o_form_view",
                "eval": hide_new_btn_js,
                "highlight": ["field[name='stock_journal_id'], div[name='stock_journal_id']"],
                "settle": 2000,
            },
            # 5. Produsul cu Valuation Class completat (tab Contabilitate)
            {
                "path": f"/web?debug=0#id={self.product.product_tmpl_id.id}&model=product.template&view_type=form",
                "name": "05_product_valuation_class.png",
                "wait": ".o_form_view",
                "click_tab": "Contabilitate",
                "eval": hide_new_btn_js,
                "highlight": ["field[name='valuation_class_id'], div[name='valuation_class_id']"],
                "settle": 2500,
            },
            # 6. Nota OBYC a recepției (Journal Items: Dr 371 / Cr cont sursă, pe jurnalul ariei)
            self.account_move_shot(self.move_receipt, "06_stock_move_obyc_entry.png"),
            # 7. Nota de storno la retur (aceleași conturi, sume negative — în roșu)
            self.account_move_shot(self.move_storno, "07_storno_return.png"),
            # 8. Nota livrării: costul mărfii vândute la livrare (Dr 607 / Cr 371)
            self.account_move_shot(self.move_delivery, "08_delivery_cogs_entry.png"),
            # 8b. Transferul între arii prin tranzit: nota de ieșire și nota de intrare, cu valoare
            self.account_move_shot(self.move_transit_out, "08b_transit_out_entry.png"),
            self.account_move_shot(self.move_transit_in, "08b_transit_in_entry.png"),
            # 9. Factura de vânzare: doar venit + TVA, fără linii de cost
            {
                **self.account_move_shot(self.invoice, "09_sale_invoice_no_cogs.png"),
                # deschisă din Facturare → Clienți → Facturi (breadcrumb „Facturi")
                "url": f"action={self.act_out_invoice}&id={self.invoice.id}&model=account.move&view_type=form",
            },
            # 9b. Factura serviciului fără arie de evaluare: linia pe 704 (contul categoriei)
            {
                **self.account_move_shot(self.service_invoice, "09b_service_invoice_no_area.png"),
                "url": (
                    f"action={self.act_out_invoice}&id={self.service_invoice.id}&model=account.move&view_type=form"
                ),
            },
            # 9c. Avansul din comandă: factura de avans (419 + 4427) și factura finală care îl închide
            {
                **self.account_move_shot(self.down_payment_invoice, "09c_down_payment_invoice.png"),
                "url": (
                    f"action={self.act_out_invoice}&id={self.down_payment_invoice.id}&model=account.move&view_type=form"
                ),
            },
            {
                **self.account_move_shot(self.final_invoice, "09c_final_invoice.png"),
                "url": f"action={self.act_out_invoice}&id={self.final_invoice.id}&model=account.move&view_type=form",
            },
            # 10. Nota costului de achiziție (landed cost): Dr 371 / Cr contul liniei de cost
            self.account_move_shot(self.move_landed_cost, "10_landed_cost_entry.png"),
            # 11. Factura de furnizor: linia de produs pe 408, stinge recepția (OBYC-001)
            {
                **self.account_move_shot(self.vendor_bill, "11_vendor_bill_408.png"),
                "url": f"action={self.act_in_invoice}&id={self.vendor_bill.id}&model=account.move&view_type=form",
            },
            # 11b. Factura cu diferență de preț: liniile de corecție Dr 371 / Cr 408 (OBYC-014)
            {
                **self.account_move_shot(self.price_diff_bill, "11b_vendor_bill_price_difference.png"),
                "url": f"action={self.act_in_invoice}&id={self.price_diff_bill.id}&model=account.move&view_type=form",
            },
            # 5b. Avertismentul „Clasă de evaluare lipsă” la produsul stocabil fără clasă (OBYC-015)
            {
                "path": f"/web?debug=0#id={self.product_no_class.product_tmpl_id.id}&model=product.template&view_type=form",
                "name": "05b_missing_valuation_class_warning.png",
                "wait": ".o_form_view",
                "eval": """
                    () => {
                        const box = document.querySelector("div[name='is_storable'] input");
                        if (box) { box.click(); box.click(); }
                    }
                """,
                "eval_wait": 2000,
                "settle": 2000,
            },
            # 5c. Asistentul „Copiere reguli pe alte arii” cu previzualizarea regulilor lipsă (OBYC-015)
            {
                "path": f"/web?debug=0#id={self.copy_wizard.id}&model=product.account.determination.copy&view_type=form",
                "name": "05c_copy_rules_wizard.png",
                "wait": ".o_form_view",
                "highlight": ["div[name='source_area_id']", "div[name='target_area_ids']", "div[name='preview']"],
                "settle": 2000,
            },
        ]
        self.capture_screenshots(shots)
