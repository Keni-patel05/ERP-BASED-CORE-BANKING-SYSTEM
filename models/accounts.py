from odoo import fields, models, api
from datetime import date


class Account(models.Model):
    _name = 'bank.accounts'
    _description = 'Bank Accounts'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'account_number'

    opened_date = fields.Datetime(
        string='Opened Date',
        default=fields.Datetime.now,
        readonly=True
    )

    account_number = fields.Char(
        string='Account Number',
        readonly=True,
        copy=False
    )

    customer_id = fields.Many2one(
        'bank.customers',
        string='Account Holder',
        required=True,
        readonly=True,
    )

    branch_id = fields.Many2one(
        'bank.branches',
        related='customer_id.branch_id',
        string='Branch',
        store=True,
        readonly=True
    )

    account_type = fields.Selection([
        ('savings', 'Savings'),
        ('current', 'Current'),
    ],
        string='Account Type',
        required=True,
    )

    current_balance = fields.Monetary(
        string='Current Balance',
        currency_field="company_currency_id",
        default=0.0,
        readonly=True,
    )

    min_balance = fields.Monetary(
        string='Minimum Balance',
        currency_field="company_currency_id",
        compute='_compute_account_rules',
        store=True,
        readonly=True
    )

    interest_rate = fields.Float(
        string='Interest Rate (%)',
        compute='_compute_account_rules',
        store=True,
        readonly=True
    )

    status = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('closed', 'Closed'),
    ],
        string='Status',
        default='draft',
        tracking=True
    )

    user_id = fields.Many2one(
        'res.users',
        related='customer_id.user_id',
        string='Login User',
        store=True,
        readonly=True
    )

    transaction_ids = fields.One2many(
        'bank.transactions',
        'account_id',
        string='Transactions'
    )

    total_credit = fields.Float(
        string='Total Credit',
        compute='_compute_transaction_totals'
    )

    total_debit = fields.Float(
        string='Total Debit',
        compute='_compute_transaction_totals'
    )

    total_amount = fields.Float(
        string='Total Amount',
        compute='_compute_transaction_totals'
    )

    net_total = fields.Float(
        string='Net Total',
        compute='_compute_transaction_totals'
    )

    company_currency_id = fields.Many2one("res.currency",
                                          default=lambda self: self.env.ref("base.INR").id)

    @api.depends(
        'transaction_ids.credit',
        'transaction_ids.debit',
        'transaction_ids.amount'
    )
    def _compute_transaction_totals(self):
        for rec in self:
            rec.total_credit = sum(
                rec.transaction_ids.mapped('credit')
            )

            rec.total_debit = sum(
                rec.transaction_ids.mapped('debit')
            )

            rec.total_amount = sum(
                rec.transaction_ids.mapped('amount')
            )

            rec.net_total = (
                    rec.total_credit - rec.total_debit
            )

    @api.depends('account_type')
    def _compute_account_rules(self):
        for rec in self:
            if rec.account_type == 'savings':
                rec.min_balance = 1500
                rec.interest_rate = 3.0

            elif rec.account_type == 'current':
                rec.min_balance = 5000
                rec.interest_rate = 0.0

            else:
                rec.min_balance = 0.0
                rec.interest_rate = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            last = self.search([], order='id desc', limit=1)

            if last and last.account_number:
                num = int(last.account_number.replace('AC', '')) + 1
            else:
                num = 1

            vals['account_number'] = 'AC' + str(num).zfill(4)

        return super().create(vals_list)

    def action_activate(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Activate Account',
            'res_model': 'account.activation',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_account_id': self.id
            }
        }

    def cron_apply_quarterly_interest(self):
        today = date.today()

        accounts = self.search([
            ('account_type', '=', 'savings'),
            ('status', '=', 'active')
        ])

        for account in accounts:

            if account.current_balance <= 0:
                continue

            if not account.opened_date:
                continue

            open_date = account.opened_date.date()

            months_passed = (
                    (today.year - open_date.year) * 12
                    + (today.month - open_date.month)
            )

            # exact month completion check
            if today.day < open_date.day:
                months_passed -= 1

            # allow only every 3 months
            if months_passed <= 0 or months_passed % 3 != 0:
                continue

            interest = (
                    account.current_balance
                    * account.interest_rate
                    / 100
                    / 4
            )

            account.current_balance += interest

            self.env['bank.transactions'].create({
                'account_id': account.id,
                'transaction_type': 'deposit',
                'mode': 'online',
                'amount': interest,
                'credit': interest,
                'debit': 0,
                'status': 'done',
                'reference': 'Quarterly Interest Credit',
            })

    # def action_transaction(self):
    #     self.ensure_one()
    #
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'name': 'Transaction',
    #         'res_model': 'bank.transaction',
    #         'view_mode': 'form',
    #         'target': 'current',
    #         'context': {
    #             'default_account_id': self.id,
    #         }
    #     }
