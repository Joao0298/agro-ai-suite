"""Safe, namespace-agnostic XML parser for Brazilian SEFAZ NF-e and CT-e documents."""

from __future__ import annotations

import re
import xml.etree.ElementTree as StdET
from typing import Any

from defusedxml import ElementTree as SafeET

MAX_XML_BYTES = 2_000_000
_DTD_OR_ENTITY_RE = re.compile(r"<!\s*(DOCTYPE|ENTITY)\b", re.IGNORECASE)
_DIGITS_RE = re.compile(r"\D+")

_UMIDADE_RE = re.compile(r"umidade\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*%?", re.IGNORECASE)
_IMPUREZA_RE = re.compile(r"impureza\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*%?", re.IGNORECASE)
_LOTE_RE = re.compile(r"lote(?:_id)?\s*[:=#]?\s*([A-Za-z0-9][A-Za-z0-9._/-]{1,40})", re.IGNORECASE)


def _local_name(tag: str) -> str:
    """Strip XML namespace prefix from a tag."""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _find_child(elem: StdET.Element | None, name: str) -> StdET.Element | None:
    if elem is None:
        return None
    for child in elem:
        if _local_name(child.tag) == name:
            return child
    return None


def _find_all_children(elem: StdET.Element | None, name: str) -> list[StdET.Element]:
    if elem is None:
        return []
    return [child for child in elem if _local_name(child.tag) == name]


def _find_descendant(elem: StdET.Element | None, name: str) -> StdET.Element | None:
    if elem is None:
        return None
    for node in elem.iter():
        if _local_name(node.tag) == name:
            return node
    return None


def _find_all_descendants(elem: StdET.Element | None, name: str) -> list[StdET.Element]:
    if elem is None:
        return []
    return [node for node in elem.iter() if _local_name(node.tag) == name]


def _child_text(elem: StdET.Element | None, name: str) -> str | None:
    child = _find_child(elem, name)
    if child is None or child.text is None:
        return None
    text = child.text.strip()
    return text or None


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    cleaned = value.strip().replace(",", ".")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def mask_cnpj(value: str | None) -> str | None:
    if not value:
        return None
    digits = _DIGITS_RE.sub("", value)
    if len(digits) == 14:
        return f"**.***.***/****-{digits[-2:]}"
    return "[CNPJ_REDACTED]"


def mask_cpf(value: str | None) -> str | None:
    if not value:
        return None
    digits = _DIGITS_RE.sub("", value)
    if len(digits) == 11:
        return f"***.***.***-{digits[-2:]}"
    return "[CPF_REDACTED]"


def mask_access_key(value: str | None) -> str | None:
    if not value:
        return None
    digits = _DIGITS_RE.sub("", value)
    if len(digits) >= 12:
        return f"{digits[:6]}...{digits[-4:]}"
    return "[KEY_REDACTED]"


_VALID_UF_CODES = frozenset({
    "11", "12", "13", "14", "15", "16", "17",
    "21", "22", "23", "24", "25", "26", "27", "28", "29",
    "31", "32", "33", "35",
    "41", "42", "43",
    "50", "51", "52", "53",
})
_AGRO_NCM_PREFIXES = ("1201", "1005", "1208", "2304", "1507", "0901", "1001", "1006")


