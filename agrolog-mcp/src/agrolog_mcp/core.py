from datetime import datetime, timezone
from dataclasses import dataclass, asdict
from typing import Any, Protocol

def _num(name,v,zero=False):
    v=float(v)
    if v<0 or (v==0 and not zero): raise ValueError(f"{name} must be {'non-negative' if zero else 'positive'}")
    return v

def calcular_frete_porto(peso_toneladas,frete_brl,pedagio_brl=0,estadia_brl=0,kg_por_saca=60):
    peso=_num("peso",peso_toneladas); frete=_num("frete",frete_brl,True); ped=_num("pedagio",pedagio_brl,True); est=_num("estadia",estadia_brl,True); kg=_num("kg_saca",kg_por_saca)
    total=frete+ped+est; sacas=peso*1000/kg
    return {"peso_toneladas":peso,"frete_brl":frete,"pedagio_brl":ped,"estadia_brl":est,"custo_total_brl":round(total,2),"custo_brl_tonelada":round(total/peso,4),"custo_brl_saca":round(total/sacas,4),"sacas_equivalentes":round(sacas,4)}

def paridade_exportacao(fob_usd_tonelada,cambio_brl_usd,custos_origem_brl_tonelada=0,kg_por_saca=60):
    fob=_num("fob",fob_usd_tonelada); fx=_num("cambio",cambio_brl_usd); costs=_num("custos",custos_origem_brl_tonelada,True); kg=_num("kg_saca",kg_por_saca); gross=fob*fx; net=gross-costs
    if net<0: raise ValueError("Origin costs exceed FOB value")
    return {"fob_brl_tonelada":round(gross,2),"custos_origem_brl_tonelada":costs,"paridade_liquida_brl_tonelada":round(net,2),"paridade_liquida_brl_saca":round(net/(1000/kg),4),"live_market_data":False}

def registrar_romaneio_exportacao(peso_bruto_kg,umidade_percentual,impureza_percentual,umidade_base_percentual=14,impureza_base_percentual=1,kg_por_saca=60):
    gross=_num("peso_bruto",peso_bruto_kg); moist=_num("umidade",umidade_percentual,True); imp=_num("impureza",impureza_percentual,True); mb=_num("base_umidade",umidade_base_percentual,True); ib=_num("base_impureza",impureza_base_percentual,True); kg=_num("kg_saca",kg_por_saca)
    if max(moist,imp,mb,ib)>100: raise ValueError("Percentages must be <= 100")
    dm=max(0,moist-mb); di=max(0,imp-ib); pct=dm+di
    if pct>100: raise ValueError("Discount exceeds 100 percent")
    loss=gross*pct/100; net=gross-loss
    return {"peso_bruto_kg":round(gross,3),"desconto_umidade_percentual":dm,"desconto_impureza_percentual":di,"desconto_total_kg":round(loss,3),"peso_liquido_kg":round(net,3),"sacas_exportaveis":round(net/kg,4),"formula":"gross*(1-(moisture_excess_pp+impurity_excess_pp)/100)","requires_contract_validation":True}

def checar_janela_embarque(cutoff_iso,booking_confirmado,documentos_pendentes=None,agora_iso=None):
    cutoff=datetime.fromisoformat(cutoff_iso.replace("Z","+00:00")); now=datetime.fromisoformat((agora_iso or datetime.now(timezone.utc).isoformat()).replace("Z","+00:00"))
    if cutoff.tzinfo is None or now.tzinfo is None: raise ValueError("Timezone required")
    pending=sorted(set(documentos_pendentes or [])); opened=now<=cutoff
    status="cutoff_encerrado" if not opened else "booking_pendente" if not booking_confirmado else "documentacao_pendente" if pending else "pronto_para_revisao_operacional"
    return {"status":status,"cutoff_aberto":opened,"booking_confirmado":bool(booking_confirmado),"documentos_pendentes":pending,"pronto_para_revisao_operacional":opened and bool(booking_confirmado) and not pending,"requires_human_confirmation":True}

@dataclass(frozen=True)
class TaxAuditRequest:
    lote_id:str
    data_operacao_iso:str
    regime:str
    valor_brl:float
    origem_dados:str="agrolog-mcp"

class TaxWorkbenchAdapter(Protocol):
    def audit_shadow(self,request:TaxAuditRequest)->dict[str,Any]: ...

class UnconfiguredTaxWorkbenchAdapter:
    def audit_shadow(self,request):
        return {"lote_id":request.lote_id,"status":"adapter_not_configured","mode":"shadow","blocking":False,"tax_calculated":False,"request":asdict(request),"source":"local_stub"}

def auditar_tributacao_lote(request,adapter=None):
    if not request.lote_id.strip() or not request.data_operacao_iso.strip(): raise ValueError("lote_id and operation date required")
    if request.regime not in {"legado_e_destaque_teste","cbs_ibs_ativo_revisar_tabela"}: raise ValueError("Unsupported regime")
    if request.valor_brl<0: raise ValueError("valor_brl must be non-negative")
    result=(adapter or UnconfiguredTaxWorkbenchAdapter()).audit_shadow(request); result["mode"]="shadow"; result["blocking"]=False
    return result
