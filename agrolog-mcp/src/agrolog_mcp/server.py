import json,os
from mcp.server.fastmcp import FastMCP
from .connectors import consultar_clima_corredor as fetch_corridor_weather,consultar_ptax_bcb as fetch_ptax_bcb
from .core import calcular_frete_porto as pure_freight,paridade_exportacao as pure_parity,registrar_romaneio_exportacao as pure_weighbill,checar_janela_embarque as pure_cutoff,TaxAuditRequest,auditar_tributacao_lote as pure_tax_audit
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
def main(): mcp.run(transport=os.getenv("MCP_TRANSPORT","stdio"))
if __name__=="__main__": main()
