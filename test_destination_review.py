from datetime import date

from app.routers.review import common_windows
from app.engine.travel import estimate_hours


def setup_trip(client, count=2):
    trip = client.post('/trips', json={'name': 'A trip together', 'days': 3}).json()
    members = [client.post(f"/trips/{trip['id']}/members", json={'name': name}).json()
               for name in ['Parand', 'Kai', 'Anthony'][:count]]
    for m in members:
        r = client.put(f"/members/{m['id']}/profile", json={
            'origin': 'Toronto', 'availability': [{'start': '2027-01-01', 'end': '2027-01-12'}],
            'budget_max': 1500, 'activities': ['beach']})
        assert r.status_code == 200, r.text
    return trip['id'], members


def feedback(client, trip, member, value='interested', comment=''):
    return client.post(f'/trips/{trip}/review/responses', headers={'X-Member-Id': str(member['id'])},
                       json={'member_id': member['id'], 'destination_id': 1, 'value': value, 'comment': comment})


def test_profile_dates_origin_roundtrip_and_validation(client):
    trip, members = setup_trip(client)
    member = members[0]['id']
    p = client.get(f'/members/{member}/profile').json()
    assert p['origin'] == 'Toronto'
    assert p['availability'] == [{'start': '2027-01-01', 'end': '2027-01-12'}]
    assert client.get(f'/trips/{trip}/bootstrap').json()['profiles'][0]['availability'] == p['availability']
    assert client.put(f'/members/{member}/profile', json={'availability': [{'start':'2027-02-02','end':'2027-02-01'}]}).status_code == 422
    assert client.patch(f'/members/{member}/profile/availability', json={'value':[{'start':'2027-02-02','end':'2027-02-01'}]}).status_code == 422


def test_review_requires_details_and_date_overlap(client):
    trip, members = setup_trip(client)
    member = members[1]['id']
    client.put(f'/members/{member}/profile', json={'origin':' '})
    assert client.post(f'/trips/{trip}/review/start').status_code == 409
    client.put(f'/members/{member}/profile', json={'origin':'Ottawa', 'availability':[{'start':'2027-02-01','end':'2027-02-10'}]})
    s = client.get(f'/trips/{trip}/review').json()
    assert not s['profiles_ready'] and not s['common_windows']
    assert client.post(f'/trips/{trip}/review/start').status_code == 409
    client.put(f'/members/{member}/profile', json={'availability':[{'start':'2027-01-11','end':'2027-01-20'}]})
    assert not client.get(f'/trips/{trip}/review').json()['profiles_ready']  # only two days overlap
    client.put(f'/members/{member}/profile', json={'availability':[{'start':'2027-01-10','end':'2027-01-20'}]})
    assert client.get(f'/trips/{trip}/review').json()['common_windows'] == [{'start':'2027-01-10','end':'2027-01-12'}]
    assert client.post(f'/trips/{trip}/review/start').status_code == 200


def test_all_members_feedback_unlocks_results_and_is_persistent(client):
    trip, members = setup_trip(client)
    round_id = client.post(f'/trips/{trip}/review/start').json()['round_id']
    assert client.post(f'/trips/{trip}/review/start').json()['round_id'] == round_id
    assert client.get(f'/trips/{trip}/review/results').status_code == 409
    assert feedback(client,trip,members[0],comment='A beach day sounds good').status_code == 200
    assert client.get(f'/trips/{trip}/review/results').status_code == 409
    assert client.patch(f'/trips/{trip}',json={'selected_destination_id':1}).status_code == 409
    assert feedback(client,trip,members[1],'skipped','I am flexible').status_code == 200
    result=client.get(f'/trips/{trip}/review/results')
    assert result.status_code == 200, result.text
    assert len(result.json()['feedback']) == 2
    assert result.json()['feedback'][0]['comment'] == 'A beach day sounds good'
    personal=client.get(f"/trips/{trip}/review?member_id={members[0]['id']}").json()
    assert personal['complete'] and personal['responses'][0]['comment'] == 'A beach day sounds good'
    assert len(personal['responses']) == 1  # other person's comments stay out of individual review
    ratings=client.get(f"/members/{members[0]['id']}/ratings").json()
    assert ratings[0]['value']=='interested' and ratings[0]['reason']=='A beach day sounds good'
    assert client.patch(f'/trips/{trip}',json={'selected_destination_id':1}).status_code == 200


