import uuid
import pytest
from django.contrib.auth import get_user_model
from django.db import transaction,DatabaseError
from rest_framework.test import APIClient
from accounts.models import RoleAssignment
from campuses.models import Campus,CollectionPoint
from marketplace.models import Merchant
from delivery.models import Runner
from experience.models import AuditEvent

@pytest.fixture
def context(db):
    users={name:get_user_model().objects.create_user(username='ops-'+name) for name in ['operations','executive','merchant','runner','outsider']}
    campus=Campus.objects.create(slug='operations-test',name='Operations campus',active=True)
    other=Campus.objects.create(slug='other-operations',name='Other campus',active=True)
    for role in ['operations','executive','merchant']:RoleAssignment.objects.create(user=users[role],campus=campus,role=role)
    shop=Merchant.objects.create(owner=users['merchant'],campus=campus,name='Shop',approved=True,active=True)
    client=APIClient();return users,campus,other,shop,client

def test_operations_scope_versions_points_and_audit(context):
    users,campus,other,shop,client=context;client.force_authenticate(users['operations']);base=f'/api/v1/experience/campuses/{campus.slug}'
    assert [r['slug'] for r in client.get('/api/v1/experience/scope/').json()['results']]==[campus.slug]
    assert client.get(f'/api/v1/experience/campuses/{other.slug}/profile/').status_code==403
    payload={'version':0,'name':'Updated campus','internal_runner_allowed':True,'points':[{'name':'Main gate','active':True}],'reason':'Verified collection arrangement'}
    response=client.patch(base+'/profile/',payload,format='json');assert response.status_code==200 and response.json()['version']==1
    assert response['Cache-Control']=='private, no-store'
    assert client.patch(base+'/profile/',payload,format='json').status_code==409
    assert CollectionPoint.objects.filter(campus=campus,name='Main gate').count()==1
    with pytest.raises(DatabaseError),transaction.atomic():AuditEvent.objects.update(action='rewritten')
    client.force_authenticate(users['outsider']);assert client.get(base+'/dashboard/').status_code==403

def test_executive_is_read_only_and_reports_use_shared_simulated_engine(context):
    users,campus,other,shop,client=context;client.force_authenticate(users['executive']);base=f'/api/v1/experience/campuses/{campus.slug}'
    result=client.get(base+'/dashboard/');assert result.status_code==200 and result.json()['environment']=='simulation'
    assert client.patch(base+'/profile/',{'version':0,'name':'Escalation','reason':'Must fail'},format='json').status_code==403
    assert client.post(base+'/runners/',{'username':users['runner'].username,'reason':'Must fail'},format='json').status_code==403
    assert client.get(base+'/reconciliation/').json()['discrepancy_count']==0
    pdf=client.get(base+'/report.pdf');assert pdf.status_code==200 and pdf.content.startswith(b'%PDF') and pdf['Cache-Control']=='private, no-store'
    assert client.get(f'/api/v1/experience/campuses/{other.slug}/report.pdf').status_code==403

def test_runner_enrolment_and_shop_moderation_cannot_grant_privileged_roles(context):
    users,campus,other,shop,client=context;client.force_authenticate(users['operations']);base=f'/api/v1/experience/campuses/{campus.slug}'
    data={'username':users['runner'].username,'reason':'Applicant checked'}
    assert client.post(base+'/runners/',{**data,'role':'operations'},format='json').status_code==400
    assert client.post(base+'/runners/',data,format='json').status_code==201
    assert client.post(base+'/runners/',data,format='json').status_code==200
    runner=Runner.objects.get(user=users['runner']);assert not runner.verified and not runner.available
    assert list(RoleAssignment.objects.filter(user=users['runner']).values_list('role',flat=True))==['runner']
    assert client.patch(base+f'/merchants/{shop.pk}/',{'version':1,'active':False,'reason':'Owner supplied closure request'},format='json').status_code==200
    shop.refresh_from_db();assert shop.active is False and shop.version==2
    assert client.patch(base+f'/merchants/{shop.pk}/',{'version':1,'active':True,'reason':'Stale request'},format='json').status_code==409
    assert client.get(base+'/orders/').json()['count']==0
