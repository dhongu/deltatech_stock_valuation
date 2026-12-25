import logging

from odoo import Command, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StockMove(models.Model):
    _inherit = "stock.move"

    # def _get_accounting_data_for_valuation(self):
    #     if not self.product_id.valuation_class_id:
    #         return super()._get_accounting_data_for_valuation()
    #
    #     valuation_area = self._get_valuation_area()
    #
    #     journal_id = valuation_area.stock_journal_id.id
    #     if not journal_id:
    #         raise UserError(_("Stock journal is not defined for the valuation area"))
    #
    #     picking_type = self.picking_type_id
    #     transaction_key = self._compute_transaction_key()
    #     account_modifier = self.env["account.modifier"]
    #     if picking_type:
    #         account_modifier = picking_type.account_modifier_id
    #
    #     _get_rule_account = self.env["product.account.determination"]._get_rule_account
    #
    #     rule = _get_rule_account(
    #         valuation_area=valuation_area,
    #         valuation_class=self.product_id.valuation_class_id,
    #         transaction_key=transaction_key,
    #         account_modifier=account_modifier,
    #         company=self.company_id,
    #     )
    #     acc_src = rule.acc_src_id.id
    #     acc_dest = rule.acc_dest_id.id
    #     acc_valuation = rule.acc_valuation_id.id
    #
    #     return journal_id, acc_src, acc_dest, acc_valuation

    # def _prepare_account_move_vals(
    #     self, credit_account_id, debit_account_id, journal_id, qty, description, svl_id, cost
    # ):
    #     self.ensure_one()
    #     if credit_account_id == debit_account_id:
    #         return False
    #     vals = super()._prepare_account_move_vals(
    #         credit_account_id, debit_account_id, journal_id, qty, description, svl_id, cost
    #     )
    #     if self.company_id.account_storno and self.origin_returned_move_id:
    #         vals["is_storno"] = True
    #     return vals

    # def _account_entry_move(self, qty, description, svl_id, cost):
    #     if not qty:
    #         self = self.with_context(price_difference=True)
    #     am_vals_list = super()._account_entry_move(qty, description, svl_id, cost)
    #     for am_vals in am_vals_list:
    #         if not am_vals:
    #             am_vals_list.remove(am_vals)
    #
    #     return am_vals_list

    def write(self, vals):
        # 20.0: mutarea datei unei mișcări valorizate reia valorizarea tuturor
        # mișcărilor ulterioare (`_set_value(recompute_date=...)`). Până în 19
        # schimbarea datei lăsa valorile neatinse, iar notele OBYC sunt postate din
        # ele — păstrăm valorile mișcărilor OBYC (doar cu setarea
        # `valuation_keep_move_value` activă pe companie).
        if vals.get("date") and any(move._obyc_keep_move_value() for move in self):
            self = self.with_context(obyc_skip_revaluation=True)  # noqa: PLW0642
        return super().write(vals)

    def _set_value(self, recompute_date=None, skip_check=False):
        """Valorizarea mișcărilor OBYC, ca în 19.

        20.0 reia valorizarea mișcărilor de după una reevaluată (și rescrie `value`
        pe ieșirile deja validate) prin `_correct_inventory_valuation`. Notele OBYC
        sunt postate din `value` la validarea mișcării și nu se rescriu, deci pentru
        produsele OBYC se (re)evaluează doar mișcările date, fără reluare. Produsele
        fără clasă de evaluare — și toate produsele, când setarea companiei
        `valuation_keep_move_value` e dezactivată — păstrează comportamentul standard 20.

        Completează și valoarea mișcărilor dropship OBYC: core-ul le include în
        filtrul `is_in or is_dropship`, dar atribuie `move.value` doar când `is_in`
        e adevărat. Fără acest fix, `_get_account_move_line_vals()` ar folosi
        `self.value == 0`, iar nota OBYC generată imediat după (tot în
        `_action_done()`) ar fi postată cu debit=0/credit=0.
        """
        obyc_moves = self.filtered(lambda m: m._obyc_keep_move_value())
        other_moves = self - obyc_moves
        res = None
        if other_moves:
            res = super(StockMove, other_moves)._set_value(recompute_date=recompute_date, skip_check=skip_check)
            other_moves._obyc_fill_dropship_value()
        if not obyc_moves:
            return res
        if recompute_date and (
            self.env.context.get("obyc_skip_revaluation") or self.env.context.get("obyc_defer_ml_valuation")
        ):
            # schimbare de dată sau linii editate (reevaluate de
            # `stock.move.line._obyc_update_stock_move_value`)
            return res
        res = super(StockMove, obyc_moves)._set_value(skip_check=True)
        obyc_moves._obyc_fill_dropship_value()
        return res

    def _obyc_keep_move_value(self):
        """Mișcare OBYC a cărei valoare rămâne cea din momentul validării (ca în 19):
        produs cu clasă de evaluare și setarea companiei `valuation_keep_move_value`."""
        self.ensure_one()
        return bool(self.product_id._get_valuation_class() and self.company_id.valuation_keep_move_value)

    def _update_accounting_entries(self):
        """Nota OBYC a unei mișcări nu se rescrie când valoarea mișcării se schimbă.

        Nucleul corectează nota cu diferența calculată din `_get_account_move_line_vals()`;
        pentru OBYC metoda întoarce nota întreagă, deci corecția ar posta nota a doua oară.
        Diferența de preț a facturii de furnizor are liniile ei pe factură
        (`account.move._obyc_prepare_price_difference`)."""
        other_moves = self.filtered(lambda m: not m.product_id._get_valuation_class())
        return super(StockMove, other_moves)._update_accounting_entries()

    def _obyc_fill_dropship_value(self):
        for move in self.filtered(lambda m: m.product_id._get_valuation_class() and m.is_dropship and not m.value):
            move.value = move.sudo()._get_value()

    def _obyc_correct_out_value(self, correction_quantity):
        """Reevaluează o ieșire validată a cărei cantitate s-a schimbat cu
        `correction_quantity` (19.0 `_set_value(correction_quantity=...)`):
        corecția se evaluează la valoarea unitară curentă a mișcării."""
        for move in self:
            previous_qty = move.quantity - correction_quantity
            if previous_qty:
                move.value += move.value / previous_qty * correction_quantity
            else:
                move._set_value()

    def _is_obyc_transit_transfer(self):
        """Mișcare dintr-o locație internă în tranzit sau din tranzit într-o locație internă,
        pentru un produs cu clasă de evaluare."""
        self.ensure_one()
        if not self.product_id._get_valuation_class():
            return False
        return self._compute_transaction_key(raise_if_not_found=False) in (
            "internal_transfer_out",
            "internal_transfer_in",
        )

    def _get_obyc_transit_value(self):
        """Valoarea unui transfer prin tranzit, indiferent de metoda de evaluare.

        La sosire: valoarea mișcărilor de plecare (ce a ieșit dintr-o arie intră întreagă în
        cealaltă); la plecare, sau fără mișcări de plecare: costul unităților mutate
        (`_get_obyc_transit_cost_value`)."""
        self.ensure_one()
        if self._compute_transaction_key(raise_if_not_found=False) == "internal_transfer_in":
            value = self._get_obyc_transit_value_from_origins()
            if value is not None:
                return value
        return self._get_obyc_transit_cost_value()

    def _get_obyc_transit_value_from_origins(self):
        """Valoarea mărfii care sosește din tranzit; None dacă nu poate fi stabilită.

        Întâi mișcările de plecare înlănțuite cu aceasta (`move_orig_ids`), proporțional cu
        cantitatea primită. Dacă transferurile nu sunt înlănțuite (două transferuri introduse
        separat), costul mediu al mărfii rămase în locația de tranzit: valoarea intrată minus
        valoarea ieșită, împărțită la cantitatea rămasă."""
        self.ensure_one()
        quantity = sum(self.move_line_ids.mapped("quantity_product_uom"))
        origins = self.move_orig_ids.filtered(lambda m: m.state == "done" and m.value and m.quantity)
        origin_quantity = sum(origins.move_line_ids.mapped("quantity_product_uom"))
        if origins and origin_quantity:
            return sum(abs(move.value) for move in origins) / origin_quantity * quantity
        transit = self.location_id
        domain = [
            ("product_id", "=", self.product_id.id),
            ("company_id", "=", self.company_id.id),
            ("state", "=", "done"),
            ("id", "!=", self.id),
        ]
        incoming = self.search(domain + [("location_dest_id", "=", transit.id)])
        outgoing = self.search(domain + [("location_id", "=", transit.id)])
        transit_quantity = sum(incoming.move_line_ids.mapped("quantity_product_uom")) - sum(
            outgoing.move_line_ids.mapped("quantity_product_uom")
        )
        # în 20 `value` e negativ pe ieșirile evaluate (ex. tranzit → furnizor)
        transit_value = sum(abs(move.value) for move in incoming) - sum(abs(move.value) for move in outgoing)
        if transit_quantity > 0 and transit_value:
            return transit_value / transit_quantity * quantity
        return None

    def _get_obyc_transit_quantities(self):
        """Cantitățile mutate, în UoM-ul produsului: (lot, cantitate) pe lot la produsele cu
        evaluare pe lot, altfel o singură pereche (fără lot, cantitate totală)."""
        self.ensure_one()
        lines = self.move_line_ids
        if not self.product_id.lot_valuated:
            return [(self.env["stock.lot"], sum(lines.mapped("quantity_product_uom")))]
        quantities = {}
        for line in lines:
            quantities[line.lot_id] = quantities.get(line.lot_id, 0.0) + line.quantity_product_uom
        return list(quantities.items())

    def _get_obyc_transit_area_price(self):
        """Prețul pe aria de evaluare a mișcării (`deltatech_stock_valuation`), când produsul
        îl folosește (categorie cu preț pe arie, cost mediu, fără evaluare pe lot); altfel None.
        Punct de extensie pentru alte surse de preț."""
        self.ensure_one()
        category = self.product_id.categ_id
        if "use_valuation_area_price" not in category._fields or not category.use_valuation_area_price:
            return None
        if self.product_id.lot_valuated or self.product_id.cost_method == "fifo":
            return None
        if self.location_id.usage != "internal":
            return None
        return self._get_valuation_area_price()

    def _get_obyc_transit_cost_value(self):
        """Costul unităților mutate, după metoda de evaluare a produsului:

        - FIFO: costul următoarelor straturi de intrare (`_get_fifo_value`), pe lot la evaluarea pe lot;
        - cost mediu cu evaluare pe lot: costul fiecărui lot;
        - cost mediu cu preț pe aria de evaluare: prețul ariei din care pleacă marfa;
        - altfel costul curent al produsului (cost standard sau mediu ponderat)."""
        self.ensure_one()
        product = self.product_id.with_company(self.company_id)
        quantities = self._get_obyc_transit_quantities()
        if product.cost_method == "fifo":
            return sum(
                product._get_fifo_value(quantity, lot=lot.with_company(self.company_id) or None)
                for lot, quantity in quantities
            )
        if product.lot_valuated:
            return sum(
                (lot.with_company(self.company_id).standard_price if lot else product.standard_price) * quantity
                for lot, quantity in quantities
            )
        quantity = sum(qty for _lot, qty in quantities)
        area_price = self._get_obyc_transit_area_price()
        if area_price is not None:
            return area_price * quantity
        return product.standard_price * quantity

    def _compute_transaction_key(self, raise_if_not_found=True):
        source_usage = self.location_id.usage
        dest_usage = self.location_dest_id.usage

        match source_usage, dest_usage:
            # Purchase transactions
            case "supplier", "internal":
                tr_key = "stock_receipt"  # Receipt from supplier
            case "supplier", "transit":
                tr_key = "stock_receipt"  # Receipt from supplier
            case "internal", "supplier":
                tr_key = "return_to_supplier"  # Return to supplier
            case "transit", "supplier":
                tr_key = "return_to_supplier"  # Return to supplier

            # Sale transactions
            case "internal", "customer":
                tr_key = "stock_delivery"  # Delivery to customer
            case "customer", "internal":
                tr_key = "return_from_customer"  # Return from customer
            case "supplier", "customer":
                tr_key = "dropship"  # Drop shipment from supplier to customer
            case "customer", "supplier":
                tr_key = "dropship_return"  # Return from customer to supplier (if applicable)

            # Internal transfers
            case "internal", "internal":
                tr_key = "internal_transfer"
            case "internal", "transit":
                tr_key = "internal_transfer_out"
            case "transit", "internal":
                tr_key = "internal_transfer_in"

            # Inventory adjustments
            case "inventory", "internal":
                tr_key = "inventory_adjustment_plus"  # Gain found at the count
            case "internal", "inventory":
                tr_key = "inventory_adjustment_minus"  # Loss found at the count

            # Production transactions
            case "internal", "production":
                tr_key = "production_issue"  # Issue to production
            case "production", "internal":
                tr_key = "production_receipt"  # Receipt from production
            case _:
                tr_key = False

        if not tr_key:
            if not raise_if_not_found:
                return False
            raise UserError(
                self.env._(
                    "Transaction key could not be determined for the move from %(source_usage)s to %(dest_usage)s.",
                    source_usage=source_usage,
                    dest_usage=dest_usage,
                )
            )
        if self.env.context.get("price_difference"):
            # If the context indicates a price difference, we use a specific transaction key
            tr_key = "price_difference"
        return tr_key

    def _get_rule_account(self):
        self.ensure_one()
        if not self.product_id._get_valuation_class():
            return self.env["product.account.determination"]
        transaction_key = self._compute_transaction_key()
        account_modifier = self.env["account.modifier"]
        valuation_area = self._get_valuation_area()
        if self.picking_type_id:
            account_modifier = self.picking_type_id.account_modifier_id

        _get_rule_account = self.env["product.account.determination"]._get_rule_account

        rule = _get_rule_account(
            valuation_area=valuation_area,
            valuation_class=self.product_id._get_valuation_class(),
            transaction_key=transaction_key,
            account_modifier=account_modifier,
            company=self.company_id,
        )

        return rule

    def _get_valuation_area_price_account(self):
        """Produsele OBYC nu au conturi pe categorie: evaluarea pe arie se ține pe contul de
        evaluare din regula OBYC a mișcării."""
        if not self.product_id._get_valuation_class():
            return super()._get_valuation_area_price_account()
        self.ensure_one()
        return self._get_rule_account().acc_valuation_id

    def _get_obyc_debit_credit_accounts(self, rule):
        """Conturile de debit și de credit ale notei, din regula OBYC."""
        if rule.acc_src_id:
            return rule.acc_valuation_id, rule.acc_src_id
        return rule.acc_dest_id, rule.acc_valuation_id

    def _is_obyc_reclassification(self):
        """Transfer intern a cărui regulă are conturi diferite pe cele două părți
        (ex. 3028 → 371): schimbă doar contul de stoc, nu și cantitatea. Transferul
        obișnuit are regula fără conturi sau cu același cont, deci rămâne fără notă."""
        self.ensure_one()
        if not self.product_id._get_valuation_class():
            return False
        if self._compute_transaction_key(raise_if_not_found=False) != "internal_transfer":
            return False
        debit_acc, credit_acc = self._get_obyc_debit_credit_accounts(self._get_rule_account())
        return bool(debit_acc and credit_acc and debit_acc != credit_acc)

    def _set_obyc_reclassification_value(self):
        """Nucleul evaluează doar intrările, ieșirile și dropship-ul; transferul intern
        de reclasificare se evaluează la costul curent al produsului."""
        for move in self:
            product = move.product_id.with_company(move.company_id)
            value = 0.0
            for move_line in move.move_line_ids:
                cost = product.standard_price
                if product.lot_valuated and move_line.lot_id:
                    cost = move_line.lot_id.with_company(move.company_id).standard_price
                value += cost * move_line.quantity_product_uom
            move.value = value

    def _should_create_account_move(self):
        # moves created by another document that posts its own journal entry (for example the
        # stock reclassification) must not post the automatic entry as well: the document puts
        # the key `skip_stock_valuation_entry` in the context
        if self.env.context.get("skip_stock_valuation_entry"):
            return False
        if not self.product_id._get_valuation_class():
            return super()._should_create_account_move()
        self.ensure_one()

        # condițiile nucleului, fără contul de evaluare al locației (înlocuit de regula OBYC)
        # și fără `is_valued`: dropship-ul și transferurile dintre arii de evaluare nu sunt
        # intrări/ieșiri în nucleu, dar au chei OBYC proprii
        product = self.product_id.with_company(self.company_id)
        if not product.is_storable or product.valuation != "real_time":
            return False
        if self.uom_id.is_zero(self.quantity):
            return False
        if self._is_obyc_owner_stock():
            return False
        if not (self.is_valued or self.is_dropship) and not self._compute_transaction_key(raise_if_not_found=False):
            # combinație de locații fără cheie, pe o mișcare pe care nici nucleul nu o evaluează
            return False

        rule = self._get_rule_account()
        if not (rule.acc_src_id or rule.acc_dest_id or rule.acc_valuation_id):
            return False
        debit_acc, credit_acc = self._get_obyc_debit_credit_accounts(rule)
        if self._compute_transaction_key(raise_if_not_found=False) == "internal_transfer":
            # transferul intern are notă doar dacă schimbă contul de stoc
            return bool(debit_acc and credit_acc and debit_acc != credit_acc)
        return not (debit_acc and debit_acc == credit_acc)

    def _is_obyc_owner_stock(self):
        """Marfă cu proprietar terț (custodie, consignație primită): nucleul nu o evaluează."""
        self.ensure_one()
        if self._should_exclude_for_valuation():
            return True
        move_lines = self.move_line_ids
        return bool(move_lines) and all(line._should_exclude_for_valuation() for line in move_lines)

    def _is_storno_return(self):
        """Retururile se înregistrează în roșu (storno) când compania are activată
        contabilitatea storno: aceleași conturi ca tranzacția originală, sume negative."""
        self.ensure_one()
        return bool(self.company_id.account_storno and self.origin_returned_move_id)

    def _get_account_move_line_vals(self):
        if not self.product_id._get_valuation_class():
            vals_list = super()._get_account_move_line_vals()
        else:
            rule = self._get_rule_account()

            debit_acc, credit_acc = self._get_obyc_debit_credit_accounts(rule)
            # în 20 `stock.move.value` e negativ pe ieșiri (în 19 era mereu pozitiv);
            # nota OBYC folosește magnitudinea, ca în core (`_get_account_move_line_vals`)
            value = -self.value if self.is_out else self.value
            # cantitatea (SEMNATĂ: negativă pe credit, pozitivă pe debit) și UoM sunt
            # necesare evaluării (deltatech_stock_valuation); aria de evaluare se
            # completează prin compute-ul de pe account.move.line
            quantity = self._get_valued_qty()
            if not quantity and (self._is_obyc_reclassification() or self._is_obyc_transit_transfer()):
                quantity = sum(self.move_line_ids.mapped("quantity_product_uom"))
            vals_list = [
                {
                    "account_id": credit_acc.id,
                    "name": self.reference,
                    "debit": 0,
                    "credit": value,
                    "product_id": self.product_id.id,
                    "quantity": -quantity,
                    "product_uom_id": self.product_id.uom_id.id,
                },
                {
                    "account_id": debit_acc.id,
                    "name": self.reference,
                    "debit": value,
                    "credit": 0,
                    "product_id": self.product_id.id,
                    "quantity": quantity,
                    "product_uom_id": self.product_id.uom_id.id,
                },
            ]

            # aria mișcării se pune explicit: la crearea liniilor mișcarea de stoc nu e încă
            # legată de notă (`account_move_id` se setează după creare), deci compute-ul de pe
            # account.move.line nu o găsește și ar folosi aria implicită a companiei
            valuation_area = self._get_valuation_area(raise_if_not_found=False)
            if valuation_area:
                for vals in vals_list:
                    vals["valuation_area_id"] = valuation_area.id

        if self._is_storno_return():
            # transformare în storno (roșu): nota „neagră" de retur (Dr A / Cr B)
            # devine tranzacția originală cu sume negative (Dr B -V / Cr A -V);
            # mecanic: suma trece pe partea opusă, negată, iar cantitatea semnată
            # se inversează odată cu partea
            for vals in vals_list:
                debit = vals.get("debit", 0.0)
                credit = vals.get("credit", 0.0)
                vals["debit"], vals["credit"] = -credit, -debit
                if vals.get("quantity"):
                    vals["quantity"] = -vals["quantity"]
        return vals_list

    def _get_obyc_stock_journal(self):
        """Jurnalul de stoc al ariei de evaluare, pentru produsele cu clasă de
        evaluare OBYC; recordset gol dacă nu se aplică."""
        self.ensure_one()
        journal = self.env["account.journal"]
        if self.product_id._get_valuation_class():
            valuation_area = self._get_valuation_area(raise_if_not_found=False)
            if valuation_area and valuation_area.stock_journal_id:
                journal = valuation_area.stock_journal_id
        return journal

    def _create_account_move(self):
        """Grupează mișcările pe jurnalul ariei de evaluare: mișcările OBYC dintr-o
        arie cu jurnal propriu primesc nota pe acel jurnal; restul merg pe
        comportamentul standard (jurnalul de stoc al companiei)."""
        reclassification_moves = self.filtered(
            lambda m: m._should_create_account_move() and m._is_obyc_reclassification()
        )
        reclassification_moves._set_obyc_reclassification_value()
        # transferul prin locația de tranzit nu e nici intrare, nici ieșire în nucleu (`_set_value`
        # nu îl atinge), deci `value` rămâne gol, iar nota OBYC ar fi postată pe zero
        for move in self.filtered(
            lambda m: not m.value and m._should_create_account_move() and m._is_obyc_transit_transfer()
        ):
            move.value = move._get_obyc_transit_value()
        result = self.env["account.move"]
        default_moves = self.browse()
        by_journal = {}
        for move in self:
            journal = move._get_obyc_stock_journal()
            if journal:
                by_journal.setdefault(journal, self.browse())
                by_journal[journal] |= move
            else:
                default_moves |= move
        if default_moves:
            result |= super(StockMove, default_moves)._create_account_move()
        for journal, moves in by_journal.items():
            result |= moves._create_account_move_with_journal(journal)
        return result

    def _create_account_move_with_journal(self, journal):
        """Replica fluxului core `_create_account_move`, cu jurnalul forțat
        (core-ul folosește necondiționat jurnalul de stoc al companiei)."""
        aml_vals_list = []
        move_to_link = set()
        for move in self:
            if move._should_create_account_move():
                aml_vals_list += move._get_account_move_line_vals()
                move_to_link.add(move.id)
        if not aml_vals_list:
            return self.env["account.move"]

        move_refs = list(set(self.mapped("reference")))
        joined_refs = ", ".join(move_refs)
        if len(joined_refs) > 43:
            joined_refs = joined_refs[:40] + "..."

        account_move = (
            self.env["account.move"]
            .sudo()
            .create(
                {
                    "ref": joined_refs,
                    "partner_id": self._get_partner_id_for_valuation_lines(),
                    "journal_id": journal.id,
                    "line_ids": [Command.create(aml_vals) for aml_vals in aml_vals_list],
                    "date": self.env.context.get("force_period_date") or fields.Date.context_today(self),
                }
            )
        )
        self.env["stock.move"].browse(move_to_link).account_move_id = account_move.id
        account_move._post()
        return account_move
