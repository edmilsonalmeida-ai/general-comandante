"""Inactive P3 technical review of four public G4 evidence envelopes.
No network, key loading, DB, grants, dispatch, or semantic evaluation.
A protected host must authenticate the exact public job log, reviewer UID/key,
broker context and durable journal. A verdict alone is never native authority.
"""
from hashlib import sha256
from core.colony_postgres_broker import canonical, sign
import re
from uuid import UUID

DOMAIN="general35-p3-public-g4-cross-review-v1"
RUN=52436555886
JOB=162208970704
SOURCE="f531b01309d30372dc64d84dcaa65019a792ae98"
WORKFLOW="c6473e22c7cbba6710a2fc10ee4f781992d71a29a5cdda3ca2abe839eed77e71"
PACKAGE="bb65c688ac1a0760afd49b116943b214bff3e1116086bb2ff4037ec38b553289"
FIRST="364625eb55377777d83c61cb1f6761cc97caa9ee31ef1cb142b0dc99d7e1a691"
LAST="d1ee4a996eedc4e2e17e9922bd61ce7371e227c0aac39b217d23aabae0b135d5"
TARGETS=(("engenharia","ibge_municipality_get",5103601),("ciencias","sidra_population_2022_get",5104807),("operacoes","sidra_population_2022_get",5105200),("governanca","ibge_municipality_get",5103908))
REVIEWERS=("vigia","conselho")
# Exact public marker bytes from the completed native job, frozen before review.
# Not a verdict and not the private signed receipt/payload.
_PUBLIC="[{\"actor_plugin_grant\":false,\"actual_actor_channel_verified\":true,\"actual_public_get_calls\":1,\"approval_transport_sha256\":\"4ff9e91c2cff80e7277021322c412542c4c1e1b9a9c9f638b31499023460507d\",\"before_snapshot_sha256\":\"364625eb55377777d83c61cb1f6761cc97caa9ee31ef1cb142b0dc99d7e1a691\",\"broker_receipts_new\":4,\"final_snapshot_sha256\":\"de6609050d3f650da8538828a8693855c90ba45eda1da7cbfeef5d2013c9f2d8\",\"journal_chain_sha256\":\"a8f9af3757d0dcf0e0a6e987924ef70575555c668233c9ec680aecaa1188c934\",\"journal_identity_sha256\":\"ae7441f842f3c90ef175a1708ebd152a25c89fbff1539d452955933ae60abc84\",\"municipality\":5103601,\"native_durable_fence_verified\":true,\"new_memory_refs\":2,\"new_sessions\":1,\"normalized_sha256\":\"1d299f3ebc31d1cf7958f4571aede14f0906740e535127a763f81bfa1dc99ab2\",\"operation\":\"ibge_municipality_get\",\"operational_go\":false,\"ordinal\":1,\"paid_usd\":0,\"prior_gen2_preserved\":271,\"prior_historical_preserved\":77,\"provider_calls\":0,\"raw_sha256\":\"abd5ac05e94f8565ef9a8cfb8921175600073937a73e7f795936645e183a846b\",\"review_sha256\":\"d966c27447c1af9f2e649929c97c9995bdd50f148a63a8b31fda934df64acee6\",\"reviewed_workflow_sha256\":\"c6473e22c7cbba6710a2fc10ee4f781992d71a29a5cdda3ca2abe839eed77e71\",\"role\":\"engenharia\",\"semantic_learning_proven\":false,\"source_package_sha256\":\"bb65c688ac1a0760afd49b116943b214bff3e1116086bb2ff4037ec38b553289\",\"source_sha\":\"f531b01309d30372dc64d84dcaa65019a792ae98\",\"status\":\"G4_RING6_ROLE_NATIVE_MATCH\"},{\"actor_plugin_grant\":false,\"actual_actor_channel_verified\":true,\"actual_public_get_calls\":1,\"approval_transport_sha256\":\"ddd73cc59cd7cbcbeb1e88f1096452e33d1f28cd084e3d9865d498669cc3ab4f\",\"before_snapshot_sha256\":\"de6609050d3f650da8538828a8693855c90ba45eda1da7cbfeef5d2013c9f2d8\",\"broker_receipts_new\":4,\"final_snapshot_sha256\":\"1528d60fe571ea5c2a0b41bb1d5b79ee7a1fd3c067a89e4b578933087376964e\",\"journal_chain_sha256\":\"64ef23f1fc8c1c7252f37ddefbc2cf04f14c905cba80d850b7f3ef6ad4d8862a\",\"journal_identity_sha256\":\"ff6781fda01d4817371aa76746fba8fb30ce20bd179dcbfdff7f4f7cfc3fafe1\",\"municipality\":5104807,\"native_durable_fence_verified\":true,\"new_memory_refs\":2,\"new_sessions\":1,\"normalized_sha256\":\"8475d4bbf053249db1b1269d17c1306f2d550f6c24db55b4ef4432be6dff04f6\",\"operation\":\"sidra_population_2022_get\",\"operational_go\":false,\"ordinal\":2,\"paid_usd\":0,\"prior_gen2_preserved\":275,\"prior_historical_preserved\":77,\"provider_calls\":0,\"raw_sha256\":\"590cfa247ac399b36d518cd2ab3de864ac316729feae984e0800ae3a3d8b1db9\",\"review_sha256\":\"1af803d84c106b3a02dd61bd0dcefadc6a93b728df2cbad3024b49662c8beab6\",\"reviewed_workflow_sha256\":\"c6473e22c7cbba6710a2fc10ee4f781992d71a29a5cdda3ca2abe839eed77e71\",\"role\":\"ciencias\",\"semantic_learning_proven\":false,\"source_package_sha256\":\"bb65c688ac1a0760afd49b116943b214bff3e1116086bb2ff4037ec38b553289\",\"source_sha\":\"f531b01309d30372dc64d84dcaa65019a792ae98\",\"status\":\"G4_RING6_ROLE_NATIVE_MATCH\"},{\"actor_plugin_grant\":false,\"actual_actor_channel_verified\":true,\"actual_public_get_calls\":1,\"approval_transport_sha256\":\"919c583ab51cd3ab406713e61ddc92ba39c46ccb4a4c28981d605ed99e48f4e7\",\"before_snapshot_sha256\":\"1528d60fe571ea5c2a0b41bb1d5b79ee7a1fd3c067a89e4b578933087376964e\",\"broker_receipts_new\":4,\"final_snapshot_sha256\":\"f25bcd328be31e1c48812ad43ab6ac5f3664707efa6ef30c8989b7508bebae27\",\"journal_chain_sha256\":\"b4b833bcbd25eca25fba19902f24663d012c0e0516be167c54c1b90be734057b\",\"journal_identity_sha256\":\"a83868214e5373a6250e2adb044b32b6715ebd6b3c91d399c4d416967e36750c\",\"municipality\":5105200,\"native_durable_fence_verified\":true,\"new_memory_refs\":2,\"new_sessions\":1,\"normalized_sha256\":\"c986a23f71a673807dbea93aba7b8ed92b5b512c5513506de5030efd4bda50b4\",\"operation\":\"sidra_population_2022_get\",\"operational_go\":false,\"ordinal\":3,\"paid_usd\":0,\"prior_gen2_preserved\":279,\"prior_historical_preserved\":77,\"provider_calls\":0,\"raw_sha256\":\"7aad56963e5b20b6fad605ac6c665d0cd43c79f6291648c848af60c058c1fd29\",\"review_sha256\":\"8c84eb0df4a5bb0fd72e2a033a0837ec078d4e41cd3d145c3a61e8bac43988dc\",\"reviewed_workflow_sha256\":\"c6473e22c7cbba6710a2fc10ee4f781992d71a29a5cdda3ca2abe839eed77e71\",\"role\":\"operacoes\",\"semantic_learning_proven\":false,\"source_package_sha256\":\"bb65c688ac1a0760afd49b116943b214bff3e1116086bb2ff4037ec38b553289\",\"source_sha\":\"f531b01309d30372dc64d84dcaa65019a792ae98\",\"status\":\"G4_RING6_ROLE_NATIVE_MATCH\"},{\"actor_plugin_grant\":false,\"actual_actor_channel_verified\":true,\"actual_public_get_calls\":1,\"approval_transport_sha256\":\"9c5d6f9973deb53f1396521de52ec77fa80eca5175b04688bd4ca96f5e80bc09\",\"before_snapshot_sha256\":\"f25bcd328be31e1c48812ad43ab6ac5f3664707efa6ef30c8989b7508bebae27\",\"broker_receipts_new\":4,\"final_snapshot_sha256\":\"d1ee4a996eedc4e2e17e9922bd61ce7371e227c0aac39b217d23aabae0b135d5\",\"journal_chain_sha256\":\"3c8fe0db00c6701465e2abb7cd081f5798e8b9a1647ebdeb70ed045c0f8e8b76\",\"journal_identity_sha256\":\"ef29b70b92c9a2f2ff585dfab9712075ce789e1b85b29a07c10f08a74ed679a7\",\"municipality\":5103908,\"native_durable_fence_verified\":true,\"new_memory_refs\":2,\"new_sessions\":1,\"normalized_sha256\":\"881211ea5c5228b15581dd5b37f2dc8c52e9cd03751ae80eab5eb5f40a140e59\",\"operation\":\"ibge_municipality_get\",\"operational_go\":false,\"ordinal\":4,\"paid_usd\":0,\"prior_gen2_preserved\":283,\"prior_historical_preserved\":77,\"provider_calls\":0,\"raw_sha256\":\"8918d625eafae52396e5e72eda4bf71491dc1b5d4d9836cd17232a57117023a0\",\"review_sha256\":\"47ef3c2fccf11cb8ca218377e6a67a7120ca63a9e05d506e24c6d497709858dd\",\"reviewed_workflow_sha256\":\"c6473e22c7cbba6710a2fc10ee4f781992d71a29a5cdda3ca2abe839eed77e71\",\"role\":\"governanca\",\"semantic_learning_proven\":false,\"source_package_sha256\":\"bb65c688ac1a0760afd49b116943b214bff3e1116086bb2ff4037ec38b553289\",\"source_sha\":\"f531b01309d30372dc64d84dcaa65019a792ae98\",\"status\":\"G4_RING6_ROLE_NATIVE_MATCH\"}]"
import json
def need(ok):
    if not ok: raise PermissionError("P3_REVIEW_DENIED")