def validar_cnpj_dv(cnpj: str | None) -> bool:
    """Valida os 2 dígitos verificadores de um CNPJ de 14 dígitos."""
    if not cnpj:
        return False
    digits = _DIGITS_RE.sub("", cnpj)
    if len(digits) != 14 or len(set(digits)) == 1:
        return False

    def _calc_dv(base: str, weights: list[int]) -> int:
        total = sum(int(d) * w for d, w in zip(base, weights, strict=True))
        rem = total % 11
        return 0 if rem < 2 else 11 - rem

    dv1 = _calc_dv(digits[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    dv2 = _calc_dv(digits[:12] + str(dv1), [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return digits[-2:] == f"{dv1}{dv2}"


def validar_chave_acesso_mod11(chave: str | None) -> dict[str, Any]:
    """Valida chave de acesso SEFAZ (44 dígitos) por Módulo 11, UF, modelo (55/57) e CNPJ embutido."""
    if not chave:
        return {
            "chave_len": 0,
            "chave_mod11_valid": None,
            "uf_code_valid": None,
            "modelo": None,
            "modelo_valid": None,
            "embedded_cnpj_valid": None,
        }
    cleaned = re.sub(r"^(NFe|CTe)", "", chave.strip(), flags=re.IGNORECASE)
    digits = _DIGITS_RE.sub("", cleaned)
    if len(digits) != 44:
        return {
            "chave_len": len(digits),
            "chave_mod11_valid": None,
            "uf_code_valid": None,
            "modelo": None,
            "modelo_valid": None,
            "embedded_cnpj_valid": None,
        }

    weights = [2, 3, 4, 5, 6, 7, 8, 9]
    total = 0
    for idx, ch in enumerate(reversed(digits[:43])):
        total += int(ch) * weights[idx % 8]
    rem = total % 11
    expected_dv = 0 if rem in (0, 1) else 11 - rem
    uf_code = digits[:2]
    modelo = digits[20:22]
    embedded_cnpj = digits[6:20]
    return {
        "chave_len": 44,
        "chave_mod11_valid": int(digits[43]) == expected_dv,
        "uf_code_valid": uf_code in _VALID_UF_CODES,
        "modelo": modelo,
        "modelo_valid": modelo in {"55", "57"},
        "embedded_cnpj_valid": validar_cnpj_dv(embedded_cnpj),
    }


def _safe_parse_xml(xml_content: str) -> StdET.Element:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("XML content must be a non-empty string")
    raw_bytes = xml_content.encode("utf-8")
    if len(raw_bytes) > MAX_XML_BYTES:
        raise ValueError(f"XML content exceeds {MAX_XML_BYTES} bytes limit")
    if _DTD_OR_ENTITY_RE.search(xml_content):
        raise ValueError("XML DTD/entities are not allowed")
    try:
        return SafeET.fromstring(raw_bytes)
    except Exception as exc:
        if "DTD" in str(exc).upper() or "ENTITY" in str(exc).upper():
            raise ValueError("XML DTD/entities are not allowed") from exc
        raise ValueError(f"Invalid XML content: {exc}") from exc


def _extract_party(node: StdET.Element | None, addr_tag: str) -> dict[str, Any]:
    if node is None:
        return {"nome": None, "municipio": None, "uf": None, "cnpj_masked": None, "cpf_masked": None}
    addr = _find_child(node, addr_tag)
    return {
        "nome": _child_text(node, "xNome"),
        "municipio": _child_text(addr, "xMun"),
        "uf": _child_text(addr, "UF"),
        "cnpj_masked": mask_cnpj(_child_text(node, "CNPJ")),
        "cpf_masked": mask_cpf(_child_text(node, "CPF")),
    }


def _extract_romaneio_metadata(inf_cpl: str | None) -> dict[str, Any]:
    if not inf_cpl:
        return {"umidade_percentual": None, "impureza_percentual": None, "lote_id": None}
    umidade_m = _UMIDADE_RE.search(inf_cpl)
    impureza_m = _IMPUREZA_RE.search(inf_cpl)
    lote_m = _LOTE_RE.search(inf_cpl)
    return {
        "umidade_percentual": _to_float(umidade_m.group(1)) if umidade_m else None,
        "impureza_percentual": _to_float(impureza_m.group(1)) if impureza_m else None,
        "lote_id": lote_m.group(1) if lote_m else None,
    }


def parse_nfe_xml(xml_content: str) -> dict[str, Any]:
    """Parse a SEFAZ NF-e XML string safely with PII masking."""
    root = _safe_parse_xml(xml_content)
    inf_nfe = root if _local_name(root.tag) == "infNFe" else _find_descendant(root, "infNFe")
    if inf_nfe is None:
        raise ValueError("XML does not contain an NF-e <infNFe> element")

    warnings: list[str] = []
    ide = _find_child(inf_nfe, "ide")
    emit_node = _find_child(inf_nfe, "emit")
    dest_node = _find_child(inf_nfe, "dest")
    emit_raw_cnpj = _child_text(emit_node, "CNPJ")
    dest_raw_cnpj = _child_text(dest_node, "CNPJ")
    emit = _extract_party(emit_node, "enderEmit")
    dest = _extract_party(dest_node, "enderDest")

    numero_nf = _child_text(ide, "nNF")
    serie = _child_text(ide, "serie")
    data_emissao = _child_text(ide, "dhEmi") or _child_text(ide, "dEmi")
    if not numero_nf:
        warnings.append("Campo ide/nNF ausente")

    raw_key = inf_nfe.attrib.get("Id")
    if not raw_key:
        ch_nfe = _find_descendant(root, "chNFe")
        raw_key = ch_nfe.text.strip() if ch_nfe is not None and ch_nfe.text else None

    itens: list[dict[str, Any]] = []
    cfop_list: list[str] = []
    ncm_agro = False
    for det in _find_all_children(inf_nfe, "det"):
        prod = _find_child(det, "prod")
        if prod is None:
            continue
        ncm = _child_text(prod, "NCM")
        cfop = _child_text(prod, "CFOP")
        if cfop and cfop not in cfop_list:
            cfop_list.append(cfop)
        if ncm:
            ncm_digits = _DIGITS_RE.sub("", ncm)
            if any(ncm_digits.startswith(p) for p in _AGRO_NCM_PREFIXES):
                ncm_agro = True
        itens.append({
            "descricao": _child_text(prod, "xProd"),
            "ncm": ncm,
            "cfop": cfop,
            "quantidade": _to_float(_child_text(prod, "qCom")),
            "unidade": _child_text(prod, "uCom"),
            "valor_brl": _to_float(_child_text(prod, "vProd")),
        })
    if not itens:
        warnings.append("Nenhum item <det>/<prod> encontrado")

    chave_check = validar_chave_acesso_mod11(raw_key)
    emit_cnpj_ok = validar_cnpj_dv(emit_raw_cnpj) if (emit_raw_cnpj and len(_DIGITS_RE.sub("", emit_raw_cnpj)) == 14) else None
    dest_cnpj_ok = validar_cnpj_dv(dest_raw_cnpj) if (dest_raw_cnpj and len(_DIGITS_RE.sub("", dest_raw_cnpj)) == 14) else None
    if chave_check["chave_mod11_valid"] is False:
        warnings.append("Chave NF-e com dígito verificador Módulo 11 inválido")
    if emit_cnpj_ok is False:
        warnings.append("CNPJ do emitente com dígito verificador inválido")
    if dest_cnpj_ok is False:
        warnings.append("CNPJ do destinatário com dígito verificador inválido")

    fiscal_validation = {
        **chave_check,
        "emitente_cnpj_valid": emit_cnpj_ok,
        "destinatario_cnpj_valid": dest_cnpj_ok,
        "cfop_list": cfop_list,
        "ncm_agro_detected": ncm_agro,
    }

    transp = _find_child(inf_nfe, "transp")
    peso_bruto_kg = 0.0
    peso_liquido_kg = 0.0
    has_peso_b = False
    has_peso_l = False
    for vol in _find_all_children(transp, "vol"):
        pb = _to_float(_child_text(vol, "pesoB"))
        pl = _to_float(_child_text(vol, "pesoL"))
        if pb is not None:
            peso_bruto_kg += pb
            has_peso_b = True
        if pl is not None:
            peso_liquido_kg += pl
            has_peso_l = True

    if not has_peso_b:
        warnings.append("Peso bruto (transp/vol/pesoB) ausente")

    icms_tot = _find_child(_find_child(inf_nfe, "total"), "ICMSTot")
    valor_total_brl = _to_float(_child_text(icms_tot, "vNF"))
    if valor_total_brl is None:
        warnings.append("Valor total (total/ICMSTot/vNF) ausente")

    inf_adic = _find_child(inf_nfe, "infAdic")
    inf_cpl = _child_text(inf_adic, "infCpl")
    metadados_romaneio = _extract_romaneio_metadata(inf_cpl)

    return {
        "document_type": "nfe",
        "numero_nf": numero_nf,
        "serie": serie,
        "chave_acesso_mascarada": mask_access_key(raw_key),
        "data_emissao": data_emissao,
        "emitente": emit,
        "destinatario": dest,
        "itens": itens,
        "peso_bruto_kg": round(peso_bruto_kg, 3) if has_peso_b else None,
        "peso_liquido_kg": round(peso_liquido_kg, 3) if has_peso_l else None,
        "valor_total_brl": round(valor_total_brl, 2) if valor_total_brl is not None else None,
        "metadados_romaneio": metadados_romaneio,
        "fiscal_validation": fiscal_validation,
        "validation_warnings": warnings,
        "requires_human_review": True,
    }


def parse_cte_xml(xml_content: str) -> dict[str, Any]:
    """Parse a SEFAZ CT-e XML string safely with PII masking."""
    root = _safe_parse_xml(xml_content)
    inf_cte = root if _local_name(root.tag) == "infCte" else _find_descendant(root, "infCte")
    if inf_cte is None:
        raise ValueError("XML does not contain a CT-e <infCte> element")

    warnings: list[str] = []
    ide = _find_child(inf_cte, "ide")
    numero_ct = _child_text(ide, "nCT")
    data_emissao = _child_text(ide, "dhEmi") or _child_text(ide, "dEmi")
    if not numero_ct:
        warnings.append("Campo ide/nCT ausente")

    origem = {
        "municipio": _child_text(ide, "xMunIni"),
        "uf": _child_text(ide, "UFIni"),
    }
    destino = {
        "municipio": _child_text(ide, "xMunFim"),
        "uf": _child_text(ide, "UFFim"),
    }

    v_prest = _find_child(inf_cte, "vPrest")
    valor_frete_brl = _to_float(_child_text(v_prest, "vTPrest"))
    if valor_frete_brl is None:
        warnings.append("Valor do frete (vPrest/vTPrest) ausente")

    inf_carga = _find_descendant(inf_cte, "infCarga")
    valor_carga_brl = _to_float(_child_text(inf_carga, "vCarga"))
    produto_predominante = _child_text(inf_carga, "proPred")

    peso_kg: float | None = None
    for inf_q in _find_all_children(inf_carga, "infQ"):
        tp_med = (_child_text(inf_q, "tpMed") or "").upper()
        c_unid = (_child_text(inf_q, "cUnid") or "").strip()
        q_carga = _to_float(_child_text(inf_q, "qCarga"))
        if q_carga is None:
            continue
        is_weight = any(k in tp_med for k in ("PESO", "BRUTO", "LIQ", "KG", "TON")) or c_unid in {"01", "02"}
        if not is_weight:
            continue
        if "TON" in tp_med or c_unid == "02":
            peso_kg = q_carga * 1000.0
            break
        peso_kg = q_carga
        break

    if peso_kg is None:
        warnings.append("Peso da carga (infCarga/infQ) ausente")

    chaves_nfe_mascaradas: list[str] = []
    for inf_nfe_ref in _find_all_descendants(inf_cte, "infNFe"):
        chave = _child_text(inf_nfe_ref, "chave")
        if chave:
            masked = mask_access_key(chave)
            if masked:
                chaves_nfe_mascaradas.append(masked)

    raw_key = inf_cte.attrib.get("Id")
    if not raw_key:
        ch_cte = _find_descendant(root, "chCTe")
        raw_key = ch_cte.text.strip() if ch_cte is not None and ch_cte.text else None

    chave_check = validar_chave_acesso_mod11(raw_key)
    if chave_check["chave_mod11_valid"] is False:
        warnings.append("Chave CT-e com dígito verificador Módulo 11 inválido")

    fiscal_validation = {
        **chave_check,
        "cfop_list": [],
        "ncm_agro_detected": None,
    }

    return {
        "document_type": "cte",
        "numero_ct": numero_ct,
        "chave_acesso_mascarada": mask_access_key(raw_key),
        "data_emissao": data_emissao,
        "origem": origem,
        "destino": destino,
        "valor_frete_brl": round(valor_frete_brl, 2) if valor_frete_brl is not None else None,
        "valor_carga_brl": round(valor_carga_brl, 2) if valor_carga_brl is not None else None,
        "produto_predominante": produto_predominante,
        "peso_kg": round(peso_kg, 3) if peso_kg is not None else None,
        "chaves_nfe_mascaradas": chaves_nfe_mascaradas,
        "fiscal_validation": fiscal_validation,
        "validation_warnings": warnings,
        "requires_human_review": True,
    }


def extrair_documento_fiscal_xml(xml_content: str) -> dict[str, Any]:
    """Auto-detect NF-e or CT-e XML and parse it safely."""
    root = _safe_parse_xml(xml_content)
    root_name = _local_name(root.tag)
    # Check CT-e first because SEFAZ CT-e documents reference NF-e via <infDoc>/<infNFe>/<chave>.
    if root_name in {"cteProc", "CTe", "infCte"} or _find_descendant(root, "infCte") is not None:
        return parse_cte_xml(xml_content)
    if root_name in {"nfeProc", "NFe", "infNFe"} or _find_descendant(root, "infNFe") is not None:
        return parse_nfe_xml(xml_content)
    raise ValueError("Unsupported XML document: expected NF-e (<infNFe>) or CT-e (<infCte>)")
