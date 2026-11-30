import os
import re

VERSIONS = os.path.join(os.path.dirname(__file__), '..', 'migrations', 'versions')


def _revisions():
    revisions = {}
    for name in os.listdir(VERSIONS):
        if not name.endswith('.py'):
            continue
        text = open(os.path.join(VERSIONS, name), encoding='utf-8').read()
        rev = re.search(r"^revision\s*=\s*['\"]([^'\"]+)", text, re.M).group(1)
        down = re.search(r"^down_revision\s*=\s*(.+)$", text, re.M).group(1)
        revisions[rev] = re.findall(r"['\"]([^'\"]+)['\"]", down)
    return revisions


def test_single_head():
    revisions = _revisions()
    referenced = {d for downs in revisions.values() for d in downs}
    heads = sorted(r for r in revisions if r not in referenced)
    assert len(heads) == 1, heads


def test_pos_base_chain_starts_after_schema_drift_fix():
    revisions = _revisions()
    assert revisions['b1a0_add_permissions_system'] == ['sync_schema_drift']


def test_suppliers_follows_permissions():
    assert _revisions()['b1a1_add_suppliers'] == ['b1a0_add_permissions_system']


def test_products_follows_suppliers():
    assert _revisions()['b1a2_add_products_and_supplies'] == ['b1a1_add_suppliers']


def test_site_config_is_head_of_pos_base_chain():
    assert _revisions()['b1a3_add_site_config'] == ['b1a2_add_products_and_supplies']


def test_pos_sales_engine_is_head():
    assert _revisions()['b1a4_add_pos_sales_engine'] == ['b1a3_add_site_config']


def test_pos_cash_ui_support_is_head():
    assert _revisions()['b1b1_add_pos_cash_ui_support'] == ['b1a4_add_pos_sales_engine']


def test_cash_registers_follows_cash_ui_support():
    assert _revisions()['b2a0_add_cash_registers'] == ['b1b1_add_pos_cash_ui_support']


def test_print_stations_follows_products_fudo_link():
    assert _revisions()['b3a0_add_print_stations'] == ['b2b0_products_fudo_link']


def test_fiscal_invoicing_follows_print_stations():
    assert _revisions()['b4a0_add_fiscal_invoicing'] == ['b3a0_add_print_stations']


def test_expenses_fudo_link_follows_fiscal_invoicing():
    assert _revisions()['b5a0_expenses_fudo_link'] == ['b4a0_add_fiscal_invoicing']


def test_mercadopago_follows_expenses_fudo_link():
    assert _revisions()['b5b0_add_mercadopago'] == ['b5a0_expenses_fudo_link']


def test_fudo_cutover_follows_sale_items():
    assert _revisions()['b6a0_fudo_cutover'] == ['b5d0_add_sale_items']


def test_recipes_follows_schedule_is_public():
    assert _revisions()['b7a0_add_recipes'] == ['b6e0_schedule_is_public']


def test_drop_product_recipe_items_follows_recipes():
    assert _revisions()['b7a1_drop_product_recipe_items'] == ['b7a0_add_recipes']


def test_loyalty_follows_fix_fudo_item_price():
    assert _revisions()['b8a0_loyalty'] == ['b7b0_fix_fudo_item_price']


def test_cash_backdated_follows_vouchers():
    assert _revisions()['b9b0_cash_backdated_open'] == ['b9a0_vouchers']


def test_fudo_sales_in_cash_follows_backdated_open():
    assert _revisions()['c0a0_fudo_sales_in_cash'] == ['b9b0_cash_backdated_open']


def test_dinner_reservations_follows_fudo_sales_in_cash():
    assert _revisions()['c1a0_dinner_reservations'] == ['c0a0_fudo_sales_in_cash']
