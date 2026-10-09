// Server-only adapter contract. Never instantiate from client-supplied config.
// Deployment must prove gateway identity headers cannot be supplied by the caller.
export function createSitesIdentityResolver({request,isTrustedIngress=()=>false,allowedSubject,getConsent,now=()=>Date.now()}={}) {
 return () => {
  if(!isTrustedIngress(request)) return null;
  const subject=request?.headers?.get("oai-authenticated-user-id");
  if(!subject || !allowedSubject || subject!==allowedSubject) return null;
  const consent=typeof getConsent==="function"?getConsent(subject):null;
  if(!consent || consent.subject!==subject || consent.revoked===true ||
    consent.classification!=="synthetic" || !Number.isSafeInteger(consent.expires_at) ||
    consent.expires_at<=now()) return null;
  const permitted=new Set(["horus:seal","horus:open","horus:manifest"]);
  const scopes=Array.isArray(consent.scopes)?consent.scopes.filter(x=>permitted.has(x)):[];
  return Object.freeze({subject,scopes:Object.freeze(scopes)});
 };
}
