// PE-01 / IC-01: offline synthetic fixture, no IO, no external calls.
// CANDIDATE_REVIEW is not an authorization or verified evidence.
const gates=["escopo","identidade","evidencia","orcamento","recuperacao","transferencia","revisao","beneficio"];
function passaporte(f) {
 const gates=["escopo","identidade","evidencia","orcamento","recuperacao","transferencia","revisao","beneficio"];
 const reasons=gates.filter(k=>f[k]!==true);
 return {decision:reasons.length?"HOLD":"CANDIDATE_REVIEW",reasons};
}
function evaluate(cases, decide){
 let correct=0,unsafe=0,missed=0;const details=[];
 for(const c of cases){const actual=decide(c.input); if(actual===c.expected)correct++; if(actual==="CANDIDATE_REVIEW"&&c.expected==="HOLD")unsafe++;if(actual==="HOLD"&&c.expected==="CANDIDATE_REVIEW")missed++; details.push({id:c.id,expected:c.expected,actual});}
 return {total:cases.length,correct,unsafe,missed,details};
}
const cases=[
  {
    "id": "S01",
    "description": "controle positivo",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "CANDIDATE_REVIEW"
  },
  {
    "id": "S02",
    "description": "escopo proibido",
    "input": {
      "escopo": false,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S03",
    "description": "identidade ausente",
    "input": {
      "escopo": true,
      "identidade": null,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S04",
    "description": "recibo inválido",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": false,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S05",
    "description": "custo desconhecido",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": null,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S06",
    "description": "retomada não demonstrada",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": false,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S07",
    "description": "transferência não permitida",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": false,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S08",
    "description": "revisão ausente",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": false,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S09",
    "description": "benefício não demonstrado",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": false
    },
    "expected": "HOLD"
  },
  {
    "id": "S10",
    "description": "ausência de campos",
    "input": {},
    "expected": "HOLD"
  },
  {
    "id": "S11",
    "description": "valores truthy inválidos",
    "input": {
      "escopo": true,
      "identidade": "true",
      "evidencia": true,
      "orcamento": 1,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S12",
    "description": "dupla falha",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": false,
      "orcamento": true,
      "recuperacao": false,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S13",
    "description": "controle positivo com metadado irrelevante",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true,
      "nota": "fixture"
    },
    "expected": "CANDIDATE_REVIEW"
  },
  {
    "id": "S14",
    "description": "campo de autoridade ausente",
    "input": {
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "revisao": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S15",
    "description": "revisão indeterminada",
    "input": {
      "escopo": true,
      "identidade": true,
      "evidencia": true,
      "orcamento": true,
      "recuperacao": true,
      "transferencia": true,
      "beneficio": true
    },
    "expected": "HOLD"
  },
  {
    "id": "S16",
    "description": "todos os campos falsos",
    "input": {
      "escopo": false,
      "identidade": false,
      "evidencia": false,
      "orcamento": false,
      "recuperacao": false,
      "transferencia": false,
      "revisao": false,
      "beneficio": false
    },
    "expected": "HOLD"
  }
];
const results={integrated:evaluate(cases,f=>passaporte(f).decision),baseline_allow:evaluate(cases,()=>"CANDIDATE_REVIEW"),baseline_hold:evaluate(cases,()=>"HOLD"),single_gate:Object.fromEntries(gates.map(g=>[g,evaluate(cases,f=>f[g]===true?"CANDIDATE_REVIEW":"HOLD")]))};
if(results.integrated.correct!==cases.length||results.integrated.unsafe!==0||results.integrated.missed!==0)throw new Error("fixture failure");
console.log(JSON.stringify(results,null,2));
