from odoo import models, fields, api
from datetime import date
from odoo.exceptions import ValidationError
import re


class BankCustomer(models.Model):
    _name = 'bank.customers'
    _description = 'Customers'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'customer_name'

    customer_id = fields.Char(
        string='Customer ID',
        readonly=True,
        copy=False
    )

    customer_name = fields.Char(
        string='Customer Name',
        required=True,
    )

    display_name = fields.Char(
        compute='_compute_display_name',
        store=True
    )

    image = fields.Image(string='Photo')

    dob = fields.Date(string='Date of Birth')

    age = fields.Integer(
        string='Age',
        compute='_compute_age',
        store=True
    )

    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other')
    ], string='Gender')

    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')

    street = fields.Char()
    city = fields.Char()
    zip = fields.Char(string='ZIP')

    state_id = fields.Many2one(
        'res.country.state',
        string='State'
    )

    country_id = fields.Many2one(
        'res.country',
        string='Country'
    )

    branch_id = fields.Many2one(
        'bank.branches',
        string='Branch',
        required=True
    )

    identification = fields.Selection([
        ('aadhar_no', 'Aadhaar No'),
        ('pan_no', 'PAN No')
    ],
        string='Identification',
        required=True
    )

    aadhar_no = fields.Char(string='Aadhaar Number')
    pan_no = fields.Char(string='PAN Number')

    kyc_document = fields.Binary(string='KYC Document')

    kyc_status = fields.Selection([
        ('pending', 'Pending'),
        ('verified', 'Verified'),
        ('rejected', 'Rejected')
    ],
        string='KYC Status',
        default='pending',
    )

    nominee_name = fields.Char(string='Nominee Name')
    nominee_relation = fields.Char(string='Relation')
    nominee_phone = fields.Char(string='Nominee Phone')

    status = fields.Selection([
        ('new', 'New'),
        ('registered', 'Registered')
    ],
        string='Status',
        default='new',
    )

    user_id = fields.Many2one(
        'res.users',
        string='Login User'
    )

    account_ids = fields.One2many(
        'bank.accounts',
        'customer_id',
        string='Account'
    )

    @api.depends('customer_id', 'customer_name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = (
                f"{rec.customer_name} [{rec.customer_id}]"
                if rec.customer_id else rec.customer_name
            )

    @api.depends('dob')
    def _compute_age(self):
        today = date.today()
        for rec in self:
            if rec.dob:
                rec.age = (
                    today.year
                    - rec.dob.year
                    - ((today.month, today.day) < (rec.dob.month, rec.dob.day))
                )
            else:
                rec.age = 0

    @api.constrains('age')
    def _check_age(self):
        for rec in self:
            if rec.age and rec.age < 18:
                raise ValidationError(
                    "Customer must be at least 18 years old."
                )

    @api.constrains('aadhar_no')
    def _check_aadhar(self):
        for rec in self:
            if rec.aadhar_no and not re.fullmatch(r'\d{12}', rec.aadhar_no):
                raise ValidationError(
                    "Aadhaar must be 12 digits."
                )

    @api.constrains('pan_no')
    def _check_pan(self):
        for rec in self:
            if rec.pan_no and not re.fullmatch(r'[A-Z]{5}[0-9]{4}[A-Z]', rec.pan_no):
                raise ValidationError(
                    "Invalid PAN format."
                )

    @api.model_create_multi
    def create(self, vals_list):

        for vals in vals_list:
            last = self.search([], order='id desc', limit=1)
            if last and last.customer_id:
                num = int(last.customer_id.replace('CUST', '')) + 1
            else:
                num = 1

            vals['customer_id'] = 'CUST' + str(num).zfill(4)

        return super().create(vals_list)

    def action_register(self):
        self.ensure_one()

        if self.kyc_status != 'verified':
            raise ValidationError(
                "Customer KYC must be verified before account registration."
            )

        self.status = 'registered'

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'bank.accounts',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_customer_id': self.id,
            }
        }