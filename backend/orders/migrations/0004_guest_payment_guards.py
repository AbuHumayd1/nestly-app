from django.db import migrations

SQL="""
CREATE TRIGGER immutable_guest_payment_revocation BEFORE UPDATE OR DELETE ON orders_guestpaymentrevocation FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
CREATE FUNCTION nestly_guest_link_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE payment_state text; current_total bigint; current_amount bigint; order_state text; deadline timestamptz; payer bigint; verified timestamptz; current_currency text;
BEGIN
IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Guest payment link history is immutable'; END IF;
SELECT o.state,o.total_kobo,o.expires_at,p.state,p.amount_kobo,p.payer_id,p.verified_at,p.currency
INTO order_state,current_total,deadline,payment_state,current_amount,payer,verified,current_currency
FROM orders_order o JOIN orders_payment p ON p.order_id=o.id WHERE o.id=NEW.order_id;
IF TG_OP='INSERT' THEN
 IF current_currency IS DISTINCT FROM 'NGN' OR NEW.state<>'active' OR NEW.consumed_key IS NOT NULL OR NEW.paid_at IS NOT NULL OR order_state IS DISTINCT FROM 'pending' OR payment_state IS DISTINCT FROM 'pending' OR NEW.amount_kobo IS DISTINCT FROM current_total OR NEW.amount_kobo IS DISTINCT FROM current_amount OR NEW.expires_at>deadline OR NEW.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'Invalid guest payment snapshot'; END IF;
ELSE
 IF ROW(NEW.order_id,NEW.token_digest,NEW.amount_kobo,NEW.expires_at,NEW.receipt,NEW.created_at) IS DISTINCT FROM ROW(OLD.order_id,OLD.token_digest,OLD.amount_kobo,OLD.expires_at,OLD.receipt,OLD.created_at) OR OLD.state<>'active' THEN RAISE EXCEPTION 'Guest payment identity and completed history are immutable'; END IF;
 IF NEW.state='paid' THEN
  IF current_currency IS DISTINCT FROM 'NGN' OR NEW.amount_kobo IS DISTINCT FROM current_total OR NEW.consumed_key IS NULL OR NEW.paid_at IS NULL OR NEW.paid_at IS DISTINCT FROM verified OR payment_state IS DISTINCT FROM 'verified' OR payer IS NOT NULL OR order_state IS DISTINCT FROM 'paid' OR NEW.amount_kobo IS DISTINCT FROM current_amount THEN RAISE EXCEPTION 'Guest payment must be verified'; END IF;
 ELSIF NEW.state='revoked' THEN
  IF NEW.consumed_key IS NOT NULL OR NEW.paid_at IS NOT NULL THEN RAISE EXCEPTION 'Revocation cannot claim payment'; END IF;
 ELSE RAISE EXCEPTION 'Invalid guest payment transition'; END IF;
END IF;
RETURN NEW;
END; $$;
CREATE TRIGGER guard_guest_payment_link BEFORE INSERT OR UPDATE OR DELETE ON orders_guestpaymentlink FOR EACH ROW EXECUTE FUNCTION nestly_guest_link_guard();
CREATE FUNCTION nestly_guest_attribution_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'Guest financial attribution is immutable'; END IF;
IF NEW.environment<>'simulation' OR NOT EXISTS (SELECT 1 FROM orders_payment p JOIN orders_guestpaymentlink l ON l.id=NEW.link_id WHERE p.id=NEW.payment_id AND p.order_id=l.order_id AND p.state='verified' AND p.currency='NGN' AND p.payer_id IS NULL AND l.state='paid' AND p.amount_kobo=NEW.amount_kobo AND l.amount_kobo=NEW.amount_kobo) THEN RAISE EXCEPTION 'Guest attribution requires a matching verified simulated payment'; END IF;
RETURN NEW;
END; $$;
CREATE TRIGGER guard_guest_payment_attribution BEFORE INSERT OR UPDATE OR DELETE ON orders_guestpaymentattribution FOR EACH ROW EXECUTE FUNCTION nestly_guest_attribution_guard();
"""
REVERSE="""
DROP TRIGGER immutable_guest_payment_revocation ON orders_guestpaymentrevocation;
DROP TRIGGER guard_guest_payment_attribution ON orders_guestpaymentattribution;
DROP FUNCTION nestly_guest_attribution_guard();
DROP TRIGGER guard_guest_payment_link ON orders_guestpaymentlink;
DROP FUNCTION nestly_guest_link_guard();
"""
class Migration(migrations.Migration):
    dependencies=[('orders','0003_guest_payment_links'),('finance','0006_financial_record_guards')]
    operations=[migrations.RunSQL(SQL,REVERSE)]