def test_update_feedback_is_upsert_and_affects_scores(client):
    trip, members = setup_trip(client, count=1)
    client.post(f'/trips/{trip}/review/start')
    feedback(client,trip,members[0],'not_interested','Too busy')
    low=client.get(f'/trips/{trip}/review/results').json()['recommendations'][0]['group_score']
    feedback(client,trip,members[0],'interested','Changed my mind')
    result=client.get(f'/trips/{trip}/review/results').json()
    assert result['recommendations'][0]['group_score'] > low
    assert len(result['feedback']) == 1
    assert result['feedback'][0]['comment'] == 'Changed my mind'


def test_profile_change_invalidates_round_and_requires_new_review(client):
    trip, members=setup_trip(client,count=1)
    old=client.post(f'/trips/{trip}/review/start').json()['round_id']
    feedback(client,trip,members[0])
    assert client.get(f'/trips/{trip}/review/results').status_code == 200
    client.put(f"/members/{members[0]['id']}/profile",json={'origin':'London'})
    assert client.get(f'/trips/{trip}/review').json()['stale']
    assert client.get(f'/trips/{trip}/review/results').status_code == 409
    assert feedback(client,trip,members[0]).status_code == 409
    new=client.post(f'/trips/{trip}/review/start').json()['round_id']
    assert old!=new
    assert client.get(f'/trips/{trip}/review').json()['progress'][0]['reviewed']==0


def test_response_membership_and_candidate_validation(client):
    trip,members=setup_trip(client)
    client.post(f'/trips/{trip}/review/start')
    body={'member_id':members[0]['id'],'destination_id':1,'value':'interested'}
    assert client.post(f'/trips/{trip}/review/responses',json=body).status_code == 400
    assert client.post(f'/trips/{trip}/review/responses',json=body,headers={'X-Member-Id':str(members[1]['id'])}).status_code == 403
    body['destination_id']=999
    assert client.post(f'/trips/{trip}/review/responses',json=body,headers={'X-Member-Id':str(members[0]['id'])}).status_code == 400
    outsider=client.post('/trips',json={'name':'Other'}).json()['id']
    assert feedback(client,outsider,members[0]).status_code==403
    body.update(destination_id=1,comment='x'*1001)
    assert client.post(f'/trips/{trip}/review/responses',json=body,headers={'X-Member-Id':str(members[0]['id'])}).status_code == 422


def test_interval_union_intersection_and_inclusive_dates():
    d=date.fromisoformat
    assert common_windows([[(d('2027-01-01'),d('2027-01-03')),(d('2027-01-04'),d('2027-01-09'))],
                           [(d('2027-01-03'),d('2027-01-06'))]]) == [(d('2027-01-03'),d('2027-01-06'))]
    assert common_windows([[],[(d('2027-01-01'),d('2027-01-09'))]])==[]


def test_origin_specific_travel_and_unknown_origin(client):
    assert estimate_hours('London','Barcelona') < estimate_hours('Toronto','Barcelona')
    trip,members=setup_trip(client)
    client.put(f"/members/{members[0]['id']}/profile",json={'origin':'London','travel_time_max_hours':3})
    client.put(f"/members/{members[1]['id']}/profile",json={'origin':'Unknown City','travel_time_max_hours':3})
    scores=client.get(f'/trips/{trip}/recommendations').json()[0]['member_scores']
    assert scores[0]['origin']=='London' and scores[0]['travel_time_hours'] is not None
    assert scores[1]['travel_time_hours'] is None
    assert any('not scored' in r for r in scores[1]['reasons'])


def test_new_member_invalidates_finished_review(client):
    trip, members = setup_trip(client,count=1)
    client.post(f'/trips/{trip}/review/start')
    feedback(client,trip,members[0])
    client.post(f'/trips/{trip}/members',json={'name':'New traveller'})
    status=client.get(f'/trips/{trip}/review').json()
    assert status['stale'] and not status['complete']
    assert status['missing_members']==['New traveller']
    assert client.get(f'/trips/{trip}/review/results').status_code==409


def test_destination_change_clears_previous_approvals(client):
    from app.db import get_session
    from app.models import Destination
    session_generator=client.app.dependency_overrides[get_session]()
    session=next(session_generator)
    session.add(Destination(id=2,name='Lisbon',est_cost=900,travel_time_hours=3,activities=['beach']))
    session.commit()
    session_generator.close()
    trip,members=setup_trip(client,count=1)
    member=members[0]
    client.patch(f'/trips/{trip}',json={'selected_destination_id':1})
    client.post(f'/trips/{trip}/approvals',json={'member_id':member['id']})
    assert client.get(f'/trips/{trip}/approvals').json()['fully_approved']
    client.patch(f'/trips/{trip}',json={'selected_destination_id':2})
    assert not client.get(f'/trips/{trip}/approvals').json()['fully_approved']
