{
    "name": "Bank_Management_System",
    "version": "19.0.1.0.0",

    "depends": [
        "base",
        "mail",
        "hr",
    ],

    "data": [
        "security/ir.model.access.csv",
        "security/group.xml",
        "security/record_rules_admins.xml",
        "security/record_rules_users.xml",
        "data/ir_cron.xml",
        "views/branches.xml",
        "views/customers.xml",
        "views/account_statement_template.xml",
        "views/accounts.xml",
        "views/transactions.xml",
        "views/fixed_deposit.xml",
        "views/loans.xml",
        "views/loan.payment.xml",
        "wizard/account_active.xml",
        "wizard/transaction_msg.xml"
    ],

    "application": True,
    "installable": True,
}
