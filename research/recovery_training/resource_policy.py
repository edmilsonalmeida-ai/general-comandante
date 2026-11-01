"""Pure eligibility gates. No network, account login, top-up or model invocation."""
from decimal import Decimal

def codex_allowed(*,normal_agent_failed=False,failure_evidence=(),normal_agent_attempted=False,difficulty_evidence=(),expected_delivery=''):
    failed=normal_agent_failed is True and any(isinstance(x,str) and x.strip() for x in failure_evidence)
    difficulty=(normal_agent_attempted is True and bool(expected_delivery.strip())
                and any(isinstance(x,str) and x.strip() for x in difficulty_evidence))
    return bool(failed or difficulty)

def deepseek_decision(*,objective,expected_delivery,balance_usd,estimated_next_usd,mission_spent_usd,month_spent_usd,duplicate_valid_result=False,mission_cap_usd='0.05',month_cap_usd='5.00'):
    if not objective.strip() or not expected_delivery.strip():return {'allowed':False,'reason':'DEFINE_OBJECTIVE_AND_DELIVERY'}
    if duplicate_valid_result:return {'allowed':False,'reason':'REUSE_VERIFIED_RESULT'}
    values=[balance_usd,estimated_next_usd,mission_spent_usd,month_spent_usd,mission_cap_usd,month_cap_usd]
    if any(v is None for v in values):return {'allowed':False,'reason':'READ_BALANCE_AND_LEDGER_FIRST'}
    try:
        balance,estimate,mission_spent,month_spent,mission_cap,month_cap=map(lambda v:Decimal(str(v)),values)
        if any(not x.is_finite() or x<0 for x in [balance,estimate,mission_spent,month_spent,mission_cap,month_cap]):raise ValueError()
    except Exception:return {'allowed':False,'reason':'INVALID_ACCOUNTING'}
    if estimate<=0:return {'allowed':False,'reason':'VALIDATE_COST_ESTIMATE'}
    if balance<estimate:return {'allowed':False,'reason':'EXISTING_CREDIT_INSUFFICIENT_NO_TOPUP'}
    if mission_spent+estimate>mission_cap:return {'allowed':False,'reason':'MISSION_CAP_REACHED'}
    if month_spent+estimate>month_cap:return {'allowed':False,'reason':'MONTH_CAP_REACHED'}
    return {'allowed':True,'reason':'EXISTING_CREDIT_WITHIN_OBJECTIVE_AND_CAPS','automatic_topup':False}
