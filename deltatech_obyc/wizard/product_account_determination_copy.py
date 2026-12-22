# © 2026 Deltatech
# See README.rst file on addons root folder for license details

from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductAccountDeterminationCopy(models.TransientModel):
    _name = "product.account.determination.copy"
    _description = "Copy account determination rules to other valuation areas"
    _check_company_auto = True

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    valuation_class_id = fields.Many2one("product.valuation.class", string="Valuation Class", required=True)
    source_area_id = fields.Many2one(
        "valuation.area",
        string="Source Valuation Area",
        required=True,
        check_company=True,
        domain="[('company_id', '=', company_id)]",
    )
    target_area_ids = fields.Many2many(
        "valuation.area",
        string="Target Valuation Areas",
        required=True,
        check_company=True,
        domain="[('company_id', '=', company_id)]",
    )
    preview = fields.Text(compute="_compute_preview")

    def _compute_display_name(self):
        for wizard in self:
            wizard.display_name = self.env._("Copy rules to other areas")

    def _get_source_rules(self):
        self.ensure_one()
        return self.env["product.account.determination"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("valuation_class_id", "=", self.valuation_class_id.id),
                ("valuation_area_id", "=", self.source_area_id.id),
            ]
        )

    def _get_missing_rules(self):
        """Perechile (regulă sursă, arie țintă) pentru care regula nu există încă."""
        self.ensure_one()
        source_rules = self._get_source_rules()
        targets = self.target_area_ids - self.source_area_id
        existing = self.env["product.account.determination"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("valuation_class_id", "=", self.valuation_class_id.id),
                ("valuation_area_id", "in", targets.ids),
            ]
        )
        existing_keys = {(r.valuation_area_id.id, r.transaction_key, r.account_modifier_id.id) for r in existing}
        return [
            (rule, area)
            for area in targets
            for rule in source_rules
            if (area.id, rule.transaction_key, rule.account_modifier_id.id) not in existing_keys
        ]

    @api.depends("company_id", "valuation_class_id", "source_area_id", "target_area_ids")
    def _compute_preview(self):
        for wizard in self:
            if not (wizard.valuation_class_id and wizard.source_area_id and wizard.target_area_ids):
                wizard.preview = False
                continue
            lines = [f"{area.display_name}: {rule.display_name}" for rule, area in wizard._get_missing_rules()]
            wizard.preview = "\n".join(lines) or self.env._("Nothing to create: all rules already exist.")

    def action_copy(self):
        self.ensure_one()
        if not self._get_source_rules():
            raise UserError(self.env._("The source valuation area has no rules for this valuation class."))
        created = self.env["product.account.determination"]
        for rule, area in self._get_missing_rules():
            created |= rule.copy({"valuation_area_id": area.id})
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Product Account Determination"),
            "res_model": "product.account.determination",
            "view_mode": "list,form",
            "domain": [("id", "in", created.ids)],
        }