def digest(v):return sha256(canonical(v)).hexdigest()
def public_manifest():
    return {"run":RUN,"job":JOB,"source":SOURCE,"workflow":WORKFLOW,"package":PACKAGE,"records":json.loads(_PUBLIC)}
def _pin(v):return type(v) is str and re.fullmatch("[a-f0-9]{64}",v) is not None
def evaluate(manifest):
    """Recompute technical checks; not proof of the remote source or own reviewer identity."""
    need(type(manifest) is dict and set(manifest)=={"run","job","source","workflow","package","records"})
    need(type(manifest["run"]) is int and manifest["run"]==RUN and type(manifest["job"]) is int and manifest["job"]==JOB
         and (manifest["source"],manifest["workflow"],manifest["package"])==(SOURCE,WORKFLOW,PACKAGE))
    records=manifest["records"];need(type(records) is list and len(records)==4)
    before=FIRST;findings=[];seen={k:set() for k in ("journal_identity_sha256","journal_chain_sha256","review_sha256","approval_transport_sha256","raw_sha256","normalized_sha256")}
    for index,(entry,target) in enumerate(zip(records,TARGETS),1):
        role,op,code=target
        fixed={"status":"G4_RING6_ROLE_NATIVE_MATCH","role":role,"operation":op,"municipality":code,"ordinal":index,
            "before_snapshot_sha256":before,"actual_public_get_calls":1,"actor_plugin_grant":False,"broker_receipts_new":4,
            "new_sessions":1,"new_memory_refs":2,"provider_calls":0,"paid_usd":0,"operational_go":False,
            "semantic_learning_proven":False,"actual_actor_channel_verified":True,"native_durable_fence_verified":True,
            "prior_gen2_preserved":271+4*(index-1),"prior_historical_preserved":77,
            "source_sha":SOURCE,"reviewed_workflow_sha256":WORKFLOW,"source_package_sha256":PACKAGE}
        need(type(entry) is dict and set(entry)==set(fixed)|set(seen)|{"final_snapshot_sha256"})
        need(all(type(entry[k]) is type(v) and entry[k]==v for k,v in fixed.items()))
        end=entry["final_snapshot_sha256"];need(_pin(end) and end!=before)
        for key,prior in seen.items():
            value=entry[key];need(_pin(value) and value not in prior);prior.add(value)
        findings.append({"role":role,"evidence_sha256":digest(entry),"receipt_count":entry["broker_receipts_new"],
                         "session_count":entry["new_sessions"],"memory_refs":entry["new_memory_refs"],"public_get_count":entry["actual_public_get_calls"]})
        before=end
    need(before==LAST)
    # Exact public evidence, not caller-supplied TOFU. Check AFTER structural criteria.
    need(canonical(manifest)==canonical(public_manifest()))
    return {"scope":"public_native_marker_integrity_only","source_run":RUN,"source_job":JOB,
            "manifest_sha256":digest(manifest),"findings":findings,"chain_end":before,
            "raw_receipt_signatures_independently_checked":False,"semantic_learning_proven":False}
