"""Synthetic policy constraints must hold before recommendation ranking."""
import copy
from datetime import datetime

import pytest

from agents.agent3_matching import Agent3
import agents.agent3_matching as matching


PROFILE = {"age": 26, "region": "서울", "income": 1000,
           "employment": "학생", "interest": "교육"}
POLICY = {"policy_id": "eligible", "title": "가상 학습 지원", "category": "교육",
          "target_age_min": 18, "target_age_max": 34, "target_regions": ["서울"],
          "target_employment": ["학생"], "target_income_max": 2000,
          "benefit": "최대 1억원 지원", "budget_max": 10000, "deadline": "상시"}


@pytest.fixture
def fixed_clock(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2030, 6, 15, 12, 0)
    monkeypatch.setattr(matching, 'datetime', Clock)


@pytest.mark.parametrize('deadline', ['2030-06-15', '2030.6.15', '2030/06/15', '2030년 6월 15일'])
def test_deadline_date_includes_the_whole_day(fixed_clock, deadline):
    assert Agent3()._is_deadline_expired(deadline) is False
    assert Agent3().match_policies(PROFILE, [dict(POLICY, deadline=deadline)], min_score=0)


@pytest.mark.parametrize('deadline', ['2030-06-01 ~ 2030-06-30',
    '2030.6.1~2030.6.30', '2030/6/1 ～ 2030/6/30',
    '2030년 6월 1일부터 2030년 6월 30일', '2030-06-01 - 2030-06-30'])
def test_application_period_uses_its_end_date(fixed_clock, deadline):
    assert Agent3()._is_deadline_expired(deadline) is False
    assert Agent3().match_policies(PROFILE, [dict(POLICY, deadline=deadline)], min_score=0)


def test_application_period_with_start_and_end_times_uses_the_end(fixed_clock):
    deadline = '2030-06-01 09:00 ~ 2030-06-30 18:00'
    assert Agent3()._is_deadline_expired(deadline) is False


@pytest.mark.parametrize('deadline,expired', [('2030-06-14', True), ('2030-06-16', False),
    ('2030-06-01 ~ 2030-06-14', True), ('2030-06-01 ~ 2030-06-15', False),
    ('2030년 5월', True), ('2030년 6월', False), ('2029년', True), ('2030년', False), ('상시', False)])
def test_existing_expired_and_open_deadline_cases(fixed_clock, deadline, expired):
    assert Agent3()._is_deadline_expired(deadline) is expired


@pytest.mark.parametrize('deadline,expired', [('2030-06-15 09:00', True),
    ('2030-06-15 18:00', False), ('2030-06-15T12:00', True),
    ('2030-06-01 ~ 2030-06-15 18:00', False),
    ('2030-06-15 12:00:30', False), ('2030-06-15 11:59:59', True)])
def test_explicit_deadline_time_is_not_extended_to_the_whole_day(fixed_clock, deadline, expired):
    assert Agent3()._is_deadline_expired(deadline) is expired


@pytest.mark.parametrize('minimum', [0, 30])
@pytest.mark.parametrize('restriction', [
    {"target_age_min": 30}, {"target_age_max": 25}, {"target_regions": ["부산"]},
    {"target_income_max": 999}, {"target_employment": ["재직자"]}])
def test_bonuses_cannot_override_unmet_constraints(restriction, minimum):
    policy = dict(POLICY, **restriction)
    assert Agent3().match_policies(PROFILE, [policy], min_score=minimum) == []


@pytest.mark.parametrize('field', ['target_age_min', 'target_age_max', 'target_income_max'])
@pytest.mark.parametrize('bad', ['20', [], {}, True, -1, float('nan'), float('inf')])
def test_malformed_numeric_constraints_do_not_match(field, bad):
    assert Agent3().match_policies(PROFILE, [dict(POLICY, **{field: bad})], min_score=0) == []


@pytest.mark.parametrize('field', ['target_regions', 'target_employment'])
@pytest.mark.parametrize('bad', ['', '서울', {}, [None], [12], ['']])
def test_malformed_list_constraints_do_not_match(field, bad):
    assert Agent3().match_policies(PROFILE, [dict(POLICY, **{field: bad})], min_score=0) == []


