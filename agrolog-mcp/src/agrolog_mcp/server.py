import json,os
from mcp.server.fastmcp import FastMCP
from .arbitrage import (
    calcular_piso_minimo_antt as pure_antt_floor,
    simular_arbitragem_multi_porto as pure_arbitrage,
)
from .connectors import consultar_clima_corredor as fetch_corridor_weather,consultar_ptax_bcb as fetch_ptax_bcb
from .contracts import calcular_romaneio_contratual as pure_contract_weighbill
from .core import calcular_frete_porto as pure_freight,paridade_exportacao as pure_parity,registrar_romaneio_exportacao as pure_weighbill,checar_janela_embarque as pure_cutoff,TaxAuditRequest,auditar_tributacao_lote as pure_tax_audit
from .eudr import validar_conformidade_eudr as validate_eudr
from .vrp_solver import solve_vrp_deterministic as pure_vrp_solve
from .xml_parser import extrair_documento_fiscal_xml as parse_fiscal_xml
mcp=FastMCP("agrolog-mcp")
TAX_ADAPTER=None  # Inject a TaxWorkbenchAdapter implementation during host startup.
def configure_tax_adapter(adapter):
    """Inject an implementation at host startup; all requests remain shadow-only."""
    global TAX_ADAPTER
    TAX_ADAPTER=adapter
PORTS=[{"id":"paranagua","nome":"Porto de Paranaguá","uf":"PR"},{"id":"santos","nome":"Porto de Santos","uf":"SP"},{"id":"rio_grande","nome":"Porto de Rio Grande","uf":"RS"},{"id":"itaqui","nome":"Porto do Itaqui","uf":"MA"},{"id":"sao_francisco_do_sul","nome":"Porto de São Francisco do Sul","uf":"SC"}]
@mcp.resource("agrolog://portos/nacionais")
def portos_nacionais():
    """Static port catalog, not live terminal status."""
    return json.dumps(PORTS,ensure_ascii=False)
@mcp.tool()
def calcular_frete_porto(lote_id:str,peso_toneladas:float,frete_brl:float,pedagio_brl:float=0,estadia_brl:float=0):
    """Calculate caller-supplied freight costs per ton and 60kg sack."""
    return {"lote_id":lote_id,"source":"caller_supplied_values","live_quote":False,**pure_freight(peso_toneladas,frete_brl,pedagio_brl,estadia_brl)}
@mcp.tool()
def paridade_exportacao(lote_id:str,fob_usd_tonelada:float,cambio_brl_usd:float,custos_origem_brl_tonelada:float=0):
    """Indicative conversion using supplied FOB, FX and origin costs."""
    return {"lote_id":lote_id,"source":"caller_supplied_values",**pure_parity(fob_usd_tonelada,cambio_brl_usd,custos_origem_brl_tonelada)}
@mcp.tool()
def registrar_romaneio_exportacao(lote_id:str,peso_bruto_kg:float,umidade_percentual:float,impureza_percentual:float,umidade_base_percentual:float=14,impureza_base_percentual:float=1):
    """Prototype weighbill calculation; no TMS persistence."""
    return {"lote_id":lote_id,"persisted_to_tms":False,**pure_weighbill(peso_bruto_kg,umidade_percentual,impureza_percentual,umidade_base_percentual,impureza_base_percentual)}
@mcp.tool()
def calcular_romaneio_contratual(lote_id:str,peso_bruto_kg:float,umidade_percentual:float,impureza_percentual:float,avariados_percentual:float=0.0,perfil:str="padrao_exportacao_soja",regras_custom:dict[str,float]|None=None):
    """Configurable contractual weighbill discount calculator (stepped moisture, impurity, damaged)."""
    return {"lote_id":lote_id,"persisted_to_tms":False,**pure_contract_weighbill(peso_bruto_kg,umidade_percentual,impureza_percentual,avariados_percentual,perfil,regras_custom)}
@mcp.tool()
def checar_janela_embarque(lote_id:str,cutoff_iso:str,booking_confirmado:bool,documentos_pendentes:list[str]|None=None,agora_iso:str|None=None):
    """Evaluate supplied cutoff, booking and document checklist."""
    return {"lote_id":lote_id,"carrier_connected":False,**pure_cutoff(cutoff_iso,booking_confirmado,documentos_pendentes,agora_iso)}
@mcp.tool()
def auditar_tributacao_lote(lote_id:str,data_operacao_iso:str,regime:str,valor_brl:float):
    """Non-blocking shadow adapter; no tax is calculated here."""
    return pure_tax_audit(TaxAuditRequest(lote_id,data_operacao_iso,regime,valor_brl),TAX_ADAPTER)
@mcp.tool()
def extrair_documento_fiscal_xml(xml_content:str):
    """Safely parse SEFAZ NF-e or CT-e XML with DTD/entity blocking and PII masking."""
    return parse_fiscal_xml(xml_content)
@mcp.tool()
def consultar_ptax_bcb(data_iso:str|None=None):
    """Fetch USD/BRL PTAX rate from Banco Central Olinda API; fail-closed if offline."""
    return fetch_ptax_bcb(data_iso)
@mcp.tool()
def consultar_clima_corredor(regiao:str,dias:int=5):
    """Fetch corridor precipitation forecast from Open-Meteo; fail-closed if offline."""
    return fetch_corridor_weather(regiao,dias)
@mcp.tool()
def validar_conformidade_eudr(car_code:str,geojson_geometry:dict,area_ha_declarada:float|None=None,data_producao_iso:str|None=None,cultura:str="soja",lote_id:str="LOTE-EUDR",allow_live_satellite:bool=False):
    """Validate CAR format, GeoJSON (>4 ha polygon rule), and optional live INPE TerraBrasilis WFS check."""
    return validate_eudr(car_code,geojson_geometry,area_ha_declarada=area_ha_declarada,data_producao_iso=data_producao_iso,cultura=cultura,lote_id=lote_id,allow_live_satellite=allow_live_satellite)
@mcp.tool()
def calcular_piso_minimo_antt(distancia_km:float,eixos:int=9,retorno_vazio:bool=False):
    """Calculate reference ANTT minimum freight floor (solid bulk)."""
    return pure_antt_floor(distancia_km,eixos=eixos,retorno_vazio=retorno_vazio)
@mcp.tool()
def simular_arbitragem_multi_porto(origem:str,peso_bruto_kg:float,umidade_percentual:float,impureza_percentual:float,fob_usd_tonelada:float,cambio_brl_usd:float|None=None,eixos:int=9,contrato_perfil:str="padrao_exportacao_soja"):
    """Compare net FOB parity across 5 Brazilian export ports with ANTT floor and sensitivity matrix."""
    return pure_arbitrage(origem,peso_bruto_kg,umidade_percentual,impureza_percentual,fob_usd_tonelada,cambio_brl_usd,eixos=eixos,contrato_perfil=contrato_perfil)
@mcp.tool()
def otimizar_rotas_vrp(depot:dict,stops:list[dict],vehicle_capacity_ton:float=37.0,clima:str="bom",rain_days:int=0,eixos:int=9):
    """Deterministic CVRPTW solver (Nearest Neighbor + 2-opt) with ANTT floor calculation."""
    return pure_vrp_solve(depot,stops,vehicle_capacity_ton=vehicle_capacity_ton,clima=clima,rain_days=rain_days,eixos=eixos)
def main(): mcp.run(transport=os.getenv("MCP_TRANSPORT","stdio"))
if __name__=="__main__": main()
