import uuid
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from accounts.models import RoleAssignment
from campuses.models import Campus

@pytest.mark.django_db
def test_support_filters_remain_scoped_and_conversation_labels_reveal_no_identity():
 users={name:get_user_model().objects.create_user(username='triage-'+name) for name in ['customer','operations','other']};campus=Campus.objects.create(name='Triage',slug='triage',active=True);other=Campus.objects.create(name='Other',slug='triage-other',active=True)
 for name in ['customer','operations']:RoleAssignment.objects.create(user=users[name],campus=campus,role=name)
 RoleAssignment.objects.create(user=users['other'],campus=other,role='operations');client=APIClient();client.force_authenticate(users['customer'])
 first=client.post('/api/v1/experience/cases/',{'campus':campus.slug,'key':str(uuid.uuid4()),'kind':'support','body':'Where is the collection point?'},format='json');assert first.status_code==201;pk=first.json()['id']
 client.force_authenticate(users['operations']);second=client.post('/api/v1/experience/cases/',{'campus':campus.slug,'key':str(uuid.uuid4()),'kind':'dispute','body':'Operations own support request'},format='json');assert second.status_code==201
 response=client.get('/api/v1/experience/cases/',{'campus':campus.slug,'state':'open'});assert response.json()['count']==2 and response.json()['results'][0]['id']==pk and response['Cache-Control']=='private, no-store'
 assert client.get('/api/v1/experience/cases/',{'kind':'support'}).json()['count']==1
 for query in [{'state':'hidden'},{'kind':'unknown'},{'order':'broken'},{'unexpected':'field'}]:assert client.get('/api/v1/experience/cases/',query).status_code==400
 detail=f'/api/v1/experience/cases/{pk}/';reply=client.post(detail,{'action':'message','body':'Please use the main gate'},format='json');assert reply.status_code==200;message=reply.json()['messages'][0];assert message['from_reporter'] is False and set(message)=={'id','body','created_at','from_reporter'}
 assert client.post(detail,{'action':'resolve','version':1,'body':'Collection instructions provided'},format='json').status_code==200
 assert client.get('/api/v1/experience/cases/',{'state':'resolved'}).json()['count']==1
 client.force_authenticate(users['customer']);assert client.get('/api/v1/experience/cases/').json()['count']==1
 client.force_authenticate(users['other']);assert client.get('/api/v1/experience/cases/',{'campus':campus.slug}).json()['count']==0 and client.get(detail).status_code==404
