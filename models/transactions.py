from email.policy import default

from odoo import fields, models, api


class BankTransaction(models.Model):
    _name = 'bank.transactions'
    _description = 'Bank Transaction'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'transaction_id'
    _order = 'id desc'

    date = fields.Datetime(
        string='Date',
        default=fields.Datetime.now,
        readonly=True
    )

    transaction_id = fields.Char(
        string='Transaction ID',
        readonly=True,
        copy=False
    )

    account_id = fields.Many2one(
        'bank.accounts',
        string='Account Number',
        required=True,
        tracking=True
    )

    account_holder = fields.Many2one(
        related='account_id.customer_id',
        string='Account Holder',
        store=True,
        readonly=True
    )

    transaction_type = fields.Selection([
        ('deposit', 'Deposit'),
        ('withdraw', 'Withdraw'),
        ('transfer', 'Transfer'),
    ],
        string='Transaction Type',
        required=True,
        tracking=True
    )

    mode = fields.Selection([
        ('cash', 'Cash'),
        ('online', 'Online'),
        ('cheque', 'Cheque'),
    ],
        string='Mode',
        required=True
    )

    transfer_account_id = fields.Many2one(
        'bank.accounts',
        string='Transfer Account'
    )

    transfer_holder = fields.Many2one(
        related='transfer_account_id.customer_id',
        string='Transfer Holder',
        store=True,
        readonly=True
    )

    amount = fields.Monetary(
        string='Amount',
        currency_field="company_currency_id",
        required=True
    )

    debit = fields.Monetary(
        string='Debit',
        currency_field="company_currency_id",
        readonly=True
    )

    credit = fields.Monetary(
        string='Credit',
        currency_field="company_currency_id",
        readonly=True
    )

    status = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done'),
        ('fail', 'Fail'),
    ],
        string='Status',
        default='draft',
        tracking=True
    )

    reference = fields.Char(
        string='Reference'
    )

    company_currency_id = fields.Many2one("res.currency",
        default=lambda self: self.env.ref("base.INR").id)

    @api.model_create_multi
    def create(self, vals_list):
        for val in vals_list:
            last = self.search([], order='id desc', limit=1)

            if last and last.transaction_id:
                num = int(last.transaction_id.replace('TR', '')) + 1
            else:
                num = 1

            val['transaction_id'] = 'TR' + str(num).zfill(4)

        return super().create(vals_list)

    def action_confirm(self):
        self.ensure_one()

        account = self.account_id

        if self.amount <= 0:
            self.status = 'fail'
            return self._open_wizard(
                "Amount must be greater than zero."
            )

        if account.status != 'active':
            self.status = 'fail'
            return self._open_wizard(
                "Account is not active."
            )

        # ================= Deposit =================
        if self.transaction_type == 'deposit':
            account.current_balance += self.amount

            self.credit = self.amount
            self.debit = 0
            self.status = 'done'

            return self._open_wizard(
                "Deposit Successful"
            )

        # ================= Withdraw =================
        elif self.transaction_type == 'withdraw':
            remaining_balance = (
                account.current_balance - self.amount
            )

            if account.current_balance < self.amount:
                self.status = 'fail'
                return self._open_wizard(
                    "Insufficient Balance."
                )

            if remaining_balance < account.min_balance:
                self.status = 'fail'
                return self._open_wizard(
                    "Minimum balance limit reached."
                )

            account.current_balance = remaining_balance

            self.debit = self.amount
            self.credit = 0
            self.status = 'done'

            return self._open_wizard(
                "Withdrawal Successful"
            )

        # ================= Transfer =================
        elif self.transaction_type == 'transfer':

            if not self.transfer_account_id:
                self.status = 'fail'
                return self._open_wizard(
                    "Please select transfer account."
                )

            if self.transfer_account_id == account:
                self.status = 'fail'
                return self._open_wizard(
                    "Cannot transfer to same account."
                )

            if self.transfer_account_id.status != 'active':
                self.status = 'fail'
                return self._open_wizard(
                    "Receiver account is not active."
                )

            remaining_balance = (
                account.current_balance - self.amount
            )

            if account.current_balance < self.amount:
                self.status = 'fail'
                return self._open_wizard(
                    "Insufficient Balance."
                )

            if remaining_balance < account.min_balance:
                self.status = 'fail'
                return self._open_wizard(
                    "Minimum balance limit reached."
                )

            account.current_balance = remaining_balance
            self.transfer_account_id.current_balance += self.amount

            # Sender entry
            self.debit = self.amount
            self.credit = 0
            self.status = 'done'

            # Receiver entry
            self.env['bank.transactions'].create({
                'account_id': self.transfer_account_id.id,
                'transaction_type': 'deposit',
                'mode': self.mode,
                'amount': self.amount,
                'credit': self.amount,
                'debit': 0,
                'status': 'done',
                'reference': f"Transfer from {account.account_number}",
            })

            return self._open_wizard(
                "Transfer Successful"
            )

    def _open_wizard(self, message):
        wizard = self.env[
            'transaction.message.wizard'
        ].create({
            'message': message
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Transaction Status',
            'res_model': 'transaction.message.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }