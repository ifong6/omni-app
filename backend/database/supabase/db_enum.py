"""
Database table and schema constants.

This module defines database table names and schema constants
to ensure consistency across the application.
"""


class DBTable_Enum:
    # Schema names
    FINANCE_SCHEMA = "Finance"

    # Table names with schema
    QUOTATION_TABLE = '"Finance".quotation'
    COMPANY_TABLE = '"Finance".company'
    FLOW_TABLE = '"Finance".flow'
    USER_TABLE = '"Finance"."user"'
    INVOICE_TABLE = '"Finance".invoice'
    INVOICE_ITEM_TABLE = '"Finance".invoice_item'
    PAYMENT_TABLE = '"Finance".payment'
    RECEIPT_TABLE = '"Finance".receipt'
