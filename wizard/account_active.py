from odoo import models, fields
from odoo.exceptions import ValidationError


class AccountActivationWizard(models.TransientModel):
    _name = 'account.activation'
    _description = 'Account Activation'

    account_id = fields.Many2one(
        'bank.accounts',
        string='Account',
        required=True
    )

    deposit_amount = fields.Float(
        string='Opening Deposit',
        required=True
    )

    def action_confirm(self):
        self.ensure_one()

        account = self.account_id

        if account.status != 'draft':
            raise ValidationError(
                'Only draft accounts can be activated.'
            )

        if self.deposit_amount < account.min_balance:
            raise ValidationError(
                f'Minimum balance required is {account.min_balance}'
            )

        # Update account balance
        account.current_balance += self.deposit_amount

        # Create initial deposit transaction
        self.env['bank.transactions'].create({
            'account_id': account.id,
            'transaction_type': 'deposit',
            'mode': 'cash',
            'amount': self.deposit_amount,
            'credit': self.deposit_amount,
            'debit': 0,
            'status': 'done',
            'reference': 'Initial Deposit',
        })

        # Activate account
        account.status = 'active'

        return {
            'type': 'ir.actions.act_window_close'
        }