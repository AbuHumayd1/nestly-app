from django.db import migrations

SQL = """
CREATE FUNCTION nestly_immutable_posting() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Nestly financial/audit postings are immutable; append a correction'; END;
$$;
CREATE TRIGGER immutable_journal BEFORE UPDATE OR DELETE ON finance_journaltransfer
FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
CREATE TRIGGER immutable_reward BEFORE UPDATE OR DELETE ON finance_rewardentry
FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
CREATE TRIGGER immutable_community_audit BEFORE UPDATE OR DELETE ON finance_communityevent
FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
"""
REVERSE = """
DROP TRIGGER immutable_journal ON finance_journaltransfer;
DROP TRIGGER immutable_reward ON finance_rewardentry;
DROP TRIGGER immutable_community_audit ON finance_communityevent;
DROP FUNCTION nestly_immutable_posting();
"""


class Migration(migrations.Migration):
    dependencies = [("finance", "0003_refund_merchant_kobo_refund_merchant_recovery_and_more")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
