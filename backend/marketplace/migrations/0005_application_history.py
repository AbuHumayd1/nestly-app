from django.db import migrations

SQL="""
CREATE FUNCTION nestly_merchant_application_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Merchant application history is immutable'; END IF;
IF TG_OP='INSERT' THEN
 IF NEW.state<>'pending' OR NEW.merchant_id IS NOT NULL OR NEW.reviewer_id IS NOT NULL OR NEW.reviewed_at IS NOT NULL THEN RAISE EXCEPTION 'Applications must begin pending'; END IF;
ELSE
 IF OLD.state<>'pending' OR ROW(NEW.applicant_id,NEW.campus_id,NEW.key,NEW.name,NEW.kind,NEW.created_at) IS DISTINCT FROM ROW(OLD.applicant_id,OLD.campus_id,OLD.key,OLD.name,OLD.kind,OLD.created_at) THEN RAISE EXCEPTION 'Application identity and reviewed history are immutable'; END IF;
 IF NEW.state NOT IN ('approved','rejected') OR NEW.reviewer_id IS NULL OR NEW.reviewed_at IS NULL OR NEW.reviewer_id=NEW.applicant_id THEN RAISE EXCEPTION 'Independent review required'; END IF;
 IF NOT EXISTS (SELECT 1 FROM accounts_roleassignment r JOIN accounts_user u ON u.id=r.user_id JOIN campuses_campus c ON c.id=r.campus_id WHERE r.user_id=NEW.reviewer_id AND r.campus_id=NEW.campus_id AND r.role='operations' AND u.is_active AND c.active) THEN RAISE EXCEPTION 'Active campus operations review required'; END IF;
 IF NEW.state='approved' AND NOT EXISTS (SELECT 1 FROM marketplace_merchant m WHERE m.id=NEW.merchant_id AND m.owner_id=NEW.applicant_id AND m.campus_id=NEW.campus_id AND m.kind=NEW.kind AND m.approved AND m.active) THEN RAISE EXCEPTION 'Matching approved shop required'; END IF;
 IF NEW.state='rejected' AND (NEW.merchant_id IS NOT NULL OR btrim(NEW.note)='') THEN RAISE EXCEPTION 'Rejection requires a reason and no shop'; END IF;
END IF;
RETURN NEW;
END; $$;
CREATE TRIGGER merchant_application_history BEFORE INSERT OR UPDATE OR DELETE ON marketplace_merchantapplication FOR EACH ROW EXECUTE FUNCTION nestly_merchant_application_guard();
"""
class Migration(migrations.Migration):
    dependencies=[('marketplace','0004_merchant_experience')]
    operations=[migrations.RunSQL(SQL,'DROP TRIGGER merchant_application_history ON marketplace_merchantapplication; DROP FUNCTION nestly_merchant_application_guard();')]
