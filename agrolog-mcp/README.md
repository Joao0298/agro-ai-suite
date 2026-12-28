# AgroLog MCP
Independent stdio MCP server for agricultural export logistics.

v0.1 includes pure freight, indicative FOB parity, prototype weighbill and cutoff calculations; static resource agrolog://portos/nacionais; TaxWorkbenchAdapter contract with safe non-blocking shadow default. Inputs are caller-supplied; no live market, TMS, carrier or tax engine is implied.

Install Python 3.11+, run pip install -e ".[dev]", pytest, then agrolog-mcp.

Weighbill prototype applies percentage points above supplied moisture/impurity baselines to gross weight. This is not a universal commercial grading formula and requires contract validation. Sack default is 60kg. No tax calculation, fiscal transmission, NF-e/CT-e/DUE parser, booking, TMS persistence, live market or OCR.

The host can inject an adapter implementation with configure_tax_adapter(adapter). The server always forces shadow mode and non-blocking behavior; the default is a local unconfigured stub.