from odoo import models, fields


class TransactionMessageWizard(models.TransientModel):
    _name = 'transaction.message'
    _description = 'Transaction Message'

    message = fields.Text(
        string='Message',
        readonly=True
    )

    def action_ok(self):
        return {
            'type': 'ir.actions.act_window_close'
        }