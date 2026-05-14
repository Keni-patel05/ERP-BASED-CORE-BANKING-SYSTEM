from odoo import models, fields, api


class BankBranch(models.Model):
    _name = 'bank.branches'
    _description = 'Branches'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'display_name'

    name = fields.Char(
        string='Branch Name',
        required=True,
    )
    branch_code = fields.Char(
        string='Branch Code',
        readonly=True,
        copy=False
    )
    display_name = fields.Char(
        compute='_compute_display_name',
        store=True
    )
    ifsc_code = fields.Char(
        string='IFSC Code',
        readonly=True,
        copy=False
    )
    branch_type = fields.Selection([
        ('main', 'Main'),
        ('regional', 'Regional'),
        ('urban', 'Urban'),
        ('rural', 'Rural'),
    ], required=True)

    status = fields.Selection([
        ('active', 'Active'),
        ('closed', 'Closed')
    ], tracking=True)

    manager_id = fields.Many2one(
         'hr.employee',
        string='Branch Manager',
        tracking=True
    )

    employee_ids = fields.Many2many(
        'hr.employee',
        string='Employees'
    )

    employee_count = fields.Integer(
        compute='_compute_counts',
        string='Employees'
    )

    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    street = fields.Char(string='Street')
    city = fields.Char(string='City')

    state_id = fields.Many2one(
        'res.country.state',
        string='State'
    )

    zip = fields.Char(string='ZIP')

    country_id = fields.Many2one(
        'res.country',
        string='Country'
    )

    working_hours = fields.Char(
        string='Working Hours',
        default='10:00 AM - 7:00 PM'
    )

    customer_ids = fields.One2many(
        'bank.customers',
        'branch_id',
        string='Customers'
    )

    customer_count = fields.Integer(
        string='Customers',
        compute='_compute_customer_count'
    )

    @api.depends('customer_ids')
    def _compute_customer_count(self):
        for rec in self:
            rec.customer_count = len(rec.customer_ids)

    @api.depends('name', 'branch_code')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.branch_code}] {rec.name}" if rec.branch_code else rec.name

    @api.depends('employee_ids')
    def _compute_counts(self):
        for rec in self:
            rec.employee_count = len(rec.employee_ids)

    @api.model_create_multi
    def create(self, vals_list):

        for vals in vals_list:

            last = self.search([], order='id desc', limit=1)

            if last and last.branch_code:
                number = int(last.branch_code.replace('BR', '')) + 1
            else:
                number = 1

            branch_code = 'BR' + str(number).zfill(4)
            vals['branch_code'] = branch_code

            vals['ifsc_code'] = f"BKMS0{branch_code}"

        return super().create(vals_list)

    def action_activate(self):
        self.write({'status': 'active'})

    def action_close(self):
        self.write({'status': 'closed'})