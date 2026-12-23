# ©  2024 Deltatech
#              Dorin Hongu <dhongu(@)gmail(.)com
# See README.rst file on addons root folder for license details


from odoo import api, fields, models
from odoo.exceptions import UserError

from .product_valuation import (
    _PARAM_COMPANY,
    _PARAM_LAST_DURATION,
    _PARAM_LAST_RUN,
    _PARAM_LAST_STEP,
    _PARAM_NOTIFY_UID,
    _PARAM_STEP,
    _PARAM_STEP5_LAST_PID,
    STEP_LABELS,
)

_CRON_XMLID = "deltatech_stock_valuation.ir_cron_auto_refresh_valuation"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    module_deltatech_stock_valuation = fields.Boolean("Stock Valuation", readonly=True)
    valuation_area_level = fields.Selection(related="company_id.valuation_area_level", readonly=False)

    refresh_valuation_step_info = fields.Char(
        string="Next Refresh Step",
        compute="_compute_refresh_valuation_step_info",
    )
    is_refresh_running = fields.Boolean(
        string="Background Refresh Running",
        compute="_compute_refresh_valuation_step_info",
    )
    refresh_valuation_progress_info = fields.Char(
        string="Last Refresh Progress",
        compute="_compute_refresh_valuation_step_info",
    )

    @api.depends("valuation_area_level")
    def _compute_refresh_valuation_step_info(self):
        ICP = self.env["ir.config_parameter"].sudo()
        step = int(ICP.get_param(_PARAM_STEP, "1"))
        label = STEP_LABELS.get(step, STEP_LABELS[1])
        if step == 5:
            last_pid = int(ICP.get_param(_PARAM_STEP5_LAST_PID, "0"))
            if last_pid:
                label = f"{label} (from product {last_pid})"

        cron = self.env.ref(_CRON_XMLID, raise_if_not_found=False)
        running = bool(cron and cron.sudo().active)

        last_step = ICP.get_param(_PARAM_LAST_STEP)
        last_run = ICP.get_param(_PARAM_LAST_RUN)
        last_duration = ICP.get_param(_PARAM_LAST_DURATION)
        if last_step and last_run:
            progress = self.env._(
                "Last: %(label)s at %(when)s (%(s)ss)",
                label=STEP_LABELS.get(int(last_step), ""),
                when=last_run,
                s=last_duration or "?",
            )
        else:
            progress = self.env._("No background refresh has run yet.")

        for rec in self:
            rec.refresh_valuation_step_info = label
            rec.is_refresh_running = running
            rec.refresh_valuation_progress_info = progress

    def set_values(self):
        res = super().set_values()
        self.company_id.set_stock_valuation_at_company_level()
        return res

    def _check_refresh_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(self.env._("Only System Administrator can do this action!"))

    def _check_refresh_company(self, step):
        """Pașii și cursorul ciclului sunt globali: un ciclu început pentru o companie
        nu poate fi continuat din alta și nu se amestecă cu cel din fundal."""
        cron = self.env.ref(_CRON_XMLID, raise_if_not_found=False)
        if cron and cron.sudo().active:
            raise UserError(self.env._("A background recompute is already running."))
        ICP = self.env["ir.config_parameter"].sudo()
        company_id = int(ICP.get_param(_PARAM_COMPANY) or 0)
        company = self.env["res.company"].sudo().browse(company_id).exists()
        if step != 1 and company and company != self.company_id:
            raise UserError(
                self.env._(
                    "A refresh cycle was started for company %(company)s. "
                    "Switch to that company to continue it, or reset it to Step 1.",
                    company=company.name,
                )
            )
        ICP.set_param(_PARAM_COMPANY, str(self.company_id.id))

    def _check_valuation_accounts(self):
        """Recalculul istoricului cere cel puțin un cont de evaluare a stocului."""
        company = self.company_id
        company.set_stock_valuation_at_company_level()
        accounts = self.env["account.account"].with_company(company)
        if not accounts.search_count([("is_for_stock_valuation", "=", True)], limit=1):
            raise UserError(
                self.env._(
                    "There is no stock valuation account. Set the stock valuation account on the "
                    "product categories or check 'Stock Valuation' on the account, then recompute."
                )
            )

    def refresh_stock_valuation(self):
        if self.valuation_area_level != "company":
            return
        self._check_refresh_access()
        self._check_valuation_accounts()

        ICP = self.env["ir.config_parameter"].sudo()
        step = int(ICP.get_param(_PARAM_STEP, "1"))
        self._check_refresh_company(step)
        History = self.env["product.valuation.history"].with_company(self.company_id)

        if step in (1, 2, 3, 4, 6):
            History._recompute_all_amount(execute_step=[step])
            next_step = step + 1
            ICP.set_param(_PARAM_STEP, str(next_step))
        elif step == 5:
            last_pid = int(ICP.get_param(_PARAM_STEP5_LAST_PID, "0"))
            next_pid = History._recompute_step5_batch(product_id_start=last_pid)
            if next_pid is not None:
                ICP.set_param(_PARAM_STEP5_LAST_PID, str(next_pid))
                next_step = 5  # stay at step 5 until all products done
            else:
                ICP.set_param(_PARAM_STEP5_LAST_PID, "0")
                next_step = 6
                ICP.set_param(_PARAM_STEP, str(next_step))
        elif step == 7:
            History.env["product.valuation"]._recompute_all_amount()
            next_step = 1
            ICP.set_param(_PARAM_STEP, str(next_step))
            ICP.set_param(_PARAM_COMPANY, "")
        else:
            next_step = 1
            ICP.set_param(_PARAM_STEP, str(next_step))

        label_done = STEP_LABELS.get(step, "")
        label_next = STEP_LABELS.get(next_step, STEP_LABELS[1])

        if step == 5 and next_step == 5:
            last_pid = int(ICP.get_param(_PARAM_STEP5_LAST_PID, "0"))
            msg = self.env._(
                "%(done)s — processed up to product %(pid)s. Press again to continue.", done=label_done, pid=last_pid
            )
            msg_type = "info"
        elif next_step == 1:
            msg = self.env._("%(done)s completed. Refresh cycle finished. Ready to restart.", done=label_done)
            msg_type = "success"
        else:
            msg = self.env._("%(done)s completed. Next: %(next)s", done=label_done, next=label_next)
            msg_type = "info"

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Stock Valuation Refresh"),
                "message": msg,
                "type": msg_type,
                "sticky": False,
            },
        }

    def reset_refresh_valuation_step(self):
        self._check_refresh_access()
        # Un ciclu de fundal activ își păstrează compania în parametri: golirea ei ar muta
        # următorul pas pe compania cronului. Resetul se face doar după oprirea ciclului.
        cron = self.env.ref(_CRON_XMLID, raise_if_not_found=False)
        if cron and cron.sudo().active:
            raise UserError(
                self.env._("A background recompute is running. Stop it before resetting the refresh progress.")
            )
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(_PARAM_STEP, "1")
        ICP.set_param(_PARAM_STEP5_LAST_PID, "0")
        ICP.set_param(_PARAM_COMPANY, "")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Reset"),
                "message": self.env._("Refresh step reset to Step 1."),
                "type": "warning",
                "sticky": False,
            },
        }

    def recompute_product_valuation(self):
        if self.valuation_area_level != "company":
            return
        if not self.env.user.has_group("base.group_system"):
            raise UserError(self.env._("Only System Administrator can do this action!"))
        self.env["product.valuation"].with_company(self.company_id)._recompute_all_amount()

    def action_recompute_in_background(self):
        """Single-click background recompute: restart the cycle at step 1 and let the
        cron run all 7 steps automatically. The cron keeps track of the current step
        and notifies the initiating user after each step."""
        if self.valuation_area_level != "company":
            return
        self._check_refresh_access()

        cron = self.env.ref(_CRON_XMLID, raise_if_not_found=False)
        # Guard against a double start: if a run is already in progress, do nothing
        # so the user cannot restart the cycle mid-way by clicking again.
        if cron and cron.sudo().active:
            return self._notification(
                self.env._("Background Recompute"),
                self.env._("A background recompute is already running."),
                "warning",
            )
        self._check_valuation_accounts()

        ICP = self.env["ir.config_parameter"].sudo()
        # Restart a clean cycle and remember who should be notified.
        ICP.set_param(_PARAM_STEP, "1")
        ICP.set_param(_PARAM_STEP5_LAST_PID, "0")
        ICP.set_param(_PARAM_NOTIFY_UID, str(self.env.uid))
        # cronul nu are context de companie: se reține compania pentru tot ciclul
        ICP.set_param(_PARAM_COMPANY, str(self.company_id.id))

        if cron:
            # Activate and trigger promptly instead of waiting for the next schedule.
            cron.sudo().write({"active": True, "nextcall": fields.Datetime.now()})
            cron.sudo()._trigger()
        # Reload the settings so the button immediately flips to "Stop" (the run is now
        # active) and the user cannot press the start button again.
        return {"type": "ir.actions.client", "tag": "reload"}

    def start_auto_refresh(self):
        self._check_refresh_access()
        self._check_valuation_accounts()
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(_PARAM_NOTIFY_UID, str(self.env.uid))
        # reluarea continuă ciclul companiei care l-a început; un ciclu nou e al companiei curente
        if ICP.get_param(_PARAM_STEP, "1") == "1" or not ICP.get_param(_PARAM_COMPANY):
            ICP.set_param(_PARAM_COMPANY, str(self.company_id.id))
        cron = self.env.ref(_CRON_XMLID, raise_if_not_found=False)
        if cron:
            cron.sudo().active = True
            cron.sudo()._trigger()
        return self._notification(
            self.env._("Auto Refresh"),
            self.env._("Auto refresh started. It will run every 2 minutes until complete."),
            "success",
        )

    def stop_auto_refresh(self):
        self._check_refresh_access()
        cron = self.env.ref(_CRON_XMLID, raise_if_not_found=False)
        if cron:
            cron.sudo().active = False
        # Reload so the "Stop" button flips back to "Recompute All (Background)".
        return {"type": "ir.actions.client", "tag": "reload"}

    def _notification(self, title, message, msg_type):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": msg_type,
                "sticky": False,
            },
        }
