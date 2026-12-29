import pytest

from agrolog_mcp.xml_parser import (
    extrair_documento_fiscal_xml,
    mask_access_key,
    mask_cnpj,
    parse_cte_xml,
    parse_nfe_xml,
)

SAMPLE_NFE = """<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">
  <NFe>
    <infNFe Id="NFe41261200000000000191550010000123451000123456" versao="4.00">
      <ide>
        <nNF>12345</nNF>
        <serie>1</serie>
        <dhEmi>2026-12-28T09:15:00-03:00</dhEmi>
      </ide>
      <emit>
        <CNPJ>12.345.678/0001-90</CNPJ>
        <xNome>Cooperativa Oeste PR</xNome>
        <enderEmit><xMun>Toledo</xMun><UF>PR</UF></enderEmit>
      </emit>
      <dest>
        <CNPJ>98.765.432/0001-10</CNPJ>
        <xNome>Terminal Paranagua</xNome>
        <enderDest><xMun>Paranagua</xMun><UF>PR</UF></enderDest>
      </dest>
      <det nItem="1">
        <prod>
          <xProd>SOJA EM GRAO</xProd>
          <NCM>12019000</NCM>
          <uCom>KG</uCom>
          <qCom>38000.00</qCom>
          <vProd>82080.00</vProd>
        </prod>
      </det>
      <total><ICMSTot><vNF>82080.00</vNF></ICMSTot></total>
      <transp><vol><pesoL>37392.0</pesoL><pesoB>38000.0</pesoB></vol></transp>
      <infAdic><infCpl>LOTE: EXP-2026-PR01 | Umidade: 15,2% | Impureza: 1,4%</infCpl></infAdic>
    </infNFe>
  </NFe>
</nfeProc>"""

SAMPLE_CTE = """<?xml version="1.0" encoding="UTF-8"?>
<cteProc xmlns="http://www.portalfiscal.inf.br/cte" versao="4.00">
  <CTe>
    <infCte Id="CTe41261211111111000199570010000089011000089012" versao="4.00">
      <ide>
        <nCT>8901</nCT>
        <dhEmi>2026-12-28T10:00:00-03:00</dhEmi>
        <xMunIni>Toledo</xMunIni><UFIni>PR</UFIni>
        <xMunFim>Paranagua</xMunFim><UFFim>PR</UFFim>
      </ide>
      <vPrest><vTPrest>9310.00</vTPrest></vPrest>
      <infCTeNorm>
        <infCarga>
          <vCarga>82080.00</vCarga>
          <proPred>SOJA EM GRAO</proPred>
          <infQ><cUnid>02</cUnid><tpMed>PESO TON</tpMed><qCarga>38.0</qCarga></infQ>
        </infCarga>
        <infDoc>
          <infNFe><chave>41261200000000000191550010000123451000123456</chave></infNFe>
        </infDoc>
      </infCTeNorm>
    </infCte>
  </CTe>
</cteProc>"""


def test_parse_nfe_xml_extracts_fields_and_masks_pii():
    res = parse_nfe_xml(SAMPLE_NFE)
    assert res["document_type"] == "nfe"
    assert res["numero_nf"] == "12345"
    assert res["serie"] == "1"
    assert res["emitente"]["municipio"] == "Toledo"
    assert res["emitente"]["cnpj_masked"] == "**.***.***/****-90"
    assert "12.345.678" not in str(res)
    assert res["chave_acesso_mascarada"] == "412612...3456"
    assert res["peso_bruto_kg"] == 38000.0
    assert res["peso_liquido_kg"] == 37392.0
    assert res["valor_total_brl"] == 82080.0
    assert res["metadados_romaneio"]["umidade_percentual"] == 15.2
    assert res["metadados_romaneio"]["impureza_percentual"] == 1.4
    assert res["metadados_romaneio"]["lote_id"] == "EXP-2026-PR01"
    assert res["requires_human_review"] is True
    assert res["fiscal_validation"]["ncm_agro_detected"] is True
    assert res["fiscal_validation"]["chave_mod11_valid"] is False
    assert res["fiscal_validation"]["emitente_cnpj_valid"] is False
    assert res["fiscal_validation"]["destinatario_cnpj_valid"] is False
    assert res["validation_warnings"] == [
        "Chave NF-e com dígito verificador Módulo 11 inválido",
        "CNPJ do emitente com dígito verificador inválido",
        "CNPJ do destinatário com dígito verificador inválido",
    ]


def test_parse_cte_xml_converts_ton_and_masks_nfe_key():
    res = parse_cte_xml(SAMPLE_CTE)
    assert res["document_type"] == "cte"
    assert res["numero_ct"] == "8901"
    assert res["origem"] == {"municipio": "Toledo", "uf": "PR"}
    assert res["destino"] == {"municipio": "Paranagua", "uf": "PR"}
    assert res["valor_frete_brl"] == 9310.0
    assert res["peso_kg"] == 38000.0
    assert res["chaves_nfe_mascaradas"] == ["412612...3456"]
    assert res["requires_human_review"] is True


def test_autodetect_and_warnings():
    assert extrair_documento_fiscal_xml(SAMPLE_NFE)["document_type"] == "nfe"
    assert extrair_documento_fiscal_xml(SAMPLE_CTE)["document_type"] == "cte"
    minimal = "<NFe><infNFe></infNFe></NFe>"
    parsed = parse_nfe_xml(minimal)
    assert len(parsed["validation_warnings"]) >= 3
    assert parsed["requires_human_review"] is True


def test_reject_xxe_and_doctype_and_invalid():
    hostile = "<!DOCTYPE x [<!ENTITY a 'secret'>]><NFe><infNFe>&a;</infNFe></NFe>"
    with pytest.raises(ValueError, match="DTD/entities"):
        extrair_documento_fiscal_xml(hostile)
    with pytest.raises(ValueError):
        extrair_documento_fiscal_xml("   ")
    with pytest.raises(ValueError):
        extrair_documento_fiscal_xml("<root><hello/></root>")


def test_mask_helpers():
    assert mask_cnpj("12345678000190") == "**.***.***/****-90"
    assert mask_access_key("41261200000000000191550010000123451000123456") == "412612...3456"
