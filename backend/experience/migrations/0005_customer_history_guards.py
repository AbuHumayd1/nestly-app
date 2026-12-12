from django.db import migrations
SQL="""
CREATE FUNCTION nestly_notice_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Notification history is immutable'; END IF;
 IF (to_jsonb(NEW)-TG_ARGV[0]) IS DISTINCT FROM (to_jsonb(OLD)-TG_ARGV[0]) OR to_jsonb(OLD)->TG_ARGV[0]<>'null'::jsonb OR to_jsonb(NEW)->TG_ARGV[0]='null'::jsonb THEN RAISE EXCEPTION 'Only first acknowledgement is permitted'; END IF;
 RETURN NEW; END; $$;
CREATE TRIGGER notice_guard BEFORE UPDATE OR DELETE ON experience_notice FOR EACH ROW EXECUTE FUNCTION nestly_notice_guard('read_at');
CREATE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON experience_noticeoutbox FOR EACH ROW EXECUTE FUNCTION nestly_notice_guard('dispatched_at');
CREATE TRIGGER feedback_immutable BEFORE UPDATE OR DELETE ON experience_feedback FOR EACH ROW EXECUTE FUNCTION nestly_experience_immutable();
CREATE FUNCTION nestly_feedback_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM orders_order o JOIN orders_payment p ON p.order_id=o.id JOIN delivery_delivery d ON d.order_id=o.id JOIN delivery_deliveryevent e ON e.delivery_id=d.id JOIN accounts_roleassignment r ON r.user_id=NEW.author_id AND r.campus_id=o.campus_id JOIN accounts_user u ON u.id=r.user_id JOIN campuses_campus c ON c.id=r.campus_id WHERE o.id=NEW.order_id AND o.state='paid' AND p.state='verified' AND p.currency='NGN' AND p.amount_kobo=o.total_kobo AND d.state='delivered' AND e.action='confirm' AND e.actor_id=NEW.author_id AND r.role='customer' AND u.is_active AND c.active) THEN RAISE EXCEPTION 'Feedback requires verified delivery confirmation'; END IF;
 RETURN NEW; END; $$;
CREATE TRIGGER feedback_guard BEFORE INSERT ON experience_feedback FOR EACH ROW EXECUTE FUNCTION nestly_feedback_guard();
"""
REVERSE="""DROP TRIGGER feedback_guard ON experience_feedback; DROP FUNCTION nestly_feedback_guard(); DROP TRIGGER feedback_immutable ON experience_feedback; DROP TRIGGER outbox_guard ON experience_noticeoutbox; DROP TRIGGER notice_guard ON experience_notice; DROP FUNCTION nestly_notice_guard();"""
class Migration(migrations.Migration):
 dependencies=[('experience','0004_noticeoutbox_feedback_notice')]
 operations=[migrations.RunSQL(SQL,REVERSE)]
