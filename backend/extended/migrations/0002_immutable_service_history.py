from django.db import migrations

class Migration(migrations.Migration):
    dependencies=[('extended','0001_initial'),('finance','0006_financial_record_guards')]
    operations=[migrations.RunSQL('''
        CREATE TRIGGER immutable_service_event BEFORE UPDATE OR DELETE ON extended_serviceevent
        FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
        CREATE TRIGGER immutable_service_quote BEFORE UPDATE OR DELETE ON extended_quote
        FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
        CREATE TRIGGER immutable_bundle_reservation BEFORE UPDATE OR DELETE ON extended_bundlereservation
        FOR EACH ROW EXECUTE FUNCTION nestly_immutable_posting();
    ''','''
        DROP TRIGGER immutable_service_event ON extended_serviceevent;
        DROP TRIGGER immutable_service_quote ON extended_quote;
        DROP TRIGGER immutable_bundle_reservation ON extended_bundlereservation;
    ''')]
