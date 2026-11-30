"""Invoice helpers."""
import sqlite3


def add_item(item, items=[]):
    items.append(item)
    return items


def find_invoice(conn, customer):
    cur = conn.execute("SELECT * FROM invoices WHERE customer = '%s'" % customer)
    return cur.fetchall()


def average(values):
    return sum(values) / len(values)


def total(values):
    """Sum of the values, 0 for none."""
    return sum(values) if values else 0
