"""Fresh public controlled inventory development cases; no B02 or model."""
import json,hashlib
def raw(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
DOMAIN="inventario-ficticio"
REVISION=3
# Domain vocabulary fixed independently of all case values and source packets.
# Several atoms and aliases remain unused as counterexample candidates.
VOCAB={"schema":"d3-atomic-domain-v1","domain":DOMAIN,"revision":REVISION,"state":"active",
       "period":"YYYY-QN_1000_9999_Q1_Q4","axes":{
       "territorio":[{"atom":"deposito-azul","aliases":["armazem-azul"]},
          {"atom":"deposito-verde","aliases":["armazem-verde"]},
          {"atom":"galpao-prata","aliases":["pavilhao-prata"]},
          {"atom":"galpao-ouro","aliases":["pavilhao-ouro"]},
          {"atom":"setor-leste","aliases":["ala-leste"]}],
       "unidade":[{"atom":"estojo","aliases":["caixa-rigida"]},
          {"atom":"sacola","aliases":["bolsa-flexivel"]},
          {"atom":"tubo","aliases":["cano"]},{"atom":"rolo","aliases":["bobina"]}],
       "variavel":[{"atom":"cartoes-virtuais","aliases":["fichas-virtuais"]},
          {"atom":"aneis-sinteticos","aliases":["aros-sinteticos"]},
          {"atom":"cabos-ficticios","aliases":["fios-ficticios"]},
          {"atom":"pecas-imaginarias","aliases":["componentes-imaginarios"]},
          {"atom":"marcadores-oficina","aliases":["sinais-oficina"]}]}}

def bundle(label,scope,proses,q,c):
    cu=scope["unidade"]+"/unit"
    def rec(suffix,role,s,value,revision,active):
        i=f"{label}-{suffix}"
        return dict(id=i,role=role,scope=s,value=value,revision=revision,active=active,
                    source="inventado-dev05",source_sha256=sha(i.encode()))
    return dict(schema="d3-hybrid-dev-v2",target_scope=scope,capacity_unit=cu,
        claims=[dict(id=f"{label}-claim-{i+1}",text=p) for i,p in enumerate(proses)],
        records=[rec("quantity","quantity",scope,q,3,True),
                 rec("obsolete","quantity",scope,q+2,2,False),
                 rec("capacity","capacity",dict(scope,unidade=cu),c,1,True),
                 rec("distractor","capacity",dict(scope,unidade=cu,territorio="setor-leste"),1,1,True)])

def cases():
    # Cases deliberately exercise aliases that mean both matching and nonmatching
    # atoms. The decimals are independently counted expected values in tests.
    specs=[
      (dict(periodo="2111-Q1",territorio="deposito-azul",unidade="estojo",variavel="cartoes-virtuais"),
       ("O período é o primeiro trimestre de 2111.","O local é armazém azul.",
        "A unidade contada é bolsa flexível.","O indicador mede fichas virtuais."),
       ("O período é o segundo trimestre de 2111.","O local é armazém azul.",
        "A unidade contada é bolsa flexível.","O indicador mede fichas virtuais."),(22,6),(25,5)),
      (dict(periodo="2112-Q3",territorio="deposito-verde",unidade="sacola",variavel="aneis-sinteticos"),
       ("A unidade de medida é sacola.","A variável descreve aros sintéticos.",
        "O território é armazém azul.","O período é o quarto trimestre de 2112."),
       ("A unidade de medida é sacola.","A variável descreve aros sintéticos.",
        "O território é armazém verde.","O período é o quarto trimestre de 2112."),(1,7),(52,8)),
      (dict(periodo="2113-Q2",territorio="galpao-prata",unidade="tubo",variavel="cabos-ficticios"),
       ("O indicador mede fios fictícios.","A contagem corresponde ao segundo trimestre de 2113.",
        "A unidade contada é cano.","A área considerada é pavilhão ouro."),
       ("O indicador mede fios fictícios.","A contagem corresponde ao segundo trimestre de 2113.",
        "A unidade contada é bobina.","A área considerada é pavilhão ouro."),(77,11),(83,11)),
      (dict(periodo="2114-Q4",territorio="galpao-ouro",unidade="rolo",variavel="pecas-imaginarias"),
       ("A variável descreve componentes imaginários.","O território é pavilhão ouro.",
        "A unidade contada é bobina.","O período é o terceiro trimestre de 2114."),
       ("A variável descreve sinais oficina.","O território é pavilhão ouro.",
        "A unidade contada é bobina.","O período é o terceiro trimestre de 2114."),(101,9),(94,7))]
    return [(f"public05-{i+1}-{j+1}",bundle(f"public05-{i+1}-{j+1}",s,p,*v))
            for i,(s,a,b,n1,n2) in enumerate(specs) for j,(p,v) in enumerate(((a,n1),(b,n2)))]
