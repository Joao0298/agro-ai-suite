import pytest

from agrolog_mcp.contracts import calcular_romaneio_contratual
from agrolog_mcp.eudr import validar_conformidade_eudr

VALID_CAR = "PR-4127700-0123456789ABCDEF0123456789ABCDEF"

# Valid closed polygon near Toledo/PR (~100 ha)
VALID_POLYGON_PR = {
    "type": "Polygon",
    "coordinates": [
        [
            [-53.7500, -24.7100],
            [-53.7400, -24.7100],
            [-53.7400, -24.7190],
            [-53.7500, -24.7190],
            [-53.7500, -24.7100],
        ]
    ],
}


def test_contract_profiles_and_stepped_moisture():
    # Below critical moisture (15.2 <= 16.0): matches standard 1.2 + 0.4 = 1.6%
    std = calcular_romaneio_contratual(38000, 15.2, 1.4, avariados_percentual=0.0, perfil="padrao_exportacao_soja")
    assert std["desconto_total_percentual"] == pytest.approx(1.6)
    assert std["peso_liquido_kg"] == pytest.approx(37392.0)
    assert std["alerta_critico"] is False

    # Above critical moisture (18.0 > 16.0): 2.0 + (2.0 * 1.5) = 5.0% moisture + 1.0% impurity + 2.0% damaged = 8.0%
    crit = calcular_romaneio_contratual(10000, 18.0, 2.0, avariados_percentual=10.0, perfil="padrao_exportacao_soja")
    assert crit["desconto_umidade_percentual"] == pytest.approx(5.0)
    assert crit["desconto_impureza_percentual"] == pytest.approx(1.0)
    assert crit["desconto_avariados_percentual"] == pytest.approx(2.0)
    assert crit["desconto_total_percentual"] == pytest.approx(8.0)
    assert crit["peso_liquido_kg"] == pytest.approx(9200.0)
    assert crit["alerta_critico"] is True

    # Premium EUDR profile has stricter base (13.5 / 0.8 / 6.0)
    prem = calcular_romaneio_contratual(10000, 15.5, 1.8, perfil="soja_premium_eudr")
    assert prem["alerta_critico"] is True
    assert prem["desconto_umidade_percentual"] > 2.0

    # Corn profile with custom override
    corn = calcular_romaneio_contratual(
        10000, 15.0, 1.5, perfil="milho_cooperativa_pr", regras_custom={"umidade_base": 14.5}
    )
    assert corn["desconto_umidade_percentual"] == pytest.approx(0.5)

    with pytest.raises(ValueError):
        calcular_romaneio_contratual(1000, 14, 1, perfil="inexistente")


def test_eudr_valid_polygon_and_car():
    res = validar_conformidade_eudr(
        car_code=VALID_CAR,
        geojson_geometry=VALID_POLYGON_PR,
        data_producao_iso="2026-03-10",
        cultura="soja",
        lote_id="EXP-EUDR-01",
    )
    assert res["car_valid"] is True
    assert res["compliant_geometry"] is True
    assert res["status"] == "pronto_para_verificacao_satelital"
    assert res["area_ha_estimada"] > 50.0
    assert len(res["dds_hash_sha256"]) == 64
    assert res["official_satellite_verified"] is False
    assert res["requires_human_review"] is True


def test_eudr_rejects_point_over_4ha_invalid_car_and_outside_brazil():
    # Point > 4 ha violates EUDR
    res_point = validar_conformidade_eudr(
        car_code=VALID_CAR,
        geojson_geometry={"type": "Point", "coordinates": [-53.74, -24.71]},
        area_ha_declarada=12.5,
    )
    assert res_point["compliant_geometry"] is False
    assert any("> 4 ha" in e for e in res_point["errors"])

    # Invalid CAR and unclosed polygon outside Brazil
    bad_poly = {
        "type": "Polygon",
        "coordinates": [[[10.0, 50.0], [11.0, 50.0], [11.0, 51.0], [10.0, 51.0]]],
    }
    res_bad = validar_conformidade_eudr(car_code="CAR-INVALIDO", geojson_geometry=bad_poly)
    assert res_bad["car_valid"] is False
    assert res_bad["compliant_geometry"] is False
    assert len(res_bad["errors"]) >= 3
