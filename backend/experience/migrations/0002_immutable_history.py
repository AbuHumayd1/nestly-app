from django.db import migrations
SQL="""
CREATE FUNCTION nestly_experience_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Experience audit history is immutable'; END; $$;
CREATE TRIGGER immutable_experience_audit BEFORE UPDATE OR DELETE ON experience_auditevent FOR EACH ROW EXECUTE FUNCTION nestly_experience_immutable();
CREATE TRIGGER immutable_case_message BEFORE UPDATE OR DELETE ON experience_casemessage FOR EACH ROW EXECUTE FUNCTION nestly_experience_immutable();
CREATE FUNCTION nestly_support_case_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Support case history is immutable'; END IF;
IF TG_OP='UPDATE' THEN
 IF ROW(NEW.campus_id,NEW.reporter_id,NEW.order_id,NEW.delivery_id,NEW.key,NEW.kind,NEW.body,NEW.origin_state,NEW.created_at) IS DISTINCT FROM ROW(OLD.campus_id,OLD.reporter_id,OLD.order_id,OLD.delivery_id,OLD.key,OLD.kind,OLD.body,OLD.origin_state,OLD.created_at) OR OLD.state<>'open' OR NEW.state<>'resolved' OR NEW.version<>OLD.version+1 OR NEW.resolved_by_id IS NULL OR NEW.resolved_by_id=NEW.reporter_id OR NEW.resolved_at IS NULL OR btrim(NEW.resolution)='' THEN RAISE EXCEPTION 'Invalid or rewritten case resolution'; END IF;
 IF NOT EXISTS (SELECT 1 FROM accounts_roleassignment r JOIN accounts_user u ON u.id=r.user_id JOIN campuses_campus c ON c.id=r.campus_id WHERE r.user_id=NEW.resolved_by_id AND r.campus_id=NEW.campus_id AND r.role='operations' AND u.is_active AND c.active) THEN RAISE EXCEPTION 'Active independent campus operations required'; END IF;
ELSE
 IF NEW.state<>'open' OR NEW.version<>1 OR NEW.resolved_by_id IS NOT NULL OR NEW.resolved_at IS NOT NULL OR NEW.resolution<>'' THEN RAISE EXCEPTION 'Cases must begin open'; END IF;
END IF; RETURN NEW; END; $$;
CREATE TRIGGER guard_support_case BEFORE INSERT OR UPDATE OR DELETE ON experience_supportcase FOR EACH ROW EXECUTE FUNCTION nestly_support_case_guard();
"""
REVERSE="""DROP TRIGGER guard_support_case ON experience_supportcase; DROP FUNCTION nestly_support_case_guard(); DROP TRIGGER immutable_case_message ON experience_casemessage; DROP TRIGGER immutable_experience_audit ON experience_auditevent; DROP FUNCTION nestly_experience_immutable();"""
class Migration(migrations.Migration):
    dependencies=[('experience','0001_initial')]
    operations=[migrations.RunSQL(SQL,REVERSE)]
