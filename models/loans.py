from odoo import fields, models, api
from dateutil.relativedelta import relativedelta
from datetime import date
from odoo.exceptions import ValidationError


class BankLoan(models.Model):
    _name = 'bank.loans'
    _description = 'Bank Loans'
    _rec_name = 'loan_number'

    loan_number = fields.Char(
        readonly=True
    )

    account_id = fields.Many2one(
        'bank.accounts',
        string="Account Number",
        required=True
    )

    account_holder = fields.Many2one(
        related='account_id.customer_id',
        string="Account Holder",
        store=True,
        readonly=True
    )

    loan_amount = fields.Monetary(
        string="Loan Amount",
        currency_field="company_currency_id",
        required=True
    )

    payment_ids = fields.One2many(
        'bank.loan.payment',
        'loan_id',
        string="Payments"
    )

    repayment_type = fields.Selection([
        ('emi', 'EMI'),
        ('bullet', 'Bullet Payment'),
        ('flexible', 'Flexible Payment')
    ], string="Repayment Type")

    loan_type = fields.Selection([
        ('personal', 'Personal'),
        ('home', 'Home'),
        ('education', 'Education'),
        ('vehicle', 'Vehicle')
    ], string="Loan Type")

    tenure_months = fields.Selection([
        ('12', '12 Months'),
        ('24', '24 Months'),
        ('36', '36 Months'),
        ('60', '60 Months'),
        ('120', '120 Months'),
    ], string="Tenure")

    interest_rate = fields.Float(
        string="Interest Rate",
        compute="_compute_interest_rate",
        store=True
    )

    @api.depends('loan_type', 'tenure_months')
    def _compute_interest_rate(self):

        for rec in self:

            if not rec.loan_type or not rec.tenure_months:
                rec.interest_rate = 0
                continue

            months = int(rec.tenure_months)

            # base bank rates
            base_rates = {
                'personal': 11.5,
                'vehicle': 8.5,
                'home': 7.5,
                'education': 9.0,
            }

            rate = base_rates.get(
                rec.loan_type,
                0
            )

            # longer tenure = more risk
            if months <= 12:
                extra = 0

            elif months <= 36:
                extra = 0.5

            elif months <= 60:
                extra = 1.0

            else:
                extra = 1.5

            rec.interest_rate = rate + extra

    start_date = fields.Date(
        string="Start Date"
    )

    end_date = fields.Date(
        string="End Date",
        compute="_compute_end_date",
        store=True
    )

    @api.depends('start_date', 'tenure_months')
    def _compute_end_date(self):

        for rec in self:

            if rec.start_date and rec.tenure_months:

                rec.end_date = (
                        rec.start_date +
                        relativedelta(
                            months=int(rec.tenure_months)
                        )
                )

            else:
                rec.end_date = False

    emi_amount = fields.Monetary(
        string="EMI Amount",
        currency_field="company_currency_id",
        compute="_compute_emi",
        store=True
    )

    @api.depends(
        'loan_amount',
        'interest_rate',
        'tenure_months',
        'repayment_type'
    )
    def _compute_emi(self):

        for rec in self:

            if rec.repayment_type != 'emi':
                rec.emi_amount = 0
                continue

            if (
                    rec.loan_amount
                    and rec.interest_rate
                    and rec.tenure_months
            ):

                r = rec.interest_rate / 12 / 100
                n = int(rec.tenure_months)
                p = rec.loan_amount

                if r:

                    rec.emi_amount = (
                                             p * r * (1 + r) ** n
                                     ) / (
                                             (1 + r) ** n - 1
                                     )

                else:
                    rec.emi_amount = p / n

            else:
                rec.emi_amount = 0

    total_payable_amount = fields.Monetary(
        string="Total Payable",
        currency_field="company_currency_id",
        compute="_compute_total_payable_amount",
        store=True
    )

    @api.depends(
        'loan_amount',
        'interest_rate',
        'tenure_months',
        'emi_amount',
        'repayment_type'
    )
    def _compute_total_payable_amount(self):

        for rec in self:

            if not rec.loan_amount:
                rec.total_payable_amount = 0
                continue

            # EMI
            if rec.repayment_type == 'emi':

                rec.total_payable_amount = (
                        rec.emi_amount *
                        int(rec.tenure_months or 0)
                )

            # Bullet / Flexible
            else:

                interest = (
                        rec.loan_amount *
                        (rec.interest_rate / 100) *
                        (int(rec.tenure_months or 0) / 12)
                )

                rec.total_payable_amount = (
                        rec.loan_amount + interest
                )

    paid_amount = fields.Monetary(
        string="Paid Amount",
        currency_field="company_currency_id",
        compute="_compute_paid_amount",
        store=True
    )

    @api.depends(
        'payment_ids.total_amount',
        'payment_ids.status'
    )
    def _compute_paid_amount(self):

        for rec in self:
            payments = rec.payment_ids.filtered(
                lambda p: p.status == 'done'
            )

            rec.paid_amount = sum(
                payments.mapped('total_amount')
            )

    remaining_amount = fields.Monetary(
        string="Remaining Amount",
        currency_field="company_currency_id",
        compute="_compute_remaining_amount",
        store=True
    )

    @api.depends(
        'total_payable_amount',
        'paid_amount'
    )
    def _compute_remaining_amount(self):

        for rec in self:
            rec.remaining_amount = (
                    rec.total_payable_amount -
                    rec.paid_amount
            )

    next_due_date = fields.Date(
        string="Next Due Date",
        compute="_compute_next_due_date",
        store=True
    )

    @api.depends(
        'repayment_type',
        'payment_ids.payment_date',
        'payment_ids.status',
        'end_date'
    )
    def _compute_next_due_date(self):

        today = date.today()

        for rec in self:

            # Flexible payment
            if rec.repayment_type == 'flexible':
                # customer can pay anytime
                rec.next_due_date = rec.end_date
                continue

            # EMI / Bullet
            pending_payment = rec.payment_ids.filtered(
                lambda p:
                p.status in ['draft', 'due']
                and p.payment_date
                and p.payment_date >= today
            )

            pending_payment = pending_payment.sorted(
                key=lambda p: p.payment_date
            )

            rec.next_due_date = (
                pending_payment[0].payment_date
                if pending_payment else False
            )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], default='draft')

    overdue_warning = fields.Boolean(
        string="Overdue Warning",
        compute="_compute_overdue_warning",
        store=True
    )

    company_currency_id = fields.Many2one("res.currency",
                                          default=lambda self: self.env.ref("base.INR").id)

    @api.depends(
        'end_date',
        'remaining_amount'
    )
    def _compute_overdue_warning(self):

        today = date.today()

        for rec in self:
            rec.overdue_warning = bool(
                rec.end_date
                and rec.end_date < today
                and rec.remaining_amount > 0
            )

    @api.model
    def cron_check_overdue_loans(self):

        loans = self.search([])

        loans._compute_overdue_warning()

    def generate_payment_schedule(self):

        for rec in self:

            if rec.payment_ids:
                continue

            # EMI
            if rec.repayment_type == 'emi':

                for i in range(
                        int(rec.tenure_months)
                ):
                    due_date = (
                            rec.start_date +
                            relativedelta(months=i + 1)
                    )

                    self.env[
                        'bank.loan.payment'
                    ].create({
                        'loan_id': rec.id,
                        'payment_date': due_date,
                        'amount': rec.emi_amount,
                        'status': 'draft'
                    })

            # Bullet
            elif rec.repayment_type == 'bullet':

                self.env[
                    'bank.loan.payment'
                ].create({
                    'loan_id': rec.id,
                    'payment_date': rec.end_date,
                    'amount': rec.total_payable_amount,
                    'status': 'draft'
                })

            # Flexible
            elif rec.repayment_type == 'flexible':

                # no auto schedule
                # user pays manually anytime
                pass

    def action_approve_loan(self):

        for rec in self:

            if rec.loan_amount <= 0:
                raise ValidationError(
                    'Loan amount must be greater than 0.'
                )

            if not rec.start_date:
                raise ValidationError(
                    'Please select start date.'
                )

            # state
            if rec.repayment_type in ['emi', 'flexible']:
                rec.state = 'approved'

            elif rec.repayment_type == 'bullet':
                rec.state = 'running'

            # add amount to account
            rec.account_id.current_balance += (
                rec.loan_amount
            )

            # transaction
            self.env['bank.transactions'].create({
                'account_id': rec.account_id.id,
                'transaction_type': 'deposit',
                'mode': 'online',
                'amount': rec.loan_amount,
                'credit': rec.loan_amount,
                'debit': 0,
                'status': 'done',
                'reference': f'Loan Disbursement {rec.loan_number}',
            })

            # generate schedule
            rec.generate_payment_schedule()

    @api.model_create_multi
    def create(self, vals_list):

        for vals in vals_list:

            last = self.search(
                [],
                order='id desc',
                limit=1
            )

            if last and last.loan_number:

                num = int(
                    last.loan_number.replace(
                        'LN',
                        ''
                    )
                ) + 1

            else:
                num = 1

            vals['loan_number'] = (
                    'LN' + str(num).zfill(4)
            )

        return super().create(vals_list)

    payment_count = fields.Integer(
        string="Payments",
        compute="_compute_payment_count"
    )

    pending_payment_count = fields.Integer(
        string="Pending",
        compute="_compute_payment_count"
    )

    due_payment_count = fields.Integer(
        string="Due",
        compute="_compute_payment_count"
    )

    @api.depends(
        'payment_ids',
        'payment_ids.status'
    )
    def _compute_payment_count(self):

        for rec in self:
            rec.payment_count = len(
                rec.payment_ids
            )

            rec.pending_payment_count = len(
                rec.payment_ids.filtered(
                    lambda p: p.status == 'draft'
                )
            )

            rec.due_payment_count = len(
                rec.payment_ids.filtered(
                    lambda p: p.status == 'due'
                )
            )

    def action_view_payments(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Payments',
            'res_model': 'bank.loan.payment',
            'view_mode': 'list,form',
            'domain': [('loan_id', '=', self.id)],
            'context': {
                'default_loan_id': self.id
            }
        }

    def action_view_pending_payments(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Pending Payments',
            'res_model': 'bank.loan.payment',
            'view_mode': 'list,form',
            'domain': [
                ('loan_id', '=', self.id),
                ('status', '=', 'draft')
            ],
            'context': {
                'default_loan_id': self.id
            }
        }

    def action_view_due_payments(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Due Payments',
            'res_model': 'bank.loan.payment',
            'view_mode': 'list,form',
            'domain': [
                ('loan_id', '=', self.id),
                ('status', '=', 'due')
            ],
            'context': {
                'default_loan_id': self.id
            }
        }
