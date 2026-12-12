import pytest
from rest_framework.test import APIClient
from test_delivery import setup_delivery
from finance.community import invite_sponsor,sponsorship_action

def test_invitation_link_is_actor_scoped_and_does_not_grant_payment_or_consent(setup_delivery):
    users,campus,point,order=setup_delivery
    row=invite_sponsor(users['customer'],order.pk,users['outsider'].username)
    client=APIClient();url=f'/api/v1/sponsorships/{row.pk}/'
    assert client.get(url).status_code in (401,403)
    for role in ('merchant','runner','operations'):
        client.force_authenticate(users[role]);assert client.get(url).status_code==404
    for role in ('customer','outsider'):
        client.force_authenticate(users[role]);response=client.get(url)
        assert response.status_code==200
        assert response['Cache-Control']=='private, no-store'
        assert response.data['state']=='invited'
        assert response.data['payment_reference'] is None
    row.refresh_from_db();assert row.state=='invited'
    order.payment.refresh_from_db();assert order.payment.state=='pending'
    sponsorship_action(users['outsider'],row.pk,'revoke')
    response=client.get(url);assert response.data['state']=='revoked'

def test_invitation_link_does_not_bypass_csrf(setup_delivery):
    users,campus,point,order=setup_delivery
    row=invite_sponsor(users['customer'],order.pk,users['outsider'].username)
    client=APIClient(enforce_csrf_checks=True);client.force_login(users['outsider'])
    response=client.post(f'/api/v1/sponsorships/{row.pk}/',{'action':'accept'},format='json')
    assert response.status_code==403
    row.refresh_from_db();assert row.state=='invited'
