import pytest
from django.contrib.auth import get_user_model
from django.db import transaction,DatabaseError
from rest_framework.test import APIClient
from accounts.models import RoleAssignment
from campuses.models import Campus
from experience.models import Notice,NoticeOutbox,Feedback
from experience.notifications import enqueue,dispatch

@pytest.fixture
def inbox(db):
 user=get_user_model().objects.create_user(username='inbox-owner');other=get_user_model().objects.create_user(username='inbox-other');campus=Campus.objects.create(name='Inbox',slug='inbox',active=True)
 RoleAssignment.objects.create(user=user,campus=campus,role='customer');client=APIClient();client.force_authenticate(user)
 return user,other,campus,client

def test_notice_outbox_rollback_private_scope_and_replay(inbox):
 user,other,campus,client=inbox
 with pytest.raises(ValueError),transaction.atomic():
  enqueue(user.pk,campus.pk,'rolled-back','Title','Body','/family');raise ValueError()
 assert not NoticeOutbox.objects.exists()
 enqueue(user.pk,campus.pk,'one','Family update','Consent recorded','/family');enqueue(user.pk,campus.pk,'one','Ignored','Ignored','/family');dispatch(user.pk);dispatch(user.pk)
 assert Notice.objects.count()==1 and NoticeOutbox.objects.count()==1
 response=client.get('/api/v1/experience/inbox/');assert response.status_code==200 and response.json()['unread']==1 and response['Cache-Control']=='private, no-store'
 pk=response.json()['results'][0]['id'];url=f'/api/v1/experience/inbox/{pk}/'
 assert client.post(url).status_code==200
 first=Notice.objects.get().read_at;assert client.post(url).status_code==200 and Notice.objects.get().read_at==first
 client.force_authenticate(other);assert client.get('/api/v1/experience/inbox/').json()['count']==0 and client.post(url).status_code==404
 with pytest.raises(DatabaseError),transaction.atomic():Notice.objects.update(body='changed')
 with pytest.raises(DatabaseError),transaction.atomic():NoticeOutbox.objects.update(dispatched_at=None)
 RoleAssignment.objects.filter(user=user).delete();client.force_authenticate(user);assert client.get('/api/v1/experience/inbox/').json()['count']==0

def test_notice_routes_and_bulk_read_are_strict(inbox):
 user,other,campus,client=inbox
 for href in ['https://external.invalid','//evil.invalid','/payment-link/token']:
  with pytest.raises(ValueError):enqueue(user.pk,campus.pk,href,'Title','Body',href)
 assert client.post('/api/v1/experience/inbox/',{'action':'read_all','recipient':other.pk},format='json').status_code==400
