from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import date


class BankLoanPayment(models.Model):
    _name = 'bank.loan.payment'
    _description = 'Loan Payment'
    _order = 'payment_date asc'

    payment_date = fields.Date(
        required=True
    )

    loan_id = fields.Many2one(
        'bank.loans',
        required=True
    )

    account_id = fields.Many2one(
        related='loan_id.account_id',
        store=True,
        readonly=True
    )

    amount = fields.Monetary(
        currency_field="company_currency_id",
        required=True
    )

    penalty_amount = fields.Monetary(
        currency_field="company_currency_id",
        default=0
    )

    total_amount = fields.Monetary(
        currency_field="company_currency_id",
        compute='_compute_total_amount',
        store=True
    )

    penalty_added = fields.Boolean(
        default=False
    )

    status = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done'),
        ('fail', 'Fail'),
        ('due', 'Due')
    ], default='draft')

    company_currency_id = fields.Many2one("res.currency",
                                          default=lambda self: self.env.ref("base.INR").id)

    @api.depends('amount', 'penalty_amount')
    def _compute_total_amount(self):

        for rec in self:

            rec.total_amount = (
                rec.amount +
                rec.penalty_amount
            )

    def action_pay(self):

        self.ensure_one()

        if self.status == 'done':
            raise ValidationError(
                'Payment already completed.'
            )

        if self.amount <= 0:
            raise ValidationError(
                'Payment amount must be greater than 0.'
            )

        account = self.account_id
        pay_amount = self.total_amount

        # insufficient balance
        if account.current_balance < pay_amount:

            self.status = 'fail'

            raise ValidationError(
                'Insufficient Balance.'
            )

        # minimum balance check
        remaining_balance = (
            account.current_balance -
            pay_amount
        )

        if remaining_balance < account.min_balance:

            self.status = 'fail'

            raise ValidationError(
                'Minimum balance limit reached.'
            )

        # deduct amount
        account.current_balance -= pay_amount

        # payment success
        self.status = 'done'

        # transaction entry
        self.env['bank.transactions'].create({
            'account_id': account.id,
            'transaction_type': 'withdraw',
            'mode': 'online',
            'amount': pay_amount,
            'debit': pay_amount,
            'credit': 0,
            'status': 'done',
            'reference': f'Loan Payment {self.loan_id.loan_number}',
        })

        # recompute
        self.loan_id._compute_paid_amount()
        self.loan_id._compute_remaining_amount()

        # complete loan
        if self.loan_id.remaining_amount <= 0:

            self.loan_id.state = 'completed'

        elif self.loan_id.state == 'approved':

            self.loan_id.state = 'running'

    # ==========================================
    # CRON
    # ==========================================

    @api.model
    def cron_check_due_payments(self):

        today = date.today()

        payments = self.search([
            ('status', 'in', ['draft', 'due'])
        ])

        for rec in payments:

            # ==================================
            # FLEXIBLE LOAN
            # ==================================

            # no monthly due logic
            if rec.loan_id.repayment_type == 'flexible':
                continue

            # ==================================
            # EMI / BULLET
            # ==================================

            if (
                rec.payment_date
                and rec.payment_date < today
            ):

                # mark due
                if rec.status == 'draft':
                    rec.status = 'due'

                # add penalty once
                if not rec.penalty_added:

                    rec.penalty_amount += 100
                    rec.penalty_added = True