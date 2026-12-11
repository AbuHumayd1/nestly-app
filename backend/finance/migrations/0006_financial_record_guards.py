from django.db import migrations

SQL="""
CREATE TRIGGER immutable_reconciliation_review BEFORE UPDATE OR DELETE ON finance_reconciliationreview
FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
CREATE TRIGGER immutable_settlement_item BEFORE UPDATE OR DELETE ON finance_settlementitem
FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
CREATE FUNCTION nestly_earning_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Earnings cannot be deleted'; END IF;
IF (NEW.order_id,NEW.runner_id,NEW.merchant_kobo,NEW.runner_kobo,NEW.platform_kobo,NEW.gross_kobo)
IS DISTINCT FROM (OLD.order_id,OLD.runner_id,OLD.merchant_kobo,OLD.runner_kobo,OLD.platform_kobo,OLD.gross_kobo)
THEN RAISE EXCEPTION 'Original earnings are immutable'; END IF;
RETURN NEW;
END; $$;
CREATE TRIGGER immutable_earning BEFORE UPDATE OR DELETE ON finance_earning FOR EACH ROW EXECUTE FUNCTION nestly_earning_guard();
CREATE FUNCTION nestly_payment_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
IF OLD.state='verified' THEN RAISE EXCEPTION 'Verified payments are immutable'; END IF;
IF TG_OP='DELETE' THEN RETURN OLD; END IF;
RETURN NEW;
END; $$;
CREATE TRIGGER immutable_verified_payment BEFORE UPDATE OR DELETE ON orders_payment FOR EACH ROW EXECUTE FUNCTION nestly_payment_guard();
CREATE FUNCTION nestly_refund_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
IF OLD.state<>'requested' THEN RAISE EXCEPTION 'Reviewed refunds are immutable'; END IF;
IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Refund history cannot be deleted'; END IF;
RETURN NEW;
END; $$;
CREATE TRIGGER immutable_reviewed_refund BEFORE UPDATE OR DELETE ON finance_refund FOR EACH ROW EXECUTE FUNCTION nestly_refund_guard();
"""
REVERSE="""
DROP TRIGGER immutable_reconciliation_review ON finance_reconciliationreview;
DROP TRIGGER immutable_settlement_item ON finance_settlementitem;
DROP TRIGGER immutable_earning ON finance_earning;
DROP TRIGGER immutable_verified_payment ON orders_payment;
DROP TRIGGER immutable_reviewed_refund ON finance_refund;
DROP FUNCTION nestly_earning_guard();
DROP FUNCTION nestly_payment_guard();
DROP FUNCTION nestly_refund_guard();
"""

class Migration(migrations.Migration):
    dependencies=[("finance","0005_automationrun_attempts_automationrun_last_error_and_more"),("orders","0002_payment_payer")]
    operations=[migrations.RunSQL(SQL,REVERSE)]
