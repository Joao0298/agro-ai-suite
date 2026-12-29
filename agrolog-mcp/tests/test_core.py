import pytest
from agrolog_mcp.core import (
    TaxAuditRequest,
    auditar_tributacao_lote,
    calcular_frete_porto,
    checar_janela_embarque,
    paridade_exportacao,
    registrar_romaneio_exportacao,
)
def test_freight():
    r=calcular_frete_porto(100,10000,500,250); assert r["custo_total_brl"]==10750 and r["custo_brl_saca"]==6.45
@pytest.mark.parametrize("args",[(0,1),(1,-1)])
def test_freight_validation(args):
    with pytest.raises(ValueError): calcular_frete_porto(*args)
def test_parity(): assert paridade_exportacao(250,5,100)["paridade_liquida_brl_saca"]==69
def test_parity_negative():
    with pytest.raises(ValueError): paridade_exportacao(100,5,600)
def test_weighbill():
    r=registrar_romaneio_exportacao(10000,16,2); assert r["peso_liquido_kg"]==9700; assert r["sacas_exportaveis"]==pytest.approx(161.6667)
def test_weighbill_invalid():
    with pytest.raises(ValueError): registrar_romaneio_exportacao(1000,101,1)
def test_cutoff():
    r=checar_janela_embarque("2027-01-01T12:00:00Z",True,["DUE"],"2027-01-01T10:00:00Z"); assert r["status"]=="documentacao_pendente"
def test_cutoff_timezone():
    with pytest.raises(ValueError): checar_janela_embarque("2027-01-01T12:00:00",True,[],"2027-01-01T10:00:00Z")
def test_tax_shadow():
    q=TaxAuditRequest("L1","2027-01-01","legado_e_destaque_teste",10); r=auditar_tributacao_lote(q); assert r["mode"]=="shadow" and not r["blocking"] and not r["tax_calculated"]
def test_tax_flag():
    with pytest.raises(ValueError): auditar_tributacao_lote(TaxAuditRequest("L1","2027-01-01","x",10))