def review(manifest,reviewer,nonce,session):
    need(type(reviewer) is str and reviewer in REVIEWERS and _pin(nonce) and nonce!="0"*64)
    need(type(session) is str and str(UUID(session))==session)
    checked=evaluate(manifest)
    return {"domain":DOMAIN,"reviewer":reviewer,"nonce":nonce,"session":session,
            "verdict":"PUBLIC_MARKER_CONSISTENT","technical":checked}
def own_memory(review_result):
    # Host must independently reconstruct review() for the exact expected context.
    need(type(review_result) is dict and set(review_result)=={"domain","reviewer","nonce","session","verdict","technical"})
    expected=review(public_manifest(),review_result["reviewer"],review_result["nonce"],review_result["session"])
    need(canonical(review_result)==canonical(expected))
    return {"key":"p3review."+digest([DOMAIN,expected["reviewer"],expected["nonce"],expected["session"]]),"version":1,"value":"sha256:"+digest(expected)}
def signed_own_memory(manifest,reviewer,nonce,session,*,actor,public,seal,signer):
    """Only after authenticated launcher and own session OPEN; never loads key or dispatches.
    Caller MUST independently pin actor/public/seal via actual GEN2 runtime.
    """
    need(type(actor) is str and re.fullmatch("new35-[0-9a-f]{32}",actor) and _pin(public) and _pin(seal)
         and signer.public_key().public_bytes_raw().hex()==public)
    verdict=review(manifest,reviewer,nonce,session)
    return verdict,sign(signer,seal,actor,session,"put_memory",own_memory(verdict))