@pytest.mark.parametrize('field,bad', [('age', None), ('age', True), ('age', -1),
    ('income', None), ('income', -1), ('income', float('nan')), ('income', float('inf')),
    ('income', True), ('region', ''), ('region', None), ('employment', ''), ('employment', None)])
def test_invalid_profile_values_are_not_assumed_eligible(field, bad):
    assert Agent3().match_policies(dict(PROFILE, **{field: bad}), [POLICY], min_score=0) == []


@pytest.mark.parametrize('field', ['age', 'region', 'income', 'employment'])
def test_missing_profile_conditions_are_not_assumed_eligible(field):
    profile = dict(PROFILE)
    profile.pop(field)
    assert Agent3().match_policies(profile, [POLICY], min_score=0) == []


@pytest.mark.parametrize('region', ['전국', '전체', '전 지역', '서울특별시'])
def test_supported_region_aliases_survive(region):
    assert Agent3().match_policies(PROFILE, [dict(POLICY, target_regions=[region])])


@pytest.mark.parametrize('unrestricted', [None, 0])
def test_existing_numeric_unrestricted_sentinels_survive(unrestricted):
    policy = dict(POLICY, target_age_min=unrestricted, target_age_max=unrestricted,
                  target_income_max=unrestricted)
    assert Agent3().match_policies(PROFILE, [policy])


@pytest.mark.parametrize('unrestricted', [None, []])
def test_existing_list_unrestricted_sentinels_survive(unrestricted):
    policy = dict(POLICY, target_regions=unrestricted, target_employment=unrestricted)
    assert Agent3().match_policies(PROFILE, [policy])


@pytest.mark.parametrize('age,income', [(18, 0), (34, 2000)])
def test_inclusive_boundaries_preserved(age, income):
    assert Agent3().match_policies(dict(PROFILE, age=age, income=income), [POLICY])


def test_nationwide_substring_is_not_an_unrestricted_marker():
    assert Agent3().match_policies(PROFILE, [dict(POLICY, target_regions=['전국 제외'])], min_score=0) == []


def test_inverted_age_range_is_not_eligible():
    assert Agent3().match_policies(PROFILE, [dict(POLICY, target_age_min=35, target_age_max=18)], min_score=0) == []


def test_expired_policy_excluded_even_with_zero_minimum():
    assert Agent3().match_policies(PROFILE, [dict(POLICY, deadline='2000-01-01')], min_score=0) == []


@pytest.mark.parametrize('bad', [None, 'bad', {}, {'title': None}, {'category': None}, {'deadline': []}])
def test_bad_record_does_not_discard_valid_neighbors(bad):
    broken = dict(POLICY, **bad) if isinstance(bad, dict) else bad
    if bad == {}:
        broken = {}
    policies = [dict(POLICY, policy_id='first'), broken, dict(POLICY, policy_id='last')]
    assert [r.policy_id for r in Agent3().match_policies(PROFILE, policies, min_score=0)] == ['first', 'last']


@pytest.mark.parametrize('score', [float('nan'), float('inf'), -float('inf'), -1, 0])
def test_invalid_scores_do_not_discard_valid_neighbors(monkeypatch, score):
    agent = Agent3()
    monkeypatch.setattr(agent, 'calculate_score', lambda profile, policy: (
        score if policy['policy_id'] == 'bad' else 80, []))
    policies = [dict(POLICY, policy_id='first'), dict(POLICY, policy_id='bad')]
    assert [r.policy_id for r in agent.match_policies(PROFILE, policies, min_score=0)] == ['first']


def test_matching_preserves_inputs_sort_and_result_limit():
    policies = [dict(POLICY, policy_id='low', budget_max=100, benefit='100만원'), POLICY]
    original = copy.deepcopy(policies)
    results = Agent3().match_policies(PROFILE, policies, max_results=1)
    assert [r.policy_id for r in results] == ['eligible']
    assert policies == original
