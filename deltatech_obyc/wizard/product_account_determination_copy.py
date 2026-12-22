# © 2026 Deltatech
# See README.rst file on addons root folder for license details

from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductAccountDeterminationCopy(models.TransientModel):
    _name = "product.account.determination.copy"
    _description = "Copy account determination rules to other valuation areas"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    valuation_class_id = fields.Many2one("product.valuation.class", string="Valuation Class", required=True)
    source_area_id = fields.Many2one(
        "valuation.area", string="Source Valuation Area", required=True, domain="[('company_id', '=', company_id)]"
    )
    target_area_ids = fields.Many2many(
        "valuation.area", string="Target Valuation Areas", required=True, domain="[('company_id', '=', company_id)]"
    )
    preview = fields.Text(compute="_compute_preview")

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
        rules = self.env["product.account.determination"]
        missing = []
        for area in self.target_area_ids - self.source_area_id:
            existing = rules.search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("valuation_class_id", "=", self.valuation_class_id.id),
                    ("valuation_area_id", "=", area.id),
                ]
            )
            existing_keys = {(r.transaction_key, r.account_modifier_id.id) for r in existing}
            for rule in self._get_source_rules():
                if (rule.transaction_key, rule.account_modifier_id.id) not in existing_keys:
                    missing.append((rule, area))
        return missing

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
