from odoo import fields, models, api
from datetime import date
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


class BankFD(models.Model):
    _name = 'bank.fds'
    _description = 'Fixed Deposit'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'fd_number'
    _order = 'id desc'

    _fd_number_unique = models.Constraint(
        'UNIQUE(fd_number)',
        'FD Number must be unique.'
    )

    fd_number = fields.Char(
        string='FD Number',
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

    deposit_amount = fields.Monetary(
        string='Deposit Amount',
        currency_field="company_currency_id",
        required=True
    )

    interest_rate = fields.Float(
        string='Interest Rate (%)',
        compute='_compute_interest_rate',
        store=True
    )

    tenure_months = fields.Selection([
        ('6', '6 Months'),
        ('12', '12 Months'),
        ('24', '24 Months'),
        ('36', '36 Months'),
        ('60', '5 Years')
    ],
        string='Tenure',
        required=True
    )

    start_date = fields.Date(
        string='Start Date',
        default=fields.Date.today
    )

    confirmed_date = fields.Date(
        string='Confirmed Date',
        readonly=True
    )

    maturity_date = fields.Date(
        string='Maturity Date',
        compute='_compute_maturity_date',
        store=True
    )

    maturity_amount = fields.Monetary(
        string='Maturity Amount',
        currency_field="company_currency_id",
        compute='_compute_maturity_amount',
        store=True
    )

    maturity_action = fields.Selection([
        ('close', 'Credit to Account and Close'),
        ('renew', 'Auto Renew'),
    ],
        string='Maturity Action',
        required=True
    )

    status = fields.Selection([
        ('draft', 'Draft'),
        ('running', 'Running'),
        ('matured', 'Matured'),
        ('closed', 'Closed'),
        ('broken', 'Premature Closed'),
    ],
        string='Status',
        default='draft',
        tracking=True
    )

    company_currency_id = fields.Many2one("res.currency",
                                          default=lambda self: self.env.ref("base.INR").id)

    @api.constrains('deposit_amount')
    def _check_deposit_amount(self):
        for rec in self:
            if rec.deposit_amount < 1000:
                raise ValidationError(
                    'Minimum FD amount is 1000.'
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            last = self.search([], order='id desc', limit=1)

            if last and last.fd_number:
                num = int(last.fd_number.replace('FD', '')) + 1
            else:
                num = 1

            vals['fd_number'] = 'FD' + str(num).zfill(4)

        return super().create(vals_list)

    @api.depends('tenure_months')
    def _compute_interest_rate(self):
        rate_map = {
            '6': 5.5,
            '12': 6.5,
            '24': 7.0,
            '36': 7.25,
            '60': 7.5,
        }

        for rec in self:
            rec.interest_rate = rate_map.get(
                rec.tenure_months,
                0.0
            )

    @api.depends('start_date', 'tenure_months')
    def _compute_maturity_date(self):
        for rec in self:
            if rec.start_date and rec.tenure_months:
                rec.maturity_date = (
                        rec.start_date +
                        relativedelta(
                            months=int(rec.tenure_months)
                        )
                )
            else:
                rec.maturity_date = False

    @api.depends(
        'deposit_amount',
        'interest_rate',
        'tenure_months'
    )
    def _compute_maturity_amount(self):
        for rec in self:
            if (
                    rec.deposit_amount
                    and rec.interest_rate
                    and rec.tenure_months
            ):
                months = int(rec.tenure_months)

                interest = (
                                   rec.deposit_amount *
                                   rec.interest_rate *
                                   months
                           ) / 1200

                rec.maturity_amount = (
                        rec.deposit_amount + interest
                )
            else:
                rec.maturity_amount = 0

    def action_confirm(self):
        for rec in self:

            if rec.status != 'draft':
                raise ValidationError(
                    'Only draft FD can be confirmed.'
                )

            account = rec.account_id

            if account.status != 'active':
                raise ValidationError(
                    'Account must be active.'
                )

            if account.current_balance < rec.deposit_amount:
                raise ValidationError(
                    'Insufficient Balance.'
                )

            remaining_balance = (
                    account.current_balance
                    - rec.deposit_amount
            )

            if remaining_balance < account.min_balance:
                raise ValidationError(
                    'Minimum balance limit reached.'
                )

            account.current_balance = remaining_balance

            self.env['bank.transactions'].create({
                'account_id': account.id,
                'transaction_type': 'withdraw',
                'mode': 'online',
                'amount': rec.deposit_amount,
                'debit': rec.deposit_amount,
                'credit': 0,
                'status': 'done',
                'reference': f'FD Booking {rec.fd_number}',
            })

            rec.confirmed_date = fields.Date.today()
            rec.status = 'running'

    def action_break_fd(self):
        for rec in self:

            if rec.status != 'running':
                raise ValidationError(
                    'Only running FD can be broken.'
                )

            today = date.today()

            diff = relativedelta(today, rec.start_date)
            months_completed = diff.years * 12 + diff.months

            # 1% lower rate for premature close
            effective_rate = rec.interest_rate - 1

            if effective_rate < 0:
                effective_rate = 0

            earned_interest = (
                                      rec.deposit_amount *
                                      effective_rate *
                                      months_completed
                              ) / 1200

            payout = (
                    rec.deposit_amount +
                    earned_interest
            )

            rec.account_id.current_balance += payout

            self.env['bank.transactions'].create({
                'account_id': rec.account_id.id,
                'transaction_type': 'deposit',
                'mode': 'online',
                'amount': payout,
                'credit': payout,
                'debit': 0,
                'status': 'done',
                'reference': f'Premature FD Close {rec.fd_number}',
            })

            rec.status = 'broken'

    def cron_check_fd_maturity(self):
        today = date.today()

        fds = self.search([
            ('status', '=', 'running'),
            ('maturity_date', '<=', today)
        ])

        for rec in fds:

            if rec.maturity_action == 'close':

                rec.account_id.current_balance += (
                    rec.maturity_amount
                )

                self.env['bank.transactions'].create({
                    'account_id': rec.account_id.id,
                    'transaction_type': 'deposit',
                    'mode': 'online',
                    'amount': rec.maturity_amount,
                    'credit': rec.maturity_amount,
                    'debit': 0,
                    'status': 'done',
                    'reference': f'FD Maturity {rec.fd_number}',
                })

                rec.status = 'closed'

            elif rec.maturity_action == 'renew':

                new_fd = self.create({
                    'account_id': rec.account_id.id,
                    'deposit_amount': rec.maturity_amount,
                    'tenure_months': rec.tenure_months,
                    'maturity_action': rec.maturity_action,
                })

                new_fd.status = 'running'
                new_fd.confirmed_date = fields.Date.today()

                rec.status = 'closed'
